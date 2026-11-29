"""Sentetik stok üretimi — granülerlik: AVM + kategori (yöntem: docs/SYNTHETIC_DATA_METHODOLOGY.md).

Bu modülün ürettiği stok değerleri GERÇEK DEĞİLDİR; kaynak veri setinde stok yoktur ve
AVM'lerin gerçek stokları bilinmemektedir. Her (AVM, kategori) kombinasyonu ayrı bir stok
noktasıdır; AVM'ler arasında ortak stok havuzu VARSAYILMAZ.
- Talep istatistikleri: kaynak veri setindeki satış adetlerinden TÜRETİLİR.
- Tedarik süresi, z, R: VARSAYIMDIR.
- Senaryo ve mevcut_stok: seed=42 ile ÜRETİLİR (sentetik).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

SEED = 42
DEMAND_WINDOW_DAYS = 90      # referans tarihinden önceki son 90 gün
REVIEW_PERIOD_DAYS = 7       # haftalık sipariş verme varsayımı
SERVICE_LEVEL_Z = 1.65       # ~%95 hizmet düzeyi

# Senaryo oranları: her stok durumunun (tükenmiş, kritik, eşit, normal, yüksek) temsil edilmesi için.
SCENARIO_SHARES = {"tukenmis": 0.10, "kritik": 0.20, "esik_esit": 0.10, "normal": 0.50, "yuksek": 0.10}


def daily_demand_stats(daily_units: pd.Series) -> tuple[float, float]:
    """Günlük adet serisinden ortalama ve örneklem std (satışsız günler 0 olarak serinin içinde olmalı)."""
    if daily_units.empty:
        raise ValueError("Talep penceresinde gün yok")
    std = float(daily_units.std(ddof=1)) if len(daily_units) > 1 else 0.0
    return float(daily_units.mean()), std


def stock_policy(mean_d: float, std_d: float, lead_time: int,
                 review: int = REVIEW_PERIOD_DAYS, z: float = SERVICE_LEVEL_Z) -> dict:
    """SS = ceil(z·σ·√L); ROP = ceil(d̄·L) + SS (kritik_esik); S = ceil(d̄·(L+R)) + SS (hedef_stok)."""
    if mean_d < 0 or std_d < 0 or lead_time <= 0:
        raise ValueError("Talep negatif olamaz, tedarik süresi pozitif olmalı")
    safety = math.ceil(z * std_d * math.sqrt(lead_time))
    reorder_point = math.ceil(mean_d * lead_time) + safety
    target = math.ceil(mean_d * (lead_time + review)) + safety
    return {"guvenlik_stogu": safety, "kritik_esik": reorder_point, "hedef_stok": target}


def stock_for_scenario(scenario: str, reorder_point: int, target: int,
                       rng: np.random.Generator) -> int:
    match scenario:
        case "tukenmis":
            return 0
        case "kritik":
            return int(rng.integers(1, reorder_point)) if reorder_point > 1 else 1
        case "esik_esit":
            return reorder_point
        case "normal":
            return int(rng.integers(reorder_point + 1, max(target, reorder_point + 1) + 1))
        case "yuksek":
            return int(rng.integers(target + 1, 2 * target + 1))
        case _:
            raise ValueError(f"Bilinmeyen senaryo: {scenario}")


def scenario_pool(n: int) -> list[str]:
    """n stok noktası için oranlara göre senaryo listesi; artan kısım 'normal'e eklenir."""
    if n < len(SCENARIO_SHARES):
        raise ValueError(f"Her senaryonun temsili için en az {len(SCENARIO_SHARES)} birim gerekir")
    counts = {name: max(1, math.floor(n * share)) for name, share in SCENARIO_SHARES.items()}
    counts["normal"] += n - sum(counts.values())
    return [name for name, count in counts.items() for _ in range(count)]


def build_stock_table(sales: pd.DataFrame, lead_times: dict[str, int],
                      keys: tuple[str, str] = ("avm_kodu", "kategori_kodu"),
                      seed: int = SEED) -> tuple[pd.DataFrame, dict]:
    """Satış tablosundan (tarih, adet, keys) her kombinasyon için sentetik stok satırı üretir.

    lead_times: kategori anahtarı (keys[1]) -> tedarik süresi (gün).
    """
    keys = list(keys)
    dates = pd.to_datetime(sales["tarih"])
    last_day = dates.max().normalize()
    reference_date = last_day + pd.Timedelta(days=1)
    window_start = last_day - pd.Timedelta(days=DEMAND_WINDOW_DAYS - 1)
    all_days = pd.date_range(window_start, last_day, freq="D")

    in_window = sales.loc[dates >= window_start].assign(_gun=dates[dates >= window_start])
    daily = in_window.groupby(keys + ["_gun"])["adet"].sum()

    combos = sorted(sales[keys].drop_duplicates().itertuples(index=False, name=None))
    rng = np.random.default_rng(seed)
    scenarios = list(rng.permutation(scenario_pool(len(combos))))

    rows = []
    for combo, scenario in zip(combos, scenarios):
        try:
            observed = daily.loc[combo]
        except KeyError:  # pencerede hiç satış yok
            observed = pd.Series(dtype="int64")
        # Satış olmayan günler 0 adet olarak eklenir; aksi hâlde ortalama şişer.
        series = observed.reindex(all_days, fill_value=0)
        mean_d, std_d = daily_demand_stats(series)
        lead = lead_times[combo[1]]
        policy = stock_policy(mean_d, std_d, lead)
        current = stock_for_scenario(scenario, policy["kritik_esik"], policy["hedef_stok"], rng)
        rows.append({keys[0]: combo[0], keys[1]: combo[1],
                     "stok_tarihi": reference_date.date().isoformat(),
                     "pencere_toplam_adet": int(series.sum()),
                     "pencere_satis_gunu": int((series > 0).sum()),
                     "ort_gunluk_talep": round(mean_d, 4), "talep_std": round(std_d, 4),
                     "tedarik_suresi_gun": lead, **policy,
                     "mevcut_stok": current, "senaryo": scenario})
    meta = {"seed": seed, "reference_date": reference_date.date().isoformat(),
            "window": [window_start.date().isoformat(), last_day.date().isoformat()],
            "window_days": len(all_days), "combinations": len(combos)}
    return pd.DataFrame(rows), meta
