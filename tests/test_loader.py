"""Veri yükleme: çalışma dizininden bağımsızlık ve hatalı dosyaların reddedilmesi."""
import shutil
from pathlib import Path

import pytest

from src.data.loader import DATA_FILES, PROJECT_ROOT, DataLoadError, load_app_data, source_metadata


@pytest.fixture
def data_copy(tmp_path):
    """Gerçek model dosyalarının geçici kopyası (Türkçe karakterli klasör adıyla)."""
    root = tmp_path / "Proje Klasörü Çğışİöü"
    for rel in DATA_FILES.values():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PROJECT_ROOT / rel, target)
    return root


def _rewrite(path: Path, old: str, new: str, count: int = 1) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, count), encoding="utf-8", newline="")


def test_load_is_independent_of_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = load_app_data()
    assert len(data.satislar) == 99_457 and len(data.stok) == 80
    assert data.sales_start.date().isoformat() == "2021-01-01"
    assert data.sales_end.date().isoformat() == "2023-03-08"
    assert data.stock_date == "2023-03-09"
    assert data.checks["join_satir_sayisi"] == [99_457, 99_457]


def test_load_from_path_with_turkish_characters(data_copy):
    data = load_app_data(data_copy)
    assert len(data.kategoriler) == 8 and "Yiyecek ve İçecek" in set(data.kategoriler["ad"])


def test_missing_file(data_copy):
    (data_copy / DATA_FILES["avmler"]).unlink()
    with pytest.raises(DataLoadError, match="bulunamadı"):
        load_app_data(data_copy)


def test_missing_column(data_copy):
    _rewrite(data_copy / DATA_FILES["kategoriler"], "kategori_kodu,ad,kaynak_ad,birim_fiyat",
             "kategori_kodu,ad,kaynak_ad")
    with pytest.raises(DataLoadError, match="sütun"):
        load_app_data(data_copy)


def test_invalid_number(data_copy):
    _rewrite(data_copy / DATA_FILES["stok_durumu"], ",12,16,12,esik_esit", ",12,16,on iki,esik_esit")
    with pytest.raises(DataLoadError, match="tam sayı"):
        load_app_data(data_copy)


def test_negative_quantity(data_copy):
    _rewrite(data_copy / DATA_FILES["satislar"], "I100473,2021-01-01,AVM06,KTP,5,",
             "I100473,2021-01-01,AVM06,KTP,-5,")
    with pytest.raises(DataLoadError, match="negatif adet"):
        load_app_data(data_copy)


def test_invalid_date(data_copy):
    _rewrite(data_copy / DATA_FILES["satislar"], "I100473,2021-01-01,", "I100473,2021-02-30,")
    with pytest.raises(DataLoadError, match="geçersiz tarih"):
        load_app_data(data_copy)


def test_encoding_error(data_copy):
    path = data_copy / DATA_FILES["kategoriler"]
    text = path.read_text(encoding="utf-8")
    path.write_bytes(text.encode("cp1254"))  # Türkçe harfler UTF-8 değil
    with pytest.raises(DataLoadError, match="UTF-8"):
        load_app_data(data_copy)


def test_mojibake_is_rejected(data_copy):
    _rewrite(data_copy / DATA_FILES["kategoriler"], "Ayakkabı", "AyakkabÄ±")
    with pytest.raises(DataLoadError, match="mojibake"):
        load_app_data(data_copy)


def test_foreign_key_violation(data_copy):
    _rewrite(data_copy / DATA_FILES["satislar"], "I100473,2021-01-01,AVM06,KTP", "I100473,2021-01-01,AVM99,KTP")
    with pytest.raises(DataLoadError, match="bütünlüğü"):
        load_app_data(data_copy)


def test_duplicate_stock_key(data_copy):
    path = data_copy / DATA_FILES["stok_durumu"]
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="bütünlüğü"):
        load_app_data(data_copy)


def test_empty_file(data_copy):
    (data_copy / DATA_FILES["avmler"]).write_text("", encoding="utf-8")
    with pytest.raises(DataLoadError, match="boş"):
        load_app_data(data_copy)


def test_source_metadata_matches_pipeline_hash():
    meta = source_metadata()
    assert meta["kaggle"]["lisans"] == "CC0: Public Domain"
    assert meta["raw_sha256"] == "f14b3afbbac8cf1d373e15c8848a9558a3ea8dffd06c02664d7cd47285edbafd"
    assert meta["raw_sha256"] == meta["expected_sha256"]
