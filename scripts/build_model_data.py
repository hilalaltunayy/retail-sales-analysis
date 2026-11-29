"""Uygulama veri modelini ve NİHAİ sentetik stok dosyasını üretir.

Girdi : data/processed/satis_islemleri.csv   (scripts/build_processed_data.py çıktısı)
Çıktı : data/processed/kategoriler.csv, avmler.csv, satislar.csv   (türetilmiş, gerçek kaynaklı)
        data/synthetic/stok_durumu.csv                              (SENTETİK, AVM + kategori)
        outputs/reports/model_integrity.json                        (bütünlük ve tutarlılık raporu)

Çalıştırma (proje kökünden):  python scripts/build_model_data.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.data.model import TEDARIK_SURESI_GUN, build_reference_tables, validate_model  # noqa: E402
from src.data.synthetic_stock import build_stock_table  # noqa: E402
from src.utils.encoding import (MACHINE_CSV_ENCODING, configure_utf8_stdout,  # noqa: E402
                                sniff_file_encoding)

CLEAN_FILE = ROOT / "data" / "processed" / "satis_islemleri.csv"
PROCESSED = ROOT / "data" / "processed"
SYNTHETIC = ROOT / "data" / "synthetic"
REPORT = ROOT / "outputs" / "reports" / "model_integrity.json"


def stock_status(row) -> str:
    if row["mevcut_stok"] == 0:
        return "Tükendi"
    if row["mevcut_stok"] <= row["kritik_esik"]:
        return "Kritik"
    return "Normal"


def write_csv(df: pd.DataFrame, path: Path) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding=MACHINE_CSV_ENCODING, lineterminator="\n")
    back = pd.read_csv(path, encoding=MACHINE_CSV_ENCODING, dtype=str, keep_default_na=False)
    return {"rows": len(df), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "roundtrip_equal": back.equals(df.astype(str)), "encoding": sniff_file_encoding(path)}


def main() -> dict:
    configure_utf8_stdout()
    clean = pd.read_csv(CLEAN_FILE, encoding=MACHINE_CSV_ENCODING, dtype={"fatura_no": str})
    kategoriler, avmler, satislar = build_reference_tables(clean)
    stok, meta = build_stock_table(satislar, TEDARIK_SURESI_GUN)

    checks = validate_model(kategoriler, avmler, satislar, stok, clean=clean)

    # Pencere tutarlılığı: kombinasyonların pencere adetleri toplamı = penceredeki tüm satış adedi.
    window_units = int(satislar.loc[satislar["tarih"] >= meta["window"][0], "adet"].sum())
    checks["pencere_adet_toplami_esit"] = int(stok["pencere_toplam_adet"].sum()) == window_units
    if not checks["pencere_adet_toplami_esit"]:
        raise SystemExit("Pencere adet toplamı tutarsız")

    files = {
        "kategoriler": write_csv(kategoriler, PROCESSED / "kategoriler.csv"),
        "avmler": write_csv(avmler, PROCESSED / "avmler.csv"),
        "satislar": write_csv(satislar, PROCESSED / "satislar.csv"),
        "stok_durumu": write_csv(stok, SYNTHETIC / "stok_durumu.csv"),
    }
    durum = stok.apply(stock_status, axis=1)
    summary = {
        "meta": meta, "checks": checks, "files": files,
        "pencere_toplam_adet": window_units,
        "senaryo_dagilimi": {str(k): int(v) for k, v in stok["senaryo"].value_counts().sort_index().items()},
        "durum_dagilimi": durum.value_counts().sort_index().to_dict(),
        "pencere_satis_gunu": {"min": int(stok["pencere_satis_gunu"].min()),
                               "medyan": float(stok["pencere_satis_gunu"].median()),
                               "max": int(stok["pencere_satis_gunu"].max())},
        "ort_gunluk_talep": {"min": float(stok["ort_gunluk_talep"].min()),
                             "max": float(stok["ort_gunluk_talep"].max())},
        "kritik_esik": {"min": int(stok["kritik_esik"].min()), "max": int(stok["kritik_esik"].max())},
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str),
                      encoding="utf-8")

    print(f"Kombinasyon: {checks['kombinasyon_sayisi']} / olası {checks['olasi_kombinasyon']}")
    print(f"Satış: {checks['toplam_adet']} adet, {checks['toplam_ciro_kurus']} kuruş; "
          f"join satır sayısı {checks['join_satir_sayisi']}")
    print(f"Senaryolar: {summary['senaryo_dagilimi']}")
    print(f"Durumlar  : {summary['durum_dagilimi']}")
    for name, info in files.items():
        print(f"{name:12s} {info['rows']:>6} satır  round-trip={info['roundtrip_equal']}  "
              f"sha256={info['sha256'][:12]}…")
    return summary


if __name__ == "__main__":
    main()
