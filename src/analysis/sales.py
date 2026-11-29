"""Satış analizleri (A6–A11, A15, A16). Analiz birimi KATEGORİ ve AVM'dir (ürün/SKU yok).

Girdi: loader'ın hazırladığı satış tablosu; gerekli sütunlar:
    satis_no, tarih (datetime64), avm_kodu, avm_adi, kategori_kodu, kategori_adi,
    adet (int), birim_fiyat_kurus (int), satir_tutari_kurus (int = adet × birim_fiyat_kurus)
Tüm tutarlar tam sayı kuruştur. Kaynak `price` alanı zaten satır toplamı olduğundan
ciro hiçbir yerde `price × adet` ile hesaplanmaz.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

METRICS = {"ciro_kurus": "Ciro", "adet": "Satılan adet", "islem": "İşlem sayısı"}
GROUP_KEYS = {"kategori": ("kategori_kodu", "kategori_adi"), "avm": ("avm_kodu", "avm_adi")}


def _as_timestamp(value) -> pd.Timestamp | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = dt.date.fromisoformat(value)
    return pd.Timestamp(value).normalize()


def filter_sales(sales: pd.DataFrame, start=None, end=None, avm_kodlari=None,
                 kategori_kodlari=None, kombolar=None) -> pd.DataFrame:
    """Kapalı tarih aralığı [start, end] ve AVM/kategori filtresi (A16).

    kombolar: {(avm_kodu, kategori_kodu)} — arama sonucunda eşleşen AVM+kategori çiftleri.
    None = filtre yok; boş liste/küme = boş sonuç. start > end ise ValueError.
    """
    start_ts, end_ts = _as_timestamp(start), _as_timestamp(end)
    if start_ts is not None and end_ts is not None and start_ts > end_ts:
        raise ValueError("Başlangıç tarihi bitiş tarihinden sonra olamaz")
    mask = pd.Series(True, index=sales.index)
    if start_ts is not None:
        mask &= sales["tarih"] >= start_ts
    if end_ts is not None:
        mask &= sales["tarih"] <= end_ts
    if avm_kodlari is not None:
        mask &= sales["avm_kodu"].isin(set(avm_kodlari))
    if kategori_kodlari is not None:
        mask &= sales["kategori_kodu"].isin(set(kategori_kodlari))
    if kombolar is not None:
        keys = {f"{avm}|{kat}" for avm, kat in kombolar}
        combo = sales["kombo"] if "kombo" in sales else sales["avm_kodu"] + "|" + sales["kategori_kodu"]
        mask &= combo.isin(keys)
    return sales[mask]


def average_transaction_kurus(revenue_kurus: int, transactions: int) -> int:
    """Ortalama işlem tutarı, kuruşa yarım-yukarı yuvarlanmış tam sayı. İşlem yoksa 0."""
    if transactions < 0 or revenue_kurus < 0:
        raise ValueError("Ciro ve işlem sayısı negatif olamaz")
    if transactions == 0:
        return 0
    return (2 * revenue_kurus + transactions) // (2 * transactions)


def sales_totals(sales: pd.DataFrame) -> dict[str, int]:
    """Toplam ciro, adet, işlem sayısı ve ortalama işlem tutarı (A6, A7)."""
    revenue = int(sales["satir_tutari_kurus"].sum())
    transactions = len(sales)
    return {
        "ciro_kurus": revenue,
        "adet": int(sales["adet"].sum()),
        "islem": transactions,
        "ortalama_islem_kurus": average_transaction_kurus(revenue, transactions),
    }


def summarize_by(sales: pd.DataFrame, group: str, all_codes: dict[str, str] | None = None) -> pd.DataFrame:
    """Kategori veya AVM bazında adet, işlem, ciro ve paylar (A8, A9).

    all_codes verilirse satışı olmayan kodlar da 0 değerle listelenir.
    """
    if group not in GROUP_KEYS:
        raise ValueError(f"Geçersiz gruplama: {group!r} (kategori/avm)")
    code_col, name_col = GROUP_KEYS[group]
    summary = (sales.groupby([code_col, name_col])
               .agg(adet=("adet", "sum"), islem=("satis_no", "size"),
                    ciro_kurus=("satir_tutari_kurus", "sum"))
               .reset_index())
    if all_codes:
        missing = [code for code in all_codes if code not in set(summary[code_col])]
        if missing:
            zeros = pd.DataFrame({code_col: missing, name_col: [all_codes[c] for c in missing],
                                  "adet": 0, "islem": 0, "ciro_kurus": 0})
            summary = pd.concat([summary, zeros], ignore_index=True)
    summary = summary.rename(columns={code_col: "kod", name_col: "ad"})
    for column in ["adet", "islem", "ciro_kurus"]:
        summary[column] = summary[column].astype("int64")
    total_revenue, total_units = summary["ciro_kurus"].sum(), summary["adet"].sum()
    summary["ciro_payi"] = summary["ciro_kurus"] / total_revenue if total_revenue else 0.0
    summary["adet_payi"] = summary["adet"] / total_units if total_units else 0.0
    summary["ortalama_islem_kurus"] = [average_transaction_kurus(int(r), int(n))
                                       for r, n in zip(summary["ciro_kurus"], summary["islem"])]
    return rank(summary, "ciro_kurus")


def rank(summary: pd.DataFrame, metric: str, ascending: bool = False, n: int | None = None) -> pd.DataFrame:
    """Metriğe göre sıralama; eşitlikte koda göre (deterministik). En çok/en az satanlar (A10, A11)."""
    if metric not in METRICS:
        raise ValueError(f"Geçersiz metrik: {metric!r}")
    if n is not None and n <= 0:
        raise ValueError("n pozitif olmalı")
    ordered = summary.sort_values([metric, "kod"], ascending=[ascending, True], kind="mergesort")
    ordered = ordered.reset_index(drop=True)
    return ordered if n is None else ordered.head(n)


def period_summary(sales: pd.DataFrame, freq: str = "M", start=None, end=None) -> pd.DataFrame:
    """Aylık ('M') veya yıllık ('Y') adet, işlem ve ciro (A15).

    Aralıktaki satışsız dönemler 0 değerle eklenir. Dönüş sütunları: donem (Period), adet, islem,
    ciro_kurus, kapsanan_gun, donem_gun, kismi (dönemin tamamı aralıkta değilse True).
    """
    if freq not in ("M", "Y"):
        raise ValueError("freq 'M' veya 'Y' olmalı")
    periods = sales["tarih"].dt.to_period(freq)
    grouped = (sales.assign(donem=periods).groupby("donem")
               .agg(adet=("adet", "sum"), islem=("satis_no", "size"),
                    ciro_kurus=("satir_tutari_kurus", "sum")))
    first = _as_timestamp(start) if start is not None else (sales["tarih"].min() if len(sales) else None)
    last = _as_timestamp(end) if end is not None else (sales["tarih"].max() if len(sales) else None)
    if first is None or last is None or pd.isna(first) or pd.isna(last):
        return pd.DataFrame(columns=["donem", "adet", "islem", "ciro_kurus", "kapsanan_gun",
                                     "donem_gun", "kismi"])
    full_range = pd.period_range(first.to_period(freq), last.to_period(freq), freq=freq)
    grouped = grouped.reindex(full_range, fill_value=0).astype("int64")
    result = grouped.rename_axis("donem").reset_index()
    # Dönemin kaç günü analiz aralığında? (ör. Mart 2023 yalnız 8 gün -> kısmi dönem)
    covered = []
    for period in result["donem"]:
        period_first, period_last = period.start_time.normalize(), period.end_time.normalize()
        days = (min(period_last, last) - max(period_first, first)).days + 1
        covered.append(days)
    result["kapsanan_gun"] = covered
    result["donem_gun"] = [p.end_time.normalize().day if freq == "M" else
                           (p.end_time.normalize() - p.start_time.normalize()).days + 1
                           for p in result["donem"]]
    result["kismi"] = result["kapsanan_gun"] < result["donem_gun"]
    return result


# ---------------------------------------------------------------- grafik noktası ayrıntıları
def comparable_extremes(periods: pd.DataFrame, metric: str = "ciro_kurus") -> dict:
    """Karşılaştırılabilir (kısmi olmayan) dönemler arasında gerçek en düşük ve en yüksek noktalar.

    Dönüş: {"min": {indeksler}, "max": {indeksler}, "comparable": n}. İkiden az karşılaştırılabilir dönem
    varsa ya da tüm değerler eşitse min/max boştur (sevinç/üzüntü tepkisi üretilmez).
    """
    if metric not in METRICS:
        raise ValueError(f"Geçersiz metrik: {metric!r}")
    if periods is None or len(periods) == 0:
        return {"min": set(), "max": set(), "comparable": 0}
    full = periods[~periods["kismi"].astype(bool)] if "kismi" in periods else periods
    values = full[metric]
    if len(full) < 2 or values.min() == values.max():
        return {"min": set(), "max": set(), "comparable": len(full)}
    return {"min": set(full.index[values == values.min()]), "max": set(full.index[values == values.max()]),
            "comparable": len(full)}


def period_point_details(periods: pd.DataFrame, index: int, metric: str = "ciro_kurus") -> dict:
    """Bir dönem noktasının gerçek değerleri ve önceki karşılaştırılabilir döneme göre değişim.

    Değişim yalnız iki dönem de tam (kısmi değil) ise ve önceki değer sıfırdan büyükse hesaplanır;
    aksi hâlde `degisim` None, `degisim_notu` nedenini söyler.
    """
    if metric not in METRICS:
        raise ValueError(f"Geçersiz metrik: {metric!r}")
    if index < 0 or index >= len(periods):
        raise IndexError("Dönem indeksi aralık dışında")
    row = periods.iloc[index]
    partial = bool(row.get("kismi", False))
    details = {"donem": row["donem"], "ciro_kurus": int(row["ciro_kurus"]), "adet": int(row["adet"]),
               "islem": int(row["islem"]), "kismi": partial,
               "kapsanan_gun": int(row.get("kapsanan_gun", 0)), "donem_gun": int(row.get("donem_gun", 0)),
               "degisim": None, "degisim_notu": ""}
    if index == 0:
        details["degisim_notu"] = "Önceki dönem yok"
        return details
    previous = periods.iloc[index - 1]
    if partial or bool(previous.get("kismi", False)):
        details["degisim_notu"] = "Kısmi dönem; karşılaştırılmadı"
    elif int(previous[metric]) == 0:
        details["degisim_notu"] = "Önceki dönem 0; oran hesaplanamaz"
    else:
        details["degisim"] = (int(row[metric]) - int(previous[metric])) / int(previous[metric])
    return details


def mascot_mood(periods: pd.DataFrame, index: int, metric: str = "ciro_kurus") -> str:
    """'happy' (gerçek en yüksek), 'sad' (gerçek en düşük) veya 'calm'. Kısmi dönem her zaman 'calm'."""
    if periods is None or len(periods) == 0 or not 0 <= index < len(periods):
        return "calm"
    if "kismi" in periods and bool(periods.iloc[index]["kismi"]):
        return "calm"
    extremes = comparable_extremes(periods, metric)
    label = periods.index[index]
    if label in extremes["max"]:
        return "happy"
    if label in extremes["min"]:
        return "sad"
    return "calm"
