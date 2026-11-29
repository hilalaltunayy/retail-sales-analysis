"""Konsol ve arayüzün ortak kullandığı rapor üretimi.

Filtreler tek bir `ReportFilter` nesnesiyle taşınır. Satış raporları tarih + AVM + kategori
filtresini; stok raporları yalnız AVM + kategori filtresini kullanır (stok, referans tarihli
anlık senaryodur ve satış tarih filtresinden etkilenmez).

Biçimler: "csv" (rapor başına bir dosya + rapor_bilgisi.csv), "xlsx" (tek çalışma kitabı).
Grafikler ("grafikler" seçimi) her zaman PNG'dir. Bir dosya yazılamazsa diğerleri yine denenir;
sonuçta hangi dosyaların oluştuğu ve hangilerinin oluşamadığı ayrı ayrı bildirilir.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from src.analysis.sales import filter_sales, period_summary, sales_totals, summarize_by
from src.analysis.stock import filter_stock, reorder_by_category, status_counts
from src.data.loader import AppData
from src.reporting import charts
from src.reporting.excel import write_workbook
from src.reporting.exports import (SALES_NOTES, STOCK_NOTES, ExportError, ReportTable, critical_table,
                                   describe_filters, general_table, resolve_target, stock_table, summary_table,
                                   write_info_csv, write_table_csv)
from src.utils.formatting import format_date

REPORTS = {
    "genel": ("genel_satis_raporu.csv", "Genel satış raporu"),
    "kategori": ("kategori_satis_raporu.csv", "Kategori bazlı satış raporu"),
    "avm": ("avm_satis_raporu.csv", "AVM bazlı satış raporu"),
    "kritik": ("kritik_stok_raporu.csv", "Kritik stok raporu"),
    "stok": ("stok_durum_raporu.csv", "Stok durum raporu"),
    "grafikler": (None, "Grafikler (PNG)"),
}
TABLE_REPORTS = [key for key, (name, _) in REPORTS.items() if name]
CHART_FILES = ["grafik_aylik_ciro.png", "grafik_kategori_ciro.png", "grafik_avm_ciro.png",
               "grafik_stok_durumu.png", "grafik_onerilen_siparis.png"]
INFO_FILE = "rapor_bilgisi.csv"
WORKBOOK_FILE = "satis_stok_raporlari.xlsx"
FORMATS = ("csv", "xlsx")


@dataclass
class ReportFilter:
    """None = tümü. Liste verilirse yalnız o kodlar (boş liste = boş sonuç)."""

    start: object = None
    end: object = None
    avm_kodu: str | None = None             # tek seçim (geriye uyumluluk)
    kategori_kodu: str | None = None
    avm_kodlari: list[str] | None = None    # çoklu seçim
    kategori_kodlari: list[str] | None = None

    def avm_list(self):
        if self.avm_kodlari is not None:
            return list(self.avm_kodlari)
        return None if self.avm_kodu is None else [self.avm_kodu]

    def kategori_list(self):
        if self.kategori_kodlari is not None:
            return list(self.kategori_kodlari)
        return None if self.kategori_kodu is None else [self.kategori_kodu]


@dataclass
class ExportResult:
    created: list[Path] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)   # (dosya adı, mesaj)

    @property
    def ok(self) -> bool:
        return not self.failed and bool(self.created)


def planned_paths(out_dir, selection: list[str], formats=("csv",)) -> list[Path]:
    """Seçilen raporların yazılacağı dosya yolları (çakışma kontrolü için)."""
    out_dir = Path(out_dir)
    unknown = [key for key in selection if key not in REPORTS]
    if unknown:
        raise ValueError(f"Bilinmeyen rapor: {unknown}")
    bad_formats = set(formats) - set(FORMATS)
    if bad_formats:
        raise ValueError(f"Bilinmeyen biçim: {sorted(bad_formats)}")
    tables = [key for key in selection if key in TABLE_REPORTS]
    paths = []
    if "csv" in formats and tables:
        paths += [out_dir / REPORTS[key][0] for key in tables] + [out_dir / INFO_FILE]
    if "xlsx" in formats and tables:
        paths.append(out_dir / WORKBOOK_FILE)
    if "grafikler" in selection:
        paths += [out_dir / name for name in CHART_FILES]
    return paths


def _names_text(codes, names: dict[str, str]) -> str | None:
    if codes is None:
        return None
    if not codes:
        return "(seçim yok)"
    return ", ".join(sorted((names[c] for c in codes), key=str.casefold))


def build_tables(data: AppData, selection: list[str], flt: ReportFilter) -> list[ReportTable]:
    """Seçilen tablo raporlarını filtreleriyle birlikte oluşturur (dosya yazmaz)."""
    sales = filter_sales(data.satislar, flt.start, flt.end, flt.avm_list(), flt.kategori_list())
    stock = filter_stock(data.stok, flt.avm_list(), flt.kategori_list())
    start = flt.start if flt.start is not None else data.sales_start
    end = flt.end if flt.end is not None else data.sales_end
    filter_text = describe_filters(start, end, _names_text(flt.avm_list(), data.mall_names),
                                   _names_text(flt.kategori_list(), data.category_names))
    stock_filter_text = {k: v for k, v in filter_text.items() if k != "Satış tarihi"}
    stock_filter_text["Stok referans tarihi"] = format_date(data.stock_date)
    all_categories = data.category_names if flt.kategori_list() is None else {
        c: data.category_names[c] for c in flt.kategori_list()}
    all_malls = data.mall_names if flt.avm_list() is None else {c: data.mall_names[c] for c in flt.avm_list()}
    tables = []
    for key in selection:
        match key:
            case "genel":
                table = general_table(sales_totals(sales), start, end, status_counts(stock), data.stock_date)
                table.filters, table.notes = filter_text, SALES_NOTES + STOCK_NOTES[:1]
            case "kategori":
                table = summary_table(summarize_by(sales, "kategori", all_categories), "Kategori", key)
                table.filters, table.notes = filter_text, SALES_NOTES
            case "avm":
                table = summary_table(summarize_by(sales, "avm", all_malls), "AVM", key)
                table.filters, table.notes = filter_text, SALES_NOTES
            case "kritik":
                table = critical_table(stock)
                table.filters, table.notes = stock_filter_text, STOCK_NOTES
            case "stok":
                table = stock_table(stock)
                table.filters, table.notes = stock_filter_text, STOCK_NOTES
            case "grafikler":
                continue
            case _:
                raise ValueError(f"Bilinmeyen rapor: {key}")
        tables.append(table)
    return tables


def build_figures(data: AppData, flt: ReportFilter) -> list:
    sales = filter_sales(data.satislar, flt.start, flt.end, flt.avm_list(), flt.kategori_list())
    stock = filter_stock(data.stok, flt.avm_list(), flt.kategori_list())
    start = flt.start if flt.start is not None else data.sales_start
    end = flt.end if flt.end is not None else data.sales_end
    return [
        charts.trend_figure(period_summary(sales, "M", start, end) if len(sales) else None, "ciro_kurus",
                            "Aylık ciro", width=8, height=3.6),
        charts.bar_figure(summarize_by(sales, "kategori"), "ciro_kurus", "Kategoriye göre ciro", width=7,
                          height=3.6),
        charts.bar_figure(summarize_by(sales, "avm"), "ciro_kurus", "AVM'ye göre ciro", width=7, height=4.2,
                          color=charts.COLORS["accent2"]),
        charts.status_figure(status_counts(stock), width=5.5, height=3.6, title="Stok durumu dağılımı (sentetik)"),
        charts.reorder_figure(reorder_by_category(stock), width=7, height=3.6),
    ]


def export_reports(data: AppData, out_dir, selection: list[str], flt: ReportFilter | None = None,
                   formats=("csv",), on_conflict: str = "error", overwrite: bool | None = None) -> ExportResult:
    """Seçilen raporları üretir. Çakışma: "error" (FileExistsError), "overwrite" veya "copy".

    `overwrite=True` eski çağrılarla uyum içindir ("overwrite" ile aynı).
    """
    if overwrite is not None:
        on_conflict = "overwrite" if overwrite else "error"
    flt = flt or ReportFilter()
    out_dir = Path(out_dir)
    if on_conflict == "error":
        existing = [p for p in planned_paths(out_dir, selection, formats) if p.exists()]
        if existing:
            raise FileExistsError(existing[0])
    else:
        planned_paths(out_dir, selection, formats)  # geçersiz seçimleri erkenden yakala
    result = ExportResult()
    created_at = dt.datetime.now()

    def attempt(name: str, action):
        try:
            result.created.append(action())
        except ExportError as exc:
            result.failed.append((name, str(exc)))

    tables = build_tables(data, selection, flt)
    if tables and "csv" in formats:
        written: dict[str, str] = {}
        for table in tables:
            name = REPORTS[table.key][0]
            before = len(result.created)
            attempt(name, lambda t=table, n=name: write_table_csv(t, out_dir / n, on_conflict))
            if len(result.created) > before:
                written[table.key] = result.created[-1].name
        attempt(INFO_FILE, lambda: write_info_csv(tables, written, out_dir / INFO_FILE, created_at, on_conflict))
    if tables and "xlsx" in formats:
        attempt(WORKBOOK_FILE, lambda: write_workbook(tables, out_dir / WORKBOOK_FILE, created_at, on_conflict))
    if "grafikler" in selection:
        for fig, name in zip(build_figures(data, flt), CHART_FILES):
            attempt(name, lambda f=fig, n=name: charts.save_png(f, resolve_target(out_dir / n, on_conflict),
                                                                overwrite=True))
    return result
