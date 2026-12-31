# fr-types-2019 et fr-households-2019 : sources, méthode et comparaison

Deux populations de la France métropolitaine en 2019, faites par le même code :

- **`fr-types-2019`** (ce dossier) : 1 680 types de ménages, tirés de tableaux publiés et de moyennes nationales, puis répartis entre des revenus fiscaux pour le chèque énergie et l'aide à l'achat d'une voiture, soit 185 123 lignes. Reconstruire : `uv run python examples/populations/fr_types_2019.py`, au même octet près avec la version de pyarrow fixée par `uv.lock`.
- **`fr-households-2019`** (hors du dépôt) : les 13 825 ménages de l'enquête mobilité, avec leurs vraies voitures, répartis entre les logements du recensement, soit 485 602 lignes. Construire : `uv run python examples/populations/fr_households_2019.py DOSSIER`, qui télécharge 555 Mo la première fois. Elle suit une enquête ligne à ligne et l'historique git ne s'efface pas : la publier est une décision à prendre.

Les deux ont les mêmes colonnes `tax_income` et `tax_units` : le revenu fiscal de référence et les unités de consommation du foyer fiscal qui a le contrat d'électricité. Et la même colonne `tax_income_per_part` : le revenu fiscal de référence de tout le logement, divisé par ses parts, dont dépend l'aide à l'achat d'une voiture. Une unité de consommation n'est pas une part : lire le plafond de 16 880 € par unité donnerait 32 % des ménages au lieu de 41 %.

Données consultées le 30 décembre 2026. `recipe.json` donne chaque source, étape, hypothèse et contrôle.

## Comparaison avec les chiffres publiés

Composante carbone à 44,6 €/tCO2, consommation inchangée, hors TVA. Tolérance fixée d'avance : 10 % pour le pays, 15 % pour un dixième. **En gras, les écarts hors tolérance.**

| Payé par les ménages | Publié | fr-types-2019 | Écart | fr-households-2019 | Écart |
| --- | --- | --- | --- | --- | --- |
| Carburants (S9, année 2019) | 3,13 Md€ | 2,90 Md€ | -7,3 % | 2,88 Md€ | -8,1 % |
| Logement (S9, année 2019) | 2,1 Md€ | 1,88 Md€ | **-10,2 %** | 1,88 Md€ | **-10,2 %** |
| Total (S9, année 2019) | 5,2 Md€ | 4,79 Md€ | -7,9 % | 4,76 Md€ | -8,4 % |
| Moyenne par ménage (S12, enquête de 2011) | 176 € | 164 € | -7,0 % | 163 € | -7,5 % |

Logements par énergie de chauffage, en millions (D, 2019), même tolérance de 10 % :

| | Publié | fr-types-2019 | Écart | fr-households-2019 | Écart |
| --- | --- | --- | --- | --- | --- |
| Gaz | 10,58 | 10,18 | -3,8 % | 10,49 | -0,9 % |
| Fioul, butane ou propane | 3,42 | 3,57 | +4,4 % | 3,56 | +4,1 % |

Ce contrôle est presque vrai par construction : les parts ont été ramenées à celles de cette source (méthode, point 3). Il vérifie l'étape, pas la population.

Par dixième de niveau de vie (euros par ménage) :

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Publié (S12) | 96 | 123 | 138 | 152 | 168 | 192 | 195 | 206 | 241 | 250 |
| fr-types-2019 | 105 | 124 | 144 | 158 | 168 | 173 | 190 | 190 | 195 | 188 |
| Écart | +9 % | +1 % | +4 % | +4 % | 0 % | -10 % | -2 % | -7 % | **-19 %** | **-25 %** |
| fr-households-2019 | 103 | 123 | 143 | 157 | 165 | 172 | 188 | 188 | 197 | 193 |
| Écart | +7 % | 0 % | +3 % | +3 % | -2 % | -10 % | -4 % | -8 % | **-18 %** | **-23 %** |

- **Logement : non expliqué.** Les logements brûlent ici ce que le pays a brûlé en 2019 (D). S9 date de mars 2019 : son montant est donc une prévision, et son tableau sur le logement n'a pas pu être lu.
- **Dixièmes 9 et 10 : pas entièrement expliqué.** Aucun fichier public ne donne à la fois le revenu et le chauffage d'un ménage. Deux ménages qui se ressemblent ont donc ici le même logement et le même chauffage, quel que soit leur revenu. Cela cache peut-être une partie de ce que brûlent les plus aisés. S12 décrit l'enquête de 2011, et ses montants par dixième ont été mesurés sur un graphique.
- **Carburants : trop bas de 7 à 8 %.** S9 compte 2 % de deux-roues, absents ici. Le reste n'est pas expliqué.

**Ce que cette comparaison prouve, et ne prouve pas.** Elle vérifie la chaîne de calcul et les ordres de grandeur. Le total du logement est calé sur D : seule sa comparaison avec S9 dit quelque chose. Aucune valeur n'a été choisie pour se rapprocher d'un résultat publié.

## Chèque énergie : comparaison

Ce que l'outil compte, ce sont les **ménages qui ont droit au chèque**, pas ceux qui le reçoivent. En 2025, 4,2 millions de chèques ont été envoyés en France, pour 632 millions d'euros (N). En 2026, 4,5 millions l'ont été sans demande, pour 682 millions d'euros (N) : ceux demandés ensuite s'y ajoutent.

**Campagne de 2021**, métropole, avec la règle de 2021 (revenu de tout le ménage) et les revenus de 2019. Tolérances fixées avant tout calcul. L'étude se refait : [`validation/energy_voucher_2021`](../../../validation/energy_voucher_2021/result.md).

| | Publié | Obtenu | Écart | Tolérance |
| --- | --- | --- | --- | --- |
| Ménages ayant droit au chèque (L, ramené à la métropole : notre calcul) | 5 616 000 | 5 197 000 | -7,5 % | 10 % |
| Coût, si tous le reçoivent (idem) | 831 M€ | 783 M€ | -5,7 % | 10 % |
| Chèque moyen (L) | 148 € | 150,8 € | +1,9 % | 5 % |
| Ménages du 1er dixième ayant droit au chèque (M) | 99,0 % | 100,0 % | +1 % | 15 % |
| 2e dixième (M) | 59,9 % | 73,4 % | **+23 %** | 15 % |
| 3e dixième (M) | 19,6 % | 6,8 % | **-65 %** | 15 % |

**Règle depuis 2025** (le foyer fiscal qui a le contrat), revenus de 2023. La fourchette change une hypothèse à la fois.

| | Chèques envoyés en 2025, France (N, P) | Les mêmes, métropole : notre calcul | fr-types-2019 | Fourchette | fr-households-2019 | Fourchette |
| --- | --- | --- | --- | --- | --- | --- |
| Ménages ayant droit au chèque | 4,2 millions | environ 3,93 millions | 5,12 millions | 4,30 à 5,51 | 4,97 millions | 4,20 à 5,38 |
| Coût, si tous le reçoivent | 632 M€ | environ 595 M€ | 764 M€ | 656 à 816 | 760 M€ | 652 à 811 |
| Chèque moyen | 151,4 € | 151,4 €, supposé le même | 149,5 € | 148 à 153 | 152,7 € | 151 à 155 |

**Autre repère : ceux qui y ont droit.** Le Sénat (N) écrit qu'environ 5,5 millions de ménages ont droit au chèque, et que 1,3 million d'entre eux ne l'ont pas eu en 2025. Sans l'outre-mer, cela fait environ 5,23 millions : `fr-types-2019` en compte 2 % de moins. Réserve : ces 5,5 millions sont les chèques envoyés avant 2025, avec l'ancienne règle, celle du revenu de tout le ménage.

**Métropole : comment.** On retire l'outre-mer : 35,3 % de ses 769 000 ménages, la part qui avait un chèque en 2021 (L, page 281 ; G). Cela fait 271 000 ménages, supposés les mêmes en 2025.

**Quatre erreurs connues, non corrigées.** Aucune valeur n'a été choisie pour les réduire.

1. **2e dixième, trop de chèques (73 % au lieu de 60 %) ; 3e, pas assez (7 % au lieu de 20 %).** Dans un type de logement, le revenu déclaré et le revenu disponible donnent ici le même ordre. En réalité, les prestations le changent. Avec une corrélation de 0,9 entre les deux ordres, on aurait 57 % et 23 %, et presque le même total. Les chiffres publiés par dixième sont eux-mêmes le résultat d'un modèle, pour le chèque de 2019.
2. **`fr-households-2019` a 2,8 % de ménages de moins que `fr-types-2019` ayant droit au chèque**, pour une tolérance de 2 %. Les ménages de l'enquête mobilité n'ont pas tout à fait les tailles, statuts d'occupation et âges des logements du recensement. Quatre tirages ont donné de -1,8 à -2,8 %.
3. **Perdants du 1er dixième avec une taxe à 100 €/tCO2 et un chèque doublé : 28,6 % dans `fr-types-2019`, 24,6 % dans `fr-households-2019`**, pour une tolérance de 3 points. Dans `fr-types-2019`, tous les types d'un dixième ont les mêmes revenus fiscaux. Avec l'hypothèse sur les rangs, ce chiffre monte à 37 % : c'est le moins sûr de tous.
4. **Plus de ménages ayant droit au chèque que de chèques envoyés : 5,12 contre environ 3,93 millions en métropole**, soit 1,2 million. Depuis 2025, une partie des ménages doit demander le chèque. D'après le repère ci-dessus, la plus grande part de l'écart viendrait d'eux, et non de notre erreur ; mais ce repère vaut pour l'ancienne règle. L'outil donne le chèque à tous ceux qui y ont droit : aucun taux de recours n'est inventé.

## Fourchette

Une variante à la fois (`sensitivity.json`, écrit par le script). C'est une plage de sensibilité, pas un intervalle de confiance. L'écran la montre. Ici, `fr-types-2019` à 44,6 €/t :

| Variante | Md€ | € par ménage | 1er dixième | 10e dixième |
| --- | --- | --- | --- | --- |
| Valeur centrale | 4,79 | 164 | 105 | 188 |
| Litres aux 100 km de toutes les voitures françaises (E) | 4,69 | 160 | 103 | 185 |
| Même total que l'estimation officielle de 2019 (S9) | 5,23 | 179 | 115 | 205 |
| Même total national, réparti entre dixièmes comme dans S12 | 4,79 | 164 | 89 | 233 |
| Mêmes parts de logements et de chauffages pour tous les ménages | 4,79 | 164 | 112 | 185 |
| Même consommation par logement, au lieu de par m² | 4,79 | 164 | 111 | 185 |
| Réaction des ménages au prix (S10, prix de F) | 4,79 | 164 | 105 | 188 |
| Une voiture diesel roule autant qu'une essence | 4,77 | 163 | 104 | 187 |

À 100 €/t, la valeur centrale est de 10,73 Md€ et la fourchette va de 10,29 (réaction des ménages) à 11,73 Md€ (total officiel).

- **Réaction des ménages** : les consommations sont celles de 2019, avec 44,6 €/t déjà dans les prix. Elle est donc nulle à ce taux. Le butane et le propane réagissent comme le fioul, dont ils ont la colonne.
- **Même total, autre répartition.** Les deux variantes tirées de S9 et S12 ne se cumulent pas : à 250 €, le 10e dixième de S12 reste au-dessus de la fourchette.
- Hors de `sensitivity.json`, parce que leur effet est inférieur à 0,2 % : les dixièmes inégaux de l'enquête (4,78 Md€) et la dernière tranche de surface à 130 ou 160 m² (4,79 Md€).
- `fr-households-2019` a les mêmes variantes, sauf la dernière du tableau : ses kilomètres sont ceux de chaque voiture. De 4,67 à 5,23 Md€ à 44,6 €/t.

- Avec les litres de E, l'écart sur les carburants passe de -7 à -10 %, juste hors tolérance (-10,3 %).
- Compter le butane et le propane à leur propre facteur (65,5 au lieu de 73,7 tCO2/TJ) retirerait 0,01 Md€.

## Méthode

1. **Voitures.** `fr-types-2019` : pour chaque dixième et chaque nombre de voitures (0, 1, 2, 3 ou plus), litres = voitures × kilomètres × litres aux 100 km (B). Le kilométrage publié d'un dixième vaut pour toutes ses voitures ; il est partagé entre essence et diesel avec le rapport national (12 990 km contre 8 201). Les voitures d'énergie inconnue sont réparties comme les autres, les électriques et le GPL ne sont pas comptés. `fr-households-2019` : la même multiplication pour chacune des 18 693 voitures de l'enquête (A). Les litres aux 100 km de 4 373 voitures et les kilomètres de 178 manquent ou sont invraisemblables : elles reçoivent la moyenne des voitures de même énergie.
2. **Dixièmes égaux.** Un facteur par dixième sur les poids (voir plus bas).
3. **Logement et chauffage.** Chaque ligne est répartie selon les parts du recensement (C) parmi les ménages semblables : même nombre de voitures pour `fr-types-2019` ; même département, statut d'occupation, nombre de voitures, nombre de personnes et âge pour `fr-households-2019`. Dans ce second cas, il faut au moins 100 lignes du recensement ; sinon le dernier critère est abandonné, ce qui arrive pour 135 ménages sur 13 825. Ces logements sont ceux de 2021 à 2025. Le fioul reculait vite : 2,99 millions de logements en 2019, 2,25 en 2023 (D). Chaque logement du recensement est donc d'abord multiplié par un facteur, la part de son énergie en 2019 sur sa part en 2023 (D) : 1,33 pour le fioul, le butane et le propane, 1,01 pour le gaz, 0,94 pour le reste. Hypothèse : le fioul a reculé aussi vite partout, en maison comme en appartement.
4. **Gaz et fioul.** Proportionnels à la surface des logements chauffés avec cette énergie, puis calés sur la consommation nationale du résidentiel en 2019, en climat réel (D).
5. **Revenu.** Niveau de vie moyen du dixième (S7) × unités de consommation, puis calé sur le revenu disponible moyen de 2018 (S6) : le facteur est de 1,009.

6. **Revenu fiscal, pour le chèque énergie.** Le recensement de 2020 (G) est compté par type de famille, âge, statut d'occupation et taille, avec le foyer fiscal de la personne de référence : c'est lui qui est supposé avoir le contrat d'électricité. Chaque type est réparti entre les neuf déciles de son revenu déclaré et de son revenu disponible (H) ; l'écart à un décile publié est de 0,07 point au plus. Le revenu déclaré donne le revenu fiscal de 2019 (× 0,90), puis celui de 2023 (I et J, croissance par décile). Le revenu disponible donne le dixième.
7. **Jonction.** `fr-types-2019` : chaque type est réparti comme les logements de son dixième, par tranches de 250 € de revenu par unité. `fr-households-2019` : chaque ligne reçoit la tranche de revenu fiscal d'un logement tiré au hasard (graine 2026) parmi ceux du même dixième, nombre de personnes, statut d'occupation et âge. Ni le nombre de ménages, ni leur énergie ne changent. Dans une tranche, les lignes sont ensuite réparties régulièrement entre les deux bornes, selon leur poids. Leur ordre suit les multiples du nombre d'or : deux types semblables, qui se suivent dans la table, sont éloignés. Il n'y a pas de tirage.

**Changer un plafond : la précision.** Comparé à un calcul tous les 10 €, l'effet d'un changement des plafonds est juste à 20 000 ménages et 1,3 million d'euros près, dans la table et dans ses cinq variantes. **En dessous de 50 € par unité, le résultat ne veut rien dire** : l'erreur peut atteindre près de la moitié de l'effet. Exemple, le dernier plafond relevé de 100 €, comme en 2021 : 53 000 ménages et 3,06 millions d'euros de plus, contre 53 500 et 3,09. Avant le 30 décembre 2026, chaque ménage était au milieu de sa tranche, et ce même changement donnait zéro. Au-delà de 20 000 € par unité, tous les revenus sont ensemble : un plafond plus haut est refusé.

Colonnes utiles pour grouper : `income_decile`, `cars`, `dwelling`, `heating`, `surface_band`. `fr-households-2019` a aussi `tenure`, `persons`, `age_band`, `commune_density`, `department`, et la voiture qui roule le plus (`main_car_*` : énergie, âge, année d'acquisition, kilomètres, litres aux 100 km).

`census_2023.csv` est écrit par `fr_households_2019.py`. Les litres aux 100 km (6,70 et 6,34) et les unités de consommation par dixième de `published_national.csv` sont des moyennes de A calculées par le même script : aucun tableau publié ne les donne. Un test les compare quand les fichiers se téléchargent.

## Les dixièmes de l'enquête sont inégaux

Le dixième 7 pèse 13,9 % des ménages et le dixième 8, 6,5 %. Ce n'est pas une erreur de lecture : le tableau 1 de B, publié par le SDES, a les mêmes effectifs. Ensemble, ils pèsent 20,4 %.

Le SDES donne une raison pour les quarts : « du fait des arrondis dans les déclarations de revenu, chaque quartile ne représente pas exactement 25 % de la population représentée » ([Datalab essentiel 314](https://www.statistiques.developpement-durable.gouv.fr/media/6502/download?inline), juillet 2023). La même raison est probable pour les dixièmes, mais le SDES ne l'écrit pas dans ce qui a été lu.

L'outil range les ménages par niveau de vie, et tous ceux d'un dixième ont ici le même. Sans correction, certains dixièmes seraient vides à l'écran. Chaque dixième est donc ramené à 10 % des ménages. L'effet sur le total est inférieur à 0,1 %.

## Limites

- **Années mêlées** : voitures et kilomètres de mai 2018 à avril 2019, énergie du logement en 2019, revenus en 2018. Les logements sont ceux de 2021 à 2025, avec les énergies de chauffage de 2019 : leur surface et leurs occupants ne sont pas corrigés.
- Dans `fr-types-2019`, chaque voiture d'un dixième roule autant, que le ménage en ait une ou trois : la taxe sur les carburants y est proportionnelle au nombre de voitures.
- Tous les ménages d'un dixième ont le même niveau de vie. L'outil ne montre donc aucun écart de revenu à l'intérieur d'un dixième.
- Les dixièmes de S7 sont des dixièmes de personnes, ceux de l'enquête des dixièmes de ménages.
- Dans `fr-types-2019`, un ménage sans voiture a autant d'unités de consommation qu'un ménage qui en a trois. Cela change son revenu, pas sa taxe.
- Les ménages d'un même dixième y ont aussi la même voiture moyenne, en partie essence et en partie diesel : les gros rouleurs n'apparaissent que dans `fr-households-2019`.
- Le gaz de cuisson ou d'eau chaude d'un logement chauffé autrement est compté dans les logements chauffés au gaz.
- Chèque énergie : dans un dixième de `fr-types-2019`, le droit au chèque ne dépend ni de la voiture, ni du logement, ni du chauffage. Les 562 000 logements d'étudiants seuls ne sont pas dans la répartition : ils sont sur la déclaration de leurs parents.
- Chèque énergie : les revenus fiscaux sont ceux de 2023 pour toutes les années, et le barème est celui de 2025. Les revenus disponibles restent ceux de 2018.
- Ni deux-roues, ni outre-mer. `fr-types-2019` a une décision d'investissement, l'achat d'une voiture (`decisions/car.json`), et `fr-households-2019` une autre, le chauffage des maisons au gaz. Aucune des deux n'a les deux.
- Facteurs d'émission suisses (S5), à remplacer par la Base Carbone.

## Sources

| | Référence | Données utilisées |
| --- | --- | --- |
| A | [SDES, Enquête mobilité des personnes 2018-2019](https://www.statistiques.developpement-durable.gouv.fr/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019), données individuelles anonymisées, fichier du 16 décembre 2024 | Ménages (`tcm_men_public_V3.csv`) et voitures (`q_voitvul_public_V3.csv`) |
| B | [SDES, Équipement des ménages en véhicules - EMP 2019](https://www.statistiques.developpement-durable.gouv.fr/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019), 22 décembre 2021 | Tableaux 1, 2, 4.2 et 4.3 : ménages par nombre de voitures, énergie, kilomètres |
| C | [INSEE, Logements ordinaires en 2023](https://www.insee.fr/fr/statistiques/9070285), recensement de la population, fichier détail, 15 octobre 2026 | 21,1 millions de lignes de résidences principales, France métropolitaine |
| D | [SDES (source Ceren), Consommation d'énergie par usage](https://www.statistiques.developpement-durable.gouv.fr/consommation-denergie-par-usage-et-parc-de-logements-par-energie-de-chauffage), 17 juillet 2026 | Résidentiel, 2019, climat réel : gaz 132,7 TWh, fioul 49,7, GPL 8,9 (PCI). Résidences principales par énergie de chauffage, 2019 et 2023 |
| E | [SDES, Bilan de la circulation en 2022](https://www.statistiques.developpement-durable.gouv.fr/bilan-de-la-circulation-en-2022), 16 novembre 2023 | Tableau G3.b, 2019 : 6,9 et 6,0 litres aux 100 km, voitures de société comprises |
| F | [SDES, Bilan énergétique de la France pour 2019](https://www.statistiques.developpement-durable.gouv.fr/bilan-energetique-de-la-france-pour-2019), séries longues, 27 janvier 2021 | Prix de 2019, TTC : lignes N178 (SP95), N175 (gazole), N179 (fioul, 2 à 5 m³) et CO061 (gaz, résidentiel) |
| G | [INSEE, recensement de la population 2020](https://www.insee.fr/fr/statistiques/7706119), individus localisés au canton-ou-ville, 24 octobre 2023 | Personnes, familles, logements : `homes_2020.parquet` |
| H | [INSEE, Filosofi 2019](https://www.insee.fr/fr/statistiques/6036907), France métropolitaine | Déciles du revenu déclaré et du revenu disponible par unité de consommation : `published_deciles.csv` |
| I | [INSEE Première 2063](https://www.insee.fr/fr/statistiques/8600989), 7 juillet 2025, tableau complémentaire 1 | Déciles du niveau de vie avant redistribution, 2019 et 2023 : `published_growth.csv` |
| J | [INSEE, prix à la consommation, série 001759970](https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/001759970?startPeriod=2019&endPeriod=2025), 15 janvier 2026 | Moyennes de 2019 et 2023 : +12,7 % |
| K | [Service-public.gouv.fr, Chèque énergie](https://www.service-public.gouv.fr/particuliers/vosdroits/F33667), vérifié le 17 octobre 2025 | Règle, plafonds et montants de 2025 |
| L | [DREES, Minima sociaux 2022, fiche 35](https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/MINIMA22-MAJ%20Fiche%2035%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf), pages 280 et 281 | Chèque de 2021 : 5 887 100 ménages, 148 €. Ici sans l'outre-mer : 35,3 % de 769 000 ménages |
| M | [Cour des comptes, Le chèque énergie](https://www.ccomptes.fr/sites/default/files/2022-02/20220224-rapport-cheque-energie.pdf), février 2022, tableau 12, page 63 | Part de chaque dixième ayant le chèque, 2019 : résultat d'un modèle du ministère |
| N | [Sénat, rapport général n° 156](https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html), 19 novembre 2026 | Chèques envoyés en 2025 : 4,2 millions, 632 M€ ; en 2026, sans demande : 4,5 millions, 682 M€. Ménages y ayant droit : environ 5,5 millions |
| P | [Sénat, avis n° 157, tome II](https://www.senat.fr/rap/a26-157-2/a26-157-2_mono.html), 19 novembre 2026 | Chèque moyen envoyé en 2025 : 151,43 € |
| Q | [Service-public.gouv.fr, Prime « coup de pouce Véhicules particuliers électriques », F39188](https://www.service-public.gouv.fr/particuliers/vosdroits/F34014), vérifié le 20 novembre 2026 | Revenu fiscal de référence par part : celui de tout le logement, plafond du 5e décile à 16 880 € |
| S5 | [OFEV, Facteurs d'émission de CO2](https://www.bafu.admin.ch/dam/fr/sd-web/NlGIhzJ8OW0t/Faktenblatt_CO2-Emissionsfaktoren_01-2026_FR.pdf), janvier 2026, tableaux 1 et 2 | Facteurs et pouvoirs calorifiques |
| S6 | [INSEE, Revenu disponible des ménages](https://www.insee.fr/fr/statistiques/5371205?sommaire=5371304), figure 2 | 37 670 € par ménage en 2018 |
| S7 | [INSEE, Niveau de vie des personnes](https://www.insee.fr/fr/statistiques/5371207?sommaire=5371304), figure 1 | Niveau de vie moyen et limites des dixièmes de personnes, 2018 |
| S9 | [Callonnec, Gouëdard, Jolivet, Contribution climat-solidarité](https://portail.documentation.developpement-durable.gouv.fr/pub/ITMOUV00253925-fiche-technique-sur-contribution-climat-solidarite.html), mars 2019, partie 2 et tableau 3 | Montants payés en 2019 |
| S10 | [Douenne, document de travail FAERE 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf), partie 3 | Élasticités-prix de -0,45 (transport) et -0,2 (logement) |
| S12 | [Malliet, OFCE Policy brief 62](https://ife.eco/ofce/pdf/pbrief/2020/OFCEpbrief62.pdf), janvier 2020 | 176 € en moyenne (page 8) ; montants par dixième mesurés sur le graphique 6 |

**Relu à la source** pour ces populations : A à P (il n'y a pas de O), S5, S6, S7, S9, et les 176 € de S12. **Non relu** : les montants par dixième de S12 et les élasticités de S10, repris de `fr-deciles-2017`.

**Licences.** SDES : [licence ouverte](https://www.statistiques.developpement-durable.gouv.fr/mentions-legales). INSEE : [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466) pour les « fichiers téléchargeables » du site, à condition de citer « Source : Insee » et la date. La page du fichier du recensement ne donne pas de condition particulière dans ce qui a été lu.
