"""(e) Two decisions in a row over three years, one depending on the other. Expected effect, one draw, by hand."""
import copy, json, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE)]
from homes import *
from decide import calibrate, run, start
base = PRICES[2023]; YEARS = range(2024, 2027); prices = dict.fromkeys(YEARS, base)
r = homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house") & (r["tenure"] == "owner"))
roof = json.loads((HERE.parent / "files" / "roof.json").read_text(encoding="utf-8")); r = start(roof, r); w = r["_weight"]; roof = calibrate(roof, r, base)
pump = calibrate({**heating(2023), "group": "aid_class", "options": [{**o, "share": {"by": "aid_class", "values": dict.fromkeys(CLASSES.tolist(), float(o["share"]))}} for o in heating(2023)["options"]]}, r, base)
def change(d, name, **new):
    d = copy.deepcopy(d); next(o for o in d["options"] if o["name"] == name).update(new); return d
cases = {
    "law": [roof, pump],
    "heat pump only if the roof is done": [roof, change(pump, "heat pump", only_if={"roof": ["done"]})],
    "roof aid 2,000 EUR": [change(roof, "Isoler le toit", aid=2000), pump],
    "both": [change(roof, "Isoler le toit", aid=2000), change(pump, "heat pump", only_if={"roof": ["done"]})],
    "law, heating chosen before the roof": [pump, roof]}
total = w.sum()
def summary(rows):
    c = rows["_weight"] * rows["_chance"]
    return {"roof done": 100 * c[rows["roof"] == "done"].sum() / total, "gas": 100 * c[rows["heating"] == "gas"].sum() / total, "pump": 100 * c[rows["heating"] == "heat pump"].sum() / total, "MWh gas": (c * rows["gas"]).sum() / total}
ends = {}
for name, d in cases.items():
    t = time.time(); *_, (year, rows, chosen) = run(d, r, YEARS, prices); ends[name] = rows
    s = np.bincount(rows["_home"], rows["_chance"])
    print(f"{name:38s}", {k: round(v, 3) for k, v in summary(rows).items()}, f"rows {len(s)} -> {len(rows['_home'])}, chances add up to 1 within {np.abs(s - 1).max():.0e}, {time.time()-t:.1f} s")
print("\n# one draw for each household, seed 1, against the expected effect")
drawn = {}
for name in ("law", "heat pump only if the roof is done"):
    *_, (year, rows, _) = run(cases[name], r, YEARS, prices, seed=1); drawn[name] = rows; e = ends[name]
    for column, value in (("roof", "done"), ("heating", "heat pump")):
        p = np.bincount(e["_home"], e["_chance"] * (e[column] == value), len(w)); se = 100 * np.sqrt((w**2 * p * (1 - p)).sum()) / total
        got = 100 * w[rows[column] == value].sum() / total; print(f"  {name:36s} {value:10s} expected {100*(w@p)/total:.3f} drawn {got:.3f}, {(got-100*(w@p)/total)/se:+.1f} standard errors")
a, b = drawn["law"], drawn["heat pump only if the roof is done"]
print("  households whose heating differs between the two draws:", round(100 * w[a["heating"] != b["heating"]].sum() / total, 3), "% ; of which had no heat pump in the first:", int((w * ((a["heating"] != b["heating"]) & (a["heating"] != "heat pump"))).sum()))
print("\n# never count the same saving twice: gas not burnt in 2027, MWh a year per 1,000 homes")
only = lambda d: 1000 * ((w @ r["gas"]) / total - summary(list(run(d, r, YEARS, prices))[-1][1])["MWh gas"])
alone, both = [only([x]) for x in (roof, pump)], only([roof, pump]); print("  roof alone %.1f + heating alone %.1f = %.1f ; together %.1f" % (*alone, sum(alone), both))
print("\n# two households by hand, three years, heat pump only if the roof is done")
def by_hand(i):
    c, dec = r["aid_class"][i], r["income_decile"][i]; rho = RATES["values"][str(dec)]; g0 = r["gas"][i]
    k, kr = pump["constants"][c], roof["constants"]["all"]; A, AR = (1 - (1 + rho) ** -17) / rho, (1 - 1.05 ** -30) / .05
    cap = CAP["values"][c]; aid = [min(o["aid"]["amount"]["values"][c], cap * o["price"]) for o in pump["options"][:3]] + [0]
    price = [4792, 14992, 5988, 2242]; s = {("to do", "gas"): (1.0, g0)}
    for _ in YEARS:
        t = {}
        for (rf, h), (p, g) in s.items():  # g: gas burnt before the change of system, or what replaces it
            q = 0.0
            if rf == "to do":
                now = g * {"gas": 127.62, "heat pump": .28 * 236.45, "wood": 1.05 * 113, "electric": .84 * 236.45}[h] if h != "gas+" else 0
                e = np.exp(kr[1] - .0964 / 1000 * (3765 - AR * (1 - .9284) * now)); q = e / (1 + e)
            for f, pr, gg in ((rf, p * (1 - q), g), ("done", p * q, g * .9284)):
                if pr: old = t.get((f, h), (0, 0)); t[f, h] = (old[0] + pr, (old[0] * old[1] + pr * gg) / (old[0] + pr))
        s = {}
        def add(key, pr, gg):
            old = s.get(key, (0, 0)); s[key] = (old[0] + pr, (old[0] * old[1] + pr * gg) / (old[0] + pr))
        for (rf, h), (p, g) in t.items():
            if h != "gas": add((rf, h), p, g); continue
            bill = [g * (.84 / 1.06 - 1) * 127.62, g * (.28 * 236.45 - 127.62), g * (1.05 * 113 - 127.62), g * (.84 * 236.45 - 127.62)]
            e = np.exp([k[j] - .0964 / 1000 * (price[j] - aid[j] + A * bill[j]) for j in range(4)]); e[1] *= rf == "done"; e /= e.sum()
            add((rf, "gas"), p * (1 - .0407), g); add((rf, "gas"), p * .0407 * e[0], g * .84 / 1.06)
            for j, n in ((1, "heat pump"), (2, "wood"), (3, "electric")):
                if e[j]: add((rf, n), p * .0407 * e[j], g)
    return s
e = ends["heat pump only if the roof is done"]
for i in (0, int(np.argmax(r["aid_class"] == "very modest"))):
    mine, at = by_hand(i), np.flatnonzero(e["_home"] == i); print(f"  home {i}: {r['income'][i]:.0f} EUR a year, {r['aid_class'][i]}, {r['gas'][i]:.1f} MWh of gas")
    gaps = [abs(mine[(str(e['roof'][j]), str(e['heating'][j]))][0] - e["_chance"][j]) for j in at]
    print("   ", {f"{e['roof'][j]}, {e['heating'][j]}": round(float(e['_chance'][j]), 6) for j in at}, "largest gap with the hand %.0e" % max(gaps))
