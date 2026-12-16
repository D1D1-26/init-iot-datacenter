// Pin dan pengaturan tetap Node #1. Wi-Fi, alamat broker, dan API key TIDAK ditulis di sini:
// semuanya disimpan di memori NVS ESP32 lewat perintah Serial (ketik "help" di Serial Monitor 115200).
#pragma once

#define FW_VERSION "1.0"

#define PIN_DHT_INLET 4
#define PIN_DHT_OUTLET 27
#define PIN_PZEM_RX 16  // RX2 <- TX PZEM (langsung, jadi PZEM wajib diberi 3,3 V, bukan 5 V)
#define PIN_PZEM_TX 17  // TX2 -> RX PZEM
#define PIN_SD_CS 5     // SPI: SCK 18, MISO 19, MOSI 23
#define OLED_ADDR 0x3C  // I2C: SDA 21, SCL 22

#define SAMPLE_MS 3000
#define ROC_SAMPLES 20        // 60 detik untuk menghitung laju suhu
#define PZEM_TRIES 3          // berapa kali PZEM dicoba sebelum dianggap AC padam
#define BATCH_LINES 8         // jumlah data per file antrean MicroSD
#define RAM_QUEUE_MAX 40      // cadangan di RAM jika MicroSD tidak terpasang
