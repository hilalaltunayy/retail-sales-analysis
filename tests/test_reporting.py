"""Raporlama: yapısal olarak düzgün CSV, Türkçe round-trip, üzerine yazma kontrolü, PNG, biçimler.

Aşama 3: CSV dosyaları yalnız tablo içerir (tek başlık, sabit sütun sayısı); filtre ve notlar
rapor_bilgisi.csv dosyasındadır. Testlerin adları Aşama 2 ile aynıdır, beklentiler yeni sözleşmeye göredir.
"""
import csv

import pandas as pd
import pytest

from src.reporting import charts
from src.reporting.exports import ExportError, describe_filters, read_report_csv, write_report_csv
from src.reporting.service import CHART_FILES, INFO_FILE, REPORTS, ReportFilter, export_reports, planned_paths
from src.utils.formatting import (compact_int, compact_tl, excel_tl, format_bytes, format_date, format_decimal,
                                  format_int, format_percent, format_tl)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle, delimiter=";"))


def test_report_csv_is_excel_friendly_and_round_trips_turkish(tmp_path):
    table = pd.DataFrame({"Kategori": ["Yiyecek ve İçecek", "Hediyelik Eşya; özel"],
                          "Not": ["₺ işareti", 'tırnak "x"']})
    path = write_report_csv(table, tmp_path / "çıktı ğüş.csv", "Kategori bazlı satış raporu")
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")             # UTF-8 BOM
    rows = read_rows(path)
    assert rows[0] == ["Kategori", "Not"]                            # ilk satır başlık
    assert rows[1:] == [["Yiyecek ve İçecek", "₺ işareti"], ["Hediyelik Eşya; özel", 'tırnak "x"']]
    assert {len(r) for r in rows} == {2}                             # her satırda aynı sütun sayısı
    pd.testing.assert_frame_equal(read_report_csv(path), table)


def test_existing_file_is_not_overwritten_without_permission(tmp_path):
    path = tmp_path / "rapor.csv"
    path.write_text("eski", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_report_csv(pd.DataFrame({"a": [1]}), path, "Test")
    assert path.read_text(encoding="utf-8") == "eski"
    write_report_csv(pd.DataFrame({"a": [1]}), path, "Test", overwrite=True)
    assert read_rows(path) == [["a"], ["1"]]


def test_write_error_becomes_friendly_message(tmp_path):
    target = tmp_path / "klasör.csv"
    target.mkdir()  # aynı adla klasör: dosya yazılamaz
    with pytest.raises(ExportError):
        write_report_csv(pd.DataFrame({"a": [1]}), target, "Test", overwrite=True)


def test_export_all_reports_and_charts(app_data, tmp_path):
    result = export_reports(app_data, tmp_path, list(REPORTS))
    assert result.ok and not result.failed
    expected = {name for name, _ in REPORTS.values() if name} | set(CHART_FILES) | {INFO_FILE}
    assert {p.name for p in result.created} == expected
    for path in result.created:
        assert path.is_file() and path.stat().st_size > 0
    for name in CHART_FILES:
        assert (tmp_path / name).read_bytes()[:8] == PNG_SIGNATURE
    general = read_report_csv(tmp_path / "genel_satis_raporu.csv").set_index("Gösterge")
    assert general.loc["Toplam ciro", "Değer"] == pytest.approx(68_551_365.91)
    assert general.loc["Satılan adet", "Değer"] == 298_712
    assert general.loc["Müdahale gerektiren stok noktası (sentetik)", "Değer"] == 32
    assert len(read_report_csv(tmp_path / "kritik_stok_raporu.csv")) == 32
    assert len(read_report_csv(tmp_path / "stok_durum_raporu.csv")) == 80
    with pytest.raises(FileExistsError):
        export_reports(app_data, tmp_path, ["genel"])


def test_filtered_reports_state_filters(app_data, tmp_path):
    flt = ReportFilter(start="2022-01-01", end="2022-12-31", avm_kodu="AVM05", kategori_kodu="KTP")
    export_reports(app_data, tmp_path, ["kategori", "kritik"], flt)
    info = read_rows(tmp_path / INFO_FILE)
    assert info[0] == ["Rapor", "Dosya", "Alan", "Değer"]
    assert ["Kategori bazlı satış raporu", "kategori_satis_raporu.csv", "Filtre: Satış tarihi",
            "01.01.2022 – 31.12.2022"] in info
    assert ["Kategori bazlı satış raporu", "kategori_satis_raporu.csv", "Filtre: AVM", "Kanyon"] in info
    assert ["Kategori bazlı satış raporu", "kategori_satis_raporu.csv", "Filtre: Kategori", "Kitap"] in info
    categories = read_report_csv(tmp_path / "kategori_satis_raporu.csv")
    assert list(categories["Kategori kodu"]) == ["KTP"]
    critical_info = [r for r in info if r[0] == "Kritik stok raporu"]
    assert not any(r[2] == "Filtre: Satış tarihi" for r in critical_info)   # stok tarihe bağlı değil
    assert any(r[2:] == ["Filtre: Stok referans tarihi", "09.03.2023"] for r in critical_info)


def test_planned_paths_and_unknown_report(tmp_path):
    paths = planned_paths(tmp_path, ["genel", "grafikler"])
    assert {p.name for p in paths} == {"genel_satis_raporu.csv", INFO_FILE} | set(CHART_FILES)
    assert {p.name for p in planned_paths(tmp_path, ["genel"], ("xlsx",))} == {"satis_stok_raporlari.xlsx"}
    with pytest.raises(ValueError):
        planned_paths(tmp_path, ["pdf"])
    with pytest.raises(ValueError):
        planned_paths(tmp_path, ["genel"], ("pdf",))


def test_empty_data_produces_placeholder_chart(tmp_path):
    figure = charts.trend_figure(None)
    path = charts.save_png(figure, tmp_path / "bos.png")
    assert path.read_bytes()[:8] == PNG_SIGNATURE
    with pytest.raises(FileExistsError):
        charts.save_png(figure, path)


def test_describe_filters():
    assert describe_filters() == {"AVM": "Tümü", "Kategori": "Tümü"}
    assert describe_filters("2022-01-01", "2022-02-01", "Kanyon")["Satış tarihi"] == "01.01.2022 – 01.02.2022"


@pytest.mark.parametrize("func,value,expected", [
    (format_tl, 6_855_136_591, "68.551.365,91 ₺"),
    (format_int, 298_712, "298.712"),
    (format_decimal, 1234.5, "1.234,5"),
    (format_percent, 0.453, "%45,3"),
    (format_date, "2023-03-08", "08.03.2023"),
    (compact_tl, 6_855_136_591, "68,6 milyon ₺"),
    (compact_tl, 60_000_000, "600 bin ₺"),
    (compact_int, 12_345, "12,3 bin"),
    (excel_tl, 150_040, "1500,40"),
    (excel_tl, 5, "0,05"),
    (compact_tl, 240_000_000, "2,4 milyon ₺"),
    (compact_tl, 150_000_000_000, "1,5 milyar ₺"),
    (compact_int, 950, "950"),
    (format_bytes, 512, "512 bayt"),
    (format_bytes, 1536, "1,5 KB"),
    (format_bytes, 5 * 1024 * 1024, "5,0 MB"),
])
def test_turkish_display_formats(func, value, expected):
    assert func(value) == expected
