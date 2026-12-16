"""
config.py — Semua pengaturan sistem ada di sini.

Kalau mau mengubah batas suhu, jumlah menit, dll, cukup ubah file ini.
Tidak perlu menyentuh file lain.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Lokasi folder
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"          # data sensor (CSV)
MODEL_DIR = BASE_DIR / "models"       # model yang sudah dilatih
RESULT_DIR = BASE_DIR / "results"     # hasil deteksi, evaluasi, grafik

MODEL_PATH = MODEL_DIR / "anomaly_model.joblib"

# ---------------------------------------------------------------------------
# Rak yang dipantau
#   base_power_kw : beban rata-rata rak (hanya untuk data simulasi)
#   power_limit_kw: batas daya rak (misal 80% kapasitas PDU) -> dipakai aturan
# ---------------------------------------------------------------------------
RACKS = {
    "A1": {"base_power_kw": 3.5, "power_limit_kw": 6.0},
    "A2": {"base_power_kw": 5.0, "power_limit_kw": 8.0},
    "A3": {"base_power_kw": 2.5, "power_limit_kw": 4.5},
}

# ---------------------------------------------------------------------------
# Fitur yang dipakai model (3 dari sensor + 2 hasil hitungan, lihat features.py)
# Kalau daftar ini diubah, model WAJIB dilatih ulang (python train.py).
# ---------------------------------------------------------------------------
FEATURES = ["temp_inlet", "temp_outlet", "power_kw", "delta_t", "dt_per_kw"]

# Nama yang enak dibaca manusia untuk setiap fitur (dipakai di "alasan")
#   (label, satuan, jumlah angka di belakang koma)
FEATURE_LABELS = {
    "temp_inlet": ("Suhu inlet", "°C", 1),
    "temp_outlet": ("Suhu outlet", "°C", 1),
    "power_kw": ("Daya", "kW", 2),
    "delta_t": ("Selisih suhu (ΔT)", "°C", 1),
    "dt_per_kw": ("Panas per kW (ΔT/kW)", "°C/kW", 2),
}

# ---------------------------------------------------------------------------
# LAPIS 1 — Aturan (rule)
# ---------------------------------------------------------------------------
INLET_TEMP_CRITICAL = 27.0     # °C, batas atas rekomendasi ASHRAE untuk inlet
SENSOR_STUCK_MINUTES = 10      # nilai sama persis selama X menit = sensor macet
SENSOR_OFFLINE_MINUTES = 5     # tidak ada data selama X menit = sensor offline

# ---------------------------------------------------------------------------
# LAPIS 2 & 3 — Z-score + Isolation Forest
# ---------------------------------------------------------------------------
N_TREES = 200                  # jumlah "pohon" di Isolation Forest
MAX_SAMPLES = 2048             # jumlah data yang dilihat tiap pohon
                               # (lebih besar = lebih teliti membedakan yang aneh)
RANDOM_SEED = 42               # supaya hasil latihan selalu sama

# Skor 0–100 = "lebih aneh dari berapa persen kondisi normal".
# Skor 99.9 artinya: lebih aneh dari 99.9% data normal saat latihan.
# Naikkan kalau alarm palsu terlalu banyak, turunkan kalau banyak yang lolos.
MODEL_SCORE_THRESHOLD = 99.9

# Saat menjelaskan alasan, fitur dianggap "menyimpang" kalau
# jaraknya dari rata-rata normal lebih dari X kali standar deviasi.
REASON_Z_THRESHOLD = 3.0

# ---------------------------------------------------------------------------
# Logika alert (anti alarm berisik)
# ---------------------------------------------------------------------------
PERSISTENCE_WINDOW = 5         # lihat 5 menit terakhir...
PERSISTENCE_MIN_HITS = 3       # ...alert kalau minimal 3 menit anomali
INCIDENT_GAP_MINUTES = 15      # kejadian dianggap selesai kalau 15 menit normal;
                               # selama kejadian berlangsung tidak ada alert ulang
