# Lot 9 : une réforme fiscale hors environnement

Écrit le 30 décembre 2026. Le serveur, la population et l'écran existent.

**But.** Montrer que l'outil n'est pas lié au carbone : une réforme de l'impôt sur le revenu, calculée par OpenFisca, comparée à un chiffrage officiel.

**Résultat.** ReformLab applique exactement la loi : les neuf familles du rapport du Sénat sont retrouvées à un euro près. Sur des foyers fiscaux reconstruits avec des données ouvertes, il donne le bon ordre de grandeur et la bonne répartition de la baisse de 2020, avec un coût 9 % au-dessus du chiffrage officiel. Cela ne valide ni le niveau de l'impôt (+25 %), ni les réformes qui visent les hauts revenus ou les familles nombreuses. L'écart sur le coût est juste sous la tolérance de 10 %, écrite avant le premier calcul.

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

- Son chiffrage est détaillé : coût, trois composantes, gagnants, gain par dixième, neuf familles. On peut être contredit en beaucoup de points.
- Elle dépend du revenu et de la situation de famille, que des sources ouvertes donnent.

Écartées :

- **Plafond du quotient familial** (2013 et 2014) : aucune source ouverte trouvée ne croise nombre d'enfants et haut revenu. Il n'est pas non plus dans la liste des paramètres modifiables.
- **Tranche à 5,5 %** (2015) : chiffrage retrouvé de seconde main seulement.
- **Prime d'activité, RSA, allocations** : il faut des revenus mensuels et le non-recours.
- **Comparer les lois de 2019 et de 2020 telles quelles** : cela mélange la réforme et l'indexation.

## Comment c'est calculé

« Comparé à » veut dire : mêmes foyers, mêmes revenus, deux calculs d'OpenFisca, la loi de l'année puis la même avec les changements. Personne ne change de comportement.

La grandeur est l'impôt **recouvré** : moins de 61 € ne sont pas demandés. Les crédits d'impôt n'y sont pas : ils sont remboursés même sans impôt, donc une réforme du barème ne change pas ce qu'ils rapportent.

| Choix | Raison |
| --- | --- |
| Une table, une ligne par foyer fiscal | Les personnes se déduisent de la ligne. Un second fichier ne servait à rien |
| Une courte liste de paramètres (`templates/tax_benefit.py`) | OpenFisca en a des milliers. Seuls ceux dont la population montre l'effet sont là |
| L'année 2019 seulement | La population a les revenus de 2019 |
| Une réforme fiscale est simulée seule | Ses effets ne s'ajoutent pas à ceux d'une taxe sur d'autres unités |
| La fourchette refait la population | Une hypothèse sur les revenus change tous les poids : un facteur ne suffit pas |

Sources, méthode, hypothèses, écarts et limites de la population : [`_sources.md`](../data/populations/fr-foyers-2019/_sources.md). Comparaison complète : [`result.md`](../validation/income_tax_2020/result.md) et [écarts commentés](../validation/README.md).

## Ce que l'écran montre

- **Deux points de départ** : la baisse de 2020 déjà remplie, ou la loi à changer. La liste des douze valeurs, leurs unités et leurs limites viennent du serveur (`parameters` dans `/api/templates`). `ParametersForm.tsx` ne connaît rien d'autre, et sert à toute politique qui donne une telle liste.
- **Ce qui serait refusé est dit avant le clic** : la réforme se simule seule, pour 2019, sur des foyers fiscaux.
- **Une réforme garde son nom et sa source tant qu'elle a exactement les valeurs du texte.** Une valeur changée, et elle devient « Réforme de l'impôt sur le revenu », sans source.
- **Le chiffrage officiel n'est cité que pour ces valeurs exactes** et la population livrée : « Chiffrage officiel : 5,04 Md€, hors de la fourchette. Ce résultat le dépasse de 9 %. ». Sinon l'écran dit « non vérifié ».
- **Le niveau de l'impôt n'est pas montré**, puisqu'il est 25 % au-dessus de l'impôt publié. Seuls le sont le coût, les gagnants, les perdants et les gains. L'écart est dit à l'étape 2, sous « Avant de l'utiliser » : il fausse surtout une réforme qui vise les hauts revenus.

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
| Retour aux cases de 250 € | 5 502 M€ | +9,2 % |
| **OpenFisca-France 177.1.10 au lieu de 175.0.18** | **5 513 M€** | **+9,4 %** |

**Un essai de plus que prévu.** Avant les réductions d'impôt, le journal disait : « Aucune autre correction ne sera faite pour réduire l'écart ». L'essai a été fait quand même, parce qu'une partie connue de la loi manquait : un impôt déjà effacé par une réduction ne peut plus baisser. Il ne pouvait donc que réduire le coût, et passer sous 10 % ne confirme rien. Sources et méthode étaient écrites avant, le premier résultat a été gardé.

**Tout vient de deux réductions.** Hébergement en établissement (-34 M€) et outre-mer (-36 M€), dont la répartition par revenu et par famille est une hypothèse. Sans l'une ou l'autre, l'écart est de 10,1 %, sans les deux de 10,8 % : hors tolérance. Dons (-1,6 M€) et école (-0,4 M€) ne changent rien.

Le retour aux cases de 250 € est venu après avoir vu un dixième hors tolérance avec des cases de 500 €. Il est gardé parce que 250 et 125 € donnaient le même résultat, et 500 € non.

**La nouvelle version d'OpenFisca éloigne du chiffre publié, et elle est gardée.** Elle double l'abattement des couples dont les deux membres ont plus de 65 ans, ce que l'ancienne oubliait. La [brochure pratique 2020 de la DGFiP](https://data.economie.gouv.fr/api/v2/catalog/datasets/ir-declarations-2042-nat/attachments/brochure_revenus_2019_pdf) l'écrit page 328 : « L'abattement est doublé si vous êtes tous les deux âgés de plus de 65 ans ou invalides ». Tout l'écart vient de là, par les poids des foyers, calés de nouveau sur les revenus publiés : dans ces deux lois, l'abattement doublé ne change l'impôt d'aucun couple. Elle arrondit aussi à l'euro la décote et la contribution sur les hauts revenus : 2 € au plus par foyer.

## Ce qui tromperait un lecteur

- **Lire « foyer fiscal » comme « ménage ».**
- **Lire `income` comme un revenu disponible.** C'est le revenu fiscal de référence.
- **Croire que l'accord vaut pour toute réforme.** Celle-ci touche le milieu de l'échelle. Pour les familles aisées, tout dépendrait de nos hypothèses.
- **Croire aux perdants de la baisse de 2020, telle qu'elle a été votée.** Les 82 000 affichés viennent des revenus du capital, donnés à tous les foyers d'une tranche. Avec une autre réforme, les perdants peuvent être réels. Exemple, la même baisse avec un premier taux de 12 % au lieu de 11 % : une personne seule qui a de 30 000 à 60 000 € de revenu imposable paie 30 € de plus que sous la loi en vigueur. La population dit les deux dans ses avertissements.
- **Croire que l'impôt de 2019 est bon.** Le nombre de foyers imposés ne l'est que par deux erreurs qui se compensent, et la moitié de l'écart sur l'impôt vient des revenus au-dessus de 100 000 €.
- **Prendre la fourchette pour une garantie.** De 5 194 à 5 585 M€, elle ne contient pas le chiffre du Gouvernement.
- **Prendre le calage pour une preuve.** Seuls les neuf familles, le coût, les gagnants et les gains prouvent quelque chose.

## Hors du lot

Prestations. Crédits d'impôt. Réformes du capital : son montant par tranche est une hypothèse. Comportements. Années suivantes. Retour aux ménages et à leur niveau de vie : rien ne prouve encore que cela marche.
