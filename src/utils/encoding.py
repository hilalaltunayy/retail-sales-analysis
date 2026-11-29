"""Türkçe karakter ve dosya kodlaması yardımcıları.

Kurallar (ayrıntı: docs/DATA_QUALITY_REPORT.md, "Encoding" bölümü):
- Makine tarafından okunan CSV: UTF-8 (BOM yok), ayraç ",", ondalık ".".
- Kullanıcıya/Excel'e verilen CSV: UTF-8-SIG (BOM'lu), ayraç ";", ondalık ",".
- Hiçbir yerde errors="ignore" / "replace" kullanılmaz; hata görünür olmalı.
"""
from __future__ import annotations

import sys
import unicodedata

MACHINE_CSV_ENCODING = "utf-8"
EXCEL_CSV_ENCODING = "utf-8-sig"
TURKISH_CHARS = "ÇçĞğİıÖöŞşÜü₺"

# UTF-8 baytları yanlışlıkla cp1252/latin-1 ile çözüldüğünde ortaya çıkan
# tipik mojibake dizileri (ör. "ş" -> "ÅŸ", "ü" -> "Ã¼").
MOJIBAKE_MARKERS = ("Ã", "Ä±", "Ä°", "ÅŸ", "Åž", "Ä\u009f", "â‚º", "\N{REPLACEMENT CHARACTER}")

_TR_UPPER = str.maketrans({"i": "İ", "ı": "I"})
_TR_LOWER = str.maketrans({"I": "ı", "İ": "i"})


def configure_utf8_stdout() -> None:
    """Windows konsolunda (cp1254/cp857) ₺ gibi karakterler yazdırılırken
    UnicodeEncodeError oluşmasını engeller."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and stream.encoding.lower() != "utf-8":
            stream.reconfigure(encoding="utf-8")


def tr_upper(text: str) -> str:
    """Türkçe kurallarına göre büyük harf: 'i' -> 'İ', 'ı' -> 'I'."""
    return text.translate(_TR_UPPER).upper()


def tr_lower(text: str) -> str:
    """Türkçe kurallarına göre küçük harf: 'I' -> 'ı', 'İ' -> 'i'."""
    return text.translate(_TR_LOWER).lower()


def normalize_nfc(text: str) -> str:
    """Birleşik (NFD) yazılmış harfleri tek kod noktasına (NFC) çevirir."""
    return unicodedata.normalize("NFC", text)


def find_suspicious_text(text: str) -> list[str]:
    """Metinde mojibake veya replacement character işaretlerini döndürür."""
    return [marker for marker in MOJIBAKE_MARKERS if marker in text]


def sniff_file_encoding(path) -> dict:
    """Dosyanın baytlarını inceler: BOM, ASCII olup olmadığı, UTF-8 geçerliliği."""
    raw = open(path, "rb").read()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    non_ascii = sum(1 for b in raw if b > 127)
    try:
        text = raw.decode("utf-8-sig")
        utf8_valid = True
    except UnicodeDecodeError:
        text = ""
        utf8_valid = False
    return {
        "bytes": len(raw),
        "utf8_bom": has_bom,
        "non_ascii_bytes": non_ascii,
        "utf8_valid": utf8_valid,
        "suspicious_markers": find_suspicious_text(text),
        "crlf_line_endings": b"\r\n" in raw,
    }
