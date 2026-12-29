# Desain Sistem INIT (versi demo Expo)

Disetujui 16 Desember 2026. Kode ada di folder `broker`, `web`, `ai-service`, `simulator`, `firmware`, `security`.
Folder `Model` adalah prototipe lama dan tidak diubah.

## Alur

```
ESP32 asli (NODE-01) ──TLS-PSK 8883──┐
                                     ├─► Broker MQTT ─► Laravel (mqtt:listen) ─► PostgreSQL
Simulator (NODE-02..04) ──127.0.0.1──┘        ▲               │  ▲
                                              │               ▼  │
                              status/perintah ┘          Layanan AI (FastAPI)

Browser NOC / HP teknisi ──► Laravel (web + REST /api/v1) ─► PostgreSQL
```

## Topik MQTT

| Topik | Arah | Isi |
|---|---|---|
| `init/nodes/{node_id}/telemetry` | node → server | Payload JSON satu pembacaan, tiap `sample_interval_s` (awal 3 detik), termasuk `edge_anomaly_flag`, `edge_alarm`, dan `device_health.config_rev` |
| `init/nodes/{node_id}/batch` | node → server | `{"batch_id": "...", "items": [payload, ...]}` dari antrean MicroSD |
| `init/nodes/{node_id}/online` | node → server | `online` / `offline` (retained, Last Will) |
| `init/nodes/{node_id}/status` | server → node | Hasil AI untuk OLED, termasuk `server_time_ms` (jam cadangan saat lewat USB; lewat Wi-Fi node memakai NTP) dan `config` jika pengaturan di node sudah usang |
| `init/nodes/{node_id}/command` | server → node | `batch_ack`, `config` (pengaturan node), atau `sim` untuk node simulasi |
| `init/system/security` | broker → server | Percobaan login gagal dan pelanggaran hak akses topik |

Node hanya boleh menulis ke topiknya sendiri dan membaca `status` serta `command` miliknya.

**Pengaturan node** (batas suhu, kelembapan, tegangan, daya, profil pendingin, interval, status aktif) disimpan di tabel `nodes` dan dipakai tiga pihak: AI, penjaga cadangan di server, dan alarm di perangkat.

- Dikirim saat disimpan di web, saat node tersambung, dan di balasan telemetri selama `config_rev` dari node belum sama. Jadi kiriman yang terlewat selalu tersusul.
- ESP32 menyimpannya di NVS dan menolak nilai yang tidak masuk akal. Tanpa jaringan, alarm lokal tetap memakai batas terakhir.
- Perangkat HTTP bisa mengambilnya lewat `GET /api/v1/nodes/{node_id}/config` (header `X-Node-Id` dan `X-Api-Key`).
- Jika layanan AI mati, `FallbackGuard` tetap memeriksa batas pasti. Insidennya diberi lapis "cadangan server (AI mati)".

## Payload

Sama dengan kontrak di spesifikasi, dengan tambahan:

- `rack_thermal.temp_outlet_c`: DHT22 kedua (belakang rak), dasar fitur ΔT/kW.
- `pre_ups_power.sensor_status`: `OK`, `NO_RESPONSE` (PZEM pernah terbaca lalu diam, artinya AC padam), atau
  `NOT_DETECTED` (belum pernah terbaca sejak menyala, artinya masalah kabel/sensor, bukan listrik padam).
- `timestamp_utc` boleh `null` jika jam node belum tersinkron; server memakai waktu terima.

## Diagnosis

| Keluarga | Label |
|---|---|
| power | `POWER_BLACKOUT_PRE_UPS`, `LOCAL_DEPT_BLACKOUT`, `GLOBAL_POWER_OUTAGE`, `VOLTAGE_SAG`, `OVERVOLTAGE`, `VOLTAGE_FLUCTUATION` |
| thermal | `THERMAL_ANOMALY_RISK`, `AIRFLOW_RESTRICTION`, `CONDENSATION_RISK` |
| server | `NON_POWER_SERVER_DOWN`, `LOAD_DROP`, `LOAD_SPIKE` |
| sensor | `SENSOR_STUCK`, `SENSOR_FAULT` |
| connectivity | `NODE_OFFLINE` |
| pattern | `PATTERN_ANOMALY` |

Satu kejadian = satu insiden per keluarga per node. Label dapat naik (mis. `LOCAL_DEPT_BLACKOUT` → `GLOBAL_POWER_OUTAGE`)
tanpa membuat insiden baru. Insiden selesai setelah kondisinya hilang 15 detik.
