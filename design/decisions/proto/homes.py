"""Households of hh2019b as rows of the prototype, and the heating decision of section (b), as a dictionary."""
import sys
from pathlib import Path
import numpy as np, pyarrow.parquet as pq
HERE = Path(__file__).parent; sys.path[:0] = [str(HERE)]
DATA = sys.argv[-1]  # data.parquet of fr-households-2019, built by examples/populations
M3, KG = 10.2, 2.086  # kWh PCI and kgCO2 per m3 of gas (KG: emission_factors.py; M3: approximate, see the journal)
UP = {"out": np.array([[15262, 22320, 26844, 31359, 35894], [19565, 28614, 34411, 40201, 46015], [29148, 42848, 51592, 60336, 69081]]), "more_out": [4526, 5797, 8744],
      "idf": np.array([[21123, 31003, 37232, 43472, 49736], [25714, 37739, 45326, 52925, 60546], [38184, 56130, 67585, 79041, 90496]]), "more_idf": [6253, 7613, 11455]}
CLASSES = np.array(["very modest", "modest", "intermediate", "higher"])
def homes(where=None):
    t = pq.read_table(DATA); col = lambda n: np.array(t[n].to_pylist()) if t[n].type in ("string",) or str(t[n].type).startswith(("string", "dict", "large")) else t[n].to_numpy()
    r = {k: col(k) for k in ("income", "persons", "income_decile", "tenure", "dwelling", "heating", "surface_band", "department")}
    r["income"] = r["income"].astype(float)
    r |= {"gas": col("energy_natural_gas") * M3 / 1000, "electricity": np.zeros(t.num_rows), "wood": np.zeros(t.num_rows)}  # MWh a year; electricity: only what the choice adds
    r |= {"_weight": col("household_weight").astype(float), "_chance": np.ones(t.num_rows)}
    n, paris = np.clip(r["persons"].astype(int), 1, None), np.isin(r["department"], ["75", "77", "78", "91", "92", "93", "94", "95"])
    rank = np.zeros(t.num_rows, int)
    for k in range(3):
        top = [UP[z][k][np.minimum(n, 5) - 1] + UP["more_" + z][k] * np.maximum(n - 5, 0) for z in ("out", "idf")]
        rank += r["income"] > np.where(paris, top[1], top[0])
    r["aid_class"] = CLASSES[rank]
    if where is not None: r = {k: v[where(r)] for k, v in r.items()}
    return {**r, "_home": np.arange(len(r["income"]))}
def by_class(*v): return {"by": "aid_class", "values": dict(zip(CLASSES.tolist(), v))}
RATES = {"by": "income_decile", "values": {str(i + 1): x for i, x in enumerate([.19, .19, .103, .103, .052, .052, .052, .052, .032, .032])}}
CASH = {"by": "income_decile", "values": {str(i + 1): x for i, x in enumerate([0, 0, 5000, 5000] + [10000] * 6)}}
def tax(euros): return euros * KG / M3 * 1.2  # EUR per MWh of gas, VAT included
PRICES = {2019: {"gas": 91.086, "electricity": 177.89, "wood": 72}, 2023: {"gas": 127.62, "electricity": 236.45, "wood": 113}}
SHARES = {2019: (81.5, 7.3, 5.9, 2.2), 2023: (18.8, 4.8, 1.6, .5)}  # Tremi 2020 and Trelo 2023, houses heated with gas
COSTS = {2019: (4863, 14315, 5350, 2000), 2023: (4792, 14992, 5988, 2242)}
CAP = by_class(.9, .75, .6, .4)
def cite(limit): return {"by": "persons_2", "values": {"1": .3 * min(limit, 8000), "2": .3 * min(limit, 16000)}}
def heating(year, shares=None):
    s = np.array(shares or SHARES[year]); s = s / s.sum()
    aids = ({"gas again": {"amount": by_class(1400, 1000, 200, 204), "at_most_share": CAP}, "heat pump": {"amount": by_class(9360, 8360, 5730, 2730), "at_most_share": CAP},
             "wood": {"amount": by_class(3870, 3370, 2050, 550), "at_most_share": CAP}} if year == 2023 else
            {"gas again": {"column": "aid19_gas"}, "heat pump": {"column": "aid19_pump"}, "wood": .3 * 5350})
    p = COSTS[year]
    return {"name": "heating system to replace", "who": {"heating": ["gas"], "dwelling": ["house"]}, "rate": 0.0407, "options": [
        {"name": "gas again", "price": p[0], "aid": aids["gas again"], "share": s[0], "energy": {"gas": {"times": .84 / 1.06}}, "sets": {"heating": "gas"}},
        {"name": "heat pump", "price": p[1], "aid": aids["heat pump"], "share": s[1], "energy": {"electricity": {"plus": .84 / 3, "of": "gas"}, "gas": {"is": 0}}, "sets": {"heating": "heat pump"}},
        {"name": "wood", "price": p[2], "aid": aids["wood"], "share": s[2], "energy": {"wood": {"plus": .84 / .8, "of": "gas"}, "gas": {"is": 0}}, "sets": {"heating": "wood"}},
        {"name": "electric", "price": p[3], "share": s[3], "energy": {"electricity": {"plus": .84, "of": "gas"}, "gas": {"is": 0}}, "sets": {"heating": "electric"}}],
        "sensitivity": -0.0964, "interest": RATES, "years": 17}
def rules_2019(r):
    couple, modest = np.minimum(r["persons"], 2), np.isin(r["aid_class"], ["very modest", "modest"])
    r["aid19_pump"] = .3 * np.minimum(14315, np.where(couple == 1, 8000, 16000)) + np.where(modest, 4000, 2500)
    r["aid19_gas"] = .3 * 3350 + np.where(modest, 1200, 600)
    return r
TENANT = {"name": "tenant: who chooses does not pay the bills", "who": {"tenure": ["private tenant", "social tenant"]}, "share": 1, "then": {"bills": 0}}
UNKNOWN = {"name": "aid not known", "share": .54, "then": {"aid": 0}}
LOAN = {"name": "no credit", "then": {"loan_limit": .10, "cash": CASH, "loan_rate": .039, "loan_years": 15}}
