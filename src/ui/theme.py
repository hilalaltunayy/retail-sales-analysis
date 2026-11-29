"""Tasarım token'ları, merkezi QSS ve QPainter ile çizilen tutarlı vektörel ikonlar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from src.reporting.charts import COLORS as CHART_COLORS

ICON_DIR = (Path(__file__).resolve().parents[2] / "assets" / "icons").as_posix()

TOKENS = {
    "bg": "#0D1117",
    "bg_top": "#111824",
    "sidebar": "#0F151E",
    "panel": CHART_COLORS["bg"],          # #161D27 — grafik zemini ile aynı
    "raised": "#222D3B",
    "raised_hover": "#2A3748",
    "border": "rgba(255, 255, 255, 0.07)",
    "border_strong": "rgba(255, 255, 255, 0.13)",
    "accent": "#63C7B8",
    "accent_soft": "rgba(99, 199, 184, 0.14)",
    "accent_text": "#0D1117",
    "critical": "#E2AD59",
    "out": "#E57676",
    "text": "#EDF2F7",
    "muted": "#93A1B5",          # tüm yüzeylerde ≥ 4,5:1 kontrast (Aşama 3)
    "disabled": "#4B5767",
    "accent2": "#9292CF",
}
STATUS_COLORS = {"Normal": TOKENS["accent"], "Kritik": TOKENS["critical"], "Tükendi": TOKENS["out"],
                 # doğrulama sonuçları
                 "Geçti": TOKENS["accent"], "Bulunamadı": TOKENS["critical"], "Başarısız": TOKENS["out"]}
SPACE = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24}
RADIUS = 8

QSS = f"""
* {{ font-family: "Segoe UI", "DejaVu Sans"; font-size: 10pt; color: {TOKENS['text']}; }}
QMainWindow, #Root {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
    stop:0 {TOKENS['bg_top']}, stop:0.35 {TOKENS['bg']}, stop:1 {TOKENS['bg']}); }}
QScrollArea, QScrollArea > QWidget > QWidget#PageBody {{ background: transparent; border: none; }}
QToolTip {{ background: {TOKENS['raised']}; color: {TOKENS['text']}; border: 1px solid {TOKENS['border_strong']};
    padding: 4px 6px; }}

/* Kenar çubuğu */
#Sidebar {{ background: {TOKENS['sidebar']}; border-right: 1px solid {TOKENS['border']}; }}
#AppName {{ font-size: 11pt; font-weight: 600; }}
#AppSub, #SidebarFoot {{ color: {TOKENS['muted']}; font-size: 8.5pt; }}
#Nav {{ background: transparent; border: none; outline: 0; }}
#Nav::item {{ height: 36px; padding-left: 10px; border-radius: 6px; margin: 1px 0; color: {TOKENS['muted']};
    border-left: 2px solid transparent; }}
#Nav::item:hover {{ background: rgba(255, 255, 255, 0.04); color: {TOKENS['text']}; }}
#Nav::item:selected {{ background: {TOKENS['accent_soft']}; color: {TOKENS['text']};
    border-left: 2px solid {TOKENS['accent']}; }}
#Nav:focus {{ border: none; }}

/* Sayfa başlığı */
#PageTitle {{ font-size: 15pt; font-weight: 600; }}
#PageContext {{ color: {TOKENS['muted']}; font-size: 9pt; }}

/* Paneller (ölçülü cam etkisi: hafif saydam yüzey + ince açık kenar) */
/* Panel ve KPI yüzeyleri GlassFrame (widgets.py) tarafından QPainter ile çizilir. */
#Panel, #Kpi {{ background: transparent; border: none; }}
#PanelTitle {{ font-size: 10pt; font-weight: 600; }}
#PanelHint, #Muted {{ color: {TOKENS['muted']}; font-size: 9pt; }}
#KpiTop {{ background: transparent; }}
#KpiLabel {{ color: {TOKENS['muted']}; font-size: 9pt; }}
#KpiValue {{ font-size: 18pt; font-weight: 600; }}
#KpiValueLarge {{ font-size: 20pt; font-weight: 600; }}
#KpiSub {{ color: {TOKENS['muted']}; font-size: 8.5pt; }}
#Notice {{ background: rgba(226, 173, 89, 0.08); border: 1px solid rgba(226, 173, 89, 0.28);
    border-radius: 6px; color: #E9C58C; padding: 6px 10px; font-size: 9pt; }}
#Error {{ color: {TOKENS['out']}; font-size: 9pt; }}
#Success {{ color: {TOKENS['accent']}; font-size: 9pt; }}
#Badge {{ background: {TOKENS['raised']}; border-radius: 10px; padding: 2px 9px; font-size: 8.5pt;
    color: {TOKENS['muted']}; }}

/* Form kontrolleri */
QComboBox, QDateEdit, QLineEdit {{ background: {TOKENS['raised']}; border: 1px solid {TOKENS['border']};
    border-radius: 6px; padding: 5px 8px; min-height: 20px; selection-background-color: {TOKENS['accent']};
    selection-color: {TOKENS['accent_text']}; }}
QComboBox:hover, QDateEdit:hover, QLineEdit:hover {{ background: {TOKENS['raised_hover']}; }}
QComboBox:focus, QDateEdit:focus, QLineEdit:focus {{ border: 1px solid {TOKENS['accent']}; }}
QComboBox:disabled, QDateEdit:disabled, QLineEdit:disabled {{ color: {TOKENS['disabled']}; }}
QDateEdit[invalid="true"] {{ border: 1px solid {TOKENS['out']}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{ICON_DIR}/chevron-down.svg"); width: 12px;
    height: 12px; margin-right: 6px; }}
QComboBox QAbstractItemView {{ background: {TOKENS['raised']}; border: 1px solid {TOKENS['border_strong']};
    selection-background-color: {TOKENS['accent_soft']}; selection-color: {TOKENS['text']}; outline: 0; }}
QCalendarWidget QWidget {{ background: {TOKENS['raised']}; alternate-background-color: {TOKENS['panel']}; }}
QCalendarWidget QToolButton {{ background: transparent; padding: 4px 8px; }}
QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {TOKENS['accent']};
    selection-color: {TOKENS['accent_text']}; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {TOKENS['disabled']}; }}
QLabel#FieldLabel {{ color: {TOKENS['muted']}; font-size: 8.5pt; }}

/* Düğmeler */
QPushButton {{ background: {TOKENS['raised']}; border: 1px solid {TOKENS['border']}; border-radius: 6px;
    padding: 6px 14px; min-height: 20px; }}
QPushButton:hover {{ background: {TOKENS['raised_hover']}; border-color: {TOKENS['border_strong']}; }}
QPushButton:pressed {{ background: {TOKENS['panel']}; }}
QPushButton:focus {{ border: 1px solid {TOKENS['accent']}; }}
QPushButton:disabled {{ color: {TOKENS['disabled']}; background: {TOKENS['panel']}; }}
QPushButton#Primary {{ background: {TOKENS['accent']}; color: {TOKENS['accent_text']}; font-weight: 600;
    border: 1px solid {TOKENS['accent']}; }}
QPushButton#Primary:hover {{ background: #78D3C6; }}
QPushButton#Primary:pressed {{ background: #4FB0A2; }}
QPushButton#Primary:disabled {{ background: {TOKENS['raised']}; color: {TOKENS['disabled']};
    border-color: {TOKENS['raised']}; }}
QPushButton#Segment {{ border-radius: 0; padding: 6px 14px; }}
QPushButton#Segment:checked {{ background: {TOKENS['accent_soft']}; border-color: {TOKENS['accent']};
    color: {TOKENS['text']}; font-weight: 600; }}
QPushButton#SegmentFirst {{ border-top-right-radius: 0; border-bottom-right-radius: 0; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 3px; border: 1px solid {TOKENS['border_strong']};
    background: {TOKENS['raised']}; }}
QCheckBox::indicator:checked {{ background: {TOKENS['accent']}; border-color: {TOKENS['accent']};
    image: url("{ICON_DIR}/check.svg"); }}
QCheckBox::indicator:hover {{ border-color: {TOKENS['accent']}; }}
QCheckBox:disabled {{ color: {TOKENS['disabled']}; }}
QCheckBox:focus {{ color: {TOKENS['accent']}; }}

/* Tablolar */
QTableView {{ background: transparent; border: none; gridline-color: transparent;
    selection-background-color: {TOKENS['accent_soft']}; selection-color: {TOKENS['text']};
    alternate-background-color: rgba(255, 255, 255, 0.018); }}
QTableView::item {{ padding: 0 8px; border-bottom: 1px solid rgba(255, 255, 255, 0.04); }}
QTableView:focus {{ outline: 0; }}
QHeaderView {{ background: {TOKENS['panel']}; border: none; }}
QHeaderView::section {{ background: {TOKENS['panel']}; color: {TOKENS['muted']}; font-size: 8.5pt; font-weight: 600;
    padding: 6px 8px; border: none; border-bottom: 1px solid {TOKENS['border_strong']}; }}
QHeaderView::section:hover {{ color: {TOKENS['text']}; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {TOKENS['muted']}; padding: 7px 14px; border: none;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {TOKENS['text']}; }}
QTabBar::tab:selected {{ color: {TOKENS['text']}; border-bottom: 2px solid {TOKENS['accent']}; }}

QScrollBar:vertical {{ background: rgba(255, 255, 255, 0.025); width: 11px; margin: 2px; border-radius: 4px; }}
QScrollBar::handle:vertical {{ background: rgba(255, 255, 255, 0.20); border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(147, 161, 181, 0.55); }}
QScrollBar::handle:vertical:pressed {{ background: {TOKENS['accent']}; }}
QScrollBar:horizontal {{ background: rgba(255, 255, 255, 0.025); height: 11px; margin: 2px; border-radius: 4px; }}
QScrollBar::handle:horizontal {{ background: rgba(255, 255, 255, 0.20); border-radius: 4px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: rgba(147, 161, 181, 0.55); }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QListWidget#Files {{ background: transparent; border: none; }}
QListWidget#Files::item {{ padding: 4px 2px; }}
QHeaderView::down-arrow, QHeaderView::up-arrow {{ width: 8px; height: 8px; subcontrol-position: center right; }}
QStatusBar {{ background: {TOKENS['sidebar']}; color: {TOKENS['muted']}; border-top: 1px solid {TOKENS['border']}; }}
QMessageBox {{ background: {TOKENS['panel']}; }}
QMessageBox QLabel {{ min-width: 300px; }}
QMessageBox QPushButton {{ min-width: 96px; }}

/* Arama kutusu */
QLineEdit#Search {{ padding: 6px 10px 6px 6px; border-radius: 8px; background: {TOKENS['raised']};
    border: 1px solid {TOKENS['border']}; }}
QLineEdit#Search:hover {{ background: {TOKENS['raised_hover']}; border-color: {TOKENS['border_strong']}; }}
QLineEdit#Search:focus {{ border: 1px solid {TOKENS['accent']}; background: #243243; }}
#SearchCount {{ color: {TOKENS['muted']}; font-size: 9pt; padding: 0 2px; }}
#SearchCount[empty="true"] {{ color: {TOKENS['critical']}; }}
#SearchScope {{ color: {TOKENS['muted']}; font-size: 8.5pt; font-style: italic; padding: 0 2px; }}

/* Aranabilir çoklu seçim */
QListWidget#Checklist {{ background: rgba(13, 17, 23, 0.55); border: 1px solid {TOKENS['border']};
    border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget#Checklist::item {{ padding: 3px 4px; border-radius: 4px; }}
QListWidget#Checklist::item:hover {{ background: rgba(255, 255, 255, 0.05); }}
QListWidget#Checklist::item:selected {{ background: {TOKENS['accent_soft']}; color: {TOKENS['text']}; }}
QListWidget#Checklist::indicator {{ width: 14px; height: 14px; border-radius: 3px;
    border: 1px solid {TOKENS['border_strong']}; background: {TOKENS['raised']}; }}
QListWidget#Checklist::indicator:checked {{ background: {TOKENS['accent']}; border-color: {TOKENS['accent']};
    image: url("{ICON_DIR}/check.svg"); }}
QPushButton#Link {{ background: transparent; border: none; color: {TOKENS['accent']}; padding: 2px 4px; }}
QPushButton#Link:hover {{ text-decoration: underline; }}
QPushButton#Link:focus {{ border: 1px solid {TOKENS['accent']}; }}
QRadioButton {{ spacing: 7px; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 7px; border: 1px solid {TOKENS['border_strong']};
    background: {TOKENS['raised']}; }}
QRadioButton::indicator:checked {{ background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {TOKENS['accent_text']}, stop:0.35 {TOKENS['accent_text']}, stop:0.45 {TOKENS['accent']},
    stop:1 {TOKENS['accent']}); border-color: {TOKENS['accent']}; }}
QRadioButton:focus {{ color: {TOKENS['accent']}; }}
"""


def nav_icon(name: str, color: str = TOKENS["muted"], size: int = 18) -> QIcon:
    """Tek tip çizgi ikonları (1.6 px kalem). Emoji veya dış ikon paketi kullanılmaz."""
    scale = 2  # yüksek DPI için
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(scale, scale)
    pen = QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    s = float(size)
    match name:
        case "overview":
            for x, y in ((2.5, 2.5), (10, 2.5), (2.5, 10), (10, 10)):
                painter.drawRoundedRect(QRectF(x, y, 5.5, 5.5), 1.2, 1.2)
        case "sales":
            path = QPainterPath(QPointF(2.5, 13))
            for x, y in ((6.5, 8.5), (9.5, 11), (15.5, 4.5)):
                path.lineTo(x, y)
            painter.drawPath(path)
            painter.drawLine(QPointF(2.5, 15.5), QPointF(15.5, 15.5))
        case "stock":
            painter.drawRect(QRectF(3, 9, 5.5, 6))
            painter.drawRect(QRectF(9.5, 9, 5.5, 6))
            painter.drawRect(QRectF(6.25, 3, 5.5, 6))
        case "critical":
            path = QPainterPath(QPointF(s / 2, 2.5))
            path.lineTo(15.5, 15)
            path.lineTo(2.5, 15)
            path.closeSubpath()
            painter.drawPath(path)
            painter.drawLine(QPointF(s / 2, 7), QPointF(s / 2, 10.5))
            painter.drawPoint(QPointF(s / 2, 12.8))
        case "sources":
            painter.drawEllipse(QRectF(3, 2.5, 12, 3.6))
            painter.drawLine(QPointF(3, 4.3), QPointF(3, 13.7))
            painter.drawLine(QPointF(15, 4.3), QPointF(15, 13.7))
            painter.drawArc(QRectF(3, 11.9, 12, 3.6), 180 * 16, 180 * 16)
            painter.drawArc(QRectF(3, 7.4, 12, 3.6), 180 * 16, 180 * 16)
        case "reports":
            path = QPainterPath(QPointF(4, 2.5))
            for x, y in ((11, 2.5), (14.5, 6), (14.5, 15.5), (4, 15.5)):
                path.lineTo(x, y)
            path.closeSubpath()
            painter.drawPath(path)
            for y in (8, 10.5, 13):
                painter.drawLine(QPointF(6.5, y), QPointF(12, y))
    painter.end()
    return QIcon(pixmap)


def search_icon(color: str = TOKENS["muted"], size: int = 16) -> QIcon:
    """Büyüteç ikonu (arama kutusu)."""
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(3, 3)
    painter.setPen(QPen(QColor(color), 1.5, Qt.SolidLine, Qt.RoundCap))
    painter.drawEllipse(QRectF(3, 3, 7.5, 7.5))
    painter.drawLine(QPointF(9.4, 9.4), QPointF(13, 13))
    painter.end()
    return QIcon(pixmap)


def app_icon() -> QIcon:
    """Uygulama simgesi: koyu kare üzerinde yükselen üç çubuk ve kritik eşik çizgisi."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        s = size / 64
        gradient = QLinearGradient(0, 0, size, size)
        gradient.setColorAt(0, QColor("#1B2635"))
        gradient.setColorAt(1, QColor("#0D1117"))
        painter.setPen(QPen(QColor(99, 199, 184, 140), max(1.0, 1.5 * s)))
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
        painter.setPen(Qt.NoPen)
        for i, (h, color) in enumerate(((16, "#9292CF"), (26, "#63C7B8"), (36, "#63C7B8"))):
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF((15 + i * 13) * s, (50 - h) * s, 9 * s, h * s), 3 * s, 3 * s)
        painter.setPen(QPen(QColor("#E2AD59"), max(1.0, 2.2 * s), Qt.DashLine, Qt.RoundCap))
        painter.drawLine(QPointF(11 * s, 30 * s), QPointF(53 * s, 30 * s))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
