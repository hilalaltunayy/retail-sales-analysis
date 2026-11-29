"""Uygulama veri modeli: kategoriler, avmler, satislar (türetilmiş) + stok_durumu (sentetik).

Analiz birimi KATEGORİDİR (onaylı karar K-1). Kaynakta ürün/SKU olmadığı için ürün adı veya
ürün kodu UYDURULMAZ. `kategori_kodu` ve `avm_kodu`, kaynak adlardan deterministik türetilen
kısa kimliklerdir; gerçek bir işletme kodu değildir.

İlişkiler:
    kategoriler (PK kategori_kodu) 1 ── N satislar (FK kategori_kodu)
    avmler      (PK avm_kodu)      1 ── N satislar (FK avm_kodu)
    stok_durumu (PK avm_kodu + kategori_kodu) 1 ── N satislar (FK avm_kodu + kategori_kodu)
"""
from __future__ import annotations

import pandas as pd

from src.utils.money import kurus_to_decimal_tl, tl_text_to_kurus

# Kaynak kategori -> (kategori_kodu, Türkçe ad). Kod, Türkçe adın kısaltmasıdır.
KATEGORI_TANIMLARI = {
    "Books": ("KTP", "Kitap"),
    "Clothing": ("GYM", "Giyim"),
    "Cosmetics": ("KZM", "Kozmetik"),
    "Food & Beverage": ("YIC", "Yiyecek ve İçecek"),
    "Shoes": ("AYK", "Ayakkabı"),
    "Souvenir": ("HDY", "Hediyelik Eşya"),
    "Technology": ("TKN", "Teknoloji"),
    "Toys": ("OYC", "Oyuncak"),
}

# Tedarik süreleri (gün) — VARSAYIM, kategori koduna göre.
TEDARIK_SURESI_GUN = {"YIC": 3, "KTP": 7, "KZM": 7, "GYM": 10, "AYK": 10, "OYC": 10,
                      "HDY": 14, "TKN": 14}

STOK_KEY = ["avm_kodu", "kategori_kodu"]


class ModelIntegrityError(ValueError):
    """Anahtar, referans bütünlüğü veya toplam tutarlılığı ihlal edildiğinde."""


def _tl_text(kurus: int) -> str:
    return f"{kurus_to_decimal_tl(int(kurus)):.2f}"


def build_reference_tables(clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Temiz işlem tablosundan (satis_islemleri.csv) kategoriler, avmler ve satislar tablolarını kurar."""
    unknown = set(clean["kategori_kaynak"]) - set(KATEGORI_TANIMLARI)
    if unknown:
        raise ModelIntegrityError(f"Tanımsız kategori: {sorted(unknown)}")

    # Katalog fiyatı = kategorinin en son satış tarihindeki birim fiyatı (bu veri setinde tek değer).
    latest = clean.sort_values(["tarih", "fatura_no"]).groupby("kategori_kaynak").tail(1)
    price_of = dict(zip(latest["kategori_kaynak"], latest["birim_fiyat_kurus"]))
    kategoriler = pd.DataFrame(
        [{"kategori_kodu": code, "ad": name, "kaynak_ad": source,
          "birim_fiyat": _tl_text(price_of[source])}
         for source, (code, name) in KATEGORI_TANIMLARI.items() if source in price_of]
    ).sort_values("kategori_kodu").reset_index(drop=True)

    mall_names = sorted(clean["avm"].unique())
    avmler = pd.DataFrame({"avm_kodu": [f"AVM{i:02d}" for i in range(1, len(mall_names) + 1)],
                           "ad": mall_names})

    code_of_category = {src: code for src, (code, _) in KATEGORI_TANIMLARI.items()}
    code_of_mall = dict(zip(avmler["ad"], avmler["avm_kodu"]))
    satislar = pd.DataFrame({
        "satis_no": clean["fatura_no"],
        "tarih": clean["tarih"],
        "avm_kodu": clean["avm"].map(code_of_mall),
        "kategori_kodu": clean["kategori_kaynak"].map(code_of_category),
        "adet": clean["adet"].astype(int),
        "birim_fiyat": clean["birim_fiyat_kurus"].map(_tl_text),  # satış anındaki birim fiyat
    })
    return kategoriler, avmler, satislar


def validate_model(kategoriler: pd.DataFrame, avmler: pd.DataFrame, satislar: pd.DataFrame,
                   stok: pd.DataFrame, clean: pd.DataFrame | None = None) -> dict:
    """Tüm bütünlük kontrollerini çalıştırır; ihlal varsa ModelIntegrityError fırlatır.

    Dönüş: kontrol adı -> değer sözlüğü (rapor için).
    """
    problems: list[str] = []
    checks: dict = {}

    # 1) Birincil anahtarlar
    for name, df, key in [("kategoriler", kategoriler, ["kategori_kodu"]),
                          ("avmler", avmler, ["avm_kodu"]),
                          ("satislar", satislar, ["satis_no"]),
                          ("stok_durumu", stok, STOK_KEY)]:
        dup = int(df.duplicated(subset=key).sum())
        nulls = int(df[key].isna().any(axis=1).sum())
        checks[f"pk_{name}_tekrar"] = dup
        checks[f"pk_{name}_bos"] = nulls
        if dup or nulls:
            problems.append(f"{name}: birincil anahtar ihlali ({dup} tekrar, {nulls} boş)")

    # 2) Referans bütünlüğü
    fk_kat = set(satislar["kategori_kodu"]) - set(kategoriler["kategori_kodu"])
    fk_avm = set(satislar["avm_kodu"]) - set(avmler["avm_kodu"])
    sale_combos = set(map(tuple, satislar[STOK_KEY].drop_duplicates().to_numpy()))
    stock_combos = set(map(tuple, stok[STOK_KEY].to_numpy()))
    checks.update({
        "fk_satis_kategori_eksik": sorted(fk_kat),
        "fk_satis_avm_eksik": sorted(fk_avm),
        "satis_kombinasyonu_stokta_yok": len(sale_combos - stock_combos),
        "stok_kombinasyonu_satista_yok": len(stock_combos - sale_combos),
        "stok_kategori_tanimsiz": len(set(stok["kategori_kodu"]) - set(kategoriler["kategori_kodu"])),
        "stok_avm_tanimsiz": len(set(stok["avm_kodu"]) - set(avmler["avm_kodu"])),
        "kombinasyon_sayisi": len(stock_combos),
        "olasi_kombinasyon": len(avmler) * len(kategoriler),
    })
    for key in ["fk_satis_kategori_eksik", "fk_satis_avm_eksik"]:
        if checks[key]:
            problems.append(f"{key}: {checks[key]}")
    for key in ["satis_kombinasyonu_stokta_yok", "stok_kombinasyonu_satista_yok",
                "stok_kategori_tanimsiz", "stok_avm_tanimsiz"]:
        if checks[key]:
            problems.append(f"{key}: {checks[key]}")

    # 3) Join cardinality: her birleştirme many-to-one olmalı ve satır sayısı değişmemeli
    n = len(satislar)
    try:
        joined = (satislar.merge(kategoriler, on="kategori_kodu", how="left", validate="m:1")
                  .merge(avmler, on="avm_kodu", how="left", validate="m:1", suffixes=("", "_avm"))
                  .merge(stok, on=STOK_KEY, how="left", validate="m:1"))
        checks["join_satir_sayisi"] = [n, len(joined)]
        if len(joined) != n:
            problems.append(f"join sonrası satır sayısı değişti: {n} -> {len(joined)}")
    except pd.errors.MergeError as exc:
        problems.append(f"join cardinality ihlali: {exc}")

    # 4) Stok alan kuralları (negatif yok, SS <= ROP <= S)
    checks["stok_negatif"] = int((stok[["mevcut_stok", "kritik_esik", "hedef_stok",
                                        "guvenlik_stogu"]] < 0).any(axis=1).sum())
    checks["stok_sira_ihlali"] = int((~((stok["guvenlik_stogu"] <= stok["kritik_esik"])
                                        & (stok["kritik_esik"] <= stok["hedef_stok"]))).sum())
    if checks["stok_negatif"] or checks["stok_sira_ihlali"]:
        problems.append("stok alan kuralları ihlal edildi")

    # 5) Toplam tutarlılığı (kuruş, tam sayı)
    price_lookup = {text: tl_text_to_kurus(text) for text in satislar["birim_fiyat"].unique()}
    line_kurus = satislar["adet"] * satislar["birim_fiyat"].map(price_lookup)
    total_units, total_kurus = int(satislar["adet"].sum()), int(line_kurus.sum())
    by_mall = line_kurus.groupby(satislar["avm_kodu"]).sum()
    by_cat = line_kurus.groupby(satislar["kategori_kodu"]).sum()
    by_combo = line_kurus.groupby([satislar["avm_kodu"], satislar["kategori_kodu"]]).sum()
    checks.update({
        "toplam_adet": total_units, "toplam_ciro_kurus": total_kurus,
        "avm_toplami_esit": int(by_mall.sum()) == total_kurus,
        "kategori_toplami_esit": int(by_cat.sum()) == total_kurus,
        "kombinasyon_toplami_esit": int(by_combo.sum()) == total_kurus,
        "kombinasyon_adet_toplami_esit":
            int(satislar.groupby(STOK_KEY)["adet"].sum().sum()) == total_units,
    })
    if clean is not None:
        checks["kaynak_satir_sayisi_esit"] = len(clean) == n
        checks["kaynak_adet_esit"] = int(clean["adet"].sum()) == total_units
        checks["kaynak_ciro_esit"] = int(clean["satir_tutari_kurus"].sum()) == total_kurus
    for key, value in checks.items():
        if key.endswith("_esit") and value is not True:
            problems.append(f"tutarlılık ihlali: {key}")

    if problems:
        raise ModelIntegrityError("; ".join(problems))
    return checks
