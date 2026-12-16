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
