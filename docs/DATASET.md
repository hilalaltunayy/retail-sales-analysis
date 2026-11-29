# Dataset and Data Setup

The repository already contains everything the application needs (`data/`). This page documents where the
data comes from, how the processed and synthetic files were derived, and how to rebuild them from scratch.
Detailed Turkish-language notes: [DATA_SOURCE.md](DATA_SOURCE.md), [DATA_QUALITY_REPORT.md](DATA_QUALITY_REPORT.md),
[DATA_DICTIONARY.md](DATA_DICTIONARY.md), [SYNTHETIC_DATA_METHODOLOGY.md](SYNTHETIC_DATA_METHODOLOGY.md).

## Source

| Property | Value |
|---|---|
| Name | Customer Shopping Dataset – Retail Sales Data (v2, "Data Update 2023/03/09") |
| Publisher | Mehmet Tahir Aslan, Kaggle |
| Link | https://www.kaggle.com/datasets/mehmettahiraslan/customer-shopping-dataset |
| License | **CC0: Public Domain** (redistribution and modification permitted) — recorded in `data/raw/kaggle_metadata.json` |
| File | `data/raw/customer_shopping_data.csv` — 7,541,854 bytes |
| SHA-256 | `f14b3afbbac8cf1d373e15c8848a9558a3ea8dffd06c02664d7cd47285edbafd` (checked in CI) |
| Size | 99,457 rows × 10 columns |
| Period | 2021-01-01 – 2023-03-08 (797 days, at least one record every day) |
| Scope | 10 shopping malls in Istanbul, 8 product categories (no product IDs) |
| Currency | Turkish lira (TRY), as stated by the publisher; it cannot be verified from the data itself |

Raw columns: `invoice_no`, `customer_id`, `gender`, `age`, `category`, `quantity`, `price`, `payment_method`,
`invoice_date` (D/M/YYYY), `shopping_mall`. The demographic and payment columns are not used by the application
and are not carried into the processed layer.

**Reliability note.** The publisher does not describe how the data was collected. Unit prices are constant for
26 months, quantities 1–5 are almost uniformly distributed and every `customer_id` is unique. The data is therefore
treated as *realistic sample data*, not as verified business records.

## Revenue semantics

The source description calls `price` a unit price, but the data contradicts that: for all 99,457 rows,
`price` equals `quantity × category unit price` exactly. `price` is therefore the **line total**.

| Interpretation | Total revenue |
|---|---|
| `price` = line total → Σ price (used) | **68,551,365.91 TRY** |
| `price` = unit price → Σ price × quantity (rejected) | 251,505,794.25 TRY (3.67× inflated) |

Amounts are parsed with `Decimal` and stored as integer *kuruş* (1/100 TRY), so totals have no floating-point
rounding error. TRY formatting happens only at display time (`src/utils/money.py`).

## Cleaning and validation rules

Implemented in `src/data/cleaning.py` (`clean_transactions`) and run by `scripts/build_processed_data.py`:

| Rule | Result on this dataset |
|---|---|
| Missing values, blank cells, NA-like strings | 0 |
| Exact duplicate rows → quarantine | 0 |
| Duplicate `invoice_no` → quarantine | 0 |
| Row validation: invoice format, known category, integer quantity > 0, amount > 0 with kuruş precision, amount divisible by quantity, valid calendar date, mall present → violations quarantined | 0 |
| IQR outliers on `price` (5,024 rows, high-value Technology/Shoes sales) | reported by `scripts/audit_raw_data.py`, **not removed** (valid values) |

Rejected rows would be written to `data/quarantine/karantina_kayitlari.csv` (currently header only).
The raw file is never modified; two consecutive pipeline runs produce byte-identical output.

## Data layers

| Layer | Files | Origin |
|---|---|---|
| Raw | `data/raw/customer_shopping_data.csv` | Kaggle, unchanged |
| Processed | `data/processed/kategoriler.csv` (8), `avmler.csv` (10), `satislar.csv` (99,457), `satis_islemleri.csv` | Derived from raw by the pipeline |
| Synthetic | `data/synthetic/stok_durumu.csv` (80 = 10 malls × 8 categories) | **Synthetic** stock scenario, seed 42 |

The dataset has no stock information. Stock levels for 09.03.2023 are generated from the last 90 days of demand
with a documented safety-stock model (`src/data/synthetic_stock.py`). They are representative values for
demonstrating the reorder logic, **not real inventory**.

## Rebuilding the data

```powershell
curl.exe -L -o data/raw/customer-shopping-dataset_v2.zip https://www.kaggle.com/api/v1/datasets/download/mehmettahiraslan/customer-shopping-dataset
```

Extract `customer_shopping_data.csv` into `data/raw/` and compare its SHA-256 with the value above, then run:

```powershell
.venv\Scripts\python scripts/audit_raw_data.py
.venv\Scripts\python scripts/build_processed_data.py
.venv\Scripts\python scripts/build_model_data.py
```

The scripts write audit and integrity logs to `outputs/reports/` (`raw_audit.json`, `cleaning_log.json`,
`model_integrity.json`). The Data Sources screen of the application reads these logs.
