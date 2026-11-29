# Veri Kaynağı

Erişim tarihi: **2026-11-27** (Kaggle API, kimlik doğrulamasız genel indirme uç noktası).

## 1. Birincil aday: Customer Shopping Dataset – Retail Sales Data

| Özellik | Değer | Doğrulama |
|---|---|---|
| Yayıncı | Mehmet Tahir Aslan (`mehmettahiraslan`) | Kaggle API metadata |
| Bağlantı | https://www.kaggle.com/datasets/mehmettahiraslan/customer-shopping-dataset | — |
| Lisans | **CC0: Public Domain** (yeniden dağıtım ve değiştirme serbest, atıf zorunlu değil ama akademik olarak yapılacak) | Kaggle API `licenseName` |
| Sürüm | v2, "Data Update 2023/03/09", oluşturma 2023-03-09T07:44:35Z | Kaggle API `versions` |
| İndirilen arşiv | `data/raw/customer-shopping-dataset_v2.zip` — 1.712.272 bayt | `ls` |
| Arşiv SHA-256 | `792cf353104182bb28da57d1b490d77eec7e9bfd1c30c68ed64ad3ac4a5be103` | `sha256sum` |
| Veri dosyası | `data/raw/customer_shopping_data.csv` — 7.541.854 bayt (metadata `totalBytes` ile aynı) | `ls`, metadata |
| CSV SHA-256 | `f14b3afbbac8cf1d373e15c8848a9558a3ea8dffd06c02664d7cd47285edbafd` | `sha256sum` |
| Metadata kopyası | `data/raw/kaggle_metadata.json` | — |
| Kayıt / sütun | **99.457 / 10** | `scripts/audit_raw_data.py` |
| Tarih aralığı | **2021-01-01 – 2023-03-08** (797 gün, her gün en az bir kayıt) | denetim scripti |
| Para birimi | Kaynağa göre Türk lirası (TL). Veriden bağımsız olarak doğrulanamaz. | açıklama metni |
| Kodlama | Saf ASCII (0 adet >127 bayt), BOM yok, CRLF satır sonu | denetim scripti |

### Üretim yöntemi ve güvenilirlik

Kaynak açıklaması verinin "İstanbul'daki 10 AVM'den toplandığını" söyler; **toplama yöntemi, işletme adı veya
anonimleştirme süreci belirtilmemiştir.** Verinin gerçek işletme kaydı olduğu **doğrulanamamıştır** ve
projede böyle bir iddiada bulunulmayacaktır. Aşağıdaki ölçülebilir bulgular verinin simüle/sentetik
olduğuna işaret eder (kanıt: `outputs/reports/raw_audit.json`):

1. Her kategoride birim fiyat 26 ay boyunca **tek bir değerdir** (ör. Giyim her zaman 300,08 TL). 2021–2023
   Türkiye enflasyon ortamında gerçek fiyatların sabit kalması beklenmez.
2. `quantity` 1–5 arasında neredeyse eşit dağılmıştır (19.723–20.149 kayıt/değer).
3. 99.457 kaydın tamamında `customer_id` benzersizdir; 26 ayda tekrar eden müşteri yoktur.
4. Aylık kayıt sayıları düz bir seridir (Şubat hariç 3.670–3.984), mevsimsellik yoktur.
5. Her fatura tek satır / tek kategoridir; sepet yapısı yoktur.

**Sonuç:** Veri "gerçekçi örnek veri" olarak sınıflandırılmalıdır; yönerge gerçek veri zorunluluğu getirmez
("Gerçek veri kullanılması zorunlu değildir…", python 3.docx, Bölüm 10).

### Kapsam uygunluğu

| Proje ihtiyacı (kabul edilen öneri) | Veri setinde var mı? |
|---|---|
| Ürün kodu / ürün adı (SKU) | **Hayır.** Yalnızca 8 kategori. |
| Satış adedi | Evet (`quantity`) |
| Birim fiyat | Dolaylı: `price / quantity` (bkz. fiyat semantiği) |
| Satış tarihi | Evet (`invoice_date`, gün/ay/yıl) |
| Mevcut stok, kritik eşik | **Hayır** → sentetik üretim gerekir |
| Küçük işletme (kırtasiye) ölçeği | **Hayır.** 10 AVM, 8 genel kategori, kırtasiye yok |

Kategori kayıtlarını "temsili ürünlere" bölmek **gerçek ürün düzeyinde analiz değildir**; ürün adları uydurulmuş
olurdu. **Karar (K-1, K-2):** analiz 8 kategori düzeyinde, tüm 10 AVM ile yapılır; ürün adı/SKU üretilmez.
Stok AVM + kategori düzeyinde sentetik ve temsilîdir. Öneriden farklılıklar: `SCOPE_CHANGES.md`.

## 2. Araştırılan alternatifler (indirilmedi, yalnızca Kaggle metadata incelendi)

| Veri seti | Lisans | Artı | Eksi / risk |
|---|---|---|---|
| `berkayalan/retail-sales-data` — "Turkish retail company", 2017–2019 | CC0 | Gerçek `product_id`, günlük satış adedi, ciro, fiyat ve **gün sonu stok** alanları var | ~1,06 GB; ürün adı yok (yalnızca ID + hiyerarşi); para birimi belirtilmemiş; kaynak şirket doğrulanamıyor |
| `omercolakoglu/turkish-market-sales-dataset-with-9000items` | **Unknown** | 9.000+ Türkçe ürün adı, kategoriler, TL | Açıklamada "All the data was artificial" yazıyor; lisans belirsiz → yeniden dağıtım riski; tek XLSX ~106 MB |
| `umuttuygurr/e-commerce-customer-behavior-and-sales-analysis-tr` | CC0 | TL `Unit_Price`, `Quantity` | Yalnızca 8 kategori, ürün kimliği yok (aynı sorun) |
| `edanurkoyun/turkish-retail-shopping-basket-data` | CC BY 4.0 | Türkçe sepet verisi | 44 KB, fiyat/adet içeriği doğrulanmadı |

Yukarıdaki alternatiflerin hiçbiri indirilmediği için içerik iddiaları **yalnızca yayıncı açıklamasına** dayanır.

## 3. Resmî indirme adımı (yeniden üretmek için)

```
curl -L -o data/raw/customer-shopping-dataset_v2.zip ^
  https://www.kaggle.com/api/v1/datasets/download/mehmettahiraslan/customer-shopping-dataset
```
İndirilen arşivin SHA-256 değeri yukarıdakiyle karşılaştırılmalıdır. Kaggle ileride kimlik doğrulaması
isterse: Kaggle hesabı → Settings → API → `kaggle.json` → `kaggle datasets download -d …`.
