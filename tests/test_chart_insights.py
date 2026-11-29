"""Grafik ipucu verileri, kısmi dönemler, en düşük/en yüksek noktalar ve maskot ruh hâli."""
import pandas as pd
import pytest

from src.analysis.sales import (comparable_extremes, filter_sales, mascot_mood, period_point_details,
                                period_summary)
from src.reporting import charts
from src.reporting.chart_tooltips import tooltip_content


def periods_from(values, partial=None):
    n = len(values)
    return pd.DataFrame({"donem": pd.period_range("2022-01", periods=n, freq="M"), "adet": values,
                         "islem": values, "ciro_kurus": values, "kapsanan_gun": 31, "donem_gun": 31,
                         "kismi": partial or [False] * n})


def test_real_extremes_and_moods(app_data):
    monthly = period_summary(app_data.satislar, "M")
    extremes = comparable_extremes(monthly)
    assert [str(monthly.donem[i]) for i in extremes["max"]] == ["2021-07"]
    assert [str(monthly.donem[i]) for i in extremes["min"]] == ["2022-02"]
    assert extremes["comparable"] == 26                   # Mart 2023 (kısmi) hariç
    assert mascot_mood(monthly, 6) == "happy" and mascot_mood(monthly, 13) == "sad"
    assert mascot_mood(monthly, 26) == "calm"             # kısmi ve en düşük görünse de üzülmez
    assert mascot_mood(monthly, 1) == "calm"


def test_tooltip_shows_real_observation(app_data):
    monthly = period_summary(app_data.satislar, "M")
    month = app_data.satislar[app_data.satislar["tarih"].dt.to_period("M") == pd.Period("2021-07", "M")]
    d = period_point_details(monthly, 6)
    assert d["ciro_kurus"] == int(month["satir_tutari_kurus"].sum())
    assert d["adet"] == int(month["adet"].sum()) and d["islem"] == len(month)
    prev = int(monthly.iloc[5]["ciro_kurus"])
    assert d["degisim"] == pytest.approx((d["ciro_kurus"] - prev) / prev)
    fig = charts.trend_figure(monthly, "ciro_kurus")
    content = tooltip_content(fig.hover, 6)
    assert content["title"] == "Temmuz 2021" and ("Ciro", "2.802.468,58 ₺") in content["rows"]
    assert content["mood"] == "happy"


def test_partial_periods_at_both_ends_of_custom_range(app_data):
    sales = filter_sales(app_data.satislar, "2022-03-15", "2022-06-10")
    monthly = period_summary(sales, "M", "2022-03-15", "2022-06-10")
    assert list(monthly["kismi"]) == [True, False, False, True]
    assert list(monthly["kapsanan_gun"]) == [17, 30, 31, 10]
    assert period_point_details(monthly, 1)["degisim"] is None          # önceki dönem kısmi
    assert "Kısmi" in period_point_details(monthly, 1)["degisim_notu"]
    assert period_point_details(monthly, 2)["degisim"] is not None
    assert mascot_mood(monthly, 0) == "calm" and mascot_mood(monthly, 3) == "calm"


@pytest.mark.parametrize("values,partial,expected", [
    ([], None, {"min": set(), "max": set(), "comparable": 0}),
    ([5], None, {"min": set(), "max": set(), "comparable": 1}),              # tek gözlem
    ([7, 7, 7], None, {"min": set(), "max": set(), "comparable": 3}),        # eşit değerler
    ([3, 9, 1, 9], None, {"min": {2}, "max": {1, 3}, "comparable": 4}),      # eşit tepe → ikisi de max
    ([3, 9, 1], [False, False, True], {"min": {0}, "max": {1}, "comparable": 2}),
])
def test_comparable_extremes_edge_cases(values, partial, expected):
    assert comparable_extremes(periods_from(values, partial)) == expected


def test_mood_edge_cases():
    equal = periods_from([7, 7, 7])
    assert {mascot_mood(equal, i) for i in range(3)} == {"calm"}
    assert mascot_mood(periods_from([5]), 0) == "calm"
    assert mascot_mood(periods_from([]), 0) == "calm"
    assert mascot_mood(periods_from([1, 2]), 9) == "calm"


def test_change_with_zero_previous_and_first_point():
    p = periods_from([0, 10, 12])
    assert period_point_details(p, 0)["degisim_notu"] == "Önceki dönem yok"
    assert period_point_details(p, 1)["degisim"] is None
    assert "0" in period_point_details(p, 1)["degisim_notu"]
    assert period_point_details(p, 2)["degisim"] == pytest.approx(0.2)
    with pytest.raises(IndexError):
        period_point_details(p, 3)
    with pytest.raises(ValueError):
        period_point_details(p, 0, "fiyat")


def test_bar_and_donut_tooltips(app_data):
    from src.analysis.sales import summarize_by
    from src.analysis.stock import status_counts
    fig = charts.bar_figure(summarize_by(app_data.satislar, "kategori"), "ciro_kurus")
    top = len(fig.hover.data) - 1                      # en büyük çubuk en üstte
    content = tooltip_content(fig.hover, top)
    assert content["title"] == "Giyim" and ("Ciro", "31.075.684,64 ₺") in content["rows"]
    assert ("Pay", "%45,3") in content["rows"]
    donut = charts.status_figure(status_counts(app_data.stok))
    assert tooltip_content(donut.hover, 1)["rows"] == [("Stok noktası", "24"), ("Pay", "%30,0")]
    assert tooltip_content(donut.hover, 2)["title"] == "Tükendi"


def test_trend_line_passes_through_real_points(app_data):
    """Yumuşatma sahte nokta üretmez: çizilen düz çizgi verileri gerçek gözlemlerle aynıdır."""
    monthly = period_summary(app_data.satislar, "M")
    fig = charts.trend_figure(monthly, "ciro_kurus")
    solid = [line for line in fig.hover.ax.lines if line.get_linewidth() == 2.0]
    ys = sorted(float(y) for line in solid for y in line.get_ydata())
    full = sorted(float(v) for v in monthly[~monthly["kismi"]]["ciro_kurus"])
    assert ys == full
