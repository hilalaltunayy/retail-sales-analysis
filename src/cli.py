"""Konsol menüsü (kabul edilen öneri: komut satırı menüsü).

Arayüzle aynı analiz fonksiyonlarını kullanır; hiçbir hesap burada tekrar yazılmaz.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from src.analysis.sales import filter_sales, rank, sales_totals, summarize_by
from src.analysis.stock import intervention_list, status_counts
from src.data.loader import PROJECT_ROOT, AppData, DataLoadError, load_app_data
from src.reporting.service import REPORTS, ReportFilter, export_reports, planned_paths
from src.utils.encoding import configure_utf8_stdout, tr_lower
from src.utils.formatting import format_date, format_int, format_percent, format_tl

MENU = """
──────────── Satış Analizi ve Kritik Stok Raporlama ────────────
 Tarih filtresi: {period}
 1) Genel satış özeti
 2) Kategori bazlı satış analizi
 3) AVM bazlı satış analizi
 4) Kritik stok raporu
 5) Rapor ve grafik dosyalarını oluştur
 6) Satış tarih aralığını değiştir
 0) Çıkış
"""


def ask_date(prompt: str, default: dt.date) -> dt.date:
    """GG.AA.YYYY biçiminde tarih ister; boş giriş varsayılanı kabul eder."""
    while True:
        text = input(f"{prompt} [{format_date(default)}]: ").strip()
        if not text:
            return default
        try:
            return dt.datetime.strptime(text, "%d.%m.%Y").date()
        except ValueError:
            print("  Tarih GG.AA.YYYY biçiminde olmalı (ör. 08.03.2023).")


def print_table(headers: list[str], rows: list[list[str]], right: set[int] = frozenset()) -> None:
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]

    def line(cells):
        return "  ".join(str(c).rjust(w) if i in right else str(c).ljust(w)
                         for i, (c, w) in enumerate(zip(cells, widths)))

    print(line(headers))
    print("  ".join("─" * w for w in widths))
    for row in rows:
        print(line(row))


def show_overview(data: AppData, flt: ReportFilter) -> None:
    sales = filter_sales(data.satislar, flt.start, flt.end)
    totals = sales_totals(sales)
    counts = status_counts(data.stok)
    print(f"\nSatış dönemi: {format_date(flt.start)} – {format_date(flt.end)}")
    print(f"  Toplam ciro           : {format_tl(totals['ciro_kurus'])}")
    print(f"  Satılan adet          : {format_int(totals['adet'])}")
    print(f"  İşlem sayısı          : {format_int(totals['islem'])}")
    print(f"  Ortalama işlem tutarı : {format_tl(totals['ortalama_islem_kurus'])}")
    print(f"\nStok (sentetik, referans {format_date(data.stock_date)}):")
    print(f"  Normal {counts['Normal']} · Kritik {counts['Kritik']} · Tükendi {counts['Tükendi']}"
          f" · Müdahale gerektiren {counts['Müdahale']} / {counts['Toplam']}")


def show_summary(data: AppData, flt: ReportFilter, group: str) -> None:
    sales = filter_sales(data.satislar, flt.start, flt.end)
    names = data.category_names if group == "kategori" else data.mall_names
    summary = summarize_by(sales, group, names)
    label = "Kategori" if group == "kategori" else "AVM"
    rows = [[r.ad, format_int(r.adet), format_int(r.islem), format_tl(r.ciro_kurus),
             format_percent(r.ciro_payi)] for r in summary.itertuples()]
    print(f"\n{label} bazlı satışlar ({format_date(flt.start)} – {format_date(flt.end)}), ciroya göre:")
    print_table([label, "Adet", "İşlem", "Ciro", "Pay"], rows, right={1, 2, 3, 4})
    if len(sales):
        most = rank(summary, "adet").iloc[0]
        least = rank(summary, "adet", ascending=True).iloc[0]
        print(f"\nAdete göre en çok satan: {most.ad} ({format_int(most.adet)}) · "
              f"en az satan: {least.ad} ({format_int(least.adet)})")


def show_critical(data: AppData) -> None:
    needs = intervention_list(data.stok)
    print(f"\nMüdahale gerektiren stok noktaları — referans {format_date(data.stock_date)} "
          "(sentetik senaryo, gerçek stok değildir):")
    rows = [[r.avm_adi, r.kategori_adi, r.durum, format_int(r.mevcut_stok), format_int(r.kritik_esik),
             format_int(r.hedef_stok), format_int(r.onerilen_siparis)] for r in needs.itertuples()]
    print_table(["AVM", "Kategori", "Durum", "Stok", "Eşik", "Hedef", "Sipariş"], rows,
                right={3, 4, 5, 6})
    print(f"\nToplam {len(needs)} nokta; önerilen sipariş toplamı "
          f"{format_int(needs['onerilen_siparis'].sum())} adet (farklı kategorilerin adetleri toplanmıştır).")


def create_files(data: AppData, flt: ReportFilter) -> None:
    """Tüm raporları seçilen biçimde ve klasörde üretir; çakışmada kullanıcıya sorar."""
    out_dir = PROJECT_ROOT / "outputs" / "reports"
    text = input(f"Kayıt klasörü [{out_dir.relative_to(PROJECT_ROOT).as_posix()}]: ").strip()
    if text:
        out_dir = Path(text) if Path(text).is_absolute() else PROJECT_ROOT / text
    format_answer = input("Biçim: 1) CSV  2) Excel  3) İkisi [3]: ").strip() or "3"
    formats = {"1": ("csv",), "2": ("xlsx",), "3": ("csv", "xlsx")}.get(format_answer)
    if formats is None:
        print("Geçersiz biçim seçimi; işlem iptal edildi.")
        return
    selection = list(REPORTS)
    existing = [p for p in planned_paths(out_dir, selection, formats) if p.exists()]
    mode = "error"
    if existing:
        answer = input(f"{len(existing)} dosya zaten var. (Ü)zerine yaz / (Y)eni kopya / (İ)ptal [İ]: ")
        mode = {"ü": "overwrite", "u": "overwrite", "y": "copy"}.get(tr_lower(answer.strip())[:1])
        if mode is None:
            print("İşlem iptal edildi; hiçbir dosya değiştirilmedi.")
            return
    result = export_reports(data, out_dir, selection, flt, formats=formats, on_conflict=mode)
    print(f"{len(result.created)} dosya oluşturuldu: {out_dir}")
    for path in result.created:
        print(f"  {path.name}")
    for name, message in result.failed:
        print(f"  OLUŞTURULAMADI {name}: {message}")


def main() -> int:
    configure_utf8_stdout()
    try:
        data = load_app_data()
    except DataLoadError as exc:
        print(f"Veri yüklenemedi: {exc.message}")
        if exc.detail:
            print(f"Ayrıntı: {exc.detail}")
        return 1
    start, end = data.sales_start.date(), data.sales_end.date()
    flt = ReportFilter(start=start, end=end)
    while True:
        print(MENU.format(period=f"{format_date(flt.start)} – {format_date(flt.end)}"))
        try:
            choice = input("Seçiminiz: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        match choice:
            case "1":
                show_overview(data, flt)
            case "2":
                show_summary(data, flt, "kategori")
            case "3":
                show_summary(data, flt, "avm")
            case "4":
                show_critical(data)
            case "5":
                create_files(data, flt)
            case "6":
                new_start = ask_date("Başlangıç (GG.AA.YYYY)", flt.start)
                new_end = ask_date("Bitiş (GG.AA.YYYY)", flt.end)
                if new_start > new_end:
                    print("Başlangıç tarihi bitişten sonra olamaz; aralık değiştirilmedi.")
                elif new_end < start or new_start > end:
                    print(f"Veri {format_date(start)} – {format_date(end)} aralığında; "
                          "seçilen aralıkta satış yok, aralık değiştirilmedi.")
                else:
                    flt.start, flt.end = new_start, new_end
            case "0" | "q":
                print("Güle güle.")
                return 0
            case _:
                print("Geçersiz seçim. 0–6 arasında bir sayı girin.")


if __name__ == "__main__":
    sys.exit(main())
