# 📊 FitSmart — Dataset Nutrisi & 100 Kuliner Khas Nusantara

Folder `data/` memuat dataset tabel gizi (`nutrition.csv`), manifest **100 label makanan khas Indonesia** (`dataset_100_manifest.json`), laporan kepatuhan `robots.txt` (`robots_audit_report.json`), serta seluruh *Jupyter Notebook* analitik dan rekayasa fitur FitSmart.

## 📖 Berkas Utama
- `nutrition.csv` — Database komposisi gizi per 100g (kalori, protein, lemak, karbohidrat) mencakup 1.420+ pangan Indonesia termasuk seluruh 100 label makanan khas Nusantara pada model AI.
- `dataset_100_manifest.json` — Ringkasan 100 kelas makanan khas Indonesia + kelas penolak `bukan_makanan_nusantara`, jumlah sampel gambar, dan pemetaan makronutrisi.
- `robots_audit_report.json` — Bukti audit kepatuhan `robots.txt` dan kebijakan *AI-training opt-out* pada setiap domain sumber gambar.
- `Dataset_FitSmart.ipynb` — Pipeline kurasi dataset 100 label Nusantara & *Smart Matching* nutrisi.
- `FitSmart_EDA.ipynb` — *Exploratory Data Analysis* & *Feature Engineering* (BMR, TDEE, *Nutrient Density Score*).
- `ab_testing.ipynb` — Evaluasi statistik *Welch's Independent T-Test* untuk dampak rekomendasi FitSmart.
