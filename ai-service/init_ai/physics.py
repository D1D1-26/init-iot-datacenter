"""
Model fisika sederhana satu rak server. Dipakai simulator DAN pembuat data latih,
supaya node simulasi dinilai oleh model yang belajar dari perilaku yang sama.
"""

import math
import random
from collections import deque

SCENARIOS = {
    "normal": {},
    "blackout": {},
    "sag": {"voltage": 190.0},
    "overvoltage": {"voltage": 248.0},
    "overheat": {"inlet_target": 34.0},
    "airflow": {"airflow": 1.5},
    "server_down": {"load": 0.06},
    "load_spike": {"load": 1.6},
    "sensor_stuck": {},
    "offline": {},
    "custom": {},
}


def dew_point(temp_c: float, rh: float) -> float:
    a, b = 17.62, 243.12
    g = math.log(max(rh, 1.0) / 100) + a * temp_c / (b + temp_c)
    return b * g / (a - g)


class RackSim:
    """Satu rak. Panggil step() tiap `interval` detik untuk mendapat satu pembacaan."""

    def __init__(self, base_power_w=500.0, inlet_base=22.5, seed=None, interval=3.0):
        self.rng = random.Random(seed)
        self.base = base_power_w
        self.inlet_base = inlet_base
        self.dt = interval
        self.scenario = "normal"
        self.params = {}
        self.v_slow = self.p_slow = self.h_slow = 0.0
        self.inlet_extra = 0.0
        self.delta_t = 10.0
        self.load = 1.0
        self.energy = 12.0
        self.temps = deque(maxlen=max(2, round(60 / interval)))
        self.prev_v = None
        self.last = None

    def set(self, scenario="normal", **params):
        if scenario not in SCENARIOS:
            raise ValueError(f"Skenario tidak dikenal: {scenario}")
        self.scenario = scenario
        self.params = {**SCENARIOS[scenario], **{k: v for k, v in params.items() if v is not None}}

    def _ar(self, value, sigma, tau=1800.0):
        """Gerakan pelan acak yang selalu kembali ke nol (sebaran tetap = sigma)."""
        k = math.exp(-self.dt / tau)
        return value * k + self.rng.gauss(0, sigma * math.sqrt(1 - k * k))

    def step(self, t: float) -> dict:
        """t = waktu epoch detik. Mengembalikan pembacaan sensor mentah + turunan."""
        if self.scenario == "sensor_stuck" and self.last:
            return dict(self.last)

        g, p = self.rng.gauss, self.params
        hour = (t / 3600 + 7) % 24
        self.v_slow = self._ar(self.v_slow, 1.5)
        self.p_slow = self._ar(self.p_slow, 0.02)
        self.h_slow = self._ar(self.h_slow, 1.5)

        # Beban: pola harian, puncak jam 14.00
        self.load += (p.get("load", 1.0) - self.load) * min(1.0, self.dt / 4)
        watts = self.base * self.load * (1 + 0.06 * math.sin(2 * math.pi * (hour - 8) / 24)
                                         + self.p_slow + g(0, 0.008))

        # Suhu inlet: siklus AC ±45 menit + harian + gangguan pendinginan
        target_extra = p["inlet_target"] - self.inlet_base if "inlet_target" in p else 0.0
        self.inlet_extra += (target_extra - self.inlet_extra) * (1 - math.exp(-self.dt / p.get("tau", 90.0)))
        inlet = (self.inlet_base + self.inlet_extra + 0.35 * math.sin(2 * math.pi * t / 2700)
                 + 0.3 * math.sin(2 * math.pi * (hour - 9) / 24) + g(0, 0.06))

        # Panas keluar sebanding dengan daya; aliran udara terhambat menaikkannya
        dt_target = 10.0 * watts / self.base * p.get("airflow", 1.0)
        self.delta_t += (dt_target - self.delta_t) * (1 - math.exp(-self.dt / 60))
        outlet = inlet + self.delta_t + g(0, 0.06)
        rh = min(95.0, max(10.0, 48 + self.h_slow - 2.0 * self.inlet_extra + g(0, 0.3)))

        inlet_r, outlet_r, rh_r = round(inlet, 1), round(outlet, 1), round(rh, 1)
        self.temps.append(inlet_r)
        roc = self._slope()

        out = {
            "temp_inlet_c": inlet_r, "temp_outlet_c": outlet_r, "humidity_inlet_rh": rh_r,
            "dew_point_c": round(dew_point(inlet_r, rh_r), 1), "thermal_roc_c_min": round(roc, 2),
        }
        if self.scenario == "blackout":
            self.prev_v = None
            out |= dict.fromkeys(("ac_voltage_rms", "ac_current_rms", "active_power_w", "apparent_power_va",
                                  "power_factor", "ac_frequency_hz", "voltage_roc_v_s"))
            out |= {"energy_total_kwh": round(self.energy, 3), "sensor_status": "NO_RESPONSE"}
        else:
            volt = round(p.get("voltage", 221.0) + self.v_slow + g(0, 0.35), 1)
            pf = round(min(1.0, (0.92 if self.load > 0.3 else 0.55) + g(0, 0.004)), 2)
            current = round(watts / (volt * pf), 3)
            power = round(volt * current * pf, 1)
            self.energy += power * self.dt / 3.6e6
            vroc = 0.0 if self.prev_v is None else (volt - self.prev_v) / self.dt
            self.prev_v = volt
            out |= {
                "ac_voltage_rms": volt, "ac_current_rms": current, "active_power_w": power,
                "apparent_power_va": round(volt * current, 1), "power_factor": pf,
                "ac_frequency_hz": round(50 + g(0, 0.03), 1), "energy_total_kwh": round(self.energy, 3),
                "voltage_roc_v_s": round(vroc, 2), "sensor_status": "OK",
            }
        self.last = out
        return dict(out)

    def _slope(self) -> float:
        """Kemiringan garis suhu 60 detik terakhir (°C per menit)."""
        n = len(self.temps)
        if n < 5:
            return 0.0
        mx = (n - 1) / 2
        my = sum(self.temps) / n
        num = sum((i - mx) * (v - my) for i, v in enumerate(self.temps))
        den = sum((i - mx) ** 2 for i in range(n))
        return num / den * 60 / self.dt
