"""
evaluate.py — Membuktikan model bekerja, dengan "kunci jawaban".

Data uji berisi 18 anomali yang sengaja disisipkan (data/test_events.csv).
Kita bandingkan 4 pendekatan:
  A. Threshold saja (aturan)          <- cara konvensional
  B. Z-score saja                     <- statistik sederhana
  C. Isolation Forest saja            <- machine learning
  D. Hybrid (aturan + z-score + IF)   <- usulan kita

Yang diukur:
  - Recall          : berapa persen anomali yang berhasil terdeteksi
  - Alarm palsu/hari: alert yang muncul padahal tidak ada anomali
  - Waktu deteksi   : berapa menit dari awal anomali sampai alert muncul

Jalankan:  python evaluate.py
Hasil   :  results/evaluasi.md  dan grafik di results/grafik_*.png
"""

import pandas as pd

import config
from charts import plot_examples
from detector import Detector
from model import AnomalyModel

# Alert dianggap "menangkap" anomali kalau muncul selama anomali berlangsung
# atau maksimal 10 menit setelahnya (rak yang sama).
MATCH_MARGIN = pd.Timedelta(minutes=10)

MODES = {
    "A. Threshold saja (aturan)": dict(use_rules=True, use_zscore=False, use_iforest=False),
    "B. Z-score saja": dict(use_rules=False, use_zscore=True, use_iforest=False),
    "C. Isolation Forest saja": dict(use_rules=False, use_zscore=False, use_iforest=True),
    "D. Hybrid (aturan + z-score + IF)": dict(use_rules=True, use_zscore=True, use_iforest=True),
}
HYBRID = "D. Hybrid (aturan + z-score + IF)"


def match_alerts(alerts, events):
    """Mencocokkan setiap alert dengan anomali di kunci jawaban."""
    alerts = alerts.copy()
    alerts["event_id"] = None
    results = []
    for ev in events.itertuples():
        hit = alerts[
            (alerts.rack_id == ev.rack_id)
            & (alerts.timestamp >= ev.start)
            & (alerts.timestamp <= ev.end + MATCH_MARGIN)
        ]
        alerts.loc[hit.index, "event_id"] = ev.event_id
        first = hit.timestamp.min() if len(hit) else None
        results.append({
            "event_id": ev.event_id,
            "type": ev.type,
            "detected": first is not None,
            "latency_min": (first - ev.start).total_seconds() / 60 if first is not None else None,
        })
    false_alarms = alerts[alerts.event_id.isna()]
    return pd.DataFrame(results), false_alarms


def evaluate():
    test = pd.read_csv(config.DATA_DIR / "test_with_anomalies.csv")
    events = pd.read_csv(config.DATA_DIR / "test_events.csv", parse_dates=["start", "end"])
    days = (pd.to_datetime(test.timestamp).max() - pd.to_datetime(test.timestamp).min()).total_seconds() / 86400
    model = AnomalyModel.load()

    summary, per_type, outputs = [], {}, {}
    for name, flags in MODES.items():
        scored, alerts = Detector(model, **flags).run_batch(test)
        res, false_alarms = match_alerts(alerts, events)
        outputs[name] = (scored, alerts, false_alarms)

        summary.append({
            "Metode": name,
            "Terdeteksi": f"{res.detected.sum()}/{len(res)}",
            "Recall": f"{res.detected.mean() * 100:.0f}%",
            "Alarm palsu/hari": f"{len(false_alarms) / days:.1f}",
            "Rata-rata waktu deteksi": f"{res.latency_min.mean():.1f} menit" if res.detected.any() else "-",
        })
        per_type[name] = res.groupby("type").apply(
            lambda g: f"{g.detected.sum()}/{len(g)}"
            + (f" ({g.latency_min.mean():.0f} mnt)" if g.detected.any() else ""),
            include_groups=False,
        )

    return pd.DataFrame(summary), pd.DataFrame(per_type), outputs, events


def to_markdown(df: pd.DataFrame, index_name=None) -> str:
    """Tabel markdown sederhana (tanpa library tambahan)."""
    if index_name:
        df = df.reset_index().rename(columns={"index": index_name, "type": index_name})
    header = "| " + " | ".join(df.columns) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([header, sep, *rows])


def main():
    print("Menjalankan 4 metode pada data uji (±1 menit)...\n")
    summary, per_type, outputs, events = evaluate()

    print(summary.to_string(index=False), "\n")
    print("Per jenis anomali (terdeteksi / total, rata-rata waktu deteksi):")
    print(per_type.to_string(), "\n")

    _, hybrid_alerts, hybrid_fa = outputs[HYBRID]
    if len(hybrid_fa):
        print("Alarm palsu pada metode Hybrid:")
        print(hybrid_fa[["timestamp", "rack_id", "severity", "layer", "reasons"]].to_string(index=False), "\n")

    config.RESULT_DIR.mkdir(exist_ok=True)
    report = [
        "# Hasil Evaluasi",
        "",
        f"Data uji: {len(events)} anomali buatan pada {events.rack_id.nunique()} rak selama 7 hari.",
        "",
        "## Ringkasan",
        "",
        to_markdown(summary),
        "",
        "## Per jenis anomali",
        "",
        "Format: terdeteksi/total (rata-rata menit sampai alert muncul)",
        "",
        to_markdown(per_type, index_name="Jenis anomali"),
        "",
    ]
    (config.RESULT_DIR / "evaluasi.md").write_text("\n".join(report), encoding="utf-8")
    print("[OK] Laporan: results/evaluasi.md")

    hybrid_scored, _, _ = outputs[HYBRID]
    for path in plot_examples(hybrid_scored, hybrid_alerts, events):
        print(f"[OK] Grafik : {path.relative_to(config.BASE_DIR)}")
    return outputs, events


if __name__ == "__main__":
    main()
