"""Prototype, step 4: the right to a cheque joined to fr-households-2019, then a carbon tax and a higher cheque together."""
import sys; sys.path[:0] = [sys.argv[1], sys.argv[5]]
import time
from cheque import *
import pyarrow as pa
from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.carbon_tax.current_law import current_law
np.set_printoptions(linewidth=170, precision=1, suppress=True)
h = group(homes(sys.argv[2]), F); s = spread(h, sys.argv[3]); x, cl, mass, disp = run(h, s); t = tenths(mass, disp)
size5 = h["persons"].clip(max=5)
def table(use):  # share of homes with each band, by tenth and the columns of `use`
    code = np.zeros(len(size5), int)
    for c in use: code = code * 10 + {"persons": size5, "tenure": h["tenure"], "age": h["ref_age"]}[c]
    k = t * 1000 + code[:, None]; n = 10_000
    den = np.bincount(k.ravel(), mass.ravel(), n)
    return np.stack([np.bincount(k.ravel(), x[:, b].ravel(), n) for b in range(4)]) / np.where(den > 0, den, np.nan)
pop = pq.read_table(sys.argv[4]); g = lambda c: pop[c].to_numpy()
w, inc, dec = g("household_weight"), g("income"), g("income_decile") - 1
pn = g("persons").clip(max=5); ten = np.array([{"owner": 1, "social tenant": 2, "private tenant": 3, "free of charge": 4}[v] for v in pop["tenure"].to_pylist()])
age = np.array([{"under 40": 0, "40 to 64": 1, "65 or more": 2}[v] for v in pop["age_band"].to_pylist()]); klass = unit_class(pn)
def prob(use):
    code = np.zeros(len(pn), int)
    for c in use: code = code * 10 + {"persons": pn, "tenure": ten, "age": age}[c]
    return table(use)[:, dec * 1000 + code]
full = prob(("persons", "tenure", "age")); short = prob(("persons",)); print("homes whose key is not in the census table, k", w[np.isnan(full[0])].sum() / 1e3)
p = np.where(np.isnan(full), short, full); p0 = np.stack([np.bincount((t * 10 + cl[:, None]).ravel(), x[:, b].ravel(), 100) for b in range(4)]) / np.maximum(np.bincount((t * 10 + cl[:, None]).ravel(), mass.ravel(), 100), 1e-9)
p0 = p0[:, dec * 10 + klass]  # tenth and class of units only
direct = x.sum() / mass.sum() * w.sum()
def carbon(rate): 
    out, _ = simulate_household_carbon_tax(pop, current_law([2026], rate), 2026); return out["carbon_tax"].to_numpy()
extra = carbon(100.0) - carbon(44.6)
by = lambda v, ww=None: np.bincount(np.broadcast_to(dec, v.shape).ravel(), (v * (w if ww is None else ww)).ravel(), 10)
print("carbon tax in force, MEUR", (carbon(44.6) @ w) / 1e6, " extra for 100 EUR/t", (extra @ w) / 1e6)
amount = AMOUNT[klass].T  # 4 bands x rows
def show(name, P):
    none = 1 - P.sum(0); n = (P.sum(0) * w).sum(); cost = ((P * amount).sum(0) * w).sum()
    gain = (P * amount).sum(0)  # the doubling adds the same amount again
    lose = np.stack([P[b] * (extra > amount[b] + .01) for b in range(4)]).sum(0) + none * (extra > .01)
    print(f"{name}: homes with a cheque {n/1e3:.0f} k (direct, same number of homes {direct/1e3:.0f} k, gap {100*(n/direct-1):+.1f} %), cost of doubling {cost/1e6:.0f} MEUR")
    print("   % with a cheque ", 100 * by(P.sum(0)) / by(np.ones(len(w))))
    print("   extra tax EUR   ", by(extra) / by(np.ones(len(w)))); print("   extra cheque EUR", by(gain) / by(np.ones(len(w)))); print("   % losers, both  ", 100 * by(lose) / by(np.ones(len(w))))
    print(f"   losers, all: {100*(lose@w)/w.sum():.1f} %")
show("A full key", p); show("A tenth and units only", p0)
avg = by((p * amount).sum(0)) / by(np.ones(len(w))); print("same average cheque for all in a tenth (what a table of tenths can do): % losers", 100 * by((extra > avg[dec] + .01) * 1.0) / by(np.ones(len(w))))
print("tax alone: % losers", 100 * by((extra > .01) * 1.0) / by(np.ones(len(w))))
# B: one right per line, by systematic drawing on the weights inside each key
key = dec * 1000 + pn * 100 + ten * 10 + age; o = np.lexsort((extra, key)); rng = np.random.default_rng(2026)
u = np.empty(len(w)); kk = key[o]; start = np.r_[0, np.flatnonzero(np.diff(kk)) + 1, len(kk)]
u[o] = rng.random(len(w))  # one number per line, plain draw
c = np.cumsum(p, 0); b = (u[None] > c).sum(0); D = np.stack([(b == k) * 1.0 for k in range(4)])
show("B one draw per line", D)
n = int((p > 0).sum() + (p.sum(0) < 1).sum()); print("lines: A", n, " B", len(w))
