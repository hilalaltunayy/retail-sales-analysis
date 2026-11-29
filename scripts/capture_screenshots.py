"""Çalışan uygulamanın gerçek ekran görüntülerini alır (mockup değildir).

Pencere gerçekten oluşturulur ve gösterilir; her ekran Qt tarafından çizildikten sonra
`QWidget.grab()` ile PNG'ye kaydedilir. Görev çubuğu ve masaüstü görüntüye girmez; kayıt klasörü
ekranda göreli yol olarak gösterilir (kişisel klasör adı görünmez).

Örnekler (proje kökünden, .venv ile):
  python scripts/capture_screenshots.py --size 1366x768 --scale 1
  python scripts/capture_screenshots.py --size 1920x1080 --scale 1
  python scripts/capture_screenshots.py --size 1366x768 --scale 1.25
  python scripts/capture_screenshots.py --size 1920x1080 --scale 1.5
  python scripts/capture_screenshots.py --extras      # arama, ipucu, maskot durumları ve kısa GIF
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NAMES = ["01_genel_bakis", "02_satis_analizi", "03_stok_durumu", "04_kritik_stoklar", "05_veri_kaynaklari",
         "06_raporlar"]


def settle(app, rounds: int = 12) -> None:
    for _ in range(rounds):
        app.processEvents()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", default="1366x768", help="Fiziksel ekran boyutu, ör. 1366x768")
    parser.add_argument("--scale", type=float, default=1.0, help="Windows ölçeklendirmesi (1, 1.25, 1.5)")
    parser.add_argument("--out", default=str(ROOT / "outputs" / "screenshots" / "stage-3"))
    parser.add_argument("--extras", action="store_true")
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.lower().split("x"))
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    os.environ["QT_SCALE_FACTOR"] = str(args.scale)

    from PySide6.QtCore import QTimer

    from src.data.loader import load_app_data
    from src.ui.app import create_app
    from src.ui.main_window import MainWindow

    app = create_app([])
    window = MainWindow(load_app_data())
    window.resize(round(width / args.scale), round((height - 48) / args.scale))
    window.show()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{width}x{height}_{int(args.scale * 100)}"

    def save(widget, name: str) -> Path:
        path = out / f"{name}.png"
        widget.grab().save(str(path))
        print(path.relative_to(ROOT).as_posix())
        return path

    if not args.extras:
        for index, name in enumerate(NAMES):
            window.show_page(index)
            settle(app)
            save(window, f"{name}_{tag}")
        return

    # --- Ek görüntüler (1366×768, %100): arama, ipucu, maskot durumları
    sales = window.pages[1]
    window.show_page(1)
    settle(app)
    sales.search.set_text_now("forum giyim")
    settle(app)
    save(window, "arama_satis_forum_giyim")
    sales.search.set_text_now("")
    settle(app)
    chart = sales.trend_chart
    scroll = sales.findChild(type(window.pages[0].findChild(object, "PageScroll")), "PageScroll")
    if scroll is not None:
        scroll.verticalScrollBar().setValue(sales.trend_panel.y() - 20)
        settle(app)
    periods = chart.info.data
    from src.analysis.sales import comparable_extremes
    extremes = comparable_extremes(periods)
    normal = next(i for i in range(len(periods)) if i not in extremes["min"] | extremes["max"]
                  and not periods.iloc[i]["kismi"])
    frames = []
    for name, index in (("maskot_sakin", normal), ("maskot_mutlu", min(extremes["max"])),
                        ("maskot_uzgun", min(extremes["min"]))):
        chart.clear_hover()
        chart.hover_point(index)
        for _frame in range(8):  # animasyon karelerini GIF için topla
            loop_wait(app, QTimer, 60)
            frames.append(sales.trend_panel.grab().toImage())
        save(sales.trend_panel, name)
    chart.clear_hover()
    save_gif(frames, out / "maskot_etkilesim.gif")
    stock = window.pages[2]
    window.show_page(2)
    stock.search.set_text_now("istanbul tükendi")
    settle(app)
    save(window, "arama_stok_istanbul_tukendi")
    stock.search.set_text_now("")
    critical = window.pages[3]
    window.show_page(3)
    critical.search.set_text_now("kozmetik kritik")
    settle(app)
    save(window, "arama_kritik_kozmetik_kritik")
    critical.search.set_text_now("")
    overview = window.pages[0]
    window.show_page(0)
    settle(app)
    overview.status_chart.hover_point(1)
    loop_wait(app, QTimer, 250)
    save(overview.status_chart.parentWidget(), "ipucu_donut_kritik")
    overview.category_chart.hover_point(len(overview.category_chart.info.artists) - 1)
    loop_wait(app, QTimer, 250)
    save(overview.category_chart.parentWidget(), "ipucu_cubuk")


def loop_wait(app, qtimer_cls, ms: int) -> None:
    from PySide6.QtCore import QEventLoop
    loop = QEventLoop()
    qtimer_cls.singleShot(ms, loop.quit)
    loop.exec()


def save_gif(frames, path: Path) -> None:
    """Gerçek uygulama karelerinden kısa GIF (Pillow, matplotlib bağımlılığı olarak kurulu)."""
    from PIL import Image
    images = []
    for frame in frames:
        frame = frame.convertToFormat(frame.Format.Format_RGBA8888)
        images.append(Image.frombuffer("RGBA", (frame.width(), frame.height()), bytes(frame.constBits()),
                                       "raw", "RGBA", frame.bytesPerLine(), 1).convert("RGB"))
    if images:
        images[0].save(path, save_all=True, append_images=images[1:], duration=90, loop=0, optimize=True)
        print(path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
