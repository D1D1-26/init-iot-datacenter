# Panduan operasional INIT di Azure

| Bagian | Alamat atau nama |
|---|---|
| Web, API, dan mobile | <https://init-iot-dc.azurewebsites.net> |
| MQTT untuk ESP32 | `init-iot-mqtt.southeastasia.cloudapp.azure.com` port `8883` (TLS-PSK) |
| Resource group | `rg-init-iot-dc` |
| VM | `vm-init-iot-dc` |
| Key Vault | `kv-init-iot-dc` |
| Database | `db_init_iot` di server bersama `psq-bt-apps` |

```
ESP32 ──8883 TLS-PSK──┐
                      ├─> init-mqtt ─> init-penerima ─> init-ai      (VM)
init-simulator ─1883──┘                     │
                                            ▼ private endpoint
                                   psq-bt-apps / db_init_iot
                                            ▲
                                Laravel (App Service) ─> Web dan Mobile
                                            └─ VNet ─> init-mqtt dan init-ai
```

Perintah berlabel `powershell` dijalankan di laptop, dan yang berlabel `bash` di dalam VM.

## Password masuk

Akunnya `admin@init.local` dan `teknisi@init.local`. Password cloud berbeda dari password lokal:

```powershell
az keyvault secret show --vault-name kv-init-iot-dc -n admin-password --query value -o tsv
```

Untuk teknisi, ganti `admin-password` dengan `tech-password`. Jangan jalankan perintah ini saat layar sedang dibagikan.

## Masuk ke VM

```powershell
ssh -i $HOME\.ssh\init_iot_dc initadmin@init-iot-mqtt.southeastasia.cloudapp.azure.com
```

SSH hanya diterima dari satu IP. Jika internet Anda berganti, perbarui dulu:

```powershell
az network nsg rule update -g rg-init-iot-dc --nsg-name nsg-init-iot-dc -n Allow-SSH-Admin --source-address-prefixes "$(irm https://api.ipify.org)/32"
```

## Status dan log

| Layanan | Isi |
|---|---|
| `init-mqtt` | broker MQTT dan catatan serangan |
| `init-ai` | mesin AI |
| `init-penerima` | menyimpan data, meminta penilaian AI, membuat insiden |
| `init-simulator` | 3 node simulasi |

```bash
sudo init-artisan init:check                  # periksa semua sambungan sekaligus
systemctl status 'init-*' --no-pager          # status semua layanan
journalctl -u init-penerima -f                # gangguan yang terdeteksi AI, langsung
journalctl -u init-ai -n 50                   # 50 baris terakhir
journalctl -u init-mqtt -n 50 | grep KEAMANAN # percobaan masuk yang ditolak
sudo systemctl restart init-ai                # nyalakan ulang satu layanan
sudo systemctl disable --now init-simulator   # matikan simulator
sudo systemctl enable --now init-simulator    # nyalakan lagi
```

Skenario gangguan tetap diatur dari halaman **Simulator** di web.

Log web:

```powershell
az webapp log tail -g rg-init-iot-dc -n init-iot-dc
```

## Mengarahkan ESP32 ke cloud

Matikan INIT lokal (`.\stop.ps1`) dan Serial Monitor supaya port COM bebas, lalu:

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --setup --cloud
```

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --wifi
```

```powershell
.\.venv\Scripts\python.exe firmware\serial_bridge.py --show
```

Firmware tidak perlu diubah. Kembali ke demo lokal: jalankan `--setup` tanpa `--cloud`. Jika ESP32 gagal tersambung, kemungkinan Wi-Fi memblokir port 8883; coba hotspot HP. Jembatan USB (`start.ps1 -Usb`) hanya untuk broker di laptop.

## Menghemat biaya

```powershell
az vm deallocate -g rg-init-iot-dc -n vm-init-iot-dc
```

```powershell
az vm start -g rg-init-iot-dc -n vm-init-iot-dc
```

Semua layanan menyala sendiri setelah VM hidup, dan alamat MQTT tidak berubah. Selama VM mati, web tetap bisa dibuka, tetapi datanya tidak bertambah. App Service, IP publik, disk, dan private endpoint tetap ditagih (±28 USD/bulan). Mematikan VM dari dalam (`shutdown`) **tidak** menghentikan tagihan.

## Memperbarui aplikasi

Di Git Bash, setelah commit (atau pakai `build.sh --worktree` untuk menyertakan perubahan yang belum di-commit):

```
bash cloud/build.sh && bash cloud/deploy-vm.sh && bash cloud/deploy-web.sh
```

Migrasi baru dijalankan otomatis oleh `deploy-vm.sh`, jadi urutannya jangan dibalik.

Membangun dari nol: `infra.sh`, `secrets.sh`, commit, `build.sh`, `deploy-vm.sh`, `db.sh`, `first-setup.sh`, lalu `deploy-web.sh --settings`.

## API untuk aplikasi mobile

Alamat dasarnya `https://init-iot-dc.azurewebsites.net/api/v1`.

| Langkah | Permintaan |
|---|---|
| Masuk | `POST /auth/login` dengan `{"email", "password", "device_name"}`, dibalas `token` |
| Semua permintaan lain | header `Authorization: Bearer <token>` dan `Accept: application/json` |
| Ringkasan dan insiden aktif | `GET /overview` |
| Riwayat insiden | `GET /incidents` |
| Tangani insiden | `POST /incidents/{id}/acknowledge` |
| Keluar | `POST /auth/logout` |

Token berlaku 30 hari dan dicabut saat password diganti. Aplikasi native tidak terkena CORS. Untuk aplikasi berbasis WebView atau browser dari alamat lain, tambahkan alamatnya ke `CORS_ALLOWED_ORIGINS`.

## Aturan penting

- `psq-bt-apps` dipakai aplikasi produksi. INIT hanya boleh memakai akun `init_app` (maksimal 10 koneksi) dan database `db_init_iot`.
- Telemetri dan log keamanan lebih tua dari 14 hari dihapus otomatis tiap hari.
- `security/serang.py` dikunci ke `127.0.0.1`. Jangan diarahkan ke Azure.
