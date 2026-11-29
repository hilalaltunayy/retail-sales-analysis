"""Ekran 3 — Stok Durumu ve Ekran 4 — Kritik Stoklar.

Stok verisi 09.03.2023 referanslı SENTETİK senaryodur; satış tarih filtreleri buraya bağlanmaz.
Arama AVM, kategori ve kaydın DURUM değerinde yapılır ("kritik" yalnız durumu Kritik olanları bulur;
"Kritik eşik" sütun başlığı aramaya girmez) ve ekranın tamamını (sayılar, tablo, grafik, dışa aktarma)
filtreler.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.analysis.stock import (KRITIK, NORMAL, TUKENDI, filter_stock, intervention_list, reorder_by_category,
                                status_counts)
from src.data.loader import PROJECT_ROOT, AppData
from src.reporting import charts
from src.reporting.excel import write_workbook
from src.reporting.exports import STOCK_NOTES, ExportError, critical_table, write_table_csv
from src.ui.charts_view import InteractiveChart
from src.ui.dialogs import inform
from src.ui.theme import SPACE, TOKENS
from src.ui.widgets import (Column, DataFrameModel, KpiCard, Panel, RatioBarDelegate, SearchBox, labeled, make_table,
                            notice, page_scaffold)
from src.utils.formatting import format_date, format_int
from src.utils.search import build_search_index, match_mask

STOCK_COLUMNS = [
    Column("avm_adi", "AVM", width=150), Column("kategori_adi", "Kategori", width=150),
    Column("durum", "Durum", "status", width=100),
    Column("mevcut_stok", "Mevcut stok", "int", width=98),
    Column("guvenlik_stogu", "Güvenlik stoğu", "int", width=112,
           tooltip="⌈z · σ · √L⌉ — talep belirsizliğine karşı tampon"),
    Column("kritik_esik", "Kritik eşik", "int", width=92,
           tooltip="Yeniden sipariş noktası: ⌈d̄ · L⌉ + güvenlik stoğu"),
    Column("hedef_stok", "Hedef stok", "int", width=92, tooltip="Sipariş gelince ulaşılacak seviye"),
    Column("doluluk", "Stok / hedef", "ratio", width=136),
    Column("onerilen_siparis", "Önerilen sipariş", "int", width=118,
           tooltip="Stok kritik eşiğe eşit/altındaysa hedef stok − mevcut stok"),
    Column("ort_gunluk_talep", "Günlük talep", "dec", width=100, tooltip="Son 90 gün ortalaması (adet/gün)"),
    Column("tedarik_suresi_gun", "Tedarik (gün)", "int", width=100),
]
CRITICAL_COLUMNS = [
    Column("avm_adi", "AVM"), Column("kategori_adi", "Kategori"), Column("durum", "Durum", "status"),
    Column("mevcut_stok", "Stok", "int"), Column("kritik_esik", "Kritik eşik", "int"),
    Column("hedef_stok", "Hedef", "int"),
    Column("onerilen_siparis", "Önerilen sipariş", "int", tooltip="Hedef stok − mevcut stok (adet)"),
]
SEARCH_COLUMNS = ["avm_adi", "kategori_adi", "durum"]
SYNTHETIC_NOTE = ("Stok değerleri {date} tarihli sentetik bir senaryodur; gerçek işletme stoğu değildir. "
                  "Satış tarihi seçimleri bu ekranı etkilemez.")


def _attach_ratio_delegate(view, model: DataFrameModel) -> None:
    column = [c.key for c in model.columns].index("doluluk")
    view.setItemDelegateForColumn(column, RatioBarDelegate(model, parent=view))


class StockPage(QWidget):
    """Tablo bu ekranın birincil kaydırma alanıdır; sayfa kaymaz, tablo pencereyi doldurur."""

    title = "Stok Durumu"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        self.data = data
        page, layout, self.context = page_scaffold(self.title, scrollable=False)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)
        self.context.setText(f"Stok referansı {format_date(data.stock_date)} (sentetik)")
        layout.addWidget(notice(SYNTHETIC_NOTE.format(date=format_date(data.stock_date))))
        self.index = build_search_index(data.stok, SEARCH_COLUMNS)

        filters = Panel(variant="toolbar")
        self.search = SearchBox("AVM, kategori veya durum ara (ör. istinye tükendi, kozmetik kritik)",
                                scope="Tüm ekranı filtreler")
        filters.body.addWidget(self.search)
        self.counts_label = QLabel()
        self.counts_label.setObjectName("Muted")
        filters.body.addWidget(self.counts_label)
        layout.addWidget(filters)

        table_panel = Panel("AVM + kategori stok noktaları", "Başlığa tıklayarak sıralayın")
        self.model = DataFrameModel(STOCK_COLUMNS)
        self.table = make_table(self.model, 260)
        _attach_ratio_delegate(self.table, self.model)
        table_panel.body.addWidget(self.table, 1)
        self.empty_label = QLabel("Aramanızla eşleşen stok noktası yok.")
        self.empty_label.setObjectName("Muted")
        table_panel.body.addWidget(self.empty_label)
        layout.addWidget(table_panel, 1)

        self.search.changed.connect(lambda _q: self.refresh())
        self.refresh()

    def current(self):
        return self.data.stok[match_mask(self.index, self.search.text())]

    def refresh(self) -> None:
        stock = self.current()
        self.model.set_frame(stock)
        self.empty_label.setVisible(stock.empty)
        self.search.set_count(len(stock), len(self.data.stok), "nokta")
        counts = status_counts(stock)
        self.counts_label.setText(
            f"Normal {counts[NORMAL]}  ·  Kritik {counts[KRITIK]}  ·  Tükendi {counts[TUKENDI]}  ·  "
            f"müdahale gerektiren {counts['Müdahale']}")


class CriticalPage(QWidget):
    title = "Kritik Stoklar"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        self.data = data
        page, layout, self.context = page_scaffold(
            self.title, f"Stok referansı {format_date(data.stock_date)} (sentetik)")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)
        self.needs_all = intervention_list(data.stok)
        self.index = build_search_index(self.needs_all, SEARCH_COLUMNS)

        controls = Panel(variant="toolbar")
        row = QHBoxLayout()
        row.setSpacing(SPACE["m"])
        counts = status_counts(data.stok)
        segment_box = QWidget()
        segment = QHBoxLayout(segment_box)
        segment.setContentsMargins(0, 0, 0, 0)
        segment.setSpacing(0)
        self.segment_group = QButtonGroup(self)
        self.segment_buttons = {}
        for key, text in (("mudahale", f"Tümü ({counts['Müdahale']})"), (KRITIK, f"Kritik ({counts[KRITIK]})"),
                          (TUKENDI, f"Tükendi ({counts[TUKENDI]})")):
            button = QPushButton(text)
            button.setObjectName("Segment")
            button.setCheckable(True)
            self.segment_group.addButton(button)
            self.segment_buttons[key] = button
            segment.addWidget(button)
        self.segment_buttons["mudahale"].setChecked(True)
        row.addWidget(labeled("Durum", segment_box), 0)
        self.search = SearchBox("AVM veya kategori ara (ör. metrocity kozmetik)", scope="Tüm ekranı filtreler")
        row.addWidget(labeled("Arama", self.search), 1)
        controls.body.addLayout(row)
        layout.addWidget(controls)

        kpis = QHBoxLayout()
        kpis.setSpacing(SPACE["m"])
        self.kpi_points = KpiCard("Listelenen stok noktası", accent=TOKENS["critical"])
        self.kpi_out = KpiCard("Tükenen nokta", accent=TOKENS["out"])
        self.kpi_order = KpiCard("Önerilen sipariş toplamı")
        for card in (self.kpi_points, self.kpi_out, self.kpi_order):
            kpis.addWidget(card)
        layout.addLayout(kpis)

        table_panel = Panel("Müdahale listesi", "Uyarı ölçütü: mevcut stok ≤ kritik eşik")
        self.export_button = QPushButton("Listeyi dışa aktar…")
        self.export_button.setObjectName("Primary")
        table_panel.head.addWidget(self.export_button)
        self.model = DataFrameModel(CRITICAL_COLUMNS)
        self.table = make_table(self.model, fit=True, auto_height=True)
        table_panel.body.addWidget(self.table)
        self.empty_label = QLabel("Bu seçimle müdahale gerektiren stok noktası yok.")
        self.empty_label.setObjectName("Muted")
        table_panel.body.addWidget(self.empty_label)
        layout.addWidget(table_panel)
        chart_panel = Panel("Kategoriye göre önerilen sipariş", "adet")
        self.chart = InteractiveChart(300)
        chart_panel.body.addWidget(self.chart)
        layout.addWidget(chart_panel)
        layout.addStretch(1)

        self.segment_group.buttonClicked.connect(lambda _b: self.refresh())
        self.search.changed.connect(lambda _q: self.refresh())
        self.export_button.clicked.connect(self.export_dialog)
        self.current = self.needs_all
        self.refresh()

    def selected_status(self) -> str:
        return next(key for key, button in self.segment_buttons.items() if button.isChecked())

    def refresh(self) -> None:
        status = self.selected_status()
        statuses = [TUKENDI, KRITIK] if status == "mudahale" else [status]
        searched = self.needs_all[match_mask(self.index, self.search.text())]
        self.current = filter_stock(searched, durumlar=statuses)
        self.model.set_frame(self.current)
        self.empty_label.setVisible(self.current.empty)
        self.export_button.setEnabled(not self.current.empty)
        self.search.set_count(len(searched), len(self.needs_all), "nokta")
        counts = status_counts(self.current)
        self.kpi_points.set(format_int(len(self.current)), f"Kritik {counts[KRITIK]} · Tükendi {counts[TUKENDI]}")
        self.kpi_out.set(format_int(counts[TUKENDI]), "Mevcut stok 0")
        self.kpi_order.set(f"{format_int(self.current['onerilen_siparis'].sum())} adet",
                           "Farklı kategorilerin adet toplamı; parasal değer değildir")
        self.chart.set_figure(charts.reorder_figure(reorder_by_category(self.current), width=5, height=3.6,
                                                    title=" "))

    def export_table(self, path) -> Path:
        """Ekrandaki listeyi (aynı filtreyle) CSV veya XLSX olarak yazar. Hedef zaten onaylanmıştır."""
        status_text = {"mudahale": "Kritik + Tükendi", KRITIK: KRITIK, TUKENDI: TUKENDI}[self.selected_status()]
        table = critical_table(self.current)
        table.filters = {"Arama": self.search.text().strip() or "(yok)", "Stok durumu": status_text,
                         "Stok referans tarihi": format_date(self.data.stock_date)}
        table.notes = STOCK_NOTES
        path = Path(path)
        if path.suffix.lower() == ".xlsx":
            return write_workbook([table], path, on_conflict="overwrite")
        return write_table_csv(table, path, on_conflict="overwrite")

    def export_dialog(self) -> None:
        default = PROJECT_ROOT / "outputs" / "reports" / "kritik_stok_listesi.csv"
        path, chosen = QFileDialog.getSaveFileName(self, "Kritik stok listesini kaydet", str(default),
                                                   "CSV dosyası (*.csv);;Excel çalışma kitabı (*.xlsx)")
        if not path:  # pencere kapatıldı / iptal
            return
        if not path.lower().endswith((".csv", ".xlsx")):
            path += ".xlsx" if "xlsx" in chosen else ".csv"
        try:
            written = self.export_table(path)  # üzerine yazma onayı kaydetme penceresinde alınır
        except ExportError as exc:
            inform(self, "Dışa aktarılamadı", str(exc), warning=True)
            return
        inform(self, "Dışa aktarıldı", f"{len(self.current)} satır kaydedildi.", str(written))
