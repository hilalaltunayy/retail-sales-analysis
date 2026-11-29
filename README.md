# Retail Sales Analysis & Critical Stock Reporting

A Python desktop application that turns 99,457 retail transactions from 10 Istanbul shopping malls into
revenue analytics, stock-risk classification and reorder recommendations — with a validated data pipeline,
exact money arithmetic and 226 automated tests.

[![CI](https://github.com/hilalaltunayy/retail-sales-analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/hilalaltunayy/retail-sales-analysis/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.14-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/GUI-PySide6%20%28Qt%206%29-41CD52?logo=qt&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.3-150458?logo=pandas&logoColor=white)
![Matplotlib](https://img.shields.io/badge/Matplotlib-3.10-11557C)
![Tests](https://img.shields.io/badge/tests-226%20passing-2E7D32)
![Dataset](https://img.shields.io/badge/dataset-CC0-lightgrey)

![Overview screen of the application](docs/screenshots/overview.png)

> The user interface, generated reports and data column names are in Turkish (e.g. `kategori_kodu`, `mevcut_stok`);
> function names and this documentation are in English.

## Overview

The application answers three operational questions for a multi-store retailer:

1. **How is revenue developing?** Totals, monthly/yearly trends, category and mall breakdowns for any date range.
2. **Which stock points need action?** Every mall × category combination is classified as *Out of stock*,
   *Critical* or *Normal* against a statistically derived reorder point.
3. **How much should be ordered?** Reorder quantities that bring each critical point back to its target level.

All business logic lives in plain Python modules under `src/` and is shared by two front ends: a
**PySide6 desktop application** and a **console menu**. Both produce identical numbers, which the test
suite checks against an independent recalculation from the raw CSV.

## Key Features

- **Sales analytics** — revenue, units, transactions and average ticket; breakdowns by category and mall with
  revenue share; top/bottom ranking; monthly and yearly period summaries with partial-period detection.
- **Stock decision support** — safety stock, reorder point and target stock per mall and category; status
  classification and reorder quantities; prioritised intervention list.
- **Validated data pipeline** — raw-data audit, rule-based cleaning with a quarantine file, relational CSV model
  with primary/foreign-key, composite-key and join-cardinality checks; the application refuses to start on
  invalid data.
- **Exact money handling** — amounts parsed with `Decimal` and stored as integer kuruş; no floating-point totals.
- **Interactive charts** — Matplotlib charts embedded in Qt with hover tooltips (period, revenue, change vs.
  previous period) rendered with blitting; exported PNGs never contain hover artefacts. An optional cat mascot
  on the trend chart reacts to the best and worst months and can be switched off.
- **Turkish-aware search** — one search box per screen; case- and diacritic-insensitive (`tukendi` finds
  `Tükendi`, `İSTİNYE` finds `Istinye Park`), multi-word AND matching on cell values.
- **Reporting** — CSV (UTF-8 with BOM, `;` separator, Excel-ready), formatted Excel workbooks and PNG charts;
  overwrite / new copy / cancel on name clashes; atomic writes so a locked file is never corrupted.
- **Console mode** — the same analyses and report export from a text menu.

## Application Gallery

All images are captured from the running application by
[`scripts/capture_screenshots.py`](scripts/capture_screenshots.py) on a 1920×1080 screen (window 1920×1032).

| | |
|---|---|
| ![Sales analysis](docs/screenshots/sales-analysis.png) <br> **Sales analysis** — date range, metric and period selectors; KPIs, monthly trend and breakdowns follow the same filter. | ![Search filter](docs/screenshots/sales-search-filter.png) <br> **Search as a filter** — `forum giyim` narrows the whole screen to one mall and one category (5,239 units, 1,572,119.12 TRY). |
| ![Stock status](docs/screenshots/stock-status.png) <br> **Stock status** — 80 mall × category points with safety stock, reorder point, target and a fill gauge. | ![Critical stock](docs/screenshots/critical-stock.png) <br> **Critical stock** — 32 points needing action, out-of-stock first, with reorder quantities and export. |
| ![Data sources](docs/screenshots/data-sources.png) <br> **Data sources** — provenance, licence, checksums and the result of every integrity check. | ![Reports](docs/screenshots/reports.png) <br> **Reports** — choose tables, format (CSV / Excel / both), date range and mall/category scope. |

| | |
|---|---|
| ![Trend chart tooltip](docs/screenshots/trend-chart-tooltip.png) <br> **Trend hover** — month, revenue, units, transactions and change vs. the previous month; the optional mascot reacts to the best and worst complete months. | ![Category chart tooltip](docs/screenshots/category-chart-tooltip.png) <br> **Category hover** — exact revenue and share (Clothing: 31,075,684.64 TRY, 45.3 %). |

## System Architecture

Layers depend in one direction only. The user interfaces contain no business rules; they call the same functions.
Shared helpers in `src/utils` (money in kuruş, Turkish formatting, encoding, search) are used by every layer.

```mermaid
flowchart LR
    CSV["CSV files<br/>data/"] --> DATA["Data access<br/>src/data<br/>load + validate"]
    DATA --> AN["Analysis<br/>src/analysis<br/>pure functions"]
    AN --> REP["Reporting<br/>src/reporting<br/>CSV · Excel · PNG"]
    AN --> UI["Desktop app · src/ui<br/>Console · src/cli.py"]
    REP --> UI
```

Arrows show how data flows; imports point the opposite way (the interfaces call reporting, analysis and data
access, never the reverse).

| Layer | Modules | Responsibility |
|---|---|---|
| Presentation | `src/ui` (PySide6, 6 screens), `src/cli.py` | Input, display; no business rules |
| Reporting | `service.py`, `exports.py`, `excel.py`, `charts.py` | Report tables, CSV / Excel / PNG export, atomic writes |
| Analysis | `sales.py`, `stock.py` | Pure functions: filters, totals, summaries, ranking, stock status, reorder quantity |
| Data access | `loader.py`, `model.py` | Loading, validation, key and cardinality checks → `AppData` |

## Data Processing Pipeline

```mermaid
flowchart LR
    RAW["Raw CSV<br/>99,457 × 10<br/>SHA-256 checked"] --> AUD["Audit<br/>audit_raw_data.py"]
    AUD --> CLN["Clean & validate<br/>clean_transactions<br/>quarantine: 0 rows"]
    CLN --> TRN["Transform<br/>ISO dates · Decimal → kuruş<br/>unit price = line total / qty"]
    TRN --> MDL["Relational model<br/>categories · malls · sales"]
    MDL --> SYN["Synthetic stock<br/>80 points · seed 42"]
    SYN --> VAL["Integrity checks<br/>PK / FK · m:1 joins · totals"]
    VAL --> APP["Application<br/>re-validates on every start"]
```

`scripts/build_processed_data.py` runs the audit-to-transform steps, `scripts/build_model_data.py` builds the model
and the synthetic stock. On start-up `load_app_data` checks the CSV headers with the standard `csv` module, reads
the tables with pandas, validates types, text encoding and keys, and stops with a clear message if anything fails.

## Dataset

| | |
|---|---|
| Source | [Customer Shopping Dataset – Retail Sales Data](https://www.kaggle.com/datasets/mehmettahiraslan/customer-shopping-dataset) (Kaggle, Mehmet Tahir Aslan, v2) |
| License | CC0: Public Domain |
| Size / period | 99,457 transactions, 2021-01-01 – 2023-03-08, 10 malls, 8 categories |
| Currency | Turkish lira (TRY), as stated by the publisher |
| Used columns | `invoice_no`, `invoice_date`, `shopping_mall`, `category`, `quantity`, `price` |

**Revenue semantics.** The publisher describes `price` as a unit price, but in all 99,457 rows it equals
`quantity × category unit price`: it is the **line total**. Revenue is therefore Σ `price` = **68,551,365.91 TRY**;
multiplying by quantity again would inflate it 3.67× (251,505,794.25 TRY).

**What is real and what is not.** Sales come from the public dataset, whose collection method is undocumented
(prices are constant for 26 months, every customer ID is unique), so it is treated as realistic sample data.
The dataset contains no products or stock: analysis is done at category level, and stock levels are an
explicitly **synthetic** scenario dated 09.03.2023. Details, cleaning rules and rebuild steps:
[docs/DATASET.md](docs/DATASET.md).

## Analytical Methodology

| Step | Method |
|---|---|
| Revenue | Σ line totals in integer kuruş; average ticket rounded half-up with integer arithmetic |
| Breakdowns | `groupby` by category or mall; zero rows added for codes without sales; revenue and unit shares |
| Periods | Monthly/yearly summaries; months not fully inside the selected range are flagged as partial and excluded from best/worst comparisons |
| Demand | Daily demand over the last 90 days (days without sales count as 0): mean *d* and sample standard deviation *σ* |
| Safety stock | SS = ⌈ z · σ · √L ⌉ with z = 1.65 (~95 % service level) and lead time L of 3–14 days by category (assumption) |
| Reorder point | ROP = ⌈ d · L ⌉ + SS |
| Target stock | S = ⌈ d · (L + R) ⌉ + SS with review period R = 7 days |
| Classification | stock = 0 → Out of stock; stock ≤ ROP → Critical; otherwise Normal |
| Reorder quantity | S − current stock for Out-of-stock and Critical points, else 0 |

Current results: Normal 48 · Critical 24 · Out of stock 8 · total recommended order 1,392 units.

## Technology Stack

| Purpose | Technology |
|---|---|
| Language | Python 3 (developed on 3.14; CI on 3.11 and 3.14) |
| Desktop GUI | PySide6-Essentials 6.12 (Qt Widgets) |
| Data processing | pandas 2.3, NumPy 2.3, `decimal`, standard `csv` module |
| Visualisation | Matplotlib 3.10 embedded in Qt |
| Excel export | openpyxl 3.1 |
| Testing & quality | pytest 8.4, Qt `QtTest` (headless), Ruff (PEP 8, naming, bug-prone patterns) |
| CI | GitHub Actions on Windows |

No database, web service or machine-learning model is used.

## Project Structure

```
├── gui.py, cli.py              Entry points (desktop app, console menu)
├── kurulum.bat                 Windows setup: creates .venv and installs requirements
├── baslat_gui.bat / baslat_cli.bat   Windows launchers
├── src/
│   ├── data/                   loader (validation, AppData), cleaning, relational model, synthetic stock
│   ├── analysis/               sales.py, stock.py — pure analysis functions
│   ├── reporting/              report service, CSV / Excel export, Matplotlib charts, tooltip content
│   ├── ui/                     PySide6 application: main window, 6 pages, widgets, interactive charts
│   ├── utils/                  money (kuruş), Turkish formatting, encoding, Turkish search
│   └── cli.py                  console menu
├── scripts/                    data pipeline, screenshot capture, performance measurement
├── tests/                      226 automated tests (pytest)
├── data/
│   ├── raw/                    original Kaggle CSV + metadata (read-only)
│   ├── processed/              cleaned and normalised tables
│   ├── synthetic/              synthetic stock scenario
│   └── quarantine/             rejected rows (currently none)
├── outputs/reports/            pipeline audit and integrity logs read by the Data Sources screen
└── docs/                       dataset, data dictionary, quality report, algorithms, screenshots
```

## Installation

Requirements: Windows 10/11 and Python 3.11 or newer
([python.org](https://www.python.org/downloads/), with the `py` launcher). Dependencies are installed into a local
`.venv`; the global Python installation is not modified.

**Option 1 — double-click `kurulum.bat`.** It creates `.venv` and installs `requirements.txt`; running it again
skips the installation if everything is present (`kurulum.bat /yenile` forces a reinstall).

**Option 2 — manually:**

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

The project folder may contain spaces and Turkish characters. No internet connection is needed after installation.

## Running the Application

| What | Double-click | Command (project folder) |
|---|---|---|
| Desktop application | `baslat_gui.bat` | `.venv\Scripts\python gui.py` |
| Console menu | `baslat_cli.bat` | `.venv\Scripts\python cli.py` |

The application finds its data relative to its own location, so it can be started from any working directory.
Errors are logged to `logs/app.log`.

## Usage Guide

| Screen | What you can do |
|---|---|
| Genel Bakış (Overview) | KPIs, monthly revenue, stock status donut, category revenue, intervention list |
| Satış Analizi (Sales) | Choose a date range, metric and period; search malls/categories; hover the trend chart |
| Stok Durumu (Stock) | Browse all 80 stock points with their thresholds |
| Kritik Stoklar (Critical) | Filter by *All / Critical / Out of stock*, export the list to CSV |
| Veri Kaynakları (Sources) | Dataset provenance, checksums, validation results |
| Raporlar (Reports) | Select tables and charts, CSV / Excel / both, scope and output folder |

`Ctrl+1` … `Ctrl+6` switch between screens; `Esc` clears the search box. The label next to each search box says
whether the search filters the whole screen or only the table. A weekly view is simply a seven-day date range.

The console menu offers: 1 overall summary · 2 by category · 3 by mall · 4 critical stock · 5 create report and
chart files · 6 change the date range · 0 exit.

## Testing and Validation

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

The suite contains **226 tests** (156 test functions, some parametrised):

| Group | Covers |
|---|---|
| Unit | cleaning rules, price semantics, money arithmetic, synthetic stock formulas, sales and stock analysis, Turkish search, chart insights, encoding |
| Integration | loader error handling (11 kinds of invalid files), relational model checks, CSV/Excel export, safe file writing, console menu |
| Independent reference | totals recomputed from the raw CSV with only `csv` + `Decimal` and compared with the application, console, CSV and Excel outputs |
| Scenario & edge cases | hand-checked examples (2 × 50 + 3 × 20 = 160 TRY), stock equal to the reorder point, unknown keys, negative quantities, missing columns, a single sale, empty periods |
| GUI | headless smoke tests of all six screens and a 23-step end-to-end user flow (Qt `offscreen` platform) |

Regression values asserted by the tests: 99,457 transactions · 298,712 units · 68,551,365.91 TRY ·
Normal 48 / Critical 24 / Out of stock 8 · reorder total 1,392.

Without PySide6 installed, the three GUI test modules are skipped and the remaining tests still run.

## Data Integrity and Error Handling

- The raw file is never modified; its SHA-256 is recorded and checked in CI.
- On start-up the application validates file presence, header contract (column names and order), UTF-8 decoding,
  numeric types, empty or mojibake text, dates, positive quantities, a single stock reference date, primary and
  foreign keys, the mall × category composite key and join cardinality. Any failure produces a Turkish message
  and the application does not open on invalid data.
- `errors="ignore"` is never used: undecodable text is an error, not something to hide.
- User-facing CSV files are written as UTF-8 with BOM and `;` separators so Excel shows Turkish characters and
  decimals correctly; metadata goes to a separate `rapor_bilgisi.csv` so data files stay purely tabular.
- Report files are written to a temporary file and moved into place in one step; if a target is locked
  (e.g. open in Excel) the old file is kept and the failure is reported per file.

## Limitations

- **Category level only** — the dataset has no product identifiers, so "best-selling products" become
  best-selling categories; no product names are invented.
- **Synthetic stock** — stock levels, lead times and service level are assumptions for demonstrating the
  reorder logic, not real inventory.
- **Data authenticity** — the source data shows signs of being simulated and is not presented as real business data.
- **Windows-first** — setup scripts and CI target Windows; other platforms were not tested.
- **Turkish UI** — screens and reports are Turkish only.

## Future Improvements

- Product-level analysis with a dataset that includes product IDs and stock movements.
- Persistent storage (e.g. SQLite) for stock transactions instead of a single snapshot.
- Supplier-based lead times and demand forecasting.
- English localisation of the interface.

## Credits and License

- Author and maintainer: [Hilal Yeşim Altunay](https://github.com/hilalaltunayy).
- Developed with substantial AI assistance (Anthropic Claude Code) — see [docs/AI_ASSISTANCE.md](docs/AI_ASSISTANCE.md).
- Dataset: Aslan, M. T. (2023). *Customer Shopping Dataset – Retail Sales Data* (v2), Kaggle, CC0: Public Domain.
- Libraries: pandas, NumPy, Matplotlib, PySide6 (LGPLv3), openpyxl, pytest, Ruff — installed as dependencies,
  not redistributed.

No open-source license has been chosen for the source code yet; until a `LICENSE` file is added, all rights are
reserved by the author. The dataset remains CC0.
