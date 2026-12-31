# fr-types-2019 : sources, méthode et comparaison

200 000 ménages de France métropolitaine en 2019, chacun avec ses personnes, son logement, son chauffage, ses voitures, son énergie et ses revenus. **Aucun ménage réel n'est copié** : ils sont faits pour redonner tous à la fois des tableaux publiés par l'INSEE et le SDES.

- La méthode est dans un seul fichier, [`inputs/description.yaml`](inputs/description.yaml) : sources, hypothèses avec leur fourchette, étapes. Ses tableaux sont à côté. Les mots qu'il emploie sont expliqués dans `src/reformlab/population/pipeline/`.
- Refaire : `uv run python examples/populations/fr_types_2019.py`, une minute et demie, au même octet près avec les versions fixées par `uv.lock`. Seul le recensement demande un fichier de plus (532 Mo), lu une fois par `census_2020_tax_households.py`.
- `recipe.json` donne chaque source, étape, hypothèse et contrôle, et dit **quels couples de caractéristiques aucun tableau ne montre**.

`fr-households-2019`, hors du dépôt, part des 13 825 ménages de l'enquête mobilité et de leurs vraies voitures (485 602 lignes). Construire : `uv run python examples/populations/fr_households_2019.py DOSSIER`. Elle suit une enquête ligne à ligne et l'historique git ne s'efface pas : elle n'est donc pas publiée.

Données consultées le 30 décembre 2026.

## Comparaison avec les chiffres publiés

Composante carbone à 44,6 €/tCO2, consommation inchangée, hors TVA. Tolérance fixée d'avance : 10 % pour le pays, 15 % pour un dixième. **En gras, les écarts hors tolérance.**

| Payé par les ménages | Publié | fr-types-2019 | Écart | fr-households-2019 | Écart |
| --- | --- | --- | --- | --- | --- |
| Carburants (S9, année 2019) | 3,13 Md€ | 2,91 Md€ | -7,0 % | 2,88 Md€ | -8,1 % |
| Logement (S9, année 2019) | 2,1 Md€ | 1,88 Md€ | **-10,2 %** | 1,88 Md€ | **-10,2 %** |
| Total (S9, année 2019) | 5,2 Md€ | 4,80 Md€ | -7,8 % | 4,76 Md€ | -8,4 % |
| Moyenne par ménage (S12, enquête de 2011) | 176 € | 164 € | -6,9 % | 163 € | -7,5 % |

Par dixième de niveau de vie (euros par ménage) :

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Publié (S12) | 96 | 123 | 138 | 152 | 168 | 192 | 195 | 206 | 241 | 250 |
| **fr-types-2019** | 91 | 113 | 136 | 151 | 166 | 174 | 194 | 199 | 209 | 207 |
| Écart | -6 % | -9 % | -2 % | 0 % | -1 % | -9 % | 0 % | -3 % | -13 % | **-17 %** |
| Sans lien entre revenu et chauffage | 101 | 120 | 142 | 156 | 168 | 174 | 191 | 193 | 200 | 194 |
| Avec un lien deux fois plus fort | 73 | 100 | 125 | 144 | 161 | 173 | 199 | 209 | 226 | 231 |
| fr-households-2019 | 103 | 123 | 143 | 157 | 165 | 172 | 188 | 188 | 197 | 193 |
| Écart | +7 % | 0 % | +3 % | +3 % | -2 % | -10 % | -4 % | -8 % | **-18 %** | **-23 %** |

- **Logement : non expliqué.** Les logements brûlent ici ce que le pays a brûlé en 2019 (D). S9 date de mars 2019 : son montant est donc une prévision, et son tableau sur le logement n'a pas pu être lu.
- **Dixième 10 : pas entièrement expliqué.** La consommation par mètre carré ne dépend pas du revenu ici. S12 décrit l'enquête de 2011, et ses montants par dixième ont été mesurés sur un graphique.
- **Carburants : trop bas de 7 à 8 %.** S9 compte 2 % de deux-roues, absents ici. Le reste n'est pas expliqué.

Le revenu disponible moyen, 38 432 €, dépasse de 2 % celui de 2018 (S6), qui n'a pas servi à faire les ménages.

**Les plus aisés.** Filosofi (H) donne les déciles, pas la moyenne au-dessus du dernier. Avec les déciles seuls, le dixième de personnes le plus aisé avait 56 300 € : trop peu. On lui donne 61 700 €, la moyenne qui redonne l'indice de Gini de la même source, 0,292, avec une queue de Pareto. Les déciles restent exacts. Ce que cela donne, face à l'enquête de l'INSEE :

| Niveau de vie des personnes | Enquête (R, S7) | fr-types-2019 |
| --- | --- | --- |
| Moyenne, 2019 | 25 190 € | 25 287 € |
| Part du cinquième le plus aisé, 2019 | 37,9 % | 38,3 % |
| Moyenne du dixième le plus aisé | 61 080 € en 2018 | 61 705 € en 2019 |

L'enquête et Filosofi ne comptent pas les mêmes ménages : l'enquête laisse de côté ceux dont la personne de référence est étudiante, ou dont le revenu déclaré est négatif. Ce choix ne change ni la taxe par dixième, ni qui a droit au chèque.

**Le lien entre le revenu et le chauffage est une hypothèse.** Aucun fichier ouvert ne donne les deux pour un même ménage. Sa force va de 0, aucun lien, à 1. On prend 0,2, avec une fourchette de 0 à 0,4. Gaz par dixième, rapporté à la moyenne :

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dépense de gaz, Budget de famille 2017 (Q) | 0,66 | 0,86 | 0,97 | 0,94 | 0,94 | 0,98 | 1,06 | 1,03 | 1,04 | 1,53 |
| Gaz consommé, sans lien | 0,97 | 0,98 | 0,98 | 0,99 | 0,99 | 1,00 | 1,00 | 1,02 | 1,03 | 1,03 |
| **Gaz consommé, force 0,2** | 0,71 | 0,79 | 0,83 | 0,87 | 0,93 | 0,99 | 1,07 | 1,16 | 1,28 | 1,37 |
| Gaz consommé, force 0,4 | 0,31 | 0,49 | 0,56 | 0,68 | 0,81 | 0,99 | 1,16 | 1,40 | 1,67 | 1,94 |

La force de 0,2 a été choisie en regardant ce tableau : Budget de famille ne vérifie donc plus le résultat. Cette enquête ne voit pas le gaz payé dans les charges d'un immeuble.

**Ce que cette comparaison prouve, et ne prouve pas.** Elle vérifie la chaîne de calcul et les ordres de grandeur. Le total du logement est calé sur D : seule sa comparaison avec S9 dit quelque chose. Aucune valeur n'a été choisie pour se rapprocher de la taxe publiée.

## Chèque énergie : comparaison

Ce que l'outil compte, ce sont les **ménages qui ont droit au chèque**, pas ceux qui le reçoivent. En 2025, 4,2 millions de chèques ont été envoyés en France, pour 632 millions d'euros (N). En 2026, 4,5 millions l'ont été sans demande, pour 682 millions d'euros (N) : ceux demandés ensuite s'y ajoutent.

**Campagne de 2021**, métropole, avec la règle de 2021 (revenu de tout le ménage) et les revenus de 2019. Tolérances fixées avant tout calcul. L'étude se refait : [`validation/energy_voucher_2021`](../../../validation/energy_voucher_2021/result.md).

| | Publié | Obtenu | Écart | Tolérance |
| --- | --- | --- | --- | --- |
| Ménages ayant droit au chèque (L, ramené à la métropole : notre calcul) | 5 616 000 | 5 304 000 | -5,6 % | 10 % |
| Coût, si tous le reçoivent (idem) | 831 M€ | 788 M€ | -5,2 % | 10 % |
| Chèque moyen (L) | 148 € | 148,6 € | +0,4 % | 5 % |
| Ménages du 1er dixième ayant droit au chèque (M) | 99,0 % | 100,0 % | +1 % | 15 % |
| 2e dixième (M) | 59,9 % | 74,5 % | **+24 %** | 15 % |
| 3e dixième (M) | 19,6 % | 6,8 % | **-65 %** | 15 % |

**Règle depuis 2025** (le foyer fiscal qui a le contrat), revenus de 2023. La fourchette change une hypothèse à la fois.

| | Chèques envoyés en 2025, France (N, P) | Les mêmes, métropole : notre calcul | fr-types-2019 | Fourchette |
| --- | --- | --- | --- | --- |
| Ménages ayant droit au chèque | 4,2 millions | environ 3,93 millions | 5,11 millions | 4,28 à 5,52 |
| Coût, si tous le reçoivent | 632 M€ | environ 595 M€ | 755 M€ | 644 à 809 |
| Chèque moyen | 151,4 € | 151,4 €, supposé le même | 147,9 € | 147 à 151 |

**Autre repère : ceux qui y ont droit.** Le Sénat (N) écrit qu'environ 5,5 millions de ménages ont droit au chèque, et que 1,3 million d'entre eux ne l'ont pas eu en 2025. Sans l'outre-mer, cela fait environ 5,23 millions : on en compte ici 2 % de moins. Réserve : ces 5,5 millions sont les chèques envoyés avant 2025, avec l'ancienne règle, celle du revenu de tout le ménage.

**Métropole : comment.** On retire l'outre-mer : 35,3 % de ses 769 000 ménages, la part qui avait un chèque en 2021 (L, page 281 ; G). Cela fait 271 000 ménages, supposés les mêmes en 2025.

**Trois écarts connus, non corrigés.** Aucune valeur n'a été choisie pour les réduire.

1. **2e dixième, trop de chèques (75 % au lieu de 60 %) ; 3e, pas assez (7 % au lieu de 20 %).** Parmi les ménages semblables, le revenu déclaré et le niveau de vie donnent ici le même ordre. En réalité, les prestations le changent. Avec une corrélation de 0,9 entre les deux ordres, on aurait 59 % et 30 %, et presque le même total. Les chiffres publiés par dixième sont eux-mêmes le résultat d'un modèle, pour le chèque de 2019.
2. **Plus de ménages ayant droit au chèque que de chèques envoyés : 5,11 contre environ 3,93 millions en métropole**, soit 1,2 million. Depuis 2025, une partie des ménages doit demander le chèque. D'après le repère ci-dessus, la plus grande part de l'écart viendrait d'eux, et non de notre erreur ; mais ce repère vaut pour l'ancienne règle. L'outil donne le chèque à tous ceux qui y ont droit : aucun taux de recours n'est inventé.
3. **Perdants du 1er dixième avec une taxe à 100 €/tCO2 et un chèque doublé : 21,8 %, contre 24,6 % dans `fr-households-2019`.** La tolérance est de 3 points, donc la limite est à 21,6 %. Mais ce chiffre n'est juste qu'à 0,6 point près : des tables de 600 000 et 800 000 lignes donnent 21,5 et 21,4 %. À cette précision, ce contrôle ne décide de rien. Cette autre population n'a pas de lien entre le revenu et le chauffage : sans ce lien, on aurait ici 24,2 %, et 16,8 % avec un lien deux fois plus fort. Aucun chiffre publié ne dit lequel est juste.

**Changer un plafond : la précision du calcul.** Comparé à une table quatre fois plus grande, l'effet d'un plafond déplacé de 50 € ou plus est juste à 5 % près : au plus 3 000 ménages et 0,3 million d'euros pour un déplacement de 50 à 250 €. **En dessous de 50 € par unité, le résultat ne veut rien dire.** Les ménages d'un même type sont peu nombreux près d'un plafond. Sans précaution, il y en a par hasard un peu trop, ou trop peu, juste au-dessus. Chaque ménage reçoit donc le montant que les tableaux attendent à son rang, parmi ceux qui ont le même plafond (`threshold_by`). Le changement est de moins de 9 € pour la moitié des ménages.

**L'incertitude des revenus entre deux déciles est plus grande.** Les sources ne disent pas comment les ménages sont répartis entre deux déciles publiés. Dernier plafond déplacé, en ménages :

| | +50 € | +100 € | -100 € | +500 € |
| --- | --- | --- | --- | --- |
| **fr-types-2019** : courbe log-logistique | 28 400 | 55 600 | -55 600 | 301 000 |
| Courbe log-normale | 27 900 | 55 400 | -55 100 | 300 300 |
| Répartition égale entre deux déciles | 27 200 | 55 100 | -56 200 | 298 800 |
| Façon de faire d'avant : cases de 250 €, courbe par type de ménage | 26 800 | 53 500 | -54 700 | 292 400 |

De 1 % de plus à 6 % de moins, donc. Aucune de ces façons n'est la vérité.

## Fourchette

Une variante à la fois (`sensitivity.json`, écrit par le script). C'est une plage de sensibilité, pas un intervalle de confiance. L'écran la montre. À 44,6 €/t :

| Variante | Md€ | € par ménage | 1er dixième | 10e dixième |
| --- | --- | --- | --- | --- |
| Valeur centrale | 4,80 | 164 | 91 | 207 |
| Litres aux 100 km de toutes les voitures françaises (E) | 4,70 | 161 | 89 | 204 |
| Même total que l'estimation officielle de 2019 (S9) | 5,23 | 179 | 99 | 226 |
| Même total national, réparti entre dixièmes comme dans S12 | 4,80 | 164 | 90 | 233 |
| Même consommation par logement, au lieu de par m² | 4,80 | 164 | 97 | 201 |
| Aucun lien entre le revenu et le chauffage | 4,80 | 164 | 101 | 194 |
| Un lien deux fois plus fort : 0,4 | 4,80 | 164 | 73 | 231 |
| Réaction des ménages au prix (S10, prix de F) | 4,80 | 164 | 91 | 207 |

À 100 €/t, la valeur centrale est de 10,75 Md€ et la fourchette va de 10,31 (réaction des ménages) à 11,73 Md€ (total officiel).

- **Réaction des ménages** : les consommations sont celles de 2019, avec 44,6 €/t déjà dans les prix. Elle est donc nulle à ce taux. Le butane et le propane réagissent comme le fioul, dont ils ont la colonne.
- **Même total, autre répartition.** Les deux variantes tirées de S9 et S12 ne se cumulent pas : à 250 €, le 10e dixième de S12 reste au-dessus de la fourchette.
- Quatre variantes ne concernent que le chèque énergie : chacune est un fichier `voucher_*.parquet`, qui ne contient que le revenu fiscal, la seule colonne qui change.
- Compter le butane et le propane à leur propre facteur (65,5 au lieu de 73,7 tCO2/TJ) retirerait 0,01 Md€.

## Méthode en bref

1. **Les ménages du recensement (G).** 20 950 types de logements selon la famille, l'âge, le statut d'occupation, les personnes, les parts fiscales du logement, et le foyer fiscal de la personne de référence : c'est lui qui est supposé avoir le contrat d'électricité. 200 000 ménages y sont pris à intervalle régulier. Ils représentent 146 ménages chacun.
2. **Niveau de vie, revenu déclaré de 2019, revenu déclaré de 2023 (H, I, J).** Chacun suit les déciles publiés de tous les ménages, de leur famille, de leur âge, de leur statut et de leur taille à la fois. Le revenu fiscal du foyer du contrat en découle, puis celui de tout le logement, et ce dernier divisé par toutes ses parts : des aides en dépendent.
3. **Voitures, type de logement, surface, chauffage (G, B, D).** Chaque caractéristique redonne les tableaux du recensement deux à deux, puis le nombre de voitures par dixième (B) et les logements par énergie de chauffage en 2019 (D). Le chauffage est lié au niveau de vie avec une force de 0,2.
4. **Gaz et fioul.** Proportionnels à la surface des logements chauffés avec cette énergie, puis calés sur la consommation du résidentiel en 2019, en climat réel (D).
5. **Kilomètres et énergie des voitures (B).** Selon le dixième et la tranche de kilométrage. Les litres aux 100 km, 6,70 et 6,34, sont des moyennes de A : aucun tableau publié ne les donne.

Rien n'est tiré au hasard. L'écart à chaque tableau est dans la recette. Le plus grand, 3,3 % des ménages, vient de sources qui ne disent pas la même chose : le recensement d'un côté, l'enquête (voitures) et le SDES (chauffage) de l'autre.

## Limites

- **Années mêlées** : voitures et kilomètres de mai 2018 à avril 2019, énergie du logement, chauffage et niveaux de vie de 2019, logements du recensement de 2020, revenus fiscaux de 2023 pour toutes les années.
- **Le lien entre le revenu et le chauffage** est supposé, avec une fourchette qui change la taxe du 1er dixième de 73 à 101 €.
- Les voitures d'un ménage ont toutes la même énergie et roulent autant.
- **Deux tableaux qui ne sont pas d'accord** : le dernier donné est respecté exactement. Dans un autre ordre, le 1er dixième paierait jusqu'à 4 % de plus, les autres jusqu'à 3 %.
- **Kilomètres ou énergie inconnus** : 0,3 à 3,7 % des voitures selon le dixième. Elles sont comme les autres du même dixième.
- Au-delà de 30 000 km par an, la publication ne donne pas de limite. On suppose 52 650 km au plus, ce qui redonne la moyenne publiée de ces voitures, 41 323 km.
- Les déciles de l'INSEE comptent des personnes. L'INSEE n'en publie pas pour les logés gratuitement, 2 % des ménages.
- Le gaz de cuisson ou d'eau chaude d'un logement chauffé autrement est compté dans les logements chauffés au gaz.
- Les 562 000 logements d'étudiants seuls ne sont pas comptés dans le recensement : ils sont sur la déclaration de leurs parents.
- Ni deux-roues, ni outre-mer. Une décision d'investissement, l'achat d'une voiture (`decisions/car.json`), qui donne elle-même ses sources. `fr-households-2019` en a une autre, le chauffage des maisons au gaz.
- Facteurs d'émission suisses (S5), à remplacer par la Base Carbone.

## Sources

| | Référence | Données utilisées |
| --- | --- | --- |
| A | [SDES, Enquête mobilité des personnes 2018-2019](https://www.statistiques.developpement-durable.gouv.fr/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019), données individuelles anonymisées, fichier du 16 décembre 2024 | Moyenne des litres aux 100 km (`q_voitvul_public_V3.csv`). `fr-households-2019` : ses ménages et ses voitures |
| B | [SDES, Équipement des ménages en véhicules - EMP 2019](https://www.statistiques.developpement-durable.gouv.fr/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019), 22 décembre 2021 | Tableaux 1, 2, 4.1, 4.2 et 4.3 : ménages par nombre de voitures, énergie, kilomètres |
| C | [INSEE, Logements ordinaires en 2023](https://www.insee.fr/fr/statistiques/9070285), recensement de la population, fichier détail, 15 octobre 2026 | `fr-households-2019` seulement : 21,1 millions de lignes de résidences principales, France métropolitaine |
| D | [SDES (source Ceren), Consommation d'énergie par usage](https://www.statistiques.developpement-durable.gouv.fr/consommation-denergie-par-usage-et-parc-de-logements-par-energie-de-chauffage), 17 juillet 2026 | Résidentiel, 2019, climat réel : gaz 132,7 TWh, fioul 49,7, GPL 8,9 (PCI). Résidences principales par énergie de chauffage, 2019 et 2023 |
| E | [SDES, Bilan de la circulation en 2022](https://www.statistiques.developpement-durable.gouv.fr/bilan-de-la-circulation-en-2022), 16 novembre 2023 | Tableau G3.b, 2019 : 6,9 et 6,0 litres aux 100 km, voitures de société comprises |
| F | [SDES, Bilan énergétique de la France pour 2019](https://www.statistiques.developpement-durable.gouv.fr/bilan-energetique-de-la-france-pour-2019), séries longues, 27 janvier 2021 | Prix de 2019, TTC : lignes N178 (SP95), N175 (gazole), N179 (fioul, 2 à 5 m³) et CO061 (gaz, résidentiel) |
| G | [INSEE, recensement de la population 2020](https://www.insee.fr/fr/statistiques/7706119), individus localisés au canton-ou-ville, 24 octobre 2023 | Personnes, familles, logements, voitures, chauffage : `inputs/homes_2020.parquet` et onze tableaux |
| H | [INSEE, Filosofi 2019](https://www.insee.fr/fr/statistiques/6036907), France métropolitaine | Déciles du revenu déclaré et du revenu disponible par unité de consommation : `published_deciles.csv`. Indice de Gini du revenu disponible, 0,292 |
| I | [INSEE Première 2063](https://www.insee.fr/fr/statistiques/8600989), 7 juillet 2025, tableau complémentaire 1 | Déciles du niveau de vie avant redistribution, 2019 et 2023 : `published_growth.csv` |
| J | [INSEE, prix à la consommation, série 001759970](https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/001759970?startPeriod=2019&endPeriod=2025), 15 janvier 2026 | Moyennes de 2019 et 2023 : +12,7 % |
| K | [Service-public.gouv.fr, Chèque énergie](https://www.service-public.gouv.fr/particuliers/vosdroits/F33667), vérifié le 17 octobre 2025 | Règle, plafonds et montants de 2025 |
| L | [DREES, Minima sociaux 2022, fiche 35](https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/MINIMA22-MAJ%20Fiche%2035%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf), pages 280 et 281 | Chèque de 2021 : 5 887 100 ménages, 148 €. Ici sans l'outre-mer : 35,3 % de 769 000 ménages |
| M | [Cour des comptes, Le chèque énergie](https://www.ccomptes.fr/sites/default/files/2022-02/20220224-rapport-cheque-energie.pdf), février 2022, tableau 12, page 63 | Part de chaque dixième ayant le chèque, 2019 : résultat d'un modèle du ministère |
| N | [Sénat, rapport général n° 156](https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html), 19 novembre 2026 | Chèques envoyés en 2025 : 4,2 millions, 632 M€ ; en 2026, sans demande : 4,5 millions, 682 M€. Ménages y ayant droit : environ 5,5 millions |
| P | [Sénat, avis n° 157, tome II](https://www.senat.fr/rap/a26-157-2/a26-157-2_mono.html), 19 novembre 2026 | Chèque moyen envoyé en 2025 : 151,43 € |
| Q | [INSEE, enquête Budget de famille 2017](https://www.insee.fr/fr/statistiques/4648319), 15 septembre 2020, tableau TM106 | Dépense de gaz par dixième : la force du lien entre revenu et chauffage |
| R | [INSEE, Niveaux de vie en 2019](https://www.insee.fr/fr/statistiques/5432467), France, portrait social, 25 novembre 2021, figure 1 | Comparaison : niveau de vie moyen, part du cinquième le plus aisé |
| S5 | [OFEV, Facteurs d'émission de CO2](https://www.bafu.admin.ch/dam/fr/sd-web/NlGIhzJ8OW0t/Faktenblatt_CO2-Emissionsfaktoren_01-2026_FR.pdf), janvier 2026, tableaux 1 et 2 | Facteurs et pouvoirs calorifiques |
| S6 | [INSEE, Revenu disponible des ménages](https://www.insee.fr/fr/statistiques/5371205?sommaire=5371304), figure 2 | 37 670 € par ménage en 2018 : comparaison |
| S7 | [INSEE, Niveau de vie des personnes](https://www.insee.fr/fr/statistiques/5371207?sommaire=5371304), figure 1 | Niveau de vie moyen du dixième le plus aisé, 2018 : comparaison. `fr-households-2019` : niveau de vie moyen et limites des dixièmes de personnes, 2018 |
| S9 | [Callonnec, Gouëdard, Jolivet, Contribution climat-solidarité](https://portail.documentation.developpement-durable.gouv.fr/pub/ITMOUV00253925-fiche-technique-sur-contribution-climat-solidarite.html), mars 2019, partie 2 et tableau 3 | Montants payés en 2019 |
| S10 | [Douenne, document de travail FAERE 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf), partie 3 | Élasticités-prix de -0,45 (transport) et -0,2 (logement) |
| S12 | [Malliet, OFCE Policy brief 62](https://ife.eco/ofce/pdf/pbrief/2020/OFCEpbrief62.pdf), janvier 2020 | 176 € en moyenne (page 8) ; montants par dixième mesurés sur le graphique 6 |

**Relu à la source** pour ces populations : A à R (il n'y a pas de O), S5, S6, S7, S9, et les 176 € de S12. **Non relu** : les montants par dixième de S12 et les élasticités de S10, repris de `fr-deciles-2017`.

**Fermés aux robots**, donc hors du contrôle de chaque semaine : les fichiers `.csv`, `.xlsx` et `.zip` de l'INSEE (H, I, Q) et le fichier du recensement sur data.gouv.fr (G). Leur SHA-256 est dans la recette.

**Licences.** SDES : [licence ouverte](https://www.statistiques.developpement-durable.gouv.fr/mentions-legales). INSEE : [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466) pour les « fichiers téléchargeables » du site, à condition de citer « Source : Insee » et la date. La page du fichier du recensement ne donne pas de condition particulière dans ce qui a été lu.
