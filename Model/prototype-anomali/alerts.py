"""
alerts.py — Logika alert (supaya teknisi tidak kebanjiran alarm).

Tidak semua titik anomali langsung jadi notifikasi:
  1. Aturan (lapis 1) CRITICAL/WARNING -> boleh langsung alert.
  2. Model (lapis 2) harus KONSISTEN: minimal 3 dari 5 menit terakhir
     dianggap anomali. Satu titik aneh sesaat diabaikan (bisa cuma noise).
  3. SATU KEJADIAN = SATU ALERT. Selama anomali di rak itu masih berlangsung,
     tidak ada alert baru, KECUALI tingkatnya naik (WARNING -> CRITICAL).
     Kejadian dianggap selesai kalau rak normal lagi selama 15 menit.
"""

from collections import defaultdict, deque

import pandas as pd

import config

LEVEL = {None: 0, "WARNING": 1, "CRITICAL": 2}


def rule_severity(row) -> str | None:
    """Ambil tingkat dari aturan. Nilai kosong (None/NaN) dianggap tidak ada."""
    value = row["rule_severity"]
    return value if isinstance(value, str) else None


class AlertManager:
    def __init__(self):
        self.recent_hits = defaultdict(lambda: deque(maxlen=config.PERSISTENCE_WINDOW))
        self.incidents = {}   # rack_id -> {"level": ..., "last_seen": waktu anomali terakhir}

    def process(self, row) -> dict | None:
        """
        row: satu baris hasil rules.check_rules + model.score.
        Mengembalikan dict alert kalau perlu kirim notifikasi, selain itu None.
        """
        rack = row["rack_id"]
        ts = row["timestamp"]

        # --- Langkah 1: apakah menit ini anomali? --------------------------
        hits = self.recent_hits[rack]
        hits.append(bool(row["model_hit"]))
        model_persistent = sum(hits) >= config.PERSISTENCE_MIN_HITS

        rule_sev = rule_severity(row)
        severity, layer, reasons = None, None, []
        if rule_sev:
            severity, layer = rule_sev, "aturan"
            reasons += row["rule_reasons"]
            if model_persistent:
                layer = "aturan + model"
                reasons += row["model_reasons"]
        elif model_persistent:
            severity, layer = "WARNING", "model"
            reasons += row["model_reasons"] or ["Pola tidak biasa beberapa menit terakhir"]

        if severity is None:
            return None

        # --- Langkah 2: kejadian baru, atau lanjutan kejadian lama? ---------
        incident = self.incidents.get(rack)
        gap = pd.Timedelta(minutes=config.INCIDENT_GAP_MINUTES)
        if incident and ts - incident["last_seen"] <= gap:
            incident["last_seen"] = ts                 # masih kejadian yang sama
            if LEVEL[severity] <= LEVEL[incident["level"]]:
                return None                            # sudah pernah di-alert
            incident["level"] = severity               # naik tingkat -> alert lagi
        else:
            self.incidents[rack] = {"level": severity, "last_seen": ts}

        return {
            "timestamp": ts,
            "rack_id": rack,
            "severity": severity,
            "layer": layer,
            "score": row["model_score"],
            "reasons": "; ".join(reasons),
        }
