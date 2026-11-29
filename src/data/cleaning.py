"""Ham Kaggle satış verisi için şema doğrulama ve temizleme kuralları.

Akış: Ham Veri -> Şema Doğrulama -> Satır Doğrulama -> Temizleme/Dönüştürme
      -> (geçerli kayıtlar: data/processed, geçersizler: data/quarantine)

Fiyat semantiği (kanıt: docs/DATA_QUALITY_REPORT.md §6): kaynaktaki `price`
alanı SATIR TOPLAMIDIR (adet x birim fiyat). Bu nedenle ciro = Σ price;
`quantity * price` çarpımı YAPILMAZ. Birim fiyat = price / quantity olarak türetilir.
"""
from __future__ import annotations

import re

import pandas as pd

from src.utils.money import tl_text_to_kurus

RAW_COLUMNS = [
    "invoice_no", "customer_id", "gender", "age", "category", "quantity",
    "price", "payment_method", "invoice_date", "shopping_mall",
]

# Kaynak kategori adı -> Türkçe gösterim adı (türetilmiş alan).
CATEGORY_TR = {
    "Books": "Kitap",
    "Clothing": "Giyim",
    "Cosmetics": "Kozmetik",
    "Food & Beverage": "Yiyecek ve İçecek",
    "Shoes": "Ayakkabı",
    "Souvenir": "Hediyelik Eşya",
    "Technology": "Teknoloji",
    "Toys": "Oyuncak",
}

PROCESSED_COLUMNS = [
    "fatura_no", "tarih", "kategori_kaynak", "kategori", "adet",
    "birim_fiyat_kurus", "satir_tutari_kurus", "avm",
]

INVOICE_PATTERN = re.compile(r"^I\d{6}$")
DATE_PATTERN = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
DATE_FORMAT = "%d/%m/%Y"  # Kanıt: 1. parça 31'e kadar, 2. parça hiçbir zaman 12'yi aşmıyor.


class SchemaError(ValueError):
    """Zorunlu sütun eksik olduğunda fırlatılır."""


def validate_schema(df: pd.DataFrame, required=RAW_COLUMNS) -> dict:
    """Eksik zorunlu sütun varsa SchemaError; fazla sütunları raporlar."""
    columns = list(df.columns)
    missing = [c for c in required if c not in columns]
    extra = [c for c in columns if c not in required]
    if missing:
        raise SchemaError(f"Eksik zorunlu sütun(lar): {missing}")
    return {"missing": missing, "extra": extra, "column_count": len(columns)}


def _row_problems(row: dict) -> tuple[list[str], dict]:
    """Tek bir ham satırı doğrular. (hata_listesi, dönüştürülmüş_değerler) döndürür."""
    problems: list[str] = []
    out: dict = {}

    if not INVOICE_PATTERN.match(row["invoice_no"]):
        problems.append("gecersiz_fatura_no")

    category = row["category"]
    if category not in CATEGORY_TR:
        problems.append("bilinmeyen_kategori")

    try:
        quantity = int(row["quantity"])
        if quantity <= 0:
            problems.append("adet_sifir_veya_negatif")
        out["adet"] = quantity
    except ValueError:
        problems.append("adet_sayi_degil")
        quantity = None

    try:
        line_total = tl_text_to_kurus(row["price"])
        if line_total <= 0:
            problems.append("tutar_sifir_veya_negatif")
        out["satir_tutari_kurus"] = line_total
    except ValueError:
        problems.append("tutar_sayi_degil")
        line_total = None

    if quantity and line_total and quantity > 0:
        if line_total % quantity != 0:
            problems.append("tutar_adede_tam_bolunmuyor")
        else:
            out["birim_fiyat_kurus"] = line_total // quantity

    if not DATE_PATTERN.match(row["invoice_date"]):
        problems.append("tarih_bicimi_gecersiz")
    else:
        parsed = pd.to_datetime(row["invoice_date"], format=DATE_FORMAT, errors="coerce")
        if pd.isna(parsed):
            problems.append("tarih_takvimde_yok")
        else:
            out["tarih"] = parsed.date().isoformat()

    if not row["shopping_mall"]:
        problems.append("avm_bos")

    return problems, out


def clean_transactions(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Ham DataFrame'i (tüm sütunlar str) temizler.

    Dönüş: (temiz_df, karantina_df, log). Ham DataFrame değiştirilmez.
    """
    validate_schema(raw)
    df = raw.copy()
    log: dict = {"initial_rows": len(df), "rules": []}

    # Kural 1: baş/son boşlukların kırpılması (değer içeriği değişmez).
    whitespace_cells = 0
    for col in RAW_COLUMNS:
        stripped = df[col].str.strip()
        whitespace_cells += int((stripped != df[col]).sum())
        df[col] = stripped
    log["rules"].append({"rule": "strip_whitespace", "affected_cells": whitespace_cells})

    # Kural 2: tam satır kopyaları (bütün sütunlar aynı) -> karantina.
    exact_dup_mask = df.duplicated(keep="first")
    # Kural 3: fatura_no tekrarı (aynı işlem numarası iki kez) -> karantina.
    invoice_dup_mask = df["invoice_no"].duplicated(keep="first") & ~exact_dup_mask

    clean_rows, quarantine_rows = [], []
    reason_counts: dict[str, int] = {}
    for idx, row in enumerate(df.to_dict("records")):
        problems, converted = _row_problems(row)
        if exact_dup_mask.iat[idx]:
            problems.append("tam_satir_kopyasi")
        if invoice_dup_mask.iat[idx]:
            problems.append("fatura_no_tekrari")
        if problems:
            for p in problems:
                reason_counts[p] = reason_counts.get(p, 0) + 1
            quarantine_rows.append({**row, "karantina_nedeni": "|".join(problems)})
            continue
        clean_rows.append({
            "fatura_no": row["invoice_no"],
            "tarih": converted["tarih"],
            "kategori_kaynak": row["category"],
            "kategori": CATEGORY_TR[row["category"]],
            "adet": converted["adet"],
            "birim_fiyat_kurus": converted["birim_fiyat_kurus"],
            "satir_tutari_kurus": converted["satir_tutari_kurus"],
            "avm": row["shopping_mall"],
        })

    clean = pd.DataFrame(clean_rows, columns=PROCESSED_COLUMNS)
    clean = clean.sort_values(["tarih", "fatura_no"], kind="mergesort").reset_index(drop=True)
    quarantine = pd.DataFrame(quarantine_rows, columns=RAW_COLUMNS + ["karantina_nedeni"])

    # Bilgi amaçlı kontrol: birim fiyat kategori içinde sabit mi? (silme yok)
    unit_price_variants = clean.groupby("kategori_kaynak")["birim_fiyat_kurus"].nunique()
    log["unit_price_variants_per_category"] = {k: int(v) for k, v in unit_price_variants.items()}
    log["quarantine_reasons"] = reason_counts
    log["final_rows"] = len(clean)
    log["quarantined_rows"] = len(quarantine)
    log["dropped_columns"] = ["customer_id", "gender", "age", "payment_method"]
    return clean, quarantine, log
