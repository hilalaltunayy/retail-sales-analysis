"""Dosya kaydetme güvenliği: çakışma seçenekleri, kilitli dosya, izin, geçersiz yol, kısmi başarısızlık."""
import datetime as dt
import hashlib
import os
from pathlib import Path

import pandas as pd
import pytest

from src.reporting import exports
from src.reporting.exports import ExportError, atomic_write, resolve_target, unique_copy_path, write_report_csv
from src.reporting.service import INFO_FILE, REPORTS, export_reports, planned_paths

TABLES = [k for k in REPORTS if k != "grafikler"]


def digest(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}


def test_unique_copy_name_never_collides(tmp_path):
    original = tmp_path / "rapor.csv"
    original.write_text("x", encoding="utf-8")
    moment = dt.datetime(2026, 11, 27, 14, 15, 30)
    first = unique_copy_path(original, moment)
    assert first.name == "rapor_20261127-141530.csv"
    first.write_text("y", encoding="utf-8")
    assert unique_copy_path(original, moment).name == "rapor_20261127-141530-2.csv"


def test_resolve_target_modes(tmp_path):
    path = tmp_path / "a.csv"
    assert resolve_target(path, "error") == path               # dosya yok
    path.write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError):
        resolve_target(path, "error")
    assert resolve_target(path, "overwrite") == path
    assert resolve_target(path, "copy") != path
    with pytest.raises(ValueError):
        resolve_target(path, "sil")


def test_empty_then_full_folder_overwrite_copy_and_cancel(app_data, tmp_path):
    folder = tmp_path / "Rapor Klasörü ğüşİ"                   # Türkçe karakter + boşluk
    first = export_reports(app_data, folder, TABLES, formats=("csv", "xlsx"))
    assert first.ok and len(first.created) == len(TABLES) + 2   # 5 CSV + bilgi + xlsx
    before = digest(folder)
    unrelated = folder / "benim_notum.txt"
    unrelated.write_text("dokunma", encoding="utf-8")
    # İptal = arayüzde export hiç çağrılmaz; "error" kipi de hiçbir dosyayı değiştirmeden durur
    with pytest.raises(FileExistsError):
        export_reports(app_data, folder, TABLES, formats=("csv", "xlsx"))
    assert {k: v for k, v in digest(folder).items() if k in before} == before
    # Yeni kopya: eskiler aynen kalır, yeni adlar çakışmaz
    copies = export_reports(app_data, folder, ["kritik"], formats=("csv",), on_conflict="copy")
    assert all(p.name not in before for p in copies.created)
    assert {k: v for k, v in digest(folder).items() if k in before} == before
    # Üzerine yazma: yalnız seçilen rapor ve bilgi dosyası değişir; ilgisiz dosyalara dokunulmaz
    os.utime(folder / "genel_satis_raporu.csv", (0, 0))
    over = export_reports(app_data, folder, ["kritik"], formats=("csv",), on_conflict="overwrite")
    assert {p.name for p in over.created} == {"kritik_stok_raporu.csv", INFO_FILE}
    assert unrelated.read_text(encoding="utf-8") == "dokunma"
    assert (folder / "genel_satis_raporu.csv").stat().st_mtime == 0


def test_locked_file_reports_failure_and_keeps_old_content(app_data, tmp_path):
    export_reports(app_data, tmp_path, ["genel", "kritik"])
    locked = tmp_path / "kritik_stok_raporu.csv"
    old = locked.read_bytes()
    with open(locked, "rb"):  # Windows'ta açık dosya yerine yazılamaz (Excel'de açık dosya gibi)
        result = export_reports(app_data, tmp_path, ["genel", "kritik"], on_conflict="overwrite")
    if os.name == "nt":
        assert [name for name, _ in result.failed] == ["kritik_stok_raporu.csv"]
        assert "açık olabilir" in result.failed[0][1]
        assert any(p.name == "genel_satis_raporu.csv" for p in result.created)   # kısmi başarı bildirilir
        assert locked.read_bytes() == old
    assert not list(tmp_path.glob(".*.tmp*"))                  # geçici dosya kalmaz


def test_permission_error_is_friendly(tmp_path, monkeypatch):
    def deny(*_args, **_kwargs):
        raise PermissionError(13, "Erişim engellendi")
    monkeypatch.setattr(exports.os, "replace", deny)
    with pytest.raises(ExportError, match="yazma izniniz yok"):
        write_report_csv(pd.DataFrame({"a": [1]}), tmp_path / "x.csv", "T")
    assert not list(tmp_path.iterdir())                         # yarım dosya kalmaz


def test_invalid_path_is_reported(tmp_path):
    with pytest.raises(ExportError):
        write_report_csv(pd.DataFrame({"a": [1]}), tmp_path / 'geçersiz<>|"ad.csv', "T")


def test_writer_failure_leaves_previous_file_intact(tmp_path):
    target = tmp_path / "rapor.csv"
    target.write_text("eski içerik", encoding="utf-8")

    def broken(temp: Path):
        temp.write_text("yarım", encoding="utf-8")
        raise OSError(28, "Diskte yer yok")
    with pytest.raises(ExportError, match="Diskte yer yok"):
        atomic_write(target, broken)
    assert target.read_text(encoding="utf-8") == "eski içerik"
    assert [p.name for p in tmp_path.iterdir()] == ["rapor.csv"]


def test_repeated_generation_in_copy_mode(app_data, tmp_path):
    for _ in range(3):
        result = export_reports(app_data, tmp_path, ["genel"], on_conflict="copy")
        assert result.ok
    names = sorted(p.name for p in tmp_path.glob("genel_satis_raporu*.csv"))
    assert len(names) == 3 and len(set(names)) == 3


def test_planned_paths_cover_all_written_files(app_data, tmp_path):
    selection = list(REPORTS)
    planned = {p.name for p in planned_paths(tmp_path, selection, ("csv", "xlsx"))}
    result = export_reports(app_data, tmp_path, selection, formats=("csv", "xlsx"))
    assert {p.name for p in result.created} == planned
