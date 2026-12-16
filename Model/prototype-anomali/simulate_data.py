"""
simulate_data.py — Membuat data sensor PALSU yang mirip data center sungguhan.

Kenapa perlu data palsu?
  Sensor belum terpasang, tapi kita sudah bisa membangun & menguji model.
  Nanti tinggal ganti file CSV-nya dengan data asli (format kolomnya sama).

Yang dihasilkan (folder data/):
  1. train_normal.csv        -> 21 hari data NORMAL, untuk melatih model
  2. test_with_anomalies.csv -> 7 hari data yang SENGAJA disisipi 18 anomali
  3. test_events.csv         -> "kunci jawaban": kapan & di mana anomali disisipkan

Format kolom data sensor (sama dengan yang nanti dikirim ESP32):
  timestamp, rack_id, temp_inlet, temp_outlet, power_kw

Jalankan:  python simulate_data.py
"""

import numpy as np
import pandas as pd

import config

MINUTES_PER_DAY = 24 * 60


# ---------------------------------------------------------------------------
# Bagian 1: membuat sinyal NORMAL untuk satu rak
# ---------------------------------------------------------------------------
# Tiap rak punya suhu inlet sedikit berbeda (posisi di lorong dingin beda-beda)
RACK_INLET_OFFSET = {"A1": -0.4, "A2": 0.2, "A3": -0.3}


def normal_signals(rng, rack_id, base_power, n_minutes, start):
    """Menghasilkan daya & suhu inlet normal untuk satu rak (per menit)."""
    t = np.arange(n_minutes)
    ts = pd.date_range(start, periods=n_minutes, freq="min")
    hour = ts.hour.values + ts.minute.values / 60

    # Daya: pola harian (puncak jam 14.00), sedikit turun di akhir pekan,
    # ditambah gerakan pelan acak dan noise kecil.
    daily = 0.06 * np.sin(2 * np.pi * (hour - 8) / 24)
    weekend = np.where(ts.day_of_week.values >= 5, -0.03, 0.0)
    slow = np.zeros(n_minutes)
    for i in range(1, n_minutes):                     # gerakan pelan (AR-1)
        slow[i] = 0.995 * slow[i - 1] + rng.normal(0, 0.002)
    noise = rng.normal(0, 0.015, n_minutes)
    power = base_power * (1 + daily + weekend + slow + noise)

    # Suhu inlet: sekitar 22°C, naik-turun mengikuti siklus AC (~45 menit)
    # dan sedikit lebih hangat di siang hari.
    inlet = (
        22.0
        + RACK_INLET_OFFSET.get(rack_id, 0.0)          # tiap rak sedikit beda
        + 0.4 * np.sin(2 * np.pi * t / 45)             # siklus AC (CRAC)
        + 0.3 * np.sin(2 * np.pi * (hour - 9) / 24)    # siang lebih hangat
        + rng.normal(0, 0.1, n_minutes)                # noise sensor
    )
    return ts, power, inlet


def delta_t_from_power(rng, power, base_power, airflow_factor=None):
    """
    Selisih suhu (outlet - inlet) mengikuti beban listrik:
    makin besar daya, makin panas udara yang keluar dari rak.
    Perubahannya tidak instan (ada jeda panas ~5 menit).
    """
    target = 10.0 * power / base_power                 # ΔT ≈ 10°C di beban normal
    if airflow_factor is not None:
        target = target * airflow_factor               # aliran udara terhambat -> ΔT naik
    dt = np.empty_like(target)
    dt[0] = target[0]
    alpha = 1 / 5                                      # jeda panas 5 menit
    for i in range(1, len(target)):
        dt[i] = dt[i - 1] + alpha * (target[i] - dt[i - 1])
    return dt + rng.normal(0, 0.15, len(dt))


def build_rack_frame(rack_id, ts, inlet, power, delta_t):
    return pd.DataFrame({
        "timestamp": ts,
        "rack_id": rack_id,
        "temp_inlet": np.round(inlet, 1),
        "temp_outlet": np.round(inlet + delta_t, 1),
        "power_kw": np.round(power, 2),
    })


def drop_some_readings(rng, df, n_drops):
    """Sesekali 1-2 data hilang (gangguan WiFi) — ini normal di IoT."""
    idx = rng.choice(len(df), size=n_drops, replace=False)
    drop = set(idx) | set(idx + 1)
    keep = [i for i in range(len(df)) if i not in drop]
    return df.iloc[keep].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Bagian 2: data latih (21 hari, semuanya normal)
# ---------------------------------------------------------------------------
def make_training_data(days=21, start="2026-11-01", seed=1):
    rng = np.random.default_rng(seed)
    n = days * MINUTES_PER_DAY
    frames = []
    for rack_id, info in config.RACKS.items():
        base = info["base_power_kw"]
        ts, power, inlet = normal_signals(rng, rack_id, base, n, start)
        dt = delta_t_from_power(rng, power, base)
        df = build_rack_frame(rack_id, ts, inlet, power, dt)
        frames.append(drop_some_readings(rng, df, n_drops=days * 3))
    return pd.concat(frames).sort_values(["timestamp", "rack_id"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Bagian 3: data uji (7 hari, disisipi 6 jenis anomali)
# ---------------------------------------------------------------------------
ANOMALY_TYPES = {
    "pendinginan_gagal": ("Pendinginan gagal (AC/CRAC bermasalah)", 60),
    "aliran_udara_terhambat": ("Aliran udara terhambat / kipas rusak", 60),
    "aliran_udara_ringan": ("Aliran udara sedikit terhambat (anomali halus)", 60),
    "lonjakan_beban": ("Lonjakan beban listrik", 30),
    "server_mati": ("Sebagian server mati (daya turun drastis)", 45),
    "sensor_macet": ("Sensor macet (nilai tidak berubah)", 30),
}


def schedule_events(rng, days, start):
    """Menyusun jadwal 18 anomali (3 per jenis) yang tidak saling bertabrakan."""
    types = list(ANOMALY_TYPES) * 3
    rng.shuffle(types)
    racks = list(config.RACKS)
    gap_hours = days * 24 / len(types)
    events = []
    for i, kind in enumerate(types):
        # tiap anomali diberi "jatah waktu" sendiri, lalu digeser acak di dalamnya
        offset_min = int(i * gap_hours * 60 + 120 + rng.integers(0, int(gap_hours * 60) - 240))
        start_ts = pd.Timestamp(start) + pd.Timedelta(minutes=offset_min)
        duration = ANOMALY_TYPES[kind][1]
        events.append({
            "event_id": i + 1,
            "rack_id": racks[i % len(racks)],
            "type": kind,
            "description": ANOMALY_TYPES[kind][0],
            "start": start_ts,
            "end": start_ts + pd.Timedelta(minutes=duration - 1),
        })
    return pd.DataFrame(events)


def make_test_data(days=7, start="2026-11-22", seed=2):
    rng = np.random.default_rng(seed)
    n = days * MINUTES_PER_DAY
    events = schedule_events(rng, days, start)
    frames = []

    for rack_id, info in config.RACKS.items():
        base = info["base_power_kw"]
        ts, power, inlet = normal_signals(rng, rack_id, base, n, start)
        airflow = np.ones(n)
        stuck_ranges = []

        for ev in events[events.rack_id == rack_id].itertuples():
            i0 = int((ev.start - pd.Timestamp(start)) / pd.Timedelta(minutes=1))
            i1 = int((ev.end - pd.Timestamp(start)) / pd.Timedelta(minutes=1)) + 1
            k = np.arange(i1 - i0)

            if ev.type == "pendinginan_gagal":
                # suhu inlet naik pelan-pelan +9°C selama 40 menit, lalu tertahan
                inlet[i0:i1] += np.minimum(k / 40, 1.0) * 9.0
            elif ev.type == "aliran_udara_terhambat":
                # ΔT naik sampai 1.5x dalam 15 menit, padahal daya tetap
                airflow[i0:i1] = 1 + 0.5 * np.minimum(k / 15, 1.0)
            elif ev.type == "aliran_udara_ringan":
                # hanya +12%: suhu outlet & ΔT masih di rentang normal,
                # tapi hubungan "panas vs daya" sudah tidak wajar
                airflow[i0:i1] = 1 + 0.12 * np.minimum(k / 15, 1.0)
            elif ev.type == "lonjakan_beban":
                power[i0:i1] *= 1.5
            elif ev.type == "server_mati":
                power[i0:i1] *= 0.5
            elif ev.type == "sensor_macet":
                stuck_ranges.append((i0, i1))

        dt = delta_t_from_power(rng, power, base, airflow)
        df = build_rack_frame(rack_id, ts, inlet, power, dt)

        # sensor macet: semua nilai "membeku" di nilai terakhir sebelum macet
        for i0, i1 in stuck_ranges:
            cols = ["temp_inlet", "temp_outlet", "power_kw"]
            df.loc[i0:i1 - 1, cols] = df.loc[i0 - 1, cols].values

        frames.append(df)

    data = pd.concat(frames).sort_values(["timestamp", "rack_id"]).reset_index(drop=True)
    return data, events


if __name__ == "__main__":
    config.DATA_DIR.mkdir(exist_ok=True)

    train = make_training_data()
    train.to_csv(config.DATA_DIR / "train_normal.csv", index=False)
    print(f"[OK] Data latih : {len(train):>6} baris  -> data/train_normal.csv")

    test, events = make_test_data()
    test.to_csv(config.DATA_DIR / "test_with_anomalies.csv", index=False)
    events.to_csv(config.DATA_DIR / "test_events.csv", index=False)
    print(f"[OK] Data uji   : {len(test):>6} baris  -> data/test_with_anomalies.csv")
    print(f"[OK] Kunci jawaban: {len(events)} anomali -> data/test_events.csv\n")
    print(events[["event_id", "rack_id", "type", "start"]].to_string(index=False))
