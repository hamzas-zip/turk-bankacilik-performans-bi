# Tableau Raporları, Dashboard'lar, Lejantlar ve Hikaye Rehberi — Türk Bankacılık BI

## 1. Çalışma Kitabı Mimarisi (`turk_bankacilik_performans.twbx`)

Çalışma kitabı **9 Rapor Sayfası (Worksheet)**, **2 Etkileşimli Dashboard** ve **5 Adımlı Yönetici Hikayesi (Tableau Story)** içerir:

### A. Dashboard 1: `Bankacilik Yonetici Komuta Paneli` (`1366 x 860`)
- **Üst KPI Kartları (4 Adet BAN):**
  1. `KPI_Toplam_Net_Kar`: Seçili dönemlerde 6 büyük bankanın ürettiği toplam tekil çeyreklik net kâr (`Milyar TL`).
  2. `KPI_Ortalama_ROE`: Yıllıklandırılmış ortalama özkaynak kârlılığı (`%`).
  3. `KPI_Komisyon_OPEX`: Net ücret ve komisyon gelirlerinin faaliyet giderlerini karşılama oranı (`%`).
  4. `KPI_Stres_Sonrasi_Kar`: Parametre şoku sonrası simüle edilen net kâr (`Milyar TL`).
- **Ana Analitik Grafikler ve Lejantlar (Okuma Rehberi):**
  1. **`Banka_Net_Kar_ve_ROE_Siralamasi` (Yatay Sıralı Çubuk Grafik):**
     - **X Ekseni (Uzunluk):** Tekil çeyreklik net dönem kârı (`Milyar TL`).
     - **Renk Lejantı:** Yıllıklandırılmış `ROE (%)`. Koyu lacivert/yeşil tonlar özkaynağını en verimli kullanan bankaları, açık gri/kehribar tonlar aktif büyüklüğüne kıyasla düşük ROE üreten bankaları gösterir.
  2. **`Ceyreklik_ROE_ve_Tahmin_Trendi` (Çoklu Zaman Serisi Çizgi Grafik):**
     - **X Ekseni:** `2023-Q1` – `2026-Q3` gerçekleşen KAP dönemleri + `2026-Q4E` (`HuberRegressor` sönümlü regresyon tahmini).
     - **Renk Lejantı:** Her çizgi rengi 6 büyük bankadan birini temsil eder; para politikası sıkılaşma ve gevşeme döngülerinde hangi bankanın pozitif ayrıştığını gösterir.
  3. **`Likidite_ve_Komisyon_Konumlandirma` (Dört Kadranlı Balon / Dağılım Haritası):**
     - **X Ekseni:** `Kredi / Mevduat Oranı (%)` — `%100`'ün altı mevduatla kendi kredisini fonlayabilen likit yapıyı gösterir.
     - **Y Ekseni:** `Komisyon / OPEX Karşılama Oranı (%)` — `%100` eşiğinin üzerindeki bankalar şube/personel giderlerini tamamen komisyon gelirleriyle finanse eder.
     - **Balon Boyutu Lejantı:** `Toplam Aktifler (Milyar TL)`.
     - **Renk Lejantı:** `Sermaye Grubu` (`Özel Mevduat` vs `Kamu Mevduat`).
  4. **`Kredi_Risk_Maliyeti_Matrisi` (Dönemsel Isı Haritası / Square Matrix):**
     - **Satırlar / Sütunlar:** Banka × Çeyrek Dönem.
     - **Hücre Rengi ve Etiketi:** `Cost of Risk (bps)` = `40.000 * Çeyreklik Karşılık Gideri / Toplam Krediler`. Koyu renkli hücreler (`>300 bps`) ilgili çeyrekte takipteki kredi/karşılık artışını işaret eder.

---

### B. Dashboard 2: `Faiz ve Karsilik Stres Simulatoru` (Karar Mekanizması)
Kullanıcının Tableau Public tarayıcısı üzerinden canlı değiştirebildiği **2 What-If Parametresi** içerir:
- **`[Parameter 1]` — Fonlama Faiz Şoku (bps):** `-300 bps` ile `+500 bps` arası (`25 bps` adımlı). Mevduatın kredilerden daha hızlı yeniden fiyatlanması nedeniyle ilk çeyrekte oluşan vade uyumsuzluğu (repricing gap) maliyetini simüle eder.
- **`[Parameter 2]` — Kredi Karşılık Artış Şoku (%):** `%0` ile `%100` arası (`%5` adımlı). Tahsili gecikmiş alacak geçişlerinde ayrılacak ek karşılığın vergi sonrası net kâr etkisini hesaplar.

#### Kullanılan Tableau Calculated Fields & LOD Formülleri
```tableau
// 1. Stres Sonrası Net Kâr (Milyar TL)
SUM([q_net_profit_bn])
- (SUM([total_deposits_bn]) * ([Parameters].[Parameter 1] / 10000.0) * 0.25 * 0.35)
- (SUM([q_provisions_bn]) * ([Parameters].[Parameter 2] / 100.0) * 0.75)

// 2. Stres Sonrası Yıllıklandırılmış ROE (%)
400.0 * [Calc_Stres_Net_Kar] / NULLIF(SUM([total_equity_bn]), 0)

// 3. LOD 6 Büyük Banka İçinde Aktif Pazar Payı (%)
100.0 * SUM([total_assets_bn]) / SUM({FIXED [period_code] : SUM([total_assets_bn])})
```

---

### C. Yönetici Hikayesi (Tableau Story): `Turk Bankaciligi Karlilik Hikayesi`
Üstteki sekme çubuğundan açılan 5 adımlı sunum akışı:
1. **Genel Görünüm:** 6 büyük bankanın aktif ölçeği, tekil çeyreklik net kârı ve ROE dengesi.
2. **Yapısal Ayrışma:** Özel bankaların komisyonla OPEX karşılama gücü ile kamu bankalarının aktif ölçeği karşılaştırması.
3. **Para Politikası Geçişkenliği:** `2023-Q1` – `2026-Q4E` ROE döngüsü ve model tahmini.
4. **Kredi Kalitesi İzleme:** Dönemsel `Cost of Risk (bps)` yoğunluk matrisi.
5. **Karar Simülasyonu:** Fonlama faizi ve karşılık şoku altında banka bazlı kâr dayanıklılık testi.
