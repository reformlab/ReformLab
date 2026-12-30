"""Prototype, step 9: fr-types-2019, which can be published, split by reference tax income and class of units."""
import sys; sys.path[:0] = [sys.argv[1], sys.argv[5]]
from cheque import *
from reformlab.templates.carbon_tax import simulate_household_carbon_tax
from reformlab.templates.carbon_tax.current_law import current_law
np.set_printoptions(linewidth=170, precision=1, suppress=True)
h = group(homes(sys.argv[2]), F); s = spread(h, sys.argv[3]); x, cl, mass, disp = run(h, s); t = tenths(mass, disp); d = summary(x, cl, mass, disp)
limits = np.r_[np.unique(np.r_[np.arange(0, 20_001, 500), 5600, 6700, 7700, 10800, 5700, 6800, 7850, 11000]), 1e9]; C = len(limits) - 1
joint = np.zeros((10, 3, C))
for rows in np.array_split(np.arange(len(cl)), 200):  # by parts, to keep the memory small; homes by cell of reference tax income per unit
    fine, k, *_ = run({n: v[rows] for n, v in h.items()}, {**s, "row": s["row"][rows]}, bands=limits)
    for c in range(C): np.add.at(joint, (t[rows], np.broadcast_to(k[:, None], t[rows].shape), c), fine[:, c])
pop = pq.read_table(sys.argv[4]); w = pop["household_weight"].to_numpy(); q = pop["income_decile"].to_numpy().astype(int) - 1
share = joint / joint.sum((1, 2), keepdims=True); i, k, c = np.nonzero(share[q] > 1e-4); part = share[q][i, k, c]; part /= np.bincount(i, part)[i]
table = pop.take(i); W = w[i] * part; print("lines", len(i), " by tenth", np.bincount(q[i]))
mid = np.where(c == C - 1, 1e9, (limits[c] + limits[np.minimum(c + 1, C - 1)]) / 2)
band = np.searchsorted(BANDS[1:], mid, side="right"); value = np.where(band < 4, AMOUNT[k, np.minimum(band, 3)], 0)
print(f"cheques {W[band < 4].sum()/1e3:.0f} k = {W[band < 4].sum()/W.sum():.4f} of homes, direct {d['cheques']/d['homes']:.4f}; amount {(W @ value)/W.sum():.2f} EUR a home, direct {d['meur']/d['homes']*1e3:.2f}")
tax = lambda T, r: simulate_household_carbon_tax(T, current_law([2026], r), 2026)[0]["carbon_tax"].to_numpy()
extra = tax(table, 100.) - tax(table, 44.6); print("extra carbon tax, MEUR", (extra @ W) / 1e6, "before the split", ((tax(pop, 100.) - tax(pop, 44.6)) @ w) / 1e6)
print("% losers, tax and cheque doubled", 100 * np.bincount(q[i], W * (extra > value + .01)) / np.bincount(q[i], W))
import io, pyarrow.parquet as p2, pyarrow as pa
b = io.BytesIO(); p2.write_table(table.append_column("tax_income_per_unit", pa.array(mid)).append_column("unit_class", pa.array(k)), b); print("size, kB", len(b.getvalue()) // 1000)
