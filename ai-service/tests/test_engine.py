import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("AI_TOKEN", "test-token")

import pytest
from fastapi.testclient import TestClient

from init_ai.engine import Engine
from init_ai.physics import RackSim
from init_ai.profiles import SIM_PROFILES

T0 = 1_797_500_000.0
NODE = "INIT-NODE-03"
OK = {"temp_inlet_c": 23.0, "temp_outlet_c": 33.0, "humidity_inlet_rh": 48.0, "dew_point_c": 11.4,
      "thermal_roc_c_min": 0.0, "ac_voltage_rms": 221.0, "ac_current_rms": 2.26, "active_power_w": 460.0,
      "power_factor": 0.92, "voltage_roc_v_s": 0.0, "sensor_status": "OK"}
DARK = {**OK, "ac_voltage_rms": None, "ac_current_rms": None, "active_power_w": None, "power_factor": None,
        "voltage_roc_v_s": None, "sensor_status": "NO_RESPONSE"}


def labels(res):
    return {f["label"] for f in res["findings"]}


def play(scenario, steps=100, node=NODE, seed=1, warm=100, **params):
    prof = SIM_PROFILES[node]
    sim, eng, seen = RackSim(prof["base_power_w"], prof["inlet_base"], seed=seed), Engine(), set()
    for i in range(warm + steps):
        if i == warm:
            sim.set(scenario, **params)
        res = eng.evaluate(node, sim.step(T0 + 3 * i), T0 + 3 * i)
        if i >= warm:
            seen |= labels(res)
    return seen


def test_normal_is_quiet():
    assert play("normal", steps=400) == set()


@pytest.mark.parametrize("scenario,label", [
    ("blackout", "POWER_BLACKOUT_PRE_UPS"), ("sag", "VOLTAGE_SAG"), ("overvoltage", "OVERVOLTAGE"),
    ("overheat", "THERMAL_ANOMALY_RISK"), ("airflow", "AIRFLOW_RESTRICTION"),
    ("server_down", "NON_POWER_SERVER_DOWN"), ("load_spike", "LOAD_SPIKE"), ("sensor_stuck", "SENSOR_STUCK"),
])
def test_scenarios(scenario, label):
    assert label in play(scenario)


def test_local_and_global_blackout():
    eng = Engine()
    up = [{"node_id": n, "ts": T0, "blackout": False} for n in "abc"]
    down = [{**c, "blackout": True} for c in up]
    assert labels(eng.evaluate("x", DARK, T0, context=up)) == {"LOCAL_DEPT_BLACKOUT"}
    assert labels(eng.evaluate("x", DARK, T0, context=down)) == {"GLOBAL_POWER_OUTAGE"}
    assert labels(eng.evaluate("x", DARK, T0, context=down[:1] + up[1:])) == {"LOCAL_DEPT_BLACKOUT"}


def test_old_context_is_ignored():
    stale = [{"node_id": "a", "ts": T0 - 60, "blackout": False}]
    assert labels(Engine().evaluate("x", DARK, T0, context=stale)) == {"POWER_BLACKOUT_PRE_UPS"}


def test_missing_pzem_is_not_a_blackout():
    res = Engine().evaluate("x", {**DARK, "sensor_status": "NOT_DETECTED"}, T0)
    assert labels(res) == {"SENSOR_FAULT"}


def test_limits_per_node():
    hot = {**OK, "temp_inlet_c": 29.0}
    assert "THERMAL_ANOMALY_RISK" in labels(Engine().evaluate("x", hot, T0))
    assert Engine().evaluate("x", hot, T0, limits={"temp_limit_c": 35})["status"] == "NORMAL"


def test_humidity_limits_per_node():
    damp = {**OK, "humidity_inlet_rh": 85.0, "dew_point_c": 11.4}
    assert "HUMIDITY_HIGH" in labels(Engine().evaluate("x", damp, T0))
    assert Engine().evaluate("x", damp, T0, limits={"humidity_max": 90})["status"] == "NORMAL"
    assert "HUMIDITY_LOW" in labels(Engine().evaluate("x", OK, T0, limits={"humidity_min": 50}))


def test_cooling_profile_changes_rate_limit():
    def run(rate_limit):
        eng = Engine()
        for i in range(6):
            res = eng.evaluate("x", {**OK, "thermal_roc_c_min": 1.0}, T0 + 3 * i, limits={"thermal_roc_warn": rate_limit})
        return labels(res)
    assert run(0.8) == {"THERMAL_ANOMALY_RISK"} and run(1.2) == set()


def test_slow_node_still_counts_in_correlation():
    ctx = [{"node_id": "a", "ts": T0 - 40, "blackout": True, "window_s": 60}]
    assert labels(Engine().evaluate("x", DARK, T0, context=ctx)) == {"GLOBAL_POWER_OUTAGE"}


def test_time_to_critical():
    res = Engine().evaluate("x", {**OK, "temp_inlet_c": 25.0, "thermal_roc_c_min": 0.5}, T0)
    assert res["time_to_critical_min"] == 4.0


def test_api_requires_token():
    from api import app
    client = TestClient(app)
    body = {"node_id": "x", "ts": T0, "reading": OK}
    assert client.post("/api/v1/ai/predict", json=body).status_code == 401
    good = client.post("/api/v1/ai/predict", json=body, headers={"X-Internal-Token": os.environ["AI_TOKEN"]})
    assert good.status_code == 200 and good.json()["status"] == "NORMAL"
