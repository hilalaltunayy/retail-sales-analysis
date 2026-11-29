"""Kullanıcıya gösterilen Türkçe sayı, para ve tarih biçimleri.

Makine tarafından okunan dosyalardaki biçim (ISO tarih, nokta ondalık) burada DEĞİŞMEZ;
bu fonksiyonlar yalnızca ekran, konsol ve kullanıcı raporları içindir.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from src.utils.money import format_tl  # noqa: F401  (tek yerden dışa açılır)


def format_int(value: int) -> str:
    """298712 -> '298.712'."""
    return f"{int(value):,}".replace(",", ".")


def format_decimal(value: float, digits: int = 1) -> str:
    """12.5 -> '12,5' (binlik ayırıcı nokta, ondalık virgül)."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "§").replace(".", ",").replace("§", ".")


def format_percent(value: float, digits: int = 1) -> str:
    """0.453 -> '%45,3' (Türkçe yazımda yüzde işareti başa gelir)."""
    return "%" + format_decimal(value * 100, digits)


def format_date(value) -> str:
    """Tarihi '08.03.2023' biçimine çevirir (str ISO, date veya Timestamp kabul eder)."""
    if isinstance(value, str):
        value = dt.date.fromisoformat(value)
    if isinstance(value, pd.Timestamp):
        value = value.date()
    return value.strftime("%d.%m.%Y")


_SCALES = ((1e9, "milyar"), (1e6, "milyon"), (1e3, "bin"))


def _compact(value: float) -> str | None:
    for limit, word in _SCALES:
        if abs(value) >= limit:
            scaled = value / limit
            digits = 0 if abs(scaled) >= 100 or float(scaled).is_integer() else 1
            return f"{format_decimal(scaled, digits)} {word}"
    return None


def compact_tl(kurus: int) -> str:
    """Grafik ekseni için anlaşılır kısa para: 68.551.365,91 ₺ -> '68,6 milyon ₺', 60.000.000 kuruş -> '600 bin ₺'."""
    lira = kurus / 100
    short = _compact(lira)
    return f"{short} ₺" if short else f"{format_decimal(lira, 0)} ₺"


def compact_int(value: float) -> str:
    """Kısa sayı: 12345 -> '12,3 bin', 103558 -> '104 bin', 950 -> '950'."""
    return _compact(value) or format_int(round(value))


def format_bytes(size: int) -> str:
    """Dosya boyutu: 512 -> '512 bayt', 1536 -> '1,5 KB', 5242880 -> '5,0 MB' (1 KB altı 0 KB görünmez)."""
    if size < 1024:
        return f"{size} bayt"
    if size < 1024 * 1024:
        return f"{format_decimal(size / 1024, 1)} KB"
    return f"{format_decimal(size / (1024 * 1024), 1)} MB"


def excel_tl(kurus: int) -> str:
    """Excel (Türkçe) için binlik ayırıcısız para metni: 150040 -> '1500,40'."""
    sign = "-" if kurus < 0 else ""
    lira, kr = divmod(abs(int(kurus)), 100)
    return f"{sign}{lira},{kr:02d}"
