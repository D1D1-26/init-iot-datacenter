"""
Evaluasi dan uji ablasi pada data simulasi yang TIDAK dipakai melatih.

  - 12 jenis gangguan x 3 node x 5 ulangan = 180 kejadian (5 menit per kejadian)
  - 3 node x 24 jam data normal untuk menghitung alarm palsu

Jalankan:  python evaluate.py      Hasil: results/evaluasi.md
Korelasi antar-node diuji terpisah di tests/, karena butuh beberapa node sekaligus.
"""

import numpy as np

from init_ai import settings as S
from init_ai.engine import Engine
from init_ai.model import to_vector
from init_ai.physics import RackSim
from init_ai.profiles import SIM_PROFILES

INTERVAL, REPEATS, WARMUP, LENGTH = 3.0, 5, 250, 100

# nama -> (skenario, parameter, keluarga diagnosis yang benar)
CASES = {
    "Listrik padam": ("blackout", {}, "power"),
    "Tegangan turun (190 V)": ("sag", {}, "power"),
    "Tegangan lebih (248 V)": ("overvoltage", {}, "power"),
    "Tegangan turun halus (209 V)": ("custom", {"voltage": 209.0}, "power"),
    "Pendingin gagal": ("overheat", {}, "thermal"),
    "Pendingin melemah (halus)": ("custom", {"inlet_target": 25.8, "tau": 150.0}, "thermal"),
    "Aliran udara terhambat": ("airflow", {}, "thermal"),
    "Aliran udara terhambat halus (+12%)": ("custom", {"airflow": 1.12}, "thermal"),
    "Server mati": ("server_down", {}, "server"),
    "Sebagian server mati (-35%)": ("custom", {"load": 0.65}, "server"),
    "Lonjakan beban": ("load_spike", {}, "server"),
    "Sensor macet": ("sensor_stuck", {}, "sensor"),
}
MODES = {
    "Guardrail saja": dict(use_rules=True, use_z=False, use_if=False),
    "Guardrail + z-score": dict(use_rules=True, use_z=True, use_if=False),
    "Guardrail + Isolation Forest": dict(use_rules=True, use_z=False, use_if=True),
    "Hybrid lengkap": dict(use_rules=True, use_z=True, use_if=True),
}


def run(models, flags, node, readings, scores, t0):
    eng = Engine(**flags)
    eng.models = models
    return [eng.evaluate(node, r, t0 + i * INTERVAL, scored=s) for i, (r, s) in enumerate(zip(readings, scores))]


def simulate(node, seed, t0, steps, case=None):
    prof = SIM_PROFILES[node]
    sim = RackSim(prof["base_power_w"], prof["inlet_base"], seed=seed, interval=INTERVAL)
    out = []
    for i in range(steps):
        if case and i == WARMUP:
            sim.set(case[0], **case[1])
        out.append(sim.step(t0 + i * INTERVAL))
    return out


def main():
    base = Engine()
    models = {n: base.model_for(n) for n in SIM_PROFILES}
    if not all(models.values()):
        raise SystemExit("Model belum ada. Jalankan dulu: python train.py")
    rng = np.random.default_rng(7)

    stats = {m: {c: [] for c in CASES} for m in MODES}      # (terdeteksi, diagnosis benar, detik)
    for c_i, (case_name, case) in enumerate(CASES.items()):
        for node in SIM_PROFILES:
            for rep in range(REPEATS):
                t0 = 1_797_000_000 + float(rng.integers(0, 7 * 86400))
                data = simulate(node, 50_000 + c_i * 1000 + rep * 10 + int(node[-1]), t0, WARMUP + LENGTH, case)
                scores = models[node].score([to_vector(r) for r in data])
                for mode, flags in MODES.items():
                    res = run(models, flags, node, data, scores, t0)[WARMUP:]
                    first = next((i for i, r in enumerate(res) if r["findings"]), None)
                    right = next((i for i, r in enumerate(res) if any(f["family"] == case[2] for f in r["findings"])), None)
                    stats[mode][case_name].append((first is not None, right is not None, None if right is None else right * INTERVAL))

    false = dict.fromkeys(MODES, 0)
    for node in SIM_PROFILES:
        t0 = 1_798_000_000.0
        data = simulate(node, 90_000 + int(node[-1]), t0, 28_800)
        scores = models[node].score([to_vector(r) for r in data])
        for mode, flags in MODES.items():
            last = -1e9
            for i, r in enumerate(run(models, flags, node, data, scores, t0)):
                if r["findings"]:
                    if i * INTERVAL - last > 15:
                        false[mode] += 1
                    last = i * INTERVAL

    lines = ["# Hasil Evaluasi (data simulasi)", "",
             f"{len(CASES) * len(SIM_PROFILES) * REPEATS} kejadian gangguan dan {len(SIM_PROFILES)} x 24 jam data normal. "
             "Data uji memakai seed acak yang berbeda dari data latih, tetapi berasal dari simulator yang sama. "
             "Angka ini menunjukkan sistem bekerja sesuai rancangan, bukan akurasi di lapangan.", "",
             "| Metode | Terdeteksi | Diagnosis benar | Rata-rata waktu | Alarm palsu per node per hari |", "|---|---|---|---|---|"]
    for mode in MODES:
        rows = [x for c in CASES for x in stats[mode][c]]
        secs = [x[2] for x in rows if x[2] is not None]
        lines.append(f"| {mode} | {sum(x[0] for x in rows)}/{len(rows)} | {sum(x[1] for x in rows)}/{len(rows)} "
                     f"({100 * sum(x[1] for x in rows) / len(rows):.0f}%) | {np.mean(secs):.0f} detik | {false[mode] / len(SIM_PROFILES):.1f} |")
    lines += ["", "## Diagnosis benar per jenis gangguan (rata-rata detik)", "",
              "| Gangguan | " + " | ".join(MODES) + " |", "|---|" + "---|" * len(MODES)]
    for c in CASES:
        cells = []
        for mode in MODES:
            rows = stats[mode][c]
            secs = [x[2] for x in rows if x[2] is not None]
            cells.append(f"{sum(x[1] for x in rows)}/{len(rows)}" + (f" ({np.mean(secs):.0f} dtk)" if secs else ""))
        lines.append(f"| {c} | " + " | ".join(cells) + " |")
    S.RESULT_DIR.mkdir(exist_ok=True)
    (S.RESULT_DIR / "evaluasi.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
