# Dokumentasi Modul Deteksi Anomali — Kelompok INIT

**Proyek:** Real-Time IoT Thermal and Power Anomaly Detection System with AI-Powered NOC Dashboard for Data Center Monitoring
**Modul:** AI / Model Anomali (prototipe v0.1)
**Status:** Prototipe, diuji dengan data simulasi

---

## Daftar isi

1. [Ringkasan](#1-ringkasan)
2. [Posisi modul dalam sistem](#2-posisi-modul-dalam-sistem)
3. [Data yang dibutuhkan](#3-data-yang-dibutuhkan)
4. [Cara kerja: 3 lapis deteksi](#4-cara-kerja-3-lapis-deteksi)
5. [Skor, alasan, dan logika alert](#5-skor-alasan-dan-logika-alert)
6. [Hasil evaluasi](#6-hasil-evaluasi)
7. [Temuan penting selama pengembangan](#7-temuan-penting-selama-pengembangan)
8. [Integrasi dengan Laravel, ESP32, dan aplikasi teknisi](#8-integrasi-dengan-laravel-esp32-dan-aplikasi-teknisi)
9. [Beralih ke data asli](#9-beralih-ke-data-asli)
10. [Mengatur sensitivitas](#10-mengatur-sensitivitas)
11. [Keterbatasan](#11-keterbatasan)
12. [Roadmap pengembangan](#12-roadmap-pengembangan)
13. [Glosarium](#13-glosarium)

---

## 1. Ringkasan

Modul ini memantau setiap rak data center menggunakan **3 angka dari sensor**:

| Data | Sensor yang disarankan | Letak |
|---|---|---|
| `temp_inlet` | SHT31/SHT40 atau DS18B20 | Depan rak (udara dingin masuk) |
| `temp_outlet` | SHT31/SHT40 atau DS18B20 | Belakang rak (udara panas keluar) |
| `power_kw` | Dibaca dari PDU/UPS via SNMP/Modbus, atau power meter | Jalur listrik rak |

Dari ketiga angka itu, sistem menentukan apakah rak **NORMAL**, **WARNING**, atau **CRITICAL**, lalu menjelaskan alasannya dalam bahasa yang mudah dipahami teknisi. Contoh:

> **WARNING, Rak A2, 17:53**
> Panas per kW (ΔT/kW) 2.15 °C/kW, lebih tinggi dari normal (1.92–2.08 °C/kW)

Artinya: daya rak tidak berubah, tetapi udara yang keluar makin panas. Ini tanda aliran udara terhambat, dan **tidak akan tertangkap oleh threshold biasa**.

**Pendekatan:** *hybrid* 3 lapis, yaitu aturan pasti, statistik (z-score), dan machine learning (Isolation Forest). Setiap lapis menutup titik buta lapis lainnya (lihat [bagian 6](#6-hasil-evaluasi)).

---

## 2. Posisi modul dalam sistem

```
┌───────────────┐   MQTT/HTTP   ┌──────────────────┐   POST /readings   ┌────────────────────────┐
│ ESP32 + sensor│ ────────────► │  Laravel (API &  │ ─────────────────► │  MODUL INI (FastAPI)   │
│ suhu, PDU/UPS │   tiap 1 mnt  │  database utama) │ ◄───────────────── │  aturan + z + IF       │
└───────────────┘               └──────────────────┘   status, skor,    └────────────────────────┘
                                   │          │          alasan, alert?
                                   ▼          ▼
                         ┌───────────────┐  ┌────────────────────────┐
                         │ NOC Dashboard │  │ Notifikasi + aplikasi   │
                         │   (Hadi)      │  │ scanner teknisi (QR)    │
                         └───────────────┘  └────────────────────────┘
                                                       │ teknisi menandai
                                                       ▼ "benar" / "alarm palsu"
                                              label untuk evaluasi & latih ulang
```

Modul ini **tidak menyimpan data jangka panjang**. Penyimpanan tetap tanggung jawab Laravel/database. Modul ini hanya: terima data → nilai → kembalikan hasil.

---

## 3. Data yang dibutuhkan

### 3.1 Format data

Setiap baris berisi data satu rak pada satu waktu, idealnya **satu baris per menit per rak**. Suhu dalam °C, dan daya dalam **kW (bukan watt)**.

```csv
timestamp,rack_id,temp_inlet,temp_outlet,power_kw
2026-11-22 05:00:00,A1,21.4,31.2,3.21
2026-11-22 05:01:00,A1,21.5,31.3,3.19
```

### 3.2 Fitur (angka yang dilihat model)

| Fitur | Rumus | Kenapa penting |
|---|---|---|
| `temp_inlet` | dari sensor | Ruangan/AC terlalu panas |
| `temp_outlet` | dari sensor | Rak membuang panas berlebih |
| `power_kw` | dari sensor | Lonjakan atau penurunan beban |
| `delta_t` | outlet − inlet | Seberapa panas rak "memanaskan" udara |
| **`dt_per_kw`** ⭐ | delta_t ÷ power_kw | **Panas per kW beban.** Normalnya hampir konstan. Kalau naik padahal daya tetap, berarti aliran udara bermasalah |

### 3.3 Berapa banyak data untuk melatih?

- **Minimal 2 minggu, ideal 4 minggu** data saat kondisi **normal**, supaya pola harian dan mingguan terekam.
- **Tidak perlu label** ("ini anomali, ini bukan"). Model cukup belajar dari kondisi normal.
- Kalau ada kejadian nyata selama periode itu (misalnya AC mati), **buang bagian itu** dari data latih, atau catat untuk dipakai sebagai data uji.

### 3.4 Data simulasi

Karena sensor belum terpasang, `simulate_data.py` membuat data tiruan 3 rak (A1 3,5 kW, A2 5 kW, A3 2,5 kW) yang meniru pola nyata:

- Beban naik-turun harian (puncak siang) dan sedikit turun di akhir pekan
- Suhu inlet naik-turun mengikuti siklus AC (±45 menit)
- ΔT mengikuti daya dengan jeda panas ±5 menit
- Sesekali 1–2 data hilang (gangguan WiFi)

Data uji (7 hari) disisipi **18 anomali** (6 jenis × 3):

| Jenis | Yang terjadi | Durasi |
|---|---|---|
| `pendinginan_gagal` | Suhu inlet naik pelan +9°C dalam 40 menit | 60 mnt |
| `aliran_udara_terhambat` | ΔT naik 50% padahal daya tetap | 60 mnt |
| `aliran_udara_ringan` | ΔT naik hanya 12%. Semua nilai **masih dalam rentang normal** | 60 mnt |
| `lonjakan_beban` | Daya naik 50% | 30 mnt |
| `server_mati` | Daya turun 50% | 45 mnt |
| `sensor_macet` | Semua nilai membeku (tidak berubah) | 30 mnt |

---

## 4. Cara kerja: 3 lapis deteksi

```
data 1 menit ─► hitung fitur ─┬─► LAPIS 1: Aturan ────────────┐
                              ├─► LAPIS 2: Z-score ───────────┼─► Logika alert ─► hasil
                              └─► LAPIS 3: Isolation Forest ──┘
```

### Lapis 1 — Aturan (`rules.py`)

Untuk kondisi yang **pasti salah**, tidak perlu AI:

| Aturan | Tingkat |
|---|---|
| Suhu inlet > 27°C (batas atas rekomendasi ASHRAE) | CRITICAL |
| Daya > batas rak (`power_limit_kw` di `config.py`) | CRITICAL |
| Semua nilai sensor tidak berubah selama 10 menit (sensor macet) | WARNING |
| Ada jeda data > 5 menit (sensor sempat offline) | WARNING |

### Lapis 2 — Z-score (`model.py`)

Pertanyaannya: *"Seberapa jauh nilai ini dari rata-rata normalnya?"*

Untuk setiap rak dan setiap fitur, sistem menyimpan rata-rata dan sebaran (standar deviasi) saat normal. Contoh di rak A1: suhu inlet normalnya 21,6 ± 0,37°C. Kalau sekarang 23,4°C, jaraknya hampir **5 kali** sebaran normal, sehingga dianggap anomali.

- ✅ Sederhana, cepat, mudah dijelaskan
- ✅ Makin jauh nilainya, makin tinggi skornya
- ❌ Hanya melihat satu fitur pada satu waktu

### Lapis 3 — Isolation Forest (`model.py`)

Pertanyaannya: *"Apakah kombinasi semua nilai ini pernah terlihat saat normal?"*

Model membuat 200 "pohon" yang memotong-motong data secara acak. Data yang aneh posisinya menyendiri, jadi **cepat terisolasi** (butuh sedikit potongan). Data normal bergerombol, jadi butuh banyak potongan.

- ✅ Melihat semua fitur sekaligus, bisa menangkap kombinasi janggal
- ✅ Tidak butuh label, cukup data normal
- ❌ Nilai yang jauh di **luar** rentang data latih dinilai sama anehnya dengan titik paling ekstrem di data latih (lihat [bagian 7](#7-temuan-penting-selama-pengembangan))

**Setiap rak punya model sendiri**, karena "normal"-nya rak 2,5 kW berbeda dengan rak 5 kW.

---

## 5. Skor, alasan, dan logika alert

### 5.1 Skor 0–100

Kedua metode (z-score dan Isolation Forest) diubah ke skala yang sama:

> **Skor X = "lebih aneh dari X% kondisi normal"**

| Skor | Arti |
|---|---|
| < 99 | Normal |
| 99,0 – 99,9 | Agak tidak biasa, masih dianggap normal |
| ≥ 99,9 | **Anomali** (batas bisa diubah di `config.py`) |
| 100 | Lebih aneh dari semua data normal yang pernah dilihat |

`model_score` = skor tertinggi dari kedua metode.

### 5.2 Alasan (explainability)

Untuk setiap anomali, sistem mencari fitur yang paling menyimpang (≥ 3 standar deviasi), lalu menuliskannya:

```
Suhu inlet 23.4 °C, lebih tinggi dari normal (20.9–22.3 °C)
Suhu outlet 34.3 °C, lebih tinggi dari normal (30.0–33.0 °C)
```

Kalau tidak ada fitur yang menyimpang jauh tetapi Isolation Forest tetap curiga, alasannya: *"Kombinasi nilai tidak biasa (tiap nilai masih dalam rentang wajar)"*.

Teks alasan ini juga bisa diolah LLM menjadi penjelasan yang lebih lengkap (lihat roadmap).

### 5.3 Logika alert (`alerts.py`), supaya tidak ada banjir alarm

1. **Aturan** (lapis 1) langsung memicu alert.
2. **Model** (lapis 2/3) harus **konsisten**: minimal **3 dari 5 menit terakhir** anomali. Satu titik aneh sesaat diabaikan.
3. **Satu kejadian = satu alert.** Selama rak masih bermasalah, tidak ada alert baru, **kecuali tingkatnya naik** (WARNING → CRITICAL).
4. Kejadian dianggap selesai setelah rak **normal selama 15 menit**.

Contoh nyata dari data uji, kasus pendinginan gagal:

```
05:10  WARNING   (model)           suhu inlet mulai naik, belum lewat 27°C
05:23  CRITICAL  (aturan + model)  suhu inlet sudah melewati 27°C
```

Model memberi peringatan dini **13 menit sebelum** batas 27°C terlewati.

---

## 6. Hasil evaluasi

Jalankan `python evaluate.py`. Hasil lengkap ada di `results/evaluasi.md`.

### 6.1 Ringkasan (data uji: 18 anomali, 3 rak, 7 hari)

| Metode | Terdeteksi | Recall | Alarm palsu/hari | Rata-rata waktu deteksi |
|---|---|---|---|---|
| A. Threshold saja (aturan) | 6/18 | 33% | 0,0 | 16,3 menit |
| B. Z-score saja | 15/18 | 83% | 0,0 | 6,4 menit |
| C. Isolation Forest saja | 13/18 | 72% | 0,0 | 9,2 menit |
| **D. Hybrid (usulan)** | **18/18** | **100%** | **0,0** | **6,3 menit** |

### 6.2 Per jenis anomali (terdeteksi/total, rata-rata menit sampai alert)

| Jenis anomali | A. Threshold | B. Z-score | C. Isolation Forest | **D. Hybrid** |
|---|---|---|---|---|
| Pendinginan gagal | 3/3 (25 mnt) | 3/3 (7 mnt) | 1/3 (15 mnt) | **3/3 (7 mnt)** |
| Aliran udara terhambat | 0/3 | 3/3 (7 mnt) | 3/3 (9 mnt) | **3/3 (7 mnt)** |
| Aliran udara ringan (halus) | 0/3 | 3/3 (14 mnt) | 3/3 (21 mnt) | **3/3 (12 mnt)** |
| Lonjakan beban | 0/3 | 3/3 (2 mnt) | 3/3 (2 mnt) | **3/3 (2 mnt)** |
| Server mati | 0/3 | 3/3 (2 mnt) | 3/3 (2 mnt) | **3/3 (2 mnt)** |
| Sensor macet | 3/3 (8 mnt) | 0/3 | 0/3 | **3/3 (8 mnt)** |

**Cara membacanya:**
- **Threshold saja** hanya menangkap kasus ekstrem, dan terlambat: pendinginan gagal baru terdeteksi setelah 25 menit.
- **Z-score dan Isolation Forest** tidak bisa mendeteksi sensor macet, karena nilainya "normal", hanya tidak berubah. Ini tugas aturan.
- **Isolation Forest** lemah untuk pendinginan gagal (alasannya di bagian 7).
- **Hybrid** menggabungkan semuanya: tidak ada yang lolos, dan deteksinya cepat.

### 6.3 Uji ketahanan

Untuk memastikan hasilnya bukan kebetulan, pengujian dijalankan pada 5 data uji acak. #1 adalah data uji utama di atas, #2–#5 adalah data tambahan:

| Data uji | Threshold | Z-score | Isolation Forest | Hybrid | Alarm palsu Hybrid (7 hari) |
|---|---|---|---|---|---|
| #1 | 6/18 | 15/18 | 13/18 | 18/18 | 0 |
| #2 | 6/18 | 15/18 | 13/18 | 18/18 | 2 |
| #3 | 6/18 | 15/18 | 12/18 | 18/18 | 5 |
| #4 | 6/18 | 15/18 | 13/18 | 18/18 | 0 |
| #5 | 6/18 | 15/18 | 13/18 | 18/18 | 0 |

Hybrid selalu 18/18. Total alarm palsu 7 dalam 35 hari (**±0,2 per hari**), dan **semuanya berasal dari Isolation Forest**. Ini harga yang dibayar untuk kemampuan menangkap pola kombinasi.

### 6.4 Grafik

Setiap grafik di `results/grafik_*.png` menampilkan suhu, daya, dan ΔT per kW di sekitar satu anomali. Area abu-abu menandai waktu anomali, garis tegak menandai alert (kuning = WARNING, merah = CRITICAL).

| | |
|---|---|
| ![](../results/grafik_pendinginan_gagal.png) | ![](../results/grafik_aliran_udara_ringan.png) |
| ![](../results/grafik_lonjakan_beban.png) | ![](../results/grafik_sensor_macet.png) |

---

## 7. Temuan penting selama pengembangan

Bagian ini cocok dimasukkan ke laporan/paper sebagai *lesson learned*.

### Temuan 1: Isolation Forest "buta jarak" di luar rentang data latih

Versi awal hanya memakai Isolation Forest. Hasilnya, **0 dari 3** kasus pendinginan gagal terdeteksi, padahal suhu inlet sudah > 27°C.

**Penyebab:** Isolation Forest memotong data hanya di antara nilai minimum dan maksimum data latih. Titik di luar rentang itu selalu "ikut" titik paling ekstrem, sehingga suhu 24°C dan 35°C mendapat skor yang **sama**, yaitu setara titik paling ekstrem di data latih.

**Solusi:** menambahkan **z-score** sebagai lapis pendamping. Z-score justru makin tinggi ketika nilainya makin jauh.

### Temuan 2: Fitur yang tepat lebih penting dari algoritma

Pada percobaan kecil (rak A1, 60 menit data, ΔT dinaikkan 10%), dengan 4 fitur awal Isolation Forest hanya menandai **2–20%** titik anomali, tergantung `MAX_SAMPLES`. Setelah ditambah **satu fitur `dt_per_kw`** (cukup satu baris pembagian), deteksinya melonjak menjadi **98–100%**.

Pelajarannya: memahami fisika sistem (panas sebanding dengan daya) lebih berdampak daripada mengganti algoritma.

### Temuan 3: Pada data simulasi, z-score sudah sangat kuat

Secara jujur, pada data simulasi ini **z-score saja (83%) mengungguli Isolation Forest saja (72%)**, dan semua yang ditangkap Isolation Forest juga ditangkap z-score. Isolation Forest tetap dipertahankan karena:
- Mempercepat deteksi anomali halus (12 vs 14 menit)
- Data asli jauh lebih kompleks daripada simulasi. Pola kombinasi yang tidak terlihat per fitur akan lebih banyak muncul di sana

Perlu dibuktikan ulang dengan data asli. Kalau ternyata Isolation Forest tidak menambah deteksi tapi menambah alarm palsu, lapis ini bisa dimatikan (`use_iforest=False`).

---

## 8. Integrasi dengan Laravel, ESP32, dan aplikasi teknisi

### 8.1 Menjalankan API

```powershell
uvicorn api:app --host 0.0.0.0 --port 8000
```

Dokumentasi interaktif (bisa dicoba dari browser): `http://<server>:8000/docs`

### 8.2 Endpoint

#### `POST /readings`: kirim 1 data sensor

Request:
```json
{
  "rack_id": "A1",
  "timestamp": "2026-11-24T13:39:00",
  "temp_inlet": 23.4,
  "temp_outlet": 34.3,
  "power_kw": 3.21
}
```
`timestamp` boleh dikosongkan, maka server memakai waktu saat data diterima.

Response:
```json
{
  "rack_id": "A1",
  "timestamp": "2026-11-24T13:39:00",
  "status": "WARNING",
  "score": 100.0,
  "delta_t": 10.9,
  "reasons": [
    "Suhu inlet 23.4 °C, lebih tinggi dari normal (20.9–22.3 °C)",
    "Suhu outlet 34.3 °C, lebih tinggi dari normal (30.0–33.0 °C)"
  ],
  "send_alert": true,
  "alert": {
    "timestamp": "2026-11-24T13:39:00",
    "rack_id": "A1",
    "severity": "WARNING",
    "layer": "model",
    "score": 100.0,
    "reasons": "Suhu inlet 23.4 °C, ...; Suhu outlet 34.3 °C, ..."
  }
}
```

| Field | Arti | Dipakai untuk |
|---|---|---|
| `status` | NORMAL / WARNING / CRITICAL **menit ini** | Warna rak di dashboard |
| `score` | 0–100 | Grafik skor di dashboard |
| `reasons` | Alasan menit ini | Tooltip/detail rak |
| `send_alert` | `true` = kejadian baru, kirim notifikasi | Telegram/push ke teknisi |
| `alert` | Detail alert (hanya kalau `send_alert`) | Disimpan ke tabel `anomalies` |

#### `GET /racks/status`

Status terakhir setiap rak. Rak yang tidak mengirim data lebih dari 5 menit ditandai **OFFLINE**.

#### `GET /health`

Cek apakah layanan hidup dan rak mana saja yang sudah punya model.

### 8.3 Contoh di Laravel

Panggil API dari **Job/Queue** (bukan langsung di controller) supaya penerimaan data dari ESP32 tidak ikut lambat.

```php
use Illuminate\Support\Facades\Http;

// app/Jobs/CheckAnomaly.php -> handle()
$result = Http::timeout(5)
    ->post(config('services.anomaly.url') . '/readings', [
        'rack_id'     => $this->reading->rack_id,
        'timestamp'   => $this->reading->recorded_at->format('Y-m-d\TH:i:s'),
        'temp_inlet'  => $this->reading->temp_inlet,
        'temp_outlet' => $this->reading->temp_outlet,
        'power_kw'    => $this->reading->power_kw,
    ])
    ->throw()
    ->json();

$this->reading->update([
    'status'        => $result['status'],
    'anomaly_score' => $result['score'],
]);

if ($result['send_alert']) {
    Anomaly::create([
        'rack_id'     => $result['alert']['rack_id'],
        'detected_at' => $result['alert']['timestamp'],
        'severity'    => $result['alert']['severity'],
        'layer'       => $result['alert']['layer'],
        'score'       => $result['alert']['score'],
        'reasons'     => $result['alert']['reasons'],
        'status'      => 'open',
    ]);
    // kirim notifikasi Telegram / push ke aplikasi teknisi di sini
}
```

> ⚠️ Kirim data **per rak secara berurutan waktu**. API menyimpan riwayat singkat per rak di memori (untuk aturan "sensor macet" dan "3 dari 5 menit"), jadi jalankan **satu proses** uvicorn saja. Kalau API di-restart, riwayat singkat ini kosong lagi; dampaknya hanya beberapa menit pertama.

### 8.4 Usulan tabel `anomalies`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | bigint | |
| `rack_id` | string | |
| `detected_at` | datetime | |
| `severity` | enum: WARNING, CRITICAL | |
| `layer` | string | aturan / model / aturan + model |
| `score` | float | |
| `reasons` | text | |
| `status` | enum: open, acknowledged, resolved | Diubah teknisi |
| `feedback` | enum: valid, false_alarm, *null* | **Label dari teknisi**. Sangat penting untuk evaluasi |
| `acknowledged_by` | foreign key users | |
| `acknowledged_at` | datetime | |

### 8.5 Payload dari ESP32

```json
{"rack_id": "A1", "temp_inlet": 21.8, "temp_outlet": 31.5, "power_kw": 3.45}
```
Kirim **setiap 1 menit**. Kalau sensor membaca lebih sering (misalnya tiap 5 detik), kirim **rata-ratanya** per menit supaya noise berkurang.

### 8.6 Alur aplikasi scanner teknisi

```
Notifikasi ─► teknisi datang ke rak ─► scan QR rak
          ─► melihat suhu/daya live + daftar anomali "open"
          ─► menandai: ✅ Masalah nyata  /  ❌ Alarm palsu  (+ catatan)
```

Tombol ini mengisi kolom `feedback`, yang menjadi **data label** untuk mengukur akurasi model di dunia nyata dan menyetel ulang threshold (*human-in-the-loop*).

---

## 9. Beralih ke data asli

1. **Kumpulkan data normal** selama 2–4 minggu (format sesuai bagian 3.1). Export dari database Laravel ke CSV.
2. **Bersihkan**: buang periode yang diketahui bermasalah, buang nilai mustahil (misalnya suhu −127°C dari DS18B20 yang error).
3. **Daftarkan rak** di `config.py`:
   ```python
   RACKS = {
       "R01": {"base_power_kw": 0, "power_limit_kw": 6.4},   # 80% kapasitas PDU
       "R02": {"base_power_kw": 0, "power_limit_kw": 6.4},
   }
   ```
   (`base_power_kw` hanya dipakai simulasi, jadi boleh diisi 0.)
4. **Latih**: `python train.py --data data/data_asli.csv`
5. **Uji dengan anomali buatan yang aman**, misalnya hair dryer diarahkan ke sensor inlet, atau penutup sebagian lubang ventilasi rak uji (**bukan** rak produksi). Catat waktu mulai dan selesainya di CSV dengan format seperti `data/test_events.csv`.
6. **Setel threshold** (bagian 10) sampai alarm palsu dapat diterima tim NOC.
7. **Latih ulang berkala** (misalnya setiap minggu/bulan), karena beban data center berubah seiring server ditambah atau dikurangi.

---

## 10. Mengatur sensitivitas

Semua pengaturan ada di `config.py`:

| Pengaturan | Default | Naikkan kalau… | Turunkan kalau… |
|---|---|---|---|
| `MODEL_SCORE_THRESHOLD` | 99.9 | Alarm palsu terlalu banyak | Banyak anomali lolos |
| `PERSISTENCE_MIN_HITS` | 3 (dari 5) | Alarm palsu sesaat masih sering | Deteksi terlalu lambat |
| `INCIDENT_GAP_MINUTES` | 15 | Satu masalah memicu alert berulang | Masalah baru tidak ter-alert |
| `INLET_TEMP_CRITICAL` | 27.0 | — | Ingin peringatan lebih awal (mis. 25) |
| `SENSOR_STUCK_MINUTES` | 10 | Sensor resolusi rendah sering dianggap macet | — |
| `MAX_SAMPLES` | 2048 | — | File model terlalu besar (deteksi anomali halus sedikit melemah) |

Setelah mengubah `FEATURES` atau parameter model, **wajib** latih ulang dengan `python train.py`.

---

## 11. Keterbatasan

- **Data latih dan data uji berasal dari simulator yang sama**, dan threshold, fitur, serta susunan lapis dipilih sambil melihat hasil pada data uji. Jadi angka 18/18 menunjukkan sistem bekerja sesuai rancangan, **bukan** perkiraan akurasi di lapangan. Di laporan, sebut sebagai "hasil pada data simulasi".
- **Belum diuji dengan data asli.** Data simulasi lebih rapi daripada kenyataan. Pada data asli, recall kemungkinan turun dan alarm palsu naik.
- **Pola harian belum dimodelkan secara eksplisit.** Beban 4 kW pada jam 3 pagi dan pada jam 2 siang diperlakukan sama. Untuk data center yang bebannya sangat bervariasi, tambahkan fitur jam atau baseline per jam (roadmap).
- **Drift sangat pelan** (misalnya naik 0,1°C per hari selama berminggu-minggu) bisa "terserap" ke dalam pola normal kalau model dilatih ulang tanpa diperiksa.
- **Sensor offline** pada mode API hanya terdeteksi lewat `GET /racks/status`. Dashboard/Laravel perlu memanggilnya secara berkala (misalnya tiap menit lewat scheduler).
- **Ukuran model** ±37 MB untuk 3 rak (karena `MAX_SAMPLES=2048`). Untuk puluhan rak, turunkan `MAX_SAMPLES` atau gunakan satu model bersama dengan fitur yang dinormalisasi per rak.

---

## 12. Roadmap pengembangan

| Prioritas | Fitur | Manfaat |
|---|---|---|
| 1 | Pasang sensor & kumpulkan data asli 2–4 minggu | Validasi nyata |
| 1 | Tombol feedback di aplikasi teknisi | Label untuk mengukur akurasi nyata |
| 2 | Baseline per jam/hari (fitur jam dalam bentuk sin/cos) | Menangkap "tidak biasa untuk jam ini" |
| 2 | Penjelasan alert dengan LLM | "AI-powered" yang terasa: kalimat lengkap + saran tindakan |
| 3 | Klasifikasi **jenis** masalah (Random Forest dari label teknisi) | "Kemungkinan: kipas rusak (87%)" |
| 3 | Deteksi drift jangka panjang (EWMA/CUSUM) | Kerusakan yang berkembang pelan |
| 3 | Aturan ringan langsung di ESP32 (edge) | Alert tetap jalan walau server down |

---

## 13. Glosarium

| Istilah | Arti sederhana |
|---|---|
| **Anomali** | Data yang menyimpang dari pola normal |
| **Fitur** | Angka yang dilihat model (bisa dari sensor atau hasil hitungan) |
| **Inlet / Outlet** | Udara masuk (depan rak) / udara keluar (belakang rak) |
| **ΔT (delta T)** | Selisih suhu outlet dan inlet |
| **Rata-rata & standar deviasi** | Nilai tengah & seberapa lebar sebaran data normal |
| **Z-score** | Jarak sebuah nilai dari rata-rata, diukur dalam "berapa kali standar deviasi" |
| **Isolation Forest** | Algoritma ML yang mencari data yang mudah "diisolasi" (menyendiri) |
| **Unsupervised** | Model belajar tanpa label, cukup dari data normal |
| **Recall** | Persentase anomali yang berhasil terdeteksi |
| **Alarm palsu (false positive)** | Alert padahal tidak ada masalah |
| **Waktu deteksi (latency)** | Jeda dari awal masalah sampai alert muncul |
| **Threshold** | Batas angka untuk memutuskan "anomali atau bukan" |
| **Human-in-the-loop** | Manusia (teknisi) memberi umpan balik untuk memperbaiki sistem |
| **ASHRAE** | Organisasi yang membuat standar suhu ruang server (inlet 18–27°C) |
