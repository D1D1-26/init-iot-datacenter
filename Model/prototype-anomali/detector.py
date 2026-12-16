"""
detector.py — Menggabungkan semua lapis menjadi satu "detektor".

  data sensor -> fitur -> LAPIS 1 (aturan)
                        + LAPIS 2 (z-score) + LAPIS 3 (Isolation Forest) -> logika alert

Dua cara pakai:
  1. run_batch(df)          : memproses banyak data sekaligus (CSV, evaluasi)
  2. process_reading(dict)  : memproses 1 data baru secara real-time (dipakai API)
"""

from collections import defaultdict

import pandas as pd

import config
from alerts import AlertManager, rule_severity
from features import add_features
from model import AnomalyModel
from rules import check_rules

# Berapa data terakhir per rak yang disimpan untuk mode real-time
# (aturan "sensor macet" butuh melihat 10 menit ke belakang)
HISTORY_SIZE = config.SENSOR_STUCK_MINUTES + 5


class Detector:
    def __init__(self, model: AnomalyModel | None = None,
                 use_rules=True, use_zscore=True, use_iforest=True):
        self.model = model or AnomalyModel.load()
        self.use_rules = use_rules        # lapis 1
        self.use_zscore = use_zscore      # lapis 2
        self.use_iforest = use_iforest    # lapis 3
        self.alerts = AlertManager()
        self.history = defaultdict(list)   # rack_id -> data terakhir (mode real-time)

    def _score(self, df: pd.DataFrame) -> pd.DataFrame:
        df = add_features(df).sort_values(["timestamp", "rack_id"]).reset_index(drop=True)
        df = check_rules(df)
        df = self.model.score(df)
        # Untuk perbandingan saat evaluasi, lapis tertentu bisa dimatikan
        if not self.use_rules:
            df["rule_severity"] = None
            df["rule_reasons"] = [[] for _ in range(len(df))]
        if not (self.use_zscore and self.use_iforest):
            hit = (df["z_hit"] & self.use_zscore) | (df["if_hit"] & self.use_iforest)
            df["model_hit"] = hit
            df["model_reasons"] = [r if h else [] for r, h in zip(df["model_reasons"], hit)]
        return df

    # ------------------------------------------------------------------
    # Mode 1: banyak data sekaligus
    # ------------------------------------------------------------------
    def run_batch(self, df: pd.DataFrame):
        scored = self._score(df)
        alerts = [a for _, row in scored.iterrows() if (a := self.alerts.process(row))]
        cols = ["timestamp", "rack_id", "severity", "layer", "score", "reasons"]
        return scored, pd.DataFrame(alerts, columns=cols)

    # ------------------------------------------------------------------
    # Mode 2: satu data baru (real-time)
    # ------------------------------------------------------------------
    def process_reading(self, reading: dict) -> dict:
        rack = reading["rack_id"]
        hist = self.history[rack]
        hist.append(reading)
        del hist[:-HISTORY_SIZE]                   # simpan secukupnya saja

        row = self._score(pd.DataFrame(hist)).iloc[-1]   # baris terbaru
        alert = self.alerts.process(row)

        status = rule_severity(row) or ("WARNING" if row["model_hit"] else "NORMAL")
        return {
            "rack_id": rack,
            "timestamp": row["timestamp"].isoformat(),
            "status": status,
            "score": float(row["model_score"]),
            "delta_t": float(row["delta_t"]),
            "reasons": row["rule_reasons"] + row["model_reasons"],
            "send_alert": alert is not None,
            "alert": None if alert is None else {**alert, "timestamp": alert["timestamp"].isoformat()},
        }
