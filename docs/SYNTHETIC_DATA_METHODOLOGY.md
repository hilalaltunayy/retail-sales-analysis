# Sentetik Stok Verisi Metodolojisi

Kod: `src/data/synthetic_stock.py`, `src/data/model.py` · Üretim: `python -P scripts/build_model_data.py`
Çıktı: **`data/synthetic/stok_durumu.csv` (nihai, 80 satır)** · Rapor: `outputs/reports/model_integrity.json`

## 1. Neden gerekli?
Kaynak veri setinde stok, kritik eşik ve tedarik süresi bulunmaz. Kritik stok raporlaması bu alanlar olmadan
yapılamaz. Bu alanlar **gerçek değildir** ve **gerçek işletme stoklarını yansıtmaz**; kaynak veri setindeki satış
adetlerinden türetilen talep istatistiklerine dayanan, açıklanabilir kurallarla üretilmiştir.

## 2. Granülerlik: AVM + kategori (onaylı karar K-2)
- Veri setinde **10 AVM** ve **8 kategori** doğrulandı; **80 / 80** kombinasyonun hepsinde satış var.
- Her (AVM, kategori) ayrı bir stok noktasıdır. **AVM'ler ortak bir stok havuzu paylaşmaz**; talep, güvenlik
  stoğu, kritik eşik, hedef stok ve mevcut stok her kombinasyon için ayrı hesaplanır.
- Bileşik anahtar: (`avm_kodu`, `kategori_kodu`). Toplam görünüm (ör. kategori toplam stoğu) gerekirse
  kombinasyonların toplanmasıyla elde edilir; tek bir merkezi stok anlamına gelmez.

## 3. Alan kökenleri
| Alan | Köken |
|---|---|
| pencere_toplam_adet, pencere_satis_gunu, ort_gunluk_talep, talep_std | T — kaynak veri setindeki satışlardan |
| tedarik_suresi_gun, z, R | V — varsayım |
| guvenlik_stogu, kritik_esik, hedef_stok | T(V) — formül; varsayımlara bağlı, deterministik |
| senaryo, mevcut_stok | **S — sentetik**, seed 42 |

## 4. Zaman ilişkisi
- Satış dönemi 2021-01-01 – 2023-03-08. **Stok referans tarihi 2023-03-09** (son satış gününden sonraki gün başı).
- `mevcut_stok` bu tarihteki **anlık** stoktur. Geçmiş satışlar bu değerden **tekrar düşülmez**; geçmiş
  satışlar yalnız talep istatistiği için kullanılır.
- Talep penceresi: son 90 gün, 2022-12-09 – 2023-03-08 (tüm kombinasyonlar için aynı pencere).

## 5. Satış olmayan günler
Kaynak veride bir gün satış yoksa o gün için satır yoktur. Ortalama yalnız satış olan günler üzerinden
alınırsa talep şişer. Bu nedenle her kombinasyonun günlük serisi 90 günün tamamına genişletilir ve satışsız
günler **0 adet** olarak eklenir (`reindex(..., fill_value=0)`); std de bu 90 değerden hesaplanır.

Etkisi (gerçek veriden): kombinasyon başına satış olan gün sayısı **min 17, medyan 58, maks 90**.
Yalnız satış günleri kullanılsaydı ortalama talep medyanda **1,55 kat**, en kötü durumda **5,29 kat**
(Cevahir AVM – Kitap: 55 adet / 17 gün = 3,24 yerine doğru değer 55 / 90 = 0,61) şişecekti.
Test: `test_zero_sale_days_lower_the_mean`, `test_stock_table_per_mall_and_category`.

## 6. Formüller
```
d̄   = pencere_toplam_adet / 90
σ_d = 90 günlük adet serisinin örneklem std'si (ddof = 1)
SS  = ⌈ z · σ_d · √L ⌉                 güvenlik stoğu
ROP = ⌈ d̄ · L ⌉ + SS                   yeniden sipariş noktası = kritik_esik
S   = ⌈ d̄ · (L + R) ⌉ + SS             hedef stok (sipariş-kadar seviye)
```
Güvenlik stoğu (belirsizlik tamponu), yeniden sipariş eşiği (sipariş zamanı sınırı) ve hedef stok (sipariş
gelince ulaşılacak seviye) farklı kavramlardır. Hesaplar yuvarlanmamış d̄, σ ile yapılır; CSV'deki 4 ondalık
yalnız gösterimdir. `ceil` kullanılır: stok tam sayıdır ve yetersiz yerine fazla tutmak güvenli taraftır.

## 7. Parametreler
| Parametre | Değer | Gerekçe |
|---|---|---|
| seed | 42 | tekrarlanabilirlik |
| pencere | 90 gün | yakın dönem talebi; 90 gözlem |
| z | 1,65 | ≈ %95 hizmet düzeyi |
| R | 7 gün | haftalık sipariş verme varsayımı |
| L — Yiyecek ve İçecek (YIC) | 3 gün | bozulabilir, yakın tedarik |
| L — Kitap (KTP), Kozmetik (KZM) | 7 gün | yurt içi distribütör |
| L — Giyim (GYM), Ayakkabı (AYK), Oyuncak (OYC) | 10 gün | üretici/toptancı |
| L — Teknoloji (TKN), Hediyelik Eşya (HDY) | 14 gün | ithalat/uzak tedarik |

Tedarik süreleri gerçek tedarikçi verisine dayanmaz; aynı kategori için tüm AVM'lerde aynı varsayılmıştır.

## 8. Senaryolar ve `mevcut_stok`
Senaryo havuzu oranları: tükenmiş %10, kritik %20, eşiğe eşit %10, normal %50, yüksek %10
→ 80 kombinasyon için **8 / 16 / 8 / 40 / 8**. Havuz seed 42 ile karıştırılır (`rng.permutation`),
kombinasyonlar (avm_kodu, kategori_kodu) sırasıyla eşlenir.

| Senaryo | mevcut_stok |
|---|---|
| tukenmis | 0 |
| kritik | 1 … ROP−1 (rastgele) |
| esik_esit | ROP (eşitlik sınır testi) |
| normal | ROP+1 … S (rastgele) |
| yuksek | S+1 … 2S (rastgele) |

Durum kuralı: `mevcut_stok == 0` → **Tükendi**; `mevcut_stok <= kritik_esik` → **Kritik**; aksi → **Normal**.
Önerilen sipariş: kritik/tükenmiş ise `hedef_stok − mevcut_stok`, değilse 0.

Senaryo oranları bilinçli kurgudur (her durumun raporlarda ve testlerde görünmesi için); gerçek bir
stok dağılımını temsil etmez.

## 9. Örnek hesaplamalar (nihai dosyadan, elle doğrulandı)
**Cevahir AVM (AVM01) – Kitap (KTP):** 55 adet / 90 gün, 17 satış günü; d̄ = 0,6111; σ = 1,4197; L = 7
- SS = ⌈1,65 × 1,4197 × √7⌉ = ⌈6,20⌉ = **7**
- ROP = ⌈0,6111 × 7⌉ + 7 = ⌈4,28⌉ + 7 = **12**
- S = ⌈0,6111 × 14⌉ + 7 = ⌈8,56⌉ + 7 = **16**
- Senaryo esik_esit → stok 12 → 12 ≤ 12 → **Kritik**, önerilen sipariş 16 − 12 = **4**

**Cevahir AVM (AVM01) – Ayakkabı (AYK):** d̄ = 1,6889; σ = 2,3012; L = 10
- SS = ⌈12,01⌉ = 13; ROP = ⌈16,89⌉ + 13 = 30; S = ⌈28,71⌉ + 13 = 42; stok 40 → **Normal**

Birim test örneği: d̄ = 10, σ = 4, L = 4, R = 7 → SS 14, ROP 54, S 124.

## 10. Nihai üretim sonuçları (2026-11-27)
| Metrik | Değer |
|---|---|
| Stok satırı | 80 (10 AVM × 8 kategori) |
| Senaryo | esik_esit 8, kritik 16, normal 40, tukenmis 8, yuksek 8 |
| Durum | Kritik 24 (16 kritik + 8 eşik), Normal 48, Tükendi 8 |
| d̄ aralığı | 0,5667 (Viaport Outlet – Hediyelik Eşya) – 26,2222 (Mall of Istanbul – Giyim) adet/gün |
| kritik_esik aralığı | 12 – 319 |
| Penceredeki toplam adet | 33.944 (= Σ pencere_toplam_adet) |
| Tekrarlanabilirlik | iki ardışık çalıştırmada SHA-256 aynı: `ff72fad423d0…` |

## 11. Sınırlılıklar
- Talep normal dağılım varsayımıyla modellenir; az satan kombinasyonlarda talep kesikli/aralıklıdır
  (17 satış günü), bu varsayım zayıflar.
- Tedarik süreleri ve hizmet düzeyi varsayımdır; AVM'ye göre farklılaştırılmamıştır.
- AVM'ler arası transfer, raf ömrü, minimum sipariş miktarı modellenmez.
- Kaynak verinin kendisi muhtemelen simüle olduğundan talep istatistikleri de gerçek talebi temsil etmez.
- Stoklar temsilîdir; hiçbir AVM'nin gerçek stok bilgisi değildir.
