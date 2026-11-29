"""Performans ölçümü (aynı koşullarda tekrarlanabilir). Ekransız (offscreen) Qt ile çalışır.

Kullanım:  .venv\\Scripts\\python scripts/measure_performance.py [proje_kökü] [--runs 3] [--json çıktı.json]
proje_kökü verilirse o klasördeki kod ölçülür (ör. önceki aşamanın kopyası); her iki sürümün
arayüz farkları (Aşama 2: AVM açılır kutusu, Aşama 3: arama kutusu) burada idare edilir.
Ölçülenler: içe aktarma, veri yükleme+doğrulama, pencere kurulumu+ilk çizim, ekran geçişleri,
satış filtresi yenileme (çizim dahil), 99.457 satır sıralama, rapor üretimi.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def run_once(root: str) -> dict:
    sys.path.insert(0, root)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    t0 = time.perf_counter()
    from src.ui.app import create_app
    from src.data.loader import load_app_data
    app = create_app([])
    t1 = time.perf_counter()
    data = load_app_data()
    t2 = time.perf_counter()
    from src.ui.main_window import MainWindow
    win = MainWindow(data)
    win.resize(1366, 720)
    win.show()
    app.processEvents()
    t3 = time.perf_counter()
    switches = []
    for _ in range(3):
        for i in range(6):
            s = time.perf_counter()
            win.show_page(i)
            app.processEvents()
            switches.append(time.perf_counter() - s)
    sales = win.pages[1]
    win.show_page(1)
    app.processEvents()
    refresh = []
    if hasattr(sales, "search"):     # Aşama 3: arama kutusu
        steps = [lambda q=q: sales.search.set_text_now(q) for q in ("kanyon", "metropol", "")]
    else:                            # Aşama 2: AVM açılır kutusu
        steps = [lambda i=i: (sales.mall.setCurrentIndex(i), sales.refresh()) for i in (3, 5, 0)]
    for step in steps:
        s = time.perf_counter()
        step()
        app.processEvents()
        refresh.append(time.perf_counter() - s)
    model = sales.record_model
    s = time.perf_counter()
    model.sort(6, 1)
    sort_s = time.perf_counter() - s
    from src.reporting import service
    out = tempfile.mkdtemp()
    tables = [k for k in service.REPORTS if k != "grafikler"]
    s = time.perf_counter()
    service.export_reports(data, out, tables)
    csv_s = time.perf_counter() - s
    xlsx_s = None
    if "formats" in service.export_reports.__code__.co_varnames:
        s = time.perf_counter()
        service.export_reports(data, tempfile.mkdtemp(), tables, formats=("xlsx",))
        xlsx_s = time.perf_counter() - s
    s = time.perf_counter()
    service.export_reports(data, tempfile.mkdtemp(), ["grafikler"])
    png_s = time.perf_counter() - s
    hover = None
    chart = getattr(sales, "trend_chart", None)
    if chart is not None and hasattr(chart, "hover_point"):
        times = []
        n = len(chart.info.data)
        for i in list(range(n)) * 2:
            s = time.perf_counter()
            chart.hover_point(i)
            app.processEvents()
            times.append(time.perf_counter() - s)
        hover = round(statistics.median(times) * 1000, 1)
    try:
        import psutil  # isteğe bağlı
        rss = psutil.Process().memory_info().rss / 2**20
    except ImportError:
        rss = None
    return {"import_qt_s": round(t1 - t0, 3), "load_validate_s": round(t2 - t1, 3),
            "window_build_first_paint_s": round(t3 - t2, 3), "startup_total_s": round(t3 - t0, 3),
            "page_switch_median_ms": round(statistics.median(switches) * 1000, 1),
            "page_switch_max_ms": round(max(switches) * 1000, 1),
            "sales_filter_refresh_ms": [round(x * 1000) for x in refresh],
            "sort_99k_ms": round(sort_s * 1000, 1), "csv_5_reports_s": round(csv_s, 3),
            "xlsx_workbook_s": None if xlsx_s is None else round(xlsx_s, 3), "png_5_charts_s": round(png_s, 3),
            "hover_point_median_ms": hover, "rss_mb": rss}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        print(json.dumps(run_once(args.root)))
        return
    results = []
    for _ in range(args.runs):  # her ölçüm ayrı süreçte (soğuk başlangıç)
        out = subprocess.run([sys.executable, "-P", __file__, args.root, "--child"], capture_output=True,
                             text=True, encoding="utf-8")
        line = [ln for ln in out.stdout.splitlines() if ln.startswith("{")]
        if not line:
            raise SystemExit(out.stderr[-2000:])
        results.append(json.loads(line[-1]))
    summary = {key: (statistics.median([r[key] for r in results]) if isinstance(results[0][key], (int, float))
                     else results[-1][key]) for key in results[0]}
    report = {"root": Path(args.root).name, "runs": results, "median": summary}
    print(json.dumps(report["median"], ensure_ascii=False))
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
