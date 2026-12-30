"""(c) Checks against figures that were not used: over time, tenants, income. Tolerances: journal, section 4."""
import json, sys
from pathlib import Path
import numpy as np
sys.path[:0] = [str(Path(__file__).parent)]
from homes import *
from decide import calibrate, probabilities
seen = json.load(open(Path(__file__).parent / "observed_tremi.json"))
def interval(p, n, z=1.96):
    m, h = (p + z*z/2/n) / (1 + z*z/n), z * np.sqrt(p*(1-p)/n + z*z/4/n/n) / (1 + z*z/n); return m - h, m + h
r = rules_2019(homes(lambda r: (r["heating"] == "gas") & (r["dwelling"] == "house"))); w = r["_weight"]
mean = lambda p, at=slice(None): np.average(p[at], axis=0, weights=w[at])
sub = lambda at: {k: v[at] for k, v in r.items()}
print("C1 over time: constants of 2019, then prices, aids and energy of 2022-2023")
a, b = calibrate(heating(2019), r, PRICES[2019]), heating(2023); b["constants"] = a["constants"]
got, true = mean(probabilities(b, r, PRICES[2023])), np.array(SHARES[2023]) / sum(SHARES[2023])
start = np.array(SHARES[2019]) / sum(SHARES[2019])
print("  2019", np.round(100*start, 1), " predicted", np.round(100*got, 1), " observed", np.round(100*true, 1), " passed", bool(abs(got[0]-true[0]) < .04 and abs(got[1]-true[1]) < .04))
lo = lambda p: np.log(p[1] / p[0]); print("  log-odds heat pump / gas: observed move %.2f, explained %.2f (%.0f %%)" % (lo(true)-lo(start), lo(got)-lo(start), 100*(lo(got)-lo(start))/(lo(true)-lo(start))))
print("C2 tenants: constants of owners who live there")
owner, rent = r["tenure"] == "owner", np.isin(r["tenure"], ["private tenant", "social tenant"])
for period in ("2019", "2017-2019"):
    o, t = seen[period + " owner"], seen[period + " tenant"]
    d = calibrate(heating(2019, o["share"]), sub(owner), PRICES[2019])
    with_, without = (np.average(probabilities({**d, "barriers": x}, sub(rent), PRICES[2019]), axis=0, weights=w[rent]) for x in ([TENANT], []))
    i = interval(t["share"][1], t["n_eff"])
    ok = i[0] <= with_[1] <= i[1] and abs(with_[1]-t["share"][1]) < abs(without[1]-t["share"][1])
    print(f"  {period}: owners {np.round(100*np.array(o['share']),1)} n={o['n']}; tenants observed {np.round(100*np.array(t['share']),1)} n={t['n']} (effective {t['n_eff']}), heat pump 95 % {np.round(100*np.array(i),1)}; predicted with the barrier {np.round(100*with_,1)}, without {np.round(100*without,1)}; {'passed' if ok else 'not passed'}{' - fewer than 30 answers: not conclusive' if t['n']<30 else ''}")
print("C3 income: one constant for all owners")
for period in ("2019", "2017-2019"):
    d = calibrate(heating(2019, seen[period + " owner"]["share"]), sub(owner), PRICES[2019]); p, inc = probabilities(d, sub(owner), PRICES[2019]), r["income"][owner]
    out = []
    for name, m in (("1 <18k", inc < 18000), ("2 18-38k", (inc >= 18000) & (inc < 38000)), ("3 >38k", inc >= 38000)):
        t = seen[f"{period} owner {name}"]; x = np.average(p[m], axis=0, weights=w[owner][m]); i = interval(t["share"][1], t["n_eff"])
        out.append((x[1], t["share"][1])); print(f"  {period} {name:9s} n={t['n']:4d} observed {np.round(100*np.array(t['share']),1)} (heat pump 95 % {np.round(100*np.array(i),1)}) predicted {np.round(100*x,1)}")
    ours, theirs = map(list, zip(*out)); print("   passed", all(abs(a-b) < .03 for a, b in out) and np.argsort(ours).tolist() == np.argsort(theirs).tolist())
