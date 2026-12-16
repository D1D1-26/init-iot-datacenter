"""
detect.py — Menjalankan deteksi anomali pada file CSV.

Jalankan:  python detect.py
           python detect.py --data data/data_baru.csv

Hasil:
  results/scored.csv : setiap baris data + skor anomali + alasan
  results/alerts.csv : daftar alert yang akan dikirim ke teknisi
"""

import argparse

import pandas as pd

import config
from detector import Detector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=config.DATA_DIR / "test_with_anomalies.csv")
    args = parser.parse_args()

    df = pd.read_csv(args.data)
    print(f"Memproses {len(df)} baris data dari {args.data} ...\n")

    scored, alerts = Detector().run_batch(df)

    config.RESULT_DIR.mkdir(exist_ok=True)
    scored.to_csv(config.RESULT_DIR / "scored.csv", index=False)
    alerts.to_csv(config.RESULT_DIR / "alerts.csv", index=False)

    print(f"Ditemukan {len(alerts)} alert:\n")
    for a in alerts.itertuples():
        print(f"[{a.severity:<8}] {a.timestamp:%d %b %H:%M}  Rak {a.rack_id}  "
              f"(skor {a.score:5.1f}, {a.layer})")
        for reason in a.reasons.split("; "):
            print(f"             - {reason}")
    print("\n[OK] Hasil lengkap: results/scored.csv dan results/alerts.csv")


if __name__ == "__main__":
    main()
