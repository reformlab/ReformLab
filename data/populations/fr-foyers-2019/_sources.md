# fr-foyers-2019 : sources, méthode et comparaison

Les **foyers fiscaux** de France en 2019, outre-mer compris : 153 761 types, avec leur situation de famille, leurs enfants et leurs revenus. Faits pour les réformes de l'impôt sur le revenu, sans aucun fichier fiscal individuel. OpenFisca calcule l'impôt de chaque ligne.

- **Un foyer fiscal n'est pas un ménage.** Deux concubins comptent deux fois. Un étudiant déclaré par ses parents ne compte pas.
- **`income` est le revenu fiscal de référence**, pas un revenu disponible. Il n'y a ni prestations ni crédits d'impôt.

Refaire la population : `uv run python examples/populations/fr_foyers_2019.py`, environ une minute, sans réseau. Refaire `census_2020.csv` : `uv run python examples/populations/census_2020_tax_households.py`, qui télécharge 532 Mo.

Données consultées le 30 décembre 2026. `recipe.json` donne chaque source, étape, hypothèse et contrôle.

## Comparaison avec les chiffres publiés

**ReformLab applique exactement la loi : les neuf familles du rapport du Sénat sont retrouvées à un euro près. Sur des foyers fiscaux reconstruits avec des données ouvertes, il donne le bon ordre de grandeur et la bonne répartition de la baisse de 2020, avec un coût 9 % au-dessus du chiffrage officiel. Cela ne valide ni le niveau de l'impôt (+25 %), ni les réformes qui visent les hauts revenus ou les familles nombreuses.**

La baisse de l'impôt sur le revenu de 2020, sur les revenus de 2019. Tolérances écrites avant le premier calcul. **En gras, hors tolérance.** Le détail, avec les dixièmes : [`validation/income_tax_2020/result.md`](../../../validation/income_tax_2020/result.md).

| | Publié | Sans réductions d'impôt | La population | Écart | Tolérance |
| --- | --- | --- | --- | --- | --- |
| Coût (S) | 5 040 M€ | **5 585 M€** | 5 513 M€ | +9,4 % | 10 % |
| Foyers gagnants (S) | 16,88 M | 18,29 M | 17,94 M | +6,3 % | 10 % |
| Gain moyen d'un gagnant (S) | 303 € | 306 € | 307 € | +1,5 % | 10 % |
| Impôt, loi de 2019 (I) | 76,9 Md€ | **98,6 Md€** | **95,8 Md€** | **+25 %** | 10 % |
| Foyers imposés sous 15 000 € (I) | 1,34 M | **0** | **0** | **-100 %** | 10 % |
| Foyers imposés de 30 000 à 50 000 € (I) | 5,66 M | **7,07 M** | **7,07 M** | **+25 %** | 10 % |

- **Coût : juste dedans, donc peu solide.** Il passe grâce à deux réductions, l'hébergement en établissement (-34 M€) et l'outre-mer (-36 M€). Leur répartition par revenu et par famille est une hypothèse. Sans l'une ou l'autre, l'écart est de 10,1 %, sans les deux de 10,8 % : hors tolérance. Les dons (-1,6 M€) et l'école (-0,4 M€) ne comptent presque pas.
- **Ces réductions ne pouvaient que faire baisser le coût.** Elles ont été ajoutées en un seul essai, sources et méthode écrites avant, alors que le journal disait qu'aucune correction ne serait plus faite : voir [`design/lot-9.md`](../../../design/lot-9.md).
- **Impôt de 2019 : l'écart n'est pas expliqué.** Le nôtre est avant crédits d'impôt, le publié après. Sur 18,9 Md€ d'écart, 9,1 viennent des revenus au-dessus de 100 000 € (43,3 contre 34,2). Il faudrait environ 10 000 € de crédits pour chacun de ces foyers, et rien ne le prouve. Notre impôt comprend aussi environ 1,0 Md€ de contribution sur les hauts revenus : nous ne savons pas si le chiffre publié la comprend.
- **Nombre de foyers imposés : le total trompe.** Il est juste à 1,3 % près (19,35 M contre 19,60), parce que les deux erreurs du tableau se compensent.
- **Les 82 000 perdants de la baisse de 2020, telle qu'elle a été votée, sont un artefact**, pas un effet de la réforme. Avec une autre réforme, les perdants peuvent être réels. Ici, tous les foyers d'une tranche ont un peu de revenus du capital au taux forfaitaire (`fr_foyers_2019.py`). En vrai, 9,3 millions de foyers déclarent des intérêts et 8,9 des dividendes (D, cases 2TR et 2DC), sur 39,3. Sans ces revenus, personne ne perd plus d'un euro. L'Insee n'en trouve aucun.
- **Gagnants par dixième** : les bornes de revenu par part sont de 0,6 à 3,7 % au-dessus de celles du Sénat. Elles n'ont servi à rien construire.
- **L'Insee** ([France portrait social 2022](https://www.insee.fr/fr/statistiques/6535299), page 89, figure 1) donne 5 390 M€. Ce n'est pas le même calcul que le Gouvernement : ménages ordinaires de métropole, revenus de 2019 portés à 2021. L'écart de 7 % entre les deux mêle l'année et le champ.

**Ce que cette comparaison montre, et ne montre pas.** Les nombres de foyers, les revenus et les situations sont ceux des publications par construction : les retrouver ne prouve rien. L'impôt publié n'a jamais servi à construire. L'accord vaut pour une réforme du milieu de l'échelle. Une réforme des familles aisées dépendrait surtout de nos hypothèses.

## Fourchette

Une hypothèse change à la fois, et toute la population est refaite : un fichier par variante (`sensitivity.json`). C'est une plage de sensibilité, pas un intervalle de confiance.

| Variante | Coût | Gagnants |
| --- | --- | --- |
| Valeur centrale | 5 513 M€ | 17,94 M |
| Mêmes revenus par unité de consommation dans tous les types de ménage | 5 194 M€ | 17,69 M |
| Aucun revenu du capital au taux forfaitaire | 5 427 M€ | 18,02 M |
| Deux fois plus de revenus du capital au taux forfaitaire | 5 570 M€ | 17,78 M |
| Ni réductions d'impôt, ni outre-mer | 5 585 M€ | 18,29 M |

**Le chiffre du Gouvernement, 5 040 M€, est sous la fourchette.** La variante la plus proche n'est pas retenue : elle ignore une donnée publiée.

## Méthode

1. **Qui déclare avec qui** (C). Un couple marié ou pacsé est un foyer, deux concubins en font deux et les enfants vont avec le premier. Un enfant de 18 ans ou moins en janvier 2020 est déclaré par ses parents, et peut l'être jusqu'à 21 ans, ou 25 ans s'il étudie. Avant tout calage : 37,9 millions de foyers contre 39,3 publiés, et 12,5 millions de couples contre 13,05.
2. **Quels revenus** (F). Les déciles de chaque type de ménage donnent sa part dans des cases de 250 €. Au-dessus de 100 000 €, chaque type est réparti comme l'ensemble (I).
3. **Quels salaires ou pensions** (O). Ceux qui donnent ce revenu après les abattements de la loi.
4. **Calage.** Les poids les plus proches du départ qui donnent à la fois les totaux de I (foyers et revenus par tranche, foyers avec salaires, avec pensions) et de D (couples, veufs, enfants, majeurs rattachés, demi-parts, garde alternée).
5. **Réductions d'impôt et outre-mer** (D, G, I). Chaque ligne est coupée : sans réduction, avec un don, avec un hébergement en établissement, et outre-mer. Personne n'en cumule deux.

**La finesse des cases a changé après coup.** Avec des cases de 500 €, choisies d'abord pour la mémoire, le gain du 3e dixième sortait de la tolérance (280 € contre 232). À 250 et à 125 €, il est de 246 et 247 € : l'écart venait de la grille. Le coût n'a presque pas bougé (5 508, 5 502 et 5 509 M€), et l'écart sur les gagnants a augmenté. Ces chiffres sont ceux du choix, avec OpenFisca-France 175.0.18. Avec la version 177.1.10 et des cases de 500, 250 et 125 €, le gain est de 277, 245 et 253 €, et le coût de 5 517, 5 513 et 5 514 M€ : 500 € passerait de justesse, à +19,6 %.

| Fichier | Contenu |
| --- | --- |
| `data.parquet` | un type de foyer par ligne |
| `same_incomes`, `no_flat_tax_income`, `twice_flat_tax_income`, `no_reductions` (`.parquet`) | la même population avec une autre hypothèse |
| `census_2020.csv` | C, compté par type de foyer |
| `published_by_income.csv`, `published_overseas.csv` | I, par tranche de revenu |
| `published_declarations.csv` | D, les cases utilisées |
| `published_deciles.csv` | F |
| `published_gifts.csv` | G, tableau 4 |
| `published_results.csv` | chiffres comparés et tolérances. Le lien vers S, I et l'Insee (N) est dans cette page |

## Limites

- **Revenu et famille ne sont jamais observés ensemble.** Aucune source ouverte trouvée ne croise nombre d'enfants et haut revenu.
- Demi-parts, établissement et enfants scolarisés sont aussi fréquents à tous les revenus. C'est une hypothèse, sans source.
- Un foyer a des salaires ou des pensions, jamais les deux. Indépendants, loyers et chômage sont comptés comme des salaires.
- Dons : 4,06 millions de foyers imposés, contre environ 3,55 dans G (75 %, page 8, de 4,736 millions, page 4).
- Absents, faute de source par revenu : investissement locatif, parts de petites entreprises, prestations compensatoires, crédits d'impôt.
- L'adresse de D produit le fichier à la demande : son empreinte peut changer sans que les chiffres changent. L'Ircom national est un ancien `.xls`, converti avec LibreOffice.

## Sources

| | Référence | Données utilisées |
| --- | --- | --- |
| C | [INSEE, recensement de la population 2020](https://www.insee.fr/fr/statistiques/7706119), individus localisés au canton-ou-ville, 24 octobre 2023 | Qui vit avec qui, activité, âge |
| I | [DGFiP, Ircom](https://www.data.gouv.fr/datasets/limpot-sur-le-revenu-par-collectivite-territoriale-ircom), revenus de 2019 | 39 331 689 foyers et leur revenu par tranche ; communes d'outre-mer |
| D | [DGFiP, déclarations nationales](https://www.data.gouv.fr/datasets/limpot-sur-le-revenu-les-declarations-nationales), formulaire 2042, revenus de 2019 | Situations, enfants, demi-parts, revenus du capital, établissement, enfants scolarisés |
| F | [INSEE, Filosofi 2019](https://www.insee.fr/fr/statistiques/6036907) | Neuf déciles du revenu déclaré par unité de consommation, par type de ménage |
| G | [Recherches & Solidarités, La générosité des Français](https://www.carenews.com/sites/default/files/2021-01/La-generosite-17-11-2020.pdf), 17 novembre 2020 | Tableau 4, page 8 : donateurs et don moyen des foyers imposés |
| O | [OpenFisca-France](https://github.com/openfisca/openfisca-france) 177.1.10 | Abattements et réductions d'impôt de la loi |
| S | [Sénat, rapport général n° 140 (2019-2020)](https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html), tome II, article 2 | Chiffres du Gouvernement, pour comparer seulement |

**Licences.** INSEE : [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466), à condition de citer « Source : Insee » et la date. Ircom : Licence Ouverte. **Déclarations 2042 : aucune licence n'est donnée pour ce fichier.** Le portail data.economie.gouv.fr écrit en bas de page : « Sauf indication contraire, tout le contenu de ce site est disponible sous Licence Ouverte 2.0 ». Recherches & Solidarités : aucune licence trouvée, douze nombres sont repris.
