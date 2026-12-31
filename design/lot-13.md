# Lots 13 et 14 : la table des familles, et ce qui la jugera

Étude du 31 décembre 2026, avant tout calcul des lots 13 et 14.

## 1. Le juge : les chiffres publiés de 2019

**Pourquoi 2019.** Toutes nos populations sont de 2019. Le recensement de 2020 décrit le 1er janvier 2020, soit un mois après le mois jugé. En 2020, la rentrée scolaire a été augmentée une seule fois pour la crise sanitaire, donc 2020 jugerait mal.

Deux sortes de chiffres, tous de la CNAF, sur data.caf.fr, sous Licence Ouverte 2.0 :

- **le total de l'année**, tous régimes, métropole : c'est le même champ que notre table ;
- **le partage par groupe**, en décembre 2019, caisses d'allocations familiales seules (environ 97 % des familles), en additionnant les départements de métropole. Il juge des **parts**, pas des niveaux.

| Prestation | Familles, milliers | Dépense, M€ | Fichiers et lignes |
|---|---|---|---|
| Allocations familiales (AF) | 4 798,8 | 12 185,9 | `ben_tr_nat` l. 493, `dep_tr_nat` l. 437 |
| Complément familial (CF) | 870,8 | 2 254,0 | l. 287, l. 1029 |
| Rentrée scolaire (ARS), effectif de décembre | 2 956,8 | 1 930,5 | l. 288, l. 438 |
| Allocation de base de la Paje | 1 555,1 | 3 235,6 | l. 90, l. 1033 |

Colonnes `ben_ts_regimes_metro` et `dep_ts_regimes_metro`. Le nombre annuel semble être une moyenne des mois : l'écart avec cette moyenne est de 0,2 à 0,3 %. La source ne le dit pas.

| Part des familles, % | AF | CF | ARS | Base Paje |
|---|---|---|---|---|
| Couple, 1 enfant | hors champ | 0,1 | 7,3 | 30,9 |
| Couple, 2 enfants | 54,3 | 3,5 | 21,1 | 30,7 |
| Couple, 3 enfants ou plus | 25,1 | 69,9 | 25,0 | 20,6 |
| Parent seul, 1 enfant | hors champ | 0,0 | 19,8 | 8,0 |
| Parent seul, 2 enfants | 14,4 | 1,7 | 17,8 | 5,3 |
| Parent seul, 3 enfants ou plus | 6,2 | 24,8 | 9,1 | 4,5 |
| Parent de moins de 35 ans / 35 à 44 / 45 ou plus | 21,4 / 51,2 / 27,3 | 11,9 / 56,7 / 31,4 | 19,6 / 46,4 / 34,1 | 64,8 / 31,1 / 4,1 |
| **Selon le plafond** | tranche 1 : 90,0 ; 2 : 5,1 ; 3 : 4,9 | majoré : 55,1 ; simple : 42,5 ; différentiel : 2,3 | différentiel : 1,7 | plein : 88,3 ; partiel : 11,7 |
| **Selon l'âge des enfants** | un enfant de 14 ans ou plus (majoration) : 25,6 | | | |

[`lot-13/published.csv`](lot-13/published.csv) donne les 102 chiffres avec leur fichier, leurs lignes et leurs colonnes ; [`lot-13/judge.py`](lot-13/judge.py) le refait. Les parts laissent de côté les cas que notre table ne peut pas contenir : familles « sans enfant à charge » (1,0 % des AF), ressources ou tranche inconnues.

**Ces montants sont avant CRDS.** Preuve : les cases du fichier qui ne comptent qu'une à trois familles. Pour la rentrée scolaire, 828 cases sur 848 ne s'expliquent que par le montant avant CRDS, aucune par le seul montant après. Même constat pour la Paje (186 € et non 185) et les AF. Je n'ai pas pu le vérifier pour le CF. **Le lot 14 compare donc `af`, `cf`, `ars` et `paje_base`, et non les variables nettes de CRDS comme `HANDOVER.md` le demande.**

## 2. Les tolérances, fixées avant le calcul

Honnêteté : le prototype du lot 10 était connu (AF 10,8 Md€, CF 2,35, ARS 2,04, sur neuf logements sur dix). Aucune population n'a été calculée entre-temps. L'ordre des commits le montre.

| | Familles et dépense | Parts par groupe | Pourquoi |
|---|---|---|---|
| AF | **± 5 %** | ± 2 points | Presque sans condition : tout écart vient du nombre de familles |
| CF, ARS, base Paje | **± 10 %** | ± 4 points | Les 5 % des familles, plus 5 % pour les revenus : 1 % d'erreur sur les revenus déplace environ 1,6 % des bénéficiaires de l'ARS chez les couples de deux enfants, 0,7 % chez les parents seuls d'un enfant |

- **Total hors tolérance** : la prestation reste refusée. **Total juste, groupe hors tolérance** : la prestation est montrée, le groupe est marqué « non vérifié ».
- Aucun de ces chiffres ne sert à construire la table. On ne corrige qu'une erreur trouvée dans une source, jamais un écart.
