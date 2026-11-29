"""Stok analizleri: durum sınıflandırması, sipariş miktarı, regresyon sayıları, satış/stok ayrımı."""
import pandas as pd
import pytest

from src.analysis.sales import filter_sales, sales_totals
from src.analysis.stock import (classify_status, filter_stock, intervention_list, reorder_by_category,
                                reorder_quantity, status_counts)


@pytest.mark.parametrize("current,rop,expected", [
    (0, 12, "Tükendi"), (0, 0, "Tükendi"),        # sıfır her zaman Tükendi
    (1, 12, "Kritik"), (12, 12, "Kritik"),        # eşitlik kritik
    (13, 12, "Normal"),
])
def test_classify_status_is_mutually_exclusive(current, rop, expected):
    assert classify_status(current, rop) == expected


@pytest.mark.parametrize("args", [(-1, 5), (5, -1)])
def test_classify_rejects_negative(args):
    with pytest.raises(ValueError):
        classify_status(*args)


@pytest.mark.parametrize("current,rop,target,expected", [
    (12, 12, 16, 4),      # Cevahir AVM – Kitap örneği
    (0, 17, 25, 25),      # tükenmiş: hedefin tamamı
    (13, 12, 16, 0),      # normal: sipariş yok
    (5, 5, 5, 0),         # eşik = hedef = stok
])
def test_reorder_quantity(current, rop, target, expected):
    assert reorder_quantity(current, rop, target) == expected


@pytest.mark.parametrize("args", [(-1, 5, 10), (1, 11, 10), (1, 5, -2)])
def test_reorder_rejects_invalid(args):
    with pytest.raises(ValueError):
        reorder_quantity(*args)


def test_regression_status_counts(app_data):
    counts = status_counts(app_data.stok)
    assert counts == {"Tükendi": 8, "Kritik": 24, "Normal": 48, "Müdahale": 32, "Toplam": 80}


def test_cevahir_kitap_example(app_data):
    row = app_data.stok[(app_data.stok["avm_adi"] == "Cevahir AVM")
                        & (app_data.stok["kategori_adi"] == "Kitap")].iloc[0]
    assert (row["mevcut_stok"], row["kritik_esik"], row["hedef_stok"]) == (12, 12, 16)
    assert row["durum"] == "Kritik" and row["onerilen_siparis"] == 4


def test_every_row_follows_rules(app_data):
    stock = app_data.stok
    assert ((stock["durum"] == "Tükendi") == (stock["mevcut_stok"] == 0)).all()
    normal = stock[stock["durum"] == "Normal"]
    assert (normal["mevcut_stok"] > normal["kritik_esik"]).all() and (normal["onerilen_siparis"] == 0).all()
    needs = stock[stock["mudahale"]]
    assert (needs["onerilen_siparis"] == needs["hedef_stok"] - needs["mevcut_stok"]).all()
    assert stock["stok_tarihi"].nunique() == 1 and stock["stok_tarihi"].iloc[0] == "2023-03-09"


def test_sales_date_filter_does_not_touch_stock(app_data):
    before = app_data.stok.copy()
    sales = filter_sales(app_data.satislar, "2022-01-01", "2022-01-31", ["AVM01"])
    sales_totals(sales)
    pd.testing.assert_frame_equal(app_data.stok, before)
    assert status_counts(app_data.stok)["Müdahale"] == 32


def test_filter_stock_by_mall_category_and_status(app_data):
    one = filter_stock(app_data.stok, ["AVM01"], ["KTP"])
    assert len(one) == 1
    assert len(filter_stock(app_data.stok, ["AVM01"])) == 8
    assert len(filter_stock(app_data.stok, kategori_kodlari=["KTP"])) == 10
    assert len(filter_stock(app_data.stok, durumlar=["Tükendi"])) == 8
    assert filter_stock(app_data.stok, avm_kodlari=[]).empty
    with pytest.raises(ValueError):
        filter_stock(app_data.stok, durumlar=["Bilinmiyor"])


def test_intervention_list_order(app_data):
    needs = intervention_list(app_data.stok)
    assert len(needs) == 32
    assert list(needs["durum"][:8]) == ["Tükendi"] * 8
    critical = needs[needs["durum"] == "Kritik"]["onerilen_siparis"].tolist()
    assert critical == sorted(critical, reverse=True)


def test_reorder_by_category_sums_within_category(app_data):
    needs = intervention_list(app_data.stok)
    by_cat = reorder_by_category(needs)
    assert by_cat["onerilen_siparis"].sum() == needs["onerilen_siparis"].sum() == 1_392
    assert by_cat["kategori_kodu"].is_unique
