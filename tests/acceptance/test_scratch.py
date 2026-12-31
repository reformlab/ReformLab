import time
from tests.acceptance.test_transfer import *
from tests.acceptance.test_transfer import _policy, _run, _effects, _TYPES
def test_judge(api):
    from tests.acceptance import test_transfer
    t = time.time()
    p = _policy("L", amount={"value": 0.2, "times": {"column": "energy_transport_fuel", "plus": {"column": "energy_transport_diesel"}}}, paid_by="households")
    run = _run(api, _TYPES, p, decisions=["car"], start_year=2026, end_year=2045)
    print("run", time.time() - t); t = time.time()
    d = api.post("/api/indicators/sensitivity", json={"run_id": run}).json(); print("range", time.time() - t)
    d = d["data"]
    for y, v, r, s, b, m in zip(d["year"], d["variant"], d["revenue"], d["spending"], d["budget"], d["mean_effect"]):
        if y in (2026, 2035, 2045): print("ROW", y, v, r/1e9, s, b/1e9, m)
