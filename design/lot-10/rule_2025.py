"""Prototype, step 7: the rule of 2025 (tax household of the contract holder) on incomes brought to 2023."""
import sys; sys.path.insert(0, sys.argv[1])
from cheque import *
NOW = np.array([0, 5700, 6800, 7850, 11000.0])
BEFORE = np.array([92.7, 99.8, 103.5, 105.1, 106, 106.4, 107, 107.7, 106]), np.array([91.9, 99.5, 104.7, 107.3, 108.4, 108.6, 109.4, 110.9, 108])  # INSEE IP2063, before redistribution, 2019 and 2023
np.set_printoptions(linewidth=170, precision=1, suppress=True)
folder = sys.argv[3]; h = group(homes(sys.argv[2]), F); s = spread(h, folder)
growth = BEFORE[1] / BEFORE[0] * 117.47 / 104.23; print("growth of incomes by decile", np.round(growth, 3))
s = {**s, "edges": s["edges"] * np.interp(s["edges"], deciles(folder, "DEC")["all"], growth)}
def show(name, **k):
    r = summary(*run(h, s, bands=NOW, **k))
    print(f"{name:45s} {r['cheques']:6.0f} k {r['meur']:6.1f} MEUR  mean {r['mean']:.1f}  D1-D4 % {100 * (r['tenth'] / r['tenth_all'])[:4]}  units {r['units']}", flush=True)
show("rule of 2024 (home)", rule="home")
show("rule of 2025, income shared by earners", rule="contract")
for part in (.5, .7, 1.0): show(f"rule of 2025, part {part}", rule="contract", main_share=part)
for ratio in (.85, .95): show(f"rule of 2025, by earners, RFR {ratio}", rule="contract", ratio=ratio)
