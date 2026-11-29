"""Para birimi yardımcıları.

Tüm tutarlar hesaplamalarda TAM SAYI KURUŞ (int) olarak tutulur; float
toplamlarındaki ikili yuvarlama hataları böylece oluşmaz. TL'ye yalnızca
gösterim aşamasında çevrilir.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def tl_text_to_kurus(text: str) -> int:
    """'1500.4' -> 150040. Metin doğrudan Decimal'e çevrilir (float ara adımı yok).

    Kuruştan daha hassas değer (ör. '1.005') ROUND_HALF_UP ile yuvarlanmaz,
    ValueError verir; çünkü kaynakta böyle bir değer veri hatası sayılır.
    """
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Sayıya dönüştürülemeyen tutar: {text!r}") from exc
    if not value.is_finite():
        raise ValueError(f"Geçersiz tutar: {text!r}")
    kurus = value * 100
    if kurus != kurus.to_integral_value():
        raise ValueError(f"Kuruştan hassas tutar: {text!r}")
    return int(kurus)


def kurus_to_decimal_tl(kurus: int) -> Decimal:
    return (Decimal(kurus) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_tl(kurus: int) -> str:
    """Türkçe gösterim: 1234567 kuruş -> '12.345,67 ₺'."""
    sign = "-" if kurus < 0 else ""
    lira, kr = divmod(abs(kurus), 100)
    lira_text = f"{lira:,}".replace(",", ".")
    return f"{sign}{lira_text},{kr:02d} ₺"
