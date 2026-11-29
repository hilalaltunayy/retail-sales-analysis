"""Masaüstü uygulamasını başlatır: log kurulumu, veri yükleme, hata pencereleri."""
from __future__ import annotations

import logging
import sys
import traceback

from src.data.loader import PROJECT_ROOT, DataLoadError, load_app_data

LOG_FILE = PROJECT_ROOT / "logs" / "app.log"


def setup_logging() -> logging.Logger:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=LOG_FILE, encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return logging.getLogger("uygulama")


def create_app(argv=None):
    """QApplication + tema. Testler de bu fonksiyonu kullanır."""
    from PySide6.QtCore import QLocale
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from src.ui.theme import QSS, app_icon

    app = QApplication.instance() or QApplication(argv or sys.argv)
    if app.property("yapilandirildi"):  # stil/yazı tipi yeniden uygulanırsa tüm widget'lar yeniden işlenir
        return app
    QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))  # takvim ve tarih adları Türkçe
    app.setApplicationName("Satış Analizi ve Kritik Stok Raporlama")
    app.setWindowIcon(app_icon())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setProperty("yapilandirildi", True)
    return app


def main() -> int:
    log = setup_logging()
    try:
        from PySide6.QtWidgets import QMessageBox
    except ImportError:
        print("PySide6 bulunamadı. Kurulum için README.md'deki adımları izleyin "
              "(baslat_gui.bat ilk çalıştırmada uyarır).")
        return 1
    app = create_app()

    def handle_exception(exc_type, exc, tb):
        log.error("Beklenmeyen hata:\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        from src.ui.dialogs import inform
        inform(None, "Beklenmeyen hata", "İşlem tamamlanamadı. Uygulamayı kullanmaya devam edebilirsiniz.",
               "Teknik ayrıntılar logs/app.log dosyasına yazıldı.", warning=True)

    sys.excepthook = handle_exception
    try:
        data = load_app_data()
    except DataLoadError as exc:
        log.error("Veri yüklenemedi: %s | %s", exc.message, exc.detail)
        box = QMessageBox(QMessageBox.Critical, "Veri yüklenemedi", exc.message)
        box.setInformativeText("Veri dosyalarını kontrol edin. Teknik ayrıntılar logs/app.log dosyasında.")
        box.addButton("Kapat", QMessageBox.AcceptRole)
        box.exec()
        return 1
    log.info("Veri yüklendi: %d satış, %d stok noktası", len(data.satislar), len(data.stok))

    from src.ui.main_window import MainWindow

    window = MainWindow(data)
    window.resize(1366, 800)
    window.show()
    return app.exec()
