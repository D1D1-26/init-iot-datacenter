/*
 * INIT - Node #1 (ESP32-V1 30P)
 *
 * Inti 1 (loop)    : baca PZEM-004T + 2x DHT22 tiap 3 detik, hitung fitur turunan, OLED, perintah Serial
 * Inti 0 (netTask) : Wi-Fi, MQTT di atas TLS-PSK, antrean MicroSD
 *
 * Saat jaringan putus, data disimpan di MicroSD (/queue/batch_*.jsonl) lalu dikirim berurutan.
 * File baru dihapus setelah server membalas batch_ack.
 */
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <NetworkClientSecure.h>
#include <PZEM004Tv30.h>
#include <Preferences.h>
#include <PubSubClient.h>
#include <SD.h>
#include <SPI.h>
#include <WiFi.h>
#include <Wire.h>
#include <deque>
#include <mbedtls/sha256.h>
#include <sys/time.h>

#include "config.h"

// Data bersama antar-inti. Dideklarasikan di atas karena Arduino menyisipkan prototipe fungsi di sini.
struct Shared {
  char status[12] = "";
  char label[32] = "";
  char reason[64] = "";
  uint32_t statusAt = 0;   // millis() saat status terakhir diterima
  uint32_t bridgeAt = 0;   // millis() saat jembatan USB terakhir membalas
  bool mqtt = false;
  bool sdOk = false;
  int queued = 0;          // jumlah file/data yang menunggu dikirim
  int rssi = 0;
} shared;

// ---------------------------------------------------------------- Pengaturan di NVS
struct Settings {
  String ssid, pass, broker, node, key;
  uint16_t port = 8883;
} cfg;
Preferences prefs;

void loadSettings() {
  prefs.begin("init", true);
  cfg.ssid = prefs.getString("ssid", "");
  cfg.pass = prefs.getString("pass", "");
  cfg.broker = prefs.getString("broker", "");
  cfg.port = prefs.getUShort("port", 8883);
  cfg.node = prefs.getString("node", "INIT-NODE-01");
  cfg.key = prefs.getString("key", "");
  prefs.end();
}

void saveSetting(const char* name, const String& value) {
  prefs.begin("init", false);
  prefs.putString(name, value);
  prefs.end();
}

// ---------------------------------------------------------------- Data bersama antar-inti
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
QueueHandle_t outbox;      // String* dari loop ke netTask
uint32_t bootId;

Shared snapshot() {
  portENTER_CRITICAL(&mux);
  Shared s = shared;
  portEXIT_CRITICAL(&mux);
  return s;
}
bool recent(uint32_t at, uint32_t limit) { return at != 0 && millis() - at < limit; }
bool bridgeAlive() { return recent(snapshot().bridgeAt, 10000); }

// ---------------------------------------------------------------- Waktu (tanpa RTC: dari server/NTP)
int64_t epochMs() {
  timeval tv;
  gettimeofday(&tv, nullptr);
  return (int64_t)tv.tv_sec * 1000 + tv.tv_usec / 1000;
}
bool clockReady() { return epochMs() > 1735689600000LL; }  // sesudah 1 Januari 2025

void syncClock(int64_t serverMs) {
  if (serverMs < 1735689600000LL || llabs(serverMs - epochMs()) < 400) return;
  timeval tv = {(time_t)(serverMs / 1000), (suseconds_t)((serverMs % 1000) * 1000)};
  settimeofday(&tv, nullptr);
}

String isoTime(int64_t ms) {
  time_t s = ms / 1000;
  tm t;
  gmtime_r(&s, &t);
  char out[32];
  size_t n = strftime(out, sizeof(out), "%Y-%m-%dT%H:%M:%S", &t);
  snprintf(out + n, sizeof(out) - n, ".%03dZ", (int)(ms % 1000));
  return out;
}

// ---------------------------------------------------------------- Sensor
DHT dhtInlet(PIN_DHT_INLET, DHT22), dhtOutlet(PIN_DHT_OUTLET, DHT22);
PZEM004Tv30 pzem(Serial2, PIN_PZEM_RX, PIN_PZEM_TX);
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
bool oledOk = false;

/** Satu kali gagal baca DHT22 itu wajar, jadi nilai lama dipakai paling lama 2 siklus. */
struct Held {
  float value = NAN;
  int misses = 99;
  float update(float v) {
    if (isnan(v)) {
      if (++misses > 2) value = NAN;
    } else {
      value = v;
      misses = 0;
    }
    return value;
  }
};
Held tIn, hIn, tOut;

struct Reading {
  float tIn, tOut, rh, dew, roc;
  float volt, amp, watt, va, pf, hz, kwh, vroc;
  const char* sensor;
} now;

std::deque<float> temps;
float prevVolt = NAN, lastKwh = NAN;
bool pzemSeen = false;
uint32_t seq = 0;

float dewPoint(float t, float rh) {
  if (isnan(t) || isnan(rh)) return NAN;
  float g = log(max(rh, 1.0f) / 100) + 17.62f * t / (243.12f + t);
  return 243.12f * g / (17.62f - g);
}

/** Kemiringan garis suhu 60 detik terakhir, °C per menit. Rumusnya sama dengan simulator. */
float tempSlope(float t) {
  if (isnan(t)) {
    temps.clear();
    return NAN;
  }
  temps.push_back(t);
  if (temps.size() > ROC_SAMPLES) temps.pop_front();
  int n = temps.size();
  if (n < 5) return 0;
  float mx = (n - 1) / 2.0f, my = 0, num = 0, den = 0;
  for (float v : temps) my += v / n;
  for (int i = 0; i < n; i++) {
    num += (i - mx) * (temps[i] - my);
    den += (i - mx) * (i - mx);
  }
  return num / den * 60000.0f / SAMPLE_MS;
}

void readSensors() {
  now.tIn = tIn.update(dhtInlet.readTemperature());
  now.rh = hIn.update(dhtInlet.readHumidity());
  now.tOut = tOut.update(dhtOutlet.readTemperature());
  now.dew = dewPoint(now.tIn, now.rh);
  now.roc = tempSlope(now.tIn);

  // Satu kali gagal baca Modbus bukan berarti padam, jadi dicoba ulang sebelum memutuskan
  float v = pzem.voltage();
  for (int i = 1; pzemSeen && isnan(v) && i < PZEM_TRIES; i++) {
    delay(220);  // pustaka PZEM menyimpan hasil lama selama 200 ms
    v = pzem.voltage();
  }
  if (isnan(v)) {
    now.volt = now.amp = now.watt = now.va = now.pf = now.hz = now.vroc = NAN;
    now.kwh = lastKwh;
    prevVolt = NAN;
    // PZEM mendapat daya komunikasi dari AC: pernah terbaca lalu diam = listrik padam
    now.sensor = !pzemSeen ? "NOT_DETECTED" : "NO_RESPONSE";
    return;
  }
  pzemSeen = true;
  now.volt = v;
  now.amp = pzem.current();
  now.watt = pzem.power();
  now.pf = pzem.pf();
  now.hz = pzem.frequency();
  now.kwh = lastKwh = pzem.energy();
  now.va = now.volt * now.amp;
  now.vroc = isnan(prevVolt) ? 0 : (v - prevVolt) * 1000 / SAMPLE_MS;
  prevVolt = v;
  now.sensor = "OK";
}

bool blackout() { return pzemSeen && (isnan(now.volt) || now.volt < 10); }

void put(JsonObject o, const char* key, float v, int digits) {
  if (isnan(v)) o[key] = nullptr;
  else o[key] = serialized(String(v, digits));
}

String buildPayload() {
  Shared s = snapshot();
  JsonDocument d;
  d["node_id"] = cfg.node;
  if (clockReady()) d["timestamp_utc"] = isoTime(epochMs());
  else d["timestamp_utc"] = nullptr;
  d["is_buffered_data"] = false;
  d["batch_seq_id"] = ++seq;
  JsonObject h = d["device_health"].to<JsonObject>();
  h["power_source_mode"] = blackout() ? "UPS_BACKUP" : "AC_MAINS";
  h["network_link_type"] = s.mqtt ? "WIFI" : bridgeAlive() ? "USB_SERIAL" : "OFFLINE";
  if (s.rssi < 0) h["wifi_rssi_dbm"] = s.rssi;
  else h["wifi_rssi_dbm"] = nullptr;
  h["pending_queue_files"] = s.queued;
  JsonObject t = d["rack_thermal"].to<JsonObject>();
  put(t, "temp_inlet_c", now.tIn, 1);
  put(t, "temp_outlet_c", now.tOut, 1);
  put(t, "humidity_inlet_rh", now.rh, 1);
  put(t, "dew_point_c", now.dew, 1);
  put(t, "thermal_roc_c_min", now.roc, 2);
  JsonObject p = d["pre_ups_power"].to<JsonObject>();
  put(p, "ac_voltage_rms", now.volt, 1);
  put(p, "ac_current_rms", now.amp, 3);
  put(p, "active_power_w", now.watt, 1);
  put(p, "apparent_power_va", now.va, 1);
  put(p, "power_factor", now.pf, 2);
  put(p, "ac_frequency_hz", now.hz, 1);
  put(p, "energy_total_kwh", now.kwh, 3);
  put(p, "voltage_roc_v_s", now.vroc, 2);
  p["sensor_status"] = now.sensor;
  String out;
  serializeJson(d, out);
  return out;
}

// ---------------------------------------------------------------- Pesan dari server
void onStatus(const uint8_t* data, size_t len, bool viaUsb) {
  JsonDocument d;
  if (deserializeJson(d, data, len)) return;
  syncClock(d["server_time_ms"] | 0LL);
  portENTER_CRITICAL(&mux);
  strlcpy(shared.status, d["status"] | "", sizeof(shared.status));
  strlcpy(shared.label, d["label"] | "", sizeof(shared.label));
  strlcpy(shared.reason, d["reason"] | "", sizeof(shared.reason));
  shared.statusAt = millis() | 1;
  if (viaUsb) shared.bridgeAt = millis() | 1;
  portEXIT_CRITICAL(&mux);
}

// ---------------------------------------------------------------- Antrean offline (hanya dipakai netTask)
std::deque<String> ramQueue;
uint32_t fileFirst = 1, fileLast = 0;  // nomor file tertua dan terbaru
int linesInLast = 0;
bool sdOk = false;

String queuePath(uint32_t n) {
  char p[40];
  snprintf(p, sizeof(p), "/queue/batch_%08lu.jsonl", (unsigned long)n);
  return p;
}

void openQueue() {
  SPI.begin(18, 19, 23, PIN_SD_CS);
  sdOk = SD.begin(PIN_SD_CS, SPI, 4000000);
  if (!sdOk) return;
  if (!SD.exists("/queue")) SD.mkdir("/queue");
  uint32_t lo = UINT32_MAX, hi = 0;
  File dir = SD.open("/queue");
  for (File f = dir.openNextFile(); f; f = dir.openNextFile()) {
    unsigned long n;
    if (sscanf(f.name(), "batch_%lu.jsonl", &n) == 1) {
      lo = min(lo, (uint32_t)n);
      hi = max(hi, (uint32_t)n);
    }
    f.close();
  }
  dir.close();
  if (hi) {
    fileFirst = lo;
    fileLast = hi;
    linesInLast = BATCH_LINES;  // lanjut ke file baru, jangan menambah file lama
  }
}

int queueCount() { return (sdOk ? (int)(fileLast + 1 - fileFirst) : 0) + (ramQueue.size() + BATCH_LINES - 1) / BATCH_LINES; }

void enqueue(String line) {
  line.replace("\"is_buffered_data\":false", "\"is_buffered_data\":true");
  if (sdOk) {
    bool fresh = fileLast < fileFirst || linesInLast >= BATCH_LINES;
    File f = SD.open(queuePath(fresh ? fileLast + 1 : fileLast), FILE_APPEND);
    if (f && f.println(line) > line.length()) {
      f.close();
      if (fresh) {
        fileLast++;
        linesInLast = 0;
      }
      linesInLast++;
      return;
    }
    if (f) f.close();
    sdOk = false;
    Serial.println("# MicroSD gagal ditulis, antrean pindah ke RAM");
  }
  ramQueue.push_back(line);
  if (ramQueue.size() > RAM_QUEUE_MAX) ramQueue.pop_front();
}

/** Data yang disimpan sebelum jam tersinkron hanya punya millis(); waktunya dihitung mundur dari sekarang. */
String finalizeLine(const String& line) {
  JsonDocument d;
  if (deserializeJson(d, line)) return "";   // baris terpotong karena listrik mati saat menulis
  if (d["timestamp_utc"].isNull()) {
    if ((d["_boot"] | 0UL) != bootId || !clockReady()) return "";
    d["timestamp_utc"] = isoTime(epochMs() - (int64_t)(millis() - (d["_ms"] | 0UL)));
  }
  d.remove("_boot");
  d.remove("_ms");
  String out;
  serializeJson(d, out);
  return out;
}

// ---------------------------------------------------------------- Jaringan
NetworkClientSecure tls;
PubSubClient mqtt(tls);
std::deque<String> unacked;        // sudah dikirim, belum dibalas server
String pendingBatch;               // batch_id yang menunggu batch_ack
bool pendingFromSd = false, batchAcked = false;
size_t pendingRam = 0;
uint32_t batchSentAt = 0;
char pskHex[65];

void makePsk() {
  uint8_t hash[32];
  mbedtls_sha256((const uint8_t*)cfg.key.c_str(), cfg.key.length(), hash, 0);
  for (int i = 0; i < 32; i++) sprintf(pskHex + i * 2, "%02x", hash[i]);
}

String topic(const char* leaf) { return "init/nodes/" + cfg.node + "/" + leaf; }

void onMessage(char* name, byte* data, unsigned int len) {
  if (topic("status") == name) {
    if (!unacked.empty()) unacked.pop_front();
    onStatus(data, len, false);
    return;
  }
  JsonDocument d;
  if (deserializeJson(d, data, len)) return;
  if (d["type"] == "batch_ack" && pendingBatch.length() && pendingBatch == (d["batch_id"] | "")) batchAcked = true;
}

void connectMqtt() {
  tls.stop();
  tls.setPreSharedKey(cfg.node.c_str(), pskHex);
  tls.setHandshakeTimeout(6);
  tls.setConnectionTimeout(3000);
  mqtt.setServer(cfg.broker.c_str(), cfg.port);
  bool ok = mqtt.connect(cfg.node.c_str(), cfg.node.c_str(), cfg.key.c_str(), topic("online").c_str(), 1, true, "offline");
  if (!ok) {
    char err[80] = "";
    tls.lastError(err, sizeof(err));
    Serial.printf("# MQTT %s:%u gagal, kode %d %s\n", cfg.broker.c_str(), cfg.port, mqtt.state(), err);
    return;
  }
  mqtt.subscribe(topic("status").c_str());
  mqtt.subscribe(topic("command").c_str(), 1);
  mqtt.publish(topic("online").c_str(), "online", true);
  Serial.println("# MQTT tersambung lewat TLS-PSK");
}

void sendBatch() {
  std::vector<String> lines;
  pendingFromSd = sdOk && fileFirst <= fileLast;
  if (pendingFromSd) {
    if (fileFirst == fileLast) linesInLast = BATCH_LINES;  // data baru masuk ke file berikutnya
    File f = SD.open(queuePath(fileFirst), FILE_READ);
    while (f && f.available()) {
      String l = finalizeLine(f.readStringUntil('\n'));
      if (l.length()) lines.push_back(l);
    }
    if (f) f.close();
  } else {
    pendingRam = min((size_t)BATCH_LINES, ramQueue.size());
    for (size_t i = 0; i < pendingRam; i++) {
      String l = finalizeLine(ramQueue[i]);
      if (l.length()) lines.push_back(l);
    }
  }
  pendingBatch = cfg.node + "-" + String(bootId, HEX) + "-" + String(millis());
  batchAcked = lines.empty();        // tidak ada isi yang bisa diselamatkan: langsung buang
  batchSentAt = millis();
  if (lines.empty()) return;

  String head = "{\"batch_id\":\"" + pendingBatch + "\",\"items\":[";
  size_t total = head.length() + 2 + lines.size() - 1;
  for (auto& l : lines) total += l.length();
  mqtt.beginPublish(topic("batch").c_str(), total, false);
  mqtt.print(head);
  for (size_t i = 0; i < lines.size(); i++) {
    if (i) mqtt.print(",");
    mqtt.print(lines[i]);
  }
  mqtt.print("]}");
  mqtt.endPublish();
  Serial.printf("# Mengirim %u data tertunda\n", (unsigned)lines.size());
}

void finishBatch() {
  if (pendingFromSd) {
    SD.remove(queuePath(fileFirst));
    fileFirst++;
  } else {
    for (size_t i = 0; i < pendingRam && !ramQueue.empty(); i++) ramQueue.pop_front();
  }
  pendingBatch = "";
  batchAcked = false;
}

void netTask(void*) {
  openQueue();
  makePsk();
  mqtt.setCallback(onMessage);
  mqtt.setBufferSize(2048);
  mqtt.setKeepAlive(10);
  mqtt.setSocketTimeout(4);
  bool configured = cfg.ssid.length() && cfg.broker.length() && cfg.key.length();
  if (cfg.ssid.length()) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(cfg.ssid.c_str(), cfg.pass.c_str());
    configTime(0, 0, "pool.ntp.org", "time.google.com");
  }
  uint32_t lastTry = 0;
  bool wasOnline = false;

  for (;;) {
    bool online = configured && WiFi.status() == WL_CONNECTED && mqtt.loop();
    if (wasOnline && !online) {
      // Pesan yang belum dibalas server mungkin hilang. Server mengabaikan data ganda, jadi aman dikirim ulang.
      for (auto& l : unacked) enqueue(l);
      unacked.clear();
      pendingBatch = "";
      batchAcked = false;
    }
    wasOnline = online;
    if (!online && configured && WiFi.status() == WL_CONNECTED && millis() - lastTry > 3000) {
      connectMqtt();
      lastTry = millis();
      wasOnline = online = mqtt.connected();
    }

    String* item;
    while (xQueueReceive(outbox, &item, 0) == pdTRUE) {
      if (online && mqtt.publish(topic("telemetry").c_str(), item->c_str())) {
        unacked.push_back(*item);
        if (unacked.size() > 10) unacked.pop_front();
      } else if (!bridgeAlive()) {
        item->remove(item->length() - 1);
        *item += ",\"_boot\":" + String(bootId) + ",\"_ms\":" + String(millis()) + "}";
        enqueue(*item);
      }
      delete item;
    }

    if (online) {
      if (batchAcked) finishBatch();
      else if (pendingBatch.length() && millis() - batchSentAt > 10000) pendingBatch = "";  // kirim ulang
      if (!pendingBatch.length() && clockReady() && queueCount() > 0) sendBatch();
    }

    // RSSI dibaca di luar critical section: WiFi.RSSI() memakai mutex, dan menunggu mutex saat interrupt mati membuat ESP32 reset
    int rssi = WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0;
    int queued = queueCount();
    portENTER_CRITICAL(&mux);
    shared.mqtt = online;
    shared.sdOk = sdOk;
    shared.queued = queued;
    shared.rssi = rssi;
    portEXIT_CRITICAL(&mux);
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}

// ---------------------------------------------------------------- OLED
String show(float v, int digits) { return isnan(v) ? String("--") : String(v, digits); }

void draw() {
  if (!oledOk) return;
  Shared s = snapshot();
  bool fresh = recent(s.statusAt, 12000);
  const char* title = "NORMAL";
  if (blackout()) title = "PLN PADAM";           // diputuskan sendiri oleh node, tanpa menunggu server
  else if (!fresh) title = "LOKAL";
  else if (!strcmp(s.status, "CRITICAL")) title = "KRITIS";
  else if (!strcmp(s.status, "WARNING")) title = "PERINGATAN";
  bool alarm = blackout() || (fresh && strcmp(s.status, "NORMAL") && strcmp(s.status, "PENDING"));

  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.print(cfg.node);
  oled.setCursor(104, 0);
  oled.print(s.mqtt ? "WIFI" : bridgeAlive() ? " USB" : " OFF");
  if (alarm) {
    oled.fillRect(0, 11, 128, 18, SSD1306_WHITE);
    oled.setTextColor(SSD1306_BLACK);
  }
  oled.setTextSize(2);
  oled.setCursor(4, 13);
  oled.print(title);
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 33);
  oled.print(show(now.volt, 1) + "V " + show(now.amp, 2) + "A " + show(now.watt, 0) + "W");
  oled.setCursor(0, 44);
  oled.print("In " + show(now.tIn, 1) + "C Out " + show(now.tOut, 1) + "C");
  oled.setCursor(0, 55);
  if (s.queued) oled.print("Antrean " + String(s.queued) + (s.sdOk ? " file SD" : " blok RAM"));
  else if (alarm && fresh && s.reason[0]) oled.print(String(s.reason).substring(0, 21));
  else oled.print("RH " + show(now.rh, 0) + "% Embun " + show(now.dew, 1) + "C");
  oled.display();
}

// ---------------------------------------------------------------- Perintah Serial
void showInfo() {
  Shared s = snapshot();
  Serial.printf("# INIT firmware %s, node %s\n", FW_VERSION, cfg.node.c_str());
  Serial.printf("# Wi-Fi    : %s, %s\n", cfg.ssid.length() ? cfg.ssid.c_str() : "(belum diisi)",
                WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "tidak tersambung");
  Serial.printf("# Broker   : %s:%u, %s\n", cfg.broker.length() ? cfg.broker.c_str() : "(belum diisi)", cfg.port, s.mqtt ? "tersambung" : "putus");
  Serial.printf("# API key  : %s\n", cfg.key.length() ? "terisi" : "(belum diisi)");
  Serial.printf("# Jam      : %s\n", clockReady() ? isoTime(epochMs()).c_str() : "belum sinkron");
  Serial.printf("# MicroSD  : %s, antrean %d\n", s.sdOk ? "OK" : "tidak terbaca", s.queued);
  Serial.printf("# OLED     : %s\n", oledOk ? "OK" : "tidak terbaca");
  Serial.printf("# DHT22    : inlet %s C, outlet %s C\n", show(now.tIn, 1).c_str(), show(now.tOut, 1).c_str());
  Serial.printf("# PZEM     : %s, %s V\n", now.sensor ? now.sensor : "-", show(now.volt, 1).c_str());
}

void command(String line) {
  line.trim();
  if (line.startsWith("S:")) return onStatus((const uint8_t*)line.c_str() + 2, line.length() - 2, true);
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp), arg = sp < 0 ? "" : line.substring(sp + 1);
  if (cmd == "wifi") {
    int bar = arg.indexOf('|');
    saveSetting("ssid", bar < 0 ? arg : arg.substring(0, bar));
    saveSetting("pass", bar < 0 ? "" : arg.substring(bar + 1));
    Serial.println("# Wi-Fi disimpan. Ketik: reboot");
  } else if (cmd == "broker") {
    int s2 = arg.indexOf(' ');
    saveSetting("broker", s2 < 0 ? arg : arg.substring(0, s2));
    prefs.begin("init", false);
    prefs.putUShort("port", s2 < 0 ? 8883 : arg.substring(s2 + 1).toInt());
    prefs.end();
    Serial.println("# Broker disimpan. Ketik: reboot");
  } else if (cmd == "node" || cmd == "key") {
    saveSetting(cmd.c_str(), arg);
    Serial.println("# " + cmd + " disimpan. Ketik: reboot");
  } else if (cmd == "show") {
    showInfo();
  } else if (cmd == "reboot") {
    Serial.println("# Menyalakan ulang");
    Serial.flush();
    ESP.restart();
  } else if (cmd.length()) {
    Serial.println("# Perintah: show | wifi SSID|PASSWORD | broker IP [PORT] | node ID | key APIKEY | reboot");
  }
}

void pollSerial() {
  static String buffer;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      command(buffer);
      buffer = "";
    } else if (c != '\r' && buffer.length() < 600) {
      buffer += c;
    }
  }
}

// ---------------------------------------------------------------- Utama
void setup() {
  Serial.setRxBufferSize(1024);
  Serial.begin(115200);
  bootId = esp_random();
  loadSettings();
  Wire.begin(21, 22);
  Wire.beginTransmission(OLED_ADDR);
  oledOk = Wire.endTransmission() == 0 && oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  dhtInlet.begin();
  dhtOutlet.begin();
  outbox = xQueueCreate(20, sizeof(String*));
  xTaskCreatePinnedToCore(netTask, "net", 16384, nullptr, 1, nullptr, 0);
  delay(1500);   // DHT22 perlu waktu sejak menyala
}

void loop() {
  static uint32_t next = millis();
  pollSerial();
  if ((int32_t)(millis() - next) < 0) {
    delay(5);
    return;
  }
  next += SAMPLE_MS;
  readSensors();
  String* payload = new String(buildPayload());
  Serial.print("T:");
  Serial.println(*payload);
  if (xQueueSend(outbox, &payload, 0) != pdTRUE) delete payload;
  draw();
}
