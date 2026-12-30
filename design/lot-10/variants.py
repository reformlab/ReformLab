import sys; sys.path.insert(0, sys.argv[1])
from cheque import *
np.set_printoptions(linewidth=170, precision=1, suppress=True)
folder = sys.argv[3]; h = group(homes(sys.argv[2]), F); s = spread(h, folder)
def line(name, r): print(f"{name:46s} homes {r['homes']:8.0f}  cheques {r['cheques']:7.0f} k  {r['meur']:6.1f} MEUR  mean {r['mean']:6.1f}  D1-D3 % {100*r['tenth'][:3]/r['tenth_all'][:3]}  bands {r['band']}  units {r['units']}")
line("central", summary(*run(h, s)))
for q in (0.85, 0.95): line(f"RFR = {q} x declared", summary(*run(h, s, ratio=q)))
hs = group(homes(sys.argv[2], students=True), F); line("homes of students kept", summary(*run(hs, spread(hs, folder))))
line("deciles by type of home only", summary(*run(h, spread(h, folder, ("type",)))))
line("deciles count homes", summary(*run(h, spread(h, folder, by_person=False))))
# rank link: disposable income drawn with a correlation of 0.9 between the two ranks (normal scores), 21 points
from statistics import NormalDist
z = np.array([NormalDist().inv_cdf((i + .5) / 21) for i in range(21)]); cdf = np.vectorize(NormalDist().cdf); inv = np.vectorize(NormalDist().inv_cdf)
x, cl, mass, disp = run(h, s)
for rho in (0.95, 0.9):
    nk = len(s["dec"]); c = np.cumsum(s["dec"], 1); mid = (c - s["dec"] / 2) / c[:, -1:]
    up = inv(np.clip(mid, 1e-6, 1 - 1e-6)); y = x.sum(1)
    k_y = np.zeros((nk, y.shape[1])); np.add.at(k_y, s["row"], y); k_m = np.zeros_like(k_y); np.add.at(k_m, s["row"], mass)
    D = np.stack([np.stack([np.interp(rho * up[k] + (1 - rho**2) ** .5 * e, up[k], s["disp"][k]) for e in z]) for k in range(nk)])  # kinds, draws, cells
    M = np.repeat(k_m[:, None] / 21, 21, 1); Y = np.repeat(k_y[:, None] / 21, 21, 1); t = tenths(M, D)
    print(f"rank correlation {rho}: share covered by tenth %", np.array([100 * Y[t == j].sum() / M[t == j].sum() for j in range(10)]))
# rule of 2025, same incomes and same ceilings: tax household of the person of reference
for q in (None, 0.5, 0.7, 1.0): line(f"tax household of the contract, part {q or 'by earners'}", summary(*run(h, s, rule="tax household", main_share=q)))
one = {k: v[h["foyers"] <= 1] for k, v in h.items()}
print("homes with one tax household, k", one["homes"].sum() / 1e3, "several", h["homes"][h["foyers"] > 1].sum() / 1e3)
a = run(h, s)[0].sum((1, 2)); b = run(h, s, rule="tax household")[0].sum((1, 2)); m = h["foyers"] > 1
print("cheques in homes with several tax households: home rule", a[m].sum() / 1e3, "contract rule", b[m].sum() / 1e3)
