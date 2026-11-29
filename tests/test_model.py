"""Veri modeli: anahtarlar, referans bütünlüğü, join cardinality, toplam tutarlılığı."""
import pandas as pd
import pytest

from src.data.model import (TEDARIK_SURESI_GUN, ModelIntegrityError, build_reference_tables,
                            validate_model)
from src.data.synthetic_stock import build_stock_table


def _clean():
    """Öneri formundaki örneğe benzer küçük temiz işlem tablosu (5 kombinasyon)."""
    rows = [
        ("I000001", "2023-01-01", "Books", "Kitap", 2, 1515, 3030, "Kanyon"),
        ("I000002", "2023-01-02", "Books", "Kitap", 3, 1515, 4545, "Kanyon"),
        ("I000003", "2023-01-02", "Clothing", "Giyim", 1, 30008, 30008, "Kanyon"),
        ("I000004", "2023-01-03", "Books", "Kitap", 1, 1515, 1515, "Zorlu Center"),
        ("I000005", "2023-01-03", "Clothing", "Giyim", 5, 30008, 150040, "Zorlu Center"),
        ("I000006", "2023-01-04", "Toys", "Oyuncak", 4, 3584, 14336, "Zorlu Center"),
    ]
    cols = ["fatura_no", "tarih", "kategori_kaynak", "kategori", "adet",
            "birim_fiyat_kurus", "satir_tutari_kurus", "avm"]
    return pd.DataFrame(rows, columns=cols)


@pytest.fixture
def model():
    clean = _clean()
    kategoriler, avmler, satislar = build_reference_tables(clean)
    stok, _ = build_stock_table(satislar, TEDARIK_SURESI_GUN)
    return clean, kategoriler, avmler, satislar, stok


def test_reference_tables(model):
    clean, kategoriler, avmler, satislar, stok = model
    assert list(kategoriler["kategori_kodu"]) == ["GYM", "KTP", "OYC"]
    assert dict(zip(kategoriler.kategori_kodu, kategoriler.birim_fiyat)) == {
        "GYM": "300.08", "KTP": "15.15", "OYC": "35.84"}
    assert list(avmler["ad"]) == ["Kanyon", "Zorlu Center"]
    assert list(satislar.columns) == ["satis_no", "tarih", "avm_kodu", "kategori_kodu",
                                      "adet", "birim_fiyat"]
    assert len(stok) == 5  # yalnız satışı olan kombinasyonlar (Kanyon-Oyuncak yok)


def test_validate_model_passes_and_totals_match(model):
    clean, kategoriler, avmler, satislar, stok = model
    checks = validate_model(kategoriler, avmler, satislar, stok, clean=clean)
    assert checks["toplam_adet"] == 16
    # 2x15,15 + 3x15,15 + 1x300,08 + 1x15,15 + 5x300,08 + 4x35,84 = 2034,74 TL
    assert checks["toplam_ciro_kurus"] == 203474
    assert checks["join_satir_sayisi"] == [6, 6]
    assert checks["kombinasyon_sayisi"] == 5 and checks["olasi_kombinasyon"] == 6


def test_unknown_category_code_in_sales_is_rejected(model):
    clean, kategoriler, avmler, satislar, stok = model
    bad = satislar.copy()
    bad.loc[0, "kategori_kodu"] = "XXX"
    with pytest.raises(ModelIntegrityError, match="fk_satis_kategori_eksik"):
        validate_model(kategoriler, avmler, bad, stok)


def test_sale_without_stock_row_is_rejected(model):
    clean, kategoriler, avmler, satislar, stok = model
    with pytest.raises(ModelIntegrityError, match="satis_kombinasyonu_stokta_yok"):
        validate_model(kategoriler, avmler, satislar, stok.iloc[1:])


def test_duplicate_composite_key_breaks_cardinality(model):
    clean, kategoriler, avmler, satislar, stok = model
    doubled = pd.concat([stok, stok.iloc[[0]]], ignore_index=True)
    with pytest.raises(ModelIntegrityError, match="stok_durumu: birincil anahtar"):
        validate_model(kategoriler, avmler, satislar, doubled)


def test_duplicate_category_key_rejected(model):
    clean, kategoriler, avmler, satislar, stok = model
    doubled = pd.concat([kategoriler, kategoriler.iloc[[0]]], ignore_index=True)
    with pytest.raises(ModelIntegrityError, match="kategoriler: birincil anahtar"):
        validate_model(doubled, avmler, satislar, stok)


def test_source_total_mismatch_is_detected(model):
    clean, kategoriler, avmler, satislar, stok = model
    altered = clean.copy()
    altered.loc[0, "satir_tutari_kurus"] += 1
    with pytest.raises(ModelIntegrityError, match="kaynak_ciro_esit"):
        validate_model(kategoriler, avmler, satislar, stok, clean=altered)


def test_negative_stock_is_rejected(model):
    clean, kategoriler, avmler, satislar, stok = model
    bad = stok.copy()
    bad.loc[0, "mevcut_stok"] = -1
    with pytest.raises(ModelIntegrityError, match="stok alan"):
        validate_model(kategoriler, avmler, satislar, bad)


def test_unknown_source_category_rejected():
    clean = _clean()
    clean.loc[0, "kategori_kaynak"] = "Stationery"
    with pytest.raises(ModelIntegrityError, match="Tanımsız kategori"):
        build_reference_tables(clean)
