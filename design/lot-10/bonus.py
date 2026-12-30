"""Prototype, step 8: the present logit model without the purchase bonus of 2022, against IPP (June 2026, table 4.1)."""
import sys, json, numpy as np; sys.path.insert(0, sys.argv[1])
move_share = lambda share, change: share * np.exp(change) / (1 - share + share * np.exp(change))
v = {p["name"]: np.array(p["value"], float) for p in json.load(open(sys.argv[2]))["values"] if p["name"] in ("new_cars_2022", "new_electric_cars_2022", "car_sensitivity")}
new, electric = v["new_cars_2022"], v["new_electric_cars_2022"]; share = electric / new; bonus = 502e6 / 93_400
for name, s in {"IPP by tenth": v["car_sensitivity"], "low": -.0183, "same": -.0367, "high": -.0569}.items():
    gone = move_share(share, s * bonus / 1000 * np.ones(10)) * new - electric
    print(f"{name:14s} electric cars {gone.sum() / electric.sum():+.1%} (IPP -18.9 %)  by tenth %", np.round(100 * gone / electric, 1))
print("bonus", round(bonus), "EUR; electric cars in SDES", electric.sum(), "of", new.sum())
