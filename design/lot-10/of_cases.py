"""One case by hand for each benefit of openfisca-france 175.0.18. The hand value is written before the call."""
import time
t0 = time.time()
from openfisca_core.simulation_builder import SimulationBuilder
from openfisca_france import FranceTaxBenefitSystem
S = FranceTaxBenefitSystem(); print("system", round(time.time() - t0, 1), "s")
months = [f"{y}-{m:02d}" for y in (2022, 2023, 2024) for m in range(1, 13)]
def P(d): return S.parameters(d)
def sim(persons, menage=None, famille=None, foyers=None, declarants=1, kids=()):
    names = list(persons); adults = [n for n in names if n not in kids]
    s = {"individus": persons,
         "familles": {"f": {"parents": adults[:2], "enfants": list(kids), **(famille or {})}},
         "foyers_fiscaux": {"ff": {"declarants": adults[:2], "personnes_a_charge": list(kids), **(foyers or {})}},
         "menages": {"m": {"personne_de_reference": [adults[0]], **({"conjoint": [adults[1]]} if len(adults) > 1 else {}), "enfants": list(kids), **(menage or {})}}}
    return SimulationBuilder().build_from_entities(S, s)
def show(name, hand, got): print(f"{name:34s} hand {hand:10.2f}  openfisca {got:10.2f}  {'OK' if abs(hand-got)<0.6 else 'DIFFERENT'}")
def born(age, y=2024): return {"ETERNITY": f"{y-age}-01-15"}

# cheque energie 2021: 3 persons, RFR of 2019 12,000 EUR, 1.8 fiscal units -> 6,667 per unit -> 5,600 to 6,700 -> 176 EUR
s = sim({"a": {"date_naissance": born(40, 2021)}, "b": {"date_naissance": born(40, 2021)}, "c": {"date_naissance": born(8, 2021)}},
        menage={"statut_occupation_logement": {"2021-01": "locataire_vide", "2021": "locataire_vide"}} , foyers={"rfr": {"2019": 12000}}, kids=("c",))
try: show("cheque_energie 2021", 176, s.calculate("cheque_energie", "2021")[0])
except Exception as e: print("cheque_energie", type(e), str(e)[:400])
# RSA, May 2024: single, tenant, nothing, no housing benefit -> flat amount of 1 April 2024: 635.71
s = sim({"a": {"date_naissance": born(40), "salaire_net": {m: 0 for m in months}, "nationalite": {"ETERNITY": "FR"} if S.variables["nationalite"].definition_period == "eternity" else {m: "FR" for m in months}}},
        menage={"statut_occupation_logement": {m: "locataire_vide" for m in months}, "loyer": {m: 400 for m in months}}, famille={"aide_logement": {m: 0 for m in months}})
try: show("rsa 2024-05 (no housing aid)", 635.71, s.calculate("rsa", "2024-05")[0])
except Exception as e: print("rsa", type(e), str(e)[:400])
# prime d'activite, May 2024: single, net wage 1,398.70 (SMIC). See by_hand below
p = P("2024-05-01"); a = p.prestations_sociales
ppa = a.solidarite_insertion.minima_sociaux.ppa
smic = p.marche_travail.salaire_minimum.smic.smic_b_horaire
print("PPA base", ppa.pa_m.montant_de_base, "pente", [getattr(ppa.pa_m, k) for k in dir(ppa.pa_m) if "pente" in k or "taux" in k], "bonif", ppa.pa_m.bonification.taux_bonification_max, ppa.pa_m.bonification.seuil_bonification, ppa.pa_m.bonification.seuil_max_bonification, "smic", smic)
# by hand: 622.63 + bonus (120 h of SMIC reached: maximum, 29.101 % of the base) + 61 % of 1,398.70 - 1,398.70 = 258.33 with those values
wage = 1398.70
bonus = round(ppa.pa_m.bonification.taux_bonification_max * ppa.pa_m.montant_de_base, 2)
hand = ppa.pa_m.montant_de_base + bonus + 0.61 * wage - wage
base = lambda extra=None: {"date_naissance": born(40), "salaire_net": {m: wage for m in months}, **(extra or {})}
s = sim({"a": base()}, menage={"statut_occupation_logement": {m: "locataire_vide" for m in months}, "loyer": {m: 400 for m in months}}, famille={"aide_logement": {m: 0 for m in months}})
try: show("ppa 2024-05, SMIC, single", hand, s.calculate("ppa", "2024-05")[0])
except Exception as e: print("ppa", type(e), str(e)[:400])
# family allowances, May 2024: two children of 5 and 8, low income: 32 % of BMAF 466.44 = 149.26 ; back to school August 2024: 89.72 % of BMAF, gross 418.49 ; ASF 42.2 %? of BMAF
kids = {"c": {"date_naissance": born(8)}, "d": {"date_naissance": born(5)}}
par = {"a": {"date_naissance": born(40)}, "b": {"date_naissance": born(38)}}
s = sim({**par, **kids}, foyers={"rfr": {str(y): 20000 for y in (2021, 2022, 2023)}}, menage={"statut_occupation_logement": {m: "locataire_vide" for m in months}}, kids=("c", "d"))
for v, per, hand in (("af", "2024-05", 0.32 * 466.44), ("af_nettes_crds", "2024-05", 0.32 * 466.44 * .995), ("ars", "2024", 0.8972 * 466.44)):
    try: show(v + " " + per, hand, s.calculate(v, per)[0])
    except Exception as e: print(v, type(e), str(e)[:300])
s = sim({"a": par["a"], **kids}, foyers={"rfr": {str(y): 20000 for y in (2021, 2022, 2023)}}, menage={"statut_occupation_logement": {m: "locataire_vide" for m in months}}, kids=("c", "d"))
try: print("asf param", [ (k, getattr(a.prestations_familiales.education_presence_parentale.asf, k)) for k in dir(a.prestations_familiales.education_presence_parentale.asf) if not k.startswith("_")][:6]); show("asf 2024-05, 2 children", 2 * 195.86, s.calculate("asf", "2024-05")[0])
except Exception as e: print("asf", type(e), str(e)[:300])
# housing benefit, May 2024: single, zone 2, rent 400, no income
al = a.aides_logement
s = sim({"a": {"date_naissance": born(40)}}, menage={"statut_occupation_logement": {m: "locataire_vide" for m in months}, "loyer": {m: 400 for m in months}, "depcom": {m: "69123" for m in months}})
for v in ("zone_apl","aide_logement_loyer_plafond","aide_logement_loyer_retenu","aide_logement_charges","aide_logement_R0","aide_logement_participation_personnelle","aide_logement_montant_brut_avant_degressivite","aide_logement_montant_brut","aide_logement_montant","apl","als","alf","aide_logement","rsa"):
    try: print(v, s.calculate(v, "2024-05")[0])
    except Exception as e: print(v, type(e), str(e)[:200])
# ANAH
s = sim({"a": {"date_naissance": born(40)}}, foyers={"rfr": {"2022": 16000}}, menage={"depcom": {m: "69123" for m in months}})
print("eligibilite_anah 2024, RFR 16,000, single, outside IdF: law of 2024 -> tres modeste (ceiling 17,009 ?) ; openfisca:", s.calculate("eligibilite_anah", "2024"))
