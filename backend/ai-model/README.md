# FitSmart AI Model (100 Makanan Khas Nusantara + Deteksi Non-Nusantara)

Folder ini digunakan oleh backend FitSmart untuk analisis foto makanan secara *real-time* menggunakan TensorFlow/Keras.

## Arsitektur & Cakupan Kelas
- **100 Label Makanan Khas Indonesia (Nusantara)**: mencakup hidangan utama, sup/soto, olahan nasi & mie, sayur/lauk, serta jajanan pasar dari Aceh hingga Papua.
- **Deteksi Makanan Luar Negeri (3-Layer OOD Guard)**:
  1. Kelas penolak eksplisit `bukan_makanan_nusantara` yang dilatih pada beragam hidangan internasional (*pizza*, *spaghetti*, *hamburger*, *sushi*, *ramen*, *tacos*, *lasagna*, *steak*, *croissant*, *french fries*, dll.).
  2. Ambang batas probabilitas terkalibrasi (`ood_thresholds`).
  3. Penjaga entropi Shannon ternormalisasi & keyakinan minimum Nusantara -> menghasilkan output **`Bukan Makanan Khas Nusantara`** tanpa memberikan estimasi nutrisi yang menyesatkan.
- **Backbone**: `Rescaling([-1, 1])` + `MobileNetV2` (ImageNet) + Custom Layer `ChannelAttention` (Squeeze-and-Excitation) + Custom Loss `FocalLoss`.

## Struktur File
- `model/fitsmart_model.keras` — Bobot & arsitektur model terlatih.
- `model/class_mapping.json` — Mapping 100 label kuliner Nusantara, label tampilan, asal daerah, nutrisi per 100g, serta konfigurasi OOD.
- `model/eval_metrics.json` — Metrik evaluasi validasi & tingkat penolakan makanan luar negeri.
- `inference.py` — Script CLI inference yang dipanggil backend Node.js.
- `FitSmart_AI_Model.ipynb` — Notebook pelatihan, evaluasi, dan pengujian visual model.

## Instalasi & Uji Manual
```bash
cd backend
python -m pip install -r ai-model/requirements.txt
python ai-model/inference.py \
  --model ai-model/model/fitsmart_model.keras \
  --mapping ai-model/model/class_mapping.json \
  --image path/ke/foto.jpg \
  --top-k 3
```
