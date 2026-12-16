"""
model.py — LAPIS 2 & 3: Statistik (z-score) + Machine Learning (Isolation Forest).

Setiap rak punya model sendiri, karena "normal"-nya rak 2.5 kW berbeda
dengan rak 5 kW. Model ini melakukan 2 pengecekan:

  LAPIS 2 — Z-score (statistik)
    "Seberapa jauh SATU nilai dari rata-rata normalnya?"
    Contoh: suhu inlet biasanya 21.6 ± 0.4°C, sekarang 24°C -> jauh sekali.
    Kuat untuk nilai yang keluar dari rentang normal, sejauh apa pun.

  LAPIS 3 — Isolation Forest (machine learning)
    "Apakah KOMBINASI semua nilai ini pernah terlihat saat normal?"
    Model memotong-motong data secara acak. Data yang aneh cepat
    "terisolasi" (menyendiri), data normal butuh banyak potongan.
    Kuat untuk pola gabungan yang janggal walau tiap nilai tampak wajar.
    Kelemahan: nilai yang jauh di LUAR rentang data latih dinilai sama
    anehnya dengan titik paling ekstrem di data latih. Itulah kenapa
    perlu dibantu z-score.

Kedua skor diubah ke skala yang sama 0–100:
  skor 99.9 = "lebih aneh dari 99.9% kondisi normal".

Output untuk setiap baris data:
  if_score, z_score : skor masing-masing metode (0–100)
  model_score       : skor tertinggi dari keduanya
  if_hit, z_hit     : True kalau skor metode itu >= MODEL_SCORE_THRESHOLD
  model_hit         : if_hit ATAU z_hit
  model_reasons     : fitur mana yang paling menyimpang, dalam bahasa manusia
"""

import math

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

import config

# Mengubah z-score menjadi persentil (0–100) dengan asumsi distribusi normal.
# z = 3.3 -> 99.90, z = 4 -> 99.994
_z_to_pct = np.vectorize(lambda z: 100 * math.erf(z / math.sqrt(2)))


class AnomalyModel:
    def __init__(self):
        self.racks = {}   # rack_id -> {"forest", "train_scores", "mean", "std"}

    # ------------------------------------------------------------------
    # Melatih model
    # ------------------------------------------------------------------
    def fit(self, df: pd.DataFrame):
        for rack_id, part in df.groupby("rack_id"):
            X = part[config.FEATURES]

            forest = IsolationForest(
                n_estimators=config.N_TREES,
                max_samples=min(config.MAX_SAMPLES, len(X)),
                random_state=config.RANDOM_SEED,
            )
            forest.fit(X)

            # Simpan skor "keanehan" data latih. Nanti skor data baru
            # dibandingkan dengan ini untuk dijadikan skala 0–100.
            raw = -forest.score_samples(X)          # makin besar = makin aneh

            self.racks[rack_id] = {
                "forest": forest,
                "train_scores": np.sort(raw),
                "mean": X.mean(),                   # rata-rata normal tiap fitur
                "std": X.std(),                     # sebaran normal tiap fitur
            }
        return self

    # ------------------------------------------------------------------
    # Memberi skor pada data baru
    # ------------------------------------------------------------------
    def score(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        for col in ["if_score", "z_score", "model_score"]:
            df[col] = 0.0
        for col in ["if_hit", "z_hit", "model_hit"]:
            df[col] = False
        df["model_reasons"] = [[] for _ in range(len(df))]

        for rack_id, part in df.groupby("rack_id"):
            if rack_id not in self.racks:
                raise ValueError(f"Rak {rack_id} belum punya model. Latih ulang dengan data rak ini.")
            m = self.racks[rack_id]
            X = part[config.FEATURES]

            # Lapis 3: Isolation Forest -> "lebih aneh dari berapa % data latih?"
            raw = -m["forest"].score_samples(X)
            if_pct = np.searchsorted(m["train_scores"], raw, side="right") / len(m["train_scores"]) * 100

            # Lapis 2: z-score -> ambil fitur yang paling menyimpang
            z = (X - m["mean"]) / m["std"]
            z_pct = _z_to_pct(z.abs().max(axis=1).to_numpy())

            if_hit = if_pct >= config.MODEL_SCORE_THRESHOLD
            z_hit = z_pct >= config.MODEL_SCORE_THRESHOLD

            df.loc[part.index, "if_score"] = np.round(if_pct, 2)
            df.loc[part.index, "z_score"] = np.round(z_pct, 2)
            df.loc[part.index, "model_score"] = np.round(np.maximum(if_pct, z_pct), 2)
            df.loc[part.index, "if_hit"] = if_hit
            df.loc[part.index, "z_hit"] = z_hit
            df.loc[part.index, "model_hit"] = if_hit | z_hit

            # Jelaskan alasan hanya untuk baris yang dianggap anomali
            for idx in part.index[if_hit | z_hit]:
                df.at[idx, "model_reasons"] = self._explain(X.loc[idx], z.loc[idx], m)
        return df

    @staticmethod
    def _explain(values, z, m):
        """Ubah angka z-score menjadi kalimat yang mudah dibaca teknisi."""
        reasons = []
        for feat in z.abs().sort_values(ascending=False).index:
            if abs(z[feat]) < config.REASON_Z_THRESHOLD:
                break
            label, unit, dec = config.FEATURE_LABELS[feat]
            lo = m["mean"][feat] - 2 * m["std"][feat]
            hi = m["mean"][feat] + 2 * m["std"][feat]
            arah = "lebih tinggi" if z[feat] > 0 else "lebih rendah"
            reasons.append(f"{label} {values[feat]:.{dec}f} {unit}, {arah} dari normal "
                           f"({lo:.{dec}f}–{hi:.{dec}f} {unit})")
        if not reasons:
            reasons.append("Kombinasi nilai tidak biasa (tiap nilai masih dalam rentang wajar)")
        return reasons

    # ------------------------------------------------------------------
    # Simpan & muat model
    # ------------------------------------------------------------------
    def save(self, path=config.MODEL_PATH):
        path.parent.mkdir(exist_ok=True)
        joblib.dump({"features": config.FEATURES, "racks": self.racks}, path)

    @classmethod
    def load(cls, path=config.MODEL_PATH):
        if not path.exists():
            raise FileNotFoundError("Model belum ada. Jalankan dulu: python train.py")
        try:
            saved = joblib.load(path)
        except Exception as e:
            # Biasanya karena versi scikit-learn berbeda dengan saat model dilatih
            raise RuntimeError(
                "Model tidak bisa dibaca, kemungkinan versi scikit-learn berbeda. "
                "Jalankan ulang: python train.py (pakai --data kalau modelnya dari data asli)"
            ) from e
        if saved["features"] != config.FEATURES:
            raise ValueError("Fitur di config.py berubah sejak model dilatih. Jalankan ulang: python train.py")
        obj = cls()
        obj.racks = saved["racks"]
        return obj
