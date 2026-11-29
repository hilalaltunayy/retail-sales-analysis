# Veri Kalitesi Raporu

Üretim: `python scripts/audit_raw_data.py` → `outputs/reports/raw_audit.json`
ve `python scripts/build_processed_data.py` → `outputs/reports/cleaning_log.json` (2026-11-27).
Aşağıdaki bütün sayılar bu iki JSON dosyasından alınmıştır.

## 1. Özet

| Metrik | Temizlik öncesi (ham) | Temizlik sonrası |
|---|---|---|
| Kayıt | 99.457 | 99.457 |
| Sütun | 10 | 8 |
| Karantina | — | 0 |
| Toplam satış adedi | 298.712 | 298.712 |
| Toplam ciro (Σ satır tutarı) | 68.551.365,91 TL (6.855.136.591 kuruş) | aynı |
| Veri kaybı | — | **0 kayıt.** Yalnızca 4 demografik/ödeme sütunu bilinçli olarak taşınmadı |

## 2. Şema ve tipler

Sütunlar beklenen 10 sütunla birebir aynı ve aynı sırada. Tüm hücreler `str` olarak okunur
(`dtype=str, keep_default_na=False`) — pandas'ın sessiz tip tahmini ve "NA" dönüşümü devre dışı.

| Kontrol | Sonuç |
|---|---|
| Boş string hücre | 0 (tüm sütunlar) |
| Baş/son whitespace | 0 |
| NA benzeri token (`nan`, `NULL`, `-` …) | 0 |
| Sayıya çevrilemeyen `quantity`/`price`/`age` | 0 / 0 / 0 |
| Tam sayı olmayan `quantity` | 0 |
| Sıfır/negatif `quantity` / `price` | 0 / 0 |
| `price` ondalık basamak sayısı (maks.) | 2 |
| `invoice_no` biçimi `I` + 6 rakam | 99.457 / 99.457 |
| `age` 18–100 aralığında | 99.457 (gerçek aralık 18–69) |

## 3. Duplicate analizi

| Kontrol | Sayı | Yorum |
|---|---|---|
| Tam satır kopyası | 0 | Veri kopyalanması yok |
| `invoice_no` tekrarı | 0 | `invoice_no` birincil anahtar olarak kullanılabilir |
| `customer_id` tekrarı | 0 | Kaynakta "her işleme benzersiz atanır" denmiş; gerçek müşteri kimliği değil |
| Kimlikler hariç aynı içerik | 147 | Farklı fatura numaralı **meşru ayrı işlemler**: alan değer uzayı küçük (8 kategori × 5 adet × 10 AVM × 797 gün × yaş/cinsiyet/ödeme). Silinmedi |
| Kimlikler + demografi hariç aynı | 23.956 | Aynı gün, aynı AVM'de aynı kategori/adet — doğal tekrar. Silinmedi |

## 4. Tarih

- Biçim: `G/A/YYYY`, sıfır dolgusu tutarsız (61.720 kayıt `GG/AA/YYYY`, diğerleri tek haneli).
- Gün/ay sırası kanıtı: 1. parça 59.428 kayıtta >12, 2. parça **hiçbir kayıtta** >12 değil → `%d/%m/%Y`.
- Geçersiz tarih: 0. Aralık 2021-01-01 – 2023-03-08; 797 takvim gününün 797'sinde kayıt var.
- Yıllar: 2021 → 45.382, 2022 → 45.551, 2023 → 8.524 (yalnızca 1 Ocak – 8 Mart; **2023 kısmi yıldır**,
  yıllık karşılaştırmalarda bu not edilmelidir). Mart 2023 sadece 8 gün (970 kayıt).

## 5. Dağılımlar ve aykırı değerler

- Kategori: Clothing 34.487, Cosmetics 15.097, Food & Beverage 14.776, Toys 10.087, Shoes 10.034,
  Souvenir 4.999, Technology 4.996, Books 4.981.
- AVM: 10 AVM (19.943 – 4.811 kayıt). Kategori × AVM: 80/80 hücre dolu.
- `quantity`: 1→19.767, 2→19.828, 3→20.149, 4→19.723, 5→19.990 (ort. 3,00; medyan 3).
- `price` (satır tutarı): min 5,23; medyan 203,30; ort. 689,26; maks. 5.250,00 TL.
- IQR yöntemi (genel) 5.024 kaydı "aykırı" işaretler (üst sınır 2.932,63 TL). Bunların tamamı Teknoloji ve
  Ayakkabı kategorilerinin yüksek adetli satırlarıdır ve `adet × kategori birim fiyatı` kuralına **tam
  uyar** → **olağan dışı fakat geçerli**. Kategori karışık bir dağılımda IQR yanıltıcıdır; hiçbir kayıt silinmedi.
- Hatalı kayıt ölçütü (karantina) ile aykırı değer ayrıdır: hatalı = kuralı ihlal eden (negatif, tarihsiz,
  bölünemeyen tutar…); aykırı = kurala uyan ama nadir olan.

## 6. Fiyat semantiği (KRİTİK)

Kaynak açıklama: *"price: Unit price … per unit in Turkish Liras"*. **Veri bu tanımla çelişir.**

| Kanıt | Sonuç |
|---|---|
| `price` kuruş değeri `quantity`'ye tam bölünüyor mu? | 99.457 / 99.457 evet |
| Kategori başına `price/quantity` farklı değer sayısı | **8 kategorinin hepsinde 1** |
| (kategori, adet) başına farklı `price` sayısı (maks.) | 1 |
| `price == quantity × kategori sabiti` | 99.457 / 99.457 |
| Örnek | Clothing: 1 adet → 300,08; 5 adet → 1.500,40 (= 5 × 300,08) |

Türetilen birim fiyatlar (TL): Books 15,15 · Clothing 300,08 · Cosmetics 40,66 · Food & Beverage 5,23 ·
Shoes 600,17 · Souvenir 11,73 · Technology 1.050,00 · Toys 35,84.

**Karar:** `price` = **satır toplam tutarı** (adet × birim fiyat). Kanıt tam ve istisnasızdır.

| Yorum | Ciro |
|---|---|
| A) `price` satır toplamı → Σ price | **68.551.365,91 TL** (doğru) |
| B) `price` birim fiyat → Σ price × quantity | 251.505.794,25 TL (**3,6689 kat şişirilmiş**, double-counting) |

Uygulanan dönüşüm: `satir_tutari_kurus = price × 100` (Decimal, float yok),
`birim_fiyat_kurus = satir_tutari_kurus / adet` (tam bölünme zorunlu; aksi karantina).

**Yuvarlama kuralı:** Tüm tutarlar tam sayı kuruş. Kaynakta kuruştan hassas değer yoktur; varsa hata sayılır
(yuvarlanmaz). Toplamlar kuruş toplamıdır; TL'ye yalnızca gösterimde çevrilir (`format_tl`).

## 7. Temizleme kuralları (sırasıyla)

| # | Kural | Etkilenen |
|---|---|---|
| 1 | Baş/son boşluk kırpma | 0 hücre |
| 2 | Tam satır kopyası → karantina | 0 |
| 3 | `invoice_no` tekrarı → karantina | 0 |
| 4 | Satır doğrulama (fatura biçimi, kategori listesi, adet > 0 tam sayı, tutar > 0 ve kuruş hassasiyeti, tutar adede bölünür, tarih `%d/%m/%Y` ve takvimde var, AVM boş değil) → ihlal karantina | 0 |
| 5 | Tarih → ISO `YYYY-AA-GG` | 99.457 |
| 6 | `price` → `satir_tutari_kurus` (int), `birim_fiyat_kurus` türetme | 99.457 |
| 7 | Türkçe kategori adı türetme (`Clothing` → `Giyim` …) | 99.457 |
| 8 | `customer_id`, `gender`, `age`, `payment_method` taşınmaz (amaç dışı kişisel/demografik veri) | 4 sütun |
| 9 | Sıralama: `tarih`, `fatura_no` (kararlı sıralama) | — |

Karantina dosyası her çalıştırmada üretilir (şu an yalnızca başlık satırı): `data/quarantine/karantina_kayitlari.csv`.

## 8. Tekrarlanabilirlik

İki ardışık çalıştırmada temiz dosya SHA-256 değeri aynı:
`fe2cc4c5f314f562f0179a91204721881d1d5bc63e51d16666706bc21753ded6`. Ham dosyanın SHA-256 değeri çalıştırma
öncesi ve sonrası aynı (`raw_unchanged_after_run: true`). Satır sonu `\n` sabitlenmiştir.

## 9. Encoding doğrulaması

| Kontrol | Sonuç |
|---|---|
| Ham dosya | ASCII (UTF-8 alt kümesi), BOM yok, mojibake işareti yok, U+FFFD yok |
| Temiz dosya | Geçerli UTF-8, BOM yok, 89.170 ASCII dışı bayt (Türkçe kategori adlarındaki ı, ş, ç, İ …), mojibake yok |
| CSV yaz → oku round-trip (temiz dosya) | Eşit |
| Türkçe örnek round-trip (UTF-8 ve UTF-8-SIG/`;`) | Geçti (`tests/test_encoding.py`) |
| Windows-1254 ile `₺` | Kodlanamıyor (UnicodeEncodeError) → UTF-8 zorunlu |
| Windows konsolu | Kod sayfası 857, Python `stdout` boru hattında cp1254 → scriptler `configure_utf8_stdout()` çağırır |

Kurallar: makine CSV'leri UTF-8 (BOM yok, `,` ayraç, `.` ondalık); Excel'e verilecek kullanıcı raporları
UTF-8-SIG (BOM'lu), `;` ayraç, `,` ondalık. `errors="ignore"/"replace"` kullanılmaz. Türkçe büyük/küçük harf
için `tr_upper`/`tr_lower` (I/ı, İ/i). Gerekirse NFC normalizasyonu (`normalize_nfc`).

**Geliştirme sırasında karşılaşılan hata:** İlk testte BOM'lu dosyanın `pandas.read_csv(encoding="utf-8")`
ile okunduğunda ilk başlığın `﻿` ile bozulacağı varsayıldı; test başarısız oldu, çünkü pandas BOM'u
atlıyor. Standart `csv` modülü ise atlamıyor. Test gerçek davranışa göre düzeltildi; kural: `csv`
modülüyle okunan kullanıcı dosyaları `utf-8-sig` ile açılır.

## 10. Sınırlılıklar

- Ürün kimliği/ürün adı yok; analiz en fazla 8 kategori düzeyinde gerçektir.
- Stok bilgisi yok (sentetik üretilecek).
- Fiyatlar zaman içinde sabit; fiyat değişimi/enflasyon analizi anlamsızdır.
- Veri muhtemelen simüle edilmiştir; gerçek işletme davranışı olarak yorumlanmamalıdır.
- 2023 yalnızca 67 gün içerir.
