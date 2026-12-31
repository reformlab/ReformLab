# fr-families-2019 : sources, méthode et comparaison

100 000 familles de France métropolitaine avec un enfant de moins de 21 ans, une par ligne. Chacune en représente 84, soit 8 376 400 en tout. Table faite pour les prestations familiales de 2019.

- **Ce n'est pas une table de ménages.** Les logements sans enfant n'y sont pas. Une taxe carbone, un chèque énergie ou une réforme de l'impôt y sont refusés, avec la raison. Le mot « ménage » de `recipe.json` y veut dire « famille ».
- **Une réforme des prestations familiales y tourne, mais n'est pas vérifiée.** Avec la loi de 2019, la table donne 10 à 29 % de dépense en moins que la CNAF, selon la prestation. Les huit totaux, familles et dépense, sont hors des tolérances fixées d'avance, et rien n'a été ajusté. Voir plus bas.
- La méthode est dans un seul fichier, [`inputs/description.yaml`](inputs/description.yaml) : sources, hypothèses avec leur fourchette, étapes.
- **La table n'est pas publiée : seul le script l'est. Il faut la construire.** Une personne met trois fichiers de l'INSEE dans un dossier, car l'INSEE les ferme aux programmes : le recensement (532 Mo), les naissances (10 Mo) et un tableau par commune qui sert de contrôle (11 Mo). `uv run python examples/populations/fr_families_2019_inputs.py DOSSIER` dit lequel manque et où le trouver, et les lit une fois (une minute, 3 Go). Puis `uv run python examples/populations/fr_families_2019.py` écrit `data/populations/fr-families-2019/`, prestations comprises, en moins d'une minute (1,5 Go).

Données consultées les 30 et 31 décembre 2026.

## Ce qu'est une ligne

| Vient d'une famille du recensement | Fabriqué pour redonner des tableaux publiés |
| --- | --- |
| Couple marié ou pacsé, autre couple, ou parent seul | Mois de naissance des enfants |
| Emploi de chaque parent : aucun, temps partiel, temps complet | Revenu déclaré de 2017 |
| Âge de chaque parent, arrondi à 5 ans | Revenu disponible de 2019 |
| Année de naissance de chaque enfant, et son emploi : aucun, avec le droit, trop payé pour l'avoir | Part du revenu qu'a chaque parent |
| Statut d'occupation, nombre de personnes | |

Le parent 1 est la femme dans un couple d'un homme et d'une femme, la personne de référence sinon. **C'est lui le responsable du dossier** : c'est la règle de l'article R. 513-1 du code de la sécurité sociale quand le couple n'a pas choisi. On suppose qu'aucun couple n'a choisi.

## Pourquoi elle n'est pas publiée

**Elle suit le recensement ligne à ligne et l'historique git ne s'efface pas : elle n'est donc pas publiée. Le script suffit.** C'est décidé, comme pour `fr-households-2019`. git ignore la table et les lignes du recensement dont elle part. Le dépôt garde le programme, la description et des tableaux de l'INSEE et de la CNAF.

- **Ce n'est pas la licence qui l'empêche.** L'INSEE met ce fichier sous [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466) : le réutiliser et le rediffuser est permis, en citant « Source : Insee » et la date, sans déformer le sens. C'est une lecture du texte, pas l'avis d'un juriste.
- **Ce que la table dirait de quelqu'un.** Rien de vrai qui ne soit déjà dans le fichier public, qui donne en plus le lieu et l'âge exact. Mais 13 162 lignes sur 100 000 n'y correspondent qu'à une seule famille (12 777 avant d'ajouter l'emploi de chaque enfant) : on pourrait retrouver sa ligne, et prendre le revenu fabriqué ici pour le sien. Qui la construit et la montre doit dire que les revenus sont fabriqués.
- Précautions déjà prises : aucun lieu, âge des parents par tranche de 5 ans (de 15 à 70), environ une famille du fichier sur 25.

## Comparaison avec les chiffres publiés

**14 contrôles sur 23 sont dans leur tolérance.** En gras, les 9 autres. Aucun de ces 23 chiffres n'a servi à construire la table.

**Il y avait 27 contrôles, et 15 réussis.** Quatre ont quitté la liste, parce que la table est maintenant construite avec eux : le niveau de vie médian des parents seuls selon leur nombre d'enfants (V, tableau TI12). Avant, l'écart était de -0,9 % pour un enfant, et hors tolérance pour deux (+10,1 %), trois (+22,3 %) et quatre ou plus (+41,5 %). Il est maintenant nul, par construction. Sur les 23 qui restent, l'ancienne table en réussissait 14 aussi, les mêmes. Cette décision a été écrite avant la construction : [`design/lot-13.md`](../../../design/lot-13.md).

Les tolérances ont été enregistrées avant la première construction (`184d9b3`, à 1 h 37) et n'ont pas changé. Un essai sur 100 000 vraies familles avait eu lieu vingt minutes plus tôt. Il affichait le revenu médian de 2017 selon le nombre d'emplois et d'enfants, et le nombre de familles du premier contrôle était connu.

| Familles et enfants (milliers) | Publié | Obtenu | Écart | Tolérance |
| --- | --- | --- | --- | --- |
| Familles de deux enfants ou plus de moins de 20 ans qui ont le droit, et familles qui touchent les allocations familiales (W) | 4 798,8 | 4 575,7 | -4,6 % | 5 % |
| Enfants de moins de 18 ans, couple, deux emplois (U) | 7 329,3 | 7 371,7 | +0,6 % | 5 % |
| Couple, un emploi (U) | 2 856,7 | 2 794,5 | -2,2 % | 5 % |
| Couple, aucun emploi (U) | 678,8 | 634,7 | **-6,5 %** | 5 % |
| Parent seul, un emploi (U) | 1 879,6 | 1 937,0 | +3,1 % | 5 % |
| Parent seul, aucun emploi (U) | 915,1 | 857,3 | **-6,3 %** | 5 % |

Le premier relevé donnait 870,5 pour la dernière ligne, donc un écart de -1,5 % et 16 contrôles réussis. Il oubliait les enfants de 11 à 17 ans des pères sans emploi (44 600), à cause d'une erreur du programme qui lisait le fichier de l'INSEE. Le programme corrigé est dans le dépôt, et `children_2019.csv` donne ses cinq totaux.

| Niveau de vie médian, € par an (V) | Publié | Obtenu | Écart, tolérance 10 % |
| --- | --- | --- | --- |
| Couple, 1 enfant | 24 350 | 25 598 | +5,1 % |
| Couple, 2 enfants | 23 140 | 22 664 | -2,1 % |
| Couple, 3 enfants | 19 690 | 18 384 | -6,6 % |
| Couple, 4 enfants ou plus | 15 170 | 16 918 | **+11,5 %** |
| Couple, personne ne travaille | 11 210 | 15 989 | **+42,6 %** |
| Couple, une personne travaille | 16 870 | 18 675 | **+10,7 %** |
| Couple, deux personnes travaillent | 24 550 | 24 875 | +1,3 % |
| Parent seul, personne ne travaille | 11 210 | 12 336 | **+10,04 %** |
| Parent seul, une personne travaille | 17 600 | 17 436 | -0,9 % |

Les deux lignes des parents seuls ne sont qu'à moitié indépendantes : elles viennent de la même enquête que les médianes utilisées pour construire.

| Dans les couples (T, 2011) | Publié | Obtenu | Écart | Tolérance |
| --- | --- | --- | --- | --- |
| Revenu, seul l'homme travaille (deux temps complets : 100) | 66 | 54,1 | **-18,0 %** | 10 % |
| Revenu, femme à temps partiel (idem) | 91 | 99,6 | +9,5 % | 10 % |
| Part de la femme, 1 enfant / 2 enfants | 38 % / 36 % | 37,9 % / 36,5 % | -0,3 % / +1,4 % | 10 % |
| Part de la femme, 3 enfants ou plus | 27 % | 32,7 % | **+21,1 %** | 10 % |
| Femme sans revenu, 1 enfant / 2 enfants | 10 % / 12 % | 11,8 % / 12,6 % | +18,0 % / +5,0 % | 25 % |
| Femme sans revenu, 3 enfants ou plus | 27 % | 16,9 % | **-37,4 %** | 25 % |

Ces derniers contrôles ne sont, eux aussi, qu'à moitié indépendants : la répartition des parts, tous couples ensemble, vient de la même étude. Les chiffres des couples ont bougé de moins de 1 % depuis la table précédente : l'emploi des enfants, nouveau, change l'ordre dans lequel les mois et les revenus sont donnés.

**Ce qu'il faut en retenir : les couples les plus pauvres ne le sont pas assez ici. Les parents seuls sont beaucoup plus justes qu'avant.**

1. **Couples sans emploi : trop aisés de 43 %.** L'emploi et le revenu sont liés par une seule force, supposée, et aucune ne convient partout. À 0,7, 17 contrôles sur 23 passent, et cet écart tombe à +21 %. Mais les couples où seul l'homme travaille s'éloignent encore de leur revenu publié (-31 %). La force reste celle fixée avant la première construction : 0,5.
2. **Parents seuls : 1,5 % trop aisés en moyenne** (17 800 € par unité, contre environ 17 500 € dans V pour ceux qui ont un enfant à charge), au lieu de 9 %. Ceux qui ne travaillent pas sont juste au-dessus de la tolérance : +10,04 % pour 10 % permis, au lieu de +22,8 %.
3. **Le revenu de 2017 des parents seuls n'est jugé par aucun chiffre.** C'est pourtant lui qui décide des droits de 2019. On suppose qu'il baisse avec le nombre d'enfants autant que le niveau de vie de 2019. Entre d'autres familles dont les deux déciles sont publiés, l'écart est environ 1,5 fois plus large en 2017, à la médiane (H et S : 1,54 entre couples de 5 personnes ou plus et de 4, 1,49 entre parents seuls et couples ; de 1,2 à 2,0 du troisième au septième décile). Le bout probable est donc `gap_twice`. C'est une analogie, écrite avant tout calcul de prestation : la valeur centrale ne change pas.
4. **Femmes de familles nombreuses : trop de revenu.** Le partage dépend de l'emploi, pas du nombre d'enfants. À l'inverse, dans 9 % des couples où les deux travaillent, la femme n'a ici aucun revenu, et dans 22 % de ceux où elle est à temps partiel et lui à temps complet. Cela décide du plafond relevé pour deux revenus.
5. **Enfants de parents sans emploi : il en manque 6 %**, dans les couples (-6,5 %) comme chez les parents seuls (-6,3 %). C'est en partie inexpliqué : le chiffre publié est celui de janvier 2019, la table celle de janvier 2020.

**Le contrôle des familles passe de peu.** Un enfant trop payé n'ouvre plus de droit, et le recensement ne donne pas les salaires. On suppose qu'un apprenti et un temps partiel gardent le droit, et qu'un temps complet le perd : environ 30 000 familles n'ont alors plus deux enfants avec un droit, et l'écart est de -4,6 %. Si tous le gardaient, il serait de -4,0 %. Si aucun ne le gardait, de -6,6 %, hors tolérance.

**Ce qui a servi à construire est respecté** : les 54 déciles des couples (H, S) à moins de 0,05 % près, tous ensemble, de quatre personnes, de cinq ou plus, en 2017 et en 2019 ; et les quatre médianes des parents seuls (V), à 1 € près. Cela dit que la construction marche, pas que la table est juste. **Les 18 déciles de l'ensemble des parents seuls ne sont plus respectés**, et c'est voulu : ils semblent couvrir aussi des parents dont les enfants sont plus âgés, et qui sont plus aisés. Ils ne donnent plus que l'étalement autour de chaque médiane.

## Les prestations de 2019

Calculées une fois, par OpenFisca, avec la loi de 2019 et avant CRDS, puis comparées aux 54 chiffres de la CNAF choisis avant de construire la table : **33 dans leur tolérance, 21 en dehors**, dont les huit totaux.

| X, 2019, métropole, tous régimes | Familles (milliers) : publié, obtenu | Écart | Dépense (M€) : publié, obtenu | Écart | Tolérance |
| --- | --- | --- | --- | --- | --- |
| Allocations familiales | 4 798,8 / 4 511,7 | **-6,0 %** | 12 185,9 / 10 923,2 | **-10,4 %** | 5 % |
| Complément familial | 870,8 / 642,6 | **-26,2 %** | 2 254,0 / 1 608,7 | **-28,6 %** | 10 % |
| Allocation de rentrée scolaire | 2 956,8 / 2 294,8 | **-22,4 %** | 1 930,5 / 1 509,6 | **-21,8 %** | 10 % |
| Allocation de base de la Paje | 1 555,1 / 1 384,6 | **-11,0 %** | 3 235,6 / 2 714,6 | **-16,1 %** | 10 % |

Une réforme tourne quand même, avec cet écart écrit à côté de son résultat. **Si elle change un montant, sa variation en % est plus juste que son coût en euros. Si elle déplace un plafond, ni l'un ni l'autre n'est juste** : verser les allocations familiales entières à tous les revenus ajoute ici 9,9 % de dépense, contre environ 6,3 % avec les chiffres de la CNAF. Aucun bout de la fourchette ne ramène une dépense dans sa tolérance.

- **La table a bien le nombre de familles du recensement.** L'écart vient de ce que chacun appelle une famille, de la date et des revenus, pas de la construction.
- **Il manque des parents séparés.** La CNAF compte les deux parents d'un enfant en résidence alternée qui partagent les allocations : 119 800 familles fin 2017, France entière. Le recensement met l'enfant dans un seul logement. En décembre 2019, les couples de la table sont proches de ceux de la CNAF ; les parents seuls sont trop peu nombreux.
- **Trop peu de familles sont sous les plafonds, et trop de familles au-dessus de ceux des allocations familiales.** Les couples les plus pauvres sont trop aisés, comme les contrôles d'au-dessus le disent. De plus, la CNAF ne compte plus le revenu d'un parent parti, et réduit ou ignore les salaires d'un chômeur. OpenFisca ne le fait pas.
- La part de chaque cause n'est pas mesurée. Tout le détail : [`design/lot-13.md`](../../../design/lot-13.md), section 6, et [les 54 chiffres](../../../validation/family_benefits_2019/result.md).

## Fourchette

Une hypothèse à la fois. Chaque fichier contient les colonnes qui changent, et `sensitivity.json` dit laquelle.

| Hypothèse | Valeur | Fourchette | Pourquoi | Contrôles dans la tolérance |
| --- | --- | --- | --- | --- |
| Emploi et revenu de 2017 (`jobs_*`) | 0,5 | 0,3 à 0,7 | Aucun tableau ouvert ne les donne ensemble | 15 et 17 |
| Revenu de 2017 et niveau de vie de 2019 (`years_*`) | 0,8 | 0,6 à 0,9 | L'INSEE trouve qu'environ un quart des personnes gagnent 10 % ou plus en un an | 14 et 16 |
| Emploi et part de chaque parent (`share_*`) | 0,5 | 0,3 à 0,7 | La plus proche des trois parts moyennes de T, parmi 0, 0,1, 0,2… 1 | 14 et 14 |
| Écart de 2017 entre parents seuls selon le nombre d'enfants (`gap_*`) | celui de 2019 | aucun, ou le double | Aucun tableau ne le donne | 14 et 14 : aucun contrôle ne le regarde |
| Enfants qui travaillent (`children_*`) | apprentis et temps partiels gardent le droit | tous, ou aucun | Le recensement ne donne pas les salaires | 14 et 13 |

L'ordre des étapes est aussi un choix : le changer déplace les médianes d'environ 3 %.

## Des familles aux personnes

`src/reformlab/computation/families.py` crée les parents et les enfants juste avant OpenFisca. Un couple ni marié ni pacsé fait deux foyers fiscaux. La fonction est testée sur huit familles écrites à la main, avec les montants officiels d'avril 2019 : `tests/computation/test_families.py`.

## Limites

- **Le revenu est celui des parents.** 6 % des familles ont un enfant de moins de 21 ans qui travaille, et 4 % un enfant plus âgé qui travaille : leurs parents ont en réalité moins.
- **Parents seuls de quatre enfants ou plus : 727 lignes** sur 100 000. Une part de ce groupe est connue à 4 points près environ, dans 95 % des cas.
- **Tout le revenu est traité comme un salaire** : une pension, une allocation de chômage et le bénéfice d'un indépendant aussi. Cela décide de l'abattement de 10 % et du plafond relevé pour deux revenus.
- **Familles du 1er janvier 2020.** Un enfant parti en 2019 manque toute l'année, et un étudiant de 18 ou 19 ans est compté là où il loge : environ 354 000 d'entre eux vivent sans parent. Certains restent à charge pour la CNAF.
- **Emplois de janvier 2020, revenus de 2017.** Un parent a pu changer d'emploi entre les deux.
- **Résidence alternée** : un enfant est compté dans un seul logement. L'INSEE en compte environ 480 000 en 2020 (INSEE Première 1841).
- **Mois de naissance** : ceux de 2019 pour toutes les années. Deux enfants de la même année sont supposés jumeaux. 2,0 % des familles de deux enfants ou plus ont moins de neuf mois entre les deux premiers, ce qui est impossible.
- **Petits changements de plafond** : la table ne répond pas en dessous de 210 € par unité pour les couples et de 450 € pour les parents seuls (revenu de 2017).
- 0,1 % des familles ont plus de six enfants de moins de 21 ans : les six plus âgés sont gardés. Pas d'outre-mer.

## Sources

| | Référence | Données utilisées |
| --- | --- | --- |
| G | [INSEE, recensement de la population 2020](https://www.insee.fr/fr/statistiques/7706119), individus localisés au canton-ou-ville, 24 octobre 2023 | Les familles : `inputs/families_2020.parquet`, hors du dépôt, et `census_2020.csv` |
| R | [INSEE, Les naissances en 2019](https://www.insee.fr/fr/statistiques/4768335?sommaire=4768339), fichier détail de l'état civil, 3 mai 2021 | Naissances par mois : `births_2019.csv` |
| H | [INSEE, Filosofi 2019](https://www.insee.fr/fr/statistiques/6036907), 17 janvier 2022 | Déciles du revenu disponible par unité de consommation : `published_deciles.csv` |
| S | [INSEE, Filosofi 2017](https://www.insee.fr/fr/statistiques/4291712), 23 janvier 2020 | Déciles du revenu déclaré : `published_deciles.csv` |
| T | [INSEE Première 1492](https://www.insee.fr/fr/statistiques/1281400), Écarts de revenus au sein des couples, données de 2011, 6 mars 2014 | Part de la femme dans le revenu : `published_couples.csv`. Autres figures : contrôles |
| U | [INSEE, recensement 2019, tableau FAM6](https://www.insee.fr/fr/statistiques/6454122?sommaire=6454128), 27 juin 2022 | Contrôle : enfants selon l'emploi des parents, somme des communes de métropole : `children_2019.csv` |
| V | [INSEE, Niveau de vie et revenu annuel des individus en 2019](https://www.insee.fr/fr/statistiques/5651302?sommaire=5651313), tableaux TI12 et TI13, 8 novembre 2021 | Médianes des parents seuls selon le nombre d'enfants : `published_lone_parents.csv`. Le reste : contrôle |
| W | [CNAF, bénéficiaires des prestations](https://data.caf.fr/explore/dataset/ben_tr_nat/), série nationale | Contrôle : familles qui touchent les allocations familiales |
| X | [CNAF, prestations familiales de 2019](https://data.caf.fr/explore/), tous régimes pour les totaux, CAF pour les répartitions | Ce qui juge les prestations. Fichier et ligne de chaque chiffre : [`published.csv`](../../../design/lot-13/published.csv) |
