"""
api.py — Layanan web (REST API) supaya model bisa dipakai Laravel / aplikasi lain.

Jalankan:  uvicorn api:app --port 8000
Dokumentasi interaktif otomatis: http://127.0.0.1:8000/docs

Endpoint:
  POST /readings     kirim 1 data sensor -> dapat status, skor, alasan, perlu alert atau tidak
  GET  /racks/status status terakhir setiap rak (termasuk deteksi sensor OFFLINE)
  GET  /health       cek layanan hidup

Alur yang disarankan:
  ESP32 --MQTT/HTTP--> Laravel (simpan ke DB) --POST /readings--> API ini
  Laravel menyimpan hasilnya; kalau "send_alert": true -> kirim notifikasi.
"""

from datetime import datetime

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import config
from detector import Detector

app = FastAPI(title="INIT — Deteksi Anomali Data Center", version="0.1")
detector = Detector()                 # model dimuat sekali saat server menyala
latest = {}                           # rack_id -> hasil terakhir + waktu diterima


class Reading(BaseModel):
    rack_id: str = Field(examples=["A1"])
    timestamp: datetime | None = Field(None, description="Kosongkan untuk memakai waktu server")
    temp_inlet: float = Field(examples=[21.8])
    temp_outlet: float = Field(examples=[31.5])
    power_kw: float = Field(examples=[3.45])


@app.get("/health")
def health():
    return {"status": "ok", "racks": list(detector.model.racks)}


@app.post("/readings")
def post_reading(reading: Reading):
    if reading.rack_id not in detector.model.racks:
        raise HTTPException(404, f"Rak {reading.rack_id} belum punya model. Latih ulang dengan data rak ini.")

    data = reading.model_dump()
    data["timestamp"] = data["timestamp"] or datetime.now()
    result = detector.process_reading(data)
    latest[reading.rack_id] = {**result, "received_at": datetime.now().isoformat()}
    return result


@app.get("/racks/status")
def racks_status():
    """Status terakhir tiap rak. Rak yang lama tidak mengirim data ditandai OFFLINE."""
    now = datetime.now()
    out = []
    for rack_id in config.RACKS:
        info = latest.get(rack_id)
        if info is None:
            out.append({"rack_id": rack_id, "status": "BELUM ADA DATA"})
            continue
        silent_min = (now - datetime.fromisoformat(info["received_at"])).total_seconds() / 60
        if silent_min > config.SENSOR_OFFLINE_MINUTES:
            info = {**info, "status": "OFFLINE",
                    "reasons": [f"Tidak ada data selama {silent_min:.0f} menit"]}
        out.append(info)
    return out
