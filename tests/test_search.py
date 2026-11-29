"""Türkçe akıllı arama: normalizasyon, çok kelime (VE), kısmi eşleşme, durum semantiği, performans."""
import time

import pandas as pd
import pytest

from src.utils.search import build_search_index, match_mask, normalize_text, search_frame, tokenize


@pytest.mark.parametrize("text,expected", [
    ("Tükendi", "tukendi"), ("İSTİNYE  Park", "istinye park"), ("IŞIK", "isik"),
    ("Yiyecek ve İçecek", "yiyecek ve icecek"), ("  çok   boşluk ", "cok bosluk"),
    ("Şekerci", "sekerci"),            # birleşik çengel (NFD) normalize edilir
    ("ＦＯＲＵＭ", "forum"),                 # tam genişlikli harfler (NFKC)
    (None, ""),
])
def test_normalize_text(text, expected):
    assert normalize_text(text) == expected


def test_tokenize():
    assert tokenize("  Cevahir   KİTAP ") == ["cevahir", "kitap"]
    assert tokenize("   ") == []


@pytest.fixture
def stock_like():
    return pd.DataFrame({
        "avm_adi": ["Cevahir AVM", "Cevahir AVM", "Forum Istanbul", "Istinye Park", "Mall of Istanbul"],
        "kategori_adi": ["Kitap", "Giyim", "Giyim", "Kozmetik", "Kozmetik"],
        "durum": ["Kritik", "Normal", "Tükendi", "Kritik", "Normal"],
        "kritik_esik": [12, 91, 17, 40, 60],
    })


@pytest.mark.parametrize("query,expected", [
    ("kritik", [0, 3]),                     # yalnız durumu Kritik olanlar
    ("tükendi", [2]), ("tukendi", [2]), ("TÜKENDİ", [2]),
    ("park", [3]), ("istinye", [3]), ("İSTİNYE", [3]),
    ("cevahir kitap", [0]), ("forum giyim", [2]), ("kozmetik kritik", [3]),
    ("istanbul tükendi", [2]), ("istanbul", [2, 4]),
    ("giy", [1, 2]),                        # kısmi eşleşme
    ("zzz", []), ("", [0, 1, 2, 3, 4]),
])
def test_search_semantics(stock_like, query, expected):
    index = build_search_index(stock_like, ["avm_adi", "kategori_adi", "durum"])
    assert list(stock_like.index[match_mask(index, query)]) == expected


def test_column_headers_are_not_searched(stock_like):
    """'kritik' sorgusu 'kritik_esik' SÜTUN ADI yüzünden Normal satırları getirmez."""
    result = search_frame(stock_like, "kritik", ["avm_adi", "kategori_adi", "durum"])
    assert set(result["durum"]) == {"Kritik"}


def test_search_on_real_data(app_data):
    stock = app_data.stok
    index = build_search_index(stock, ["avm_adi", "kategori_adi", "durum"])
    assert match_mask(index, "kritik").sum() == 24
    assert match_mask(index, "tukendi").sum() == 8
    assert match_mask(index, "cevahir kitap").sum() == 1
    assert stock[match_mask(index, "istanbul tükendi")]["avm_adi"].tolist() == ["Forum Istanbul"]


def test_search_is_fast_on_99k_rows(app_data):
    sales = app_data.satislar
    start = time.perf_counter()
    index = build_search_index(sales, ["avm_adi", "kategori_adi", "satis_no"])
    build_s = time.perf_counter() - start
    timings = []
    for query in ("kanyon", "forum giyim", "i100473", "zzz"):
        start = time.perf_counter()
        mask = match_mask(index, query)
        timings.append(time.perf_counter() - start)
    assert mask.sum() == 0
    assert build_s < 2.0 and max(timings) < 0.5       # her tuşta pahalı Python döngüsü yok
