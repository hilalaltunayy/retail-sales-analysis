"""Matplotlib grafikleri (A18). Fonksiyonlar `Figure` döndürür; pyplot kullanılmaz.

Aynı Figure hem PySide6 içinde (FigureCanvasQTAgg) gösterilir hem de PNG olarak kaydedilir.
Her figüre `fig.hover` olarak bir `HoverInfo` eklenir; arayüz bunu fare etkileşimi için kullanır.
PNG dosyası her zaman yeni oluşturulan figürden kaydedilir; imleç, ipucu ve maskot PNG'ye girmez.

Görsel yumuşatma (parıltı, gradyan dolgu, yuvarlak uç) yalnız görünümdür: çizgiler gerçek gözlem
noktalarından geçer, ara değer veya sahte tepe üretilmez.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyBboxPatch, Polygon
from matplotlib.ticker import FuncFormatter, MaxNLocator

from src.analysis.sales import METRICS
from src.reporting.exports import ExportError, atomic_write
from src.utils.formatting import compact_int, compact_tl, format_int, format_percent, format_tl

matplotlib.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"],
    "font.size": 10,
    "axes.unicode_minus": False,
    "lines.antialiased": True,
    "patch.antialiased": True,
})

COLORS = {
    "bg": "#161D27", "text": "#EDF2F7", "muted": "#93A1B5", "grid": "#263243",
    "accent": "#63C7B8", "accent2": "#9292CF", "critical": "#E2AD59", "out": "#E57676",
    "normal": "#63C7B8",
}
STATUS_COLORS = {"Tükendi": COLORS["out"], "Kritik": COLORS["critical"], "Normal": COLORS["normal"]}
TR_MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
DPI = 100


@dataclass
class HoverInfo:
    """Arayüzün fare etkileşimi için ihtiyaç duyduğu veriler (PNG'yi etkilemez)."""

    kind: str                      # "trend" | "bar" | "donut" | "empty"
    ax: object = None
    metric: str = ""
    data: object = None            # trend: dönem tablosu, bar: özet tablosu, donut: {durum: adet}
    artists: list = field(default_factory=list)   # çubuk / dilim nesneleri (sıra = veri sırası)
    labels: list = field(default_factory=list)
    margins_px: tuple = (60, 16, 30, 34)           # sol, sağ, üst, alt


# ---------------------------------------------------------------- yardımcılar
def _metric_formatter(metric: str) -> FuncFormatter:
    if metric == "ciro_kurus":
        return FuncFormatter(lambda v, _pos: compact_tl(v))
    return FuncFormatter(lambda v, _pos: compact_int(v))


def metric_value_text(metric: str, value: int) -> str:
    return format_tl(int(value)) if metric == "ciro_kurus" else format_int(int(value))


def _short_value_text(metric: str, value: int) -> str:
    return compact_tl(value) if metric == "ciro_kurus" else format_int(value)


def apply_margins(fig: Figure, margins_px: tuple) -> None:
    """Sabit piksel kenar boşlukları (constrained layout'tan çok daha hızlıdır; yeniden boyutta çağrılır)."""
    width, height = fig.get_size_inches() * fig.dpi
    left, right, top, bottom = margins_px
    if width <= left + right + 20 or height <= top + bottom + 20:
        return
    fig.subplots_adjust(left=left / width, right=1 - right / width, top=1 - top / height,
                        bottom=bottom / height)


def _new_figure(width: float, height: float, margins_px: tuple) -> tuple[Figure, object]:
    fig = Figure(figsize=(width, height), dpi=DPI, facecolor=COLORS["bg"])
    ax = fig.add_subplot()
    ax.set_facecolor(COLORS["bg"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(COLORS["grid"])
    ax.tick_params(colors=COLORS["muted"], labelsize=9, length=0, pad=6)
    ax.xaxis.label.set_color(COLORS["muted"])
    ax.yaxis.label.set_color(COLORS["muted"])
    apply_margins(fig, margins_px)
    return fig, ax


def _title(fig: Figure, text: str) -> None:
    """Başlık figürün sol üstüne yazılır; boş metin (arayüz paneli başlığı gösterir) atlanır."""
    if text.strip():
        fig.text(0.012, 0.985, text, ha="left", va="top", color=COLORS["text"], fontsize=11,
                 fontweight="semibold")


def _vertical_gradient(ax, clip_patch, color: str, top_alpha: float, bottom_alpha: float, extent) -> None:
    """Patch içine dikey saydamlık gradyanı (alan dolgusu / çubuk ışığı)."""
    rgba = np.zeros((64, 1, 4))
    rgba[:, 0, :3] = to_rgba(color)[:3]
    rgba[:, 0, 3] = np.linspace(top_alpha, bottom_alpha, 64)
    image = ax.imshow(rgba, extent=extent, origin="upper", aspect="auto", zorder=clip_patch.get_zorder(),
                      interpolation="bilinear")
    image.set_clip_path(clip_patch)


def _period_label(period) -> str:
    if period.freqstr.startswith("Y"):
        return str(period.year)
    return f"{TR_MONTHS[period.month - 1]} {str(period.year)[2:]}"


def period_title(period) -> str:
    """İpucu başlığı: 'Mart 2023' veya '2022'."""
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
              "Kasım", "Aralık"]
    if period.freqstr.startswith("Y"):
        return str(period.year)
    return f"{months[period.month - 1]} {period.year}"


# ---------------------------------------------------------------- grafikler
def empty_figure(message: str = "Seçilen filtrelerle gösterilecek veri yok.",
                 width: float = 6.0, height: float = 3.2) -> Figure:
    fig, ax = _new_figure(width, height, (10, 10, 10, 10))
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", color=COLORS["muted"], fontsize=10,
            transform=ax.transAxes)
    fig.hover = HoverInfo("empty", ax)
    return fig


def trend_figure(periods, metric: str = "ciro_kurus", title: str | None = None,
                 width: float = 6.0, height: float = 3.2) -> Figure:
    """Aylık/yıllık zaman serisi. Tam dönemler düz çizgi + yuvarlak nokta; kısmi dönemler kesikli."""
    if periods is None or len(periods) == 0 or int(periods[metric].sum()) == 0:
        return empty_figure(width=width, height=height)
    margins = (92 if metric == "ciro_kurus" else 70, 18, 34 if (title or "").strip() else 26, 34)
    fig, ax = _new_figure(width, height, margins)
    periods = periods.reset_index(drop=True)
    x = np.arange(len(periods))
    y = periods[metric].to_numpy(dtype=float)
    partial = periods["kismi"].to_numpy(dtype=bool) if "kismi" in periods else np.zeros(len(x), bool)
    top = max(float(y.max()) * 1.12, 1.0)
    ax.set_xlim(-0.5, len(x) - 0.5)
    ax.set_ylim(0, top)  # sıfırdan başlayan eksen: yanıltıcı ölçek yok

    area = Polygon(np.column_stack([np.r_[x[0], x, x[-1]], np.r_[0, y, 0]]), closed=True,
                   facecolor="none", edgecolor="none", zorder=1)
    ax.add_patch(area)
    _vertical_gradient(ax, area, COLORS["accent"], 0.28, 0.0, (x[0], x[-1], 0, top))

    full_idx = [i for i in x if not partial[i]]
    segments = []  # ardışık tam dönemler düz çizgiyle bağlanır
    for i in full_idx:
        if segments and segments[-1][-1] == i - 1:
            segments[-1].append(i)
        else:
            segments.append([i])
    for seg in segments:
        ax.plot(seg, y[seg], color=COLORS["accent"], linewidth=7, alpha=0.10, solid_capstyle="round", zorder=2)
        ax.plot(seg, y[seg], color=COLORS["accent"], linewidth=2.0, solid_capstyle="round",
                solid_joinstyle="round", zorder=3)
    if len(x) <= 40:
        ax.scatter(full_idx, y[full_idx], s=16, color=COLORS["accent"], edgecolors=COLORS["bg"],
                   linewidths=1.2, zorder=4)
    notes = []
    for i in np.flatnonzero(partial):
        for j in (i - 1, i + 1):
            if 0 <= j < len(x):
                ax.plot([j, i], [y[j], y[i]], color=COLORS["muted"], linewidth=1.4, linestyle=(0, (3, 3)),
                        zorder=3)
        ax.scatter([i], [y[i]], s=22, facecolors=COLORS["bg"], edgecolors=COLORS["muted"], linewidths=1.4,
                   zorder=4)
        row = periods.iloc[i]
        notes.append(f"{_period_label(row['donem'])} {row['kapsanan_gun']}/{row['donem_gun']} gün")
    if notes:
        ax.text(1.0, 1.02, "Kesikli: kısmi dönem (" + ", ".join(notes) + ")", transform=ax.transAxes,
                ha="right", va="bottom", color=COLORS["muted"], fontsize=8.5)

    ax.yaxis.set_major_formatter(_metric_formatter(metric))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.grid(axis="y", color=COLORS["grid"], linewidth=0.7)
    ax.set_axisbelow(True)
    labels = [_period_label(p) for p in periods["donem"]]
    step = max(1, len(x) // 9)
    ax.set_xticks(x[::step], labels[::step])
    _title(fig, title if title is not None else f"Dönemsel {METRICS[metric].lower()}")
    fig.hover = HoverInfo("trend", ax, metric, periods, labels=labels, margins_px=margins)
    return fig


def _rounded_bars(ax, labels, values, color: str, height: float = 0.58) -> list:
    """Yatay, uçları yuvarlatılmış ve hafif gradyanlı çubuklar. Yuvarlama `update_bar_rounding` ile
    eksenin piksel oranına göre ayarlanır."""
    bars = []
    for i, value in enumerate(values):
        patch = FancyBboxPatch((0, i - height / 2), max(float(value), 0.0), height,
                               boxstyle="round,pad=0,rounding_size=0.001", linewidth=0,
                               facecolor=color, zorder=2)
        ax.add_patch(patch)
        # Hafif ışık: çubuğun üst yarısında yarı saydam şerit (görüntü katmanı yok → hızlı çizim).
        shine = FancyBboxPatch((0, i), max(float(value), 0.0), height / 2, boxstyle="round,pad=0,rounding_size=0.001",
                               linewidth=0, facecolor=(1, 1, 1, 0.10), zorder=2.1)
        ax.add_patch(shine)
        shine.set_clip_path(patch)  # şerit çubuğun yuvarlak sınırı dışına taşmaz
        patch.shine = shine
        bars.append(patch)
    ax.set_yticks(range(len(labels)), labels)
    return bars


def update_bar_rounding(fig: Figure) -> None:
    """Çubuk uçlarını yarım daire yapar (eksen boyutu değiştiğinde yeniden çağrılır)."""
    info = getattr(fig, "hover", None)
    if info is None or info.kind != "bar":
        return
    ax = info.ax
    bbox = ax.get_window_extent()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    if bbox.width <= 0 or bbox.height <= 0 or x1 == x0:
        return
    x_per_px = (x1 - x0) / bbox.width
    y_per_px = abs(y1 - y0) / bbox.height
    for patch in info.artists:
        for part in (patch, getattr(patch, "shine", None)):
            if part is None:
                continue
            h_px = part.get_height() / y_per_px
            radius_x = min(h_px / 2 * x_per_px, part.get_width() / 2 if part.get_width() > 0 else 0)
            part.set_boxstyle("round", pad=0, rounding_size=max(radius_x, 1e-9))
            part.set_mutation_aspect(y_per_px / x_per_px)


def bar_figure(summary, metric: str = "ciro_kurus", title: str = "", top: int | None = None,
               width: float = 6.0, height: float = 3.2, color: str | None = None) -> Figure:
    """Kategori/AVM karşılaştırması (yatay çubuk, büyükten küçüğe). summary: summarize_by çıktısı."""
    if summary is None or len(summary) == 0 or int(summary[metric].sum()) == 0:
        return empty_figure(width=width, height=height)
    data = summary.sort_values(metric, ascending=True, kind="mergesort")
    if top:
        data = data.tail(top)
    data = data.reset_index(drop=True)
    label_px = int(max(len(str(a)) for a in data["ad"]) * 7.2) + 22
    margins = (label_px, 18, 34 if title.strip() else 12, 30)
    fig, ax = _new_figure(width, height, margins)
    values = data[metric].to_numpy()
    ax.set_xlim(0, values.max() * 1.22)
    ax.set_ylim(-0.6, len(values) - 0.4)
    bars = _rounded_bars(ax, list(data["ad"]), values, color or COLORS["accent"])
    ax.xaxis.set_major_formatter(_metric_formatter(metric))
    ax.xaxis.set_major_locator(MaxNLocator(4))
    ax.tick_params(axis="y", colors=COLORS["text"], labelsize=9.5)
    ax.grid(axis="x", color=COLORS["grid"], linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    for i, value in enumerate(values):
        ax.text(value, i, "  " + _short_value_text(metric, int(value)), va="center", ha="left",
                color=COLORS["muted"], fontsize=9, zorder=3)
    _title(fig, title or METRICS[metric])
    fig.hover = HoverInfo("bar", ax, metric, data, artists=bars, labels=list(data["ad"]), margins_px=margins)
    update_bar_rounding(fig)
    return fig


def status_figure(counts: dict[str, int], width: float = 3.6, height: float = 3.2,
                  title: str = "Stok durumu dağılımı") -> Figure:
    """Stok durumu dağılımı (donut). Dilimler arası boşluk; etiketlerde adet ve yüzde."""
    order = ["Normal", "Kritik", "Tükendi"]
    values = [counts.get(k, 0) for k in order]
    total = sum(values)
    if total == 0:
        return empty_figure(width=width, height=height)
    margins = (8, 8, 34 if title.strip() else 8, 8)
    fig, ax = _new_figure(width, height, margins)
    ax.set_aspect("equal")
    wedges, _ = ax.pie(values, colors=[STATUS_COLORS[k] for k in order], startangle=90, counterclock=False,
                       center=(0, 0), radius=1.0,
                       wedgeprops={"width": 0.28, "edgecolor": "#1B2431", "linewidth": 2.2,
                                   "antialiased": True})
    ax.set_xlim(-1.15, 2.75)
    ax.set_ylim(-1.15, 1.15)
    center_value = ax.text(0, 0.1, format_int(total), ha="center", va="center", color=COLORS["text"],
                           fontsize=17, fontweight="semibold")
    center_label = ax.text(0, -0.22, "stok noktası", ha="center", va="center", color=COLORS["muted"],
                           fontsize=8.5)
    for i, (name, value) in enumerate(zip(order, values)):
        y = 0.38 - i * 0.38
        ax.add_patch(Circle((1.36, y), 0.065, facecolor=STATUS_COLORS[name], linewidth=0))
        ax.text(1.5, y, name, va="center", color=COLORS["text"], fontsize=9.5)
        ax.text(2.72, y, f"{value} · {format_percent(value / total, 0)}", va="center", ha="right",
                color=COLORS["muted"], fontsize=9)
    _title(fig, title)
    fig.hover = HoverInfo("donut", ax, "", dict(zip(order, values)), artists=list(wedges), labels=order,
                          margins_px=margins)
    fig.hover.center_texts = (center_value, center_label)
    return fig


def reorder_figure(by_category, width: float = 6.0, height: float = 3.2,
                   title: str = "Kategoriye göre önerilen sipariş") -> Figure:
    """Kategoriye göre önerilen sipariş adedi (yatay, yuvarlak uçlu çubuk)."""
    if by_category is None or len(by_category) == 0 or int(by_category["onerilen_siparis"].sum()) == 0:
        return empty_figure("Önerilen sipariş yok.", width=width, height=height)
    data = by_category.rename(columns={"kategori_adi": "ad", "onerilen_siparis": "adet"})
    data = data.assign(kod=data["kategori_kodu"], islem=0, ciro_kurus=0)
    fig = bar_figure(data, "adet", title, width=width, height=height, color=COLORS["critical"])
    fig.hover.ax.set_xlabel("adet")
    fig.hover.metric = "siparis"
    return fig


def save_png(fig: Figure, path, overwrite: bool = False, dpi: int = 150) -> Path:
    """Grafiği PNG olarak kaydeder (geçici dosya + güvenli değiştirme); dosyanın oluştuğunu doğrular."""
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    update_bar_rounding(fig)
    try:
        return atomic_write(path, lambda tmp: fig.savefig(tmp, dpi=dpi, facecolor=COLORS["bg"], format="png"))
    except ValueError as exc:
        raise ExportError(f"Grafik kaydedilemedi: {exc}") from exc
