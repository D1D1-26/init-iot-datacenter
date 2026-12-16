"""
train.py — Melatih model dari data NORMAL.

Jalankan:  python train.py
           python train.py --data data/data_asli_saya.csv   (pakai data sendiri)

Data harus berisi kolom: timestamp, rack_id, temp_inlet, temp_outlet, power_kw
dan sebaiknya mencakup minimal 2–4 minggu kondisi normal.
"""

import argparse

import pandas as pd

import config
from features import add_features
from model import AnomalyModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=config.DATA_DIR / "train_normal.csv")
    args = parser.parse_args()

    print(f"Membaca data latih: {args.data}")
    df = add_features(pd.read_csv(args.data))
    days = (df["timestamp"].max() - df["timestamp"].min()).days
    print(f"  {len(df)} baris, {df['rack_id'].nunique()} rak, ±{days} hari\n")

    model = AnomalyModel().fit(df)
    model.save()
    print(f"[OK] Model tersimpan di {config.MODEL_PATH.relative_to(config.BASE_DIR)}\n")

    print("Pola NORMAL yang dipelajari (rata-rata ± 2 standar deviasi):")
    for rack_id, m in model.racks.items():
        print(f"  Rak {rack_id}:")
        for feat in config.FEATURES:
            label, unit, _ = config.FEATURE_LABELS[feat]
            mean, std = m["mean"][feat], m["std"][feat]
            print(f"    {label:<22} {mean:6.2f} ± {2 * std:.2f} {unit}")


if __name__ == "__main__":
    main()
