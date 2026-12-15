# Türk Bankacılık Performans, Kârlılık ve Stres Komuta Merkezi (Tableau BI Ürünü)

Bu proje, Borsa İstanbul'da işlem gören Türkiye'nin en büyük 6 mevduat bankasının (**Garanti BBVA `GARAN`, Akbank `AKBNK`, Türkiye İş Bankası `ISCTR`, Yapı Kredi `YKBNK`, VakıfBank `VAKBN`, Halkbank `HALKB`**) resmi **KAP / UFRS** çeyreklik mali tabloları (`2023-Q1` – `2026-Q3`, toplam `18.432` doğrulanmış bilanço ve gelir tablosu kalemi) üzerine kurulmuş uçtan uca bir İş Zekası (BI) ve stres testi ürünüdür.

---

## 1. Ne İçin ve Neden Yapıldı? (İş Problemi)

Bankacılık sektöründe yüzeysel raporlar genellikle iki kritik hataya düşer:
1. KAP gelir tabloları yıl içi **kümülatif** (`3A`, `6A`, `9A`, `12A`) açıklandığı için ayrıştırma yapılmadığında yıl sonu çeyrekleri olduğundan büyük görünür. Bu projede `dbt` katmanı tüm gelir/gider kalemlerini **tekil çeyreklik (`Q1, Q2, Q3, Q4`)** tutarlara ayrıştırır.
2. Yüksek faiz dönemlerinde bankaların sadece manşet Net Faiz Gelirine bakmak yanıltıcıdır; çünkü döviz likiditesi için yapılan swap işlemlerinin maliyeti **Türev Finansal İşlemler Kâr/Zararı (`3CCB`)** kaleminde muhasebeleşir. Bu nedenle veri ambarında hem **Swap Düzeltilmiş Net Faiz Marjı**, hem de faiz dışı dayanıklılığı ölçen **Net Ücret & Komisyonların Faaliyet Giderlerini (OPEX) Karşılama Oranı** modellenmiştir.

---

## 2. Gerçek Veriden Çıkan Temel Bulgular ve Hikaye (`2026-Q3` İtibarıyla)

1. **Özel Bankalarda Komisyon Tamponu:** `2026-Q3` tekil çeyrek verilerinde **Garanti BBVA (`33,49 Milyar TL` net kâr, `%26,60` yıllıklandırılmış ROE)** net ücret ve komisyon gelirleriyle tüm faaliyet giderlerinin **`%152,25`'ini**, **Akbank (`11,60 Milyar TL` net kâr)** ise **`%146,56`'sını** tek başına karşılamaktadır. Bu yapı, mevduat maliyetinin yükseldiği çeyreklerde özel bankalara güçlü bir kârlılık tamponu sağlar.
2. **Kamu Bankalarında Ölçek vs Marj Dengesi:** **VakıfBank (`6.235,11 Milyar TL` aktif)** 6 büyük banka içinde en yüksek aktif ölçeğine ve `%17,39` ROE seviyesine ulaşırken, **Halkbank (`5.108,50 Milyar TL` aktif)** `%64,78` kredi/mevduat oranı ve `%95,32` komisyon/OPEX karşılama oranıyla fonlama maliyeti değişimlerine daha duyarlı bir profil çizmektedir.
3. **Kredi Risk Maliyeti (`Cost of Risk`) Ayrışması:** `2026-Q3` döneminde kredi karşılık yükü (`Cost of Risk`) **Garanti BBVA (`434 bps`)** ve **Yapı Kredi (`340 bps`)** tarafında ihtiyatlı karşılık politikasıyla yukarıda seyrederken, **Akbank (`209 bps`)** ve **Halkbank (`153 bps`)** daha düşük karşılık gideri yazmıştır.

---

## 3. Ürün Teslim Dosyaları (Tableau & Veri Ambarı)

- **Hazır Tableau Paketli Çalışma Kitabı (`.twbx`):** [turk_bankacilik_performans.twbx](file:///c:/Users/hamzas/Desktop/portfolio/turk-bankacilik-performans-bi/tableau/turk_bankacilik_performans.twbx) *(Veri özütü `.hyper` içinde gömülüdür; Tableau Public Desktop ile çift tıklayıp doğrudan açılır).*
- **Açık XML Tableau Çalışma Kitabı (`.twb`):** [turk_bankacilik_performans.twb](file:///c:/Users/hamzas/Desktop/portfolio/turk-bankacilik-performans-bi/tableau/turk_bankacilik_performans.twb)
- **Kurumsal Renk Paleti:** [Preferences.tps](file:///c:/Users/hamzas/Desktop/portfolio/turk-bankacilik-performans-bi/tableau/Preferences.tps)
- **Yıldız Şema Excel Paketi (`.xlsx`):** [turk_bankacilik_performans_star_schema.xlsx](file:///c:/Users/hamzas/Desktop/portfolio/turk-bankacilik-performans-bi/data/tableau_exports/turk_bankacilik_performans_star_schema.xlsx) (`00_Veri_Sozlugu`, `01_Ana_Analitik_Tablo`, `dim_bank`, `dim_period`, `fct_bank_quarterly_kpis`)
- **Detaylı Rapor, Dashboard, Lejant ve Formül Kılavuzu:** [RAPOR_DASHBOARD_VE_HIKAYE_REHBERI.md](file:///c:/Users/hamzas/Desktop/portfolio/turk-bankacilik-performans-bi/tableau/RAPOR_DASHBOARD_VE_HIKAYE_REHBERI.md)

---

## 4. Kurulum, Yeniden Üretim ve Tableau Public Yayını

```powershell
# 1. Canlı KAP UFRS verisini çek
..\.venv\Scripts\python.exe ingestion\fetch_kap_banks.py

# 2. dbt yıldız şema modellerini ve veri kalite testlerini çalıştır
cd warehouse
..\..\.venv\Scripts\dbt.exe build --profiles-dir .
cd ..

# 3. 2026-Q4E AI tahminlerini hesapla ve Tableau .twbx / .xlsx paketini üret
..\.venv\Scripts\python.exe analytics_ai\build_banking_product.py
```

**Tableau Public'te Yayınlama:**
1. Tableau Desktop Public Edition ile `tableau/turk_bankacilik_performans.twbx` dosyasını açın.
2. Üst menüden **File > Save to Tableau Public As...** seçeneğine tıklayıp çalışma kitabını profilinize kaydedin.
3. Günlük otomatik güncelleme isterseniz `data/tableau_exports/turk_bankacilik_performans_master.csv` dosyasını Google E-Tablolar'a yükleyip Tableau'da **Google Drive** bağlacıyla bağlayın (Tableau Public her 24 saatte bir veriyi otomatik yeniler).
