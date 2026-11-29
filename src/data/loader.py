"""Uygulama verisinin yüklenmesi ve başlangıç doğrulaması (A1–A5).

Dosya yolları proje köküne göre çözülür; uygulama hangi klasörden çalıştırılırsa
çalıştırılsın aynı dosyalar okunur. Veri bir kez belleğe alınır; filtreler diskten
tekrar okuma yapmaz. Doğrulamadan geçmeyen veriyle uygulama AÇILMAZ.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.analysis.stock import enrich_stock
from src.data.model import ModelIntegrityError, validate_model
from src.utils.encoding import find_suspicious_text
from src.utils.money import tl_text_to_kurus

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_FILES = {
    "kategoriler": Path("data/processed/kategoriler.csv"),
    "avmler": Path("data/processed/avmler.csv"),
    "satislar": Path("data/processed/satislar.csv"),
    "stok_durumu": Path("data/synthetic/stok_durumu.csv"),
}

# Sütun sözleşmeleri: docs/DATA_DICTIONARY.md §3 (sıra dahil).
EXPECTED_COLUMNS = {
    "kategoriler": ["kategori_kodu", "ad", "kaynak_ad", "birim_fiyat"],
    "avmler": ["avm_kodu", "ad"],
    "satislar": ["satis_no", "tarih", "avm_kodu", "kategori_kodu", "adet", "birim_fiyat"],
    "stok_durumu": ["avm_kodu", "kategori_kodu", "stok_tarihi", "pencere_toplam_adet",
                    "pencere_satis_gunu", "ort_gunluk_talep", "talep_std", "tedarik_suresi_gun",
                    "guvenlik_stogu", "kritik_esik", "hedef_stok", "mevcut_stok", "senaryo"],
}
INT_COLUMNS = {
    "satislar": ["adet"],
    "stok_durumu": ["pencere_toplam_adet", "pencere_satis_gunu", "tedarik_suresi_gun",
                    "guvenlik_stogu", "kritik_esik", "hedef_stok", "mevcut_stok"],
}
FLOAT_COLUMNS = {"stok_durumu": ["ort_gunluk_talep", "talep_std"]}
TEXT_COLUMNS = {"kategoriler": ["ad", "kaynak_ad"], "avmler": ["ad"]}


class DataLoadError(Exception):
    """Kullanıcıya gösterilecek kısa Türkçe mesaj + teknik ayrıntı."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


@dataclass
class AppData:
    """Bellek içi veri modeli: tüm ekranlar ve konsol aynı nesneyi kullanır."""

    kategoriler: pd.DataFrame
    avmler: pd.DataFrame
    satislar: pd.DataFrame
    stok: pd.DataFrame
    checks: dict
    files: dict
    root: Path
    sales_start: pd.Timestamp = field(init=False)
    sales_end: pd.Timestamp = field(init=False)
    stock_date: str = field(init=False)

    def __post_init__(self):
        self.sales_start = self.satislar["tarih"].min()
        self.sales_end = self.satislar["tarih"].max()
        self.stock_date = str(self.stok["stok_tarihi"].iloc[0])

    @property
    def category_names(self) -> dict[str, str]:
        return dict(zip(self.kategoriler["kategori_kodu"], self.kategoriler["ad"]))

    @property
    def mall_names(self) -> dict[str, str]:
        return dict(zip(self.avmler["avm_kodu"], self.avmler["ad"]))


def check_csv_fields(path: Path, fields: list[str]) -> list[str]:
    """Dosyanın başlık satırını yerleşik csv modülüyle okur ve beklenen alanlarla (sıra dahil) karşılaştırır.

    Öneri §6.2: "csv ile dosya alanları denetlenecek, pandas ile tablo/gruplama". Yalnız ilk satır okunur;
    tablonun tamamını pandas okur.
    """
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle), None)
    except UnicodeDecodeError as exc:
        raise DataLoadError(f"{path.name} UTF-8 olarak okunamadı (kodlama hatası).", str(exc)) from exc
    if not header:
        raise DataLoadError(f"{path.name} boş.")
    if header != fields:
        missing = [c for c in fields if c not in header]
        raise DataLoadError(f"{path.name} sütunları beklenenden farklı.",
                            f"Eksik: {missing}; bulunan: {header}")
    return header


def _read_csv(name: str, root: Path) -> pd.DataFrame:
    path = root / DATA_FILES[name]
    if not path.is_file():
        raise DataLoadError(f"Veri dosyası bulunamadı: {DATA_FILES[name].as_posix()}",
                            "Önce 'python scripts/build_processed_data.py' ve "
                            "'python scripts/build_model_data.py' komutlarını çalıştırın.")
    check_csv_fields(path, EXPECTED_COLUMNS[name])
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise DataLoadError(f"{path.name} UTF-8 olarak okunamadı (kodlama hatası).", str(exc)) from exc
    except pd.errors.EmptyDataError as exc:
        raise DataLoadError(f"{path.name} boş.", str(exc)) from exc
    except pd.errors.ParserError as exc:
        raise DataLoadError(f"{path.name} geçerli bir CSV değil.", str(exc)) from exc
    if df.empty:
        raise DataLoadError(f"{path.name} hiç kayıt içermiyor.")
    return df


def _to_int(df: pd.DataFrame, columns: list[str], file_name: str) -> None:
    for col in columns:
        numbers = pd.to_numeric(df[col], errors="coerce")
        bad = numbers.isna() | (numbers != numbers.round())
        if bad.any():
            row = int(bad.idxmax()) + 2  # başlık satırı + 1 tabanlı
            raise DataLoadError(f"{file_name}: '{col}' sütununda tam sayı olmayan değer var (satır {row}).",
                                f"{int(bad.sum())} hatalı hücre")
        df[col] = numbers.astype("int64")


def _to_float(df: pd.DataFrame, columns: list[str], file_name: str) -> None:
    for col in columns:
        numbers = pd.to_numeric(df[col], errors="coerce")
        if numbers.isna().any():
            raise DataLoadError(f"{file_name}: '{col}' sütununda sayı olmayan değer var.")
        df[col] = numbers


def _check_text(df: pd.DataFrame, columns: list[str], file_name: str) -> None:
    for col in columns:
        for value in df[col]:
            if not value.strip():
                raise DataLoadError(f"{file_name}: '{col}' sütununda boş değer var.")
            if find_suspicious_text(value):
                raise DataLoadError(f"{file_name}: '{col}' sütununda bozuk karakter (mojibake) var.",
                                    repr(value))


def _parse_prices(series: pd.Series, file_name: str) -> pd.Series:
    """TL metnini kuruşa çevirir; yalnız benzersiz değerler ayrıştırılır (hızlı)."""
    try:
        lookup = {text: tl_text_to_kurus(text) for text in series.unique()}
    except ValueError as exc:
        raise DataLoadError(f"{file_name}: 'birim_fiyat' sütununda geçersiz tutar var.", str(exc)) from exc
    kurus = series.map(lookup).astype("int64")
    if (kurus <= 0).any():
        raise DataLoadError(f"{file_name}: sıfır veya negatif birim fiyat var.")
    return kurus


def load_app_data(root: Path | None = None) -> AppData:
    """Dört veri dosyasını okur, tipleri ve bütünlüğü doğrular, analiz için hazır AppData döndürür."""
    root = Path(root) if root else PROJECT_ROOT
    raw = {name: _read_csv(name, root) for name in DATA_FILES}

    for name, columns in INT_COLUMNS.items():
        _to_int(raw[name], columns, DATA_FILES[name].name)
    for name, columns in FLOAT_COLUMNS.items():
        _to_float(raw[name], columns, DATA_FILES[name].name)
    for name, columns in TEXT_COLUMNS.items():
        _check_text(raw[name], columns, DATA_FILES[name].name)

    sales_dates = pd.to_datetime(raw["satislar"]["tarih"], format="%Y-%m-%d", errors="coerce")
    if sales_dates.isna().any():
        raise DataLoadError("satislar.csv: geçersiz tarih var (beklenen biçim YYYY-AA-GG).")
    if (raw["satislar"]["adet"] <= 0).any():
        raise DataLoadError("satislar.csv: sıfır veya negatif adet var.")
    if raw["stok_durumu"]["stok_tarihi"].nunique() != 1:
        raise DataLoadError("stok_durumu.csv: tüm stok satırları aynı referans tarihine sahip olmalı.")

    try:  # PK, FK, birleşik anahtar, join cardinality, toplam tutarlılığı
        checks = validate_model(raw["kategoriler"], raw["avmler"], raw["satislar"], raw["stok_durumu"])
    except ModelIntegrityError as exc:
        raise DataLoadError("Veri bütünlüğü kontrolü başarısız.", str(exc)) from exc

    category_names = dict(zip(raw["kategoriler"]["kategori_kodu"], raw["kategoriler"]["ad"]))
    mall_names = dict(zip(raw["avmler"]["avm_kodu"], raw["avmler"]["ad"]))

    sales = raw["satislar"]
    sales["tarih"] = sales_dates
    sales["birim_fiyat_kurus"] = _parse_prices(sales["birim_fiyat"], "satislar.csv")
    sales["satir_tutari_kurus"] = sales["adet"] * sales["birim_fiyat_kurus"]
    sales["kategori_adi"] = sales["kategori_kodu"].map(category_names)
    sales["avm_adi"] = sales["avm_kodu"].map(mall_names)
    sales["kombo"] = sales["avm_kodu"] + "|" + sales["kategori_kodu"]
    # Görüntü sırası bir kez belirlenir (yeniden eskiye, aynı günde satış no'ya göre); filtreler
    # sırayı korur, böylece her filtre değişiminde 99.457 satır yeniden sıralanmaz.
    invoice_no = pd.to_numeric(sales["satis_no"].str[1:], errors="coerce").fillna(0).to_numpy()
    order = np.lexsort((invoice_no, -sales["tarih"].to_numpy().astype("int64")))
    sales = sales.iloc[order].reset_index(drop=True)

    stock = enrich_stock(raw["stok_durumu"])
    stock["kategori_adi"] = stock["kategori_kodu"].map(category_names)
    stock["avm_adi"] = stock["avm_kodu"].map(mall_names)

    files = {}
    for name, rel in DATA_FILES.items():
        path = root / rel
        files[name] = {"yol": rel.as_posix(), "satir": len(raw[name]),
                       "boyut_bayt": path.stat().st_size}
    return AppData(kategoriler=raw["kategoriler"], avmler=raw["avmler"], satislar=sales,
                   stok=stock, checks=checks, files=files, root=root)


def source_metadata(root: Path | None = None) -> dict:
    """Veri Kaynakları ekranı için kaynak metadata'sı ve ham dosya hash kontrolü.

    Değerler kaydedilmiş dosyalardan (Kaggle metadata, pipeline log'ları) okunur; bulunamayan
    bilgi None döner ve ekranda "bulunamadı" olarak gösterilir.
    """
    root = Path(root) if root else PROJECT_ROOT
    info: dict = {"kaggle": None, "raw_sha256": None, "expected_sha256": None, "audit": None,
                  "cleaning": None, "model": None, "log_dates": {}}
    meta_path = root / "data/raw/kaggle_metadata.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        version = (meta.get("versions") or [{}])[0]
        info["kaggle"] = {"baslik": meta.get("title"), "yayinci": meta.get("ownerName"),
                          "ref": meta.get("ref"), "lisans": meta.get("licenseName"),
                          "surum": meta.get("currentVersionNumber"),
                          "surum_tarihi": (version.get("creationDate") or "")[:10]}
    raw_path = root / "data/raw/customer_shopping_data.csv"
    if raw_path.is_file():
        info["raw_sha256"] = hashlib.sha256(raw_path.read_bytes()).hexdigest()
    for key, rel in [("audit", "outputs/reports/raw_audit.json"),
                     ("cleaning", "outputs/reports/cleaning_log.json"),
                     ("model", "outputs/reports/model_integrity.json")]:
        path = root / rel
        if path.is_file():
            info[key] = json.loads(path.read_text(encoding="utf-8"))
            info["log_dates"][key] = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
    if info["cleaning"]:
        info["expected_sha256"] = info["cleaning"].get("raw_sha256")
    return info
