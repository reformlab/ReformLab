# Lots 15 et 16 : aides au logement, RSA, prime d'activité

Étude du 31 décembre 2026. Aucune prestation n'est calculée ici.

## 1. Le juge : les chiffres publiés de 2019

Même année que les autres populations, France métropolitaine. Trois sortes de chiffres :

- **le total de l'année**, tous régimes (CNAF) : nombre moyen de foyers et dépense ;
- **le partage par groupe** en décembre 2019, caisses d'allocations familiales seules (CNAF). Il juge des **parts** ;
- **les foyers qui ont droit**, qu'ils demandent ou non (DREES, enquête et dossiers appariés). C'est ce que l'outil calcule.

| 2019 | Foyers payés, milliers | Dépense, M€ | `ben_tr_nat`, `dep_tr_nat` |
|---|---|---|---|
| Aides au logement, les trois | 6 052,6 | 15 887,9 | l. 294 ; l. 1037, 46 et 51 |
| … APL / familiale (ALF) / sociale (ALS) | 2 893,7 / 1 051,1 / 2 107,8 | 7 567,9 / 3 509,8 / 4 810,2 | l. 98, 97, 499 ; l. 1037, 46, 51 |
| RSA, sans la prime de Noël, créances et indus compris | 1 695,2 | 9 994,5 | l. 101 ; l. 1047 moins l. 61 |
| Prime d'activité | 4 178,3 | 9 401,3 | l. 504 ; l. 465 |

| Part des foyers, % | Logement | RSA payé | RSA, ont droit (2018) | Prime payée | Prime, ont droit (fin 2021) |
|---|---|---|---|---|---|
| Seul, sans enfant | 53,0 à 56,3 | 55,5 | 52,8 | 53,2 | 51,5 |
| Seul avec enfants | 20,1 à 21,6 | 31,3 | 29,3 | 19,6 | 13,3 |
| Couple sans enfant | 6,3 à 6,8 | 2,7 | 4,6 | 6,5 | 10,5 |
| Couple avec enfants | 17,3 à 18,6 | 10,5 | 13,4 | 19,6 | 24,5 |
| Parc public / privé (droits : locataires) | 40,7 / 59,3 | | 31,8 / 35,0 | | 54,1 ensemble |
| Propriétaire (logement : accédant) / logé gratuitement | 5,3 / hors champ | | 14,7 / 18,6 | | 27,2 / 18,6 |
| Zone 1 / 2 / 3, locataires | 17,2 / 48,0 / 34,8 | | | | |
| Étudiants et apprentis, locataires | 15,8 | exclus | exclus | | |
| Moins de 25 ans / 65 ans ou plus | 20,2 / 12,8 | 4,5 / 1,3 | 1,9 / hors champ | 17,5 / 0,3 | |
| **Aucun revenu dans le trimestre** | | **63,5** | | | |
| Touche aussi l'autre prestation | | 22,3 (prime) | 22,2 | 8,9 (RSA) | 9,8 |

- Première colonne : la borne basse des personnes seules retire les foyers-logements, en supposant que tous y vivent seuls. C'est mon hypothèse ; décembre 2019 en compte 436 400, 7,1 % des foyers et 6,3 % des montants.
- Dernière colonne : la DREES publie ces parts pour ceux qui touchent la prime et pour ceux qui ne la demandent pas ; je les ai additionnées, sur son estimation basse.
- **Aucun fichier ouvert de la CNAF, à ma connaissance, ne donne ces aides selon le revenu du foyer**, sauf le revenu trimestriel des foyers au RSA. C'est le trou du juge.
- [`lot-15/published.csv`](lot-15/published.csv) donne les 201 chiffres avec leur fichier, leurs lignes et leurs colonnes ; [`lot-15/judge.py`](lot-15/judge.py) le refait.

**Correction de `lot-10.md`.** Il proposait de viser 1,76 million de foyers ayant droit au RSA. Ce nombre est celui de l'enquête, qui compte 1,16 million de foyers payés quand les caisses en paient 1,7 : la cible serait trop basse de 25 %. Celle ci-dessous part des paiements réels.

## 2. Les tolérances, fixées avant le calcul

Honnêteté : je connaissais les essais grossiers du lot 10 (logement 4,18 M de foyers, RSA 1,47 M, prime 6,81 M) et les études sur le non-recours. Ses tolérances provisoires (15 % pour le total des aides au logement, 3 points pour des parts par dixième) sont remplacées. Rien d'autre n'a été compté avant ce commit.

| | Cible | Total | Parts | Pourquoi |
|---|---|---|---|---|
| **Logement**, sans les foyers-logements | 5,62 M de foyers ; 14,9 Md€ | **± 10 %** | ± 4 points : zone, parc, famille, âge, étudiants | 5 % d'erreur sur le revenu d'une personne seule à 12 000 € par an déplace son aide de 20 € par mois, soit 9 % de l'aide moyenne (219 €) |
| **RSA, ont droit** | 2,34 M (2,30 à 2,45) ; 13,2 Md€ | **± 15 %** | ± 4 points : famille, logement, âge, prime | La cible elle-même varie de 6 % ; le reste pour le revenu, qui réduit le RSA euro pour euro |
| … sans aucun revenu dans le trimestre | 63,5 % | | ± 5 points | Mesuré chez ceux qui sont payés, pas chez tous ceux qui ont droit |
| **Prime, ont droit** | 6,6 à 8,2 M ; 11,6 à 16,5 Md€ | Dans l'intervalle | ± 4 points : famille, logement, revenu, RSA | **Ne juge presque rien** : l'intervalle est trop large |

**D'où viennent les cibles.**

- Logement : total de l'année moins la part des foyers-logements en décembre.
- RSA : foyers payés, dont 91 % en logement ordinaire, divisés par la part de ceux qui demandent (66 %, de 63 à 67 %) ; dépense : 90 % en logement ordinaire, divisée par 68 %.
- Prime : la borne basse est l'estimation de la DREES fin 2021 ; la haute part des paiements de 2019 et du non-recours le plus fort (52 % des foyers, 46 % des montants).

Le calcul pour une personne seule prend les taux d'OpenFisca : 2,83 % pour la famille, 0,45 à 0,68 % pour le loyer.

**Ce qui se passe à la fin.**

- **Total hors tolérance** : la prestation reste refusée.
- **Total juste, groupe hors tolérance** : la prestation est montrée, le groupe est marqué « non vérifié ».
- **Prime d'activité** : tout réussir est nécessaire, pas suffisant. Elle reste « non vérifiée » : l'essai du lot 10, avec des revenus lissés sur l'année, tombait déjà dans l'intervalle.
- On ne corrige qu'une erreur trouvée dans une source, jamais un écart. Aucun de ces chiffres ne sert à construire la population.

### Avant toute prestation : la population a-t-elle assez de ménages pauvres ?

Ces prestations vivent du bas de la distribution, **avant** prestations et impôt. L'INSEE la publie par statut du logement et par type de ménage ([`lot-15/low_incomes.csv`](lot-15/low_incomes.csv), revenu déclaré par unité de consommation, 2019) :

| | Personnes sous 12 984 € (60 % de la médiane) | Leur revenu médian | 1er décile | 2e décile |
|---|---|---|---|---|
| Ensemble | 21,6 % | 7 880 € | 7 400 € | 12 350 € |
| Propriétaire | 9,2 % | 9 800 € | 13 420 € | 17 170 € |
| **Locataire HLM** | **54,6 %** | 6 930 € | 1 350 € | 5 120 € |
| Locataire du privé | 32,3 % | 7 200 € | 4 150 € | 8 770 € |
| Homme seul / femme seule | 25,4 / 24,0 % | 6 080 / 8 360 € | 3 770 / 7 020 € | 10 500 / 11 710 € |
| Couple sans / avec enfants | 8,0 / 19,9 % | 9 550 / 8 280 € | 14 090 / 8 300 € | 17 810 / 13 030 € |
| **Parent seul** | **44,4 %** | 6 520 € | 960 € | 5 690 € |

**Condition d'entrée** : pour chaque ligne, la part à **± 3 points** et le revenu médian des pauvres à **± 10 %**. Hors de là, ne pas lancer le calcul : corriger la table. Raison : 3 points sur 54,6 % font 5 % des locataires HLM pauvres, et 10 % sur 580 € par mois font 58 €, soit 10 % du RSA d'une personne seule (560 €). Si la table est construite avec ces chiffres, les retrouver ne prouve que la construction ; les juges restent ceux du tableau précédent.
