"""Ana pencere: sol gezinme + altı ekran. Ctrl+1…6 ile ekranlar arasında geçiş yapılır."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget)

from src.data.loader import AppData
from src.ui.pages.overview import OverviewPage
from src.ui.pages.reports import ReportsPage
from src.ui.pages.sales import SalesPage
from src.ui.pages.sources import SourcesPage
from src.ui.pages.stock import CriticalPage, StockPage
from src.ui.theme import SPACE, TOKENS, app_icon, nav_icon
from src.utils.formatting import format_date

PAGES = [("overview", OverviewPage), ("sales", SalesPage), ("stock", StockPage),
         ("critical", CriticalPage), ("sources", SourcesPage), ("reports", ReportsPage)]


class MainWindow(QMainWindow):
    def __init__(self, data: AppData):
        super().__init__()
        self.data = data
        self.setWindowTitle("Satış Analizi ve Kritik Stok Raporlama")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(960, 560)
        root = QWidget()
        root.setObjectName("Root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(212)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(SPACE["m"], SPACE["l"], SPACE["m"], SPACE["m"])
        side.setSpacing(SPACE["xs"])
        name = QLabel("Satış ve Stok Analizi")
        name.setObjectName("AppName")
        sub = QLabel("Kategori ve AVM düzeyinde")
        sub.setObjectName("AppSub")
        side.addWidget(name)
        side.addWidget(sub)
        side.addSpacing(SPACE["l"])

        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFocusPolicy(Qt.StrongFocus)
        self.stack = QStackedWidget()
        self.pages = []
        for index, (icon, page_class) in enumerate(PAGES):
            page = page_class(data)
            self.pages.append(page)
            self.stack.addWidget(page)
            item = QListWidgetItem(nav_icon(icon), page_class.title)
            item.setToolTip(f"{page_class.title} (Ctrl+{index + 1})")
            self.nav.addItem(item)
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(lambda i=index: self.show_page(i))
        side.addWidget(self.nav, 1)
        foot = QLabel(f"Satış dönemi\n{format_date(data.sales_start)} – {format_date(data.sales_end)}\n\n"
                      f"Stok referansı\n{format_date(data.stock_date)} · sentetik")
        foot.setWordWrap(True)
        foot.setObjectName("SidebarFoot")
        side.addWidget(foot)

        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.nav.currentRowChanged.connect(self._on_nav)
        self.nav.setCurrentRow(0)
        self.statusBar().showMessage(
            f"{len(data.satislar):,} satış kaydı ve {len(data.stok)} stok noktası yüklendi; "
            "açılış doğrulaması başarılı.".replace(",", "."), 8000)

    def _on_nav(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        for i in range(self.nav.count()):
            color = TOKENS["accent"] if i == row else TOKENS["muted"]
            self.nav.item(i).setIcon(nav_icon(PAGES[i][0], color))

    def show_page(self, index: int) -> None:
        self.nav.setCurrentRow(index)
