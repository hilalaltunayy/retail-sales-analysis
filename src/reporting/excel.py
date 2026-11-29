"""Biçimlendirilmiş Excel (XLSX) raporu — openpyxl ile. Excel kurulumu GEREKMEZ.

Bir çalışma kitabı: seçilen her rapor ayrı sayfada + "Rapor Bilgisi" sayfası.
Her rapor sayfası: 1. satır başlık, 2. satır kısa kapsam, 4. satır sütun başlıkları, 5. satırdan
itibaren veri. Başlık birleştirmesi yalnız tablonun ÜSTÜNDEDİR; veri tablosunda birleşik hücre yoktur,
bu yüzden filtre ve sıralama sorunsuz çalışır. Sayılar gerçek sayı, tarihler gerçek tarih hücresidir.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.reporting.exports import ReportTable, atomic_write, resolve_target

TITLE_COLOR = "0F3B3A"
ACCENT = "3E9E92"
HEADER_FILL = PatternFill("solid", fgColor="1F2A37")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
BAND_FILL = PatternFill("solid", fgColor="F2F5F8")
CRITICAL_FILL = PatternFill("solid", fgColor="FCEFD9")
OUT_FILL = PatternFill("solid", fgColor="FBE0E0")
THIN = Side(style="thin", color="D5DCE4")
NUMBER_FORMATS = {
    "money": '#,##0.00 "₺"',
    "int": "#,##0",
    "pct": "0.0%",
    "date": "dd.mm.yyyy",
}
HEADER_ROW, FIRST_DATA_ROW = 4, 5
SHEET_NAMES = {"genel": "Genel Satış", "kategori": "Kategori Satış", "avm": "AVM Satış",
               "kritik": "Kritik Stok", "stok": "Stok Durumu"}


def _cell_value(value, kind: str):
    """Excel hücresine yazılacak gerçek tip (para: TL sayı, tarih: date)."""
    if value is None:
        return None
    match kind:
        case "money":
            return float(Decimal(int(value)) / 100)
        case "int":
            return int(value)
        case "pct":
            return float(value)
        case "date":
            return dt.date.fromisoformat(str(value)[:10])
        case "num":
            return float(value) if isinstance(value, Decimal) else value
        case _:
            return value


def _width(values: list, header: str) -> float:
    longest = max([len(str(header))] + [len(str(v)) for v in values if v is not None])
    return min(max(10, longest * 1.15 + 3), 48)


def _write_sheet(wb: Workbook, table: ReportTable, scope: str) -> None:
    ws = wb.create_sheet(SHEET_NAMES.get(table.key, table.title)[:31])
    n_cols = len(table.columns)
    last_col = get_column_letter(n_cols)
    ws["A1"] = table.title
    ws["A1"].font = Font(bold=True, size=15, color=TITLE_COLOR)
    ws.merge_cells(f"A1:{last_col}1")
    ws["A2"] = scope
    ws["A2"].font = Font(size=9, color="5B6675", italic=True)
    ws.merge_cells(f"A2:{last_col}2")
    ws.row_dimensions[1].height = 26
    ws.row_dimensions[HEADER_ROW].height = 32
    for col, column in enumerate(table.columns, start=1):
        cell = ws.cell(row=HEADER_ROW, column=col, value=column.header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=Side(style="medium", color=ACCENT))
    for r, row in enumerate(table.rows, start=FIRST_DATA_ROW):
        unit = row[2] if table.key == "genel" else None
        for col, (value, column) in enumerate(zip(row, table.columns), start=1):
            cell = ws.cell(row=r, column=col, value=_cell_value(value, column.kind))
            cell.border = Border(bottom=THIN)
            if column.kind in NUMBER_FORMATS:
                cell.number_format = NUMBER_FORMATS[column.kind]
            elif column.kind == "num":  # genel rapor: birime göre biçim
                cell.number_format = NUMBER_FORMATS["money"] if unit == "TL" else NUMBER_FORMATS["int"]
            if column.kind in ("money", "int", "pct", "num"):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center", wrap_text=column.kind == "text" and col == 1)
    last_row = max(FIRST_DATA_ROW, FIRST_DATA_ROW + len(table.rows) - 1)
    data_range = f"A{FIRST_DATA_ROW}:{last_col}{last_row}"
    if table.rows:
        # Satır bantları formülle: sıralama/filtreden sonra da doğru kalır.
        ws.conditional_formatting.add(data_range, FormulaRule(formula=["MOD(ROW(),2)=0"], fill=BAND_FILL))
        if table.status_column:
            status_col = get_column_letter([c.header for c in table.columns].index(table.status_column) + 1)
            ws.conditional_formatting.add(data_range, FormulaRule(
                formula=[f'${status_col}{FIRST_DATA_ROW}="Tükendi"'], fill=OUT_FILL,
                font=Font(color="9B1C1C"), stopIfTrue=True))
            ws.conditional_formatting.add(data_range, FormulaRule(
                formula=[f'${status_col}{FIRST_DATA_ROW}="Kritik"'], fill=CRITICAL_FILL,
                font=Font(color="7A4F00"), stopIfTrue=True))
    ws.auto_filter.ref = f"A{HEADER_ROW}:{last_col}{last_row}"
    ws.freeze_panes = f"A{FIRST_DATA_ROW}"
    for col, column in enumerate(table.columns, start=1):
        values = [_cell_value(row[col - 1], column.kind) for row in table.rows]
        shown = [f"{v:,.2f} ₺" if column.kind == "money" else v for v in values]
        ws.column_dimensions[get_column_letter(col)].width = _width(shown, column.header)
    ws.sheet_view.showGridLines = False


def _write_info_sheet(wb: Workbook, tables: list[ReportTable], created_at: dt.datetime) -> None:
    ws = wb.create_sheet("Rapor Bilgisi")
    ws["A1"] = "Rapor bilgisi"
    ws["A1"].font = Font(bold=True, size=15, color=TITLE_COLOR)
    ws["A2"] = f"Oluşturma: {created_at.strftime('%d.%m.%Y %H:%M')}"
    ws["A2"].font = Font(size=9, color="5B6675", italic=True)
    headers = ["Rapor", "Alan", "Değer"]
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=HEADER_ROW, column=col, value=header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    r = FIRST_DATA_ROW
    for table in tables:
        entries = [("Sayfa", SHEET_NAMES.get(table.key, table.title))]
        entries += [(f"Filtre: {k}", v) for k, v in table.filters.items()]
        entries += [("Not", note) for note in table.notes]
        for field_name, value in entries:
            for col, text in enumerate((table.title, field_name, value), start=1):
                cell = ws.cell(row=r, column=col, value=text)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = Border(bottom=THIN)
            r += 1
    ws.auto_filter.ref = f"A{HEADER_ROW}:C{max(r - 1, FIRST_DATA_ROW)}"
    ws.freeze_panes = f"A{FIRST_DATA_ROW}"
    for col, width in zip("ABC", (30, 26, 70)):
        ws.column_dimensions[col].width = width
    ws.sheet_view.showGridLines = False


def write_workbook(tables: list[ReportTable], path, created_at: dt.datetime | None = None,
                   on_conflict: str = "error") -> Path:
    """Seçilen raporları tek bir biçimlendirilmiş çalışma kitabına yazar."""
    if not tables:
        raise ValueError("Excel için en az bir rapor gerekir")
    created_at = created_at or dt.datetime.now()
    wb = Workbook()
    wb.remove(wb.active)
    for table in tables:
        scope = " · ".join(f"{k}: {v}" for k, v in table.filters.items())
        _write_sheet(wb, table, scope)
    _write_info_sheet(wb, tables, created_at)
    wb.properties.title = "Satış ve stok raporları"
    wb.properties.creator = "Satış Analizi ve Kritik Stok Raporlama Programı"
    target = resolve_target(path, on_conflict)
    return atomic_write(target, lambda temp: wb.save(temp))
