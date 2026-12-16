"""Melatih model awal untuk node simulasi dari data NORMAL buatan (3 hari per node)."""

import numpy as np

from init_ai import settings as S
from init_ai.model import NodeModel, save, to_vector
from init_ai.physics import RackSim
from init_ai.profiles import SIM_PROFILES

DAYS, INTERVAL, START = 3, 3.0, 1_796_000_000


def normal_matrix(base_power_w, inlet_base, seed, days=DAYS):
    sim = RackSim(base_power_w, inlet_base, seed=seed, interval=INTERVAL)
    n = int(days * 86400 / INTERVAL)
    rows = [to_vector(sim.step(START + i * INTERVAL)) for i in range(n)]
    return np.array(rows[200:])


if __name__ == "__main__":
    for node_id, prof in SIM_PROFILES.items():
        # Seed berbeda dari simulator: model tidak melihat data yang persis sama dengan demo
        X = normal_matrix(prof["base_power_w"], prof["inlet_base"], prof["seed"] + 9000)
        model = NodeModel().fit(X)
        save(node_id, model)
        print(f"{node_id}: {model.rows} baris, batas z {model.z_limit:.2f}")
        for f in S.FEATURES:
            lo, hi = model.normal_range(f)
            print(f"    {S.FEATURE_LABELS[f][0]:<24} {lo:8.2f} .. {hi:8.2f} {S.FEATURE_LABELS[f][1]}")
