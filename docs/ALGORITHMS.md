# Algoritma Tasarımları ve Fonksiyon Sözleşmeleri

Durum: **Aşama 2'de uygulandı ve test edildi.** Aşağıdaki A1–A18 bölümleri Aşama 1'de yazılan tasarım
sözleşmeleridir; gerçekleşen fonksiyon adları ve testler bu tabloda. Tasarımdan sapmalar tablonun altında.

**Analiz birimi kategoridir (K-1).** Stok fonksiyonları (A12–A14) **(avm_kodu, kategori_kodu)** düzeyinde
çalışır (K-2); analiz fonksiyonları AVM ve kategori filtresi alır. Hiçbiri arayüze bağımlı değildir.

| # | Algoritma | Uygulama | Testler |
|---|---|---|---|
| A1 | CSV okuma | `src/data/loader.py::check_csv_fields` (csv modülü, başlık), `_read_csv` (pandas), `load_app_data` | `test_loader.py` (eksik/boş dosya, kodlama) |
| A2 | Şema doğrulama | `check_csv_fields` sütun sözleşmesi (sıra dahil); ham veri: `cleaning.validate_schema` | `test_missing_column`, `test_missing_column_raises_schema_error`, `test_csv_module_checks_fields_before_pandas` |
| A3 | Satış kaydı doğrulama | `_to_int`, tarih/adet kontrolleri; ham veri: `cleaning._row_problems` | `test_invalid_number`, `test_negative_quantity`, `test_invalid_date`, temizleme testleri |
| A4 | Kategori ve stok doğrulama | `_check_text` (boş/mojibake), `model.validate_model` stok kuralları | `test_mojibake_is_rejected`, `test_negative_stock_is_rejected` |
| A5 | Eşleştirme / referans bütünlüğü | `model.validate_model` (PK, FK, birleşik anahtar, `m:1` join) açılışta | `test_foreign_key_violation`, `test_duplicate_stock_key`, `test_model.py` |
| A6 | Toplam adet | `analysis/sales.py::sales_totals` | `test_regression_totals` |
| A7 | Toplam ciro (+ ortalama işlem) | `sales_totals`, `average_transaction_kurus` | `test_hand_checked_small_example` (160 TL), `test_average_transaction_rounding` |
| A8 | Kategori bazlı analiz | `summarize_by(..., "kategori")` | `test_group_totals_equal_overall_totals`, `test_known_category_values` |
| A9 | AVM bazlı analiz | `summarize_by(..., "avm")` (kullanılmayan `cross_table` Aşama 3'te kaldırıldı) | `test_group_totals_equal_overall_totals` |
| A10–A11 | En çok / en az satanlar | `rank(summary, metrik, ascending, n)` | `test_rank_top_and_bottom`, `test_rank_ties_are_deterministic` |
| A12 | Kritik stok | `analysis/stock.py::classify_status`, `enrich_stock`, `filter_stock` | `test_classify_status_is_mutually_exclusive`, `test_regression_status_counts` |
| A13 | Tükenenler | `classify_status` (öncelikli kural), `intervention_list` | `test_every_row_follows_rules`, `test_intervention_list_order` |
| A14 | Yenileme miktarı | `reorder_quantity`, `reorder_by_category` | `test_reorder_quantity`, `test_cevahir_kitap_example` |
| A15 | Aylık / yıllık analiz | `period_summary` (+ kısmi dönem bilgisi) | `test_period_summary_zero_fill_and_partial_flag` |
| A16 | Filtreleme | `filter_sales` (tarih + AVM + kategori), `filter_stock` | `test_date_range_is_inclusive_on_both_ends`, `test_mall_category_combination_filter`, `test_empty_filter_results_do_not_crash` |
| A17 | CSV + XLSX raporları, güvenli kaydetme | `exports.py` (`write_table_csv`, `atomic_write`, `resolve_target`), `excel.py::write_workbook`, `service.export_reports` | `test_reporting.py`, `test_export_safety.py`, `test_excel.py` |
| A18 | Grafikler + etkileşim | `reporting/charts.py`, `reporting/chart_tooltips.py`, `ui/charts_view.py` | `test_chart_insights.py`, `test_png_export_has_no_hover_artifacts`, E2E hover testi |
| A19 | Türkçe akıllı arama | `utils/search.py` | `test_search.py`, E2E arama adımları |
| A20 | Dönem ayrıntısı, en düşük/en yüksek, maskot | `analysis/sales.py` (`comparable_extremes`, `period_point_details`, `mascot_mood`), `ui/mascot.py` | `test_chart_insights.py`, E2E maskot adımları |

Tasarımdan sapmalar (gerekçeli):
- `src/data/validation.py` ayrı dosya olarak açılmadı; doğrulama `loader.py` + mevcut `model.py` içinde (gereksiz katman yok).
- `csv_reports.py` yerine `exports.py` + ortak `service.py` (konsol ve arayüz aynı rapor fonksiyonunu çağırır).
- A3'teki satır satır hata listesi, uygulama açılışında ilk hatada duran kısa mesaja dönüştü (`DataLoadError`);
  satır bazlı karantina ham veri hattında (`cleaning.py`) zaten var.
- A14: hedef stok verisi `stok_durumu.csv` içinde (K-3); `reorder_quantity` hedef < eşik ise `ValueError` verir.
- A15'e kısmi dönem alanları (`kapsanan_gun`, `donem_gun`, `kismi`) eklendi: Mart 2023 yalnız 8 gündür.
- Ortalama işlem tutarı (`average_transaction_kurus`) tamsayı kuruşta yarım-yukarı yuvarlanır:
  `(2·ciro + n) // (2·n)`.

Ortak kurallar
- Para: tam sayı **kuruş** (`int`). TL metni → `tl_text_to_kurus` (Decimal). Gösterim: `format_tl`.
- **Satış miktarı** (Σ adet), **işlem sayısı** (satır sayısı) ve **ciro** (Σ adet × birim fiyat) ayrı metriklerdir.
- Fonksiyonlar girdi DataFrame'ini değiştirmez; yeni nesne döndürür.
- Hata sınıfları: `SchemaError` (eksik sütun), `DataValidationError` (satır hataları listesiyle),
  `FileNotFoundError` (dosya yok), `UnicodeDecodeError` (kodlama; yakalanıp kullanıcıya Türkçe mesaj).
- Karmaşıklık: n = satış satırı, p = ürün sayısı.

---

### A1. CSV okuma — `verileri_oku(urun_yolu, satis_yolu) -> tuple[DataFrame, DataFrame]`
- Amaç: iki dosyayı güvenli okumak. Girdi: yollar. Çıktı: (urunler, satislar), tüm hücreler `str`.
- Kurallar: `encoding="utf-8-sig"` (BOM'lu/BOM'suz ikisini de okur), `dtype=str`, `keep_default_na=False`.
- Pseudocode: `for yol in yollar: if not yol.exists(): raise FileNotFoundError; df = read_csv(...)`
- Edge: boş dosya (yalnız başlık) → boş DataFrame, uyarı; yalnız BOM → `EmptyDataError` → anlamlı mesaj.
- Test: var olmayan dosya, boş dosya, Türkçe içerikli dosya. O(n).

### A2. Şema doğrulama — `validate_schema(df, zorunlu) -> dict`
- Kural: eksik zorunlu sütun → `SchemaError`; fazla sütun → uyarı listesi.
- Uygulandı (ham veri): `src/data/cleaning.py::validate_schema`. Test: `test_missing_column_raises_schema_error`.
- Örnek: `price` sütunu silinmiş tablo → `SchemaError("Eksik zorunlu sütun(lar): ['price']")`. O(c).

### A3. Satış kayıtlarının doğrulanması — `satislari_dogrula(satislar) -> (gecerli, hatali)`
- Kurallar: `satis_no` benzersiz; `tarih` ISO ve geçerli; `adet` tam sayı > 0; `birim_fiyat` > 0, ≤ 2 ondalık;
  `urun_kodu` boş değil. Her ihlal satır numarası + neden ile `hatali` listesine (dict) eklenir.
- Pseudocode: `for i, satir in enumerate(kayitlar): hatalar = kontrol(satir); (hatali if hatalar else gecerli).append(...)`
- Python kazanımı: `for` döngüsü, `if/elif`, `try/except ValueError`, `list[dict]`, `set` (görülen kodlar).
- Edge: `adet="2.0"` → hata (tam sayı değil); `adet="-1"` → hata; `tarih="2022-02-30"` → hata.
- Örnek: 3 satır, biri `adet=0` → gecerli 2, hatali 1 (`adet_sifir_veya_negatif`). O(n).
- Ham veri karşılığı uygulandı: `_row_problems` + 12 parametrik test.

### A4. Kategori ve stok kayıtlarının doğrulanması — `kategorileri_dogrula`, `stoklari_dogrula`
- Kurallar: `kategori_kodu` benzersiz; `birim_fiyat` > 0; stokta (avm_kodu, kategori_kodu) benzersiz;
  `mevcut_stok`, `kritik_esik`, `hedef_stok` tam sayı ≥ 0 ve SS ≤ kritik_esik ≤ hedef_stok.
- Edge: aynı kod iki kez → ikisi de hatalı (hangisinin doğru olduğu bilinemez). O(p).

### A5. Eşleştirme — `satislari_eslestir(satislar, kategoriler, avmler, stok) -> (birlesik, eslesmeyen)`
- Kural: referential integrity — `set(satislar.kategori_kodu) - set(kategoriler.kategori_kodu)` ve AVM için
  aynısı boş olmalı; stok birleşimi bileşik anahtarla (`avm_kodu`, `kategori_kodu`); eşleşmeyenler ayrı döner. `merge(how="left", validate="m:1")`; sonuç satır sayısı == satış satır sayısı
  değilse `AssertionError` (kayıt çoğalması).
- Örnek: satış kodları {A, B, X}, ürünler {A, B} → eşleşmeyen {X}. O(n + p).

### A6. Toplam satış miktarı — `toplam_adet(satislar) -> int` = Σ adet. Örnek: [2, 3] → 5. O(n).

### A7. Toplam ciro — `toplam_ciro_kurus(satislar) -> int`
- Formül: Σ (adet × birim_fiyat_kurus). **`price` (satır toplamı) varsa tekrar adetle çarpılmaz.**
- Örnek (öneri formundaki test): 2 × 50 TL + 3 × 20 TL = 10.000 + 6.000 = **16.000 kuruş = 160,00 ₺**.
- Edge: boş tablo → 0. O(n).

### A8. Kategori bazlı analiz — `satis_ozeti_hesapla(birlesik, avm_kodlari=None) -> DataFrame`
- Çıktı (kategori başına; önerideki "ürün bazlı" özetin karşılığı): `toplam_adet`, `islem_sayisi`, `ciro_kurus`, `ciro_payi_%`.
- Pandas: `groupby("kategori_kodu").agg(...)`. Satışı olmayan kategoriler 0 ile dahil edilir (`reindex`).
- Örnek: A: (2 adet, 50 TL), (1 adet, 50 TL) → adet 3, işlem 2, ciro 150 TL. O(n).

### A9. AVM bazlı analiz — `avm_ozeti(birlesik) -> DataFrame` — A8 ile aynı, anahtar `avm_kodu`; AVM × kategori
  çapraz tablosu (`pivot_table`). Tutarlılık: Σ AVM = Σ kategori = genel toplam.

### A10. En çok satanlar — `en_cok_satanlar(ozet, n=5, olcut="toplam_adet") -> DataFrame`
- `olcut ∈ {"toplam_adet", "ciro_kurus", "islem_sayisi"}`, aksi `ValueError`. Eşitlikte ikincil anahtar
  `urun_kodu` (deterministik sıralama). `n <= 0` → `ValueError`; `n > p` → tümü. O(p log p).

### A11. En az satanlar — `en_az_satanlar(ozet, n=5, olcut=...)` — artan sıralama; satışı 0 olanlar dahil.

### A12. Kritik stok — `kritik_stoklari_bul(stok, avm_kodlari=None) -> DataFrame` (satır = AVM + kategori)
- **Kural: `mevcut_stok <= kritik_esik`** (eşitlik kritik sayılır: eşik "yeniden sipariş noktası"dır,
  bu seviyeye inildiğinde sipariş verilmelidir).
- Sınır testi: stok 10, eşik 10 → kritik; stok 11, eşik 10 → normal; stok 0 → kritik (ve tükendi). O(p).

### A13. Tükenenler — `tukenenleri_bul(stok)` = `mevcut_stok == 0`. Kritik kümesinin alt kümesidir;
  raporda ayrı durum olarak gösterilir (`durum`: Tükendi > Kritik > Normal öncelik sırası, `match`/`if-elif`).

### A14. Stok yenileme ihtiyacı — `yenileme_miktari(mevcut, kritik_esik, hedef) -> int`
- Formül: `mevcut <= kritik_esik` ise `hedef − mevcut`, değilse 0. **Kritik eşik ≠ hedef stok**; yenileme
  hedefe tamamlar, eşiğe değil. `hedef` yoksa (öneri şeması) yaklaşık `hedef = 2 × kritik_esik` kullanılmaz;
  `hedef_stok` alanı `stok_durumu.csv` içindedir (K-3).
- Örnek (Cevahir AVM – Kitap): mevcut 12, eşik 12, hedef 16 → 4. Negatif sonuç imkânsız (mevcut ≤ eşik ≤ hedef). O(1).

### A15. Aylık / yıllık analiz — `donemsel_ozet(satislar, frekans="M"|"Y") -> DataFrame`
- `tarih.dt.to_period(frekans)` ile grupla: adet, işlem sayısı, ciro. Not: 2023 kısmi yıl (67 gün).
- Edge: veri olmayan aylar 0 ile gösterilir (`period_range` + `reindex`). O(n).

### A16. Filtreleme — `filtrele(df, baslangic=None, bitis=None, kategoriler=None, avmler=None) -> DataFrame`
- Tarih aralığı kapalı aralık [başlangıç, bitiş]; `baslangic > bitis` → `ValueError`; kategori `set` ile
  üyelik. Boş sonuç geçerli (boş DataFrame + kullanıcı mesajı). O(n).

### A17. Raporlar (CSV + XLSX) — `service.export_reports(data, klasör, seçim, ReportFilter, formats, on_conflict)`
- Ortak tanım: `ReportTable` (sütun türleri text/int/money/pct/date/num) → `write_table_csv` ve `write_workbook`.
- CSV yalnız tablo; filtreler/notlar `rapor_bilgisi.csv`; XLSX ayrı sayfalar + "Rapor Bilgisi".
- Güvenli yazma: `atomic_write` (aynı klasörde geçici dosya → `os.replace`); hata olursa eski dosya bozulmaz,
  geçici dosya silinir. Çakışma: `error` (hiçbir şey yazmadan durur) / `overwrite` / `copy`
  (`unique_copy_path`: `ad_YYYYMMDD-HHMMSS[-n].uzantı`). Bir dosya yazılamazsa diğerleri denenir;
  `ExportResult.created` ve `.failed` ayrı bildirilir.
- Test: `test_reporting.py`, `test_export_safety.py` (kilitli dosya, izin, geçersiz yol, kısmi başarısızlık,
  Türkçe+boşluklu klasör), `test_excel.py` (hücre tipleri, biçimler, koşullu biçim).

### A18. Grafikler — `charts.trend_figure / bar_figure / status_figure / reorder_figure / save_png`
- Her figür `fig.hover = HoverInfo(...)` taşır; arayüz etkileşimi bu veriden yapılır. PNG yeni figürden ve
  düz zeminle kaydedilir; vurgu/ipucu/maskot PNG'ye girmez.
- Sabit piksel kenar boşlukları (`apply_margins`) — constrained layout'tan hızlı; çubuk ucu yuvarlaması eksen
  oranına göre `update_bar_rounding` ile hesaplanır.

### A19. Türkçe akıllı arama — `src/utils/search.py`
- `normalize_text`: NFKC → Türkçe küçük harf (I→ı, İ→i) → harf katlama (ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u) →
  birleşik işaretleri kaldır → boşluk sadeleştir.
- `build_search_index(df, sütunlar)`: satır başına DEĞERLERİN normalize birleşimi (her sütunun yalnız benzersiz
  değerleri normalize edilir). `match_mask(index, sorgu)`: her kelime için `str.contains` (VE mantığı, kısmi
  eşleşme, vektörel). Sütun başlıkları aranmaz → "kritik" yalnız durumu Kritik olanları bulur.
- Satış ekranında arama 80 AVM+kategori çiftinde yapılır; satışlar `filter_sales(kombolar=…)` ile süzülür.
- Karmaşıklık: indeks O(n·k), sorgu O(n·t) vektörel (99.457 satırda < 0,5 sn, testle sınırlandı).
- Test: `test_search.py` (normalizasyon, örnek sorgular, başlık semantiği, performans).

### A20. Grafik noktası ayrıntısı ve maskot ruh hâli — `src/analysis/sales.py`
- `period_summary` artık `kapsanan_gun`, `donem_gun`, `kismi` verir (seçilen aralığın ilk ve son dönemi kısmi
  olabilir).
- `comparable_extremes(dönemler, metrik)`: kısmi olmayan dönemler arasında gerçek min/max (eşitlikte hepsi);
  2'den az dönem veya tüm değerler eşitse boş.
- `period_point_details(dönemler, i, metrik)`: gerçek ciro/adet/işlem + önceki döneme göre değişim; önceki
  veya mevcut dönem kısmiyse ya da önceki değer 0 ise değişim hesaplanmaz, neden yazılır (sıfıra bölme yok).
- `mascot_mood`: max → "happy", min → "sad", aksi/kısmi → "calm".
- Test: `test_chart_insights.py` (gerçek veri: max Temmuz 2021, min Şubat 2022; Mart 2023 kısmi → sakin;
  tek gözlem, eşit değerler, sıfır önceki dönem, özel aralıkta baş/son kısmi dönem).

---
Arayüz bağımsızlığı: A1–A18 saf fonksiyonlardır (girdi → çıktı); konsol menüsü ve PySide6 arayüzü bu
fonksiyonları çağırır, iş kuralı tekrar etmez.
