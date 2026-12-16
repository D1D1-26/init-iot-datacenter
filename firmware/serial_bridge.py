"""
Menghubungkan ESP32 ke INIT lewat kabel USB.

  python serial_bridge.py            jembatan USB -> MQTT (dipakai jika Wi-Fi bermasalah)
  python serial_bridge.py --setup    isi node ID, API key, dan alamat broker ke ESP32
  python serial_bridge.py --wifi     isi nama dan password Wi-Fi (password tidak tampil)
  python serial_bridge.py --show     tampilkan kondisi sensor dan jaringan ESP32
  python serial_bridge.py --setup --cloud    arahkan ESP32 ke broker di Azure

Tutup Serial Monitor Arduino dulu, karena port COM hanya bisa dipakai satu program.
"""

import argparse
import getpass
import json
import socket
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import serial
from serial.tools import list_ports

CREDENTIALS = Path(__file__).with_name("credentials.json")
CLOUD_CREDENTIALS = Path(__file__).with_name("credentials.cloud.json")  # dibuat oleh cloud/secrets.sh


def open_port(name: str | None) -> serial.Serial:
    if not name:
        found = [p.device for p in list_ports.comports() if "CP210" in (p.description or "") or "CH340" in (p.description or "")]
        if not found:
            sys.exit("ESP32 tidak ditemukan. Periksa kabel USB, atau sebutkan port: --port COM3")
        name = found[0]
    port = serial.Serial()
    port.port, port.baudrate, port.timeout, port.write_timeout = name, 115200, 0.2, 2
    port.dtr = port.rts = False  # supaya ESP32 tidak ikut reset saat port dibuka
    try:
        port.open()
    except serial.SerialException as e:
        sys.exit(f"Port {name} tidak bisa dibuka. Tutup Serial Monitor Arduino. ({e})")
    return port


def send(port: serial.Serial, line: str) -> None:
    port.write((line + "\n").encode())
    port.flush()


def comments(port: serial.Serial, seconds: float) -> None:
    """Tampilkan hanya baris keterangan (#). Baris data (T:) dilewati."""
    end = time.time() + seconds
    while time.time() < end:
        line = port.readline().decode("utf-8", "replace").strip()
        if line.startswith("#"):
            print(line)


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # tidak mengirim paket, hanya memilih antarmuka jaringan
        return s.getsockname()[0]


def bridge(port: serial.Serial, cred: dict) -> None:
    node, base = cred["node_id"], f"init/nodes/{cred['node_id']}"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=node)
    client.username_pw_set(node, cred["api_key"])
    client.will_set(f"{base}/online", "offline", qos=1, retain=True)
    client.reconnect_delay_set(1, 5)

    def on_connect(c, _u, _f, reason, _p):
        if reason.is_failure:
            print("Ditolak broker:", reason)
            return
        c.subscribe(f"{base}/status")
        c.publish(f"{base}/online", "online", qos=1, retain=True)
        print("Jembatan USB tersambung ke broker")

    client.on_connect = on_connect
    client.on_message = lambda _c, _u, m: send(port, "S:" + m.payload.decode())

    running = False
    print(f"Membaca {port.port} untuk {node}. Tekan Ctrl+C untuk berhenti.")
    while True:
        line = port.readline().decode("utf-8", "replace").strip()
        if line.startswith("#"):
            print(line)
        if not line.startswith("T:"):
            continue
        try:
            link = json.loads(line[2:])["device_health"]["network_link_type"]
        except (ValueError, KeyError, TypeError):
            continue  # baris terpotong
        # Dua koneksi dengan client ID sama akan saling memutus, jadi jembatan mengalah saat Wi-Fi hidup
        if link == "WIFI":
            if running:
                print("Wi-Fi ESP32 sudah tersambung, jembatan USB berhenti mengirim")
                client.disconnect()
                client.loop_stop()
                running = False
            continue
        if not running:
            client.connect_async("127.0.0.1", 1883, keepalive=10)
            client.loop_start()
            running = True
        if client.is_connected():
            client.publish(f"{base}/telemetry", line[2:])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--broker", help="alamat IP laptop, otomatis jika kosong")
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--cloud", action="store_true", help="pakai node dan broker di Azure")
    ap.add_argument("--wifi", action="store_true")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    if args.cloud and not args.setup:
        sys.exit("--cloud dipakai bersama --setup. Jembatan USB hanya untuk broker di laptop.")
    path = CLOUD_CREDENTIALS if args.cloud else CREDENTIALS
    if not path.exists():
        sys.exit(f"{path} belum ada")
    cred = json.loads(path.read_text(encoding="utf-8-sig"))
    port = open_port(args.port)

    if args.setup:
        ip = args.broker or cred.get("broker") or lan_ip()
        for line in (f"node {cred['node_id']}", f"key {cred['api_key']}", f"broker {ip} 8883"):
            send(port, line)
            time.sleep(0.3)
        print(f"Node {cred['node_id']} diarahkan ke broker {ip}:8883")
    if args.wifi:
        ssid = input("Nama Wi-Fi (2,4 GHz): ").strip()
        send(port, f"wifi {ssid}|{getpass.getpass('Password Wi-Fi: ')}")
    if args.setup or args.wifi:
        comments(port, 1)
        send(port, "reboot")
        comments(port, 12)
    if args.show:
        send(port, "show")
        comments(port, 4)
    if not (args.setup or args.wifi or args.show):
        bridge(port, cred)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBerhenti")
    except serial.SerialException as e:
        sys.exit(f"Koneksi USB terputus: {e}")
