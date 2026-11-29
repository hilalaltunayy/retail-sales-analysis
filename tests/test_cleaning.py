"""Temizleme kuralları için normal, sınır ve hatalı veri testleri."""
import pandas as pd
import pytest

from src.data.cleaning import RAW_COLUMNS, SchemaError, clean_transactions, validate_schema
from src.utils.money import tl_text_to_kurus

GOOD = ["I100001", "C100001", "Female", "30", "Clothing", "5", "1500.4", "Cash", "5/8/2022", "Kanyon"]


def make_raw(*rows):
    return pd.DataFrame([list(r) for r in rows], columns=RAW_COLUMNS)


def variant(**changes):
    row = dict(zip(RAW_COLUMNS, GOOD))
    row.update(changes)
    return [row[c] for c in RAW_COLUMNS]


def test_price_is_line_total_not_unit_price():
    clean, quarantine, _ = clean_transactions(make_raw(GOOD))
    assert quarantine.empty
    row = clean.iloc[0]
    assert row["satir_tutari_kurus"] == 150040          # 1500,40 TL satır toplamı
    assert row["birim_fiyat_kurus"] == 30008            # 300,08 TL birim fiyat
    assert row["tarih"] == "2022-08-05"                 # gün/ay/yıl
    assert row["kategori"] == "Giyim"


@pytest.mark.parametrize("changes,reason", [
    ({"quantity": "-2"}, "adet_sifir_veya_negatif"),
    ({"quantity": "0"}, "adet_sifir_veya_negatif"),
    ({"quantity": "iki"}, "adet_sayi_degil"),
    ({"price": "abc"}, "tutar_sayi_degil"),
    ({"price": "-10"}, "tutar_sifir_veya_negatif"),
    ({"price": "1500.41"}, "tutar_adede_tam_bolunmuyor"),
    ({"price": "10.005"}, "tutar_sayi_degil"),
    ({"invoice_date": "31/02/2022"}, "tarih_takvimde_yok"),
    ({"invoice_date": "2022-08-05"}, "tarih_bicimi_gecersiz"),
    ({"category": "Stationery"}, "bilinmeyen_kategori"),
    ({"invoice_no": "X1"}, "gecersiz_fatura_no"),
    ({"shopping_mall": "   "}, "avm_bos"),
])
def test_invalid_rows_go_to_quarantine(changes, reason):
    clean, quarantine, log = clean_transactions(make_raw(variant(**changes)))
    assert clean.empty and len(quarantine) == 1
    assert reason in quarantine.iloc[0]["karantina_nedeni"]
    assert log["quarantine_reasons"][reason] == 1


def test_boundary_values_are_accepted():
    rows = [variant(invoice_no="I100002", quantity="1", price="300.08", invoice_date="29/02/2024"),
            variant(invoice_no="I100003", invoice_date="1/1/2021"),
            variant(invoice_no="I100004", category="  Clothing ")]  # kırpılır
    clean, quarantine, log = clean_transactions(make_raw(*rows))
    assert len(clean) == 3 and quarantine.empty
    assert log["rules"][0]["affected_cells"] == 1


def test_duplicates_are_quarantined_not_silently_dropped():
    other = variant(invoice_no="I100009")
    same_invoice = variant(quantity="1", price="300.08")
    clean, quarantine, _ = clean_transactions(make_raw(GOOD, GOOD, same_invoice, other))
    assert len(clean) == 2
    assert sorted(quarantine["karantina_nedeni"]) == ["fatura_no_tekrari", "tam_satir_kopyasi"]


def test_missing_column_raises_schema_error():
    with pytest.raises(SchemaError):
        validate_schema(make_raw(GOOD).drop(columns=["price"]))


def test_cleaning_is_deterministic_and_does_not_mutate_input():
    raw = make_raw(GOOD, variant(invoice_no="I100002", quantity="2", price="600.16"))
    snapshot = raw.copy()
    first, _, _ = clean_transactions(raw)
    second, _, _ = clean_transactions(raw)
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(raw, snapshot)


def test_money_parsing_avoids_float_error():
    assert tl_text_to_kurus("0.1") + tl_text_to_kurus("0.2") == tl_text_to_kurus("0.3")
    assert tl_text_to_kurus("1050") == 105000
