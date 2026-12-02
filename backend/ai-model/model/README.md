# FitSmart AI Model Artifacts

Direktori ini menyimpan artefak produksi model klasifikasi makanan FitSmart:

- `fitsmart_model.keras` — Model TensorFlow Functional API (`MobileNetV2` + `ChannelAttention` + `FocalLoss`).
- `class_mapping.json` — Daftar **100 label makanan khas Indonesia** beserta nutrisi per 100g, asal daerah, dan konfigurasi penjaga OOD (`bukan_makanan_nusantara` -> `"Bukan Makanan Khas Nusantara"`).
- `eval_metrics.json` — Ringkasan metrik akurasi Top-1/Top-3/Top-5, F1-Score, MAE probabilitas, dan akurasi penolakan makanan luar negeri.

Endpoint backend yang menggunakan artefak ini:
```text
POST /api/photos
Content-Type: multipart/form-data
Authorization: Bearer <token>
field image=<file gambar>
```
