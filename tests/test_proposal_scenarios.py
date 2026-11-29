"""Kabul edilmiş proje önerisindeki (Python_Proje_Onerisi_Son) test senaryoları (§6.3), csv alan denetimi
(§6.2) ve haftalık (7 günlük) dönem özeti.

Senaryolar küçük geçici veri setleriyle çalışır; data/ altındaki dosyalara dokunulmaz.
Öneride "ürün kodu" geçer; uygulamada eşleştirme anahtarları kategori_kodu ve avm_kodu'dur.
"""
import csv
import datetime as dt
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from src import cli
from src.analysis.sales import filter_sales, sales_totals, summarize_by
from src.analysis.stock import classify_status, intervention_list, reorder_quantity
from src.data.cleaning import SchemaError, clean_transactions
from src.data.loader import EXPECTED_COLUMNS, DataLoadError, check_csv_fields, load_app_data
from src.reporting.exports import read_report_csv
from src.reporting.service import REPORTS, ReportFilter, build_figures, export_reports
from src.utils.money import format_tl
from tests.test_edge_cases import make_dataset

ROOT = Path(__file__).resolve().parents[1]
STOCK = [("AVM01", "KTP", 3, 3, 9), ("AVM02", "GYM", 8, 4, 10)]
SALES = [("I000001", "2023-01-10", "AVM01", "KTP", 2, "50.00"),   # 2 adet × 50 TL
         ("I000002", "2023-01-11", "AVM02", "GYM", 3, "20.00")]   # 3 adet × 20 TL


def test_normal_two_times_fifty_plus_three_times_twenty_is_160(tmp_path):
    """Normal: 2 × 50 TL + 3 × 20 TL = 160 TL (adet × birim fiyat, kuruş)."""
    data = load_app_data(make_dataset(tmp_path, SALES, STOCK))
    totals = sales_totals(data.satislar)
    assert totals["ciro_kurus"] == 16000 and format_tl(totals["ciro_kurus"]) == "160,00 ₺"
    assert totals["adet"] == 5 and totals["islem"] == 2


def test_normal_same_result_from_raw_line_totals():
    """Ham kaynakta price satır toplamıdır: 100,00 ve 60,00 → ciro 160 TL; birim fiyat 50 ve 20 türetilir."""
    raw = pd.DataFrame([
        {"invoice_no": "I000001", "customer_id": "C1", "gender": "Female", "age": "30", "category": "Books",
         "quantity": "2", "price": "100.00", "payment_method": "Cash", "invoice_date": "10/1/2023",
         "shopping_mall": "Kanyon"},
        {"invoice_no": "I000002", "customer_id": "C2", "gender": "Male", "age": "40", "category": "Clothing",
         "quantity": "3", "price": "60.00", "payment_method": "Cash", "invoice_date": "11/1/2023",
         "shopping_mall": "Kanyon"},
    ])
    clean, quarantine, _ = clean_transactions(raw)
    assert len(quarantine) == 0
    assert int(clean["satir_tutari_kurus"].sum()) == 16000
    assert sorted(clean["birim_fiyat_kurus"]) == [2000, 5000]
    # price ikinci kez adetle çarpılsaydı: 2×100 + 3×60 = 380 TL (yanlış)
    assert int((clean["adet"] * clean["satir_tutari_kurus"]).sum()) == 38000


def test_boundary_stock_equal_to_threshold_is_critical(tmp_path):
    """Sınır: mevcut stok 3, kritik eşik 3 → Kritik; sipariş = hedef − mevcut."""
    assert classify_status(3, 3) == "Kritik"
    assert classify_status(4, 3) == "Normal" and classify_status(0, 3) == "Tükendi"
    assert reorder_quantity(3, 3, 9) == 6
    stock = load_app_data(make_dataset(tmp_path, SALES, STOCK)).stok.set_index(["avm_kodu", "kategori_kodu"])
    assert stock.loc[("AVM01", "KTP"), "durum"] == "Kritik"
    assert stock.loc[("AVM01", "KTP"), "onerilen_siparis"] == 6
    needs = intervention_list(load_app_data(make_dataset(tmp_path, SALES, STOCK)).stok)
    assert list(zip(needs["avm_kodu"], needs["kategori_kodu"])) == [("AVM01", "KTP")]   # uyarı listesinde


def test_normal_csv_summary_and_chart_agree(tmp_path):
    """Normal (devam): 160 TL senaryosunda kategori CSV özeti ile ciro grafiğinin çubukları aynı değerleri gösterir."""
    data = load_app_data(make_dataset(tmp_path, SALES, STOCK))
    out = tmp_path / "rapor"
    assert export_reports(data, out, ["kategori"]).ok
    table = read_report_csv(out / REPORTS["kategori"][0])
    from_csv = dict(zip(table["Kategori kodu"], table["Ciro (kuruş)"].astype(int)))
    assert from_csv == {"KTP": 10000, "GYM": 6000} and sum(from_csv.values()) == 16000
    chart = build_figures(data, ReportFilter())[1]                      # "Kategoriye göre ciro"
    shown = chart.hover.data.set_index("kod")["ciro_kurus"].to_dict()
    assert shown == from_csv
    assert sorted(round(bar.get_width()) for bar in chart.hover.artists) == [6000, 10000]


@pytest.mark.parametrize("bad_sale, message", [
    (("I000003", "2023-01-12", "AVM01", "XXX", 1, "50.00"), "bütünlüğü"),   # bilinmeyen kategori anahtarı
    (("I000003", "2023-01-12", "AVM09", "KTP", 1, "50.00"), "bütünlüğü"),   # bilinmeyen AVM anahtarı
    (("I000003", "2023-01-12", "AVM01", "KTP", -2, "50.00"), "negatif adet"),
])
def test_error_unknown_key_or_negative_quantity(tmp_path, bad_sale, message):
    """Hatalı: bilinmeyen anahtar veya negatif adet kontrollü DataLoadError üretir (çökme yok)."""
    with pytest.raises(DataLoadError, match=message):
        load_app_data(make_dataset(tmp_path, SALES + [bad_sale], STOCK))


def test_error_missing_csv_column(tmp_path):
    """Hatalı: eksik CSV sütunu hem uygulama verisinde hem ham kaynakta yakalanır."""
    root = make_dataset(tmp_path, SALES, STOCK)
    path = root / "data/processed/satislar.csv"
    frame = pd.read_csv(path, dtype=str).drop(columns=["adet"])
    frame.to_csv(path, index=False)
    with pytest.raises(DataLoadError, match="sütunları"):
        load_app_data(root)
    with pytest.raises(SchemaError, match="quantity"):
        clean_transactions(pd.DataFrame(columns=["invoice_no", "category", "price"]))


def test_csv_module_checks_fields_before_pandas(tmp_path):
    """Öneri §6.2: dosya alanları yerleşik csv modülüyle denetlenir (eksik, fazla, sırası farklı, boş dosya)."""
    root = make_dataset(tmp_path, SALES, STOCK)
    path = root / "data/processed/satislar.csv"
    assert check_csv_fields(path, EXPECTED_COLUMNS["satislar"]) == EXPECTED_COLUMNS["satislar"]
    header, *rows = path.read_text(encoding="utf-8").splitlines()
    for bad_header, missing in [(header.replace(",adet", ""), "['adet']"),
                                (header + ",fazla", "[]"),
                                (header.replace("avm_kodu,kategori_kodu", "kategori_kodu,avm_kodu"), "[]")]:
        path.write_text("\n".join([bad_header, *rows]) + "\n", encoding="utf-8")
        with pytest.raises(DataLoadError, match="sütunları beklenenden farklı") as info:
            check_csv_fields(path, EXPECTED_COLUMNS["satislar"])
        assert f"Eksik: {missing}" in info.value.detail
    path.write_text("", encoding="utf-8")
    with pytest.raises(DataLoadError, match="boş"):
        load_app_data(root)


def test_cli_reports_bad_data_without_crashing(tmp_path, monkeypatch, capsys):
    """Hatalı: veri dosyasında bilinmeyen anahtar → konsol açıklayıcı mesaj verir, hata izi basmadan 1 ile çıkar."""
    root = make_dataset(tmp_path, SALES + [("I000003", "2023-01-12", "AVM01", "XXX", 1, "50.00")], STOCK)
    monkeypatch.setattr(cli, "load_app_data", lambda: load_app_data(root))
    assert cli.main() == 1
    out = capsys.readouterr().out
    assert out.startswith("Veri yüklenemedi:") and "Traceback" not in out


# ---- 7 günlük (haftalık) dönem: Pazartesi 27.02.2023 – Pazar 05.03.2023 --------------------------
WEEK_START, WEEK_END = dt.date(2023, 2, 27), dt.date(2023, 3, 5)


def _reference_week():
    """Bağımsız hesap: satislar.csv csv modülüyle okunur, ciro = adet × birim fiyat (Decimal)."""
    units = count = 0
    kurus = Decimal(0)
    by_category: dict[str, int] = {}
    with open(ROOT / "data/processed/satislar.csv", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            day = dt.date.fromisoformat(row["tarih"])
            if WEEK_START <= day <= WEEK_END:
                count += 1
                units += int(row["adet"])
                kurus += int(row["adet"]) * Decimal(row["birim_fiyat"]) * 100
                by_category[row["kategori_kodu"]] = by_category.get(row["kategori_kodu"], 0) + int(row["adet"])
    return {"islem": count, "adet": units, "ciro_kurus": int(kurus)}, by_category


def test_seven_day_range_gives_weekly_summary(app_data):
    expected, by_category = _reference_week()
    week = filter_sales(app_data.satislar, WEEK_START, WEEK_END)
    totals = sales_totals(week)
    assert {k: totals[k] for k in expected} == expected and expected["islem"] > 0
    assert week["tarih"].min().date() >= WEEK_START and week["tarih"].max().date() <= WEEK_END
    summary = summarize_by(week, "kategori", app_data.category_names)
    assert dict(zip(summary["kod"], summary["adet"])) == by_category


def test_cli_weekly_range(monkeypatch, capsys):
    expected, _ = _reference_week()
    feed = iter(["6", "27.02.2023", "05.03.2023", "1", "0"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(feed))
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "Satış dönemi: 27.02.2023 – 05.03.2023" in out
    assert format_tl(expected["ciro_kurus"]) in out
