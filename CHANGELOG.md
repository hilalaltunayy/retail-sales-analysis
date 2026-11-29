# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-11-29

First public release.

### Added
- Desktop application (PySide6) with six screens: Overview, Sales Analysis, Stock Status, Critical Stock,
  Data Sources and Reports.
- Console menu (`cli.py`) that calls the same analysis and reporting functions as the desktop interface.
- Data pipeline: raw-data audit, cleaning with quarantine, relational CSV model with key and cardinality checks,
  and a reproducible synthetic stock scenario (seed 42).
- Sales analysis by category and shopping mall, date-range filtering, monthly/yearly period summaries with
  partial-period flags, top/bottom ranking.
- Stock classification (Out of stock / Critical / Normal) with `current stock <= reorder point` and reorder
  quantities up to the target stock level.
- Turkish-aware search (case, diacritics, multi-word AND matching).
- CSV, Excel (XLSX) and PNG report export with overwrite / new copy / cancel handling and atomic writes.
- 226 automated tests, including headless GUI tests and an independent recalculation from the raw CSV.
- GitHub Actions workflow running ruff and the full test suite on Windows (Python 3.11 and 3.14).
