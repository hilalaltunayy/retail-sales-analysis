"""Satış analizleri: gerçek veri regresyon değerleri + elle doğrulanabilir küçük örnekler."""
import datetime as dt

import pandas as pd
import pytest

from src.analysis.sales import (average_transaction_kurus, filter_sales, period_summary, rank, sales_totals,
                                summarize_by)

# ---- Aşama 1'de doğrulanmış regresyon referansları
TOTAL_REVENUE_KURUS = 6_855_136_591   # 68.551.365,91 TL
TOTAL_UNITS = 298_712
TOTAL_TRANSACTIONS = 99_457


def test_regression_totals(app_data):
    totals = sales_totals(app_data.satislar)
    assert totals["ciro_kurus"] == TOTAL_REVENUE_KURUS
    assert totals["adet"] == TOTAL_UNITS
    assert totals["islem"] == TOTAL_TRANSACTIONS
    assert totals["ortalama_islem_kurus"] == 68_926  # 689,26 TL (yarım-yukarı yuvarlama)


def test_revenue_uses_line_totals_not_price_times_quantity(app_data):
    sales = app_data.satislar
    assert (sales["satir_tutari_kurus"] == sales["adet"] * sales["birim_fiyat_kurus"]).all()
    wrong = int((sales["satir_tutari_kurus"] * sales["adet"]).sum())  # kaynak price × adet hatası
    assert wrong != TOTAL_REVENUE_KURUS


@pytest.mark.parametrize("group,expected_rows", [("kategori", 8), ("avm", 10)])
def test_group_totals_equal_overall_totals(app_data, group, expected_rows):
    summary = summarize_by(app_data.satislar, group)
    assert len(summary) == expected_rows
    assert summary["ciro_kurus"].sum() == TOTAL_REVENUE_KURUS
    assert summary["adet"].sum() == TOTAL_UNITS
    assert summary["islem"].sum() == TOTAL_TRANSACTIONS
    assert summary["ciro_payi"].sum() == pytest.approx(1.0)


def test_known_category_values(app_data):
    summary = summarize_by(app_data.satislar, "kategori").set_index("kod")
    assert summary.loc["GYM", "adet"] == 103_558
    assert summary.loc["GYM", "ciro_kurus"] == 3_107_568_464
    assert summary.loc["TKN", "ciro_kurus"] == 1_577_205_000


def test_mall_category_combination_filter(app_data):
    sub = filter_sales(app_data.satislar, avm_kodlari=["AVM05"], kategori_kodlari=["KTP"])
    assert set(sub["avm_kodu"]) == {"AVM05"} and set(sub["kategori_kodu"]) == {"KTP"}
    cross = app_data.satislar.groupby(["avm_kodu", "kategori_kodu"])["adet"].sum()
    assert sub["adet"].sum() == cross.loc[("AVM05", "KTP")]
    # 80 kombinasyonun toplamı genel toplama eşit
    assert cross.sum() == TOTAL_UNITS and len(cross) == 80


def test_date_range_is_inclusive_on_both_ends(app_data):
    day = app_data.satislar[app_data.satislar["tarih"] == pd.Timestamp("2022-06-15")]
    same_day = filter_sales(app_data.satislar, "2022-06-15", "2022-06-15")
    assert len(same_day) == len(day) > 0
    first_day = filter_sales(app_data.satislar, start=dt.date(2021, 1, 1), end=dt.date(2021, 1, 1))
    last_day = filter_sales(app_data.satislar, start="2023-03-08", end="2023-03-08")
    assert len(first_day) > 0 and len(last_day) > 0
    full = filter_sales(app_data.satislar, "2021-01-01", "2023-03-08")
    assert len(full) == TOTAL_TRANSACTIONS


def test_empty_filter_results_do_not_crash(app_data):
    outside = filter_sales(app_data.satislar, "2024-01-01", "2024-12-31")
    assert outside.empty
    totals = sales_totals(outside)
    assert totals == {"ciro_kurus": 0, "adet": 0, "islem": 0, "ortalama_islem_kurus": 0}
    assert summarize_by(outside, "kategori").empty
    with_zero_rows = summarize_by(outside, "kategori", app_data.category_names)
    assert len(with_zero_rows) == 8 and with_zero_rows["ciro_kurus"].sum() == 0
    assert period_summary(outside, "M").empty
    assert filter_sales(app_data.satislar, avm_kodlari=[]).empty


def test_invalid_inputs_raise(app_data):
    with pytest.raises(ValueError):
        filter_sales(app_data.satislar, "2023-01-02", "2023-01-01")
    with pytest.raises(ValueError):
        summarize_by(app_data.satislar, "urun")
    summary = summarize_by(app_data.satislar, "kategori")
    with pytest.raises(ValueError):
        rank(summary, "fiyat")
    with pytest.raises(ValueError):
        rank(summary, "adet", n=0)
    with pytest.raises(ValueError):
        period_summary(app_data.satislar, "W")
    with pytest.raises(ValueError):
        average_transaction_kurus(-1, 3)


def test_rank_top_and_bottom(app_data):
    summary = summarize_by(app_data.satislar, "kategori")
    assert rank(summary, "adet", n=1).iloc[0]["ad"] == "Giyim"
    assert rank(summary, "adet", ascending=True, n=1).iloc[0]["ad"] == "Hediyelik Eşya"
    assert list(rank(summary, "ciro_kurus", n=3)["ad"]) == ["Giyim", "Ayakkabı", "Teknoloji"]


def test_rank_ties_are_deterministic():
    summary = pd.DataFrame({"kod": ["B", "A", "C"], "ad": ["b", "a", "c"], "adet": [5, 5, 1],
                            "islem": [1, 1, 1], "ciro_kurus": [10, 10, 2]})
    assert list(rank(summary, "adet")["kod"]) == ["A", "B", "C"]


def test_average_transaction_rounding():
    assert average_transaction_kurus(1000, 3) == 333    # 333,33 -> 333
    assert average_transaction_kurus(1001, 2) == 501    # 500,5 -> 501 (yarım yukarı)
    assert average_transaction_kurus(0, 0) == 0


def test_hand_checked_small_example():
    """Öneri formundaki örnek: 2 × 50 TL + 3 × 20 TL = 160 TL."""
    sales = pd.DataFrame({
        "satis_no": ["S1", "S2"], "tarih": pd.to_datetime(["2023-01-01", "2023-01-02"]),
        "avm_kodu": ["AVM01", "AVM01"], "avm_adi": ["X", "X"], "kategori_kodu": ["A", "B"],
        "kategori_adi": ["A", "B"], "adet": [2, 3], "birim_fiyat_kurus": [5000, 2000],
    })
    sales["satir_tutari_kurus"] = sales["adet"] * sales["birim_fiyat_kurus"]
    totals = sales_totals(sales)
    assert totals["ciro_kurus"] == 16_000 and totals["adet"] == 5 and totals["islem"] == 2
    assert totals["ortalama_islem_kurus"] == 8_000


def test_period_summary_zero_fill_and_partial_flag(app_data):
    monthly = period_summary(app_data.satislar, "M")
    assert len(monthly) == 27 and monthly["ciro_kurus"].sum() == TOTAL_REVENUE_KURUS
    last = monthly.iloc[-1]
    assert str(last["donem"]) == "2023-03" and last["kismi"] and last["kapsanan_gun"] == 8
    assert not monthly.iloc[:-1]["kismi"].any()
    yearly = period_summary(app_data.satislar, "Y")
    assert list(yearly["adet"]) == [136_096, 137_147, 25_469]
    # Satış olmayan ay 0 ile görünür
    sparse = filter_sales(app_data.satislar, "2022-01-01", "2022-01-31")
    padded = period_summary(sparse, "M", "2021-12-01", "2022-02-28")
    assert list(padded["adet"])[0] == 0 and list(padded["adet"])[2] == 0
