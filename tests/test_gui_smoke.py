"""PySide6 arayüzü için temel smoke testleri (ekransız 'offscreen' platformunda).

PySide6 kurulu değilse (ör. global Python) testler atlanır; proje .venv ortamında çalışır.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QDate, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402


@pytest.fixture(scope="module")
def window(app_data):
    from src.ui.app import create_app
    from src.ui.main_window import MainWindow

    app = create_app([])
    win = MainWindow(app_data)
    win.resize(1366, 768)
    win.show()
    app.processEvents()
    yield win
    win.close()
    win.deleteLater()
    app.processEvents()


def test_six_pages_and_navigation(window):
    titles = [window.nav.item(i).text() for i in range(window.nav.count())]
    assert titles == ["Genel Bakış", "Satış Analizi", "Stok Durumu", "Kritik Stoklar", "Veri Kaynakları",
                      "Raporlar"]
    for i in range(6):
        window.show_page(i)
        assert window.stack.currentIndex() == i
    QTest.keyClick(window, Qt.Key_3, Qt.ControlModifier)
    assert window.stack.currentIndex() == 2


def test_overview_kpis_come_from_data(window):
    page = window.pages[0]
    assert page.kpis["ciro"].value.text() == "68.551.365,91 ₺"
    assert page.kpis["adet"].value.text() == "298.712"
    assert page.kpis["islem"].value.text() == "99.457"
    assert page.kpis["mudahale"].value.text() == "32 / 80"
    assert page.table_model.rowCount() == 32


def test_sales_filters_invalid_range_and_empty_result(window):
    page = window.pages[1]
    page.end.setDate(QDate(2021, 1, 1))
    page.start.setDate(QDate(2021, 6, 1))
    page.refresh()
    assert not page.message.isHidden() and "sonra olamaz" in page.message.text()
    page.clear_filters()
    assert page.message.isHidden()
    assert page.kpi_revenue.value.text() == "68.551.365,91 ₺"
    assert page.record_model.rowCount() == 99_457
    # AVM + kategori araması + tek gün: sonuç tutarlı, boşsa çökmez
    page.start.setDate(QDate(2021, 1, 2))
    page.end.setDate(QDate(2021, 1, 2))
    page.search.set_text_now("cevahir kitap")
    rows = page.record_model.rowCount()
    assert page.empty_label.isHidden() == (rows > 0)
    assert set(page.record_model.frame["avm_adi"]) <= {"Cevahir AVM"}
    page.search.set_text_now("hiç olmayan avm")
    assert page.record_model.rowCount() == 0 and not page.empty_label.isHidden()
    assert page.kpi_revenue.value.text() == "0,00 ₺"
    page.clear_filters()


def test_sales_table_sorting(window):
    page = window.pages[1]
    model = page.record_model
    model.sort(6, Qt.DescendingOrder)               # satır tutarı
    assert model.value(0, "satir_tutari_kurus") == 525_000   # 5 × 1.050,00 TL
    model.sort(6, Qt.AscendingOrder)
    assert model.value(0, "satir_tutari_kurus") == 523        # 1 × 5,23 TL


def test_stock_page_filters(window):
    page = window.pages[2]
    assert page.model.rowCount() == 80
    page.search.set_text_now("tükendi")
    assert page.model.rowCount() == 8
    page.search.set_text_now("kritik")                 # durum değeri; "Kritik eşik" başlığı değil
    assert page.model.rowCount() == 24 and set(page.model.frame["durum"]) == {"Kritik"}
    page.search.set_text_now("cevahir")
    assert page.model.rowCount() == 8
    page.search.set_text_now("")
    assert page.model.rowCount() == 80


def test_critical_page_segments(window):
    page = window.pages[3]
    assert page.model.rowCount() == 32
    page.segment_buttons["Kritik"].click()
    assert page.model.rowCount() == 24
    page.segment_buttons["Tükendi"].click()
    assert page.model.rowCount() == 8
    page.segment_buttons["mudahale"].click()
    assert page.kpi_order.value.text() == "1.392 adet"


def test_sales_filter_does_not_change_stock_pages(window):
    window.pages[1].start.setDate(QDate(2022, 1, 1))
    window.pages[1].refresh()
    window.pages[2].refresh()
    assert "Normal 48" in window.pages[2].counts_label.text()
    window.pages[1].clear_filters()


def test_reports_page_creates_files(window, tmp_path):
    page = window.pages[5]
    page.folder.setText(str(tmp_path))
    result = page.create_reports()                     # varsayılan: CSV + Excel + PNG
    assert len(result.created) == 12 and all(p.is_file() for p in result.created)
    assert page.result_model.rowCount() == 12
    declined = page.create_reports(choose_conflict=lambda existing: None)
    assert declined is None and "İptal" in page.message.text()
    again = page.create_reports(choose_conflict=lambda existing: "overwrite")
    assert len(again.created) == 12 and not again.failed


def test_sources_page_shows_real_checks(window, app_data):
    from src.data.loader import source_metadata
    from src.ui.pages.sources import validation_rows

    rows = validation_rows(app_data, source_metadata())
    assert len(rows) >= 9 and all(r["durum"] == "Geçti" for r in rows)


def test_png_export_has_no_hover_artifacts(window, tmp_path):
    """Ekranda fare vurgusu/ipucu/maskot olsa da PNG çıktısı değişmez."""
    from src.reporting import charts
    chart = window.pages[0].trend_chart
    before = charts.save_png(chart.figure, tmp_path / "once.png").read_bytes()
    chart.hover_point(6)
    after = charts.save_png(chart.figure, tmp_path / "sonra.png").read_bytes()
    chart.clear_hover()
    assert before == after


def test_status_delegate_draws_crisp_dots(window):
    """Durum noktası vektörel çizilir: %100 ve %150 ölçekte kenar yumuşatmalı daire, metin de çizilir."""
    from PySide6.QtCore import QModelIndex
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem
    from src.ui.widgets import StatusDelegate

    table = window.pages[2].table
    index = table.model().index(0, 2)                      # Durum sütunu
    for ratio in (1.0, 1.5):
        image = QImage(int(140 * ratio), int(32 * ratio), QImage.Format_ARGB32)
        image.setDevicePixelRatio(ratio)
        image.fill(QColor(22, 29, 39))
        painter = QPainter(image)
        option = QStyleOptionViewItem()
        option.rect = table.visualRect(index).translated(-table.visualRect(index).topLeft())
        option.widget = table
        StatusDelegate(table).paint(painter, option, index)
        painter.end()
        colors = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
        assert len(colors) > 12                            # yumuşatılmış kenar = ara tonlar
    assert isinstance(index, QModelIndex)


def test_searchable_checklist_returns_exact_codes(window):
    page = window.pages[5]
    lst = page.mall_list
    assert lst.selected_codes() is None                    # hepsi seçili → filtre yok
    lst.search.setText("istinye")
    lst.set_all(False)
    assert "AVM04" not in lst.checked_codes() and len(lst.checked_codes()) == 9
    lst.search.setText("")
    lst.set_all(False)
    assert lst.checked_codes() == [] and not page.create_button.isEnabled()
    lst.set_all(True)
    assert lst.selected_codes() is None and page.create_button.isEnabled()
