"""Ekran 2 — Satış Analizi.

Tek arama kutusu AVM ve kategori adlarında arar ve TÜM EKRANI filtreler: KPI'lar, grafikler ve
tablolar aynı sonucu kullanır. Arama, 80 AVM+kategori çiftinin metninde yapılır (ör. "forum giyim" →
Forum Istanbul + Giyim); satış kayıtları bu çiftlerle vektörel olarak süzülür. Tarih aralığı, ölçüt
ve dönem seçimleri ayrı kontrollerdir.
"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from src.analysis.sales import METRICS, filter_sales, period_summary, rank, sales_totals, summarize_by
from src.data.loader import AppData
from src.reporting import charts
from src.ui.charts_view import InteractiveChart
from src.ui.theme import SPACE
from src.ui.widgets import (Column, DataFrameModel, KpiCard, Panel, SearchBox, guard_wheel, labeled, make_table,
                            page_scaffold, settings)
from src.utils.formatting import format_date, format_int, format_tl
from src.utils.search import build_search_index, match_mask, tokenize

SUMMARY_COLUMNS = [
    Column("ad", "Ad", width=180), Column("adet", "Satılan adet", "int", width=110),
    Column("islem", "İşlem", "int", width=90), Column("ciro_kurus", "Ciro", "tl", width=150),
    Column("ciro_payi", "Ciro payı", "pct", width=90),
    Column("ortalama_islem_kurus", "Ort. işlem tutarı", "tl", width=140),
]
RECORD_COLUMNS = [
    Column("satis_no", "Satış no", width=96), Column("tarih", "Tarih", "date", width=100),
    Column("avm_adi", "AVM", width=170), Column("kategori_adi", "Kategori", width=160),
    Column("adet", "Adet", "int", width=70), Column("birim_fiyat_kurus", "Birim fiyat", "tl", width=120),
    Column("satir_tutari_kurus", "Satır tutarı", "tl", width=130),
]
MASCOT_KEY = "grafik/maskot"


def to_qdate(timestamp) -> QDate:
    return QDate(timestamp.year, timestamp.month, timestamp.day)


def make_date_edit(value: QDate, minimum: QDate, maximum: QDate) -> QDateEdit:
    edit = QDateEdit(value)
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("dd.MM.yyyy")
    edit.setDateRange(minimum, maximum)
    guard_wheel(edit)
    return edit


def combination_frame(data: AppData) -> pd.DataFrame:
    """80 AVM+kategori çifti (arama burada yapılır)."""
    combos = data.stok[["avm_kodu", "kategori_kodu", "avm_adi", "kategori_adi"]].drop_duplicates()
    return combos.reset_index(drop=True)


class SalesPage(QWidget):
    title = "Satış Analizi"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        self.data = data
        self.combos = combination_frame(data)
        self.combo_index = build_search_index(self.combos, ["avm_adi", "kategori_adi"])
        page, layout, self.context = page_scaffold(self.title)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)

        # Filtre şeridi
        self.min_date, self.max_date = to_qdate(data.sales_start), to_qdate(data.sales_end)
        filters = Panel(variant="toolbar")
        self.search = SearchBox("AVM veya kategori ara (ör. forum giyim, park, kitap)",
                                scope="Tüm ekranı filtreler")
        filters.body.addWidget(self.search)
        self.filter_grid = QGridLayout()
        self.filter_grid.setHorizontalSpacing(SPACE["m"])
        self.filter_grid.setVerticalSpacing(SPACE["s"])
        self.start = make_date_edit(self.min_date, self.min_date, self.max_date)
        self.end = make_date_edit(self.max_date, self.min_date, self.max_date)
        self.metric = QComboBox()
        for key, label in METRICS.items():
            self.metric.addItem(label, key)
        self.freq = QComboBox()
        self.freq.addItem("Aylık", "M")
        self.freq.addItem("Yıllık", "Y")
        guard_wheel(self.metric, self.freq)
        self.clear_button = QPushButton("Filtreleri temizle")
        for col, (label, widget) in enumerate((("Başlangıç", self.start), ("Bitiş", self.end),
                                               ("Ölçüt", self.metric), ("Dönem", self.freq))):
            self.filter_grid.addWidget(labeled(label, widget), 0, col)
            self.filter_grid.setColumnStretch(col, 1)
        self.filter_grid.addWidget(self.clear_button, 0, 4, Qt.AlignBottom)
        filters.body.addLayout(self.filter_grid)
        self.message = QLabel("")
        self.message.setObjectName("Error")
        self.message.setVisible(False)
        filters.body.addWidget(self.message)
        self.empty_label = QLabel("Bu filtrelerle satış bulunamadı. Aramayı veya tarih aralığını değiştirin.")
        self.empty_label.setObjectName("Muted")
        self.empty_label.setVisible(False)
        filters.body.addWidget(self.empty_label)
        layout.addWidget(filters)

        # KPI'lar
        kpis = QHBoxLayout()
        kpis.setSpacing(SPACE["m"])
        self.kpi_revenue = KpiCard("Ciro", emphasis=True)
        self.kpi_units = KpiCard("Satılan adet")
        self.kpi_tx = KpiCard("İşlem sayısı")
        self.kpi_avg = KpiCard("Ortalama işlem tutarı")
        kpis.addWidget(self.kpi_revenue, 5)
        for card in (self.kpi_units, self.kpi_tx, self.kpi_avg):
            kpis.addWidget(card, 4)
        layout.addLayout(kpis)

        # Grafikler
        self.trend_panel = Panel("Satış trendi", "")
        self.mascot_toggle = QCheckBox("Maskot ve animasyonlar")
        self.mascot_toggle.setToolTip("Aylık grafikte fareyle noktaları incelerken küçük kedi görünür.")
        self.mascot_toggle.setChecked(settings().value(MASCOT_KEY, True, type=bool))
        self.trend_panel.head.addWidget(self.mascot_toggle)
        self.trend_chart = InteractiveChart(260, mascot=True)
        self.trend_panel.body.addWidget(self.trend_chart)
        layout.addWidget(self.trend_panel)
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["m"])
        self.category_panel = Panel("Kategori performansı")
        self.category_chart = InteractiveChart(280)
        self.category_panel.body.addWidget(self.category_chart)
        self.mall_panel = Panel("AVM karşılaştırması")
        self.mall_chart = InteractiveChart(280)
        self.mall_panel.body.addWidget(self.mall_chart)
        grid.addWidget(self.category_panel, 0, 0)
        grid.addWidget(self.mall_panel, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        # Tablolar: özetler sayfayla kayar; satış kayıtları kendi alanında kayar
        tables = Panel("Tablolar", "Başlığa tıklayarak sıralayın")
        self.tabs = QTabWidget()
        self.category_model = DataFrameModel(SUMMARY_COLUMNS)
        self.category_table = make_table(self.category_model, auto_height=True)
        self.mall_model = DataFrameModel(SUMMARY_COLUMNS)
        self.mall_table = make_table(self.mall_model, auto_height=True)
        self.record_model = DataFrameModel(RECORD_COLUMNS)
        self.record_table = make_table(self.record_model, 420)
        self.tabs.addTab(self.category_table, "Kategoriye göre")
        self.tabs.addTab(self.mall_table, "AVM'ye göre")
        self.tabs.addTab(self.record_table, "Satış kayıtları")
        tables.body.addWidget(self.tabs)
        layout.addWidget(tables)

        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self.refresh)
        # Sinyal değerleri QTimer.start'a geçirilmez (start(int) gecikmeyi değiştirir, start(QDate) hata verir).
        for combo in (self.metric, self.freq):
            combo.currentIndexChanged.connect(lambda _i: self._timer.start())
        self.start.dateChanged.connect(lambda _d: self._timer.start())
        self.end.dateChanged.connect(lambda _d: self._timer.start())
        self.search.changed.connect(lambda _q: self.refresh())
        self.clear_button.clicked.connect(self.clear_filters)
        self.mascot_toggle.toggled.connect(self._mascot_changed)
        self._mascot_changed(self.mascot_toggle.isChecked(), save=False)
        self.refresh()

    # ------------------------------------------------------------------ durum
    def _mascot_changed(self, enabled: bool, save: bool = True) -> None:
        self.trend_chart.set_mascot_enabled(enabled)
        if save:
            settings().setValue(MASCOT_KEY, enabled)

    def matched_combos(self, query: str) -> pd.DataFrame:
        return self.combos[match_mask(self.combo_index, query)]

    def current_filter(self) -> dict:
        return {"start": self.start.date().toPython(), "end": self.end.date().toPython(),
                "query": self.search.text()}

    def clear_filters(self) -> None:
        for widget in (self.metric, self.freq, self.start, self.end):
            widget.blockSignals(True)
        self.metric.setCurrentIndex(0)
        self.freq.setCurrentIndex(0)
        self.start.setDate(self.min_date)
        self.end.setDate(self.max_date)
        for widget in (self.metric, self.freq, self.start, self.end):
            widget.blockSignals(False)
        self.search.set_text_now("")  # refresh'i tetikler

    def _show_error(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(bool(text))
        for edit in (self.start, self.end):
            edit.setProperty("invalid", bool(text))
            edit.style().unpolish(edit)
            edit.style().polish(edit)

    def _scope_text(self, combos: pd.DataFrame, query: str) -> str:
        if not tokenize(query):
            return "Tüm AVM'ler ve kategoriler"
        malls, cats = combos["avm_adi"].nunique(), combos["kategori_adi"].nunique()
        if combos.empty:
            return "Eşleşme yok"
        mall_text = combos["avm_adi"].iloc[0] if malls == 1 else f"{malls} AVM"
        cat_text = combos["kategori_adi"].iloc[0] if cats == 1 else f"{cats} kategori"
        return f"{mall_text} · {cat_text}"

    def refresh(self) -> None:
        flt = self.current_filter()
        combos = self.matched_combos(flt["query"])
        self.search.set_count(len(combos), len(self.combos), "AVM×kategori")
        pairs = None if not tokenize(flt["query"]) else set(zip(combos["avm_kodu"], combos["kategori_kodu"]))
        try:
            sales = filter_sales(self.data.satislar, flt["start"], flt["end"], kombolar=pairs)
        except ValueError:
            self._show_error("Başlangıç tarihi bitiş tarihinden sonra olamaz. Tarihleri düzeltin; "
                             "aşağıdaki sonuçlar son geçerli filtreye aittir.")
            return
        self._show_error("")
        metric = self.metric.currentData()
        freq = self.freq.currentData()
        period_text = f"{format_date(flt['start'])} – {format_date(flt['end'])}"
        self.context.setText(f"{period_text}  ·  {self._scope_text(combos, flt['query'])}  ·  "
                             f"{format_int(len(sales))} satış kaydı")

        totals = sales_totals(sales)
        self.kpi_revenue.set(format_tl(totals["ciro_kurus"]), period_text)
        self.kpi_units.set(format_int(totals["adet"]))
        self.kpi_tx.set(format_int(totals["islem"]))
        self.kpi_avg.set(format_tl(totals["ortalama_islem_kurus"]) if totals["islem"] else "—",
                         "Ciro / işlem sayısı")
        self.empty_label.setVisible(len(sales) == 0)

        if pairs is None:
            category_codes, mall_codes = self.data.category_names, self.data.mall_names
        else:
            category_codes = dict(zip(combos["kategori_kodu"], combos["kategori_adi"]))
            mall_codes = dict(zip(combos["avm_kodu"], combos["avm_adi"]))
        by_category = summarize_by(sales, "kategori", category_codes)
        by_mall = summarize_by(sales, "avm", mall_codes)
        metric_name = METRICS[metric].lower()
        self.trend_panel.title_label.setText(f"{'Aylık' if freq == 'M' else 'Yıllık'} {metric_name}")
        self.trend_chart.mascot_enabled = freq == "M"  # maskot yalnız aylık grafikte
        self.mascot_toggle.setVisible(freq == "M")
        self.trend_chart.set_figure(charts.trend_figure(
            period_summary(sales, freq, flt["start"], flt["end"]) if len(sales) else None, metric, " ",
            width=9, height=2.8))
        self.category_panel.title_label.setText(f"Kategoriye göre {metric_name}")
        self.category_chart.set_figure(charts.bar_figure(by_category if len(by_category) else None, metric, " "))
        self.mall_panel.title_label.setText(f"AVM'ye göre {metric_name}")
        self.mall_chart.set_figure(charts.bar_figure(by_mall if len(by_mall) else None, metric, " ",
                                                     color=charts.COLORS["accent2"]))
        self.category_model.set_frame(rank(by_category, metric))
        self.mall_model.set_frame(rank(by_mall, metric))
        self.record_model.set_frame(sales)  # yükleyicide belirlenen sıra: yeniden eskiye
        self.tabs.setTabText(2, f"Satış kayıtları ({format_int(len(sales))})")
