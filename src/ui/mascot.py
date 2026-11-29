"""Aylık ciro grafiğinde fareyi izleyen küçük kedi maskotu (yalnız QPainter; dış görsel yok).

Ruh hâli verinin kendisinden gelir (`src/analysis/sales.py::mascot_mood`):
- calm  : sıradan nokta (hafif gülümseme)
- happy : karşılaştırılabilir dönemlerin gerçek en yüksek noktası (kısa kutlama: parıltılar)
- sad   : gerçek en düşük nokta (kısa gözyaşı animasyonu)
Animasyon yalnız ruh hâli/nokta değişince bir kez oynar; sürekli çalışan animasyon yoktur.
Widget fareyi engellemez (WA_TransparentForMouseEvents).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from src.ui.theme import TOKENS

MOODS = ("calm", "happy", "sad")


class CatMascot(QWidget):
    SIZE = 64

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.mood = "calm"
        self.phase = 1.0           # 0 → 1 tek seferlik animasyon ilerlemesi
        self.play_count = 0        # testler için: kaç kez animasyon başladı
        self.animations_enabled = True
        self._animation = QVariantAnimation(self, duration=900, startValue=0.0, endValue=1.0,
                                            easingCurve=QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._set_phase)
        self.hide()

    def _set_phase(self, value) -> None:
        self.phase = float(value)
        self.update()

    def set_mood(self, mood: str, animate: bool = True) -> None:
        if mood not in MOODS:
            raise ValueError(f"Bilinmeyen ruh hâli: {mood}")
        changed = mood != self.mood
        self.mood = mood
        if changed and animate and self.animations_enabled and mood in ("happy", "sad"):
            self.play_count += 1
            self._animation.stop()
            self._animation.start()
        elif changed:
            self.phase = 1.0
        self.update()

    # ------------------------------------------------------------ çizim
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.SIZE / 64.0
        p.scale(s, s)
        bob = math.sin(self.phase * math.pi) * (2.5 if self.mood == "happy" else 0.0)
        p.translate(0, -bob)
        line = QColor(TOKENS["muted"])
        fur = QColor("#243041")
        inner = QColor(99, 199, 184, 110)
        pen = QPen(line, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        # kuyruk
        tail = QPainterPath(QPointF(44, 54))
        tail.cubicTo(QPointF(58, 54), QPointF(58, 40), QPointF(52, 36))
        p.setPen(QPen(line, 3.2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        # gövde
        p.setPen(pen)
        p.setBrush(fur)
        p.drawEllipse(QRectF(17, 38, 30, 20))
        # kulaklar
        left_ear = QPainterPath(QPointF(17, 27))
        left_ear.lineTo(20, 10)
        left_ear.lineTo(30, 20)
        right_ear = QPainterPath(QPointF(47, 27))
        right_ear.lineTo(44, 10)
        right_ear.lineTo(34, 20)
        for ear in (left_ear, right_ear):
            ear.closeSubpath()
            p.drawPath(ear)
        p.setPen(Qt.NoPen)
        p.setBrush(inner)
        p.drawPolygon([QPointF(20, 23), QPointF(21.5, 14), QPointF(27, 20)])
        p.drawPolygon([QPointF(44, 23), QPointF(42.5, 14), QPointF(37, 20)])
        # baş
        p.setPen(pen)
        p.setBrush(fur)
        p.drawEllipse(QRectF(15, 16, 34, 28))
        self._face(p)
        self._effects(p)

    def _face(self, p: QPainter) -> None:
        eye = QColor(TOKENS["text"])
        p.setPen(QPen(eye, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(eye)
        if self.mood == "happy":       # mutlu: ^ ^ gözler, açık gülümseme
            for cx in (25, 39):
                arc = QPainterPath(QPointF(cx - 3, 30))
                arc.quadTo(QPointF(cx, 26), QPointF(cx + 3, 30))
                p.setBrush(Qt.NoBrush)
                p.drawPath(arc)
            mouth = QPainterPath(QPointF(28, 35))
            mouth.quadTo(QPointF(32, 40), QPointF(36, 35))
            mouth.closeSubpath()
            p.setBrush(QColor(229, 118, 118, 170))
            p.drawPath(mouth)
        elif self.mood == "sad":       # üzgün: aşağı bakan gözler, küçük asık ağız
            for cx in (25, 39):
                p.drawEllipse(QPointF(cx, 31), 1.7, 1.7)
                brow = QPainterPath(QPointF(cx - 3.5, 26.5 if cx < 32 else 28))
                brow.lineTo(cx + 3.5, 28 if cx < 32 else 26.5)
                p.setBrush(Qt.NoBrush)
                p.drawPath(brow)
                p.setBrush(eye)
            mouth = QPainterPath(QPointF(29, 38))
            mouth.quadTo(QPointF(32, 35), QPointF(35, 38))
            p.setBrush(Qt.NoBrush)
            p.drawPath(mouth)
        else:                          # sakin: nokta gözler, hafif gülümseme
            for cx in (25, 39):
                p.drawEllipse(QPointF(cx, 30), 1.8, 1.8)
            mouth = QPainterPath(QPointF(29.5, 35.5))
            mouth.quadTo(QPointF(32, 37.5), QPointF(34.5, 35.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(mouth)
        # bıyıklar
        p.setPen(QPen(QColor(TOKENS["muted"]), 0.9, Qt.SolidLine, Qt.RoundCap))
        for side in (-1, 1):
            for dy in (-1.5, 1.5):
                p.drawLine(QPointF(32 + side * 6, 34 + dy * 0.4), QPointF(32 + side * 14, 33 + dy))

    def _effects(self, p: QPainter) -> None:
        t = self.phase
        if self.mood == "sad" and t < 1.0:          # gözyaşı aşağı kayar ve kaybolur
            drop = QColor(TOKENS["accent2"])
            drop.setAlpha(int(230 * (1 - t)))
            p.setPen(Qt.NoPen)
            p.setBrush(drop)
            y = 33 + 13 * t
            path = QPainterPath(QPointF(41, y - 3))
            path.quadTo(QPointF(43.4, y + 1), QPointF(41, y + 2))
            path.quadTo(QPointF(38.6, y + 1), QPointF(41, y - 3))
            p.drawPath(path)
        if self.mood == "happy" and t < 1.0:        # küçük parıltılar dışa açılıp söner
            spark = QColor(TOKENS["critical"])
            spark.setAlpha(int(255 * (1 - t)))
            p.setPen(QPen(spark, 1.4, Qt.SolidLine, Qt.RoundCap))
            for angle in (-150, -110, -70, -30):
                rad = math.radians(angle)
                r1, r2 = 26 + 6 * t, 30 + 9 * t
                c = QPointF(32, 30)
                p.drawLine(c + QPointF(math.cos(rad) * r1, math.sin(rad) * r1),
                           c + QPointF(math.cos(rad) * r2, math.sin(rad) * r2))
