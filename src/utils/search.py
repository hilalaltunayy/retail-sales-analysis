"""Türkçe metin araması: normalizasyon, çok kelimeli (VE mantıklı) kısmi eşleşme.

Kurallar
- Büyük/küçük harf duyarsız; Türkçe büyük/küçük harf dönüşümü (I→ı, İ→i) doğru yapılır.
- Türkçe harfler katlanır: ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u. Böylece "tukendi" de "Tükendi"yi bulur.
- Unicode NFKC normalizasyonu; birleşik aksan işaretleri kaldırılır; çoklu boşluk tek boşluk olur.
- Sorgu kelimelere bölünür; bir satırın eşleşmesi için TÜM kelimelerin satırın metninde geçmesi gerekir.
- Aranan metin satırdaki DEĞERLERDİR (sütun başlıkları değil): "kritik" yalnız durumu Kritik olan satırları bulur.

Büyük tablolar için satır metinleri bir kez hazırlanır (`build_search_index`); her aramada yalnız
pandas'ın vektörel `str.contains` işlemi çalışır.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from src.utils.encoding import tr_lower

_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i",
                       "û": "u"})
_SPACES = re.compile(r"\s+")


def normalize_text(text) -> str:
    """'  İSTİNYE  Park ' -> 'istinye park';  'Tükendi' -> 'tukendi'."""
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    value = tr_lower(value).translate(_FOLD)
    value = "".join(ch for ch in unicodedata.normalize("NFKD", value) if not unicodedata.combining(ch))
    return _SPACES.sub(" ", value).strip()


def tokenize(query: str) -> list[str]:
    """Sorguyu normalize edilmiş kelimelere ayırır. Boş sorgu -> []."""
    normalized = normalize_text(query)
    return normalized.split(" ") if normalized else []


def build_search_index(frame: pd.DataFrame, columns: list[str]) -> pd.Series:
    """Her satır için seçilen sütun DEĞERLERİNİN normalize birleşimi.

    Her sütunun yalnız benzersiz değerleri normalize edilir (99.457 satırda da hızlı).
    """
    if frame.empty:
        return pd.Series([], index=frame.index, dtype=object)
    parts = []
    for column in columns:
        values = frame[column].astype(str)
        lookup = {value: normalize_text(value) for value in values.unique()}
        parts.append(values.map(lookup))
    index = parts[0]
    for part in parts[1:]:
        index = index + " " + part
    return index


def match_mask(index: pd.Series, query: str) -> np.ndarray:
    """Sorgudaki tüm kelimeleri içeren satırlar için True dizisi. Boş sorgu: hepsi True."""
    mask = np.ones(len(index), dtype=bool)
    for token in tokenize(query):
        mask &= index.str.contains(token, regex=False).to_numpy(dtype=bool)
    return mask


def search_frame(frame: pd.DataFrame, query: str, columns: list[str] | None = None,
                 index: pd.Series | None = None) -> pd.DataFrame:
    """Kısa yol: tabloyu sorguya göre süzer (index verilmezse sütunlardan hazırlanır)."""
    if not tokenize(query):
        return frame
    if index is None:
        index = build_search_index(frame, columns or list(frame.columns))
    return frame[match_mask(index, query)]
