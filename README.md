# INIT: pemantau suhu dan listrik ruang server

Satu node ESP32 asli dan tiga node simulasi mengirim data lewat MQTT ke Laravel. Layanan AI menilai tiap data, lalu dashboard NOC menampilkan status, insiden, dan tindakan yang disarankan. Semua berjalan di satu laptop.

```
ESP32 (TLS-PSK 8883) ─┐
                      ├─> Broker MQTT ─> Penerima Laravel ─> PostgreSQL
3 simulator (1883) ───┘                        │    ▲
                                               ▼    │
                                         Layanan AI (Python)
Laptop dan HP <─ dashboard (HTTP 8000) <─ Laravel
```

Versi cloud berjalan di Azure: lihat [cloud/PANDUAN.md](cloud/PANDUAN.md).

Rincian topik MQTT, isi payload, dan tabel diagnosis ada di [docs/DESAIN.md](docs/DESAIN.md).

## Menyalakan

```powershell
.\start.ps1
```

| Pilihan | Guna |
|---|---|
| `.\start.ps1` | ESP32 lewat Wi-Fi |
| `.\start.ps1 -Usb` | ESP32 lewat kabel USB, cadangan jika Wi-Fi bermasalah |
| `.\start.ps1 -NoSim` | tanpa node simulasi |
| `.\stop.ps1` | mematikan semuanya |

Buka `http://localhost:8000`. Alamat untuk HP ditampilkan oleh `start.ps1`.

| Akun | Hak | Password (lihat di `web\.env`) |
|---|---|---|
| `admin@init.local` | semua halaman | `INIT_ADMIN_PASSWORD` |
| `teknisi@init.local` | melihat data dan menangani insiden | `INIT_TECH_PASSWORD` |

## Memasang ESP32

Firmware sudah terpasang di board, lengkap dengan node ID dan API key. Yang belum: sensor dan Wi-Fi.

### 1. Sambungkan sensor (ESP32 dalam keadaan mati)

| Alat | Pin alat | Pin ESP32 |
|---|---|---|
| DHT22 inlet | DATA | GPIO 4 |
| DHT22 outlet | DATA | GPIO 27 |
| OLED SSD1306 (alamat 0x3C) | SDA, SCL | GPIO 21, GPIO 22 |
| MicroSD | CS, SCK, MISO, MOSI | GPIO 5, 18, 19, 23 |
| PZEM-004T | TX | GPIO 16 |
| PZEM-004T | RX | GPIO 17 |

DHT22, OLED, dan sisi serial PZEM (pin 5V/VCC) memakai 3,3 V. Jangan beri PZEM 5 V dalam rangkaian ini: TX-nya tersambung langsung ke ESP32, dan GPIO hanya tahan 3,3 V. DHT22 tanpa modul perlu resistor 10 kΩ dari DATA ke 3,3 V. Semua GND disatukan. Diagram lengkap: [docs/RANGKAIAN.png](docs/RANGKAIAN.png).

> **Bahaya tegangan 220 V.** Terminal AC pada PZEM-004T bertegangan mematikan. Pasang kabel AC hanya saat steker dicabut, tutup terminal dengan kotak isolasi, dan minta pendamping yang paham listrik memeriksanya. Jangan membuka atau menyentuhnya di depan pengunjung.

### 2. Isi Wi-Fi

Matikan dulu jembatan USB (`.\stop.ps1`) dan Serial Monitor, karena port COM hanya bisa dipakai satu program. Wi-Fi harus 2,4 GHz.

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --wifi
```

Password tidak tampil saat diketik dan hanya disimpan di ESP32.

### 3. Periksa

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --show
```

### Jika ada lebih dari satu ESP32

Tambahkan `--node`. Port COM dicari otomatis dari node ID yang tersimpan di ESP32, jadi boleh tersambung bersamaan.

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --wifi --node INIT-NODE-05
.\.venv\Scripts\python.exe firmware\serial_bridge.py --show --node INIT-NODE-05
```

`INIT-NODE-05` hanya terdaftar di cloud. Rangkaian dan pinnya sama dengan `INIT-NODE-01`. Kuncinya ada di `firmware/credentials.cloud.INIT-NODE-05.json` (tidak ikut Git). Untuk ESP32 yang baru diisi firmware, sebutkan portnya sekali: `--setup --cloud --node INIT-NODE-05 --port COM5`.

### Jika jaringan atau IP laptop berubah

Wajib dilakukan di lokasi Expo:

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --setup
```

Lalu jalankan `--wifi` jika nama Wi-Fi juga berganti.

## Alur demo

Waktu deteksi di bawah diukur satu kali di laptop ini pada 16 Desember 2026.

1. **Ringkasan.** Tunjukkan empat node. Tiga berlabel SIMULASI, satu ESP32 asli.
2. **Padam satu ruangan.** Simulator > Server Core B > Listrik padam. Muncul ±1 detik sebagai "padam di ruangan ini saja", dengan saran memeriksa MCB.
3. **Padam total.** Pilih ketiga node > Listrik padam. Muncul ±4 detik sebagai padam total, dengan saran menghubungi PLN. Inilah gunanya membandingkan antar node.
4. **Server mati, listrik normal.** Server Distribusi Laboratorium > Server mati (±8 detik). Tegangan normal tetapi beban hilang, jadi penyebabnya bukan listrik.
5. **Kipas tersumbat.** Server Distribusi Akademik > Kipas tersumbat (±10 detik). Suhu masih di bawah batas, tetapi sistem mengenali panas per kW yang tidak wajar.
6. **Jaringan putus.** Jalankan skenario Jaringan putus, tunggu ±16 detik sampai Offline, lalu kembalikan ke normal. Data selama putus masuk tanpa celah.
7. **HP teknisi.** Node > QR, pindai dengan HP di Wi-Fi yang sama, masuk sebagai teknisi, tekan "Saya tangani", lalu beri umpan balik Benar atau Alarm palsu.
8. **Node asli.** Tiupkan udara hangat ke DHT22 inlet.

Tekan "Kembalikan semua ke normal" di antara langkah. Pemulihan listrik ±15 detik, pemulihan suhu bisa 2 sampai 3 menit.

## Bahan jawaban per mata kuliah

### Internet of Things

- MQTT dengan topik per node, pesan *last will*, dan QoS 1 untuk perintah.
- Firmware memakai dua inti ESP32: satu membaca sensor, satu mengurus jaringan.
- Saat jaringan putus, data masuk antrean MicroSD, dan baru dihapus setelah server membalas. Tanpa MicroSD, cadangannya 600 data (±30 menit) di RAM, yang hilang jika ESP32 mati. MicroSD yang gagal dicoba lagi tiap 2 menit.
- PZEM mendapat daya komunikasi dari AC. Sensor yang tadinya terbaca lalu diam menandakan listrik padam.

### Peretasan Beretika

```powershell
.\.venv\Scripts\python.exe security\serang.py
```

Skrip menjalankan 16 serangan ke sistem sendiri, dan targetnya dikunci ke `127.0.0.1`. Hasil 16 Desember 2026: 16 ditahan. Buka halaman Keamanan sesudahnya untuk melihat catatannya. Salah satu skenario memakai kunci node yang "bocor", untuk menunjukkan bahwa satu node bocor tidak bisa menyentuh node lain.

Batas yang perlu diakui jika ditanya:

- Dashboard memakai HTTP, bukan HTTPS. Di jaringan bersama, sesi login bisa disadap. Pakai hotspot sendiri saat demo.
- API key tersimpan di flash ESP32 tanpa enkripsi flash, jadi bisa dibaca orang yang memegang board.
- 16 skenario ini bukan pengganti audit keamanan.

### Penerapan Kecerdasan Buatan

Penilaian berlapis: aturan batas aman, z-score terhadap kebiasaan tiap node, Isolation Forest, lalu korelasi antar node.

| Lapisan (data simulasi, 180 gangguan) | Terdeteksi | Diagnosis benar |
|---|---|---|
| Aturan saja | 86 | 86 |
| Aturan + z-score | 180 | 180 |
| Aturan + Isolation Forest | 138 | 137 |
| Gabungan semua | 180 | 180 |

Alarm palsu 0 per node per hari, rata-rata deteksi 19 detik. Angka ini dari **data simulasi**, bukan akurasi di lapangan. Pada data ini Isolation Forest tidak menambah deteksi di atas z-score. Ia dipertahankan untuk pola gabungan yang belum dikenal, dan manfaatnya baru bisa dinilai dengan data nyata. Rinciannya ada di [ai-service/results/evaluasi.md](ai-service/results/evaluasi.md).

### Capstone Proyek I

- Alur lengkap dari sensor sampai tindakan teknisi dan umpan balik.
- 47 tes web dan 18 tes AI.
- Menambah node tidak mengubah kode: Node > Tambah node, lalu masukkan kuncinya ke ESP32.

## Jika ada masalah

| Gejala | Yang dilakukan |
|---|---|
| ESP32 berstatus "sensor tidak terbaca" | Jalankan `--show`, lalu periksa kabel alat yang kosong |
| ESP32 tidak tersambung broker | IP laptop berubah, jalankan `--setup` |
| HP atau ESP32 tidak bisa menjangkau laptop | Pastikan di Wi-Fi yang sama. Wi-Fi kampus sering memblokir antar perangkat, jadi pakai hotspot. Jika Windows Firewall menyala, izinkan port 8000 dan 8883 |
| Wi-Fi gagal total | `.\start.ps1 -Usb` |
| Node asli selalu "suhu tinggi" | Ruang Expo bisa lebih hangat dari 27 °C. Naikkan batas lewat Node > Ubah |
| `Port ... sudah dipakai` | Tutup program di port itu, atau jalankan `.\stop.ps1` |
| Layanan tidak menyala | Lihat berkas `.err.log` di folder `.run` |

Mengembalikan firmware lama ESP32: tulis `firmware\backup\esp32_sebelum_INIT_2026-12-16.bin` ke alamat `0x0` dengan esptool.

## Sebelum membagikan folder ini

Jangan ikut mengirim `web\.env`, `firmware\credentials*.json`, `simulator\credentials.json`, `firmware\backup\`, dan `.run\`. Semuanya berisi rahasia atau data lokal, dan sudah tercantum di `.gitignore`.

## Yang perlu diperbarui di laporan dan slide

- Interval kirim awal 3 detik, bisa diubah 2–30 detik per node lewat Node > Ubah.
- DHT22 di GPIO 4 dan 27.
- Basis data PostgreSQL 18 dan backend Laravel 12, berjalan di laptop dan di Azure (App Service, VM, Key Vault, VNet).
- Aplikasi HP berupa halaman web lewat QR, bukan aplikasi Flutter.
- Hasil evaluasi AI memakai tabel di atas.
