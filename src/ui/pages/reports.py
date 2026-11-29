"""Ekran 6 — Raporlar: seçilen raporları CSV ve/veya Excel olarak, grafikleri PNG olarak dışa aktarır.

Kapsam kesin seçimle belirlenir (aranabilir onay listeleri → AVM/kategori kod listesi); serbest metinden
rapor kapsamı çıkarılmaz. Klasörde aynı adlı dosya varsa kullanıcı "Üzerine yaz / Yeni kopya oluştur /
İptal" arasında seçer; iptalde hiçbir dosya değişmez.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QRadioButton, QVBoxLayout, QWidget)

from src.data.loader import PROJECT_ROOT, AppData
from src.reporting.service import REPORTS, ReportFilter, export_reports, planned_paths
from src.ui.dialogs import ask_conflict
from src.ui.pages.sales import make_date_edit, to_qdate
from src.ui.theme import SPACE
from src.ui.widgets import (Column, DataFrameModel, Panel, SearchableChecklist, SearchBox, labeled, make_table,
                            notice, page_scaffold)
from src.utils.formatting import format_date
from src.utils.search import build_search_index, match_mask

DESCRIPTIONS = {
    "genel": "Ciro, adet, işlem sayısı, ortalama işlem tutarı ve stok özeti",
    "kategori": "Kategori başına adet, işlem, ciro ve ciro payı",
    "avm": "AVM başına adet, işlem, ciro ve ciro payı",
    "kritik": "Kritik ve tükenmiş stok noktaları, önerilen sipariş",
    "stok": "Seçilen AVM ve kategorilerdeki tüm stok noktaları",
    "grafikler": "Aylık ciro, kategori, AVM, stok durumu ve sipariş grafikleri (PNG)",
}
FORMAT_CHOICES = {"csv": ("csv",), "xlsx": ("xlsx",), "both": ("csv", "xlsx")}
DEFAULT_FOLDER = "outputs/reports"
RESULT_COLUMNS = [Column("dosya", "Dosya"), Column("tur", "Tür"), Column("boyut", "Boyut", "bytes"),
                  Column("durum", "Durum", "status"), Column("aciklama", "Açıklama")]


def resolve_folder(text: str) -> Path:
    """Göreli yol proje klasörüne göre çözülür (ekranda kişisel klasör yolu gösterilmez)."""
    path = Path(text.strip())
    return path if path.is_absolute() else PROJECT_ROOT / path


class ReportsPage(QWidget):
    title = "Raporlar"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        self.data = data
        page, layout, _ = page_scaffold(self.title, "Dosyalar Excel ile açılabilir")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)

        columns = QHBoxLayout()
        columns.setSpacing(SPACE["m"])

        choose = Panel("Raporlar", "Birden fazla seçebilirsiniz")
        self.checks: dict[str, QCheckBox] = {}
        for key, (_file, title) in REPORTS.items():
            box = QCheckBox(title)
            box.setChecked(True)
            hint = QLabel(DESCRIPTIONS[key])
            hint.setObjectName("Muted")
            hint.setContentsMargins(23, 0, 0, 4)
            choose.body.addWidget(box)
            choose.body.addWidget(hint)
            self.checks[key] = box
            box.toggled.connect(self._update_button)
        format_row = QHBoxLayout()
        self.format_group = QButtonGroup(self)
        self.format_buttons = {}
        for key, text in (("csv", "CSV"), ("xlsx", "Excel"), ("both", "Her ikisi")):
            button = QRadioButton(text)
            self.format_group.addButton(button)
            self.format_buttons[key] = button
            format_row.addWidget(button)
        format_row.addStretch(1)
        self.format_buttons["both"].setChecked(True)
        choose.body.addSpacing(SPACE["s"])
        choose.body.addWidget(labeled("Tablo raporlarının biçimi", self._wrap(format_row)))
        choose.body.addStretch(1)
        columns.addWidget(choose, 4)

        scope = Panel("Kapsam ve konum")
        min_date, max_date = to_qdate(data.sales_start), to_qdate(data.sales_end)
        self.start = make_date_edit(min_date, min_date, max_date)
        self.end = make_date_edit(max_date, min_date, max_date)
        dates = QHBoxLayout()
        dates.addWidget(labeled("Satış başlangıcı", self.start), 1)
        dates.addWidget(labeled("Satış bitişi", self.end), 1)
        scope.body.addLayout(dates)
        lists = QGridLayout()
        lists.setHorizontalSpacing(SPACE["m"])
        self.mall_list = SearchableChecklist(data.mall_names, "AVM")
        self.category_list = SearchableChecklist(data.category_names, "Kategori")
        lists.addWidget(labeled("AVM'ler", self.mall_list), 0, 0, Qt.AlignTop)
        lists.addWidget(labeled("Kategoriler", self.category_list), 0, 1, Qt.AlignTop)
        scope.body.addLayout(lists)
        scope.body.addWidget(notice(f"Tarih seçimi yalnız satış raporlarını etkiler. Stok raporları "
                                    f"{format_date(data.stock_date)} tarihli sentetik senaryodan seçilen AVM ve "
                                    f"kategorilere göre hazırlanır."))
        self.folder = QLineEdit(DEFAULT_FOLDER)
        self.folder.setToolTip("Göreli yol proje klasörüne göredir.")
        browse = QPushButton("Klasör seç…")
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder, 1)
        folder_row.addWidget(browse)
        scope.body.addWidget(labeled("Kayıt klasörü", self._wrap(folder_row)))
        buttons = QHBoxLayout()
        self.create_button = QPushButton("Raporları oluştur")
        self.create_button.setObjectName("Primary")
        self.open_button = QPushButton("Klasörü aç")
        buttons.addStretch(1)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.create_button)
        scope.body.addLayout(buttons)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        scope.body.addWidget(self.message)
        columns.addWidget(scope, 6)
        layout.addLayout(columns)

        result = Panel("Son oluşturulan dosyalar")
        self.result_search = SearchBox("Dosya ara (ör. kritik, xlsx, grafik)", scope="Yalnız bu tabloda")
        result.body.addWidget(self.result_search)
        self.result_rows = pd.DataFrame(columns=[c.key for c in RESULT_COLUMNS])
        self.result_model = DataFrameModel(RESULT_COLUMNS)
        self.result_table = make_table(self.result_model, fit=True, auto_height=True)
        result.body.addWidget(self.result_table)
        self.result_empty = QLabel("Henüz dosya oluşturulmadı.")
        self.result_empty.setObjectName("Muted")
        result.body.addWidget(self.result_empty)
        layout.addWidget(result)
        layout.addStretch(1)

        browse.clicked.connect(self.choose_folder)
        self.open_button.clicked.connect(self.open_folder)
        self.create_button.clicked.connect(lambda: self.create_reports())
        self.mall_list.selection_changed.connect(self._update_button)
        self.category_list.selection_changed.connect(self._update_button)
        self.result_search.changed.connect(self._show_results)
        self._update_button()
        self._show_results("")

    @staticmethod
    def _wrap(layout) -> QWidget:
        box = QWidget()
        layout.setContentsMargins(0, 0, 0, 0)
        box.setLayout(layout)
        return box

    def selection(self) -> list[str]:
        return [key for key, box in self.checks.items() if box.isChecked()]

    def formats(self) -> tuple[str, ...]:
        key = next(k for k, b in self.format_buttons.items() if b.isChecked())
        return FORMAT_CHOICES[key]

    def _update_button(self, *_args) -> None:
        ok = bool(self.selection()) and bool(self.mall_list.checked_codes()) and bool(
            self.category_list.checked_codes())
        self.create_button.setEnabled(ok)
        if not self.mall_list.checked_codes() or not self.category_list.checked_codes():
            self._set_message("En az bir AVM ve bir kategori seçin.", False)
        elif self.message.text().startswith("En az bir AVM"):
            self._set_message("", True)

    def _set_message(self, text: str, ok: bool) -> None:
        self.message.setObjectName("Success" if ok else "Error")
        self.message.setText(text)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def choose_folder(self) -> None:
        start = str(resolve_folder(self.folder.text()))
        folder = QFileDialog.getExistingDirectory(self, "Kayıt klasörünü seçin", start)
        if folder:  # pencere kapatılırsa değişiklik yok
            self.folder.setText(folder)

    def open_folder(self) -> None:
        folder = resolve_folder(self.folder.text())
        if not folder.is_dir():
            self._set_message("Klasör henüz yok; rapor oluşturulduğunda açılabilir.", False)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def report_filter(self) -> ReportFilter:
        return ReportFilter(start=self.start.date().toPython(), end=self.end.date().toPython(),
                            avm_kodlari=self.mall_list.selected_codes(),
                            kategori_kodlari=self.category_list.selected_codes())

    def create_reports(self, choose_conflict=None):
        """Raporları üretir. choose_conflict(mevcut_dosyalar) -> 'overwrite' | 'copy' | None (test için)."""
        start, end = self.start.date().toPython(), self.end.date().toPython()
        if start > end:
            self._set_message("Satış başlangıcı bitişten sonra olamaz.", False)
            return None
        if not self.folder.text().strip():
            self._set_message("Bir kayıt klasörü seçin.", False)
            return None
        folder = resolve_folder(self.folder.text())
        selection, formats = self.selection(), self.formats()
        existing = [p for p in planned_paths(folder, selection, formats) if p.exists()]
        mode = "error"
        if existing:
            mode = (choose_conflict or (lambda files: ask_conflict(self, files)))(existing)
            if mode is None:
                self._set_message("İptal edildi; hiçbir dosya değiştirilmedi.", False)
                return None
        result = export_reports(self.data, folder, selection, self.report_filter(), formats=formats,
                                on_conflict=mode)
        rows = [{"dosya": p.name, "tur": p.suffix[1:].upper(), "boyut": p.stat().st_size, "durum": "Oluşturuldu",
                 "aciklama": "Üzerine yazıldı" if mode == "overwrite" and p in existing else
                 ("Yeni kopya" if mode == "copy" else "")} for p in result.created]
        rows += [{"dosya": name, "tur": Path(name).suffix[1:].upper(), "boyut": 0, "durum": "Oluşturulamadı",
                  "aciklama": message} for name, message in result.failed]
        self.result_rows = pd.DataFrame(rows, columns=[c.key for c in RESULT_COLUMNS])
        self._show_results(self.result_search.text())
        if result.failed and result.created:
            self._set_message(f"{len(result.created)} dosya oluşturuldu, {len(result.failed)} dosya oluşturulamadı. "
                              "Ayrıntılar aşağıdaki tabloda.", False)
        elif result.failed:
            self._set_message("Hiçbir dosya oluşturulamadı. " + result.failed[0][1], False)
        else:
            self._set_message(f"{len(result.created)} dosya oluşturuldu.", True)
        return result

    def _show_results(self, query: str) -> None:
        rows = self.result_rows
        if len(rows):
            rows = rows[match_mask(build_search_index(rows, ["dosya", "tur", "durum", "aciklama"]), query)]
        self.result_model.set_frame(rows)
        self.result_search.set_count(len(rows), len(self.result_rows), "dosya")
        self.result_empty.setVisible(rows.empty)
        self.result_empty.setText("Henüz dosya oluşturulmadı." if self.result_rows.empty
                                  else "Aramanızla eşleşen dosya yok.")
