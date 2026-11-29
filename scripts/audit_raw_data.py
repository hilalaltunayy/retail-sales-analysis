"""Ham veri denetimi (salt okunur). Ham dosyayı DEĞİŞTİRMEZ.

Çalıştırma (proje kökünden):  python scripts/audit_raw_data.py
Çıktı: outputs/reports/raw_audit.json (+ konsol özeti)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.data.cleaning import DATE_FORMAT, RAW_COLUMNS  # noqa: E402
from src.utils.encoding import configure_utf8_stdout, sniff_file_encoding  # noqa: E402
from src.utils.money import tl_text_to_kurus  # noqa: E402

RAW_FILE = ROOT / "data" / "raw" / "customer_shopping_data.csv"
OUT_FILE = ROOT / "outputs" / "reports" / "raw_audit.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(series: pd.Series) -> dict:
    d = series.describe()
    return {k: round(float(v), 4) for k, v in d.items()} | {"median": float(series.median())}


def iqr_outliers(series: pd.Series) -> dict:
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    low, high = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    mask = (series < low) | (series > high)
    return {"q1": float(q1), "q3": float(q3), "low": float(low), "high": float(high),
            "count": int(mask.sum())}


def main() -> dict:
    configure_utf8_stdout()
    report: dict = {"file": str(RAW_FILE.relative_to(ROOT).as_posix()), "sha256": sha256(RAW_FILE)}
    report["encoding"] = sniff_file_encoding(RAW_FILE)

    # Her şey str olarak okunur; pandas'ın sessiz tip tahmini ve NA dönüşümü kapalı.
    raw = pd.read_csv(RAW_FILE, dtype=str, keep_default_na=False, encoding="utf-8")
    report["rows"], report["columns"] = raw.shape
    report["column_names"] = list(raw.columns)
    report["schema_matches_expected"] = list(raw.columns) == RAW_COLUMNS

    # Eksik / boş / whitespace
    report["empty_string_cells"] = {c: int((raw[c] == "").sum()) for c in raw}
    report["whitespace_padded_cells"] = {c: int((raw[c] != raw[c].str.strip()).sum()) for c in raw}
    na_like = {"nan", "NaN", "null", "NULL", "None", "N/A", "NA", "-"}
    report["na_like_tokens"] = {c: int(raw[c].isin(na_like).sum()) for c in raw}

    # Duplicate analizi
    report["duplicates"] = {
        "exact_full_row": int(raw.duplicated().sum()),
        "invoice_no_repeated": int(raw["invoice_no"].duplicated().sum()),
        "customer_id_repeated": int(raw["customer_id"].duplicated().sum()),
        "same_content_without_ids": int(
            raw.drop(columns=["invoice_no", "customer_id"]).duplicated().sum()),
        "same_content_without_ids_and_demographics": int(raw.drop(
            columns=["invoice_no", "customer_id", "gender", "age", "payment_method"]
        ).duplicated().sum()),
    }
    report["id_formats"] = {
        "invoice_no_pattern_I6digits": int(raw["invoice_no"].str.fullmatch(r"I\d{6}").sum()),
        "customer_id_pattern_C6digits": int(raw["customer_id"].str.fullmatch(r"C\d{6}").sum()),
    }

    # Sayısal alanlar
    qty = pd.to_numeric(raw["quantity"], errors="coerce")
    price = pd.to_numeric(raw["price"], errors="coerce")
    age = pd.to_numeric(raw["age"], errors="coerce")
    report["non_numeric"] = {"quantity": int(qty.isna().sum()), "price": int(price.isna().sum()),
                             "age": int(age.isna().sum())}
    report["quantity_non_integer"] = int((qty != qty.round()).sum())
    report["negative_or_zero"] = {"quantity": int((qty <= 0).sum()), "price": int((price <= 0).sum())}
    report["quantity_distribution"] = {str(k): int(v) for k, v in qty.value_counts().sort_index().items()}
    report["stats"] = {"quantity": describe(qty), "price": describe(price), "age": describe(age)}
    report["iqr_outliers_price_overall"] = iqr_outliers(price)
    price_decimals = raw["price"].str.split(".").str[1].fillna("").str.len()
    report["price_max_decimal_places"] = int(price_decimals.max())

    # Kategorik dağılımlar
    for col in ["category", "gender", "payment_method", "shopping_mall"]:
        report[f"distribution_{col}"] = raw[col].value_counts().to_dict()

    # Tarih
    parts = raw["invoice_date"].str.split("/", expand=True)
    report["date_parts_check"] = {
        "pattern_ok": int(raw["invoice_date"].str.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}").sum()),
        "first_part_gt_12": int((parts[0].astype(int) > 12).sum()),
        "second_part_gt_12": int((parts[1].astype(int) > 12).sum()),
        "zero_padded_dd_mm": int(raw["invoice_date"].str.fullmatch(r"\d{2}/\d{2}/\d{4}").sum()),
    }
    dates = pd.to_datetime(raw["invoice_date"], format=DATE_FORMAT, errors="coerce")
    report["dates"] = {
        "invalid": int(dates.isna().sum()),
        "min": str(dates.min().date()), "max": str(dates.max().date()),
        "distinct_days": int(dates.dt.date.nunique()),
        "calendar_days_in_range": int((dates.max() - dates.min()).days + 1),
        "rows_per_year": {str(k): int(v) for k, v in dates.dt.year.value_counts().sort_index().items()},
        "rows_per_month": {str(k): int(v) for k, v in
                           dates.dt.to_period("M").value_counts().sort_index().items()},
    }

    # ---- KRİTİK: price semantiği ----
    kurus = raw["price"].map(tl_text_to_kurus)
    q_int = qty.astype(int)
    divisible = (kurus % q_int == 0)
    unit = (kurus // q_int).where(divisible)
    frame = pd.DataFrame({"category": raw["category"], "q": q_int, "kurus": kurus, "unit": unit})
    per_cat = frame.groupby("category").agg(
        rows=("q", "size"), unit_price_variants=("unit", "nunique"),
        unit_price_kurus=("unit", "first"))
    per_cat_q = frame.groupby(["category", "q"])["kurus"].agg(["nunique", "min", "max"])
    sum_line_total = int(kurus.sum())
    sum_price_times_qty = int((kurus * q_int).sum())
    report["price_semantics"] = {
        "price_divisible_by_quantity_rows": int(divisible.sum()),
        "per_category": {c: {"rows": int(r.rows), "unit_price_variants": int(r.unit_price_variants),
                             "implied_unit_price_kurus": int(r.unit_price_kurus)}
                         for c, r in per_cat.iterrows()},
        "distinct_price_per_category_and_quantity_max": int(per_cat_q["nunique"].max()),
        "price_equals_quantity_x_constant_rows": int(
            (kurus == q_int * frame["category"].map(per_cat["unit_price_kurus"])).sum()),
        "revenue_if_price_is_line_total_kurus": sum_line_total,
        "revenue_if_price_is_unit_price_kurus": sum_price_times_qty,
        "overstatement_ratio_if_misinterpreted": round(sum_price_times_qty / sum_line_total, 4),
        "total_units": int(q_int.sum()),
    }

    # Mantıksal tutarlılık: yaş aralığı, kategori-AVM kapsaması
    report["age_range_ok_18_100"] = int(age.between(18, 100).sum())
    report["category_x_mall_cells_nonzero"] = int(
        (pd.crosstab(raw["category"], raw["shopping_mall"]) > 0).sum().sum())

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    ps = report["price_semantics"]
    print(f"Satır x sütun        : {report['rows']} x {report['columns']}")
    print(f"SHA-256              : {report['sha256']}")
    print(f"Tarih aralığı        : {report['dates']['min']} .. {report['dates']['max']}"
          f" (geçersiz: {report['dates']['invalid']})")
    print(f"Tam kopya / fatura tekrarı: {report['duplicates']['exact_full_row']} / "
          f"{report['duplicates']['invoice_no_repeated']}")
    print(f"price = adet x sabit : {ps['price_equals_quantity_x_constant_rows']} / {report['rows']}")
    print(f"Ciro (price toplam)  : {ps['revenue_if_price_is_line_total_kurus']} kuruş")
    print(f"Ciro (price x adet)  : {ps['revenue_if_price_is_unit_price_kurus']} kuruş "
          f"(x{ps['overstatement_ratio_if_misinterpreted']})")
    print(f"Rapor                : {OUT_FILE.relative_to(ROOT)}")
    return report


if __name__ == "__main__":
    main()
