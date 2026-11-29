"""Uç durumlar: küçük/tuhaf veri setleri geçici klasörde üretilir (orijinal dosyalara dokunulmaz).

Her senaryoda: yükleme + doğrulama → analizler → rapor üretimi → (PySide6 varsa) pencere açılışı.
"""
import csv
from pathlib import Path

import pytest

from src.analysis.sales import filter_sales, period_summary, sales_totals, summarize_by
from src.analysis.stock import status_counts
from src.data.loader import DataLoadError, load_app_data
from src.reporting import charts
from src.reporting.service import REPORTS, export_reports

STOCK_HEADER = ["avm_kodu", "kategori_kodu", "stok_tarihi", "pencere_toplam_adet", "pencere_satis_gunu",
                "ort_gunluk_talep", "talep_std", "tedarik_suresi_gun", "guvenlik_stogu", "kritik_esik",
                "hedef_stok", "mevcut_stok", "senaryo"]


def write(path: Path, header, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def make_dataset(root: Path, sales, stock) -> Path:
    """sales: (no, tarih, avm, kategori, adet, fiyat) · stock: (avm, kategori, mevcut, kritik, hedef)."""
    write(root / "data/processed/kategoriler.csv", ["kategori_kodu", "ad", "kaynak_ad", "birim_fiyat"],
          [["KTP", "Kitap", "Books", "15.15"], ["GYM", "Giyim", "Clothing", "300.08"]])
    write(root / "data/processed/avmler.csv", ["avm_kodu", "ad"], [["AVM01", "Çarşı AVM"], ["AVM02", "İstinye Park"]])
    write(root / "data/processed/satislar.csv", ["satis_no", "tarih", "avm_kodu", "kategori_kodu", "adet",
                                                 "birim_fiyat"], [list(s) for s in sales])
    write(root / "data/synthetic/stok_durumu.csv", STOCK_HEADER,
          [[a, k, "2023-03-09", 1, 1, 0.1, 0.0, 7, 0, rop, target, cur, "test"] for a, k, cur, rop, target in stock])
    return root


SALE = ("I000001", "2023-01-10", "AVM01", "KTP", 2, "15.15")


def test_single_sale_and_single_stock_point(tmp_path):
    data = load_app_data(make_dataset(tmp_path, [SALE], [("AVM01", "KTP", 3, 5, 9)]))
    totals = sales_totals(data.satislar)
    assert totals == {"ciro_kurus": 3030, "adet": 2, "islem": 1, "ortalama_islem_kurus": 3030}
    monthly = period_summary(data.satislar, "M")
    assert len(monthly) == 1 and bool(monthly["kismi"].iloc[0])
    assert status_counts(data.stok) == {"Tükendi": 0, "Kritik": 1, "Normal": 0, "Müdahale": 1, "Toplam": 1}
    assert charts.trend_figure(monthly).hover.kind == "trend"
    result = export_reports(data, tmp_path / "out", list(REPORTS), formats=("csv", "xlsx"))
    assert result.ok


def test_all_out_of_stock_and_all_normal(tmp_path):
    sales = [SALE, ("I000002", "2023-01-11", "AVM02", "GYM", 1, "300.08")]
    out = load_app_data(make_dataset(tmp_path / "a", sales, [("AVM01", "KTP", 0, 5, 9), ("AVM02", "GYM", 0, 4, 8)]))
    assert status_counts(out.stok)["Tükendi"] == 2 and int(out.stok["onerilen_siparis"].sum()) == 17
    normal = load_app_data(make_dataset(tmp_path / "b", sales, [("AVM01", "KTP", 9, 5, 9),
                                                                 ("AVM02", "GYM", 8, 4, 8)]))
    counts = status_counts(normal.stok)
    assert counts["Normal"] == 2 and counts["Müdahale"] == 0
    assert int(normal.stok["onerilen_siparis"].sum()) == 0
    assert charts.reorder_figure(normal.stok.assign(onerilen_siparis=0)).hover.kind == "empty"


def test_equal_chart_values_and_no_sales_period(tmp_path):
    sales = [("I000001", "2023-01-10", "AVM01", "KTP", 2, "15.15"),
             ("I000002", "2023-02-10", "AVM01", "KTP", 2, "15.15"),
             ("I000003", "2023-04-10", "AVM01", "KTP", 2, "15.15")]     # Mart'ta satış yok
    data = load_app_data(make_dataset(tmp_path, sales, [("AVM01", "KTP", 3, 5, 9)]))
    monthly = period_summary(data.satislar, "M")
    assert list(monthly["ciro_kurus"]) == [3030, 3030, 0, 3030]       # satışsız ay 0 olarak görünür
    empty_period = filter_sales(data.satislar, "2023-03-01", "2023-03-31")
    assert sales_totals(empty_period)["ortalama_islem_kurus"] == 0     # sıfıra bölme yok
    assert summarize_by(empty_period, "avm").empty


def test_empty_sales_file_is_rejected(tmp_path):
    with pytest.raises(DataLoadError, match="kayıt içermiyor"):
        load_app_data(make_dataset(tmp_path, [], [("AVM01", "KTP", 3, 5, 9)]))


def test_negative_and_inconsistent_stock_rejected(tmp_path):
    with pytest.raises(DataLoadError):
        load_app_data(make_dataset(tmp_path / "neg", [SALE], [("AVM01", "KTP", -1, 5, 9)]))
    with pytest.raises(DataLoadError):                     # kritik eşik > hedef stok
        load_app_data(make_dataset(tmp_path / "ord", [SALE], [("AVM01", "KTP", 3, 9, 5)]))


def test_corrupt_csv_rejected(tmp_path):
    root = make_dataset(tmp_path, [SALE], [("AVM01", "KTP", 3, 5, 9)])
    (root / "data/processed/satislar.csv").write_bytes(b'satis_no,tarih\n"bozuk,\n\x00\x00')
    with pytest.raises(DataLoadError):
        load_app_data(root)


def test_duplicate_primary_key_rejected(tmp_path):
    with pytest.raises(DataLoadError, match="bütünlüğü"):
        load_app_data(make_dataset(tmp_path, [SALE, SALE], [("AVM01", "KTP", 3, 5, 9)]))


def test_main_window_survives_tiny_datasets(tmp_path):
    pytest.importorskip("PySide6")
    from src.ui.app import create_app
    from src.ui.main_window import MainWindow

    app = create_app([])
    data = load_app_data(make_dataset(tmp_path, [SALE], [("AVM01", "KTP", 0, 5, 9)]))
    window = MainWindow(data)
    window.show()
    for i in range(6):
        window.show_page(i)
        app.processEvents()
    sales = window.pages[1]
    sales.search.set_text_now("çarşı")                     # Türkçe ad, tek kayıt
    assert sales.kpi_units.value.text() == "2"
    sales.search.set_text_now("yok böyle bir yer")
    assert sales.kpi_units.value.text() == "0" and sales.trend_chart.info.kind == "empty"
    window.close()
    window.deleteLater()
    app.processEvents()


def test_analysis_functions_on_empty_frames(app_data):
    empty = app_data.satislar.iloc[0:0]
    assert sales_totals(empty)["islem"] == 0
    assert period_summary(empty, "M").empty
    assert charts.bar_figure(summarize_by(empty, "kategori")).hover.kind == "empty"
    assert charts.status_figure({"Normal": 0}).hover.kind == "empty"
