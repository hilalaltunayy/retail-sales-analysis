"""Kullanıcı raporlarının dışa aktarımı: CSV (A17) ve biçimlendirilmiş Excel (XLSX).

CSV kuralları (Aşama 3'te standartlaştırıldı)
- Dosyada YALNIZ tablo vardır: tek başlık satırı + her satırda aynı sayıda sütun (boş satır, indeks yok).
- UTF-8-SIG (BOM'lu), ayraç ';', ondalık ',' — Türkçe Excel doğrudan sütunlara ayırır ve sayı tanır.
- Para değerleri binlik ayırıcısız, iki ondalıklı yazılır (1572119,12); ayrıca tam sayı kuruş sütunu
  vardır. Tarihler ISO biçimindedir (2023-03-09).
- Rapor adı, oluşturma zamanı, filtreler ve notlar ayrı `rapor_bilgisi.csv` dosyasındadır.
- pandas ile okuma: pd.read_csv(yol, sep=";", decimal=",", encoding="utf-8-sig")

Yazma güvenliği: her dosya önce aynı klasörde geçici dosyaya yazılır, sonra `os.replace` ile yerine
konur. Yazma yarıda kalırsa eski dosya bozulmaz; başarı yalnız dosya gerçekten oluştuktan sonra döner.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Callable

import pandas as pd

from src.analysis.stock import intervention_list
from src.utils.formatting import excel_tl, format_date

USER_CSV_ENCODING = "utf-8-sig"
CSV_DELIMITER = ";"
CONFLICT_MODES = ("error", "overwrite", "copy")


class ExportError(Exception):
    """Dosya yazılamadığında kullanıcıya gösterilecek Türkçe mesaj."""


# ---------------------------------------------------------------- dosya güvenliği
def unique_copy_path(path, now: dt.datetime | None = None) -> Path:
    """Çakışmayan kopya adı: rapor.csv -> rapor_20261127-141530.csv (varsa -2, -3 …)."""
    path = Path(path)
    stamp = (now or dt.datetime.now()).strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
    counter = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{stamp}-{counter}{path.suffix}")
        counter += 1
    return candidate


def resolve_target(path, on_conflict: str = "error") -> Path:
    """Hedef dosya yolunu çakışma kuralına göre belirler (error / overwrite / copy)."""
    if on_conflict not in CONFLICT_MODES:
        raise ValueError(f"Geçersiz çakışma kuralı: {on_conflict}")
    path = Path(path)
    if not path.exists():
        return path
    if on_conflict == "error":
        raise FileExistsError(path)
    return path if on_conflict == "overwrite" else unique_copy_path(path)


def atomic_write(path, writer: Callable[[Path], None]) -> Path:
    """`writer(geçici_yol)` ile yazar, sonra hedefe taşır. Hata olursa geçici dosya silinir."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ExportError(f"Klasör oluşturulamadı: {path.parent} ({exc.strerror or exc})") from exc
    temp = path.with_name(f".{path.stem}.{uuid.uuid4().hex[:8]}.tmp{path.suffix}")
    try:
        writer(temp)
        os.replace(temp, path)
    except PermissionError as exc:
        _remove_quietly(temp)
        raise ExportError(f"'{path.name}' yazılamadı. Dosya Excel gibi bir programda açık olabilir ya da "
                          "klasöre yazma izniniz yok.") from exc
    except OSError as exc:
        _remove_quietly(temp)
        raise ExportError(f"'{path.name}' kaydedilemedi: {exc.strerror or exc}") from exc
    if not path.is_file() or path.stat().st_size == 0:
        raise ExportError(f"'{path.name}' oluşturulamadı.")
    return path


def _remove_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------- rapor tabloları
@dataclass
class Column:
    header: str
    kind: str = "text"     # text | int | money (kuruş int) | pct (oran 0–1) | date (ISO) | num


@dataclass
class ReportTable:
    """Hem CSV hem XLSX yazıcısının kullandığı tek rapor tanımı."""

    key: str
    title: str
    columns: list[Column]
    rows: list[list]
    filters: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    status_column: str | None = None      # XLSX koşullu biçim için


def cell_text(value, kind: str) -> str:
    """CSV hücresi: makinece okunabilir, kayıpsız metin."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    match kind:
        case "money":
            return excel_tl(int(value))
        case "int":
            return str(int(value))
        case "pct":
            return f"{float(value) * 100:.2f}".replace(".", ",")
        case "num":
            return str(value).replace(".", ",")
        case "date":
            return str(value)[:10]
        case _:
            return str(value)


def describe_filters(start=None, end=None, avm: str | None = None, kategori: str | None = None,
                     durum: str | None = None) -> dict[str, str]:
    """Rapor bilgisine yazılacak okunur filtre açıklaması."""
    filters = {}
    if start is not None or end is not None:
        filters["Satış tarihi"] = (f"{format_date(start) if start is not None else 'başlangıç'} – "
                                   f"{format_date(end) if end is not None else 'son'}")
    filters["AVM"] = avm or "Tümü"
    filters["Kategori"] = kategori or "Tümü"
    if durum is not None:
        filters["Stok durumu"] = durum
    return filters


SALES_NOTES = ["Analiz birimi kategoridir; veri setinde ürün kimliği (SKU) yoktur.",
               "Kaynak satış verisinin gerçek ticari kayıt olduğu doğrulanamamıştır."]
STOCK_NOTES = ["Stok değerleri sentetik senaryodur; gerçek işletme stoğu değildir.",
               "Önerilen sipariş adettir; parasal maliyet içermez."]


def general_table(totals: dict[str, int], data_start, data_end, stock_counts: dict[str, int],
                  stock_date: str) -> ReportTable:
    """Genel satış raporu: gösterge, değer, birim, dönem başlangıcı ve bitişi."""
    start, end = pd.Timestamp(data_start).date().isoformat(), pd.Timestamp(data_end).date().isoformat()
    money = lambda k: Decimal(int(k)) / 100  # noqa: E731
    rows = [
        ["Toplam ciro", money(totals["ciro_kurus"]), "TL", start, end],
        ["Satılan adet", totals["adet"], "adet", start, end],
        ["İşlem sayısı", totals["islem"], "işlem", start, end],
        ["Ortalama işlem tutarı", money(totals["ortalama_islem_kurus"]), "TL", start, end],
        ["Müdahale gerektiren stok noktası (sentetik)", stock_counts["Müdahale"], "nokta", stock_date, stock_date],
        ["Kritik stok noktası (sentetik)", stock_counts["Kritik"], "nokta", stock_date, stock_date],
        ["Tükenen stok noktası (sentetik)", stock_counts["Tükendi"], "nokta", stock_date, stock_date],
    ]
    columns = [Column("Gösterge"), Column("Değer", "num"), Column("Birim"), Column("Başlangıç", "date"),
               Column("Bitiş", "date")]
    return ReportTable("genel", "Genel satış raporu", columns, rows)


def summary_table(summary: pd.DataFrame, label: str, key: str) -> ReportTable:
    """Kategori veya AVM özet tablosu (label: 'Kategori' / 'AVM')."""
    columns = [Column(f"{label} kodu"), Column(label), Column("Satılan adet", "int"),
               Column("İşlem sayısı", "int"), Column("Ciro (TL)", "money"), Column("Ciro (kuruş)", "int"),
               Column("Ciro payı (%)", "pct"), Column("Ortalama işlem tutarı (TL)", "money")]
    rows = [[r.kod, r.ad, r.adet, r.islem, r.ciro_kurus, r.ciro_kurus, r.ciro_payi, r.ortalama_islem_kurus]
            for r in summary.itertuples()]
    title = "Kategori bazlı satış raporu" if label == "Kategori" else "AVM bazlı satış raporu"
    return ReportTable(key, title, columns, rows)


STOCK_COLUMNS = [Column("AVM"), Column("Kategori"), Column("Mevcut stok", "int"), Column("Güvenlik stoğu", "int"),
                 Column("Kritik eşik", "int"), Column("Hedef stok", "int"), Column("Durum"),
                 Column("Önerilen sipariş (adet)", "int"), Column("Stok tarihi", "date")]


def stock_table(stock: pd.DataFrame, key: str = "stok", title: str = "Stok durum raporu") -> ReportTable:
    """Stok durum tablosu (AVM + kategori stok noktaları)."""
    rows = [[r.avm_adi, r.kategori_adi, r.mevcut_stok, r.guvenlik_stogu, r.kritik_esik, r.hedef_stok, r.durum,
             r.onerilen_siparis, r.stok_tarihi] for r in stock.itertuples()]
    return ReportTable(key, title, list(STOCK_COLUMNS), rows, status_column="Durum")


def critical_table(stock: pd.DataFrame) -> ReportTable:
    """Kritik + tükenmiş noktalar, öncelik sırasıyla."""
    return stock_table(intervention_list(stock), "kritik", "Kritik stok raporu")


# ---------------------------------------------------------------- CSV
def _write_csv_rows(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with open(path, "w", encoding=USER_CSV_ENCODING, newline="") as handle:
        writer = csv.writer(handle, delimiter=CSV_DELIMITER, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(header)
        writer.writerows(rows)


def write_table_csv(table: ReportTable, path, on_conflict: str = "error") -> Path:
    """Rapor tablosunu yapısal olarak düzgün bir CSV'ye yazar."""
    target = resolve_target(path, on_conflict)
    header = [c.header for c in table.columns]
    rows = []
    for row in table.rows:
        if len(row) != len(header):
            raise ValueError(f"{table.key}: satırda {len(row)} değer var, {len(header)} beklendi")
        rows.append([cell_text(value, column.kind) for value, column in zip(row, table.columns)])
    return atomic_write(target, lambda temp: _write_csv_rows(temp, header, rows))


def write_info_csv(tables: list[ReportTable], files: dict[str, str], path, created_at: dt.datetime,
                   on_conflict: str = "error") -> Path:
    """Rapor bilgisi dosyası: her satır (Rapor; Dosya; Alan; Değer)."""
    rows = []
    for table in tables:
        file_name = files.get(table.key, "")
        rows.append([table.title, file_name, "Oluşturma zamanı", created_at.strftime("%Y-%m-%d %H:%M:%S")])
        rows.extend([table.title, file_name, f"Filtre: {k}", v] for k, v in table.filters.items())
        rows.extend([table.title, file_name, "Not", note] for note in table.notes)
    target = resolve_target(path, on_conflict)
    return atomic_write(target, lambda temp: _write_csv_rows(temp, ["Rapor", "Dosya", "Alan", "Değer"], rows))


def write_report_csv(table: pd.DataFrame, path, title: str = "", filters: dict | None = None,
                     notes: list[str] | None = None, overwrite: bool = False) -> Path:
    """Basit DataFrame → CSV (yalnız tablo). Arayüzdeki tekil dışa aktarmalar için."""
    columns = [Column(str(c), "text") for c in table.columns]
    report = ReportTable("tablo", title, columns, table.astype(object).values.tolist(), filters or {}, notes or [])
    return write_table_csv(report, path, "overwrite" if overwrite else "error")


def read_report_csv(path) -> pd.DataFrame:
    """Uygulamanın ürettiği CSV'yi pandas ile okur (testler ve kullanıcılar için örnek)."""
    return pd.read_csv(path, sep=CSV_DELIMITER, decimal=",", encoding=USER_CSV_ENCODING)
