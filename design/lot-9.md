# Lot 9 : une réforme fiscale hors environnement

Écrit le 30 décembre 2026. Le serveur et la population existent. L'écran reste à faire.

**But.** Montrer que l'outil n'est pas lié au carbone : une réforme de l'impôt sur le revenu, calculée par OpenFisca, comparée à un chiffrage officiel.

**Résultat.** Gagnants, gain moyen et gain par dixième sont retrouvés. Le coût est 9,2 % trop haut, juste sous la tolérance de 10 % écrite avant le premier calcul. L'impôt de 2019 est hors tolérance (+24 %).

## La réforme choisie

La baisse de l'impôt sur le revenu de la loi de finances pour 2020, article 2, sur les revenus de 2019.

| Paramètre | Avant | Après |
| --- | --- | --- |
| Taux de la première tranche | 14 % | 11 % |
| Entrée dans la tranche à 30 % | 27 794 € | 25 659 € |
| Entrée dans la tranche à 41 % | 74 517 € | 73 369 € |
| Décote, personne seule et couple | 1 208 € et 1 990 € | 777 € et 1 286 € |
| Pente de la décote | 75 % | 45,25 % |
| Réduction de 20 % pour revenus modestes | oui | supprimée |

- Son chiffrage est détaillé : coût, trois composantes, gagnants, gain par dixième, sept familles. On peut être contredit en beaucoup de points.
- Elle dépend du revenu et de la situation de famille, que des sources ouvertes donnent.

Écartées :

- **Plafond du quotient familial** (2013 et 2014) : aucune source ouverte trouvée ne croise nombre d'enfants et haut revenu. Il n'est pas non plus dans la liste des paramètres modifiables.
- **Tranche à 5,5 %** (2015) : chiffrage retrouvé de seconde main seulement.
- **Prime d'activité, RSA, allocations** : il faut des revenus mensuels et le non-recours.
- **Comparer les lois de 2019 et de 2020 telles quelles** : cela mélange la réforme et l'indexation.

## Comment c'est calculé

« Comparé à » veut dire : mêmes foyers, mêmes revenus, deux calculs d'OpenFisca, la loi de l'année puis la même avec les changements. Personne ne change de comportement.

La grandeur est l'impôt **recouvré** : 61 € ou moins ne sont pas demandés. Les crédits d'impôt n'y sont pas : ils sont remboursés même sans impôt, donc une réforme du barème ne change pas ce qu'ils rapportent.

| Choix | Raison |
| --- | --- |
| Une table, une ligne par foyer fiscal | Les personnes se déduisent de la ligne. Un second fichier ne servait à rien |
| Une courte liste de paramètres (`templates/tax_benefit.py`) | OpenFisca en a des milliers. Seuls ceux dont la population montre l'effet sont là |
| L'année 2019 seulement | La population a les revenus de 2019 |
| Une réforme fiscale est simulée seule | Ses effets ne s'ajoutent pas à ceux d'une taxe sur d'autres unités |
| La fourchette refait la population | Une hypothèse sur les revenus change tous les poids : un facteur ne suffit pas |

Sources, méthode, hypothèses, écarts et limites de la population : [`_sources.md`](../data/populations/fr-foyers-2019/_sources.md). Comparaison complète : [`result.md`](../validation/income_tax_2020/result.md) et [écarts commentés](../validation/README.md).

## Le coût, passage par passage

Aucune tolérance n'a bougé.

| | Coût | Écart |
| --- | --- | --- |
| Premier calcul, **non valable** : le calage n'avait pas convergé | 7 081 M€ | +40,5 % |
| Premier résultat valable | 5 514 M€ | +9,4 % |
| Trois erreurs corrigées, liste arrêtée avant d'en voir l'effet | 5 593 M€ | +11,0 % |
| Cases de revenu de 250 € | 5 585 M€ | +10,8 % |
| Code du dépôt, sans réductions d'impôt | 5 573 M€ | +10,6 % |
| Réductions d'impôt et outre-mer, un seul essai (cases de 500 €) | 5 508 M€ | +9,3 % |
| **Retour aux cases de 250 €** | **5 502 M€** | **+9,2 %** |

Le dernier changement est venu après avoir vu un dixième hors tolérance avec des cases de 500 €. Il est gardé parce que 250 et 125 € donnent le même résultat, et 500 € non.

## Ce qui tromperait un lecteur

- **Lire « foyer fiscal » comme « ménage ».**
- **Lire `income` comme un revenu disponible.** C'est le revenu fiscal de référence.
- **Croire que l'accord vaut pour toute réforme.** Celle-ci touche le milieu de l'échelle. Pour les familles aisées, tout dépendrait de nos hypothèses.
- **Prendre la fourchette pour une garantie.** De 5 183 à 5 573 M€, elle ne contient pas le chiffre du Gouvernement.
- **Prendre le calage pour une preuve.** Seuls les sept familles, le coût, les gagnants et les gains prouvent quelque chose.

## Hors du lot

Prestations. Crédits d'impôt. Réformes du capital : son montant par tranche est une hypothèse. Comportements. Années suivantes. Retour aux ménages et à leur niveau de vie : rien ne prouve encore que cela marche.
