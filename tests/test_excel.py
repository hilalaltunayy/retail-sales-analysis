"""Excel (XLSX) çıktısı: openpyxl ile yeniden açılıp hücre tipleri, değerler ve biçimler denetlenir."""
import datetime as dt

import pytest
from openpyxl import load_workbook

from src.reporting.excel import FIRST_DATA_ROW, HEADER_ROW, SHEET_NAMES
from src.reporting.service import REPORTS, ReportFilter, WORKBOOK_FILE, export_reports

TABLES = [k for k in REPORTS if k != "grafikler"]


@pytest.fixture(scope="module")
def workbook(app_data, tmp_path_factory):
    folder = tmp_path_factory.mktemp("excel")
    export_reports(app_data, folder, TABLES, formats=("xlsx",))
    return load_workbook(folder / WORKBOOK_FILE)


def header(ws):
    return [c.value for c in ws[HEADER_ROW] if c.value is not None]


def test_sheets_and_structure(workbook):
    assert workbook.sheetnames == [SHEET_NAMES[k] for k in TABLES] + ["Rapor Bilgisi"]
    for name in workbook.sheetnames:
        ws = workbook[name]
        assert ws.freeze_panes == f"A{FIRST_DATA_ROW}"
        assert ws.auto_filter.ref.startswith(f"A{HEADER_ROW}:")
        for merged in ws.merged_cells.ranges:          # birleşik hücre yalnız tablo üstünde
            assert merged.max_row < HEADER_ROW


def test_general_values_are_real_numbers(workbook):
    ws = workbook["Genel Satış"]
    rows = {ws.cell(r, 1).value: ws.cell(r, 2) for r in range(FIRST_DATA_ROW, ws.max_row + 1)}
    revenue = rows["Toplam ciro"]
    assert isinstance(revenue.value, float) and revenue.value == pytest.approx(68_551_365.91, abs=1e-6)
    assert "₺" in revenue.number_format and "0.00" in revenue.number_format
    assert rows["Satılan adet"].value == 298_712 and rows["Satılan adet"].number_format == "#,##0"
    assert rows["İşlem sayısı"].value == 99_457
    assert ws.cell(FIRST_DATA_ROW, 4).value == dt.datetime(2021, 1, 1)
    assert ws.cell(FIRST_DATA_ROW, 4).number_format == "dd.mm.yyyy"


def test_category_sheet_money_kurus_and_percent(workbook):
    ws = workbook["Kategori Satış"]
    assert header(ws) == ["Kategori kodu", "Kategori", "Satılan adet", "İşlem sayısı", "Ciro (TL)",
                          "Ciro (kuruş)", "Ciro payı (%)", "Ortalama işlem tutarı (TL)"]
    rows = list(ws.iter_rows(min_row=FIRST_DATA_ROW, values_only=True))
    assert len(rows) == 8
    total_kurus = sum(r[5] for r in rows)
    assert total_kurus == 6_855_136_591
    for r in rows:
        assert round(r[4] * 100) == r[5]                         # TL ↔ kuruş kayıpsız
    assert sum(r[6] for r in rows) == pytest.approx(1.0)
    assert ws.cell(FIRST_DATA_ROW, 7).number_format == "0.0%"


def test_stock_sheets_and_conditional_format(workbook):
    critical, stock = workbook["Kritik Stok"], workbook["Stok Durumu"]
    assert critical.max_row - HEADER_ROW == 32 and stock.max_row - HEADER_ROW == 80
    statuses = [critical.cell(r, 7).value for r in range(FIRST_DATA_ROW, critical.max_row + 1)]
    assert statuses.count("Tükendi") == 8 and statuses.count("Kritik") == 24
    assert sum(critical.cell(r, 8).value for r in range(FIRST_DATA_ROW, critical.max_row + 1)) == 1_392
    rules = [rule.formula[0] for cf in stock.conditional_formatting for rule in cf.rules]
    assert any("Tükendi" in f for f in rules) and any("Kritik" in f for f in rules)
    assert any(f.startswith("MOD(ROW()") for f in rules)       # bant biçimi sıralamadan sonra da doğru
    assert isinstance(stock.cell(FIRST_DATA_ROW, 9).value, dt.datetime)


def test_info_sheet_lists_filters(workbook):
    ws = workbook["Rapor Bilgisi"]
    fields = [(ws.cell(r, 1).value, ws.cell(r, 2).value) for r in range(FIRST_DATA_ROW, ws.max_row + 1)]
    assert ("Kritik stok raporu", "Filtre: Stok referans tarihi") in fields
    assert ("Genel satış raporu", "Filtre: Satış tarihi") in fields


def test_filtered_workbook_matches_screen_filter(app_data, tmp_path):
    flt = ReportFilter(avm_kodlari=["AVM03"], kategori_kodlari=["GYM"])   # Forum Istanbul + Giyim
    export_reports(app_data, tmp_path, ["genel"], flt, formats=("xlsx",))
    ws = load_workbook(tmp_path / WORKBOOK_FILE)["Genel Satış"]
    rows = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(FIRST_DATA_ROW, ws.max_row + 1)}
    assert rows["Satılan adet"] == 5_239 and rows["İşlem sayısı"] == 1_729
    assert rows["Toplam ciro"] == pytest.approx(1_572_119.12)
