"""(g) Same answer from groups of identical households, cost of merging, worth of a loan at zero interest."""
import copy, json, sys, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE)]
import decide
from homes import *
from decide import calibrate, probabilities, run
base = PRICES[2023]; T = {**base, "gas": base["gas"] + tax(55.4)}
r = homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house")); d = heating(2023); w = r["_weight"]
def effect(rows):
    t = time.time(); c = calibrate(d, rows, base); v = rows["_weight"]
    return 100 * np.average(probabilities(c, rows, T) - probabilities(c, rows, base), axis=0, weights=v), time.time() - t
key = np.unique(np.stack([np.unique(r[k], return_inverse=True)[1] for k in ("aid_class", "income_decile", "tenure", "gas")]), axis=1, return_index=True, return_inverse=True)
small = {k: v[key[1]] for k, v in r.items()}; small["_weight"] = np.bincount(key[2].ravel(), w); small["_home"] = np.arange(len(key[1]))
(a, ta), (b, tb) = effect(r), effect(small); print(f"rows {len(w)} -> {len(key[1])}: largest gap {np.abs(a-b).max():.1e} points, time {ta:.2f} -> {tb:.3f} s")
own = homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house") & (r["tenure"] == "owner")); own = {k: v[:300] for k, v in own.items()}; own["roof"] = np.full(300, "to do")
roof = calibrate(json.loads((HERE.parent / "files" / "roof.json").read_text(encoding="utf-8")), own, base); pump = calibrate(d, own, base); years = range(2024, 2027); prices = dict.fromkeys(years, base)
def pumps():
    *_, (_, rows, _) = run([roof, pump], own, years, prices); c = rows["_weight"] * rows["_chance"]; return 100 * c[rows["heating"] == "heat pump"].sum() / own["_weight"].sum(), len(c)
one = pumps(); decide.merge = lambda rows, columns: rows; full = pumps(); print("heat pumps after 3 years, %, rows: merged", one, "never merged", full)
f = lambda rate, years: (1 - (1 + rate) ** -years) / rate
print("loan at zero interest over 15 years, worth for 1,000 EUR borrowed, at 3.9 %:", round(1000 * (1 - f(.039, 15) / 15)), "; at 19 %:", round(1000 * (1 - f(.19, 15) / 15)))
