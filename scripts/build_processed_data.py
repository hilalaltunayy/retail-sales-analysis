"""Temizleme pipeline'ı: data/raw -> data/processed (+ data/quarantine).

Çalıştırma (proje kökünden):  python scripts/build_processed_data.py
Tekrar çalıştırıldığında aynı girdiden bayt düzeyinde aynı çıktıyı üretir
(SHA-256 değerleri log'a yazılır).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.data.cleaning import clean_transactions  # noqa: E402
from src.utils.encoding import (MACHINE_CSV_ENCODING, configure_utf8_stdout,  # noqa: E402
                                sniff_file_encoding)
from src.utils.money import tl_text_to_kurus  # noqa: E402

RAW_FILE = ROOT / "data" / "raw" / "customer_shopping_data.csv"
CLEAN_FILE = ROOT / "data" / "processed" / "satis_islemleri.csv"
QUARANTINE_FILE = ROOT / "data" / "quarantine" / "karantina_kayitlari.csv"
LOG_FILE = ROOT / "outputs" / "reports" / "cleaning_log.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    configure_utf8_stdout()
    raw_hash_before = sha256(RAW_FILE)
    raw = pd.read_csv(RAW_FILE, dtype=str, keep_default_na=False, encoding="utf-8")

    clean, quarantine, log = clean_transactions(raw)

    for path in (CLEAN_FILE, QUARANTINE_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
    # lineterminator sabitlenir: Windows/Linux arasında aynı baytlar üretilir.
    clean.to_csv(CLEAN_FILE, index=False, encoding=MACHINE_CSV_ENCODING, lineterminator="\n")
    quarantine.to_csv(QUARANTINE_FILE, index=False, encoding=MACHINE_CSV_ENCODING,
                      lineterminator="\n")

    # Yazılan dosyayı geri okuyarak doğrula (round-trip).
    reread = pd.read_csv(CLEAN_FILE, encoding=MACHINE_CSV_ENCODING,
                         dtype={"fatura_no": str, "tarih": str})
    roundtrip_ok = reread.astype(str).equals(clean.astype(str))

    log.update({
        "raw_sha256": raw_hash_before,
        "raw_unchanged_after_run": sha256(RAW_FILE) == raw_hash_before,
        "clean_file": str(CLEAN_FILE.relative_to(ROOT).as_posix()),
        "clean_sha256": sha256(CLEAN_FILE),
        "quarantine_sha256": sha256(QUARANTINE_FILE),
        "clean_encoding": sniff_file_encoding(CLEAN_FILE),
        "csv_roundtrip_equal": bool(roundtrip_ok),
        "before_after": {
            "rows": [log["initial_rows"], log["final_rows"]],
            "columns": [raw.shape[1], clean.shape[1]],
            "total_units": [int(pd.to_numeric(raw["quantity"]).sum()), int(clean["adet"].sum())],
            "revenue_kurus": [int(raw["price"].str.strip().map(tl_text_to_kurus).sum()),
                              int(clean["satir_tutari_kurus"].sum())],
        },
    })
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Başlangıç / nihai / karantina: {log['initial_rows']} / {log['final_rows']} / "
          f"{log['quarantined_rows']}")
    print(f"Ham dosya değişmedi: {log['raw_unchanged_after_run']}")
    print(f"CSV round-trip eşit: {log['csv_roundtrip_equal']}")
    print(f"Temiz dosya SHA-256: {log['clean_sha256']}")
    return log


if __name__ == "__main__":
    main()
