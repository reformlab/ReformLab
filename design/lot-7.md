# Lot 7 : refaire des études dont les données sont ouvertes

Écrit le 30 décembre 2026, après lecture des études et téléchargement de leurs données.

**Règle.** Une étude n'entre ici que si n'importe qui peut télécharger ses données, sans compte ni demande. Sinon un écart ne prouve rien : on ne sait pas s'il vient de l'outil ou des données.

**But.** La même réforme, sur les mêmes ménages, simulée par l'outil : le chiffre publié, le nôtre, l'écart et sa cause.

## Étude 1 : hausse de la taxe sur le gazole en Espagne

Tomás et al., 2023, *Energy Policy* 177, 113558, [doi](https://doi.org/10.1016/j.enpol.2023.113558), [texte en accès libre](https://zaguan.unizar.es/record/126440).

- **Données** : enquête espagnole sur les budgets des ménages 2019, 20 817 ménages, avec dépenses et litres de gazole. [Fichier de l'INE](https://www.ine.es/ftp/microdatos/epf2006/datos_2019.zip), 170 Mo, sans inscription. L'INE demande d'être cité.
- **Réforme** : le gazole des ménages taxé comme l'essence, un peu plus de 9 c€/l, soit 8,7 % de hausse du prix. Les ménages réduisent leur consommation (élasticité -0,201). Trois variantes rendent la recette : 166 € aux dixièmes 1 à 4, 95 € aux dixièmes 1 à 7, 178 € aux ménages ruraux ou vulnérables.

**Fait** : l'outil lit l'enquête comme la table de n'importe quel utilisateur, range les ménages, calcule la taxe et la reverse. Les pertes par dixième sont à 5 % près, les indices d'inégalité à 0,006 près. Chiffres et écarts, dont ceux qui restent sans explication : [`validation/`](../validation/README.md).

Aucune fonction n'a été ajoutée pour cela. La hausse du prix s'écrit comme une taxe carbone (la table n'a pas d'autre carburant que le gazole), la réaction des ménages comme une variante avec sa source, l'aide aux premiers dixièmes comme un dividende progressif. L'étude classe les ménages selon leur dépense : la colonne `income` de la table contient donc la dépense.

Non refait : l'aide aux ménages ruraux ou vulnérables, car l'outil ne verse un dividende que par dixième.

## Étude 2 : choix du chauffage en Californie, pour le logit

Exercice publié de Kenneth Train et Yves Croissant, [bibliothèque R `mlogit`](https://cran.r-project.org/package=mlogit).

- **Données** : 900 maisons, cinq chauffages, coût d'achat et coût annuel de chacun. Dans la bibliothèque, licence GPL 2 ou suivante.
- **Réforme** : une aide de 10 % sur le prix des pompes à chaleur.

**Fait** : `investment/logit.py` redonne les huit chiffres publiés, et un test le vérifie ([résultat](../validation/heating_california/result.md)).

C'est le calcul de `investment/logit.py` : des constantes calées sur les parts observées, une sensibilité au coût, puis un coût qui change. Cela valide la formule, pas les valeurs françaises de `investment.json`.

## Étude suivante possible

Gago et al., 2021, taxes sur les transports en Espagne, [doi](https://doi.org/10.7866/hpe-rpe.21.3.5) : à lire, et vérifier que l'enquête de l'INE suffit.

## Écartées, faute de données ouvertes

- Bureau 2011 : panel Parc Auto de TNS-Sofres, privé.
- Berry 2018 : enquête Phébus, aucun fichier libre trouvé.
- Douenne 2020 : enquêtes Budget de famille et transports de l'Insee. Aucun fichier libre de Budget de famille trouvé.
- Fremstad et Paul 2019, États-Unis : l'enquête est publique, mais son site refuse les téléchargements automatiques.

## Ce qui serait utile à un utilisateur

L'étude espagnole passe par l'API Python. Depuis l'écran, on ne peut pas encore :

- choisir l'élasticité des ménages : elle vient du fichier `sensitivity.json` de la population, qu'une table envoyée n'a pas ;
- verser une aide d'un montant fixe, ou à un groupe de ménages autre qu'un dixième.

## Règles

- Chaque étude garde sa trace dans `validation/` : script, empreinte des données, chiffre publié, le nôtre, écart. Un test dans `tests/acceptance/` la relit ; l'enquête espagnole se télécharge dans `check.sh full`.
- Ne rien régler pour se rapprocher d'une étude.
- La page publique de validation montre aussi les mauvais écarts.
