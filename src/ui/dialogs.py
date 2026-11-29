"""Türkçe düğmeli iletişim kutuları (Yes/No/Cancel yerine anlaşılır seçenekler)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox


def ask_conflict(parent, existing: list[Path]) -> str | None:
    """Mevcut dosyalar için seçim. Dönüş: 'overwrite', 'copy' veya None (iptal). Varsayılan: İptal."""
    names = "\n".join(f"• {p.name}" for p in existing[:8]) + ("\n…" if len(existing) > 8 else "")
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Bu dosyalar zaten var")
    box.setText(f"Seçilen klasörde {len(existing)} rapor dosyası zaten var.")
    box.setInformativeText(f"{names}\n\nYalnız seçtiğiniz raporlarla aynı adı taşıyan dosyalar etkilenir.")
    overwrite = box.addButton("Üzerine yaz", QMessageBox.DestructiveRole)
    copy = box.addButton("Yeni kopya oluştur", QMessageBox.AcceptRole)
    cancel = box.addButton("İptal", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    clicked = box.clickedButton()
    if clicked is overwrite:
        return "overwrite"
    if clicked is copy:
        return "copy"
    return None


def inform(parent, title: str, text: str, detail: str = "", warning: bool = False) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning if warning else QMessageBox.Information)
    box.setWindowTitle(title)
    box.setText(text)
    if detail:
        box.setInformativeText(detail)
    box.addButton("Tamam", QMessageBox.AcceptRole)
    box.exec()
