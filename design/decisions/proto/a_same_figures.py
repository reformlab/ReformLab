"""(a) The two present choices written in the new format give the figures of today."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE), "/home/user/ReformLab/src"]
import pyarrow.parquet as pq
from decide import calibrate, run
from reformlab.investment.calibration import load_calibration
from reformlab.investment.purchases import equipment, GAS, PETROL, DIESEL, _TONNES_PER_UNIT as TONNES
FOLDER = Path("/home/user/ReformLab/data/populations/fr-deciles-2017")
c = load_calibration(FOLDER / "investment.json")
table = pq.read_table(FOLDER / "data.parquet") if (FOLDER / "data.parquet").exists() else __import__("pyarrow.csv", fromlist=["x"]).read_csv(FOLDER / "data.csv")
gas_per_household = np.asarray(table["energy_natural_gas"].to_numpy(), float)
by = lambda v: {"by": "tenth", "values": {str(i + 1): float(x) for i, x in enumerate(v)}}
source = {e["name"]: e["source"] + (" Assumption: " + e["assumption"] if "assumption" in e else "") for e in c.parameters}
owned, new, used = c.by_tenth("cars_2023"), c.by_tenth("new_cars_2022"), c.by_tenth("used_cars_2022")
litres = {k: by(c.by_tenth("km_per_car") / 100 * c.number(n)) for k, n in ((PETROL, "petrol_per_100_km"), (DIESEL, "diesel_per_100_km"))}
target, obs = c.number("new_electric_share_2035") / 100, c.by_year("new_electric_share")
last = max(obs)
path = {**obs, **{y: obs[last] + (target - obs[last]) * min(1, (y - last) / (2035 - last)) for y in range(last + 1, 2041)}}
def car(name, bought, electric, share_by_year, rate, sensitivity):
    return {"name": name, "group": "tenth", "rate": by(rate), "options": [
        {"name": "electric", "share": by(electric / bought), "share_by_year": share_by_year,
         "energy": {PETROL: {"is": 0}, DIESEL: {"is": 0}}, "sets": {"car": "electric"}},
        {"name": "petrol or diesel", "energy": {k: {"is": v} for k, v in litres.items()}, "sets": {"car": "other"}}],
        "sensitivity": sensitivity, "bill_weight": c.number("fuel_cost_weight"), "interest": c.number("car_interest_rate") / 100, "years": c.number("car_years")}
used_series = {"base": 2022, "values": {str(y): v for y, v in c.by_year("used_electric_share").items()}, "then_follows": {"car": "electric"}, "times": 1.0}
# Used cars are chosen first: rate among the cars that no new one replaces the same year
cars = [car("used car", used, c.by_tenth("used_electric_cars_2022"), used_series, used / (owned - new), 0),
        car("new car", new, c.by_tenth("new_electric_cars_2022"), {"base": 2022, "values": {str(y): v for y, v in path.items()}}, new / owned, by(c.by_tenth("car_sensitivity")))]
kept, replaced = c.number("gas_kept") / 100, c.number("gas_replaced") / 100
def heating(rate):
    return {"name": "gas boiler to replace", "who": {"heating": ["gas"]}, "rate": rate, "options": [
        {"name": "gas again", "share": kept, "sets": {"heating": "gas"}},
        {"name": "leaves gas", "energy": {GAS: {"is": 0}}, "sets": {"heating": "other"}}],
        "sensitivity": c.number("heating_sensitivity"), "interest": by(c.by_tenth("heating_interest_rate") / 100), "years": c.number("heating_years")}
def tenths(first, second, share, weight, energy):
    """Two rows for each tenth: one for each thing owned."""
    t = np.arange(1, 11).repeat(2)
    return {"_home": np.arange(10).repeat(2), "_weight": np.repeat(weight, 2).astype(float), "_chance": np.stack([share, 1 - share], 1).ravel(),
            "tenth": t, first: np.tile(np.array(second), 10), **{k: v.repeat(2) * np.tile([1.0, 0.0], 10) if k == GAS else np.zeros(20) for k, v in energy.items()}}
def share_of(rows, column, value):
    return np.bincount(rows["_home"], rows["_chance"] * (rows[column] == value), 10)
YEARS = range(2023, 2036); ADDED = 100 - 44.6
zero = {PETROL: 0.0, DIESEL: 0.0, GAS: 0.0}
taxed = {k: ADDED * TONNES[k] * (1 + c.number("vat") / 100) for k in zero}
fleet = tenths("car", ["electric", "other"], c.by_tenth("electric_cars_2023") / owned, owned, {PETROL: owned, DIESEL: owned})
homes = tenths("heating", ["gas", "other"], np.full(10, c.by_year("gas_homes")[2023]), np.ones(10), {GAS: gas_per_household / c.by_year("gas_homes")[2017]})
def follow(decisions, rows, column, value, tax):
    prices = {y: taxed if tax and y >= 2026 else zero for y in YEARS}
    ready = [calibrate(d, rows, zero) for d in decisions]
    out = {2023: share_of(rows, column, value)}
    for year, rows, _ in run(ready, rows, YEARS, prices):
        out[year + 1] = share_of(rows, column, value)
    return out
start = follow([{**cars[0], "options": cars[0]["options"]}, cars[1]], fleet, "car", "electric", False)
used_series["times"] = c.by_year("used_electric_share")[2025] / np.average(start[2025], weights=owned)
law_rates = {y: {k: np.full(10, ADDED) for k in zero} for y in range(2026, 2036)}
today, policy = equipment(c, 2035), equipment(c, 2035, law_rates, gas_per_household)
worst = lambda ours, theirs: max(np.abs(ours[y] / theirs[y] - 1).max() for y in YEARS)
e0, e1 = (follow(cars, fleet, "car", "electric", t) for t in (False, True))
print("electric cars, largest relative gap: law", worst(e0, {y: s.electric_cars for y, s in today.items()}), " tax", worst(e1, {y: s.electric_cars for y, s in policy.items()}))
print("electric cars in 2035, all households: law %.4f %%, 100 EUR/t %.4f %%" % tuple(100 * np.average(e[2035], weights=owned) for e in (e0, e1)))
published = {**c.by_year("gas_homes"), **{y: c.by_year("gas_homes")[2024] * (1 + c.number("gas_homes_change") / 100) ** (y - 2024) for y in range(2025, 2036)}}
for label, rate in (("rate converted, %.4f %%" % (100 * replaced / (1 + replaced * (1 - kept))), replaced / (1 + replaced * (1 - kept))), ("rate published, 4.07 %", replaced)):
    g0, g1 = (follow([heating(rate)], homes, "heating", "gas", t) for t in (False, True))
    ours = {y: published[y] * g1[y] / g0[y] for y in YEARS}  # what replacements do not explain is read on the stock observed
    effect, theirs = ours[2035] - published[2035], policy[2035].gas_homes - today[2035].gas_homes
    print(f"gas homes, {label}: largest relative gap {worst(ours, {y: s.gas_homes for y, s in policy.items()}):.2e}; effect in 2035 {100*effect.mean():.4f} points, today {100*theirs.mean():.4f}, ratio {effect.mean()/theirs.mean():.4f}")
def described(decision, names):
    return {**decision, "sources": {k: source[v] for k, v in names.items()}}
write = lambda n, d: (HERE.parent / "files" / n).write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
write("car.json", [described(cars[0], {"rate": "used_cars_2022", "share": "used_electric_cars_2022", "share_by_year": "used_electric_share"}), described(cars[1], {"rate": "new_cars_2022", "share": "new_electric_cars_2022", "share_by_year": "new_electric_share", "sensitivity": "car_sensitivity", "bill_weight": "fuel_cost_weight", "interest": "car_interest_rate", "years": "car_years", "energy": "petrol_per_100_km"})])
write("gas_boiler.json", described(heating(replaced), {"rate": "gas_replaced", "share": "gas_kept", "sensitivity": "heating_sensitivity", "interest": "heating_interest_rate", "years": "heating_years"}))
