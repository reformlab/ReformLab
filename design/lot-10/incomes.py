"""Prototype, step 2: a spread of declared and disposable incomes for each kind of home, from Filosofi 2019 deciles."""
import numpy as np, pyarrow.parquet as pq
from statistics import NormalDist

STEP = 250
EDGES = np.r_[np.arange(0, 60_001, STEP), 70_000, 80_000, 100_000, 150_000, 300_000].astype(float)
SCORE = np.array([NormalDist().inv_cdf(k / 10) for k in range(1, 10)])
_cdf = np.vectorize(NormalDist().cdf)
GROUPS = {"type": ("TYM", 6), "age": ("AGE", 6), "tenure": ("T", 3), "size": ("TME", 5)}
CODE = {("tenure", 1): "TOL1", ("tenure", 2): "TLD2", ("tenure", 3): "TLD3"}

def deciles(folder, kind):
    h, l = open(f"{folder}/FILO2019_{kind}_METROPOLE.csv", encoding="utf-8-sig").read().split("\n")[:2]
    d = dict(zip(h.split(";"), l.strip().split(";")))
    get = lambda p: np.array([float(d[f"{p}{q}19"]) for q in ("D1", "D2", "D3", "D4", "Q2", "D6", "D7", "D8", "D9")])
    return {**{(g, k): get(CODE.get((g, k), f"{p}{k}")) for g, (p, n) in GROUPS.items() for k in range(1, n + 1)}, "all": get("")}

def below(amounts, nine):
    known, wanted = np.log(nine), np.log(np.maximum(amounts, 1))
    i = np.clip(np.searchsorted(known, wanted) - 1, 0, 7)
    out = _cdf(SCORE[i] + (wanted - known[i]) * np.diff(SCORE)[i] / np.diff(known)[i])
    out[0], out[-1] = 0, 1
    return out

def edges_of(*tables):
    """Limits of the cells: a grid of 250 EUR and every published decile."""
    return np.unique(np.r_[EDGES, *(nine for t in tables for nine in t.values())])

def rake(keys, homes, weight, targets, families, edges, rounds=300):
    """Homes by kind and cell of income: the row totals are those of the census, and a tenth of each group is between
    two of its deciles. The shape between two deciles is the one of all homes, and flat under the first decile.
    `weight`: 1 if the deciles count homes, or the number of persons if they count persons."""
    first = targets["all"][0]
    start = np.diff(np.where(edges < first, 0.1 * edges / first, below(edges, targets["all"])))
    w = (homes * weight)[:, None] * start[None, :]
    mid = (edges[1:] + edges[:-1]) / 2
    groups = [(keys[f] == k, np.searchsorted(targets[(f, k)], mid)) for f in families for k in range(1, GROUPS[f][1] + 1)]
    for _ in range(rounds):
        for r, part in groups:
            now = np.bincount(part, w[r].sum(0), 10)
            w[r] *= (now.sum() / 10 / now)[part]
        w *= ((homes * weight) / w.sum(1))[:, None]
    worst = max(np.abs(np.cumsum(np.bincount(part, w[r].sum(0), 10)) / w[r].sum() - np.arange(1, 11) / 10).max() for r, part in groups)
    return w / weight[:, None], worst

def disposable_of(dec, dis, edges):
    """Same rank inside a kind of home: the disposable income per unit at the middle of each cell of declared income."""
    n = dec.sum(1, keepdims=True); a = np.cumsum(dec, 1) / n; mid = a - dec / n / 2
    b = np.c_[np.zeros(len(dis)), np.cumsum(dis, 1) / dis.sum(1, keepdims=True)]
    return np.stack([np.interp(m, y + np.arange(len(y)) * 1e-12, edges) for m, y in zip(mid, b)])

def homes(path, students=False):
    t = pq.read_table(path); c = {k: t[k].to_numpy() for k in t.column_names}
    keep = (c["metro"] == 1) & (students | ((c["student"] == 0) & (c["foyers"] > 0)))
    return {k: v[keep] for k, v in c.items()}
