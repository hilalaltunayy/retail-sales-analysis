"""Uçtan uca (E2E) kullanıcı akışı — QTest ile gerçek klavye/fare/tekerlek olayları.

Ortam: Qt "offscreen" platformu (gerçek pencere yöneticisi yok). Olaylar widget'lara Qt'nin olay
sistemiyle gönderilir; işletim sistemi düzeyindeki sürükle-bırak, dokunmatik yüzey ve native dosya
pencereleri bu testlerin kapsamı dışındadır (bkz. docs/QA_REPORT.md).
"""
import hashlib

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("openpyxl")

from openpyxl import load_workbook  # noqa: E402
from PySide6.QtCore import QDate, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.reporting.exports import read_report_csv  # noqa: E402


@pytest.fixture(scope="module")
def win(app_data):
    from src.ui.app import create_app
    from src.ui.main_window import MainWindow

    app = create_app([])
    window = MainWindow(app_data)
    window.resize(1366, 720)
    window.show()
    QTest.qWaitForWindowExposed(window)
    app.processEvents()
    yield window
    window.close()                                       # 23. güvenli kapanış
    window.deleteLater()
    app.processEvents()
    assert not window.isVisible()


def type_search(box, text: str) -> None:
    """Klavyeyle yazar. Not: PySide6 6.12'de QTest.keyClicks Türkçe harfte (ü, ş …) süreci çökertiyor
    (yalın QLineEdit ile de tekrarlandı); bu harfler giriş yöntemi gibi `insert` ile gönderilir."""
    box.edit.setFocus()
    box.edit.selectAll()
    QTest.keyClick(box.edit, Qt.Key_Backspace)
    for ch in text:
        if ch.isascii():
            QTest.keyClick(box.edit, ch)
        else:
            box.edit.insert(ch)
    QTest.qWait(box._timer.interval() + 120)             # gecikmeli (debounce) arama


def wheel(widget, delta: int, pos: QPoint | None = None) -> None:
    pos = pos or widget.rect().center()
    event = QWheelEvent(QPointF(pos), QPointF(widget.mapToGlobal(pos)), QPoint(0, 0), QPoint(0, delta),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


def data_point_pos(chart, index: int) -> QPoint:
    """Veri noktasının Qt (mantıksal) koordinatı."""
    info = chart.info
    x, y = info.ax.transData.transform((index, float(info.data.iloc[index][info.metric])))
    ratio = chart.canvas.device_pixel_ratio or 1
    return QPoint(int(x / ratio), int((chart.figure.bbox.height - y) / ratio))


def test_01_02_open_and_visit_all_screens(win):
    for i in range(6):
        QTest.keyClick(win, Qt.Key_1 + i, Qt.ControlModifier)
        assert win.stack.currentIndex() == i
    rect = win.nav.visualItemRect(win.nav.item(1))
    QTest.mouseClick(win.nav.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    assert win.stack.currentIndex() == 1
    QTest.keyClick(win.nav, Qt.Key_Down)                 # klavye ile gezinme
    assert win.stack.currentIndex() == 2


def test_03_04_05_sales_dates_metric_and_search(win, app_data):
    page = win.pages[1]
    win.show_page(1)
    page.start.setDate(QDate(2022, 1, 1))
    page.end.setDate(QDate(2022, 12, 31))
    page.metric.setFocus()
    QTest.keyClick(page.metric, Qt.Key_Down)             # Ciro → Satılan adet
    QTest.qWait(260)
    assert page.metric.currentData() == "adet" and "adet" in page.trend_panel.title_label.text()
    type_search(page.search, "kanyon")
    expected = app_data.satislar[(app_data.satislar.avm_adi == "Kanyon")
                                 & app_data.satislar.tarih.between("2022-01-01", "2022-12-31")]
    assert page.kpi_units.value.text() == "27.379" == f"{expected.adet.sum():,}".replace(",", ".")
    assert page.kpi_tx.value.text() == "9.153"
    assert set(page.mall_model.frame["ad"]) == {"Kanyon"} and page.category_model.rowCount() == 8
    type_search(page.search, "forum giyim")              # özet tablolar ve KPI aynı kapsamı kullanır
    assert page.category_model.rowCount() == 1 and page.mall_model.rowCount() == 1
    assert int(page.category_model.frame["adet"].sum()) == int(page.record_model.frame["adet"].sum())
    page.clear_filters()
    assert page.kpi_units.value.text() == "298.712"


def test_06_sort_records_by_header_click(win):
    page = win.pages[1]
    page.tabs.setCurrentIndex(2)
    header = page.record_table.horizontalHeader()
    x = header.sectionViewportPosition(6) + header.sectionSize(6) // 2
    QTest.mouseClick(header.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(x, header.height() // 2))
    first_click = page.record_model.value(0, "satir_tutari_kurus")
    QTest.mouseClick(header.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(x, header.height() // 2))
    second_click = page.record_model.value(0, "satir_tutari_kurus")
    assert {first_click, second_click} == {523, 525_000}  # en küçük ve en büyük satır tutarı
    type_search(page.search, "teknoloji")                # arama + sıralama birlikte
    assert set(page.record_model.frame["kategori_adi"]) == {"Teknoloji"}
    values = list(page.record_model.frame["satir_tutari_kurus"])
    assert values == sorted(values) or values == sorted(values, reverse=True)
    page.clear_filters()


def test_07_08_09_stock_and_critical_search_and_clear(win):
    stock = win.pages[2]
    win.show_page(2)
    for text, rows in (("kritik", 24), ("tukendi", 8), ("istinye", 8), ("istanbul tükendi", 1)):
        type_search(stock.search, text)
        assert stock.model.rowCount() == rows, text
    QTest.keyClick(stock.search.edit, Qt.Key_Escape)     # 9. aramayı temizle
    QTest.qWait(300)
    assert stock.model.rowCount() == 80
    critical = win.pages[3]
    win.show_page(3)
    type_search(critical.search, "metrocity kozmetik")
    assert critical.model.rowCount() == 1
    assert critical.kpi_points.value.text() == "1" and critical.kpi_out.value.text() == "1"
    type_search(critical.search, "zzz")
    assert critical.model.rowCount() == 0 and not critical.empty_label.isHidden()
    assert critical.search.count.text() == "Sonuç yok" and not critical.export_button.isEnabled()
    type_search(critical.search, "")
    assert critical.model.rowCount() == 32


def test_10_11_12_13_chart_hover_tooltip_and_mascot(win, app_data):
    page = win.pages[1]
    win.show_page(1)
    page.clear_filters()
    chart = page.trend_chart
    chart.canvas.draw()
    QApplication.processEvents()
    QTest.mouseMove(chart.canvas, data_point_pos(chart, 6))
    QTest.qWait(80)
    assert chart.hover_index == 6 and chart.tooltip.isVisible()
    july = app_data.satislar[app_data.satislar.tarih.dt.to_period("M").astype(str) == "2021-07"]
    rows = dict(chart.last_content["rows"])
    assert rows["Adet"] == f"{july.adet.sum():,}".replace(",", ".")
    assert rows["Ciro"] == "2.802.468,58 ₺"
    assert chart.mascot.isVisible() and chart.mascot.mood == "happy"
    plays = chart.mascot.play_count
    QTest.mouseMove(chart.canvas, data_point_pos(chart, 6) + QPoint(1, 0))   # aynı nokta: tekrar oynamaz
    QTest.qWait(40)
    assert chart.mascot.play_count == plays
    QTest.mouseMove(chart.canvas, data_point_pos(chart, 13))
    QTest.qWait(60)
    assert chart.mascot.mood == "sad"
    QTest.mouseMove(chart.canvas, data_point_pos(chart, 26))                 # kısmi Mart 2023
    QTest.qWait(60)
    assert chart.mascot.mood == "calm" and "Kısmi" in chart.last_content["note"]
    page.mascot_toggle.click()                                               # 13. maskotu kapat
    chart.clear_hover()
    QTest.mouseMove(chart.canvas, data_point_pos(chart, 6) + QPoint(0, 2))
    QTest.qWait(60)
    assert chart.tooltip.isVisible() and not chart.mascot.isVisible()
    page.mascot_toggle.click()
    chart.clear_hover()


def test_14_to_20_reports_flow(win, tmp_path, app_data):
    page = win.pages[5]
    win.show_page(5)
    folder = tmp_path / "Raporlar Klasörü"
    page.folder.setText(str(folder))
    QTest.mouseClick(page.format_buttons["both"], Qt.LeftButton)
    page.mall_list.search.setText("forum")
    page.mall_list.set_all(False)                        # yalnız görünen (Forum) kaldırılır
    page.mall_list.search.setText("")
    page.mall_list.set_all(False)
    page.mall_list.search.setText("forum")
    page.mall_list.set_all(True)                         # yalnız Forum Istanbul seçili
    assert page.mall_list.selected_codes() == ["AVM03"]
    result = page.create_reports()                       # 15. boş klasöre CSV + XLSX + PNG
    assert result.ok and len(result.created) == 12
    general = read_report_csv(folder / "genel_satis_raporu.csv").set_index("Gösterge")["Değer"]   # 16.
    forum = app_data.satislar[app_data.satislar.avm_adi == "Forum Istanbul"]
    assert general["Satılan adet"] == forum.adet.sum()
    ws = load_workbook(folder / "satis_stok_raporlari.xlsx")["AVM Satış"]
    assert ws.max_row - 4 == 1 and ws.cell(5, 2).value == "Forum Istanbul"
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    assert page.create_reports(choose_conflict=lambda files: None) is None        # 17–18. iptal
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == hashes
    over = page.create_reports(choose_conflict=lambda files: "overwrite")       # 19.
    assert len(over.created) == 12 and len(list(folder.iterdir())) == 12
    copy = page.create_reports(choose_conflict=lambda files: "copy")            # 20.
    assert len(copy.created) == 12 and len(list(folder.iterdir())) == 24
    assert all(p.name not in hashes for p in copy.created)
    type_search(page.result_search, "xlsx")
    assert page.result_model.rowCount() == 1


def test_21_22_resize_and_scrolling(win):
    sales = win.pages[1]
    win.show_page(1)
    for size in ((1000, 600), (1920, 1040), (1366, 720)):
        win.resize(*size)
        QApplication.processEvents()
    from PySide6.QtWidgets import QScrollArea
    area = sales.findChild(QScrollArea, "PageScroll")
    bar = area.verticalScrollBar()
    bar.setValue(0)
    wheel(sales.trend_chart.canvas, -240)                # grafik üzerinde tekerlek → sayfa kayar
    assert bar.value() > 0
    before = sales.metric.currentIndex()
    sales.metric.clearFocus()
    wheel(sales.metric, -120)                            # odaksız kutu değer değiştirmez
    assert sales.metric.currentIndex() == before
    table = sales.record_table
    sales.tabs.setCurrentIndex(2)
    QApplication.processEvents()
    table.verticalScrollBar().setValue(0)
    page_before = bar.value()
    wheel(table.viewport(), 120)                         # tablo en üstte + yukarı → sayfa kayar
    assert bar.value() < page_before or page_before == 0
    wheel(table.viewport(), -360)                        # tablo kendi içinde aşağı kayar
    assert table.verticalScrollBar().value() > 0
