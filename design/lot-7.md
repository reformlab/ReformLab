# Lot 7 : refaire des études dont les données sont ouvertes

Écrit le 30 décembre 2026, après lecture des études et téléchargement de leurs données.

**Règle.** Une étude n'entre ici que si n'importe qui peut télécharger ses données, sans compte ni demande. Sinon un écart ne prouve rien : on ne sait pas s'il vient de l'outil ou des données.

**But.** La même réforme, sur les mêmes ménages, simulée par l'outil : le chiffre publié, le nôtre, l'écart et sa cause.

## Étude 1 : hausse de la taxe sur le gazole en Espagne

Tomás et al., 2023, *Energy Policy* 177, 113558, [doi](https://doi.org/10.1016/j.enpol.2023.113558), [texte en accès libre](https://zaguan.unizar.es/record/126440).

- **Données** : enquête espagnole sur les budgets des ménages 2019, 20 817 ménages, avec dépenses et litres de gazole. [Fichier de l'INE](https://www.ine.es/ftp/microdatos/epf2006/datos_2019.zip), 86 Mo, sans inscription. L'INE demande d'être cité.
- **Réforme** : le gazole des ménages taxé comme l'essence, un peu plus de 9 c€/l, soit 8,7 % de hausse du prix. Les ménages réduisent leur consommation (élasticité -0,201). Trois variantes rendent la recette : 166 € aux dixièmes 1 à 4, 95 € aux dixièmes 1 à 7, 178 € aux ménages ruraux ou vulnérables.

Essai fait hors de l'outil, avec ce seul fichier :

| | Publié | Refait |
| --- | --- | --- |
| Indice de Gini de la dépense des ménages | 0,313 | 0,3125 |
| Perte, % de la dépense, dixième 1 | environ 0,13 | 0,13 |
| Dixième 4 | environ 0,19 | 0,18 |
| Dixième 10 | environ 0,11 | 0,11 |

Les pertes publiées sont lues sur la figure 4, donc approchées ; le tableau S.1 du supplément n'a pas été trouvé en accès libre.

**Écarts à expliquer.** Recette publiée : 1,242 Md€, TVA comprise. L'étude prend les litres nationaux du CORES, le fichier en donne 10,3 milliards. La hausse de dépense de gazole publiée est de 4,8 %, le calcul direct donne 6,8 %. L'indice de Palma ne retombe pas (0,886 publié, 1,15 calculé), sans doute une autre définition : à vérifier.

## Étude 2 : choix du chauffage en Californie, pour le logit

Exercice publié de Kenneth Train et Yves Croissant, [bibliothèque R `mlogit`](https://cran.r-project.org/package=mlogit).

- **Données** : 900 maisons, cinq chauffages, coût d'achat et coût annuel de chacun. Dans la bibliothèque, licence GPL 2 ou suivante.
- **Réforme** : une aide de 10 % sur le prix des pompes à chaleur.

| | Publié | Refait |
| --- | --- | --- |
| Part du gaz central prédite sans constantes | 51,695 % | 51,696 % |
| Pompes à chaleur avant l'aide | 5,55 % | 5,556 % |
| Pompes à chaleur avec l'aide | 6,45 % | 6,446 % |

C'est le calcul de `investment/logit.py` : des constantes calées sur les parts observées, une sensibilité au coût, puis un coût qui change. Le test passe par ce module, pas par une copie. Il valide la formule, pas les valeurs françaises de `investment.json`.

## Étude suivante possible

Gago et al., 2021, taxes sur les transports en Espagne, [doi](https://doi.org/10.7866/hpe-rpe.21.3.5) : à lire, et vérifier que l'enquête de l'INE suffit.

## Écartées, faute de données ouvertes

- Bureau 2011 : panel Parc Auto de TNS-Sofres, privé.
- Berry 2018 : enquête Phébus, aucun fichier libre trouvé.
- Douenne 2020 : enquêtes Budget de famille et transports de l'Insee. Aucun fichier libre de Budget de famille trouvé.
- Fremstad et Paul 2019, États-Unis : l'enquête est publique, mais son site refuse les téléchargements automatiques.

## Ce qu'il manque à l'outil

- Lire l'enquête espagnole comme les données de n'importe quel utilisateur : une recette du lot 6. Cela prouve aussi que l'outil n'est pas lié à la France.
- Ranger les ménages selon leur dépense, et comparer à la dépense.
- Choisir l'élasticité des ménages au lieu d'une variante fixe.
- Verser une aide aux dixièmes choisis, et à un groupe de ménages.

## Règles

- Un test par étude dans `tests/acceptance/`. Les 900 maisons tiennent dans le dépôt ; l'enquête espagnole se télécharge dans `check.sh full`.
- Ne rien régler pour se rapprocher d'une étude.
- La page publique de validation montre aussi les mauvais écarts.
