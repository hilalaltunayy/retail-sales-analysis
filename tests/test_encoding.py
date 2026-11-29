"""Türkçe karakter / encoding testleri (round-trip, harf dönüşümü, mojibake)."""
import pandas as pd
import pytest

from src.utils.encoding import (EXCEL_CSV_ENCODING, MACHINE_CSV_ENCODING, TURKISH_CHARS,
                                find_suspicious_text, normalize_nfc, sniff_file_encoding,
                                tr_lower, tr_upper)
from src.utils.money import format_tl

SAMPLE = pd.DataFrame({
    "urun_kodu": ["KRT-001", "KRT-002", "KRT-003"],
    "ad": ["Çizgili Defter", "Kurşun Kalem (İğne Uçlu)", "Öğrenci Çantası Şık Ürün"],
    "kategori": ["Kırtasiye", "Yazı Gereçleri", "Çanta ve Aksesuar"],
    "not": ["ığüşöç ĞÜŞİÖÇ", "fiyat ₺", TURKISH_CHARS],
})


@pytest.mark.parametrize("encoding,sep,expect_bom", [
    (MACHINE_CSV_ENCODING, ",", False),
    (EXCEL_CSV_ENCODING, ";", True),
])
def test_csv_round_trip_preserves_turkish_text(tmp_path, encoding, sep, expect_bom):
    path = tmp_path / "ornek.csv"
    SAMPLE.to_csv(path, index=False, encoding=encoding, sep=sep)
    back = pd.read_csv(path, encoding=encoding, sep=sep)
    pd.testing.assert_frame_equal(back, SAMPLE)
    info = sniff_file_encoding(path)
    assert info["utf8_bom"] is expect_bom
    assert info["utf8_valid"] and not info["suspicious_markers"]


def test_bom_handling_differs_between_pandas_and_csv_module(tmp_path):
    """pandas BOM'u 'utf-8' ile de atlar; standart csv modülü atlamaz.

    Bu nedenle csv modülüyle okunan kullanıcı dosyaları 'utf-8-sig' ile açılmalıdır.
    """
    import csv

    path = tmp_path / "bom.csv"
    SAMPLE.to_csv(path, index=False, encoding=EXCEL_CSV_ENCODING)
    assert pd.read_csv(path, encoding="utf-8").columns[0] == "urun_kodu"
    with open(path, encoding="utf-8", newline="") as f:
        assert next(csv.reader(f))[0] == "﻿urun_kodu"
    with open(path, encoding="utf-8-sig", newline="") as f:
        assert next(csv.reader(f))[0] == "urun_kodu"


def test_cp1254_cannot_store_lira_sign():
    """Windows-1254 Türkçe harfleri taşır ama ₺ işaretini taşıyamaz -> UTF-8 zorunlu."""
    "ÇçĞğİıÖöŞşÜü".encode("cp1254")  # hata vermemeli
    with pytest.raises(UnicodeEncodeError):
        "₺".encode("cp1254")


def test_turkish_case_conversion():
    assert "istanbul".upper() == "ISTANBUL"  # Python varsayılanı: Türkçe için yanlış
    assert tr_upper("istanbul ılık") == "İSTANBUL ILIK"
    assert tr_lower("IŞIK İZİ") == "ışık izi"
    assert tr_lower(tr_upper("çiğdem ışıl")) == "çiğdem ışıl"


def test_nfc_normalization_merges_combining_marks():
    decomposed = "Şi̇"  # S + birleşik çengel, i + birleşik nokta
    assert normalize_nfc("Ş") == "Ş"
    assert len(normalize_nfc(decomposed)) < len(decomposed)


def test_mojibake_is_detected():
    broken = "Şişli Çarşı ₺".encode("utf-8").decode("cp1252", errors="strict")
    assert find_suspicious_text(broken)
    assert find_suspicious_text("Şişli Çarşı ₺") == []
    replacement = "\N{REPLACEMENT CHARACTER}"
    assert find_suspicious_text("bozuk " + replacement) == [replacement]


@pytest.mark.parametrize("kurus,text", [
    (16000, "160,00 ₺"), (123456789, "1.234.567,89 ₺"), (5, "0,05 ₺"), (-150040, "-1.500,40 ₺"),
])
def test_format_tl(kurus, text):
    assert format_tl(kurus) == text
