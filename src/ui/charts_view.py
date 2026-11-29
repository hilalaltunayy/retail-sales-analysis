"""Etkileşimli Matplotlib grafiği (PySide6 içinde).

Performans: Figür bir kez çizilir; fare hareketinde yalnız vurgu katmanı (crosshair, vurgulu nokta/çubuk/
dilim) blitting ile güncellenir — tüm grafik yeniden oluşturulmaz. İpucu kartı ve kedi maskotu Qt
overlay widget'larıdır; fareyi engellemez ve PNG çıktısına girmez.
"""
from __future__ import annotations

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.patches import Wedge
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QLabel, QSizePolicy, QVBoxLayout, QWidget

from src.reporting import charts
from src.reporting.chart_tooltips import tooltip_content
from src.ui.mascot import CatMascot
from src.ui.theme import TOKENS
from src.ui.widgets import scroll_page


class QuietCanvas(FigureCanvasQTAgg):
    """Tekerlek olayını kullanmaz: grafik üzerinde tekerlek çevirmek sayfayı kaydırır."""

    def wheelEvent(self, event) -> None:  # noqa: N802
        if not scroll_page(self, event):
            event.ignore()


class ChartTooltip(QFrame):
    """Cam görünümlü küçük bilgi kartı (fareyi engellemez)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChartTip")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            f"#ChartTip {{ background: rgba(30, 40, 54, 0.96); border: 1px solid rgba(255,255,255,0.14);"
            f" border-top: 1px solid rgba(255,255,255,0.24); border-radius: 10px; }}"
            f"#ChartTip QLabel {{ background: transparent; }}"
            f"#TipTitle {{ font-weight: 600; font-size: 10pt; }}"
            f"#TipNote {{ color: {TOKENS['muted']}; font-size: 8.5pt; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(3)
        self.title = QLabel()
        self.title.setObjectName("TipTitle")
        self.body = QLabel()
        self.body.setTextFormat(Qt.RichText)
        self.note = QLabel()
        self.note.setObjectName("TipNote")
        self.note.setWordWrap(True)
        self.note.setMaximumWidth(230)
        for label in (self.title, self.body, self.note):
            layout.addWidget(label)
        self.fade: QPropertyAnimation | None = None
        self.hide()

    def set_content(self, content: dict) -> None:
        self.title.setText(content["title"])
        muted = TOKENS["muted"]
        rows = "".join(f"<tr><td style='color:{muted}; padding-right:14px'>{k}</td>"
                       f"<td align='right'>{v}</td></tr>" for k, v in content["rows"])
        self.body.setText(f"<table cellspacing='0' cellpadding='1'>{rows}</table>")
        self.note.setText(content.get("note", ""))
        self.note.setVisible(bool(content.get("note")))
        self.adjustSize()

    def show_animated(self, animate: bool) -> None:
        """140 ms belirme. Saydamlık efekti yalnız animasyon süresince bağlıdır; bitince kaldırılır
        (efekt kalıcı olsaydı ekran görüntüsü ve erişilebilirlik araçları kartı göremeyebilirdi)."""
        if self.isVisible():
            return
        self.show()
        self.raise_()
        if not animate:
            return
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(0.0)
        self.setGraphicsEffect(effect)
        self.fade = QPropertyAnimation(effect, b"opacity", self, duration=140, easingCurve=QEasingCurve.OutCubic)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.finished.connect(lambda: self.setGraphicsEffect(None))
        self.fade.start()


class InteractiveChart(QWidget):
    """Figure + fare etkileşimi. `mascot=True` yalnız aylık satış grafiğinde kullanılır."""

    def __init__(self, min_height: int = 260, mascot: bool = False, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(min_height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.canvas: QuietCanvas | None = None
        self.figure: Figure | None = None
        self.hover_index: int | None = None
        self.last_content: dict | None = None
        self._background = None
        self._overlay: list = []
        self.tooltip = ChartTooltip(self)
        self.mascot_enabled = mascot
        self.mascot = CatMascot(self) if mascot else None
        self.animations = True

    # ------------------------------------------------------------ yaşam döngüsü
    def set_figure(self, figure: Figure) -> None:
        if self.canvas is not None:
            self._layout.removeWidget(self.canvas)
            self.canvas.setParent(None)
            self.canvas.deleteLater()
        self.figure = figure
        self.hover_index = None
        self._background = None
        # Ekranda zemin saydam: grafik cam panelin gradyanıyla bütünleşir (PNG çıktısı düz zeminlidir).
        figure.patch.set_alpha(0.0)
        for ax in figure.axes:
            ax.set_facecolor("none")
        self.canvas = QuietCanvas(figure)
        self.canvas.setStyleSheet("background: transparent;")
        self.canvas.setFocusPolicy(Qt.NoFocus)
        self.canvas.setMouseTracking(True)
        self._layout.addWidget(self.canvas)
        self._build_overlay()
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("figure_leave_event", lambda _e: self.clear_hover())
        self.canvas.mpl_connect("resize_event", self._on_resize)
        self.canvas.mpl_connect("draw_event", self._on_draw)
        self.tooltip.raise_()
        if self.mascot is not None:
            self.mascot.raise_()
        self.clear_hover()
        self.canvas.draw_idle()

    def set_mascot_enabled(self, enabled: bool) -> None:
        """Tercih: maskot ve ek animasyonlar. Kapalıyken klasik ipucu çalışmaya devam eder."""
        self.animations = enabled
        if self.mascot is not None:
            self.mascot.animations_enabled = enabled
            if not enabled:
                self.mascot.hide()

    @property
    def info(self) -> charts.HoverInfo | None:
        return getattr(self.figure, "hover", None)

    def _on_resize(self, _event) -> None:
        if self.info is not None:
            charts.apply_margins(self.figure, self.info.margins_px)
            charts.update_bar_rounding(self.figure)

    def _on_draw(self, _event) -> None:
        if getattr(self.canvas, "_is_saving", False):
            return  # PNG kaydı sırasında vurgu/ipucu katmanı dosyaya girmez
        self._background = self.canvas.copy_from_bbox(self.figure.bbox)
        if self.hover_index is not None or (self.info is not None and self.info.kind == "donut"):
            self._draw_overlay()

    # ------------------------------------------------------------ vurgu katmanı
    def _build_overlay(self) -> None:
        info = self.info
        self._overlay = []
        if info is None or info.kind == "empty":
            return
        ax = info.ax
        if info.kind == "trend":
            self._vline = ax.axvline(0, color=TOKENS["muted"], linewidth=1, linestyle=(0, (2, 3)), alpha=0.7,
                                     animated=True)
            self._halo = ax.plot([0], [0], "o", markersize=15, color=TOKENS["accent"], alpha=0.22,
                                 animated=True)[0]
            self._dot = ax.plot([0], [0], "o", markersize=8, markerfacecolor=TOKENS["accent"],
                                markeredgecolor=TOKENS["text"], markeredgewidth=1.5, animated=True)[0]
            self._overlay = [self._vline, self._halo, self._dot]
            for artist in self._overlay:
                artist.set_visible(False)
        elif info.kind == "donut":
            # Ortadaki toplam metinleri arka plandan çıkarılır ve vurgu katmanında çizilir; böylece seçili
            # dilime göre güncellenebilir (saydam zeminde örtü dairesi gerekmez).
            self._center_value, self._center_label = info.center_texts
            for text in info.center_texts:
                text.set_animated(True)
            self._wedge = Wedge((0, 0), 1.06, 0, 1, width=0.36, facecolor="#FFFFFF", edgecolor="none",
                                animated=True)
            ax.add_patch(self._wedge)
            self._overlay = [self._wedge, self._center_value, self._center_label]
            self._wedge.set_visible(False)

    def _draw_overlay(self) -> None:
        """Vurgu katmanını blit ile çizer. Matplotlib kaydederken 'animated' nesneleri de çizdiği için
        vurgu nesneleri yalnız bu çizim sırasında görünür tutulur (PNG'ye girmez)."""
        for artist in self._overlay:
            artist.set_visible(True)
        try:
            self._paint_overlay()
        finally:
            for artist in self._overlay:
                artist.set_visible(False)
            if self.info is not None and self.info.kind == "donut":
                self._center_value.set_text(str(sum(self.info.data.values())))
                self._center_label.set_text("stok noktası")
                self._center_value.set_visible(True)
                self._center_label.set_visible(True)

    def _paint_overlay(self) -> None:
        info, i = self.info, self.hover_index
        if self._background is None or info is None:
            return
        if i is None:  # vurgu yok: yalnız donut'un varsayılan orta metni çizilir
            self.canvas.restore_region(self._background)
            if info.kind == "donut":
                total = sum(info.data.values())
                self._center_value.set_text(str(total))
                self._center_label.set_text("stok noktası")
                info.ax.draw_artist(self._center_value)
                info.ax.draw_artist(self._center_label)
            self.canvas.blit(self.figure.bbox)
            return
        self.canvas.restore_region(self._background)
        ax = info.ax
        if info.kind == "trend":
            y = float(info.data.iloc[i][info.metric])
            self._vline.set_xdata([i, i])
            self._halo.set_data([i], [y])
            self._dot.set_data([i], [y])
            for artist in self._overlay:
                ax.draw_artist(artist)
        elif info.kind == "bar":
            patch = info.artists[i]
            original = patch.get_facecolor()
            color = QColor.fromRgbF(*original[:3]).lighter(125)
            patch.set_facecolor(color.name())
            patch.set_edgecolor("#FFFFFF")
            patch.set_linewidth(1.0)
            ax.draw_artist(patch)
            patch.set_facecolor(original)
            patch.set_linewidth(0)
        elif info.kind == "donut":
            wedge = info.artists[i]
            self._wedge.set_theta1(wedge.theta1)
            self._wedge.set_theta2(wedge.theta2)
            color = QColor.fromRgbF(*wedge.get_facecolor()[:3]).lighter(115)
            self._wedge.set_facecolor(color.name())
            name = info.labels[i]
            total = sum(info.data.values())
            self._center_value.set_text(str(info.data[name]))
            share = info.data[name] / total if total else 0
            self._center_label.set_text(f"{name} · %{share * 100:.0f}".replace(".", ","))
            for artist in self._overlay:
                ax.draw_artist(artist)
        self.canvas.blit(self.figure.bbox)

    # ------------------------------------------------------------ fare
    def index_at(self, event) -> int | None:
        """Fare konumuna en yakın gerçek veri noktası (yoksa None)."""
        info = self.info
        if info is None or info.kind == "empty" or event.inaxes is not info.ax or event.xdata is None:
            return None
        if info.kind == "trend":
            i = int(round(event.xdata))
            return i if 0 <= i < len(info.data) else None
        if info.kind == "bar":
            i = int(round(event.ydata))
            return i if 0 <= i < len(info.artists) and abs(event.ydata - i) <= 0.4 else None
        if info.kind == "donut":
            r = float(np.hypot(event.xdata, event.ydata))
            if not 0.7 <= r <= 1.08:
                return None
            for i, wedge in enumerate(info.artists):
                if wedge.contains(event)[0]:
                    return i
        return None

    def _on_motion(self, event, gui_pos: QPoint | None = None) -> None:
        index = self.index_at(event)
        if index is None:
            self.clear_hover()
            return
        if index != self.hover_index:
            self.hover_index = index
            self._draw_overlay()
            self.last_content = tooltip_content(self.info, index)
            self.tooltip.set_content(self.last_content)
            if self.mascot is not None and self.mascot_enabled and self.animations:
                self.mascot.set_mood(self.last_content["mood"], animate=True)
        self.tooltip.show_animated(self.animations)
        if self.mascot is not None and self.mascot_enabled and self.animations:
            self.mascot.show()
            self.mascot.raise_()
        if gui_pos is None:
            gui_pos = event.guiEvent.position().toPoint() if event.guiEvent is not None else QPoint(0, 0)
        self._place_overlays(self.canvas.mapTo(self, gui_pos))

    def _place_overlays(self, cursor: QPoint) -> None:
        tip = self.tooltip
        x = cursor.x() + 18
        if x + tip.width() > self.width() - 4:
            x = cursor.x() - tip.width() - 18
        y = max(4, min(cursor.y() - tip.height() - 14, self.height() - tip.height() - 4))
        tip.move(max(4, x), y)
        if self.mascot is not None and self.mascot.isVisible():
            cat = self.mascot
            cx = tip.x() + tip.width() - cat.width() + 6 if x > cursor.x() else tip.x() - 6
            cy = tip.y() + tip.height() - 6
            if cy + cat.height() > self.height():
                cy = tip.y() - cat.height() + 6
            cat.move(max(0, min(cx, self.width() - cat.width())), max(0, cy))

    def clear_hover(self) -> None:
        had = self.hover_index is not None
        self.hover_index = None
        self.tooltip.hide()
        if self.mascot is not None:
            self.mascot.hide()
            self.mascot.mood = "calm"
        if had and self._background is not None and self.canvas is not None:
            self._draw_overlay()

    def hover_point(self, index: int) -> None:
        """Testler ve klavye için: verilen veri noktasının üzerine fareyi getirir (gerçek olay üretir)."""
        from matplotlib.backend_bases import MouseEvent

        info = self.info
        if info is None or info.kind == "empty":
            return
        if info.kind == "trend":
            xy = info.ax.transData.transform((index, float(info.data.iloc[index][info.metric]) / 2))
        elif info.kind == "bar":
            xy = info.ax.transData.transform((float(info.artists[index].get_width()) / 2, index))
        else:
            wedge = info.artists[index]
            angle = np.deg2rad((wedge.theta1 + wedge.theta2) / 2)
            xy = info.ax.transData.transform((0.86 * np.cos(angle), 0.86 * np.sin(angle)))
        event = MouseEvent("motion_notify_event", self.canvas, xy[0], xy[1])
        ratio = self.canvas.device_pixel_ratio or 1
        height_px = self.figure.bbox.height
        self._on_motion(event, QPoint(int(xy[0] / ratio), int((height_px - xy[1]) / ratio)))
