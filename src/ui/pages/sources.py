"""Ekran 5 — Veri Kaynakları: kaynak, sürüm, lisans, dosyalar ve doğrulamalar.

Doğrulamalar iki türlüdür ve ekranda "Kaynak" sütununda ayrı gösterilir:
- "Bu açılışta": uygulama açılırken `load_app_data` tarafından gerçekten şimdi çalıştırılan kontroller
  (ham dosya SHA-256'sı da şimdi hesaplanır).
- "Kayıt (tarih)": veri hattının daha önce ürettiği denetim kayıtlarından OKUNAN sonuçlar
  (yeniden hesaplanmış gibi gösterilmez).
"""
from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.analysis.sales import sales_totals
from src.data.loader import AppData, source_metadata
from src.ui.theme import SPACE
from src.ui.widgets import Column, DataFrameModel, Panel, SearchBox, make_table, page_scaffold
from src.utils.formatting import format_date, format_int, format_tl
from src.utils.search import build_search_index, match_mask

PASS, FAIL, MISSING = "Geçti", "Başarısız", "Bulunamadı"
NOW = "Bu açılışta"


def validation_rows(data: AppData, meta: dict) -> list[dict]:
    """Doğrulama sonuçlarını (kontrol, sonuç, durum, kaynak) satırlarına çevirir."""
    c = data.checks
    rows = []

    def add(name: str, result: str, ok: bool | None, source: str = NOW):
        rows.append({"kontrol": name, "sonuc": result, "kaynak": source,
                     "durum": MISSING if ok is None else (PASS if ok else FAIL)})

    def logged(key: str) -> str:
        date = meta.get("log_dates", {}).get(key)
        return f"Kayıt ({format_date(date)})" if date else "Kayıt"

    add("Dosyalar, sütunlar ve veri tipleri", f"{len(data.files)} dosya beklenen yapıda", True)
    pk_errors = sum(v for k, v in c.items() if k.startswith("pk_"))
    add("Birincil anahtarlar", f"{pk_errors} tekrar/boş anahtar", pk_errors == 0)
    fk_errors = (len(c["fk_satis_kategori_eksik"]) + len(c["fk_satis_avm_eksik"])
                 + c["stok_kategori_tanimsiz"] + c["stok_avm_tanimsiz"])
    add("Yabancı anahtarlar (referans bütünlüğü)", f"{fk_errors} tanımsız kod", fk_errors == 0)
    combo_ok = c["satis_kombinasyonu_stokta_yok"] == 0 and c["stok_kombinasyonu_satista_yok"] == 0
    add("AVM + kategori birleşik anahtarı",
        f"{c['kombinasyon_sayisi']} / {c['olasi_kombinasyon']} kombinasyon, eşleşmeyen yok" if combo_ok
        else "Satış ve stok kombinasyonları uyuşmuyor", combo_ok)
    before, after = c["join_satir_sayisi"]
    add("Birleştirme sonrası satır sayısı (m:1)", f"{format_int(before)} → {format_int(after)} satır",
        before == after)
    totals_ok = all(v for k, v in c.items() if k.endswith("_esit"))
    add("AVM / kategori / toplam ciro tutarlılığı", "Toplamlar eşit" if totals_ok else "Toplamlar farklı", totals_ok)
    stock_ok = c["stok_negatif"] == 0 and c["stok_sira_ihlali"] == 0
    add("Stok kuralları", "Negatif yok; güvenlik stoğu ≤ kritik eşik ≤ hedef", stock_ok)

    if meta["raw_sha256"] and meta["expected_sha256"]:
        add("Ham veri dosyası değişmedi (SHA-256)", f"{meta['raw_sha256'][:16]}… (şimdi hesaplandı)",
            meta["raw_sha256"] == meta["expected_sha256"])
    else:
        add("Ham veri dosyası (SHA-256)", "Ham dosya veya karşılaştırma kaydı yok", None)
    audit = meta["audit"]
    if audit:
        ps = audit["price_semantics"]
        add("Fiyat alanı satır toplamı (price = adet × birim fiyat)",
            f"{format_int(ps['price_equals_quantity_x_constant_rows'])} / {format_int(audit['rows'])} satır",
            ps["price_equals_quantity_x_constant_rows"] == audit["rows"], logged("audit"))
    else:
        add("Fiyat alanı semantiği", "Denetim kaydı yok", None, "Kayıt")
    cleaning = meta["cleaning"]
    if cleaning:
        add("Temizleme", f"{format_int(cleaning['initial_rows'])} kayıt, karantina {cleaning['quarantined_rows']}",
            cleaning["final_rows"] == cleaning["initial_rows"] and cleaning["raw_unchanged_after_run"],
            logged("cleaning"))
    else:
        add("Temizleme", "Temizleme kaydı yok", None, "Kayıt")
    return rows


class SourcesPage(QWidget):
    title = "Veri Kaynakları"

    def __init__(self, data: AppData, parent=None):
        super().__init__(parent)
        meta = source_metadata(data.root)
        page, layout, _ = page_scaffold(self.title)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(page)

        top = QHBoxLayout()
        top.setSpacing(SPACE["m"])
        kaggle = meta["kaggle"] or {}
        source = Panel("Kaynak")
        source.body.addLayout(self._pairs([
            ("Veri seti", kaggle.get("baslik", "Bulunamadı")),
            ("Yayıncı", kaggle.get("yayinci", "—")),
            ("Bağlantı", f"kaggle.com/datasets/{kaggle['ref']}" if kaggle.get("ref") else "—"),
            ("Sürüm", f"v{kaggle['surum']} · {format_date(kaggle['surum_tarihi'])}" if kaggle.get("surum") else "—"),
            ("Lisans", kaggle.get("lisans", "—")),
        ]))
        totals = sales_totals(data.satislar)
        dataset = Panel("Uygulamadaki veri")
        dataset.body.addLayout(self._pairs([
            ("Satış kaydı", format_int(len(data.satislar))),
            ("Satış dönemi", f"{format_date(data.sales_start)} – {format_date(data.sales_end)}"),
            ("Kategori / AVM", f"{len(data.kategoriler)} kategori · {len(data.avmler)} AVM"),
            ("Stok noktası", f"{len(data.stok)} (AVM + kategori)"),
            ("Stok referans tarihi", format_date(data.stock_date)),
            ("Toplam ciro", format_tl(totals["ciro_kurus"])),
        ]))
        source.body.addStretch(1)
        dataset.body.addStretch(1)
        top.addWidget(source, 1)
        top.addWidget(dataset, 1)
        layout.addLayout(top)

        kinds = QHBoxLayout()
        kinds.setSpacing(SPACE["m"])
        sales_kind = Panel("Satış verisi", "Kaynak veri")
        sales_kind.body.addWidget(self._text(
            "Kaggle'dan alınan satış kayıtları. Gerçek bir işletmenin ticari kaydı olduğu doğrulanamadı; "
            "sabit fiyatlar ve düzgün dağılımlar simüle veri olabileceğini gösteriyor. Ürün kimliği yok; "
            "analiz kategori düzeyindedir. Kaynaktaki fiyat alanı satır toplamıdır."))
        stock_kind = Panel("Stok verisi", "Sentetik")
        stock_kind.body.addWidget(self._text(
            f"Her AVM + kategori için ayrı üretilmiş senaryo. Talep, kaynak veri setindeki son 90 günlük satış "
            f"adetlerinden türetildi; tedarik süreleri varsayımdır. Referans tarihi "
            f"{format_date(data.stock_date)}; gerçek stok değildir."))
        sales_kind.body.addStretch(1)
        stock_kind.body.addStretch(1)
        kinds.addWidget(sales_kind, 1)
        kinds.addWidget(stock_kind, 1)
        layout.addLayout(kinds)

        self.search = SearchBox("Doğrulama veya dosya ara (ör. anahtar, ciro, stok)", scope="Yalnız tablolarda")
        layout.addWidget(self.search)

        checks = Panel("Doğrulama", "\"Bu açılışta\" kontroller şimdi çalıştırıldı; \"Kayıt\" önceki denetimden okundu")
        self.check_rows = pd.DataFrame(validation_rows(data, meta))
        self.check_index = build_search_index(self.check_rows, ["kontrol", "sonuc", "durum", "kaynak"])
        self.check_model = DataFrameModel([Column("kontrol", "Kontrol"), Column("sonuc", "Sonuç"),
                                           Column("kaynak", "Kaynak"), Column("durum", "Durum", "status")])
        self.check_table = make_table(self.check_model, fit=True, auto_height=True)
        checks.body.addWidget(self.check_table)
        layout.addWidget(checks)

        files = Panel("Veri dosyaları")
        self.file_rows = pd.DataFrame([{"yol": f["yol"], "satir": f["satir"], "boyut": f["boyut_bayt"]}
                                       for f in data.files.values()])
        self.file_index = build_search_index(self.file_rows, ["yol"])
        self.file_model = DataFrameModel([Column("yol", "Dosya"), Column("satir", "Satır", "int"),
                                          Column("boyut", "Boyut", "bytes")])
        self.file_table = make_table(self.file_model, fit=True, auto_height=True)
        files.body.addWidget(self.file_table)
        layout.addWidget(files)
        self.empty_label = QLabel("Aramanızla eşleşen satır yok.")
        self.empty_label.setObjectName("Muted")
        layout.addWidget(self.empty_label)
        layout.addStretch(1)
        self.search.changed.connect(self.apply_search)
        self.apply_search("")

    def apply_search(self, query: str) -> None:
        checks = self.check_rows[match_mask(self.check_index, query)]
        files = self.file_rows[match_mask(self.file_index, query)]
        self.check_model.set_frame(checks)
        self.file_model.set_frame(files)
        total = len(self.check_rows) + len(self.file_rows)
        self.search.set_count(len(checks) + len(files), total, "satır")
        self.empty_label.setVisible(checks.empty and files.empty)

    @staticmethod
    def _text(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setObjectName("Muted")
        return label

    @staticmethod
    def _pairs(items: list[tuple[str, str]]) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["l"])
        grid.setVerticalSpacing(6)
        for row, (key, value) in enumerate(items):
            key_label = QLabel(key)
            key_label.setObjectName("Muted")
            value_label = QLabel(str(value))
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value_label.setWordWrap(True)
            grid.addWidget(key_label, row, 0, Qt.AlignTop)
            grid.addWidget(value_label, row, 1)
        grid.setColumnStretch(1, 1)
        return grid
