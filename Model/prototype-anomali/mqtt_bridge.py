"""
mqtt_bridge.py — Jembatan antara ESP32 (MQTT) dan API deteksi anomali (HTTP).

  ESP32 --publish--> {prefix}/rack/<id>/telemetry --> jembatan ini --> POST /readings (API)
  ESP32 <--subscribe-- {prefix}/rack/<id>/status  <-- jembatan ini <-- hasil API

Kenapa perlu jembatan?
  ESP32 di simulator Wokwi (atau di lapangan) tidak bisa langsung memanggil
  API yang berjalan di laptop. Keduanya sama-sama bisa terhubung ke broker MQTT.
  Di sistem asli, peran jembatan ini dipegang Laravel (subscriber MQTT).

Cara pakai:
  1. Terminal 1:  uvicorn api:app --port 8000
  2. Terminal 2:  python mqtt_bridge.py --prefix init-dc/KODE-UNIK-ANDA
     (prefix harus sama dengan TOPIC_PREFIX di sketch.ino)
"""

import argparse
import json
import urllib.error
import urllib.request

import paho.mqtt.client as mqtt


def post_reading(api_url, reading):
    req = urllib.request.Request(
        f"{api_url}/readings",
        data=json.dumps(reading).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.load(resp)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", required=True, help="awalan topik, sama dengan TOPIC_PREFIX di ESP32")
    parser.add_argument("--broker", default="broker.hivemq.com")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    telemetry_topic = f"{args.prefix}/rack/+/telemetry"

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"[X] Gagal terhubung ke broker: {reason_code}")
            return
        client.subscribe(telemetry_topic)
        print(f"[OK] Terhubung ke {args.broker}, mendengarkan: {telemetry_topic}")
        print("     Menunggu data dari ESP32...\n")

    def on_message(client, userdata, msg):
        try:
            reading = json.loads(msg.payload)
            rack = reading["rack_id"]
        except (ValueError, KeyError):
            print(f"[!] Pesan tidak valid di {msg.topic}: {msg.payload[:80]!r}")
            return

        try:
            result = post_reading(args.api, reading)
        except urllib.error.HTTPError as e:
            print(f"[!] API menolak data ({e.code}): {e.read().decode()[:200]}")
            return
        except urllib.error.URLError:
            print("[!] API tidak bisa dihubungi. Sudah menjalankan: uvicorn api:app --port 8000 ?")
            return

        reason = result["reasons"][0] if result["reasons"] else ""
        status_msg = {
            "status": result["status"],
            "score": result["score"],
            "reason": reason[:80],          # dipotong supaya muat di memori ESP32
            "alert": result["send_alert"],
        }
        client.publish(f"{args.prefix}/rack/{rack}/status", json.dumps(status_msg))

        print(f"Rak {rack}  in {reading['temp_inlet']:>5}  out {reading['temp_outlet']:>5}  "
              f"{reading['power_kw']:>5} kW  ->  {result['status']:<8} skor {result['score']:6.2f}")
        if result["send_alert"]:
            print(f"   !!! ALERT {result['alert']['severity']}:")
            for r in result["alert"]["reasons"].split("; "):
                print(f"       - {r}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    print(f"Menyambung ke broker {args.broker}:{args.port} ...")
    client.connect(args.broker, args.port)
    client.loop_forever()


if __name__ == "__main__":
    main()
