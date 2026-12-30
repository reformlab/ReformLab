"""(b) Four heating systems, houses heated with gas: what barriers and the choice of the model change."""
import copy, sys
from pathlib import Path
import numpy as np
sys.path[:0] = [str(Path(__file__).parent)]
from homes import *
from decide import calibrate, probabilities, leaves
r = homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house")); w = r["_weight"]
print("rows", len(w), "homes, millions", round(w.sum() / 1e6, 2), {c: round(100 * w[r["aid_class"] == c].sum() / w.sum(), 1) for c in CLASSES})
base = PRICES[2023]; T = {**base, "gas": base["gas"] + tax(100 - 44.6)}
print("tax adds EUR/MWh", round(T["gas"] - base["gas"], 2), "; gas bill a year now", round(np.average(r["gas"], weights=w) * base["gas"]), "tax adds a year", round(np.average(r["gas"], weights=w) * (T["gas"] - base["gas"])))
def more_aid(d, euros=3000):
    d = copy.deepcopy(d)
    for o in d["options"]:
        if o["name"] == "heat pump": o["aid"]["amount"]["values"] = {k: v + euros for k, v in o["aid"]["amount"]["values"].items()}; o["aid"]["at_most_share"] = 1
    return d
def mean(p, at=slice(None)): return 100 * np.average(p[at], axis=0, weights=w[at])
def report(label, d, rows=r, calibrated=False):
    ready = d if calibrated else calibrate(d, rows, base)
    p0, pt, ps = probabilities(ready, rows, base), probabilities(ready, rows, T), probabilities(more_aid(ready), rows, base)
    m0 = mean(p0); kinds = [[0, 1, 2, 3], [0, 1, 1, 1]][m0.size == 2]
    co2 = lambda p: 1000 * np.average((r["gas"] * KG / M3 * 1000 / 1000)[:, None] * p * np.array([.84 / 1.06, 0, 0, 0])[:m0.size], axis=0, weights=w).sum()
    print(f"{label:58s} today {np.round(m0, 1)}  T {np.round(mean(pt) - m0, 2)}  S {np.round(mean(ps) - m0, 2)}  gas CO2, t a year per 1000 choices: T {co2(pt)-co2(p0):.0f} S {co2(ps)-co2(p0):.0f}")
    return ready, p0, pt, ps
d = heating(2023)
print("\n# shares in %, changes in points: gas, heat pump, wood, electric")
plain, p0, pt, ps = report("four options, no barrier told apart", d)
for low, name in ((-.04, "sensitivity -0.04"), (-.18, "sensitivity -0.18")): report("  " + name, {**d, "sensitivity": low})
flat = {**d, "interest": .032}; report("  bills discounted at 3.2 % for all", flat)
print("\n# barrier as an ASSUMPTION on today: constants are read again, today does not move")
on = {}
for name, b in (("tenant", [TENANT]), ("aid not known, 54 %", [UNKNOWN]), ("aid not known, 19 %", [{**UNKNOWN, "share": .19}]), ("no credit above 10 % of income", [LOAN]), ("no credit above 5 % of income", [{**LOAN, "then": {**LOAN["then"], "loan_limit": .05}}]), ("the three", [TENANT, UNKNOWN, LOAN])):
    on[name] = report(name, {**d, "barriers": b})
print("\n# barrier REMOVED BY A POLICY: constants stay, today moves (points)")
for name in ("tenant", "aid not known, 54 %", "no credit above 10 % of income", "no credit above 5 % of income"):
    ready, q0, *_ = on[name]; q = probabilities({**ready, "barriers": []}, r, base); print(f"{name:58s} {np.round(mean(q) - mean(q0), 2)}")
print("\n# the model")
two = copy.deepcopy(d); s = d["options"]; rest = np.array([o["share"] for o in s[1:]])
mix = lambda k: float(sum(o.get(k, 0) * x for o, x in zip(s[1:], rest)) / rest.sum())
two["options"] = [s[0], {"name": "leaves gas", "price": mix("price"), "energy": {"gas": {"is": 0}}}]
report("two options (tax only: the aid has no option to go to)", two)
def nested(l, sensitivity=-.0964):
    n = copy.deepcopy(d); n["sensitivity"] = sensitivity
    n["options"] = [n["options"][0], {"name": "leaves gas", "closeness": l}] + [{**o, "only_if": {"choice": "leaves gas"}} for o in n["options"][1:]]
    return n
report("nested, closeness 1: must equal the four options", nested(1.0))
report("nested, closeness 0.5, same sensitivity", nested(.5))
one = lambda dd: (lambda x: mean(x[3])[1] - mean(x[1])[1])(report("   (search)", dd))
target, lo, hi = mean(ps)[1] - mean(p0)[1], -.0964, -.02
import io, contextlib
for _ in range(30):
    mid = (lo + hi) / 2
    with contextlib.redirect_stdout(io.StringIO()): got = one(nested(.5, mid))
    lo, hi = (mid, hi) if got > target else (lo, mid)
report(f"nested, 0.5, same reaction of heat pumps to S ({mid:.4f})", nested(.5, mid))
report("cheapest option for all", {**d, "model": "cheapest", "constants": {}}, calibrated=True)
report("shares kept (no reaction)", {**d, "sensitivity": 0})
print("\n# by tenure, the tenant barrier on and off: change of gas kept with T, points")
for t in ("owner", "private tenant", "social tenant"):
    at = r["tenure"] == t; print(f"{t:16s} no barrier {(mean(pt, at) - mean(p0, at))[0]:.2f}  with {(mean(on['tenant'][2], at) - mean(on['tenant'][1], at))[0]:.2f}   heat pumps today: {mean(p0, at)[1]:.1f} / {mean(on['tenant'][1], at)[1]:.1f} %")
print("\n# by income class: heat pumps today, change with S (no barrier / aid not known 54 %)")
for c in CLASSES:
    at = r["aid_class"] == c; print(f"{c:14s} {mean(p0, at)[1]:.1f}  {(mean(ps, at)-mean(p0, at))[1]:.2f} / {(mean(on['aid not known, 54 %'][3], at)-mean(on['aid not known, 54 %'][1], at))[1]:.2f}")
print("\n# two households by hand (constants", np.round(plain["constants"]["all"], 6), ")")
for i in (0, int(np.argmax(r["tenure"] == "private tenant"))):
    print({k: (v[i].item() if hasattr(v[i], "item") else v[i]) for k, v in r.items() if k in ("income", "persons", "income_decile", "tenure", "aid_class", "gas")}, "P today", np.round(p0[i], 6), "P with T", np.round(pt[i], 6))
    g, rate, c = r["gas"][i], RATES["values"][str(r["income_decile"][i])], r["aid_class"][i]
    a = (1 - (1 + rate) ** -17) / rate; share = CAP["values"][c]
    net = [4792 - min(d["options"][0]["aid"]["amount"]["values"][c], 4792 * share), 14992 - min(d["options"][1]["aid"]["amount"]["values"][c], 14992 * share), 5988 - min(d["options"][2]["aid"]["amount"]["values"][c], 5988 * share), 2242]
    for price in (base, T):
        bill = [g * (.84 / 1.06 - 1) * price["gas"], g * (.28 * price["electricity"] - price["gas"]), g * (1.05 * price["wood"] - price["gas"]), g * (.84 * price["electricity"] - price["gas"])]
        e = np.exp([k - .0964 * (n + a * b) / 1000 for k, n, b in zip(plain["constants"]["all"], net, bill)]); print("   by hand", np.round(e / e.sum(), 6))
