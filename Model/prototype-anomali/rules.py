"""
rules.py — LAPIS 1: Aturan sederhana (tanpa ML).

Untuk kondisi yang PASTI salah, kita tidak butuh AI. Cukup "if".
Aturan yang dicek:
  1. Suhu inlet > 27°C                     -> CRITICAL
  2. Daya melebihi batas rak               -> CRITICAL
  3. Nilai sensor tidak berubah 10 menit   -> WARNING (sensor macet)
  4. Ada jeda data lebih dari 5 menit      -> WARNING (sensor sempat offline)

Hasil: setiap baris data mendapat kolom
  rule_severity : None / "WARNING" / "CRITICAL"
  rule_reasons  : daftar alasan (list of string)
"""

import numpy as np
import pandas as pd

import config

SENSOR_COLS = ["temp_inlet", "temp_outlet", "power_kw"]


def check_rules(df: pd.DataFrame) -> pd.DataFrame:
    """df harus sudah diurutkan per waktu dan punya kolom rack_id."""
    df = df.copy()
    n = len(df)
    reasons = [[] for _ in range(n)]
    severity = np.array([None] * n, dtype=object)

    def mark(mask, level, make_text):
        for i in np.flatnonzero(mask):
            reasons[i].append(make_text(i))
            if severity[i] != "CRITICAL":          # CRITICAL lebih tinggi dari WARNING
                severity[i] = level

    # --- Aturan 1: suhu inlet terlalu panas --------------------------------
    inlet = df["temp_inlet"].to_numpy()
    mark(inlet > config.INLET_TEMP_CRITICAL, "CRITICAL",
         lambda i: f"Suhu inlet {inlet[i]:.1f}°C melebihi batas {config.INLET_TEMP_CRITICAL:.0f}°C (ASHRAE)")

    # --- Aturan 2: daya melebihi batas rak ---------------------------------
    power = df["power_kw"].to_numpy()
    limit = df["rack_id"].map(lambda r: config.RACKS[r]["power_limit_kw"]).to_numpy()
    mark(power > limit, "CRITICAL",
         lambda i: f"Daya {power[i]:.2f} kW melebihi batas rak {limit[i]:.1f} kW")

    by_rack = df.groupby("rack_id", sort=False)

    # --- Aturan 3: sensor macet (nilai persis sama terus) -------------------
    # "sama dengan data sebelumnya" untuk SEMUA kolom sensor
    same_as_prev = (by_rack[SENSOR_COLS].diff() == 0).all(axis=1)
    need = config.SENSOR_STUCK_MINUTES - 1        # 10 data sama = 9 kali "tidak berubah"
    stuck = (
        same_as_prev.groupby(df["rack_id"], sort=False)
        .rolling(need).sum()
        .reset_index(level=0, drop=True)
        .reindex(df.index) >= need
    ).to_numpy()
    mark(stuck, "WARNING",
         lambda i: f"Sensor macet: nilai tidak berubah selama ≥{config.SENSOR_STUCK_MINUTES} menit")

    # --- Aturan 4: sensor sempat offline -----------------------------------
    gap_min = (by_rack["timestamp"].diff().dt.total_seconds() / 60).to_numpy()
    mark(gap_min > config.SENSOR_OFFLINE_MINUTES, "WARNING",
         lambda i: f"Sensor sempat offline {gap_min[i]:.0f} menit")

    df["rule_severity"] = severity
    df["rule_reasons"] = reasons
    return df
