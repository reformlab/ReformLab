"""(f) Two works done together: one list with a line for both, against two separate choices."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE)]
from homes import *
from decide import calibrate, probabilities, leaves, values, run, pick
base = PRICES[2023]; r = homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house") & (r["tenure"] == "owner"))
r = {k: v[:4000] for k, v in r.items()}; r["roof"] = np.full(4000, "to do"); w = r["_weight"]
roof = json.loads((HERE.parent / "files" / "roof.json").read_text(encoding="utf-8")); pump = heating(2023)["options"][1]
one = {k: v for k, v in roof.items() if k != "sources"} | {"interest": 0.05, "years": 20}
A, B = one["options"][1] | {"share": .05}, pump | {"share": .008}
joined = one | {"options": [one["options"][0], A, B, {"name": "both", "together": [A["name"], B["name"]]}]}
c = calibrate(joined, r, base); p = probabilities(c, r, base); print("shares %", np.round(100 * np.average(p, axis=0, weights=w), 4), "constants", np.round(c["constants"]["all"], 4))
flat = lambda o: o | {"energy": {}}  # without bills: nothing links the two works any more
free = calibrate(joined | {"options": [one["options"][0], flat(A), flat(B), joined["options"][3]]}, r, base); q = probabilities(free, r, base)
k = free["constants"]["all"]; s = -.0964 / 1000; pa = 1 / (1 + np.exp(-(k[1] + s * 3765))); net = 14992 - np.minimum([B["aid"]["amount"]["values"][x] for x in r["aid_class"]], 14992 * np.array([CAP["values"][x] for x in r["aid_class"]])); pb = 1 / (1 + np.exp(-(k[2] + s * net)))
print("no link between bills: gap with two separate logits", np.abs(q[:, 1] + q[:, 3] - pa).max(), np.abs(q[:, 2] + q[:, 3] - pb).max(), np.abs(q[:, 3] - pa * pb).max())
v = values(c, r, base); print("bills link them: value of both minus the sum of the two, home 0:", v[0, 3] - v[0, 1] - v[0, 2], "= sensitivity x what is not saved twice, EUR", round((v[0, 3] - v[0, 1] - v[0, 2]) / s))
g = r["gas"][0]; a = (1 - 1.05 ** -20) / .05; print("  by hand:", round(a * (-(1 - .9284) * g * .28 * base["electricity"] + (1 - .9284) * g * base["gas"])))
