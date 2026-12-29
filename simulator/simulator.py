"""
Simulator 3 node rak. Tiap node adalah klien MQTT sendiri dengan API key sendiri,
jadi alurnya sama persis dengan ESP32 asli.

Skenario diatur dari halaman "Simulator" di dashboard (dikirim lewat topik .../command).
Jalankan:  python simulator.py
"""

import json
import logging
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ai-service"))
from init_ai.physics import SCENARIOS, RackSim  # noqa: E402
from init_ai.profiles import SIM_PROFILES  # noqa: E402

CREDENTIALS = Path(os.environ.get("SIM_CREDENTIALS") or Path(__file__).with_name("credentials.json"))
INTERVAL = 3.0  # dipakai sampai pengaturan node diterima dari server
BATCH_SIZE = 50
PARAM_RANGE = {"voltage": (100, 280), "load": (0, 2), "inlet_target": (15, 45), "airflow": (0.5, 3)}
THERMAL = ("temp_inlet_c", "temp_outlet_c", "humidity_inlet_rh", "dew_point_c", "thermal_roc_c_min")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("simulator")


class SimNode(threading.Thread):
    def __init__(self, cred: dict, offset: float):
        self.node_id = cred["node_id"]
        super().__init__(daemon=True, name=self.node_id)
        self.offset = offset
        prof = SIM_PROFILES.get(self.node_id, {"base_power_w": 500.0, "inlet_base": 22.5})
        self.sim = RackSim(prof["base_power_w"], prof["inlet_base"], interval=INTERVAL)
        self.lock = threading.Lock()
        self.queue: list[dict] = []              # pengganti MicroSD saat "jaringan putus"
        self.waiting: dict[str, list[dict]] = {}  # batch terkirim yang belum di-ACK server
        self.seq = 0
        self.interval, self.active, self.config, self.rising = INTERVAL, True, {}, 0
        self.base = f"init/nodes/{self.node_id}"
        # Pemanasan supaya laju suhu dan beban sudah stabil sejak data pertama
        now = time.time()
        for i in range(40):
            self.sim.step(now - (40 - i) * INTERVAL)

        c = self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.node_id)
        c.username_pw_set(self.node_id, cred["api_key"])
        c.will_set(f"{self.base}/online", "offline", qos=1, retain=True)
        c.on_connect, c.on_message = self.on_connect, self.on_message
        c.reconnect_delay_set(1, 5)

    def on_connect(self, client, _userdata, _flags, reason, _props):
        if reason.is_failure:
            log.warning("%s ditolak broker: %s", self.node_id, reason)
            return
        client.subscribe(f"{self.base}/command", qos=1)
        client.publish(f"{self.base}/online", "online", qos=1, retain=True)
        log.info("%s terhubung", self.node_id)

    def on_message(self, _client, _userdata, msg):
        try:
            cmd = json.loads(msg.payload)
            if cmd.get("type") == "batch_ack":
                self.waiting.pop(cmd.get("batch_id"), None)
            elif cmd.get("type") == "config":
                self.apply_config(cmd["config"])
            elif cmd.get("type") == "sim" and cmd.get("scenario") in SCENARIOS:
                raw = cmd.get("params") or {}
                params = {k: min(hi, max(lo, float(raw[k]))) for k, (lo, hi) in PARAM_RANGE.items() if raw.get(k) is not None}
                with self.lock:
                    self.sim.set(cmd["scenario"], **params)
                log.info("%s skenario: %s %s", self.node_id, cmd["scenario"], params or "")
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            log.warning("%s perintah tidak valid: %s", self.node_id, e)

    def apply_config(self, config: dict):
        """Pengaturan dari halaman Node terdaftar, sama seperti yang diterima ESP32."""
        interval = min(30.0, max(2.0, float(config["sample_interval_s"])))
        with self.lock:
            self.config, self.interval, self.active = config, interval, bool(config["active"])
            self.sim.dt = interval
            self.sim.temps = deque(self.sim.temps, maxlen=max(5, round(60 / interval)))
        log.info("%s pengaturan: tiap %g dtk, suhu maks %s °C, %s", self.node_id, interval, config.get("temp_limit_c"),
                 "aktif" if self.active else "nonaktif")

    def edge_alarm(self, r: dict) -> str | None:
        """Alarm lokal dengan batas yang sama dengan server, urutannya sama dengan firmware ESP32."""
        c = self.config
        if not c:
            return None
        self.rising = self.rising + 1 if r["thermal_roc_c_min"] >= c["thermal_roc_warn"] else 0
        volt, temp, hum, watt = (r.get(k) for k in ("ac_voltage_rms", "temp_inlet_c", "humidity_inlet_rh", "active_power_w"))
        if r["sensor_status"] == "NO_RESPONSE":
            return "BLACKOUT"
        if temp is not None and temp > c["temp_limit_c"]:
            return "TEMP_HIGH"
        if volt is not None and volt < c["volt_min"]:
            return "VOLT_LOW"
        if volt is not None and volt > c["volt_max"]:
            return "VOLT_HIGH"
        if watt is not None and c.get("power_limit_w") and watt > c["power_limit_w"]:
            return "POWER_HIGH"
        if hum is not None and hum > c["humidity_max"]:
            return "HUMIDITY_HIGH"
        if hum is not None and hum < c["humidity_min"]:
            return "HUMIDITY_LOW"
        return "TEMP_RISING" if self.rising >= 4 else None

    def payload(self, now: float, r: dict, buffered: bool) -> dict:
        self.seq += 1
        alarm = self.edge_alarm(r)
        stamp = datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return {
            "node_id": self.node_id, "timestamp_utc": stamp, "is_buffered_data": buffered, "batch_seq_id": self.seq,
            "device_health": {"power_source_mode": "UPS_BACKUP" if r["sensor_status"] == "NO_RESPONSE" else "AC_MAINS",
                              "network_link_type": "SIMULATED", "wifi_rssi_dbm": None,
                              "pending_queue_files": -(-len(self.queue) // BATCH_SIZE), "config_rev": self.config.get("rev")},
            "edge_anomaly_flag": alarm is not None, "edge_alarm": alarm,
            "rack_thermal": {k: r[k] for k in THERMAL},
            "pre_ups_power": {k: v for k, v in r.items() if k not in THERMAL},
        }

    def flush_queue(self):
        while self.queue:
            items, self.queue = self.queue[:BATCH_SIZE], self.queue[BATCH_SIZE:]
            batch_id = f"{self.node_id}-{items[0]['batch_seq_id']}"
            self.waiting[batch_id] = items
            self.client.publish(f"{self.base}/batch", json.dumps({"batch_id": batch_id, "items": items}), qos=1)
            log.info("%s mengirim ulang %d data tertunda", self.node_id, len(items))

    def run(self):
        self.client.connect_async("127.0.0.1", 1883, keepalive=20)
        self.client.loop_start()
        next_at = time.time() + INTERVAL + self.offset
        while True:
            time.sleep(max(0.0, next_at - time.time()))
            now, next_at = time.time(), max(next_at + self.interval, time.time())
            if not self.active:
                continue
            with self.lock:
                reading, offline = self.sim.step(now), self.sim.scenario == "offline"
            if offline or not self.client.is_connected():
                self.queue.append(self.payload(now, reading, True))
                del self.queue[:-2000]
                continue
            self.flush_queue()
            self.client.publish(f"{self.base}/telemetry", json.dumps(self.payload(now, reading, False)), qos=1)


def main():
    if not CREDENTIALS.exists():
        raise SystemExit("credentials.json belum ada. Jalankan dulu: php artisan init:setup (di folder web)")
    nodes = [SimNode(c, i) for i, c in enumerate(json.loads(CREDENTIALS.read_text(encoding="utf-8")))]
    for n in nodes:
        n.start()
    log.info("Simulator berjalan: %s", ", ".join(n.node_id for n in nodes))
    while True:
        time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
