# Semarang Weather Intelligence

Prediksi cuaca berbasis Machine Learning untuk 16 kecamatan Kota Semarang.
Status: **Tahap 1-9 selesai** (data, ML, API, frontend React, peta, kalibrasi, prediksi multi-hari H+1..H+3, pembanding BMKG, peringatan dini BMKG, perkiraan jam hujan, versi Streamlit). Pembanding BMKG butuh kode adm4 yang Anda isi sendiri.

## Arsitektur

```
backend/
  ml/                      # pipeline ML, terpisah dari API
    config.py              # konstanta (variabel, ambang hujan, kelas)
    kecamatan.py           # 16 kecamatan + koordinat (perkiraan)
    ingest.py              # TAHAP 1: unduh data historis Open-Meteo -> data/raw/*.csv
    preprocessing.py       # TAHAP 2a: agregasi harian, fitur, target, time split
    train.py               # TAHAP 2b: training RF vs XGBoost, evaluasi, simpan model
    calibration.py         # TAHAP 5a: kalibrasi Platt untuk peluang hujan + tabel reliabilitas
  app/                     # TAHAP 3: API
    inference.py           # ambil data terbaru -> fitur -> prediksi (tanpa training ulang)
    main.py, db.py, models.py, config.py
    bmkg.py                # TAHAP 7: pembanding prakiraan BMKG
    nowcast.py             # TAHAP 8: peringatan dini BMKG (nowcast) + waktu berakhir
    rain_timing.py         # TAHAP 9: perkiraan jam hujan (mulai/berhenti) dari prakiraan per jam
    repository.py          # akses DB bersama (FastAPI & Streamlit)
  bmkg_adm4.json           # kode adm4 BMKG per kecamatan (ISI SENDIRI)
  streamlit_app.py         # TAHAP 7: UI Streamlit mandiri (tanpa FastAPI)
  artifacts/               # (dibuat saat training) *.joblib + metadata.json
  data/raw/                # (dibuat saat ingest) data mentah
frontend/                  # TAHAP 4: React + Tailwind v4 + Recharts (Vite)
  src/App.jsx              # layout, dropdown kecamatan
  src/components/          # Overview (kota), Detail (prediksi), WeatherChart, History, ModelPanel, Notice
docker-compose.yml         # PostgreSQL
```

## Instalasi

Prasyarat: Python 3.11+, Docker (untuk PostgreSQL), koneksi internet.

```bash
docker compose up -d db

cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

python -m ml.ingest      # unduh data 2015 s.d. ~6 hari lalu (16 kecamatan, beberapa menit)
python -m ml.train       # latih 24 model (4 tugas x 3 horizon x 2 algoritma); bisa belasan menit
                         # keduanya menampilkan kemajuan dan perkiraan waktu selesai (ETA)
uvicorn app.main:app --reload
```

Frontend (terminal lain, butuh Node.js 18+):

```bash
cd frontend
npm install
cp .env.example .env     # VITE_API_URL, default http://localhost:8000
npm run dev              # http://localhost:5173
```

Dokumentasi interaktif API: http://localhost:8000/docs
Setelah training ulang, restart uvicorn agar model baru dimuat.

## Prediksi multi-hari

Model dilatih terpisah per horizon (pendekatan *direct*): fitur sama (kondisi sampai hari lengkap terakhir t), target = hari t+1, t+2, t+3.
H+1 = hari lengkap terakhir + 1 (umumnya hari ini). Split waktu memakai jeda sebesar horizon terbesar (3 hari) agar hari target baris
train tidak jatuh di periode val/test. Evaluasi dilaporkan per horizon (panel evaluasi punya tombol H+1/H+2/H+3). Akurasi
umumnya turun di horizon jauh. Baseline "hari target sama seperti hari ini" makin lemah di horizon jauh, jadi mengalahkannya makin mudah;
lihat juga nilai absolut metrik.

**Jika sebelumnya Anda sudah menjalankan versi lama:** tabel `predictions` punya kolom baru (`horizon`) dan model lama tidak kompatibel.
Hapus tabel lama (`DROP TABLE predictions;` di psql) lalu jalankan ulang `python -m ml.train` dan restart API.

## Evaluasi model

`python -m ml.train` mencetak ringkasan dan menulis evaluasi lengkap ke `artifacts/metadata.json`
(juga tersedia lewat `GET /model/info`). Tidak ada angka akurasi yang di-hardcode di repo ini:
**angka hanya valid setelah Anda menjalankan training pada data asli.**

| Tugas | Model | Metrik |
|---|---|---|
| Kategori cuaca besok (4 kelas) | RF vs XGBoost | accuracy, precision/recall/F1 (macro & weighted), confusion matrix |
| Peluang hujan besok | RF vs XGBoost | accuracy, precision, recall, F1, ROC-AUC, Brier score |
| Suhu rata-rata besok | RF vs XGBoost | MAE, RMSE |
| Kelembapan rata-rata besok | RF vs XGBoost | MAE, RMSE |

Setiap tugas juga dibandingkan dengan **baseline naif** ("besok sama dengan hari ini"; klimatologi untuk
Brier). Model yang tidak mengalahkan baseline tidak layak dipakai, apa pun akurasinya.

Anti-leakage: target = hari t+1, fitur hanya dari hari <= t; split kronologis 70/15/15 (train/val/test) dengan
jeda 1 hari; model dipilih dari data validasi, test hanya untuk pelaporan; tanpa scaler yang di-fit pada seluruh data.

## Endpoint

| Endpoint | Fungsi |
|---|---|
| `GET /kecamatan` | daftar kecamatan + koordinat |
| `GET /predict/{slug}` | prediksi 1 kecamatan: kolom tingkat-atas = H+1, daftar `forecasts` = H+1..H+3 |
| `GET /predict` | prediksi semua kecamatan (untuk dashboard & peta) |
| `GET /weather/{slug}/recent?days=14` | observasi harian terbaru (untuk grafik) |
| `GET /compare/{slug}` | sandingkan prakiraan model dengan prakiraan BMKG (perlu kode adm4) |
| `GET /rain-timing/{slug}` | perkiraan jam hujan 48 jam ke depan: mulai, berhenti, durasi, intensitas |
| `GET /nowcast/{slug}` | peringatan dini BMKG untuk satu kecamatan, termasuk waktu mulai dan berakhir |
| `GET /nowcast` | ringkasan peringatan dini semua kecamatan (untuk lencana) |
| `GET /predictions/history?slug=&limit=` | riwayat prediksi dari PostgreSQL |
| `GET /model/info` | metadata & evaluasi model |

Jika model belum dilatih atau data terbaru tidak lengkap, respons berisi `"status": "model_not_ready"` atau
`"status": "data_unavailable"` beserta pesan, bukan angka perkiraan.

## Kalibrasi probabilitas hujan

Setelah model peluang hujan dipilih, `ml/calibration.py` memasang kalibrasi Platt (sigmoid). Kalibrator dilatih pada paruh
pertama data validasi, dipakai hanya jika Brier score DAN ECE sama-sama membaik pada paruh kedua validasi, dan data uji hanya untuk pelaporan.
Hasil (Brier dan ECE sebelum/sesudah, tabel reliabilitas) ada di `artifacts/metadata.json` bagian `evaluation.rain.calibration`
dan ditampilkan di panel evaluasi. Catatan: baris antar-kecamatan sangat mirip, jadi ukuran sampel efektif lebih kecil dari jumlah baris.

## Pembanding BMKG

`GET /compare/{slug}` menyandingkan prakiraan model dengan prakiraan BMKG (`api.bmkg.go.id/publik/prakiraan-cuaca?adm4=...`).
Skema respons diverifikasi dari contoh resmi BMKG: `data[0].cuaca` = daftar hari, tiap hari = daftar slot 3-jam
(`local_datetime`, `t`, `hu`, `weather_desc`, dst). Slot dirata-ratakan per tanggal lokal; hari dengan < 8 slot ditandai
"hari sebagian" dan tidak dibandingkan.

**Yang harus Anda isi:** `backend/bmkg_adm4.json`. API BMKG per **kelurahan/desa** (adm4), bukan per kecamatan, jadi pilih satu
kelurahan yang mewakili tiap kecamatan. Contoh di repo BMKG (31.71.01.1001) adalah Gambir, Jakarta, bukan Semarang. Awalan Kota
Semarang sepengetahuan saya 33.74; verifikasi kode lengkapnya di data.bmkg.go.id. Respons BMKG menyertakan nama kecamatan dan kota,
dan aplikasi menampilkan peringatan bila kode yang diisi bukan di Kota Semarang atau bukan di kecamatan yang dimaksud.

Catatan: ini perbandingan dua prakiraan, **bukan uji akurasi**. Definisi hujan berbeda (BMKG: ada slot bertuliskan hujan/petir;
model: peluang >= 50% untuk curah hujan harian >= 1 mm).

## Perkiraan jam hujan (kapan mulai dan berhenti)

`GET /rain-timing/{slug}` membaca prakiraan **per jam** Open-Meteo, lalu mengelompokkan jam-jam hujan (>= 0,2 mm/jam; jeda kering <= 1 jam
digabung) menjadi episode: waktu mulai, waktu berhenti, durasi, total mm, intensitas, dan peluang tertinggi. Hasilnya muncul sebagai kalimat
ringkas ("diperkirakan berhenti sekitar pukul ..."), tabel episode, dan grafik 24 jam.

**Penting:** ini berasal dari model cuaca numerik Open-Meteo, **bukan model ML harian kami**, jadi keduanya bisa tidak sejalan. Ketepatan jam
terbatas (anggap perkiraan kasar beberapa jam), terutama untuk hujan lokal sore hari. Belum ada evaluasi ketepatan jam hujan terhadap observasi.
Periksa dengan data langsung: `python -m app.rain_timing`.

## Peringatan dini BMKG (Nowcast): kapan mulai dan berakhir

`GET /nowcast/{slug}` membaca RSS `https://www.bmkg.go.id/alerts/nowcast/id`, mengambil detail CAP tiap item yang menyebut Jawa Tengah/Semarang,
lalu mencocokkannya dengan kecamatan: **polygon** (titik kecamatan di dalam area peringatan), **teks** (nama kecamatan disebut), atau
**teks_kota** (peringatan tanpa poligon yang menyebut Kota Semarang). Hasilnya menampilkan `effective` (mulai), `expires` (berakhir), dan sisa waktu.
Cache 5 menit. Tidak ada peringatan **bukan** jaminan tidak akan hujan.

**Belum diverifikasi dengan keluaran BMKG asli** (tidak ada contoh respons saat dibuat). Periksa dengan data langsung:

```bash
cd backend
python -m app.nowcast
```

Perintah ini mencetak item feed, peringatan yang terbaca, dan kecamatan yang terkena, serta menyimpan feed mentah ke `nowcast_debug_feed.xml`.
Jika hasilnya aneh, kirim file itu untuk menyesuaikan parser. Jika waktu di CAP tidak memuat zona (tanpa `+07:00`), diasumsikan WIB.

## Versi Streamlit

`backend/streamlit_app.py` adalah UI mandiri (tab Kota/peta, Detail kecamatan, Evaluasi model) yang memanggil modul inference langsung,
tanpa FastAPI. Riwayat prediksi hanya aktif bila `DATABASE_URL` (PostgreSQL) diset.

```bash
cd backend
pip install -r requirements.txt
streamlit run streamlit_app.py
```

**Deploy ke Streamlit Community Cloud (streamlit.io):**
1. Latih model di komputer Anda (`ml.ingest` lalu `ml.train`); Cloud tidak menjalankan training.
2. Hapus `backend/artifacts/` dari `.gitignore`, lalu commit file `artifacts/*.joblib` dan `metadata.json`. GitHub membatasi 100 MB per file;
   model Random Forest bisa besar. Jika terlalu besar, gunakan Git LFS atau kurangi `n_estimators` di `ml/train.py` lalu latih ulang.
3. Pin versi `scikit-learn` dan `xgboost` di `backend/requirements.txt` sama persis dengan yang tercatat di `metadata.json` (bagian `libraries`),
   karena file joblib tidak dijamin kompatibel antar-versi.
4. Di share.streamlit.io: pilih repo, main file `backend/streamlit_app.py`. Isi `bmkg_adm4.json` sebelum commit.
5. (Opsional) Secrets: `DATABASE_URL = "postgresql+psycopg://..."` untuk riwayat prediksi.

## Frontend

Peta persebaran (Leaflet, lingkaran per kecamatan berwarna menurut peluang hujan/suhu/kelembapan dengan skala warna tetap), dashboard kota (ringkasan 16 kecamatan), dropdown kecamatan, prediksi (kategori, peluang hujan, suhu,
kelembapan), grafik 14 hari (suhu/kelembapan/curah hujan), riwayat prediksi, dan panel evaluasi model dengan
perbandingan terhadap baseline. Jika API mengembalikan `data_unavailable` / `model_not_ready`, UI menampilkan
status tersebut, tidak ada angka pengganti. CORS API hanya mengizinkan `http://localhost:5173` (ubah di `backend/.env`).

## Keterbatasan (baca sebelum mengklaim apa pun)

1. **Resolusi data.** Open-Meteo historical memakai data reanalisis (grid kasar, kira-kira puluhan km), bukan
   observasi stasiun per kecamatan. Banyak kecamatan berbagi sel grid yang sama, jadi perbedaan antar-kecamatan
   kecil. Aplikasi ini belum bisa mengklaim prediksi hiperlokal.
2. **Selisih sumber.** Training memakai reanalisis; inference memakai data terbaru dari Forecast API Open-Meteo.
   Distribusinya bisa sedikit berbeda (training-serving skew).
3. **Horizon.** Prediksi H+1 s.d. H+3 dari hari lengkap terakhir (H+1 umumnya hari ini, berdasarkan data kemarin). Peta dan ringkasan kota memakai H+1.
4. **BMKG.** BMKG Open Data berisi prakiraan (bukan arsip historis), jadi tidak dipakai untuk training. Dipakai sebagai pembanding
   (lihat bagian Pembanding BMKG). Cek ketentuan penggunaan/atribusi BMKG sebelum dipublikasikan.
5. **Koordinat kecamatan** adalah perkiraan titik pusat; verifikasi dengan data batas administrasi resmi.
6. Ambang kategori hujan (`ml/config.py`) mengacu pada pola klasifikasi BMKG yang disederhanakan; sesuaikan bila perlu.
7. Atribusi: data cuaca oleh Open-Meteo.com (periksa lisensi untuk penggunaan di luar non-komersial).

## Roadmap

- Skor akurasi model vs BMKG terhadap observasi: simpan prakiraan keduanya tiap hari, lalu hitung MAE/Brier setelah observasi tersedia
- Ubin peta memakai server OpenStreetMap; untuk produksi/trafik tinggi gunakan penyedia ubin sendiri sesuai kebijakan OSM
