"""Semua angka yang bisa disetel ada di sini."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "models"
RESULT_DIR = BASE_DIR / "results"

# --- Lapis 1: batas pasti (default; tiap node bisa punya batas sendiri) -------
DEFAULT_LIMITS = {
    "temp_limit_c": 27.0,      # batas atas rekomendasi ASHRAE TC 9.9
    "volt_min": 205.0,
    "volt_max": 240.0,
    "power_limit_w": None,     # batas daya rak, kosong = tidak diperiksa
    "humidity_min": 20.0,      # %RH, di bawah ini listrik statis berisiko
    "humidity_max": 80.0,      # %RH, di atas ini korosi dan kondensasi berisiko
    "thermal_roc_warn": 0.8,   # °C/menit, naik cepat walau belum lewat batas (mengikuti profil pendingin)
}
CONDENSATION_SPREAD_C = 3.0    # suhu inlet - titik embun < 3 °C = risiko kondensasi
STUCK_SECONDS = 60             # semua sensor sama persis selama ini = macet
STUCK_MIN_SAMPLES = 10
SERVER_DOWN_RATIO = 0.20       # daya < 20% beban normal = server mati
UPS_RECHARGE_SECONDS = 60      # sesudah padam, UPS mengisi baterai: daya naik itu wajar

# --- Lapis 2 & 3: model per node ---------------------------------------------
FEATURES = [
    "ac_voltage_rms", "ac_current_rms", "active_power_w", "power_factor",
    "temp_inlet_c", "humidity_inlet_rh", "thermal_roc_c_min", "voltage_roc_v_s",
    "temp_outlet_c", "delta_t_c", "dt_per_kw",
]
FEATURE_LABELS = {
    "ac_voltage_rms": ("Tegangan", "V", 1),
    "ac_current_rms": ("Arus", "A", 2),
    "active_power_w": ("Daya", "W", 0),
    "power_factor": ("Faktor daya", "", 2),
    "temp_inlet_c": ("Suhu inlet", "°C", 1),
    "humidity_inlet_rh": ("Kelembapan", "%RH", 1),
    "thermal_roc_c_min": ("Laju suhu", "°C/menit", 2),
    "voltage_roc_v_s": ("Laju tegangan", "V/s", 2),
    "temp_outlet_c": ("Suhu outlet", "°C", 1),
    "delta_t_c": ("Selisih suhu ΔT", "°C", 1),
    "dt_per_kw": ("Panas per kW (ΔT/kW)", "°C/kW", 1),
}
N_TREES = 120
MAX_SAMPLES = 1024
RANDOM_SEED = 42
MIN_TRAIN_ROWS = 600           # ±30 menit data normal pada interval 3 detik
Z_FLOOR = 4.0                  # batas z-score paling rendah
IF_PERCENTILE = 99.9          # lebih aneh dari 99,9% data normal = dicurigai

PERSIST_WINDOW = 6             # model harus konsisten: 4 dari 6 data terakhir
PERSIST_HITS = 4

# --- Lapis 4: korelasi antar-node --------------------------------------------
CORRELATION_WINDOW_S = 10
