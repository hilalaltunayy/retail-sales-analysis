# Veri Sözlüğü

Köken etiketleri: **O** = orijinal (kaynaktan aynen), **T** = türetilmiş (kaynaktan deterministik hesap),
**S** = sentetik (seed=42 ile üretilmiş, gerçek değil), **V** = varsayım (elle belirlenen parametre).

## Temel kavramlar

| Kavram | Tanım | Alan |
|---|---|---|
| **Birim fiyat** | 1 adet kategori kaleminin satış anındaki fiyatı | `birim_fiyat_kurus`, `birim_fiyat` |
| **Satır (işlem) tutarı** | Bir satış satırının toplamı = adet × birim fiyat | `satir_tutari_kurus`; kaynakta `price` |
| **Satış miktarı** | Satılan adet toplamı (Σ adet) | `adet` |
| **İşlem sayısı** | Satış kaydı sayısı (satır sayısı) | `fatura_no` sayımı |
| **Ciro** | Σ satır tutarı (= Σ adet × birim fiyat) | hesaplanır, saklanmaz |

## 1. Ham dosya — `data/raw/customer_shopping_data.csv` (salt okunur)

| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| invoice_no | str | İşlem numarası | I138884 | — | Hayır | `^I\d{6}$`, benzersiz | O |
| customer_id | str | İşleme özgü müşteri numarası | C241288 | — | Hayır | `^C\d{6}$` | O (işlenmiş katmana taşınmaz) |
| gender | str | Cinsiyet | Female | — | Hayır | Female/Male | O (taşınmaz) |
| age | int | Yaş | 28 | yıl | Hayır | 18–69 gözlendi | O (taşınmaz) |
| category | str | Ürün kategorisi | Clothing | — | Hayır | 8 değerlik liste | O |
| quantity | int | Satılan adet | 5 | adet | Hayır | 1–5 gözlendi, > 0 | O |
| price | decimal | **Satır toplamı** (kaynak "unit price" diyor; veri ile çelişir, bkz. DATA_QUALITY_REPORT §6) | 1500.40 | TL | Hayır | > 0, 2 ondalık | O |
| payment_method | str | Ödeme yöntemi | Credit Card | — | Hayır | 3 değer | O (taşınmaz) |
| invoice_date | str | İşlem günü | 5/8/2022 | G/A/YYYY | Hayır | `%d/%m/%Y` | O |
| shopping_mall | str | AVM adı | Kanyon | — | Hayır | 10 değer | O |

## 2. İşlenmiş dosya — `data/processed/satis_islemleri.csv` (UTF-8, `,`, BOM yok)

| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| fatura_no | str | Birincil anahtar | I100473 | — | Hayır | benzersiz | O |
| tarih | date (ISO str) | İşlem tarihi | 2021-01-01 | YYYY-AA-GG | Hayır | geçerli takvim günü | T (biçim dönüşümü) |
| kategori_kaynak | str | Kaynak kategori adı | Books | — | Hayır | 8 değer | O |
| kategori | str | Türkçe kategori adı | Kitap | — | Hayır | 8 değer | T (sabit eşleme) |
| adet | int | Satış miktarı | 5 | adet | Hayır | > 0 | O |
| birim_fiyat_kurus | int | price/quantity | 1515 | kuruş | Hayır | > 0, tam bölünme | T |
| satir_tutari_kurus | int | price × 100 | 7575 | kuruş | Hayır | = adet × birim_fiyat_kurus | T |
| avm | str | Satış noktası | Mall of Istanbul | — | Hayır | boş değil | O |


## 3. Uygulama veri modeli (ONAYLI — K-1, K-2, K-3; üretim: `scripts/build_model_data.py`)

**Analiz birimi kategoridir.** Kaynakta ürün/SKU olmadığı için ürün adı veya ürün kodu üretilmedi.
Kabul edilen öneri şemasındaki `urunler.csv`'nin karşılığı `kategoriler.csv`'dir (bkz. `SCOPE_CHANGES.md`).
Tüm dosyalar UTF-8 (BOM yok), ayraç `,`, ondalık `.`; tutarlar TL metni (`300.08`), hesapta kuruşa çevrilir.

### `data/processed/kategoriler.csv` — 8 satır
| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| kategori_kodu | str | **PK.** Türkçe adın 3 harfli kısaltması (işletme kodu değil) | GYM | — | Hayır | benzersiz, 3 büyük harf | T |
| ad | str | Türkçe kategori adı | Giyim | — | Hayır | boş değil | T (sabit eşleme) |
| kaynak_ad | str | Kaynak veri setindeki ad | Clothing | — | Hayır | 8 değer | O |
| birim_fiyat | decimal str | Katalog (güncel) birim fiyatı = son satış tarihindeki birim fiyat | 300.08 | TL | Hayır | > 0, 2 ondalık | T |

Kodlar: AYK Ayakkabı · GYM Giyim · HDY Hediyelik Eşya · KTP Kitap · KZM Kozmetik · OYC Oyuncak ·
TKN Teknoloji · YIC Yiyecek ve İçecek.

### `data/processed/avmler.csv` — 10 satır
| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| avm_kodu | str | **PK.** Kaynak adların alfabetik sırasına göre numara | AVM05 | — | Hayır | `^AVM\d{2}$`, benzersiz | T |
| ad | str | AVM adı (kaynakta olduğu gibi, ör. "Istinye Park" — Türkçe karakter eklenmedi) | Kanyon | — | Hayır | 10 değer | O |

AVM01 Cevahir AVM · AVM02 Emaar Square Mall · AVM03 Forum Istanbul · AVM04 Istinye Park · AVM05 Kanyon ·
AVM06 Mall of Istanbul · AVM07 Metrocity · AVM08 Metropol AVM · AVM09 Viaport Outlet · AVM10 Zorlu Center.

### `data/processed/satislar.csv` — 99.457 satır
| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| satis_no | str | **PK.** Kaynak fatura numarası (izlenebilirlik) | I100473 | — | Hayır | benzersiz | O |
| tarih | date | Satış tarihi | 2021-01-01 | YYYY-AA-GG | Hayır | geçerli tarih | T |
| avm_kodu | str | **FK** → avmler | AVM06 | — | Hayır | avmler'de bulunmalı | T |
| kategori_kodu | str | **FK** → kategoriler | KTP | — | Hayır | kategoriler'de bulunmalı | T |
| adet | int | Satış miktarı | 5 | adet | Hayır | > 0 | O |
| birim_fiyat | decimal str | **Satış anındaki** birim fiyat (= kaynak price / quantity) | 15.15 | TL | Hayır | > 0 | T |

Ciro = Σ `adet × birim_fiyat` = Σ kaynak `price` (doğrulandı: 6.855.136.591 kuruş; double-counting yok).
Satış anındaki fiyatın ayrıca saklanması, katalog fiyatı değişse bile geçmiş cironun doğru kalmasını sağlar.

### `data/synthetic/stok_durumu.csv` — 80 satır (**SENTETİK**)
Her satır bir (AVM, kategori) stok noktasıdır. **AVM'ler arasında ortak stok havuzu varsayılmaz.**
Değerler temsilîdir; gerçek işletme stoklarını yansıtmaz.

| Alan | Tip | Açıklama | Örnek | Birim | Null | Geçerlilik | Köken |
|---|---|---|---|---|---|---|---|
| avm_kodu | str | **PK (birleşik) + FK** → avmler | AVM01 | — | Hayır | | T |
| kategori_kodu | str | **PK (birleşik) + FK** → kategoriler | KTP | — | Hayır | | T |
| stok_tarihi | date | Anlık stokun geçerli olduğu tarih (gün başı) | 2023-03-09 | — | Hayır | son satış + 1 gün | T |
| pencere_toplam_adet | int | Son 90 günde satılan adet | 55 | adet | Hayır | ≥ 0 | T (kaynak veri setindeki satışlardan) |
| pencere_satis_gunu | int | 90 günden kaçında satış oldu | 17 | gün | Hayır | 0–90 | T |
| ort_gunluk_talep | float | d̄ = pencere_toplam_adet / 90 (satışsız günler 0) — 4 ondalığa yuvarlanmış gösterim | 0.6111 | adet/gün | Hayır | ≥ 0 | T |
| talep_std | float | σ_d, günlük adetlerin örneklem std'si | 1.4197 | adet/gün | Hayır | ≥ 0 | T |
| tedarik_suresi_gun | int | L, kategoriye göre | 7 | gün | Hayır | > 0 | **V** |
| guvenlik_stogu | int | SS = ⌈z·σ·√L⌉ | 7 | adet | Hayır | ≥ 0, ≤ kritik_esik | T(V) |
| kritik_esik | int | Yeniden sipariş noktası ROP = ⌈d̄·L⌉ + SS | 12 | adet | Hayır | ≥ 0, ≤ hedef_stok | T(V) |
| hedef_stok | int | Sipariş-kadar seviye S = ⌈d̄·(L+R)⌉ + SS | 16 | adet | Hayır | ≥ kritik_esik | T(V) |
| mevcut_stok | int | stok_tarihi itibarıyla anlık stok | 12 | adet | Hayır | ≥ 0 | **S** |
| senaryo | str | Üretim senaryosu (şeffaflık için) | esik_esit | — | Hayır | 5 değer | **S** |

Hesaplanan (saklanmayan) alanlar: `durum` (Tükendi: stok = 0; Kritik: stok ≤ kritik_esik; Normal),
`onerilen_siparis` (kritik/tükenmişse hedef_stok − mevcut_stok, değilse 0).

### İlişki diyagramı

```mermaid
erDiagram
    KATEGORILER ||--o{ SATISLAR : "kategori_kodu"
    AVMLER ||--o{ SATISLAR : "avm_kodu"
    KATEGORILER ||--o{ STOK_DURUMU : "kategori_kodu"
    AVMLER ||--o{ STOK_DURUMU : "avm_kodu"
    STOK_DURUMU ||--o{ SATISLAR : "avm_kodu + kategori_kodu"
    KATEGORILER {
        str kategori_kodu PK
        str ad
        str kaynak_ad
        decimal birim_fiyat
    }
    AVMLER {
        str avm_kodu PK
        str ad
    }
    SATISLAR {
        str satis_no PK
        date tarih
        str avm_kodu FK
        str kategori_kodu FK
        int adet
        decimal birim_fiyat
    }
    STOK_DURUMU {
        str avm_kodu PK,FK
        str kategori_kodu PK,FK
        date stok_tarihi
        int kritik_esik
        int hedef_stok
        int mevcut_stok
    }
```

### Bütünlük kuralları (her üretimde `validate_model` ile denetlenir, ihlalde üretim durur)
| Kural | Sonuç (2026-11-27) |
|---|---|
| PK benzersiz ve boş değil (4 tablo, stokta birleşik anahtar) | 0 ihlal |
| `satislar.kategori_kodu` ⊆ kategoriler, `satislar.avm_kodu` ⊆ avmler | 0 eksik |
| Her satış (AVM, kategori) kombinasyonunun stok satırı var / her stok satırının satışı var | 0 / 0 |
| Kombinasyon sayısı | 80 / olası 10 × 8 = 80 |
| Join cardinality: satislar ⋈ kategoriler, ⋈ avmler, ⋈ stok_durumu, hepsi `validate="m:1"` | 99.457 → 99.457 satır |
| Stok: negatif yok, SS ≤ kritik_esik ≤ hedef_stok | 0 ihlal |
| Σ AVM cirosu = Σ kategori cirosu = Σ kombinasyon cirosu = toplam ciro = kaynak Σ price | eşit |
| Σ kombinasyon adedi = toplam adet = kaynak adet (298.712) | eşit |
| Σ `pencere_toplam_adet` = penceredeki tüm satış adedi (33.944) | eşit |

## 4. Uygulama içinde hesaplanan alanlar (saklanmaz; `src/data/loader.py`, `src/analysis/stock.py`)
| Alan | Tablo | Tip | Tanım | Köken |
|---|---|---|---|---|
| birim_fiyat_kurus | satislar | int | `birim_fiyat` TL metninin kuruşu (Decimal) | T |
| satir_tutari_kurus | satislar | int | adet × birim_fiyat_kurus (= kaynak `price` × 100) | T |
| kategori_adi / avm_adi | satislar, stok | str | kod → ad eşlemesi | T |
| durum | stok | str | 0 → Tükendi; 0 < stok ≤ kritik_esik → Kritik; aksi → Normal (birbirini dışlar) | T (sentetik girdiden) |
| onerilen_siparis | stok | int | stok ≤ kritik_esik ise hedef_stok − mevcut_stok, değilse 0 (adet; parasal değil) | T (sentetik girdiden) |
| mudahale | stok | bool | durum ≠ Normal | T |
| doluluk | stok | float | mevcut_stok / hedef_stok (arayüzdeki ilerleme çubuğu) | T |

| kombo | satislar | str | `avm_kodu|kategori_kodu` (arama sonucundaki AVM+kategori çiftleriyle vektörel süzme) | T |

Satış tablosu açılışta bir kez görüntü sırasına dizilir (tarih yeniden eskiye, aynı günde satış no artan);
analiz sonuçları sıradan bağımsızdır.

## 5. Kullanıcı rapor dosyaları (Aşama 3 yapısı; `src/reporting/exports.py`, `excel.py`, `service.py`)

**CSV** (`outputs/reports/*.csv`): UTF-8-SIG (BOM), ayraç `;`, ondalık `,`, binlik ayırıcı yok. Dosyada YALNIZ
tablo vardır: ilk satır başlık, her satırda aynı sütun sayısı, boş satır/indeks yok; gerekli yerlerde standart
`csv` tırnaklaması. Okuma: `pd.read_csv(yol, sep=";", decimal=",", encoding="utf-8-sig")`
(`exports.read_report_csv`).

| Dosya | Sütunlar (sıra sabit) |
|---|---|
| genel_satis_raporu.csv | Gösterge · Değer (sayı; TL'de 2 ondalık) · Birim (TL/adet/işlem/nokta) · Başlangıç (ISO) · Bitiş (ISO) |
| kategori_satis_raporu.csv | Kategori kodu · Kategori · Satılan adet · İşlem sayısı · Ciro (TL) · Ciro (kuruş) · Ciro payı (%) · Ortalama işlem tutarı (TL) |
| avm_satis_raporu.csv | AVM kodu · AVM · (diğerleri kategori raporu ile aynı) |
| kritik_stok_raporu.csv, stok_durum_raporu.csv | AVM · Kategori · Mevcut stok · Güvenlik stoğu · Kritik eşik · Hedef stok · Durum · Önerilen sipariş (adet) · Stok tarihi (ISO) |
| rapor_bilgisi.csv | Rapor · Dosya · Alan (Oluşturma zamanı / Filtre: … / Not) · Değer |

Para: "1572119,12" (Excel TR sayı olarak tanır); "Ciro (kuruş)" sütunu kayıpsız tam sayıdır. Yüzde sütunu
yüzde puanıdır (45,33).

**XLSX** (`satis_stok_raporlari.xlsx`, openpyxl): seçilen her rapor ayrı sayfa (Genel Satış, Kategori Satış,
AVM Satış, Kritik Stok, Stok Durumu) + "Rapor Bilgisi". Satır 1 başlık, satır 2 kapsam, satır 4 başlıklar,
satır 5'ten veri; birleşik hücre yalnız tablo üstünde; dondurulmuş bölme A5; AutoFilter; sayılar gerçek
sayı (`#,##0`, `#,##0.00 "₺"`, `0.0%`), tarihler gerçek tarih (`dd.mm.yyyy`); formül tabanlı satır bandı;
Durum için koşullu biçim (Kritik amber, Tükendi kırmızı). Excel kurulumu gerekmez.
