"""
Mesin keputusan. Urutan untuk setiap pembacaan:

  Lapis 1  Guardrail     batas pasti (listrik padam, tegangan, suhu ASHRAE, sensor macet)
  Lapis 2  Z-score       seberapa jauh satu nilai dari normalnya node ini
  Lapis 3  Isolation F.  apakah kombinasi nilainya pernah terlihat saat normal
  Lapis 4  Korelasi      padam lokal atau padam total, jika ada >= 2 node

Keluaran berisi daftar temuan, paling banyak satu per keluarga gangguan.
"""

from collections import defaultdict, deque

from . import settings as S
from .model import NodeModel, load, to_vector

RANK = {"NORMAL": 0, "WARNING": 1, "CRITICAL": 2}
STUCK_FIELDS = ("temp_inlet_c", "temp_outlet_c", "humidity_inlet_rh", "ac_voltage_rms", "ac_current_rms")

# label -> (keluarga, akar masalah, rekomendasi)
CATALOG = {
    "POWER_BLACKOUT_PRE_UPS": ("power", "Listrik", "Pastikan UPS/genset aktif, cek sisa baterai UPS, lalu cek MCB dan panel."),
    "LOCAL_DEPT_BLACKOUT": ("power", "Listrik", "Hanya ruangan ini yang padam. Cek MCB dan panel SDP ruangan, bukan PLN."),
    "GLOBAL_POWER_OUTAGE": ("power", "Listrik", "Sebagian besar node padam bersamaan. Hubungi PLN/teknisi gedung, cek trafo dan genset."),
    "VOLTAGE_SAG": ("power", "Listrik", "Cek beban besar yang baru menyala di jalur yang sama dan kondisi AVR/stabilizer."),
    "OVERVOLTAGE": ("power", "Listrik", "Cek stabilizer dan sambungan netral oleh teknisi listrik."),
    "VOLTAGE_FLUCTUATION": ("power", "Listrik", "Tegangan masih dalam batas tetapi tidak biasa. Pantau dan cek sambungan listrik."),
    "THERMAL_ANOMALY_RISK": ("thermal", "Termal", "Cek AC/PAC ruangan dan pintu lorong dingin. Siapkan pendingin cadangan."),
    "AIRFLOW_RESTRICTION": ("thermal", "Termal", "Panas per kW naik. Cek kipas server, filter debu, dan ventilasi rak yang tertutup."),
    "CONDENSATION_RISK": ("thermal", "Termal", "Suhu mendekati titik embun. Naikkan suhu AC atau nyalakan dehumidifier."),
    "HUMIDITY_HIGH": ("humidity", "Kelembapan ruangan", "Nyalakan dehumidifier, lalu cek saluran air AC dan pintu ruangan."),
    "HUMIDITY_LOW": ("humidity", "Kelembapan ruangan", "Udara terlalu kering. Nyalakan humidifier dan pakai gelang antistatis."),
    "NON_POWER_SERVER_DOWN": ("server", "Non-listrik (server)", "Listrik normal tetapi beban hilang. Cek server: crash, shutdown, atau PSU."),
    "LOAD_DROP": ("server", "Non-listrik (server)", "Beban turun tidak wajar. Cek apakah sebagian server atau PSU mati."),
    "LOAD_SPIKE": ("server", "Non-listrik (server)", "Beban naik tidak wajar. Cek proses server dan perangkat baru di rak."),
    "SENSOR_STUCK": ("sensor", "Sensor", "Semua nilai tidak berubah. Cek kabel sensor lalu nyalakan ulang node."),
    "SENSOR_FAULT": ("sensor", "Sensor", "Sensor tidak terbaca. Cek kabel data, VCC, dan GND sensor pada node."),
    "PATTERN_ANOMALY": ("pattern", "Belum diketahui", "Kombinasi nilai tidak biasa. Periksa rak lalu tandai valid atau alarm palsu."),
}


def is_blackout(r: dict) -> bool:
    if r.get("sensor_status") == "NO_RESPONSE":
        return True
    v = r.get("ac_voltage_rms")
    return v is not None and v < 10


class Engine:
    def __init__(self, use_rules=True, use_z=True, use_if=True):
        self.use_rules, self.use_z, self.use_if = use_rules, use_z, use_if
        self.models: dict[str, NodeModel | None] = {}
        self.reset()

    def reset(self):
        self.hits = defaultdict(lambda: deque(maxlen=S.PERSIST_WINDOW))
        self.roc_hits = defaultdict(lambda: deque(maxlen=S.PERSIST_WINDOW))
        self.last_vals, self.same_since, self.same_count = {}, {}, defaultdict(int)
        self.was_black, self.recover_until = {}, {}

    def model_for(self, node_id) -> NodeModel | None:
        if node_id not in self.models:
            self.models[node_id] = load(node_id)
        return self.models[node_id]

    # ------------------------------------------------------------------
    def evaluate(self, node_id: str, reading: dict, ts: float, limits: dict | None = None,
                 context: list[dict] | None = None, backfill=False, scored: dict | None = None) -> dict:
        """
        ts      : waktu pembacaan (epoch detik)
        context : pembacaan terakhir node lain [{"node_id", "ts", "blackout", "window_s" (opsional)}]
        backfill: data susulan dari MicroSD, dinilai tanpa mengubah riwayat live
        scored  : skor model yang sudah dihitung (dipakai evaluasi supaya cepat)
        """
        lim = {**S.DEFAULT_LIMITS, **{k: v for k, v in (limits or {}).items() if v is not None}}
        found: dict[str, dict] = {}

        def add(label, severity, layer, reason):
            family, cause, advice = CATALOG[label]
            old = found.get(family)
            if old and RANK[old["severity"]] >= RANK[severity]:
                if old["label"] == label and reason not in old["reasons"]:
                    old["reasons"].append(reason)
                return
            found[family] = {"label": label, "family": family, "severity": severity, "layer": layer,
                             "reasons": [reason], "root_cause": cause, "recommendation": advice}

        black = is_blackout(reading)
        if self.use_rules:
            self._power_rules(reading, black, ts, lim, context or [], add)
            self._thermal_rules(node_id, reading, lim, backfill, add)
            self._sensor_rules(node_id, reading, black, ts, backfill, add)

        if not backfill:
            if black:
                self.was_black[node_id] = True
                self.hits[node_id].clear()
            elif self.was_black.pop(node_id, False):
                self.recover_until[node_id] = ts + S.UPS_RECHARGE_SECONDS

        # --- Lapis 2 & 3 --------------------------------------------------
        model = self.model_for(node_id)
        score = {"if_score": None, "z_score": None}
        if model and not black and (self.use_z or self.use_if):
            res = scored or model.score([to_vector(reading)])[0]
            score = {"if_score": res["if_score"], "z_score": res["z_score"]}
            hit = (self.use_z and res["z_hit"]) or (self.use_if and res["if_hit"])
            if not backfill:
                self.hits[node_id].append(hit)
                if hit and sum(self.hits[node_id]) >= S.PERSIST_HITS:
                    layer = "+".join(name for name, on in (("z-score", self.use_z and res["z_hit"]),
                                                           ("isolation-forest", self.use_if and res["if_hit"])) if on)
                    self._diagnose(node_id, reading, res, model, ts, layer, add)

        findings = sorted(found.values(), key=lambda f: -RANK[f["severity"]])
        numbers = [s for s in score.values() if s is not None]
        anomaly = max(numbers) if numbers else 0.0
        if any("guardrail" in f["layer"] for f in findings):
            anomaly = 100.0
        elif not findings:
            anomaly = min(anomaly, 99.0)
        return {
            "node_id": node_id,
            "status": findings[0]["severity"] if findings else "NORMAL",
            "label": findings[0]["label"] if findings else "NORMAL",
            "anomaly_score": round(anomaly, 1), **score, "findings": findings,
            "time_to_critical_min": self._ttc(reading, lim), "model_ready": model is not None,
        }

    # --- Lapis 1 (dan 4 untuk listrik padam) -------------------------------
    def _power_rules(self, r, black, ts, lim, context, add):
        if black:
            near = [c for c in context if abs(ts - c["ts"]) <= (c.get("window_s") or S.CORRELATION_WINDOW_S)]
            if not near:
                add("POWER_BLACKOUT_PRE_UPS", "CRITICAL", "guardrail",
                    "Tegangan sebelum UPS 0 V, node hidup dari daya cadangan")
                return
            down, total = 1 + sum(bool(c["blackout"]) for c in near), 1 + len(near)
            if down >= 2 and down > total / 2:
                add("GLOBAL_POWER_OUTAGE", "CRITICAL", "guardrail+korelasi",
                    f"{down} dari {total} node aktif padam dalam ±{S.CORRELATION_WINDOW_S} detik")
            else:
                add("LOCAL_DEPT_BLACKOUT", "CRITICAL", "guardrail+korelasi",
                    f"Tegangan node ini 0 V, {total - down} dari {total - 1} node lain masih bertegangan")
            return
        v, w = r.get("ac_voltage_rms"), r.get("active_power_w")
        if v is not None and v < lim["volt_min"]:
            add("VOLTAGE_SAG", "CRITICAL" if v < lim["volt_min"] - 25 else "WARNING", "guardrail",
                f"Tegangan {v:.1f} V di bawah batas {lim['volt_min']:g} V")
        if v is not None and v > lim["volt_max"]:
            add("OVERVOLTAGE", "CRITICAL" if v > lim["volt_max"] + 15 else "WARNING", "guardrail",
                f"Tegangan {v:.1f} V di atas batas {lim['volt_max']:g} V")
        if w is not None and lim["power_limit_w"] and w > lim["power_limit_w"]:
            add("LOAD_SPIKE", "CRITICAL", "guardrail",
                f"Daya {w:.0f} W melebihi batas rak {lim['power_limit_w']:g} W")

    def _thermal_rules(self, node_id, r, lim, backfill, add):
        t, dew, roc = r.get("temp_inlet_c"), r.get("dew_point_c"), r.get("thermal_roc_c_min") or 0.0
        h = r.get("humidity_inlet_rh")
        if h is not None and h > lim["humidity_max"]:
            add("HUMIDITY_HIGH", "WARNING", "guardrail", f"Kelembapan {h:.0f}% di atas batas {lim['humidity_max']:g}%")
        if h is not None and h < lim["humidity_min"]:
            add("HUMIDITY_LOW", "WARNING", "guardrail", f"Kelembapan {h:.0f}% di bawah batas {lim['humidity_min']:g}%")
        if t is None:
            return
        if t > lim["temp_limit_c"]:
            add("THERMAL_ANOMALY_RISK", "CRITICAL", "guardrail",
                f"Suhu inlet {t:.1f} °C melebihi batas {lim['temp_limit_c']:g} °C")
        if not backfill:
            self.roc_hits[node_id].append(roc >= lim["thermal_roc_warn"])
            if roc >= lim["thermal_roc_warn"] and sum(self.roc_hits[node_id]) >= S.PERSIST_HITS:
                add("THERMAL_ANOMALY_RISK", "WARNING", "guardrail", f"Suhu inlet naik cepat, {roc:.1f} °C per menit")
        if dew is not None and t - dew < S.CONDENSATION_SPREAD_C:
            add("CONDENSATION_RISK", "WARNING", "guardrail",
                f"Suhu inlet {t:.1f} °C hanya {t - dew:.1f} °C di atas titik embun")

    def _sensor_rules(self, node_id, r, black, ts, backfill, add):
        if r.get("temp_inlet_c") is None:
            add("SENSOR_FAULT", "WARNING", "guardrail", "DHT22 inlet tidak terbaca")
        if r.get("sensor_status") == "NOT_DETECTED":
            add("SENSOR_FAULT", "WARNING", "guardrail", "PZEM-004T belum pernah terbaca sejak node menyala")
        if backfill:
            return
        vals = tuple(r.get(f) for f in STUCK_FIELDS)
        if black or r.get("ac_voltage_rms") is None or vals != self.last_vals.get(node_id):
            self.last_vals[node_id], self.same_since[node_id], self.same_count[node_id] = vals, ts, 1
            return
        self.same_count[node_id] += 1
        held = ts - self.same_since[node_id]
        if held >= S.STUCK_SECONDS and self.same_count[node_id] >= S.STUCK_MIN_SAMPLES:
            add("SENSOR_STUCK", "WARNING", "guardrail", f"Semua nilai sensor sama persis selama ≥{S.STUCK_SECONDS} detik")

    # --- Menerjemahkan temuan model menjadi diagnosis -----------------------
    def _diagnose(self, node_id, r, res, model, ts, layer, add):
        z, lim = res["z"], model.z_limit
        power, base = r.get("active_power_w"), model.baseline("active_power_w")
        said = []

        def say(label, severity, feature):
            name, unit, dec = S.FEATURE_LABELS[feature]
            lo, hi = model.normal_range(feature)
            value = model.baseline(feature) + z[feature] * model.std[S.FEATURES.index(feature)]
            word = "lebih tinggi" if z[feature] > 0 else "lebih rendah"
            shown = f"{name} {value:.{dec}f} {unit}".rstrip()
            add(label, severity, layer, f"{shown}, {word} dari normal ({lo:.{dec}f}–{hi:.{dec}f})")
            said.append(label)

        load_odd = power is not None and abs(z["active_power_w"]) > lim
        if load_odd:
            if power < base * S.SERVER_DOWN_RATIO:
                say("NON_POWER_SERVER_DOWN", "CRITICAL", "active_power_w")
            elif z["active_power_w"] < 0:
                say("LOAD_DROP", "WARNING", "active_power_w")
            elif ts > self.recover_until.get(node_id, 0):
                say("LOAD_SPIKE", "WARNING", "active_power_w")
            else:
                return                                   # UPS sedang mengisi ulang baterai
        volt_key = max(("ac_voltage_rms", "voltage_roc_v_s"), key=lambda f: abs(z[f]))
        if abs(z[volt_key]) > lim:
            say("VOLTAGE_FLUCTUATION", "WARNING", volt_key)
        heat_key = max(("temp_inlet_c", "thermal_roc_c_min"), key=lambda f: z[f])
        if z[heat_key] > lim:
            say("THERMAL_ANOMALY_RISK", "WARNING", heat_key)
        elif z["dt_per_kw"] > lim and not load_odd:
            say("AIRFLOW_RESTRICTION", "WARNING", "dt_per_kw")
        if said:
            return

        # Isolation Forest curiga, tetapi tidak ada fitur yang melewati batas z
        top = max(z, key=lambda f: abs(z[f]))
        if abs(z[top]) < 3:
            add("PATTERN_ANOMALY", "WARNING", layer, "Kombinasi nilai tidak biasa, walau tiap nilai masih wajar")
        elif top in ("dt_per_kw", "delta_t_c") and z[top] > 0:
            say("AIRFLOW_RESTRICTION", "WARNING", "dt_per_kw")
        else:
            say("PATTERN_ANOMALY", "WARNING", top)

    @staticmethod
    def _ttc(r, lim):
        """Perkiraan menit sampai suhu inlet melewati batas, jika kenaikannya berlanjut."""
        t, roc = r.get("temp_inlet_c"), r.get("thermal_roc_c_min") or 0.0
        if t is None:
            return None
        if t >= lim["temp_limit_c"]:
            return 0.0
        if roc < 0.3:
            return None
        return round((lim["temp_limit_c"] - t) / roc, 1)
