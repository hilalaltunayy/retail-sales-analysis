"""Bağımsız referans denetimi.

Referans değerler üretim kodu (src/) KULLANILMADAN, ham Kaggle dosyasından standart `csv` modülü,
`decimal` ve sade Python döngüleriyle yeniden hesaplanır; sonra uygulamanın sonuçlarıyla (analiz
fonksiyonları, konsol çıktısı, CSV ve XLSX raporları) karşılaştırılır.
"""
import csv
import datetime as dt
import math
import statistics
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "customer_shopping_data.csv"
STOCK = ROOT / "data" / "synthetic" / "stok_durumu.csv"
LEAD = {"YIC": 3, "KTP": 7, "KZM": 7, "GYM": 10, "AYK": 10, "OYC": 10, "HDY": 14, "TKN": 14}
CODE = {"Books": "KTP", "Clothing": "GYM", "Cosmetics": "KZM", "Food & Beverage": "YIC", "Shoes": "AYK",
        "Souvenir": "HDY", "Technology": "TKN", "Toys": "OYC"}


@pytest.fixture(scope="module")
def ref():
    """Ham dosyadan bağımsız hesap: price = satır toplamı (kuruş, Decimal)."""
    rows = []
    with open(RAW, encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            day, month, year = (int(x) for x in r["invoice_date"].split("/"))
            rows.append({"mall": r["shopping_mall"], "cat": r["category"], "qty": int(r["quantity"]),
                         "kurus": int(Decimal(r["price"]) * 100), "date": dt.date(year, month, day),
                         "price_text": r["price"]})
    malls = sorted({r["mall"] for r in rows})
    mall_code = {m: f"AVM{i:02d}" for i, m in enumerate(malls, start=1)}
    for r in rows:
        r["combo"] = (mall_code[r["mall"]], CODE[r["cat"]])
    return {"rows": rows, "mall_code": mall_code}


def test_price_semantics_and_integer_kurus(ref):
    unit = defaultdict(set)
    for r in ref["rows"]:
        assert r["kurus"] % r["qty"] == 0               # satır toplamı adede tam bölünür
        unit[r["cat"]].add(r["kurus"] // r["qty"])
        assert Decimal(r["price_text"]) * 100 == r["kurus"]   # kuruş kaybı yok
    assert all(len(v) == 1 for v in unit.values())       # kategori başına tek birim fiyat


def test_totals_match_application(ref, app_data):
    from src.analysis.sales import sales_totals
    revenue = sum(r["kurus"] for r in ref["rows"])
    units = sum(r["qty"] for r in ref["rows"])
    assert (revenue, units, len(ref["rows"])) == (6_855_136_591, 298_712, 99_457)
    totals = sales_totals(app_data.satislar)
    assert totals["ciro_kurus"] == revenue and totals["adet"] == units and totals["islem"] == len(ref["rows"])
    expected_avg = int((Decimal(revenue) / len(ref["rows"])).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))
    assert totals["ortalama_islem_kurus"] == expected_avg == 68_926


def test_category_and_mall_totals(ref, app_data):
    from src.analysis.sales import summarize_by
    by_cat, by_mall = defaultdict(int), defaultdict(int)
    for r in ref["rows"]:
        by_cat[CODE[r["cat"]]] += r["kurus"]
        by_mall[ref["mall_code"][r["mall"]]] += r["kurus"]
    app_cat = dict(zip(*summarize_by(app_data.satislar, "kategori")[["kod", "ciro_kurus"]].T.values))
    app_mall = dict(zip(*summarize_by(app_data.satislar, "avm")[["kod", "ciro_kurus"]].T.values))
    assert app_cat == dict(by_cat) and app_mall == dict(by_mall)


def test_filtered_scenario_forum_giyim(ref, app_data):
    """Manuel testteki Forum Istanbul + Giyim: 5.239 adet, 1.729 işlem; ciro kuruş kaybı olmadan 1.572.119,12."""
    from src.analysis.sales import filter_sales, sales_totals
    subset = [r for r in ref["rows"] if r["mall"] == "Forum Istanbul" and r["cat"] == "Clothing"]
    units, revenue = sum(r["qty"] for r in subset), sum(r["kurus"] for r in subset)
    assert (units, len(subset), revenue) == (5_239, 1_729, 157_211_912)
    totals = sales_totals(filter_sales(app_data.satislar, kombolar={("AVM03", "GYM")}))
    assert (totals["adet"], totals["islem"], totals["ciro_kurus"]) == (units, len(subset), revenue)


def test_period_boundaries(ref, app_data):
    from src.analysis.sales import filter_sales
    dates = [r["date"] for r in ref["rows"]]
    assert (min(dates), max(dates)) == (dt.date(2021, 1, 1), dt.date(2023, 3, 8))
    inside = sum(1 for d in dates if dt.date(2022, 1, 1) <= d <= dt.date(2022, 1, 31))
    assert len(filter_sales(app_data.satislar, "2022-01-01", "2022-01-31")) == inside
    march = {d for d in dates if d.year == 2023 and d.month == 3}
    assert len(march) == 8                               # Mart 2023 kısmi: 8 gün


def test_synthetic_stock_recomputed_independently(ref):
    """Talep (satışsız günler 0), SS, ROP, S ve durum/sipariş sade Python ile yeniden hesaplanır."""
    last = max(r["date"] for r in ref["rows"])
    window = [last - dt.timedelta(days=i) for i in range(89, -1, -1)]
    daily = defaultdict(int)
    for r in ref["rows"]:
        if r["date"] >= window[0]:
            daily[(r["combo"], r["date"])] += r["qty"]
    with open(STOCK, encoding="utf-8", newline="") as handle:
        stock = list(csv.DictReader(handle))
    assert len(stock) == 80 and {s["stok_tarihi"] for s in stock} == {(last + dt.timedelta(days=1)).isoformat()}
    counts, orders_out, orders_total = defaultdict(int), 0, 0
    for s in stock:
        combo = (s["avm_kodu"], s["kategori_kodu"])
        series = [daily.get((combo, d), 0) for d in window]           # satışsız gün = 0
        mean, std = sum(series) / 90, statistics.stdev(series)
        lead = LEAD[s["kategori_kodu"]]
        ss = math.ceil(1.65 * std * math.sqrt(lead))
        rop = math.ceil(mean * lead) + ss
        target = math.ceil(mean * (lead + 7)) + ss
        assert (int(s["guvenlik_stogu"]), int(s["kritik_esik"]), int(s["hedef_stok"])) == (ss, rop, target), combo
        assert int(s["pencere_toplam_adet"]) == sum(series)
        assert int(s["pencere_satis_gunu"]) == sum(1 for v in series if v > 0)
        current = int(s["mevcut_stok"])
        status = "Tükendi" if current == 0 else ("Kritik" if current <= rop else "Normal")
        counts[status] += 1
        order = target - current if current <= rop else 0
        orders_total += order
        orders_out += order if status == "Tükendi" else 0
    assert dict(counts) == {"Normal": 48, "Kritik": 24, "Tükendi": 8}
    assert orders_total == 1_392 and orders_out == 470


def test_threshold_equality_case():
    with open(STOCK, encoding="utf-8", newline="") as handle:
        equal = [s for s in csv.DictReader(handle) if s["mevcut_stok"] == s["kritik_esik"]]
    assert len(equal) == 8                                 # "esik_esit" senaryosu
    cevahir_kitap = [s for s in equal if (s["avm_kodu"], s["kategori_kodu"]) == ("AVM01", "KTP")][0]
    assert int(cevahir_kitap["hedef_stok"]) - int(cevahir_kitap["mevcut_stok"]) == 4


def test_app_stock_matches_reference_counts(app_data):
    from src.analysis.stock import status_counts
    counts = status_counts(app_data.stok)
    assert (counts["Normal"], counts["Kritik"], counts["Tükendi"], counts["Müdahale"]) == (48, 24, 8, 32)
    out = app_data.stok[app_data.stok["durum"] == "Tükendi"]["onerilen_siparis"].sum()
    assert int(app_data.stok["onerilen_siparis"].sum()) == 1_392 and int(out) == 470


def test_outputs_are_consistent_across_cli_csv_xlsx(app_data, tmp_path, monkeypatch, capsys):
    """Aynı sayılar CLI ekranında, CSV'de ve XLSX'te görünür."""
    from openpyxl import load_workbook

    from src import cli
    from src.reporting.exports import read_report_csv
    from src.reporting.service import export_reports
    answers = iter(["1", "0"])
    monkeypatch.setattr("builtins.input", lambda _p="": next(answers))
    cli.main()
    out = capsys.readouterr().out
    assert "68.551.365,91 ₺" in out and "298.712" in out and "99.457" in out
    export_reports(app_data, tmp_path, ["genel", "kritik"], formats=("csv", "xlsx"))
    general = read_report_csv(tmp_path / "genel_satis_raporu.csv").set_index("Gösterge")["Değer"]
    assert Decimal(str(general["Toplam ciro"])) == Decimal("68551365.91")
    ws = load_workbook(tmp_path / "satis_stok_raporlari.xlsx")["Genel Satış"]
    xlsx = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(5, ws.max_row + 1)}
    assert xlsx["Toplam ciro"] == pytest.approx(68_551_365.91) and xlsx["Satılan adet"] == 298_712
    critical = read_report_csv(tmp_path / "kritik_stok_raporu.csv")
    assert int(critical["Önerilen sipariş (adet)"].sum()) == 1_392
    assert int(critical[critical["Durum"] == "Tükendi"]["Önerilen sipariş (adet)"].sum()) == 470
