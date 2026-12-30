"""Prototype, step 3: the cheque of 2021 on homes with a spread of incomes, against the published figures."""
import sys; sys.path.insert(0, sys.argv[1])
import numpy as np, json
from incomes import *
BANDS = np.array([0, 5600, 6700, 7700, 10800.0])
AMOUNT = np.array([[194, 146, 98, 48], [240, 176, 113, 63], [277, 202, 126, 76.0]])  # decree, checked in OpenFisca and DREES
def fiscal_units(n): return np.where(n == 1, 1, 1.5 + 0.3 * (n - 2))
def unit_class(n): return np.where(n == 1, 0, np.where(fiscal_units(n) < 2, 1, 2))

def spread(homes_, folder, families=("type", "age", "tenure", "size"), by_person=True):
    """Kinds of home (type, age, tenure, size) with their cells of declared income and the disposable income there."""
    size5 = homes_["persons"].clip(max=5)
    code = homes_["type"] * 1000 + homes_["age"] * 100 + homes_["tenure"] * 10 + size5
    kinds, row = np.unique(code, return_inverse=True)
    n = np.bincount(row, homes_["homes"]); per = np.bincount(row, homes_["homes"] * homes_["persons"]) / n
    keys = {"type": kinds // 1000, "age": kinds // 100 % 10, "tenure": kinds // 10 % 10, "size": kinds % 10}
    w = per if by_person else np.ones(len(n))
    a, b = deciles(folder, "DEC"), deciles(folder, "DISP"); edges = edges_of(a, b)
    dec, e1 = rake(keys, n, w, a, families, edges); dis, e2 = rake(keys, n, w, b, families, edges)
    return dict(row=row, dec=dec / n[:, None], disp=disposable_of(dec, dis, edges), fit=(e1, e2), edges=edges)

def shares_below(limit, edges):  # share of each cell under a limit
    return np.clip((limit[..., None] - edges[:-1]) / np.diff(edges), 0, 1)

def run(h, s, rule="home", ratio=0.9, bands=BANDS, main_share=None):
    """Homes with a cheque by kind, band, class of units and tenth."""
    n, u = h["persons"], h["units10"] / 10
    if rule == "home":
        fu, cl, part = fiscal_units(n), unit_class(n), 1.0
    else:  # tax household of the person of reference: its persons, and its part of the income
        nf = np.maximum(h["persons_f"], 1); fu, cl = fiscal_units(nf), unit_class(nf)
        e = np.maximum(h["earners"], 1); part = np.where(h["foyers"] <= 1, 1.0, np.where(h["earners"] == 0, 1 / np.maximum(h["foyers"], 1), h["earners_f"] / e))
        if main_share is not None: part = np.where(h["foyers"] <= 1, 1.0, main_share)
    # reference tax income per fiscal unit = ratio x declared income per unit x units x part / fiscal units
    k = ratio * u * part / fu
    lim = bands[None, :] / np.maximum(k, 1e-9)[:, None]
    under = np.stack([shares_below(lim[:, b], s["edges"]) for b in range(len(bands))], 1)  # rows, limits, cells
    inside = np.diff(under, axis=1); inside[:, 0] += under[:, 0]
    mass = s["dec"][s["row"]] * h["homes"][:, None]
    disp = s["disp"][s["row"]]
    return inside * mass[:, None, :], cl, mass, disp

def tenths(mass, disp):
    o = np.argsort(disp, axis=None); c = np.cumsum(mass.ravel()[o]); t = np.empty(mass.size, int)
    t[o] = np.minimum((c - mass.ravel()[o] / 2) / c[-1] * 10, 9).astype(int); return t.reshape(mass.shape)

def summary(x, cl, mass, disp, amount=AMOUNT):
    t = tenths(mass, disp); by_band = x.sum((0, 2)); by_cl = np.array([x[cl == k].sum() for k in range(3)])
    n = x.sum(); eur = (x * amount[cl][:, :, None]).sum()
    y = x.sum(1)
    return dict(homes=mass.sum() / 1e3, cheques=n / 1e3, meur=eur / 1e6, mean=eur / n, band=100 * by_band / n, units=100 * by_cl / n,
                cell=np.array([x[cl == k].sum((0, 2)) for k in range(3)]).T / 1e3,
                tenth=np.array([y[t == k].sum() for k in range(10)]) / 1e3, tenth_all=np.array([mass[t == k].sum() for k in range(10)]) / 1e3,
                eur_tenth=np.array([((x * amount[cl][:, :, None]).sum(1))[t == k].sum() for k in range(10)]) / 1e6)
def group(h, fields):
    m = np.column_stack([h[f] for f in fields]); u, i = np.unique(m, axis=0, return_inverse=True)
    return {**{f: u[:, k] for k, f in enumerate(fields)}, "homes": np.bincount(i.ravel(), h["homes"])}
F = ("type", "age", "tenure", "persons", "units10", "foyers", "persons_f", "earners", "earners_f", "ref_age")
if __name__ == "__main__":
    np.set_printoptions(linewidth=170, precision=1, suppress=True)
    folder = sys.argv[3]; h = group(homes(sys.argv[2]), F); s = spread(h, folder)
    print("lines", len(h["homes"]), "kinds", len(s["dec"]), "worst gap to a decile (share)", s["fit"])
    r = summary(*run(h, s))
    for k, v in r.items(): print(k, np.asarray(v))
    print("share covered by tenth, %", 100 * r["tenth"] / r["tenth_all"])
    print("share of homes, %", 100 * r["cheques"] / r["homes"])
