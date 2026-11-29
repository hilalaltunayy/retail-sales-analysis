"""Ekranların ortak kullandığı arayüz bileşenleri (hesap YAPMAZ, yalnız gösterir).

- GlassFrame: QPainter ile çizilen cam yüzey (gradyan, iç vurgu, ince ışık kenarı, kısa hover animasyonu).
- StatusDelegate: durum hücresinde kenar yumuşatmalı vektörel nokta + metin (her DPI'da keskin).
- SearchBox: ikonlu, temizlenebilir, sonuç sayılı, gecikmeli (debounce) arama kutusu.
- SearchableChecklist: aranabilir çoklu seçim (rapor kapsamı için kesin kod listesi verir).
- Kaydırma: küçük tablolar içerik yüksekliğinde (iç kaydırma çubuğu yok); büyük tablolar kendi
  kaydırma alanında ve sınıra gelince tekerlek olayını sayfaya bırakır.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from PySide6.QtCore import (QAbstractTableModel, QEasingCurve, QEvent, QObject, QPointF, QRectF,
                            QSettings, Qt, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QApplication,
                               QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSizePolicy,
                               QStyledItemDelegate, QStyle, QTableView, QVBoxLayout, QWidget)

from src.ui.theme import SPACE, STATUS_COLORS, TOKENS, search_icon
from src.utils.formatting import format_date, format_decimal, format_int, format_percent, format_tl
from src.utils.search import normalize_text

HOVER_MS = 160
# Qt rolleri tam sayı olarak gelir; enum karşılaştırması PySide6'da yavaştır (≈8 µs), bu yüzden
# roller bir kez tam sayıya çevrilir (tablo hücresi başına onlarca çağrı yapılır).
ROLE_DISPLAY = Qt.ItemDataRole.DisplayRole.value
ROLE_TOOLTIP = Qt.ItemDataRole.ToolTipRole.value
ROLE_ACCESSIBLE = Qt.ItemDataRole.AccessibleTextRole.value
ROLE_ALIGN = Qt.ItemDataRole.TextAlignmentRole.value
TEXT_ROLES = frozenset((ROLE_DISPLAY, ROLE_TOOLTIP, ROLE_ACCESSIBLE))


def settings() -> QSettings:
    return QSettings("YBS Python Projesi", "Satis ve Stok Analizi")


# ---------------------------------------------------------------- cam yüzey
class GlassFrame(QFrame):
    """Yarı saydam cam yüzey. variant: 'panel' (sakin) | 'kpi' (belirgin) | 'toolbar' (filtre şeridi)."""

    def __init__(self, variant: str = "panel", accent: str | None = None, parent=None):
        super().__init__(parent)
        self.variant = variant
        self.accent = QColor(accent or TOKENS["accent"])
        self._hover = 0.0
        self._animation = QVariantAnimation(self, duration=HOVER_MS, easingCurve=QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._set_hover)
        self.setAttribute(Qt.WA_Hover, True)
        if variant == "kpi":
            shadow = QGraphicsDropShadowEffect(self, blurRadius=22, xOffset=0, yOffset=6)
            shadow.setColor(QColor(0, 0, 0, 110))
            self.setGraphicsEffect(shadow)

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_to(self, target: float) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._hover)
        self._animation.setEndValue(target)
        self._animation.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_to(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 12.0 if self.variant == "kpi" else 10.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        h = self._hover
        # 1) Katmanlı yüzey: diyagonal gradyan
        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self.variant == "kpi":
            base.setColorAt(0.0, QColor(34, 46, 62, 236 + int(10 * h)))
            base.setColorAt(0.55, QColor(24, 32, 44, 236))
            base.setColorAt(1.0, QColor(19, 26, 36, 240))
        else:
            base.setColorAt(0.0, QColor(28, 37, 50, 226 + int(14 * h)))
            base.setColorAt(1.0, QColor(20, 27, 37, 232))
        painter.fillPath(path, base)
        # 2) Ölçülü radyal ışık (sol üst); KPI'da vurgu rengiyle çok hafif renklenir
        glow = QRadialGradient(rect.left() + rect.width() * 0.18, rect.top(), max(rect.width(), 1) * 0.75)
        tint = QColor(self.accent) if self.variant == "kpi" else QColor(255, 255, 255)
        tint.setAlpha(int((26 if self.variant == "kpi" else 9) + 14 * h))
        glow.setColorAt(0.0, tint)
        tint.setAlpha(0)
        glow.setColorAt(1.0, tint)
        painter.fillPath(path, glow)
        # 3) İç vurgu: üst kenarda 1 px ışık yansıması
        painter.save()
        painter.setClipPath(path)
        highlight = QLinearGradient(rect.left(), 0, rect.right(), 0)
        highlight.setColorAt(0.0, QColor(255, 255, 255, 0))
        highlight.setColorAt(0.3, QColor(255, 255, 255, int(34 + 24 * h)))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(highlight, 1.0))
        painter.drawLine(QPointF(rect.left() + radius, rect.top() + 1.0),
                         QPointF(rect.right() - radius, rect.top() + 1.0))
        painter.restore()
        # 4) İnce ışık kenarı: üstte daha parlak, altta sönük; hover'da vurgu rengine kayar
        border = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        top = QColor(255, 255, 255, int(30 + 10 * h))
        if self.variant == "kpi" and h > 0:
            top = QColor(self.accent.red(), self.accent.green(), self.accent.blue(), int(30 + 70 * h))
        border.setColorAt(0.0, top)
        border.setColorAt(1.0, QColor(255, 255, 255, int(10 + 8 * h)))
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path)


def page_scaffold(title: str, context: str = "", scrollable: bool = True) -> tuple[QWidget, QVBoxLayout, QLabel]:
    """Sayfa iskeleti: başlık + içerik düzeni. scrollable=False: sayfa kaymaz, içerik pencereyi doldurur."""
    page = QWidget()
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    body = QWidget()
    body.setObjectName("PageBody")
    layout = QVBoxLayout(body)
    layout.setContentsMargins(SPACE["xl"], SPACE["l"], SPACE["xl"], SPACE["l"])
    layout.setSpacing(SPACE["m"])
    header = QHBoxLayout()
    title_label = QLabel(title)
    title_label.setObjectName("PageTitle")
    context_label = QLabel(context)
    context_label.setObjectName("PageContext")
    context_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    context_label.setWordWrap(True)
    header.addWidget(title_label)
    header.addStretch(1)
    header.addWidget(context_label, 2)
    layout.addLayout(header)
    if scrollable:
        scroll = QScrollArea()
        scroll.setObjectName("PageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(body)
        outer.addWidget(scroll)
    else:
        outer.addWidget(body)
    return page, layout, context_label


class Panel(GlassFrame):
    """Başlıklı cam yüzey. `body` düzenine içerik eklenir; `head` sağ tarafına kontrol eklenebilir."""

    def __init__(self, title: str = "", hint: str = "", parent=None, variant: str = "panel"):
        super().__init__(variant, parent=parent)
        self.setObjectName("Panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE["l"], SPACE["m"], SPACE["l"], SPACE["m"])
        layout.setSpacing(SPACE["s"])
        self.head = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setObjectName("PanelTitle")
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName("PanelHint")
        self.hint_label.setWordWrap(True)
        self.hint_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.head.addWidget(self.title_label)
        self.head.addStretch(1)
        self.head.addWidget(self.hint_label, 2)
        if title or hint:
            layout.addLayout(self.head)
        self.body = QVBoxLayout()
        self.body.setSpacing(SPACE["s"])
        layout.addLayout(self.body)


class KpiCard(GlassFrame):
    """KPI kartı. emphasis=True: ana gösterge (daha büyük değer)."""

    def __init__(self, label: str, accent: str | None = None, emphasis: bool = False, parent=None):
        super().__init__("kpi", accent=accent, parent=parent)
        self.setObjectName("Kpi")
        self.setMinimumHeight(98)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE["l"] + 2, SPACE["m"] + 2, SPACE["l"], SPACE["m"])
        layout.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("KpiLabel")
        self.value = QLabel("—")
        self.value.setObjectName("KpiValueLarge" if emphasis else "KpiValue")
        self.value.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if accent:
            self.value.setStyleSheet(f"color: {accent};")
        self.sub = QLabel("")
        self.sub.setObjectName("KpiSub")
        self.sub.setWordWrap(True)
        layout.addWidget(self.label)
        layout.addWidget(self.value)
        layout.addWidget(self.sub)
        layout.addStretch(1)

    def set(self, value: str, sub: str = "") -> None:
        self.value.setText(value)
        self.sub.setText(sub)


def labeled(label: str, widget: QWidget) -> QWidget:
    """Form alanı: küçük etiket + kontrol (alt alta)."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    text = QLabel(label)
    text.setObjectName("FieldLabel")
    text.setBuddy(widget)
    layout.addWidget(text)
    layout.addWidget(widget)
    return box


def notice(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Notice")
    label.setWordWrap(True)
    return label


# ---------------------------------------------------------------- arama
class SearchBox(QWidget):
    """Arama kutusu + sonuç sayısı + kapsam etiketi. `changed(str)` gecikmeli yayınlanır."""

    changed = Signal(str)

    def __init__(self, placeholder: str, scope: str = "", delay_ms: int = 160, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE["s"])
        self.edit = QLineEdit()
        self.edit.setObjectName("Search")
        self.edit.setPlaceholderText(placeholder)
        self.edit.setClearButtonEnabled(True)
        self.edit.addAction(search_icon(), QLineEdit.LeadingPosition)
        self.edit.setAccessibleName(placeholder)
        self.count = QLabel("")
        self.count.setObjectName("SearchCount")
        self.count.setMinimumWidth(70)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.count)
        self.scope = QLabel(scope)
        self.scope.setObjectName("SearchScope")
        self.scope.setVisible(bool(scope))
        layout.addWidget(self.scope)
        self._timer = QTimer(self, singleShot=True, interval=delay_ms)
        self._timer.timeout.connect(lambda: self.changed.emit(self.edit.text()))
        self.edit.textChanged.connect(lambda _t: self._timer.start())
        self.edit.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.edit and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self.edit.text():
            self.edit.clear()
            return True
        return super().eventFilter(obj, event)

    def text(self) -> str:
        return self.edit.text()

    def set_text_now(self, text: str) -> None:
        """Gecikme olmadan arar (testler ve programatik kullanım)."""
        self.edit.setText(text)
        self._timer.stop()
        self.changed.emit(text)

    def set_count(self, shown: int, total: int, unit: str = "kayıt") -> None:
        empty = shown == 0 and total > 0
        if not self.edit.text().strip():
            self.count.setText(f"{format_int(total)} {unit}")
        elif empty:
            self.count.setText("Sonuç yok")
        else:
            self.count.setText(f"{format_int(shown)} / {format_int(total)}")
        self.count.setProperty("empty", empty)
        self.count.style().unpolish(self.count)
        self.count.style().polish(self.count)


class SearchableChecklist(QWidget):
    """Aranabilir çoklu seçim listesi. `selected_codes()` kesin kod listesi döndürür (None = hepsi)."""

    selection_changed = Signal()

    def __init__(self, options: dict[str, str], noun: str, parent=None):
        super().__init__(parent)
        self.options, self.noun = options, noun
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(f"{noun} ara…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(search_icon(), QLineEdit.LeadingPosition)
        self.list = QListWidget()
        self.list.setObjectName("Checklist")
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for code, name in sorted(options.items(), key=lambda item: item[1].casefold()):
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, code)
            item.setData(Qt.UserRole + 1, normalize_text(name))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.list.addItem(item)
        row_h = self.list.sizeHintForRow(0) if self.list.count() else 24
        self.list.setFixedHeight(row_h * len(options) + 12)
        foot = QHBoxLayout()
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        self.all_button = QPushButton("Tümü")
        self.none_button = QPushButton("Hiçbiri")
        for button in (self.all_button, self.none_button):
            button.setObjectName("Link")
            button.setCursor(Qt.PointingHandCursor)
        foot.addWidget(self.summary, 1)
        foot.addWidget(self.all_button)
        foot.addWidget(self.none_button)
        layout.addWidget(self.search)
        layout.addWidget(self.list)
        layout.addLayout(foot)
        self.search.textChanged.connect(self._filter)
        self.list.itemChanged.connect(self._changed)
        self.all_button.clicked.connect(lambda: self.set_all(True))
        self.none_button.clicked.connect(lambda: self.set_all(False))
        self._update_summary()

    def _filter(self, text: str) -> None:
        tokens = normalize_text(text).split()
        for i in range(self.list.count()):
            item = self.list.item(i)
            haystack = item.data(Qt.UserRole + 1)
            item.setHidden(not all(token in haystack for token in tokens))

    def _changed(self, _item=None) -> None:
        self._update_summary()
        self.selection_changed.emit()

    def set_all(self, checked: bool) -> None:
        """Görünen öğeleri işaretler/kaldırır (aramayla daraltılmışsa yalnız görünenler)."""
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            item = self.list.item(i)
            if not item.isHidden():
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.list.blockSignals(False)
        self._changed()

    def checked_codes(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def selected_codes(self) -> list[str] | None:
        """Hepsi seçiliyse None (filtre yok), aksi hâlde seçili kodlar (boş liste = seçim yok)."""
        codes = self.checked_codes()
        return None if len(codes) == len(self.options) else codes

    def _update_summary(self) -> None:
        n = len(self.checked_codes())
        plural = "AVM'ler" if self.noun == "AVM" else "kategoriler"
        singular = "AVM" if self.noun == "AVM" else "kategori"
        if n == len(self.options):
            self.summary.setText(f"Tüm {plural} ({n})")
        elif n == 0:
            self.summary.setText(f"Hiç {singular} seçilmedi")
        else:
            self.summary.setText(f"{n} {singular} seçili")


# ---------------------------------------------------------------- tablo modeli
@dataclass
class Column:
    key: str
    header: str
    kind: str = "text"   # text | int | dec | tl | pct | date | status | ratio | bytes
    width: int | None = None
    tooltip: str = ""


class DataFrameModel(QAbstractTableModel):
    """pandas DataFrame'i Qt tablosuna bağlar. Yalnız ekrandaki hücreler çizilir (99.457 satır için
    QWidget üretilmez). Sıralama pandas ile modelde yapılır ve yeni veri gelince korunur."""

    RAW_ROLE = Qt.ItemDataRole.UserRole.value + 1
    NUMERIC = ("int", "dec", "tl", "pct", "ratio")
    DISPLAY_CACHE_ROWS = 5000

    def __init__(self, columns: list[Column], parent=None):
        super().__init__(parent)
        self.columns = columns
        self.frame = pd.DataFrame()
        self._values: list[list] = [[] for _ in columns]
        self._sort: tuple[int, Qt.SortOrder] | None = None
        self._display_cache = None
        self._align = [int((Qt.AlignRight if c.kind in self.NUMERIC else Qt.AlignLeft) | Qt.AlignVCenter)
                       for c in columns]

    def set_frame(self, frame: pd.DataFrame) -> None:
        self.beginResetModel()
        self.frame = frame.reset_index(drop=True)
        if self._sort is not None and len(self.frame):
            self.frame = self._sorted(self.frame, *self._sort)
        self._cache_values()
        self.endResetModel()

    def _cache_values(self) -> None:
        # Tarih sütunları numpy dizisi olarak kalır (99.457 Timestamp nesnesi üretilmez).
        self._values = ([self.frame[c.key].to_numpy() if c.kind == "date" else self.frame[c.key].tolist()
                         for c in self.columns] if len(self.frame) else [[] for _ in self.columns])
        # Küçük tablolarda görüntü metinleri bir kez hazırlanır (sütun genişliği hesabı tüm satırları okur).
        small = len(self.frame) <= self.DISPLAY_CACHE_ROWS
        self._display_cache = ([[self._display(c.kind, v) for v in values] for c, values in
                                zip(self.columns, self._values)] if small else None)

    def _sorted(self, frame: pd.DataFrame, column: int, order) -> pd.DataFrame:
        key = self.columns[column].key
        return frame.sort_values(key, ascending=order == Qt.AscendingOrder, kind="mergesort",
                                 key=(lambda s: s.map(normalize_text)) if self.columns[column].kind in
                                 ("text", "status") and len(frame) <= 5000 else None).reset_index(drop=True)

    def sort(self, column: int, order=Qt.AscendingOrder) -> None:
        """Başlığa tıklanınca pandas ile sıralar; arama sonucu değişince de aynı sıra korunur."""
        if column < 0:
            return
        self._sort = (column, order)
        if not len(self.frame):
            return
        self.layoutAboutToBeChanged.emit()
        self.frame = self._sorted(self.frame, column, order)
        self._cache_values()
        self.layoutChanged.emit()

    def value(self, row: int, key: str):
        return self.frame.at[row, key]

    def rowCount(self, parent=None) -> int:  # noqa: N802
        return 0 if parent is not None and parent.isValid() else len(self.frame)

    def columnCount(self, parent=None) -> int:  # noqa: N802
        return 0 if parent is not None and parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):  # noqa: N802
        role = int(role)
        if role == ROLE_DISPLAY:
            return self.columns[section].header if orientation == Qt.Horizontal else None
        if role == ROLE_ALIGN:
            return self._align[section] if orientation == Qt.Horizontal else None
        if role == ROLE_TOOLTIP and orientation == Qt.Horizontal:
            return self.columns[section].tooltip or None
        return None

    def data(self, index, role=Qt.DisplayRole):
        # Rol önce kontrol edilir: Qt her hücre için birçok rol sorar, çoğu None döner.
        role = int(role)
        if role in TEXT_ROLES:  # ipucu: kısaltılmış metnin tamamı
            col, row = index.column(), index.row()
            if self._display_cache is not None:
                return self._display_cache[col][row]
            return self._display(self.columns[col].kind, self._values[col][row])
        if role == ROLE_ALIGN:
            return self._align[index.column()]
        if role == self.RAW_ROLE:
            value = self._values[index.column()][index.row()]
            if isinstance(value, (pd.Timestamp, np.datetime64)):
                return pd.Timestamp(value).timestamp()
            return value
        return None

    @staticmethod
    def _display(kind: str, value) -> str:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return ""
        match kind:
            case "int":
                return format_int(value)
            case "tl":
                return format_tl(int(value))
            case "pct":
                return format_percent(value)
            case "date":
                return format_date(pd.Timestamp(value) if isinstance(value, np.datetime64) else value)
            case "ratio":
                return format_percent(value, 0)
            case "dec":
                return format_decimal(value, 2)
            case "bytes":
                from src.utils.formatting import format_bytes
                return format_bytes(int(value))
            case _:
                return str(value)


class StatusDelegate(QStyledItemDelegate):
    """Durum hücresi: QPainter ile kenar yumuşatmalı daire + renkli metin. Bitmap kullanılmaz."""

    DOT = 8.0
    GAP = 8.0

    def paint(self, painter: QPainter, option, index) -> None:
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else QApplication.style()
        text = option.text
        option.text = ""
        style.drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)  # zemin/seçim
        color = QColor(STATUS_COLORS.get(text, TOKENS["muted"]))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect)
        cy = rect.center().y()
        x = rect.left() + 10
        painter.setPen(Qt.NoPen)
        halo = QColor(color)
        halo.setAlpha(46)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(x + self.DOT / 2, cy), self.DOT / 2 + 2.5, self.DOT / 2 + 2.5)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(x + self.DOT / 2, cy), self.DOT / 2, self.DOT / 2)
        painter.setPen(color)
        text_rect = QRectF(x + self.DOT + self.GAP, rect.top(), rect.right() - x - self.DOT - self.GAP, rect.height())
        painter.drawText(text_rect, int(Qt.AlignLeft | Qt.AlignVCenter),
                         option.fontMetrics.elidedText(text, Qt.ElideRight, int(text_rect.width())))
        painter.restore()


class RatioBarDelegate(QStyledItemDelegate):
    """Stok / hedef oranını ince bir çubuk ve yüzde metniyle çizer (renk satırın durumuna göre)."""

    def __init__(self, model: DataFrameModel, status_key: str = "durum", parent=None):
        super().__init__(parent)
        self.model = model
        self.status_key = status_key

    def paint(self, painter: QPainter, option, index) -> None:
        ratio = float(index.data(DataFrameModel.RAW_ROLE) or 0.0)
        status = self.model.value(index.row(), self.status_key)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(8, 0, -8, 0)
        text_width = 42
        bar = QRectF(rect.left(), rect.center().y() - 2, max(rect.width() - text_width - 6, 10), 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 22))
        painter.drawRoundedRect(bar, 2, 2)
        fill = QRectF(bar.left(), bar.top(), bar.width() * min(ratio, 1.0), bar.height())
        painter.setBrush(QColor(STATUS_COLORS.get(status, TOKENS["accent"])))
        painter.drawRoundedRect(fill, 2, 2)
        painter.setPen(QColor(TOKENS["muted"]))
        painter.drawText(QRectF(bar.right() + 6, rect.top(), text_width, rect.height()),
                         int(Qt.AlignRight | Qt.AlignVCenter), format_percent(ratio, 0))
        painter.restore()


class DataTable(QTableView):
    """Tablo görünümü.

    auto_height=True: tablo tüm satırları gösterecek kadar uzar, iç kaydırma çubuğu olmaz (sayfa kayar).
    auto_height=False: tablo kendi alanında kayar; üst/alt sınıra gelince tekerlek olayı sayfaya geçer.
    """

    ROW_HEIGHT = 32

    def __init__(self, model: DataFrameModel, auto_height: bool = False, min_rows: int = 3, parent=None):
        super().__init__(parent)
        self.auto_height = auto_height
        self.min_rows = min_rows
        self.setModel(model)
        self.verticalHeader().setDefaultSectionSize(self.ROW_HEIGHT)
        self.verticalHeader().setVisible(False)
        if auto_height:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            model.modelReset.connect(self.fit_height)
            model.layoutChanged.connect(self.fit_height)
            self.fit_height()

    def fit_height(self) -> None:
        rows = max(self.model().rowCount(), self.min_rows)
        header = self.horizontalHeader().sizeHint().height()
        scroll = self.horizontalScrollBar().sizeHint().height() if self.horizontalScrollBar().isVisible() else 0
        self.setFixedHeight(header + rows * self.ROW_HEIGHT + scroll + 4)

    def wheelEvent(self, event) -> None:  # noqa: N802
        bar = self.verticalScrollBar()
        delta = event.angleDelta().y()
        at_top = bar.value() <= bar.minimum() and delta > 0
        at_bottom = bar.value() >= bar.maximum() and delta < 0
        if self.auto_height or at_top or at_bottom or bar.maximum() == 0:
            scroll_page(self, event)  # tablo sınırda: sayfa kaysın
            return
        super().wheelEvent(event)


def make_table(model: DataFrameModel, min_height: int = 220, sortable: bool = True, fit: bool = False,
               auto_height: bool = False) -> DataTable:
    """Tablo görünümü oluşturur. sortable: başlığa tıklayınca sıralama. fit: dar panelde sütun uyumu."""
    view = DataTable(model, auto_height=auto_height)
    header = view.horizontalHeader()
    if sortable:
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(-1, Qt.AscendingOrder)
        header.sortIndicatorChanged.connect(model.sort)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setShowGrid(False)
    view.setWordWrap(False)
    view.setTabKeyNavigation(False)
    header.setHighlightSections(False)
    header.setSectionResizeMode(QHeaderView.Interactive)
    header.setStretchLastSection(True)
    if not auto_height:
        view.setMinimumHeight(min_height)
    view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    for i, column in enumerate(model.columns):
        if column.kind == "status":
            view.setItemDelegateForColumn(i, StatusDelegate(view))
        if fit:
            mode = QHeaderView.Stretch if column.kind == "text" else QHeaderView.ResizeToContents
            header.setSectionResizeMode(i, mode)
        elif column.width:
            view.setColumnWidth(i, column.width)
    if fit:
        header.setStretchLastSection(False)
    return view


# ---------------------------------------------------------------- tekerlek güvenliği
def scroll_page(widget, event) -> bool:
    """Tekerlek olayını widget'ın üstündeki en yakın kaydırma alanına (sayfaya) uygular.

    Qt 6 kendiliğinden olmayan olayları üst widget'a iletmediği için iletim burada açıkça yapılır;
    böylece grafik, kenara dayanmış tablo veya odaksız kutu üzerindeki tekerlek her zaman sayfayı kaydırır.
    """
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, QAbstractScrollArea):
        parent = parent.parentWidget()
    if parent is None:
        return False
    bar = parent.verticalScrollBar()
    steps = event.angleDelta().y() / 120 * QApplication.wheelScrollLines()
    bar.setValue(int(bar.value() - steps * bar.singleStep() * 4))
    event.accept()
    return True


class WheelGuard(QObject):
    """Odakta olmayan açılır kutu/tarih alanı üzerinde tekerlek değeri DEĞİŞTİRMEZ; sayfa kayar.

    Filtre yalnız ilgili kontrollere bağlanır (uygulama geneline değil): her olayda Python çağrısı olmaz.
    """

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            scroll_page(obj, event)
            return True
        return False


_GUARD: WheelGuard | None = None


def guard_wheel(*widgets) -> None:
    """Açılır kutu ve tarih alanlarına tekerlek korumasını bağlar."""
    global _GUARD
    if _GUARD is None:
        _GUARD = WheelGuard(QApplication.instance())
    for widget in widgets:
        widget.setFocusPolicy(Qt.StrongFocus)
        widget.installEventFilter(_GUARD)
