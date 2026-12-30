"""Prototype, step 5: feasibility of benefits with OpenFisca on the same homes. December 2019, full take-up.
It needs cheque.py, incomes.py and census_homes.py, which the product code has replaced: see commit 7acd04a."""
import sys; sys.path.insert(0, sys.argv[1])
import time
from cheque import *
from openfisca_core.simulation_builder import SimulationBuilder
from openfisca_france import FranceTaxBenefitSystem
h = homes(sys.argv[2])
g = group({**h, "earners": h["earners"].clip(max=2)}, ("type", "age", "tenure", "persons", "units10", "earners"))
s = spread(g, sys.argv[3]); E = s["edges"]
grid = np.r_[np.arange(0, 40_001, 500), 60_000, 1e9]; cell = np.searchsorted(grid, (E[1:] + E[:-1]) / 2, side="right") - 1
C = len(grid) - 1; dens = np.stack([np.bincount(cell, r, C) for r in s["dec"]]); midv = np.stack([np.bincount(cell, r * np.minimum((E[1:] + E[:-1]) / 2, 60_000), C) for r in s["dec"]]) / np.maximum(dens, 1e-300)
ok = (g["type"] <= 5) & (g["persons"] <= 7); K = np.flatnonzero(ok); print("homes treated, k", g["homes"][ok].sum() / 1e3, "of", g["homes"].sum() / 1e3)
kk, cc = np.meshgrid(K, np.arange(C), indexing="ij"); kk, cc = kk.ravel(), cc.ravel()
w = g["homes"][kk] * dens[s["row"][kk], cc]; keep = w > 1; kk, cc, w = kk[keep], cc[keep], w[keep]
y = midv[s["row"][kk], cc] * g["units10"][kk] / 10; n = len(kk); print("families", n, "homes", w.sum() / 1e3)
adults = np.where(np.isin(g["type"][kk], (3, 4)), 2, 1); kids = g["persons"][kk] - adults
u = g["units10"][kk] - 10 - 5 * (adults - 1); teens = np.clip(np.round((u - 3 * kids) / 2), 0, kids).astype(int)
A = np.array([0, 26, 35, 45, 55, 67, 80])[g["age"][kk]]; old = g["age"][kk] >= 5
fam, role, age, inc = [], [], [], []
two = np.where((adults == 2) & (g["earners"][kk] == 2), .5, 1.0)
for i, (who, a, v) in enumerate(((np.arange(n), A, y * two), (np.flatnonzero(adults == 2), None, None))):
    fam.append(who); role.append(np.full(len(who), i)); age.append(A[who]); inc.append(y[who] * (two[who] if i == 0 else 1 - two[who]))
for j in range(1, 7):
    who = np.flatnonzero(kids >= j); fam.append(who); role.append(np.full(len(who), 2)); age.append(np.where(j <= teens[who], 16, 8)); inc.append(np.zeros(len(who)))
fam, role, age, inc = map(np.concatenate, (fam, role, age, inc)); o = np.lexsort((role, fam)); fam, role, age, inc = fam[o], role[o], age[o], inc[o]
t0 = time.time(); S = FranceTaxBenefitSystem(); b = SimulationBuilder(); b.create_entities(S); b.declare_person_entity("individu", range(len(fam)))
names = {"famille": ("demandeur", "conjoint", "enfant"), "foyer_fiscal": ("declarant_principal", "conjoint", "personne_a_charge"), "menage": ("personne_de_reference", "conjoint", "enfant")}
for e, r in names.items(): b.join_with_persons(b.declare_entity(e, np.arange(n)), fam, np.array(r)[role])
sim = b.build(S); isold = old[fam] & (role < 2)
sim.set_input("date_naissance", "ETERNITY", np.array([f"{2019 - a}-06-15" for a in age], "datetime64[D]"))
for yr in ("2017", "2018", "2019"):
    sim.set_input("salaire_imposable", yr, np.where(isold, 0, inc)); sim.set_input("retraite_imposable", yr, np.where(isold, inc, 0))
    sim.set_input("salaire_net", yr, np.where(isold, 0, .97 * inc)); sim.set_input("retraite_nette", yr, np.where(isold, .97 * inc, 0))
T = S.variables["statut_occupation_logement"].possible_values; ten = g["tenure"][kk]
for m in [f"{yr}-{i:02d}" for yr in (2018, 2019) for i in range(1, 13)]:
    sim.set_input("statut_occupation_logement", m, T.encode(np.array(["", "proprietaire", "locataire_hlm", "locataire_vide", "loge_gratuitement"])[ten]))
    sim.set_input("loyer", m, np.where(ten == 2, 350., np.where(ten == 3, 500., 0.))); sim.set_input("depcom", m, np.full(n, b"69123"))
off = {"rsa": ("RSA, foyers fin 2019, métropole", 1707.8), "ppa": ("prime d'activité, idem", 4357.2), "aide_logement": ("aides au logement, France fin 2020 moins 129", 6544.4), "af": ("AF, Md€ 2019", 12.7), "cf": ("CF, Md€", 2.3), "asf": ("ASF, Md€", 1.8), "ars": ("ARS, Md€", 2.0)}
for v, (label, ref) in off.items():
    x = sim.calculate(v, "2019-12") * 12 if v != "ars" else sim.calculate_add("ars", "2019") if str(S.variables[v].definition_period) == "month" else sim.calculate("ars", "2019")
    print(f"{v:14s} families {w[x > 0].sum()/1e3:7.0f} k   {(x @ w)/1e9:6.2f} Md€/an   |  {label} {ref}", round(time.time() - t0), "s", flush=True)
