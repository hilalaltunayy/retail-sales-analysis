"""Stok analizleri (A12–A14). Girdi: stok_durumu tablosu (AVM + kategori düzeyi, SENTETİK).

Stok değerleri 2023-03-09 referans tarihli anlık bir senaryodur. Satış tarih filtresi bu
fonksiyonların hiçbirini etkilemez; geçmiş satışlar stoktan tekrar düşülmez.
"""
from __future__ import annotations

import pandas as pd

TUKENDI, KRITIK, NORMAL = "Tükendi", "Kritik", "Normal"
STATUS_ORDER = [TUKENDI, KRITIK, NORMAL]  # müdahale önceliği


def classify_status(current: int, reorder_point: int) -> str:
    """Birbirini dışlayan stok durumu.

    1) stok == 0 -> Tükendi; 2) 0 < stok <= kritik_esik -> Kritik; 3) stok > kritik_esik -> Normal.
    """
    if current < 0 or reorder_point < 0:
        raise ValueError("Stok ve kritik eşik negatif olamaz")
    if current == 0:
        return TUKENDI
    elif current <= reorder_point:
        return KRITIK
    else:
        return NORMAL


def reorder_quantity(current: int, reorder_point: int, target: int) -> int:
    """Önerilen sipariş: stok kritik eşiğe eşit/altındaysa hedef stoğa tamamlayan adet, aksi 0."""
    if min(current, reorder_point, target) < 0:
        raise ValueError("Stok, kritik eşik ve hedef stok negatif olamaz")
    if reorder_point > target:
        raise ValueError("Kritik eşik hedef stoktan büyük olamaz")
    if current <= reorder_point:
        return target - current
    return 0


def enrich_stock(stock: pd.DataFrame) -> pd.DataFrame:
    """durum, onerilen_siparis, mudahale ve doluluk (mevcut / hedef) sütunlarını ekler."""
    result = stock.copy()
    statuses, orders = [], []
    for current, rop, target in zip(result["mevcut_stok"], result["kritik_esik"], result["hedef_stok"]):
        statuses.append(classify_status(int(current), int(rop)))
        orders.append(reorder_quantity(int(current), int(rop), int(target)))
    result["durum"] = statuses
    result["onerilen_siparis"] = orders
    result["mudahale"] = result["durum"] != NORMAL
    result["doluluk"] = (result["mevcut_stok"] / result["hedef_stok"].where(result["hedef_stok"] > 0)).fillna(0.0)
    return result


def filter_stock(stock: pd.DataFrame, avm_kodlari=None, kategori_kodlari=None,
                 durumlar=None) -> pd.DataFrame:
    """AVM, kategori ve durum filtresi. None = filtre yok; boş liste = boş sonuç."""
    mask = pd.Series(True, index=stock.index)
    if avm_kodlari is not None:
        mask &= stock["avm_kodu"].isin(set(avm_kodlari))
    if kategori_kodlari is not None:
        mask &= stock["kategori_kodu"].isin(set(kategori_kodlari))
    if durumlar is not None:
        unknown = set(durumlar) - set(STATUS_ORDER)
        if unknown:
            raise ValueError(f"Bilinmeyen stok durumu: {sorted(unknown)}")
        mask &= stock["durum"].isin(set(durumlar))
    return stock[mask]


def status_counts(stock: pd.DataFrame) -> dict[str, int]:
    """{'Tükendi': n, 'Kritik': n, 'Normal': n, 'Müdahale': Tükendi + Kritik, 'Toplam': n}."""
    counts = {status: int((stock["durum"] == status).sum()) for status in STATUS_ORDER}
    counts["Müdahale"] = counts[TUKENDI] + counts[KRITIK]
    counts["Toplam"] = len(stock)
    return counts


def intervention_list(stock: pd.DataFrame) -> pd.DataFrame:
    """Müdahale gerektiren noktalar: önce Tükendi, sonra Kritik; aynı durumda büyük sipariş önce."""
    needs = stock[stock["mudahale"]].copy()
    needs["_oncelik"] = needs["durum"].map({TUKENDI: 0, KRITIK: 1})
    needs = needs.sort_values(["_oncelik", "onerilen_siparis", "avm_kodu", "kategori_kodu"],
                              ascending=[True, False, True, True], kind="mergesort")
    return needs.drop(columns="_oncelik")


def reorder_by_category(stock: pd.DataFrame) -> pd.DataFrame:
    """Kategori bazında önerilen sipariş adedi toplamı (yalnız aynı kategori içinde toplanır)."""
    grouped = stock.groupby(["kategori_kodu", "kategori_adi"], as_index=False)["onerilen_siparis"].sum()
    return grouped.sort_values("onerilen_siparis", ascending=False, kind="mergesort")
