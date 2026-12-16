"""Lapis 2 (z-score) dan lapis 3 (Isolation Forest). Satu model untuk setiap node."""

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from . import settings as S

# Batas bawah std: sensor yang sangat stabil jangan membuat selisih 0,1 dianggap anomali.
# Urutannya sama dengan settings.FEATURES.
STD_FLOOR = np.array([0.5, 0.02, 3.0, 0.005, 0.15, 0.5, 0.1, 0.1, 0.15, 0.15, 0.3])


def to_vector(r: dict) -> list[float]:
    """Pembacaan sensor -> 11 fitur. Nilai yang tidak ada menjadi NaN."""
    inlet, outlet, power = r.get("temp_inlet_c"), r.get("temp_outlet_c"), r.get("active_power_w")
    delta = outlet - inlet if inlet is not None and outlet is not None else None
    per_kw = delta / max(power / 1000, 0.02) if delta is not None and power is not None else None
    values = {**r, "delta_t_c": delta, "dt_per_kw": per_kw}
    return [float("nan") if values.get(f) is None else float(values[f]) for f in S.FEATURES]


class NodeModel:
    def fit(self, X: np.ndarray) -> "NodeModel":
        X = np.asarray(X, dtype=float)
        usable = ~np.isnan(X).all(axis=0)                 # fitur yang sensornya memang ada
        if not usable.any():
            raise ValueError("Tidak ada sensor yang terbaca.")
        X = X[~np.isnan(X[:, usable]).any(axis=1)]
        if len(X) < S.MIN_TRAIN_ROWS:
            raise ValueError(f"Data normal baru {len(X)} baris, butuh minimal {S.MIN_TRAIN_ROWS}.")
        filled = np.where(usable, X, 0.0)
        self.usable = usable
        self.mean = filled.mean(axis=0)
        self.std = np.maximum(filled.std(axis=0), STD_FLOOR)
        self.rows = len(X)

        data = filled[:, usable]
        self.forest = IsolationForest(n_estimators=S.N_TREES, max_samples=min(S.MAX_SAMPLES, len(X)),
                                      random_state=S.RANDOM_SEED).fit(data)
        raw = np.sort(-self.forest.score_samples(data))
        maxz = np.abs((filled - self.mean) / self.std)[:, usable].max(axis=1)
        # Simpan 2001 titik persentil saja supaya file model kecil
        q = np.linspace(0, 100, 2001)
        self.if_ref, self.z_ref = np.percentile(raw, q), np.percentile(maxz, q)
        self.if_limit = float(np.percentile(raw, S.IF_PERCENTILE))
        self.z_limit = max(S.Z_FLOOR, float(np.percentile(maxz, 99.95)) * 1.15)
        return self

    def score(self, X) -> list[dict]:
        X = np.atleast_2d(np.asarray(X, dtype=float))
        Z = np.where(self.usable & ~np.isnan(X), (X - self.mean) / self.std, 0.0)
        filled = np.where(np.isnan(X), self.mean, X)
        raw = -self.forest.score_samples(filled[:, self.usable])
        maxz = np.abs(Z).max(axis=1)
        p_if = np.searchsorted(self.if_ref, raw, side="right") / len(self.if_ref) * 100
        p_z = np.searchsorted(self.z_ref, maxz, side="right") / len(self.z_ref) * 100
        return [{
            "z": dict(zip(S.FEATURES, Z[i].tolist())),
            "if_hit": bool(raw[i] > self.if_limit), "z_hit": bool(maxz[i] > self.z_limit),
            "if_score": round(float(p_if[i]), 1), "z_score": round(float(p_z[i]), 1),
        } for i in range(len(X))]

    def normal_range(self, feature: str) -> tuple[float, float]:
        i = S.FEATURES.index(feature)
        return float(self.mean[i] - 2 * self.std[i]), float(self.mean[i] + 2 * self.std[i])

    def baseline(self, feature: str) -> float:
        return float(self.mean[S.FEATURES.index(feature)])


def model_path(node_id: str):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in node_id)
    return S.MODEL_DIR / f"{safe}.joblib"


def save(node_id: str, model: NodeModel):
    S.MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(model, model_path(node_id))


def load(node_id: str) -> NodeModel | None:
    path = model_path(node_id)
    return joblib.load(path) if path.exists() else None
