"""
demo_kirim_data.py — Pura-pura jadi ESP32: mengirim data ke API satu per satu.

Data diambil dari data uji di sekitar salah satu anomali, lalu dikirim
ke API secepatnya (bukan tiap menit) supaya demo cepat selesai.

Cara pakai:
  1. Terminal 1:  uvicorn api:app --port 8000
  2. Terminal 2:  python demo_kirim_data.py
                  python demo_kirim_data.py --event 5      (pilih anomali lain, 1–18)
"""

import argparse
import json
import urllib.request

import pandas as pd

import config

API = "http://127.0.0.1:8000/readings"


def send(row):
    body = json.dumps({
        "rack_id": row.rack_id,
        "timestamp": row.timestamp,
        "temp_inlet": row.temp_inlet,
        "temp_outlet": row.temp_outlet,
        "power_kw": row.power_kw,
    }).encode()
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", type=int, default=1, help="nomor anomali di data/test_events.csv")
    args = parser.parse_args()

    events = pd.read_csv(config.DATA_DIR / "test_events.csv", parse_dates=["start", "end"])
    ev = events[events.event_id == args.event].iloc[0]
    test = pd.read_csv(config.DATA_DIR / "test_with_anomalies.csv", parse_dates=["timestamp"])
    rows = test[(test.rack_id == ev.rack_id)
                & test.timestamp.between(ev.start - pd.Timedelta(minutes=20), ev.end + pd.Timedelta(minutes=5))]

    print(f"Mengirim {len(rows)} data Rak {ev.rack_id} — {ev.description}\n")
    for row in rows.assign(timestamp=rows.timestamp.astype(str)).itertuples():
        r = send(row)
        mark = "  <<< KIRIM NOTIFIKASI" if r["send_alert"] else ""
        print(f"{row.timestamp[11:16]}  {r['status']:<8} skor {r['score']:6.2f}{mark}")
        if r["send_alert"]:
            for reason in r["alert"]["reasons"].split("; "):
                print(f"         - {reason}")


if __name__ == "__main__":
    main()
