"""Ekran 1 — Genel Bakış: tüm dönem KPI'ları, aylık ciro, kategori cirosu, stok durumu, müdahale listesi.

Sayfa kaydırması birincildir: tablo tüm satırları gösterecek kadar uzar, iç kaydırma çubuğu yoktur.
Bu ekrandaki arama yalnız müdahale tablosunu süzer (KPI ve grafikler tüm veriyi gösterir).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QWidget

from src.analysis.sales import period_summary, sales_totals, summarize_by
from src.analysis.stock import intervention_list, status_counts
from src.data.loader import AppData
from src.reporting import charts
from src.ui.charts_view import InteractiveChart
from src.ui.theme import SPACE, TOKENS
from src.ui.widgets import Column, DataFrameModel, KpiCard, Panel, SearchBox, make_table, page_scaffold
from src.utils.formatting import format_date, format_int, format_tl
from src.utils.search import build_search_index, match_mask

INTERVENTION_COLUMNS = [
    Column("avm_adi", "AVM"), Column("kategori_adi", "Kategori"), Column("durum", "Durum", "status"),
    Column("mevcut_stok", "Stok", "int"),
    Column("kritik_esik", "Kritik eşik", "int", tooltip="Yeniden sipariş noktası"),
    Column("hedef_stok", "Hedef", "int"),
    Column("onerilen_siparis", "Önerilen sipariş", "int", tooltip="Hedef stok − mevcut stok (adet)"),
]
SEARCH_COLUMNS = ["avm_adi", "kategori_adi", "durum"]


class OverviewPage(QWidget):
    title = "Genel Bakış"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        self.data = data
        sales_period = f"{format_date(data.sales_start)} – {format_date(data.sales_end)}"
        page, layout, _ = page_scaffold(
            self.title, f"Satış dönemi {sales_period}  ·  Stok referansı {format_date(data.stock_date)} (sentetik)")
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)

        totals = sales_totals(data.satislar)
        counts = status_counts(data.stok)
        kpis = QHBoxLayout()
        kpis.setSpacing(SPACE["m"])
        revenue = KpiCard("Toplam ciro", emphasis=True)
        revenue.set(format_tl(totals["ciro_kurus"]), sales_period)
        units = KpiCard("Satılan adet")
        units.set(format_int(totals["adet"]), f"{len(data.kategoriler)} kategori · {len(data.avmler)} AVM")
        transactions = KpiCard("İşlem sayısı")
        transactions.set(format_int(totals["islem"]),
                         f"Ortalama işlem {format_tl(totals['ortalama_islem_kurus'])}")
        intervention = KpiCard("Müdahale gerektiren stok", accent=TOKENS["critical"])
        intervention.set(f"{counts['Müdahale']} / {counts['Toplam']}",
                         f"Kritik {counts['Kritik']} · Tükendi {counts['Tükendi']} · sentetik")
        kpis.addWidget(revenue, 5)
        for card in (units, transactions, intervention):
            kpis.addWidget(card, 4)
        layout.addLayout(kpis)
        self.kpis = {"ciro": revenue, "adet": units, "islem": transactions, "mudahale": intervention}

        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["m"])
        grid.setVerticalSpacing(SPACE["m"])
        trend_panel = Panel("Aylık ciro", "Tüm AVM ve kategoriler")
        self.trend_chart = InteractiveChart(250)
        self.trend_chart.set_figure(charts.trend_figure(period_summary(data.satislar, "M"), "ciro_kurus", " "))
        trend_panel.body.addWidget(self.trend_chart)

        status_panel = Panel("Stok durumu", f"{format_date(data.stock_date)} · sentetik")
        self.status_chart = InteractiveChart(250)
        self.status_chart.set_figure(charts.status_figure(counts, title=" "))
        status_panel.body.addWidget(self.status_chart)

        category_panel = Panel("Kategoriye göre ciro", "Tüm dönem")
        category_panel.setMinimumWidth(320)
        self.category_chart = InteractiveChart(300)
        self.category_chart.set_figure(charts.bar_figure(
            summarize_by(data.satislar, "kategori", data.category_names), "ciro_kurus", " "))
        category_panel.body.addWidget(self.category_chart)

        table_panel = Panel("Müdahale gerektiren stok noktaları", "Varsayılan sıra: tükenenler önce")
        self.search = SearchBox("AVM, kategori veya durum ara (ör. cevahir kitap, tükendi)",
                                scope="Yalnız bu tabloda")
        table_panel.body.addWidget(self.search)
        self.needs = intervention_list(data.stok)
        self.needs_index = build_search_index(self.needs, SEARCH_COLUMNS)
        self.table_model = DataFrameModel(INTERVENTION_COLUMNS)
        self.table = make_table(self.table_model, fit=True, auto_height=True)
        table_panel.body.addWidget(self.table)
        self.empty_label = QLabel("Aramanızla eşleşen stok noktası yok.")
        self.empty_label.setObjectName("Muted")
        table_panel.body.addWidget(self.empty_label)
        self.search.changed.connect(self.apply_search)
        self.apply_search("")

        grid.addWidget(trend_panel, 0, 0)
        grid.addWidget(status_panel, 0, 1)
        grid.addWidget(table_panel, 1, 0)
        grid.addWidget(category_panel, 1, 1, Qt.AlignTop)  # uzun tabloyla birlikte esneyip çubukları kalınlaştırmaz
        grid.setColumnStretch(0, 5)
        grid.setColumnStretch(1, 4)
        layout.addLayout(grid)
        layout.addStretch(1)

    def apply_search(self, query: str) -> None:
        shown = self.needs[match_mask(self.needs_index, query)]
        self.table_model.set_frame(shown)
        self.search.set_count(len(shown), len(self.needs), "nokta")
        self.empty_label.setVisible(shown.empty)
