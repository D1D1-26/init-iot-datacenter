# Prototipe Deteksi Anomali Thermal & Daya — Kelompok INIT

Modul AI untuk proyek **Real-Time IoT Thermal and Power Anomaly Detection System with AI-Powered NOC Dashboard for Data Center Monitoring**.

Modul ini menerima data sensor dari setiap rak (suhu inlet, suhu outlet, dan daya), lalu menentukan apakah kondisinya normal. Kalau ada yang tidak beres, modul ini mengeluarkan **alert beserta alasannya dalam bahasa manusia**.

```
ESP32 / PDU ──► Laravel (simpan data) ──► API ini (POST /readings) ──► status + skor + alasan
                                                                        └─► kalau perlu: notifikasi teknisi
```

> 📖 Penjelasan lengkap (cara kerja, hasil evaluasi, integrasi Laravel, roadmap) ada di **[docs/DOKUMENTASI.md](docs/DOKUMENTASI.md)**.

---

## Hasil singkat

Diuji dengan 18 anomali buatan (6 jenis) pada data simulasi 3 rak selama 7 hari:

| Metode | Terdeteksi | Alarm palsu/hari | Rata-rata waktu deteksi |
|---|---|---|---|
| Threshold saja (cara konvensional) | 6/18 (33%) | 0 | 16,3 menit |
| **Hybrid: aturan + z-score + Isolation Forest (usulan)** | **18/18 (100%)** | **0** | **6,3 menit** |

Pada 5 data uji acak (termasuk yang di atas), hybrid selalu mendeteksi 18/18. Rata-rata alarm palsunya 0,2 per hari.

⚠️ **Catatan jujur:** angka ini berasal dari **data simulasi** yang relatif "bersih", dan sistem disetel dengan simulator yang sama. Ini bukan akurasi di lapangan. Dengan data sensor asli, hasilnya hampir pasti lebih rendah dan threshold perlu disetel ulang. Lihat bagian *Keterbatasan* di dokumentasi.

![Contoh: anomali halus terdeteksi lewat fitur ΔT per kW](results/grafik_aliran_udara_ringan.png)

---

## Cara menjalankan (Windows)

> 💡 Letakkan folder ini di path yang **pendek** (misalnya `C:\init\prototype-anomali`). Path yang terlalu panjang bisa membuat instalasi library gagal dengan error *"filename too long"*.

**1. Siapkan lingkungan Python** (cukup sekali, butuh Python 3.11+, diuji dengan 3.14)

```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\activate
```
```powershell
pip install -r requirements.txt
```

**2. Jalankan alurnya secara berurutan**

> Kalau Anda menerima folder ini dalam bentuk zip, data simulasi dan model sudah disertakan, jadi bisa langsung ke langkah 3. Kalau muncul error "Model tidak bisa dibaca" atau peringatan versi, jalankan `python train.py` untuk membuatnya ulang.

| Langkah | Perintah | Hasil |
|---|---|---|
| Buat data simulasi | `python simulate_data.py` | `data/*.csv` |
| Latih model | `python train.py` | `models/anomaly_model.joblib` |
| Deteksi anomali | `python detect.py` | `results/alerts.csv` + daftar alert di layar |
| Evaluasi & grafik | `python evaluate.py` | `results/evaluasi.md` + `results/grafik_*.png` |

**3. Coba mode real-time (API)**

Terminal 1, nyalakan server:
```powershell
uvicorn api:app --port 8000
```
Terminal 2, pura-pura jadi ESP32 yang mengirim data:
```powershell
python demo_kirim_data.py --event 7
```
Buka **http://127.0.0.1:8000/docs** untuk mencoba API langsung dari browser.

**4. Simulasi perangkat keras (ESP32 di Wokwi)**

ESP32 virtual dengan sensor suhu, potensiometer daya, LCD, dan LED status, yang mengirim data lewat MQTT ke API ini. Panduan lengkapnya (termasuk instruksi untuk Claude dengan akses browser) ada di **[hardware-sim/SIMULASI_HARDWARE.md](hardware-sim/SIMULASI_HARDWARE.md)**.

---

## Struktur file

| File | Isi |
|---|---|
| `config.py` | **Semua pengaturan** (batas suhu, sensitivitas, daftar rak). Mulai dari sini. |
| `simulate_data.py` | Membuat data palsu yang mirip data center, termasuk 6 jenis anomali |
| `features.py` | Menghitung fitur turunan: `delta_t` dan `dt_per_kw` |
| `rules.py` | **Lapis 1**: aturan pasti (suhu > 27°C, sensor macet/offline, daya > batas) |
| `model.py` | **Lapis 2 & 3**: z-score + Isolation Forest, skor 0–100, dan alasannya |
| `alerts.py` | Logika anti-spam: harus konsisten 3 dari 5 menit, satu kejadian = satu alert |
| `detector.py` | Menggabungkan semua lapis (mode batch & real-time) |
| `train.py` / `detect.py` / `evaluate.py` | Skrip yang dijalankan |
| `charts.py` | Membuat grafik untuk laporan |
| `api.py` | REST API (FastAPI) untuk Laravel |
| `demo_kirim_data.py` | Simulasi ESP32 yang mengirim data ke API (tanpa Wokwi) |
| `mqtt_bridge.py` | Jembatan MQTT ↔ API (dipakai simulasi Wokwi) |
| `hardware-sim/` | Firmware ESP32, diagram rangkaian Wokwi, dan panduan simulasi |

## Memakai data asli

Siapkan CSV dengan kolom `timestamp, rack_id, temp_inlet, temp_outlet, power_kw`, berisi **minimal 2–4 minggu data normal**. Daftarkan raknya di `config.py` (`RACKS`), lalu jalankan:

```powershell
python train.py --data data/data_asli.csv
```

Langkah lengkapnya ada di [docs/DOKUMENTASI.md](docs/DOKUMENTASI.md#9-beralih-ke-data-asli).
