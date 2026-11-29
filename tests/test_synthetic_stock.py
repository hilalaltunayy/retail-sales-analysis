"""Sentetik stok (AVM + kategori): formüller, satışsız günler, senaryolar, tekrarlanabilirlik."""
import numpy as np
import pandas as pd
import pytest

from src.data.synthetic_stock import (build_stock_table, daily_demand_stats, scenario_pool,
                                      stock_for_scenario, stock_policy)

LEAD = {"K1": 4, "K2": 7}


def test_policy_hand_calculated_example():
    # d̄=10, σ=4, L=4, R=7, z=1.65 -> SS=ceil(13.2)=14 ; ROP=40+14=54 ; S=110+14=124
    assert stock_policy(10, 4, 4) == {"guvenlik_stogu": 14, "kritik_esik": 54, "hedef_stok": 124}


def test_policy_zero_demand_boundary():
    assert stock_policy(0, 0, 5) == {"guvenlik_stogu": 0, "kritik_esik": 0, "hedef_stok": 0}


@pytest.mark.parametrize("args", [(-1, 1, 5), (1, -1, 5), (1, 1, 0)])
def test_policy_rejects_invalid_input(args):
    with pytest.raises(ValueError):
        stock_policy(*args)


def test_scenarios_respect_bands():
    rng = np.random.default_rng(42)
    assert stock_for_scenario("tukenmis", 50, 100, rng) == 0
    assert stock_for_scenario("esik_esit", 50, 100, rng) == 50
    assert 1 <= stock_for_scenario("kritik", 50, 100, rng) < 50
    assert 50 < stock_for_scenario("normal", 50, 100, rng) <= 100
    assert stock_for_scenario("yuksek", 50, 100, rng) > 100
    with pytest.raises(ValueError):
        stock_for_scenario("bilinmeyen", 50, 100, rng)


def test_scenario_pool_proportions():
    pool = scenario_pool(80)
    assert len(pool) == 80
    assert {s: pool.count(s) for s in set(pool)} == {
        "tukenmis": 8, "kritik": 16, "esik_esit": 8, "normal": 40, "yuksek": 8}
    assert set(scenario_pool(5)) == {"tukenmis", "kritik", "esik_esit", "normal", "yuksek"}
    with pytest.raises(ValueError):
        scenario_pool(4)


def test_zero_sale_days_lower_the_mean():
    # 10 günlük pencerede yalnız 2 gün 5'er adet: doğru ortalama 1.0 (5.0 değil)
    series = pd.Series([5, 0, 0, 0, 0, 5, 0, 0, 0, 0])
    mean, std = daily_demand_stats(series)
    assert mean == 1.0 and std > 0


def _toy_sales():
    """2 AVM x 2 kategori + 1 AVM x 1 kategori = 5 kombinasyon, 120 gün."""
    days = pd.date_range("2023-01-01", periods=120, freq="D").date.astype(str)
    combos = [("A1", "K1"), ("A1", "K2"), ("A2", "K1"), ("A2", "K2"), ("A3", "K1")]
    rows = []
    for i, d in enumerate(days):
        for j, (avm, kat) in enumerate(combos):
            if avm == "A3" and i % 3:          # A3-K1 yalnız her 3 günde bir satış yapar
                continue
            rows.append({"tarih": d, "avm_kodu": avm, "kategori_kodu": kat, "adet": (i + j) % 5 + 1})
    return pd.DataFrame(rows)


def test_stock_table_per_mall_and_category():
    table, meta = build_stock_table(_toy_sales(), LEAD)
    assert meta["combinations"] == 5 and meta["window_days"] == 90
    assert meta["reference_date"] == "2023-05-01"
    assert not table.duplicated(["avm_kodu", "kategori_kodu"]).any()
    sparse = table[(table.avm_kodu == "A3")].iloc[0]
    assert sparse["pencere_satis_gunu"] == 30          # 90 günün 30'unda satış
    assert sparse["ort_gunluk_talep"] == pytest.approx(sparse["pencere_toplam_adet"] / 90, abs=1e-4)
    assert (table["mevcut_stok"] >= 0).all()
    assert (table["guvenlik_stogu"] <= table["kritik_esik"]).all()
    assert (table["kritik_esik"] <= table["hedef_stok"]).all()
    assert set(table["senaryo"]) == {"tukenmis", "kritik", "esik_esit", "normal", "yuksek"}
    equal = table[table["senaryo"] == "esik_esit"].iloc[0]
    assert equal["mevcut_stok"] == equal["kritik_esik"]    # eşitlik -> kritik sayılır


def test_build_is_reproducible():
    first, _ = build_stock_table(_toy_sales(), LEAD)
    second, _ = build_stock_table(_toy_sales(), LEAD)
    pd.testing.assert_frame_equal(first, second)
    other_seed, _ = build_stock_table(_toy_sales(), LEAD, seed=7)
    assert not other_seed["senaryo"].equals(first["senaryo"]) or \
        not other_seed["mevcut_stok"].equals(first["mevcut_stok"])
