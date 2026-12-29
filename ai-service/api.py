"""
Layanan AI internal. Hanya dipanggil Laravel lewat 127.0.0.1 dengan token rahasia.

Jalankan:  uvicorn api:app --host 127.0.0.1 --port 8001      (token dibaca dari env AI_TOKEN)
Riwayat singkat tiap node disimpan di memori, jadi jalankan satu proses saja.
"""

import hmac
import os
import threading

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from init_ai import settings as S
from init_ai.engine import CATALOG, Engine
from init_ai.model import NodeModel, model_path, save, to_vector

TOKEN = os.environ.get("AI_TOKEN", "")
if not TOKEN:
    raise RuntimeError("Env AI_TOKEN belum diisi. Jalankan lewat start.ps1.")


def check_token(x_internal_token: str = Header("")):
    if not hmac.compare_digest(x_internal_token.encode(), TOKEN.encode()):
        raise HTTPException(401, "Token salah")


app = FastAPI(title="INIT AI Anomaly Service", version="1.0")
secured = [Depends(check_token)]
engine = Engine()
lock = threading.Lock()


class Context(BaseModel):
    node_id: str
    ts: float
    blackout: bool
    window_s: float | None = None


class PredictIn(BaseModel):
    node_id: str = Field(max_length=64)
    ts: float
    reading: dict[str, float | str | None]
    limits: dict[str, float | None] = {}
    context: list[Context] = []
    backfill: bool = False


class BatchItem(BaseModel):
    ts: float
    reading: dict[str, float | str | None]


class BatchIn(BaseModel):
    node_id: str = Field(max_length=64)
    limits: dict[str, float | None] = {}
    items: list[BatchItem] = Field(max_length=200)


class TrainIn(BaseModel):
    node_id: str = Field(max_length=64)
    rows: list[dict[str, float | str | None]] = Field(max_length=60_000)


@app.get("/health")
def health():
    trained = sorted(p.stem for p in S.MODEL_DIR.glob("*.joblib")) if S.MODEL_DIR.exists() else []
    return {"status": "ok", "trained_nodes": trained}


@app.post("/api/v1/ai/predict", dependencies=secured)
def predict(body: PredictIn):
    with lock:
        return engine.evaluate(body.node_id, body.reading, body.ts, body.limits,
                               [c.model_dump() for c in body.context], body.backfill)


@app.post("/api/v1/ai/predict/batch", dependencies=secured)
def predict_batch(body: BatchIn):
    """Data susulan dari MicroSD: dinilai tanpa mengubah riwayat live."""
    with lock:
        return [engine.evaluate(body.node_id, i.reading, i.ts, body.limits, backfill=True) for i in body.items]


@app.post("/api/v1/ai/train", dependencies=secured)
def train(body: TrainIn):
    try:
        model = NodeModel().fit([to_vector(r) for r in body.rows])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    with lock:
        save(body.node_id, model)
        engine.models[body.node_id] = model
        engine.hits[body.node_id].clear()
    return {"node_id": body.node_id, "rows": model.rows, "features": [f for f, ok in zip(S.FEATURES, model.usable) if ok],
            "normal_range": {f: model.normal_range(f) for f, ok in zip(S.FEATURES, model.usable) if ok}}


@app.delete("/api/v1/ai/models/{node_id}", dependencies=secured)
def forget(node_id: str):
    with lock:
        engine.models.pop(node_id, None)
        model_path(node_id).unlink(missing_ok=True)
    return {"deleted": node_id}


@app.get("/api/v1/ai/catalog", dependencies=secured)
def catalog():
    return {k: {"family": f, "root_cause": c, "recommendation": a} for k, (f, c, a) in CATALOG.items()}
