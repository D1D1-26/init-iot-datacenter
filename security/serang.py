"""
Demo Peretasan Beretika: mencoba menyerang sistem INIT milik sendiri di laptop ini.

Target dikunci ke 127.0.0.1. Skrip tidak menerima alamat lain, karena menyerang sistem
orang lain tanpa izin adalah pelanggaran hukum (UU ITE).

Jalankan saat start.ps1 menyala:  ..\\.venv\\Scripts\\python.exe serang.py
Hasilnya juga muncul di halaman "Keamanan" pada dashboard.
"""

import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

HOST = "127.0.0.1"
WEB = f"http://{HOST}:8000"
ROOT = Path(__file__).resolve().parent.parent
results = []


def report(no, name, blocked, detail):
    results.append(blocked)
    print(f"[{'DITAHAN' if blocked else ' BOBOL '}] {no}. {name}\n           {detail}")


def connect(username=None, password=None, client_id="penyerang", port=1883, tls=False):
    """Mengembalikan (client, alasan). client = None jika ditolak."""
    state = {}
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, reconnect_on_failure=False)
    if username:
        c.username_pw_set(username, password)
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        c.tls_set_context(ctx)
    c.on_connect = lambda _c, _u, _f, reason, _p: state.setdefault("reason", reason)
    c.on_disconnect = lambda *_: state.setdefault("closed", True)
    try:
        c.connect(HOST, port, keepalive=10)
    except OSError as e:
        return None, f"{type(e).__name__}: {e}"
    c.loop_start()
    for _ in range(30):
        if "reason" in state or "closed" in state:
            break
        time.sleep(0.1)
    reason = state.get("reason")
    if reason is None or reason.is_failure:
        c.loop_stop()
        return None, str(reason or "koneksi diputus")
    c.state = state
    return c, str(reason)


def payload(node_id, when=None, volts=0):
    when = when or datetime.now(timezone.utc)
    return {
        "node_id": node_id, "timestamp_utc": when.isoformat(), "is_buffered_data": False, "batch_seq_id": 1,
        "rack_thermal": {"temp_inlet_c": 60}, "pre_ups_power": {"ac_voltage_rms": volts, "sensor_status": "OK"},
    }


def kicked(cred, topic, message):
    """Login sah sebagai node yang kuncinya bocor, lalu menulis ke `topic`. True jika broker memutus koneksi."""
    c, why = connect(cred["node_id"], cred["api_key"], client_id="kunci-bocor")
    if not c:
        return False, f"tidak bisa login: {why}"
    c.publish(topic, json.dumps(message), qos=1)
    for _ in range(20):
        if "closed" in c.state:
            break
        time.sleep(0.1)
    blocked = "closed" in c.state
    c.disconnect()
    c.loop_stop()
    return blocked, "koneksi diputus broker" if blocked else "pesan diterima broker"


def http(method, path, body=None, headers=None):
    req = urllib.request.Request(WEB + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Accept": "application/json", "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def main():
    cred = json.loads((ROOT / "simulator" / "credentials.json").read_text(encoding="utf-8"))[-1]
    me, victim = cred["node_id"], "INIT-NODE-02"
    print(f"Target: {HOST} (sistem sendiri). Skenario kunci bocor memakai {me}.\n\n--- MQTT ---")

    c, why = connect()
    report(1, "Koneksi anonim ke broker", c is None, why)
    tried = [connect("INIT-NODE-01", f"tebakan-{i}") for i in range(7)]
    report(2, "Menebak API key 7 kali", all(t[0] is None for t in tried) and tried[0][1] != tried[-1][1],
           f"percobaan 1: {tried[0][1]}; percobaan 7: {tried[-1][1]}")
    c, why = connect("init-backend", "admin")
    report(3, "Menyamar sebagai backend", c is None, why)
    c, why = connect(me, cred["api_key"], client_id=victim)
    report(4, f"Mengusir {victim} dengan memakai client ID yang sama", c is None, why)
    ok, why = kicked(cred, f"init/nodes/{victim}/telemetry", payload(victim))
    report(5, f"Node bocor menulis data palsu ke topik {victim}", ok, why)
    ok, why = kicked(cred, f"init/nodes/{victim}/command", {"type": "sim", "scenario": "blackout"})
    report(6, f"Node bocor mengirim perintah ke {victim}", ok, why)

    c, why = connect(me, cred["api_key"], client_id="penyadap")
    seen, codes = [], []
    if c:
        c.on_message = lambda _c, _u, m: seen.append(m.topic)
        c.on_subscribe = lambda _c, _u, _m, rc, _p: codes.extend(map(str, rc))
        c.subscribe("init/#")
        time.sleep(4)
        c.disconnect()
        c.loop_stop()
    report(7, "Menyadap semua topik (init/#)", c is not None and not seen and bool(codes),
           f"{len(seen)} pesan tersadap, jawaban broker: {', '.join(codes) or why}")
    c, why = connect(tls=True, port=8883)
    report(8, "Masuk lewat port jaringan 8883 tanpa kunci PSK", c is None, why)

    print("\n--- HTTP / API ---")
    auth = {"X-Node-Id": me, "X-Api-Key": cred["api_key"]}
    code, _ = http("POST", "/api/v1/telemetry", {}, {"X-Node-Id": victim, "X-Api-Key": "salah"})
    report(9, "Mengirim telemetri dengan API key salah", code == 401, f"HTTP {code}")
    code, _ = http("POST", "/api/v1/telemetry", payload(victim), auth)
    report(10, f"Node bocor mengaku sebagai {victim} di isi payload", code == 422, f"HTTP {code}")
    code, _ = http("POST", "/api/v1/telemetry", payload(me, datetime.now(timezone.utc) - timedelta(minutes=10)), auth)
    report(11, "Memutar ulang data 10 menit lalu (replay)", code == 422, f"HTTP {code}")
    code, _ = http("POST", "/api/v1/telemetry", payload(me, volts="0; DROP TABLE nodes"), auth)
    report(12, "Menyisipkan SQL di nilai tegangan", code == 422, f"HTTP {code}")
    code, _ = http("GET", "/api/v1/comparison?nodes=" + urllib.parse.quote("' OR 1=1 --"))
    report(13, "Membaca data dashboard tanpa login", code == 401, f"HTTP {code}")
    code, _ = http("POST", "/api/v1/simulation", {"nodes": [victim], "scenario": "blackout"})
    report(14, "Mengubah simulator tanpa login", code in (401, 419), f"HTTP {code}")
    code, text = http("GET", "/.env")
    report(15, "Mengambil file .env", code != 200 and "APP_KEY" not in text, f"HTTP {code}")
    with urllib.request.urlopen(WEB + "/login", timeout=10) as r:
        frame = r.headers.get("X-Frame-Options")
    report(16, "Membungkus halaman login di iframe (clickjacking)", frame == "DENY", f"X-Frame-Options: {frame}")

    print(f"\n{sum(results)} dari {len(results)} serangan ditahan.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
