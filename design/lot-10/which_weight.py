"""Do the deciles of Filosofi count homes or persons? Mix those by size with each weight: the overall deciles must come out.
This looks only at Filosofi and the census, not at the cheque."""
import sys; sys.path.insert(0, sys.argv[1])
import numpy as np
from incomes import *
h = homes(sys.argv[2]); 
for kind in ("DEC", "DISP"):
    d = deciles(sys.argv[3], kind)
    for fam in ("size", "type", "age", "tenure"):
        k = h["persons"].clip(max=5) if fam == "size" else h[fam]
        for name, w in (("homes", h["homes"]), ("persons", h["homes"] * h["persons"])):
            if fam == "tenure": ok = k <= 3
            else: ok = k > 0
            share = sum(w[ok & (k == g)].sum() * below(np.r_[0, d["all"], 1e9], d[(fam, g)]) for g in range(1, GROUPS[fam][1] + 1)) / w[ok].sum()
            print(kind, fam, name, np.round(100 * share[1:-1], 1))
