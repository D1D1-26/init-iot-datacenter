# Simulasi Perangkat Keras (Wokwi) — Kelompok INIT

Panduan ini mensimulasikan **node sensor satu rak data center** di [Wokwi](https://wokwi.com) (simulator ESP32 gratis di browser), lalu menghubungkannya ke **API deteksi anomali** yang berjalan di laptop.

Dokumen ini bisa dipakai dengan dua cara:
- **Manual**: ikuti Bagian 1–4.
- **Lewat Claude dengan akses browser**: berikan file ini ke Claude, lalu minta *"ikuti Bagian 5"*.

> ✅ **Sudah diuji** pada 8 Des 2026: ESP32 di Wokwi → MQTT → jembatan → API → status kembali ke ESP32. LED hijau menyala saat normal, LED kuning saat suhu outlet dinaikkan ke 35°C (alasan dari server: *"Panas per kW (ΔT/kW) 3.81 °C/kW, lebih tinggi dari normal"*).

---

## Daftar isi

1. [Apa yang disimulasikan](#1-apa-yang-disimulasikan)
2. [Persiapan di laptop (API + jembatan MQTT)](#2-persiapan-di-laptop-api--jembatan-mqtt)
3. [Membuat proyek di Wokwi](#3-membuat-proyek-di-wokwi)
4. [Skenario uji](#4-skenario-uji)
5. [Instruksi untuk Claude (akses browser)](#5-instruksi-untuk-claude-akses-browser)
6. [Troubleshooting](#6-troubleshooting)
7. [Dari simulasi ke alat asli](#7-dari-simulasi-ke-alat-asli)
8. [Lampiran: kode lengkap](#8-lampiran-kode-lengkap)

---

## 1. Apa yang disimulasikan

```
┌──────────── WOKWI (browser) ────────────┐                         ┌──────── LAPTOP ────────┐
│ DS18B20 inlet ─┐                        │                         │                        │
│ DS18B20 outlet ┼─► ESP32 ──WiFi──► MQTT ┼──► broker.hivemq.com ──►│ mqtt_bridge.py         │
│ Potensiometer ─┘     │   (Wokwi-GUEST)  │      (broker publik)    │      │ POST /readings  │
│ Tombol "macet" ──────┤                  │                         │      ▼                 │
│ LCD 20x4 ◄───────────┤                  │◄── status ◄─────────────┤ api.py (model AI)      │
│ LED hijau/kuning/merah                  │                         │                        │
└─────────────────────────────────────────┘                         └────────────────────────┘
```

| Komponen simulasi | Pin ESP32 | Peran | Di alat asli |
|---|---|---|---|
| DS18B20 "inlet" (+ resistor 4,7 kΩ) | GPIO 18 | Suhu udara masuk (depan rak) | DS18B20 / SHT31 di depan rak |
| DS18B20 "outlet" (+ resistor 4,7 kΩ) | GPIO 19 | Suhu udara keluar (belakang rak) | DS18B20 / SHT31 di belakang rak |
| Potensiometer | GPIO 34 | Daya rak, 1,5–5,5 kW | Dibaca dari PDU/UPS (SNMP/Modbus) atau power meter |
| Tombol biru | GPIO 27 | Mode "sensor macet" (nilai dibekukan) | — (hanya untuk uji) |
| LED hijau / kuning / merah | GPIO 25 / 26 / 14 | Status NORMAL / WARNING / CRITICAL dari server | Opsional, indikator di rak |
| LCD 20x4 I2C | SDA 21, SCL 22 | Menampilkan suhu, daya, status, skor | Opsional |

**Kenapa lewat MQTT + jembatan?** ESP32 di Wokwi berjalan di server Wokwi, sehingga tidak bisa langsung memanggil API di `localhost` laptop Anda. Keduanya sama-sama bisa terhubung ke broker MQTT publik. Arsitektur ini juga sama dengan sistem aslinya nanti (ESP32 → MQTT → backend). Di sistem asli, peran `mqtt_bridge.py` dipegang oleh Laravel.

**Rak yang disimulasikan: `A1`**, karena hanya rak A1–A3 yang sudah punya model (dilatih dari data simulasi). Nilai normal rak A1:

| Data | Normal (rata-rata ± 2 standar deviasi) |
|---|---|
| Suhu inlet | 21,6 ± 0,7 °C |
| Suhu outlet | 31,5 ± 1,5 °C |
| Daya | 3,46 ± 0,36 kW |
| ΔT per kW | 2,86 ± 0,12 °C/kW |

---

## 2. Persiapan di laptop (API + jembatan MQTT)

Jalankan dari folder `prototype-anomali` (lihat README untuk membuat `.venv`).

**1. Pastikan model sudah dilatih** (cukup sekali):
```powershell
python simulate_data.py
```
```powershell
python train.py
```

**2. Pilih kode unik** untuk topik MQTT, misalnya `init-dc/tim-init-7x2k`. Broker publik bisa dilihat siapa saja, jadi kode unik mencegah data Anda tercampur dengan orang lain. **Jangan pernah mengirim data asli atau rahasia lewat broker publik.**

**3. Terminal 1, nyalakan API:**
```powershell
uvicorn api:app --port 8000
```

**4. Terminal 2, nyalakan jembatan** (ganti dengan kode unik Anda):
```powershell
python mqtt_bridge.py --prefix init-dc/tim-init-7x2k
```
Jika berhasil, akan muncul:
```
[OK] Terhubung ke broker.hivemq.com, mendengarkan: init-dc/tim-init-7x2k/rack/+/telemetry
     Menunggu data dari ESP32...
```

---

## 3. Membuat proyek di Wokwi

1. Buka **https://wokwi.com/projects/new/esp32**
2. Tab **`sketch.ino`**: hapus semua isinya, tempel kode dari [Lampiran 8.1](#81-sketchino).
   Lalu ubah baris berikut menjadi kode unik Anda:
   ```cpp
   const char*    TOPIC_PREFIX = "init-dc/GANTI-KODE-UNIK";
   ```
3. Tab **`diagram.json`**: hapus semua isinya, tempel kode dari [Lampiran 8.2](#82-diagramjson). Rangkaian akan langsung muncul di panel kanan.
4. **Library**: klik panah ▾ di sebelah tab → **New file…** → beri nama `libraries.txt` → tempel isi [Lampiran 8.3](#83-librariestxt).
   (Bisa juga lewat tab **Library Manager** → tombol **+** → cari dan klik setiap library.)
5. Klik tombol hijau **▶ (Start the simulation)**.
   - Tanpa login, kompilasi masuk antrean ±1–2 menit. Ini normal.
   - Serial Monitor (bawah) akan menampilkan `Menyambung WiFi... OK` lalu `Menyambung MQTT... OK`.
6. **Putar potensiometer ke tengah**, sampai LCD menampilkan daya ±3,4–3,5 kW. Posisi awalnya di paling kiri (1,5 kW), yang akan langsung dianggap anomali "daya turun drastis".
7. Tunggu beberapa data. LED **hijau** menyala dan LCD menampilkan `NORMAL`.

> ⏱️ Simulasi ESP32 + WiFi di Wokwi berjalan **±10–25% dari kecepatan asli** (lihat persentase di pojok kanan atas). Data dikirim tiap 5 detik *waktu simulasi*, artinya **±20–50 detik waktu nyata**. Bersabarlah.

> 💾 Tanpa login, proyek **tidak tersimpan**. Kalau ingin menyimpan, login ke Wokwi lalu klik **SAVE** (atur sebagai *private* jika tidak ingin dilihat publik).

---

## 4. Skenario uji

Saat simulasi berjalan, **klik sensor DS18B20** untuk memunculkan slider suhu, dan **putar knob potensiometer** untuk mengubah daya.

| # | Skenario | Cara memicu | Yang diharapkan | Lapis yang menangkap |
|---|---|---|---|---|
| 0 | Normal | inlet 21,6°C, outlet 31,5°C, daya ±3,46 kW | LED hijau, `NORMAL` | — |
| 1 | **Aliran udara terhambat** ✅ *teruji* | Outlet dinaikkan ke 34–35°C, daya tetap | LED kuning, alasan "Panas per kW lebih tinggi dari normal" | Z-score / Isolation Forest |
| 2 | Aliran udara sedikit terhambat (halus) | Outlet hanya dinaikkan ke 32,5°C | Kuning setelah beberapa data; alasan ΔT/kW | Fitur ΔT/kW |
| 3 | Pendinginan gagal | Inlet dinaikkan bertahap 22 → 24 → 26 → 28°C, outlet ikut dinaikkan dengan selisih yang sama | Kuning dulu (dini), lalu **merah** setelah inlet > 27°C | Z-score, lalu aturan ASHRAE |
| 4 | Lonjakan beban | Potensiometer diputar ke kanan (±5 kW), suhu tetap | Kuning, alasan "Daya lebih tinggi dari normal" | Z-score / IF |
| 5 | Server mati | Potensiometer diputar ke kiri (±1,7 kW) | Kuning, alasan "Daya lebih rendah dari normal" | Z-score / IF |
| 6 | Sensor macet | Tekan **tombol biru** sekali (LCD menampilkan `[MACET]`) | Setelah 10 data yang persis sama (±5–8 menit waktu nyata): kuning, alasan "Sensor macet" | Aturan |

**Catatan penting:**
- Notifikasi alert (`!!! ALERT BARU` di Serial Monitor, `!!! ALERT` di terminal jembatan) hanya muncul **sekali per kejadian**. Kalau rak belum normal lagi selama 15 menit, anomali berikutnya dianggap kejadian yang sama. LED dan status tetap berubah setiap data.
- Status model butuh **3 dari 5 data** anomali sebelum alert dikirim, jadi tunggu beberapa data.
- Untuk kembali normal: kembalikan slider/knob ke nilai normal, atau tekan tombol biru lagi untuk mematikan mode macet.

---

## 5. Instruksi untuk Claude (akses browser)

> Bagian ini ditulis untuk Claude yang punya akses ke browser pengguna (misalnya Claude in Chrome). Pengguna yang menjalankan langkah di laptop (Bagian 2). Claude mengerjakan bagian Wokwi.

**Tugas:** buat proyek Wokwi dari Lampiran 8, jalankan, lalu uji skenario di Bagian 4. Laporkan hasilnya ke pengguna.

**Batasan:**
- Jangan login, jangan membuat akun, dan jangan klik tombol berbayar ("Upgrade", "Wokwi Plans").
- Jangan klik **SHARE** atau **SAVE** tanpa persetujuan pengguna.
- Tanyakan dulu ke pengguna **kode unik `TOPIC_PREFIX`** yang dipakai jembatannya, lalu pakai kode yang sama persis di `sketch.ino`.

**Langkah:**

1. Buka `https://wokwi.com/projects/new/esp32` di tab baru.
2. **Isi kode lewat JavaScript, jangan mengetik manual.** Editor Wokwi (Monaco) otomatis menambah kurung/indentasi saat diketik, sehingga kode jadi rusak. Objek `monaco` tersedia global:
   ```js
   // sketch.ino (model sudah ada saat halaman terbuka)
   const m = monaco.editor.getModels().find(m => m.uri.toString() === 'vfs:sketch.ino');
   m.setValue(String.raw`...isi Lampiran 8.1...`);
   ```
   Pakai `String.raw` supaya `\n` di dalam `Serial.printf` tidak berubah menjadi baris baru.
3. Klik tab **diagram.json** sekali (supaya model `vfs:diagram.json` dibuat), lalu isi dengan cara yang sama dari Lampiran 8.2.
4. Library: buka tab **Library Manager** → klik **+** → ketik `PubSubClient` → klik hasil yang namanya persis `PubSubClient`. Setelah itu muncul tab `libraries.txt`. Klik tab itu, lalu isi lewat JavaScript (model yang URI-nya mengandung `libraries.txt`) dengan Lampiran 8.3.
5. Klik tombol hijau **▶**. Tunggu kompilasi (antrean ±1–2 menit). Tunggu hingga Serial Monitor menampilkan `Menyambung MQTT... OK`.
6. **Mengatur potensiometer**: drag mouse sering tidak memutar knob. Pakai:
   ```js
   const p = document.querySelector('wokwi-potentiometer');   // nilai 0–1023
   p.value = 501;                                              // 501 ≈ 3,46 kW
   p.dispatchEvent(new InputEvent('input', { detail: 501 }));
   ```
   Rumus: `nilai = (kW - 1.5) / 4.0 * 1023`. Contoh: 5,0 kW → 895, 1,7 kW → 51.
7. **Mengatur suhu sensor**: klik ikon sensor DS18B20 di panel simulasi sampai muncul panel "DALLAS DS18B20 TEMPERATURE SENSOR" dengan slider, lalu:
   ```js
   const s = document.querySelector('input[type=range]');
   Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(s, '35');
   s.dispatchEvent(new Event('input', { bubbles: true }));
   s.dispatchEvent(new Event('change', { bubbles: true }));
   ```
   Pastikan panel yang terbuka adalah sensor yang benar. Sensor **kiri** = inlet (GPIO 18), sensor **kanan** = outlet (GPIO 19).
8. Jalankan skenario di Bagian 4 satu per satu. Untuk setiap skenario, tunggu minimal 3 data (±1–2 menit waktu nyata), lalu catat: warna LED, isi LCD, dan baris `<- Server: ...` di Serial Monitor.
9. Laporkan ke pengguna dalam bentuk tabel: skenario, status yang diharapkan, status yang didapat, dan alasan dari server.

---

## 6. Troubleshooting

| Gejala | Penyebab & solusi |
|---|---|
| Serial: `Menyambung MQTT... gagal (kode -2)` terus | Broker sedang down/sibuk. Tunggu, atau ganti `MQTT_HOST` (dan `--broker` di jembatan) ke `test.mosquitto.org` |
| ESP32 mengirim data, tapi tidak ada balasan `<- Server` | (1) Jembatan belum jalan, (2) `TOPIC_PREFIX` ≠ `--prefix`, atau (3) API mati. Lihat terminal jembatan |
| Jembatan: `API tidak bisa dihubungi` | Jalankan `uvicorn api:app --port 8000` dulu |
| Jembatan: `API menolak data (404)` | `RACK_ID` belum punya model. Pakai `A1`, `A2`, atau `A3` |
| Status langsung WARNING, alasannya "Daya … lebih rendah" | Potensiometer masih di kiri. Putar ke tengah (±3,46 kW) |
| Status WARNING padahal nilai tampak normal | Cek ΔT/kW: outlet − inlet harus ≈ 2,86 × daya. Misalnya daya 3,46 kW → ΔT ≈ 9,9°C |
| Serial sering `Menyambung MQTT...` di tengah jalan | Pastikan ada `mqtt.setKeepAlive(60)`. Simulator lebih lambat dari waktu nyata, sehingga tanpa ini broker memutus koneksi |
| `!! Sensor DS18B20 tidak terbaca` | Kabel DQ/VCC/GND di diagram terlepas. Tempel ulang `diagram.json` |
| Kompilasi gagal "…h: No such file" | Library belum lengkap. Cek `libraries.txt` |
| Alert tidak muncul lagi saat anomali kedua | Normal: satu kejadian = satu alert. Kembalikan ke normal, tunggu 15 menit, atau restart API |

---

## 7. Dari simulasi ke alat asli

| Simulasi | Alat asli |
|---|---|
| Potensiometer = daya | Baca dari PDU/UPS via SNMP/Modbus. **Jangan** memotong kabel listrik rak produksi |
| `ADD_NOISE = true` (noise buatan) | Ubah ke `false`. Sensor asli sudah punya noise sendiri |
| Kirim tiap 5 detik | Kirim tiap **60 detik** (rata-rata pembacaan per menit) |
| Broker publik `broker.hivemq.com` | Broker sendiri (Mosquitto/EMQX) dengan **username/password + TLS** |
| `mqtt_bridge.py` | Laravel menjadi subscriber MQTT dan memanggil API |
| WiFi `Wokwi-GUEST` | WiFi/LAN data center (sebaiknya jaringan IoT terpisah) |
| Model dilatih dari data simulasi | **Latih ulang** dengan 2–4 minggu data asli |

---

## 8. Lampiran: kode lengkap

File yang sama tersedia di folder `hardware-sim/wokwi/`.

### 8.1 sketch.ino

```cpp
/*
  Simulasi node sensor rak data center — Kelompok INIT
  ---------------------------------------------------
  ESP32 + 2x DS18B20 (suhu inlet & outlet) + potensiometer (daya)
  + LCD 20x4 I2C + 3 LED status + tombol "sensor macet".

  Alur data:
    ESP32 --MQTT--> broker publik --> mqtt_bridge.py (PC) --> API deteksi anomali
    ESP32 <--MQTT-- status (NORMAL/WARNING/CRITICAL) <-------------'

  Di alat asli: daya dibaca dari PDU/UPS (SNMP/Modbus) atau power meter,
  bukan potensiometer. Bagian lain (sensor suhu, MQTT, LED) sama persis.
*/

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <LiquidCrystal_I2C.h>

// ============================ PENGATURAN ============================
const char*    WIFI_SSID    = "Wokwi-GUEST";        // WiFi bawaan simulator Wokwi
const char*    WIFI_PASS    = "";
const char*    MQTT_HOST    = "broker.hivemq.com";  // broker MQTT publik gratis
const uint16_t MQTT_PORT    = 1883;
const char*    TOPIC_PREFIX = "init-dc/GANTI-KODE-UNIK";  // WAJIB sama dengan mqtt_bridge.py
const char*    RACK_ID      = "A1";                 // rak yang sudah punya model

const unsigned long SEND_INTERVAL_MS = 5000;  // demo: 5 detik. Alat asli: 60000 (1 menit)
const float POWER_MIN_KW = 1.5;               // potensiometer diputar habis ke kiri
const float POWER_MAX_KW = 5.5;               // potensiometer diputar habis ke kanan
const bool  ADD_NOISE    = true;              // tiru noise sensor asli (lihat catatan di MD)
// ====================================================================

#define PIN_INLET   18
#define PIN_OUTLET  19
#define PIN_POWER   34
#define PIN_FREEZE  27
#define LED_GREEN   25
#define LED_YELLOW  26
#define LED_RED     14

OneWire wireIn(PIN_INLET), wireOut(PIN_OUTLET);
DallasTemperature sensorIn(&wireIn), sensorOut(&wireOut);
LiquidCrystal_I2C lcd(0x27, 20, 4);
WiFiClient net;
PubSubClient mqtt(net);

String topicTelemetry, topicStatus;
float lastIn = 0, lastOut = 0, lastPower = 0;
bool hasReading = false;
bool frozen = false;            // mode "sensor macet"
int lastButton = HIGH;
unsigned long lastSend = 0;
String status = "MENUNGGU";
float score = 0;

float noise(float amplitude) {
  return ADD_NOISE ? random(-100, 101) / 100.0 * amplitude : 0;
}

void setLeds(const String& s) {
  digitalWrite(LED_GREEN,  s == "NORMAL");
  digitalWrite(LED_YELLOW, s == "WARNING");
  digitalWrite(LED_RED,    s == "CRITICAL");
}

void showLcd() {
  char line[21];
  lcd.setCursor(0, 0);
  snprintf(line, sizeof line, "Rak %-3s %-12s", RACK_ID, status.c_str());
  lcd.print(line);
  lcd.setCursor(0, 1);
  snprintf(line, sizeof line, "In %4.1fC Out %4.1fC ", lastIn, lastOut);
  lcd.print(line);
  lcd.setCursor(0, 2);
  snprintf(line, sizeof line, "Daya %4.2fkW dT %4.1f", lastPower, lastOut - lastIn);
  lcd.print(line);
  lcd.setCursor(0, 3);
  snprintf(line, sizeof line, "Skor %6.2f %-8s", score, frozen ? "[MACET]" : "");
  lcd.print(line);
}

// Pesan status dari server (dikirim oleh mqtt_bridge.py)
void onMessage(char* topic, byte* payload, unsigned int length) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, length)) return;
  status = (const char*)(doc["status"] | "?");
  score = doc["score"] | 0.0;
  setLeds(status);
  showLcd();
  Serial.printf("<- Server: %s (skor %.2f) %s\n", status.c_str(), score,
                (const char*)(doc["reason"] | ""));
  if (doc["alert"] | false) Serial.println("   !!! ALERT BARU — teknisi akan diberi notifikasi");
}

void connectWifi() {
  Serial.print("Menyambung WiFi");
  WiFi.begin(WIFI_SSID, WIFI_PASS, 6);   // channel 6 = lebih cepat di Wokwi
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.println(" OK");
}

void connectMqtt() {
  while (!mqtt.connected()) {
    String clientId = "init-esp32-" + String((uint32_t)esp_random(), HEX);
    Serial.print("Menyambung MQTT... ");
    if (mqtt.connect(clientId.c_str())) {
      mqtt.subscribe(topicStatus.c_str());
      Serial.println("OK");
      Serial.println("   kirim ke  : " + topicTelemetry);
      Serial.println("   dengar di : " + topicStatus);
    } else {
      Serial.printf("gagal (kode %d), coba lagi 2 detik\n", mqtt.state());
      delay(2000);
    }
  }
}

void readSensors() {
  sensorIn.requestTemperatures();
  sensorOut.requestTemperatures();
  float tIn = sensorIn.getTempCByIndex(0);
  float tOut = sensorOut.getTempCByIndex(0);
  if (tIn == DEVICE_DISCONNECTED_C || tOut == DEVICE_DISCONNECTED_C) {
    Serial.println("!! Sensor DS18B20 tidak terbaca, cek kabel");
    return;
  }
  float ratio = analogRead(PIN_POWER) / 4095.0;
  lastIn = tIn + noise(0.1);
  lastOut = tOut + noise(0.1);
  lastPower = (POWER_MIN_KW + ratio * (POWER_MAX_KW - POWER_MIN_KW)) * (1 + noise(0.015));
  hasReading = true;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_FREEZE, INPUT_PULLUP);
  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_RED, OUTPUT);
  randomSeed(esp_random());

  lcd.init();
  lcd.backlight();
  lcd.print("INIT - Node Rak ");
  lcd.print(RACK_ID);
  lcd.setCursor(0, 1);
  lcd.print("Menyambung WiFi...");

  sensorIn.begin();
  sensorOut.begin();

  topicTelemetry = String(TOPIC_PREFIX) + "/rack/" + RACK_ID + "/telemetry";
  topicStatus    = String(TOPIC_PREFIX) + "/rack/" + RACK_ID + "/status";

  connectWifi();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setKeepAlive(60);   // simulator lebih lambat dari waktu nyata; cegah putus-sambung
  mqtt.setCallback(onMessage);
  connectMqtt();
  lcd.clear();
}

void loop() {
  if (!mqtt.connected()) connectMqtt();
  mqtt.loop();

  // Tombol biru: nyalakan/matikan mode "sensor macet"
  int button = digitalRead(PIN_FREEZE);
  if (button == LOW && lastButton == HIGH) {
    frozen = !frozen;
    Serial.println(frozen ? ">> Mode SENSOR MACET: nilai dibekukan" : ">> Sensor normal kembali");
    showLcd();
    delay(50);   // debounce
  }
  lastButton = button;

  if (millis() - lastSend < SEND_INTERVAL_MS) return;
  lastSend = millis();

  if (!frozen || !hasReading) readSensors();
  if (!hasReading) return;

  JsonDocument doc;
  doc["rack_id"] = RACK_ID;
  doc["temp_inlet"] = serialized(String(lastIn, 1));
  doc["temp_outlet"] = serialized(String(lastOut, 1));
  doc["power_kw"] = serialized(String(lastPower, 2));
  char buffer[160];
  serializeJson(doc, buffer);

  mqtt.publish(topicTelemetry.c_str(), buffer);
  Serial.printf("-> %s\n", buffer);
  showLcd();
}
```

### 8.2 diagram.json

```json
{
  "version": 1,
  "author": "Kelompok INIT",
  "editor": "wokwi",
  "parts": [
    { "type": "board-esp32-devkit-c-v4", "id": "esp", "top": 0, "left": 0, "attrs": {} },
    { "type": "wokwi-ds18b20", "id": "inlet", "top": -125, "left": -200, "attrs": { "temperature": "21.6" } },
    { "type": "wokwi-ds18b20", "id": "outlet", "top": -125, "left": -90, "attrs": { "temperature": "31.5" } },
    { "type": "wokwi-resistor", "id": "r_in", "top": -40, "left": -230, "rotate": 90, "attrs": { "value": "4700" } },
    { "type": "wokwi-resistor", "id": "r_out", "top": -40, "left": -120, "rotate": 90, "attrs": { "value": "4700" } },
    { "type": "wokwi-potentiometer", "id": "pot", "top": 150, "left": -230, "attrs": {} },
    { "type": "wokwi-pushbutton", "id": "btn", "top": 260, "left": -230, "attrs": { "color": "blue", "label": "Sensor macet" } },
    { "type": "wokwi-led", "id": "led_g", "top": 20, "left": 200, "attrs": { "color": "green", "label": "NORMAL" } },
    { "type": "wokwi-led", "id": "led_y", "top": 20, "left": 250, "attrs": { "color": "yellow", "label": "WARNING" } },
    { "type": "wokwi-led", "id": "led_r", "top": 20, "left": 300, "attrs": { "color": "red", "label": "CRITICAL" } },
    { "type": "wokwi-resistor", "id": "r_g", "top": 110, "left": 195, "rotate": 90, "attrs": { "value": "220" } },
    { "type": "wokwi-resistor", "id": "r_y", "top": 110, "left": 245, "rotate": 90, "attrs": { "value": "220" } },
    { "type": "wokwi-resistor", "id": "r_r", "top": 110, "left": 295, "rotate": 90, "attrs": { "value": "220" } },
    { "type": "wokwi-lcd2004", "id": "lcd", "top": 200, "left": 150, "attrs": { "pins": "i2c" } }
  ],
  "connections": [
    [ "esp:TX", "$serialMonitor:RX", "", [] ],
    [ "esp:RX", "$serialMonitor:TX", "", [] ],

    [ "inlet:VCC", "esp:3V3", "red", [] ],
    [ "inlet:GND", "esp:GND.1", "black", [] ],
    [ "inlet:DQ", "esp:18", "green", [] ],
    [ "r_in:1", "inlet:DQ", "green", [] ],
    [ "r_in:2", "esp:3V3", "red", [] ],

    [ "outlet:VCC", "esp:3V3", "red", [] ],
    [ "outlet:GND", "esp:GND.1", "black", [] ],
    [ "outlet:DQ", "esp:19", "orange", [] ],
    [ "r_out:1", "outlet:DQ", "orange", [] ],
    [ "r_out:2", "esp:3V3", "red", [] ],

    [ "pot:VCC", "esp:3V3", "red", [] ],
    [ "pot:GND", "esp:GND.1", "black", [] ],
    [ "pot:SIG", "esp:34", "blue", [] ],

    [ "btn:1.l", "esp:27", "blue", [] ],
    [ "btn:2.l", "esp:GND.1", "black", [] ],

    [ "led_g:A", "esp:25", "green", [] ],
    [ "led_g:C", "r_g:1", "black", [] ],
    [ "r_g:2", "esp:GND.2", "black", [] ],
    [ "led_y:A", "esp:26", "yellow", [] ],
    [ "led_y:C", "r_y:1", "black", [] ],
    [ "r_y:2", "esp:GND.2", "black", [] ],
    [ "led_r:A", "esp:14", "red", [] ],
    [ "led_r:C", "r_r:1", "black", [] ],
    [ "r_r:2", "esp:GND.2", "black", [] ],

    [ "lcd:VCC", "esp:5V", "red", [] ],
    [ "lcd:GND", "esp:GND.2", "black", [] ],
    [ "lcd:SDA", "esp:21", "purple", [] ],
    [ "lcd:SCL", "esp:22", "gray", [] ]
  ],
  "dependencies": {}
}
```

### 8.3 libraries.txt

```
# Library Arduino yang dipakai sketch.ino (Wokwi memasangnya otomatis)
PubSubClient
ArduinoJson
OneWire
DallasTemperature
LiquidCrystal I2C
```
