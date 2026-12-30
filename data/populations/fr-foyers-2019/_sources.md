# fr-foyers-2019 : sources, méthode et comparaison

Les **foyers fiscaux** de France en 2019, outre-mer compris : 153 706 types, avec leur situation de famille, leurs enfants et leurs revenus. Faits pour les réformes de l'impôt sur le revenu, sans aucun fichier fiscal individuel. OpenFisca calcule l'impôt de chaque ligne.

- **Un foyer fiscal n'est pas un ménage.** Deux concubins comptent deux fois. Un étudiant déclaré par ses parents ne compte pas.
- **`income` est le revenu fiscal de référence**, pas un revenu disponible. Il n'y a ni prestations ni crédits d'impôt.

Refaire la population : `uv run python examples/populations/fr_foyers_2019.py`, quatre minutes, sans réseau. Refaire `census_2020.csv` : `uv run python examples/populations/census_2020_tax_households.py`, qui télécharge 532 Mo.

Données consultées le 30 décembre 2026. `recipe.json` donne chaque source, étape, hypothèse et contrôle.

## Comparaison avec les chiffres publiés

La baisse de l'impôt sur le revenu de 2020, sur les revenus de 2019. Tolérances écrites avant le premier calcul. **En gras, hors tolérance.** Le détail, avec les dixièmes : [`validation/income_tax_2020/result.md`](../../../validation/income_tax_2020/result.md).

| | Publié | Sans réductions d'impôt | La population | Écart | Tolérance |
| --- | --- | --- | --- | --- | --- |
| Coût (S) | 5 040 M€ | **5 573 M€** | 5 502 M€ | +9,2 % | 10 % |
| Foyers gagnants (S) | 16,88 M | 18,25 M | 17,91 M | +6,1 % | 10 % |
| Gain moyen d'un gagnant (S) | 303 € | 306 € | 307 € | +1,5 % | 10 % |
| Foyers imposés, loi de 2019 (I) | 19,60 M | 19,55 M | 19,31 M | -1,5 % | 10 % |
| Impôt, loi de 2019 (I) | 76,9 Md€ | **98,5 Md€** | **95,7 Md€** | **+24 %** | 10 % |

- **Coût : juste dedans, donc peu solide.** Il passe grâce aux réductions d'impôt, ajoutées en une seule fois : sources et méthode étaient écrites avant le calcul. Il reste trop haut. D'autres réductions manquent, qui le feraient baisser.
- **Impôt de 2019 : comparaison mal posée.** Le nôtre est avant crédits d'impôt, le publié après. Personne n'a montré ici que l'écart entier vient de là.
- **Foyers imposés : accord en partie trompeur**, pour la même raison. Sans crédits, nous devrions en trouver plus.
- **81 000 foyers perdent**, 64 € au plus, dont 71 000 plus d'un euro. Un impôt de 61 € ou moins n'est pas demandé, et la réforme leur fait passer ce seuil. L'Insee n'en trouve aucun.
- **L'Insee** ([France portrait social 2022](https://www.insee.fr/fr/statistiques/6535299), page 91) estime le coût à 5 390 M€ pour les ménages ordinaires de métropole. Les deux chiffres officiels diffèrent donc de 7 %.

**Ce que cette comparaison prouve, et ne prouve pas.** Les nombres de foyers, les revenus et les situations sont ceux des publications par construction : les retrouver ne prouve rien. L'impôt publié n'a jamais servi à construire. L'accord vaut pour une réforme du milieu de l'échelle. Une réforme des familles aisées dépendrait surtout de nos hypothèses.

## Fourchette

Une hypothèse change à la fois, et toute la population est refaite : un fichier par variante (`sensitivity.json`). C'est une plage de sensibilité, pas un intervalle de confiance.

| Variante | Coût | Gagnants |
| --- | --- | --- |
| Valeur centrale | 5 502 M€ | 17,91 M |
| Mêmes revenus par unité de consommation dans tous les types de ménage | 5 183 M€ | 17,64 M |
| Aucun revenu du capital au taux forfaitaire | 5 412 M€ | 17,98 M |
| Deux fois plus de revenus du capital au taux forfaitaire | 5 558 M€ | 17,75 M |
| Ni réductions d'impôt, ni outre-mer | 5 573 M€ | 18,25 M |

**Le chiffre du Gouvernement, 5 040 M€, est sous la fourchette.** La variante la plus proche n'est pas retenue : elle ignore une donnée publiée.

## Méthode

1. **Qui déclare avec qui** (C). Un couple marié ou pacsé est un foyer, deux concubins en font deux et les enfants vont avec le premier. Un enfant de 18 ans ou moins en janvier 2020 est déclaré par ses parents, et peut l'être jusqu'à 21 ans, ou 25 ans s'il étudie. Avant tout calage : 37,9 millions de foyers contre 39,3 publiés, et 12,5 millions de couples contre 13,05.
2. **Quels revenus** (F). Les déciles de chaque type de ménage donnent sa part dans des cases de 250 €. Au-dessus de 100 000 €, chaque type est réparti comme l'ensemble (I).
3. **Quels salaires ou pensions** (O). Ceux qui donnent ce revenu après les abattements de la loi.
4. **Calage.** Les poids les plus proches du départ qui donnent à la fois les totaux de I (foyers et revenus par tranche, foyers avec salaires, avec pensions) et de D (couples, veufs, enfants, majeurs rattachés, demi-parts, garde alternée).
5. **Réductions d'impôt et outre-mer** (D, G, I). Chaque ligne est coupée : sans réduction, avec un don, avec un hébergement en établissement, et outre-mer. Personne n'en cumule deux.

**La finesse des cases a changé après coup.** Avec des cases de 500 €, choisies d'abord pour la mémoire, le gain du 3e dixième sortait de la tolérance (280 € contre 232). À 250 et à 125 €, il est de 246 et 247 € : l'écart venait de la grille. Le coût n'a presque pas bougé (5 508, 5 502 et 5 509 M€), et l'écart sur les gagnants a augmenté.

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
- Dons : 4,05 millions de foyers imposés, contre environ 3,55 dans G (75 %, page 8, de 4,736 millions, page 4).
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
| O | [OpenFisca-France](https://github.com/openfisca/openfisca-france) 175.0.18 | Abattements et réductions d'impôt de la loi |
| S | [Sénat, rapport général n° 140 (2019-2020)](https://www.senat.fr/rap/l19-140-21-1/l19-140-21-1_mono.html), tome II, article 2 | Chiffres du Gouvernement, pour comparer seulement |

**Licences.** INSEE : [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466), à condition de citer « Source : Insee » et la date. Ircom : Licence Ouverte. **Déclarations 2042 : aucune licence n'est donnée pour ce fichier.** Le portail data.economie.gouv.fr écrit en bas de page : « Sauf indication contraire, tout le contenu de ce site est disponible sous Licence Ouverte 2.0 ». Recherches & Solidarités : aucune licence trouvée, douze nombres sont repris.
