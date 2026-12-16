"""
features.py — Menghitung "fitur", yaitu angka-angka yang dilihat model.

Data mentah dari sensor hanya: temp_inlet, temp_outlet, power_kw.
Di sini kita menambahkan 2 fitur turunan yang sangat berguna:

  delta_t   = temp_outlet - temp_inlet
            = seberapa banyak rak "memanaskan" udara yang lewat.

  dt_per_kw = delta_t / power_kw
            = panas yang dihasilkan untuk setiap kW beban.

Dalam kondisi normal, delta_t sebanding dengan daya, jadi dt_per_kw
hampir konstan. Kalau dt_per_kw naik (daya tetap tapi udara keluar makin
panas), kemungkinan besar aliran udara terhambat atau kipas server rusak.
Fitur inilah yang membuat anomali halus bisa terdeteksi.
"""

import pandas as pd


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["delta_t"] = (df["temp_outlet"] - df["temp_inlet"]).round(2)
    # clip(lower=0.1): mencegah pembagian dengan nol kalau rak sedang mati
    df["dt_per_kw"] = (df["delta_t"] / df["power_kw"].clip(lower=0.1)).round(3)
    return df
