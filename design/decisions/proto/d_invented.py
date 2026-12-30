"""(d) A decision written by a user: solar panels, three options, one condition. No line of model code."""
import copy, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE)]
from homes import *
from decide import calibrate, probabilities, meets, pick, settle, start
solar = json.loads((HERE.parent / "files" / "solar.json").read_text(encoding="utf-8"))
base = PRICES[2023]; r = start(solar, homes()); w = r["_weight"]; ready = calibrate(solar, r, base); at = meets(solar["who"], r); q = pick(r, at); v = q["_weight"]
print("who can choose, millions", round(v.sum() / 1e6, 2), "; sensitivity per 1,000 EUR", round(ready["sensitivity"], 4), "; constants", np.round(ready["constants"]["all"], 5).tolist())
def aid(d, small, large):
    d = copy.deepcopy(d); d["options"][1]["aid"], d["options"][2]["aid"] = small, large; return d
p0, p1 = probabilities(ready, q, base), probabilities(aid(ready, 1000, 2000), q, base)
m = lambda p: np.average(p, axis=0, weights=v)
print("chance in a year, %: today", np.round(100 * m(p0), 3), "with the aid", np.round(100 * m(p1), 3))
n = lambda p: v @ p[:, 1:]; new, old = n(p1), n(p0); cost = 1000 * new[0] + 2000 * new[1]
print("installations a year: today", np.round(old).tolist(), "with the aid", np.round(new).tolist(), "; aid paid, M EUR", round(cost / 1e6), "; share paid to people who would buy anyway %.0f %%" % (100 * (1000 * old[0] + 2000 * old[1]) / cost))
big = np.isin(q["surface_band"], solar["options"][2]["only_if"]["surface_band"])
print("small homes can take 6 kWc:", p0[~big, 2].max(), "; 6 kWc in large homes %.3f %%" % (100 * np.average(p0[big, 2], weights=v[big])))
print("# nobody knows the share: between 0.1 % and 1 % for each")
for end in (0, .5, 1):
    u = copy.deepcopy(solar)
    for o in u["options"][1:]: o["share"] = {"between": [.001, .01]}
    c = calibrate(settle(u, end), r, base); a, b = probabilities(c, q, base), probabilities(aid(c, 1000, 2000), q, base)
    print(f"  {['low','middle','high'][int(end*2)]:7s} share {100*m(a)[1:].sum():.2f} %, added by the aid {(n(b)-n(a)).sum():.0f} installations, +{100*((n(b)).sum()/n(a).sum()-1):.1f} %")
print("# by hand")
for i in (int(np.argmax(~big)), int(np.argmax(big))):
    a = (1 - 1.05 ** -20) / .05; s, k = ready["sensitivity"] / 1000, ready["constants"]["all"]
    for label, a1, a2, p in (("today", 0, 0, p0), ("aid", 1000, 2000, p1)):
        e1 = np.exp(k[1] + s * (9000 - a1 + a * (-1.32 * 236.45 - 22))); e2 = np.exp(k[2] + s * (16000 - a2 + a * (-1.98 * 236.45 - 51))) if big[i] else 0
        hand = np.array([1, e1, e2]) / (1 + e1 + e2); print(f"  home {q['_home'][i]} {q['surface_band'][i]:16s} {label:5s} engine {np.round(p[i], 8)} hand {np.round(hand, 8)} gap {np.abs(hand - p[i]).max():.1e}")
