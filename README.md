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

Firmware sudah terpasang di board, lengkap dengan node ID dan API key. Langkah berikutnya: sambungkan sensor, lalu isi Wi-Fi.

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

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --setup
```

Lalu jalankan `--wifi` jika nama Wi-Fi juga berganti.

## Jika ada masalah

| Gejala | Yang dilakukan |
|---|---|
| ESP32 berstatus "sensor tidak terbaca" | Jalankan `--show`, lalu periksa kabel alat yang kosong |
| ESP32 tidak tersambung broker | IP laptop berubah, jalankan `--setup` |
| HP atau ESP32 tidak bisa menjangkau laptop | Pastikan di Wi-Fi yang sama. Wi-Fi kampus sering memblokir antar perangkat, jadi pakai hotspot. Jika Windows Firewall menyala, izinkan port 8000 dan 8883 |
| Wi-Fi gagal total | `.\start.ps1 -Usb` |
| Node asli selalu "suhu tinggi" | Ruangan bisa lebih hangat dari 27 °C. Naikkan batas lewat Node > Ubah |
| `Port ... sudah dipakai` | Tutup program di port itu, atau jalankan `.\stop.ps1` |
| Layanan tidak menyala | Lihat berkas `.err.log` di folder `.run` |
