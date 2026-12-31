# Lots 13 et 14 : la table des familles, et ce qui la jugera

Étude du 31 décembre 2026. Les chiffres du juge et les tolérances ont été enregistrés (`18c742a`) avant de compter les familles du recensement et avant les essais des sections 3 à 5. Depuis, aucune tolérance n'a changé. **La table est construite** (`fr-families-2019`, section 4). Elle suit le recensement ligne à ligne et l'historique git ne s'efface pas : elle n'est donc pas publiée. Le script suffit. **Les huit totaux des quatre prestations, familles et dépense, sont hors tolérance** (section 6). Comme la table n'est pas publiée, cette note n'en donne que les écarts aux chiffres publiés. Une réforme y tourne, avec cet écart écrit à côté du résultat.

**En neuf lignes**

1. **Année : 2019.** Tout existe pour cette année : prestations, recensement, revenus de 2017 et de 2019.
2. **Le juge** : 102 chiffres de la CNAF, par prestation, type de famille, nombre d'enfants, âge du parent et plafond.
3. **Les familles existent déjà** dans un fichier ouvert, le recensement : parents, enfants avec leur année de naissance, emploi de chacun. Rien à inventer pour cela.
4. **Il manque trois choses** : le mois de naissance, le revenu, son partage entre les parents. Des tableaux donnent les deux premières, à part.
5. **La table est faite** : 100 000 familles, 14 contrôles sur 23 dans leur tolérance. Quatre autres ont servi à construire. Les couples les plus pauvres n'y sont pas assez pauvres.
6. **Le calcul est léger** : 24 s et 1,1 Go pour 100 000 familles et l'année entière.
7. **Le premier contrôle passe de peu** : 4,6 % de familles de deux enfants ou plus en moins que d'allocataires, pour 5 % permis. Il dépend d'une hypothèse sur les enfants qui travaillent.
8. **OpenFisca s'écarte de la loi à plusieurs endroits**, surtout pour les mois où un droit commence et finit. Le lot 14 les corrige en un seul endroit, et compare avant CRDS.
9. **Verdict du lot 14** : il manque 10 à 26 % de la dépense, selon la prestation. Rien n'a été ajusté.

## 1. Le juge : les chiffres publiés de 2019

**Pourquoi 2019.** Toutes nos populations sont de 2019. Le recensement de 2020 décrit le 1er janvier 2020, soit un mois après le mois jugé. En 2020, la rentrée scolaire a été augmentée une seule fois pour la crise sanitaire, donc 2020 jugerait mal.

Deux sortes de chiffres, tous de la CNAF, sur data.caf.fr, sous Licence Ouverte 2.0 :

- **le total de l'année**, tous régimes, métropole : c'est le même champ que notre table ;
- **le partage par groupe**, en décembre 2019, caisses d'allocations familiales seules (environ 97 % des familles), en additionnant les départements de métropole. Il juge des **parts**, pas des niveaux.

| Prestation | Familles, milliers | Dépense, M€ | Fichiers et lignes |
|---|---|---|---|
| Allocations familiales (AF) | 4 798,8 | 12 185,9 | `ben_tr_nat` l. 493, `dep_tr_nat` l. 437 |
| Complément familial (CF) | 870,8 | 2 254,0 | l. 287, l. 1029 |
| Rentrée scolaire (ARS), effectif de décembre | 2 956,8 | 1 930,5 | l. 288, l. 438 |
| Allocation de base de la Paje | 1 555,1 | 3 235,6 | l. 90, l. 1033 |

Colonnes `ben_ts_regimes_metro` et `dep_ts_regimes_metro`. **Le nombre annuel est celui de juin**, et non une moyenne comme je l'avais écrit : pour les AF, le CF et la base de la Paje, il est égal à celui de juin dans la série mensuelle, à la famille près, en 2019, 2020 et 2021 (`s_ben_nat`, CAF, France entière : 4 937 037, 875 606 et 1 573 733 en juin 2019). La source ne le dit pas.

| Part des familles, % | AF | CF | ARS | Base Paje |
|---|---|---|---|---|
| Couple, 1 enfant | hors champ | 0,1 | 7,3 | 30,9 |
| Couple, 2 enfants | 54,3 | 3,5 | 21,1 | 30,7 |
| Couple, 3 enfants ou plus | 25,1 | 69,9 | 25,0 | 20,6 |
| Parent seul, 1 enfant | hors champ | 0,0 | 19,8 | 8,0 |
| Parent seul, 2 enfants | 14,4 | 1,7 | 17,8 | 5,3 |
| Parent seul, 3 enfants ou plus | 6,2 | 24,8 | 9,1 | 4,5 |
| Parent de moins de 35 ans / 35 à 44 / 45 ou plus | 21,4 / 51,2 / 27,3 | 11,9 / 56,7 / 31,4 | 19,6 / 46,4 / 34,1 | 64,8 / 31,1 / 4,1 |
| **Selon le plafond** | tranche 1 : 90,0 ; 2 : 5,1 ; 3 : 4,9 | majoré : 55,1 ; simple : 42,5 ; différentiel : 2,3 | différentiel : 1,7 | plein : 88,3 ; partiel : 11,7 |
| **Selon l'âge des enfants** | un enfant de 14 ans ou plus (majoration) : 25,6 | | | |

[`lot-13/published.csv`](lot-13/published.csv) donne les 102 chiffres avec leur fichier, leurs lignes et leurs colonnes ; [`lot-13/judge.py`](lot-13/judge.py) le refait à partir de fichiers déjà là : `data.caf.fr` les ferme aux programmes. Les parts laissent de côté les cas que notre table ne peut pas contenir : familles « sans enfant à charge » (1,0 % des AF), ressources ou tranche inconnues.

**Ces montants sont avant CRDS.** Preuve : les cases du fichier qui ne comptent qu'une à trois familles. Pour la rentrée scolaire, 828 cases sur 848 ne s'expliquent que par le montant avant CRDS, aucune par le seul montant après. Même constat pour la Paje (186 € et non 185) et les AF. Je n'ai pas pu le vérifier pour le CF. **Le lot 14 compare donc `af`, `cf`, `ars` et `paje_base`.** `HANDOVER.md` demande les variables nettes de CRDS : c'était mon conseil, il est faux.

## 2. Les tolérances, fixées avant le calcul

Honnêteté : le prototype du lot 10 était connu (AF 10,8 Md€, CF 2,35, ARS 2,04, sur neuf logements sur dix). Aucune population n'a été calculée entre-temps. L'ordre des commits le montre.

| | Familles et dépense | Parts par groupe | Pourquoi |
|---|---|---|---|
| AF | **± 5 %** | ± 2 points | Presque sans condition : tout écart vient du nombre de familles |
| CF, ARS, base Paje | **± 10 %** | ± 4 points | Les 5 % des familles, plus 5 % pour les revenus : 1 % d'erreur sur les revenus déplace environ 1,6 % des bénéficiaires de l'ARS chez les couples de deux enfants, 0,7 % chez les parents seuls d'un enfant |

- **Total hors tolérance** : la prestation reste refusée. **Total juste, groupe hors tolérance** : la prestation est montrée, le groupe est marqué « non vérifié ».
- **Cette règle a été remplacée le 31 décembre 2026, après le calcul**, par une décision du propriétaire du projet : un écart avec un chiffre officiel ne ferme plus une politique, il est écrit à côté du résultat (`HANDOVER.md`, décision 13). Le verdict et les tolérances n'ont pas bougé.
- Aucun de ces chiffres ne sert à construire la table. On ne corrige qu'une erreur trouvée dans une source, jamais un écart.

**Vu après coup, sans rien changer au tableau** : le recensement compte 4 605 100 familles de deux enfants ou plus de moins de 20 ans, soit **4,0 % de moins** que les AF. Les parts sont justes : couples 56,2 et 25,5 %, parents seuls 13,2 et 5,0 %, majoration 24,5 %. Il ne reste donc qu'un point de marge. Causes probables, non mesurées : les enfants en résidence alternée (480 000 en 2020 [6]) comptent dans un seul logement mais peuvent ouvrir des droits dans deux, et les étudiants partis de chez leurs parents.

**Le CF est le moins sûr** : 1 160 400 familles ont trois enfants ou plus de 3 à 20 ans, et 870 800 le touchent, soit 75 %. Les autres doivent dépasser le plafond, toucher la Paje à la place, ou ne pas demander : la table ne sépare pas ces causes. S'il sort de la tolérance, il reste refusé.

**Avant toute prestation, vérifier la table** : déciles de revenu par type de famille [3, 4] ; niveau de vie médian par nombre d'enfants et par personnes en emploi [5], après calcul des prestations et de l'impôt ; nombre de familles du recensement. Un échec se montre, il ne se règle pas.

### Ce qui ne sera pas conclu

- **Le recours.** On suppose que tous ceux qui ont droit demandent. Je n'ai pas trouvé de mesure pour ces quatre prestations. L'étude de la CNAF de 2014 [10], qui rassemble les travaux connus, n'en donne pas non plus, d'après sa section 1.3 et une recherche par mots : elle parle de l'allocation de soutien familial, de l'ancienne allocation parentale d'éducation, des aides au logement et des minima sociaux.
- **L'outre-mer**, où les règles diffèrent, et tout détail par département.
- **L'effet pour une famille proche d'un plafond.** On saura combien de familles le passent, pas lesquelles.
- **Les jumeaux** : 111 500 familles de deux enfants les ont eus la même année, dont 36 700 avec 14 ans ou plus. Les compter et le dire.

## 3. Les tableaux pour construire

| Source | Ce qu'elle croise | Ce qu'elle ne dit pas |
|---|---|---|
| [1] Recensement 2020, personnes, 19,7 M de lignes | **Tout ensemble** : couple ou parent seul, âge de chaque enfant par année, emploi de chaque parent, mariage ou PACS, logement, département | Mois de naissance, revenu |
| [2] Naissances de 2019, 753 383 lignes | Mois x âge et emploi des parents x jumeaux | Rang de l'enfant, revenu |
| [3] Filosofi **2017**, revenu déclaré | Déciles par type de famille ; à part, par taille du ménage | Les deux ensemble, l'emploi |
| [4] Filosofi 2019 | Idem | Idem |
| [5] Revenus fiscaux et sociaux 2019 | Niveau de vie médian par type x nombre d'enfants (TI12), par type x personnes en emploi (TI13) | Revenu déclaré. Contrôle, sauf les parents seuls de TI12 (décision 1) |
| [7] Revenus dans les couples, 2011 | Revenu de l'homme x revenu de la femme, 5 tranches | Enfants, année récente |

**Les ressources d'il y a deux ans ne sont pas à deviner** : les droits de 2019 lisent les revenus de 2017, et l'INSEE publie leurs déciles. De 2017 à 2019, ils montent de 3 à 5 % pour les couples avec enfants, de 2 à 3 % pour les parents seuls (sauf le premier décile, qui baisse). Le revenu de 2019 ne sert qu'à classer les familles en dixièmes.

**Croisements qu'aucun tableau ouvert ne donne**, à ma connaissance :

- revenu x emploi des deux parents x nombre d'enfants : un lien supposé, avec sa fourchette ;
- partage du revenu entre les parents x revenu : il décide du plafond relevé pour deux revenus (8 521 € de plus par an pour le CF en 2019, paramètre d'OpenFisca) ;
- revenu de 2017 x revenu de 2019 d'une même famille : l'INSEE donne une variation sur un an, en 2012-2013, et la dit peu fiable en niveau [8] ;
- mois de naissance x frères et sœurs, résidence alternée x revenu, emploi et famille en 2017, âge des enfants des allocataires.

## 4. La table construite

La recette est dans [`inputs/description.yaml`](../examples/populations/fr-families-2019/inputs/description.yaml), la comparaison complète dans [`_sources.md`](../examples/populations/fr-families-2019/_sources.md). Ordre des étapes : mois de naissance, revenu de 2017 lié aux emplois, revenu de 2019 lié à celui de 2017, puis part de chaque parent.

**Les 27 contrôles et leurs tolérances ont été enregistrés (`184d9b3`, à 1 h 37 le 31 décembre) avant la première construction.** Un essai de la recette sur 100 000 vraies familles avait eu lieu à 1 h 17, vingt minutes plus tôt : il affichait le revenu médian de 2017 selon le nombre d'emplois et d'enfants. Le premier contrôle (-4,0 %) était connu aussi. Six constructions ont suivi. La recette retenue est celle qui était écrite ici, et son score est le plus bas :

| Construction | Dans la tolérance | Ce qu'elle a de différent |
|---|---|---|
| 1 | 17 | Un temps partiel compte pour un demi-emploi ; revenu de 2019 d'abord. C'était un écart à cette note, corrigé par principe |
| 2 | 17 | Nombre d'emplois ; revenu de 2017 d'abord |
| 3 | 16 | Part de chaque parent avant les revenus |
| 4 | 16 | L'ordre écrit ci-dessus |
| 5 | 15 | La même, avec un constructeur corrigé (`d89f5ac`) : les déciles comptent des personnes, et il comptait des familles. Le premier décile des parents seuls était trop bas de 7 % |
| **6, retenue** | **14 sur 23** | Les trois décisions ci-dessous. La cinquième en réussit 14 aussi sur ces 23, les mêmes |

**Un chiffre publié était mal lu**, et le juge l'a trouvé : 915 100 enfants de parents seuls sans emploi, et non 870 500. Les scores des constructions 1 à 5, sur 27, sont corrigés, tous d'un point. Les tolérances n'ont pas changé. Le programme qui lit ce fichier est maintenant dans le dépôt (`children_by_jobs`, dans `fr_families_2019_inputs.py`).

L'ordre des étapes déplace les médianes d'environ 3 %. Les écarts, eux, restent :

- **Trop de revenu pour les couples sans emploi** (+43 %), et un peu pour les parents seuls sans emploi (+10,04 %, pour 10 % permis).
- **Trop peu quand seul l'homme travaille** (-18 %). Aucune force entre 0,3 et 0,7 ne corrige les deux à la fois.
- **Trop de revenu pour les femmes de trois enfants ou plus** (+21 %).
- **Il manque 6 % des enfants de parents sans emploi**, dans les couples comme chez les parents seuls.

### Trois décisions, prises avant la sixième construction

Écrites le 31 décembre 2026 à 4 h 50 (UTC), avant de relire le recensement, de reconstruire la table et de calculer une prestation. Il y aura **une construction et un résultat**, gardé tel quel.

**1. Le niveau de vie des parents seuls selon leur nombre d'enfants (TI12 [5], ligne 25) sert à construire.** Aucun autre tableau ouvert connu ne donne ce lien, et les prestations sous plafond en dépendent.

- **2019.** Pour un parent seul de 1, 2, 3, ou 4 enfants ou plus, les neuf déciles sont ceux de Filosofi pour tous les parents seuls, multipliés par un même nombre : la médiane de TI12 pour ce nombre d'enfants, divisée par la médiane de Filosofi (16 990 €). Soit 1,022, 0,918, 0,792 et 0,648. La médiane devient donc celle de TI12, et l'étalement autour d'elle reste celui de tous les parents seuls.
- **L'étalement est une hypothèse.** TI12 permet de la regarder : moyenne et médiane y sont dans un rapport de 1,12 pour tous les parents seuls, et de 1,11, 1,10, 1,08 et 1,08 selon le nombre d'enfants. Les grandes familles sont donc un peu moins dispersées que ce que la table supposera. Autre différence : TI12 compte les enfants à charge pour l'impôt, la table ceux de moins de 21 ans qui vivent là.
- **2017**, l'année qui compte pour les droits de 2019. Aucun tableau ne donne le revenu déclaré par nombre d'enfants. Les déciles de 2017 sont multipliés par les mêmes quatre nombres. Le revenu déclaré ne comprend pas les prestations, donc l'écart réel est sans doute plus grand. **Fourchette : aucun écart en 2017, ou un écart double** (les mêmes nombres, au carré).
- **Les déciles de Filosofi ne sont plus respectés pour l'ensemble des parents seuls**, en 2017 et en 2019 : 18 des 72. C'est voulu : ils semblent couvrir aussi des parents seuls dont les enfants sont plus âgés et qui sont plus aisés.
- **Les quatre contrôles de TI12 sur les parents seuls quittent la liste des juges.** Il en reste **23**. La page le dira, avec les quatre écarts d'avant (-0,9, +10,1, +22,3 et +41,5 %). Sur ces 23, la table actuelle en réussit 14.
- **Restent juges** : TI13, les couples de TI12 et tout le reste. TI13 sur les parents seuls n'est plus qu'à moitié indépendant : il vient de la même enquête.
- **Quand y renoncer** : si la construction ne redonne pas les quatre médianes à 1 % près. Si un autre contrôle se dégrade, le dire, et ne garder TI12 que si la raison ci-dessus tient encore.

**2. Les enfants qui travaillent.** Un enfant n'ouvre plus de droit quand sa rémunération dépasse 55 % du Smic (articles L. 512-3 et R. 512-2 du code de la sécurité sociale [11]). Le recensement ne donne pas les salaires, mais le contrat (`EMPL`) et le temps de travail (`TP`). **Un apprenti (`EMPL` 11, qui compte aussi les contrats de professionnalisation) et un temps partiel gardent le droit. Un autre temps complet le perd.** C'est une hypothèse, avec ses deux bouts pour fourchette : tous le gardent, ou aucun de ceux qui travaillent. Pour une partie des contrats de professionnalisation, elle est fausse : avant 21 ans, leur salaire minimum est de 55 % du Smic, ce qui garde le droit, mais de 65 % avec un baccalauréat professionnel ou un diplôme de même niveau, ce qui le fait perdre [12]. Le recensement ne les distingue pas des apprentis, et la fourchette couvre ce cas.

- La table dira, pour chaque enfant : sans emploi, emploi qui garde le droit, emploi qui le fait perdre.
- Le premier contrôle compte alors les familles de deux enfants ou plus de moins de 20 ans **qui ont le droit**. On sait déjà qu'il sera entre -4,0 % (tous) et -6,7 % (aucun). La tolérance reste de 5 %.

**3. Le responsable du dossier est le parent 1** : la femme dans un couple d'un homme et d'une femme, la personne de référence sinon. L'article R. 513-1 du même code [11] laisse le couple choisir l'allocataire, puis dit : « Si ce droit d'option n'est pas exercé, l'allocataire est l'épouse ou la concubine. » La version en vigueur en 2019 a la même phrase. On ne sait pas combien de couples choisissent l'homme. Si l'âge du parent 1 ne correspond pas aux âges publiés par la CNAF, ce contrôle sera « non vérifié ». Les parents ne seront pas échangés après coup.

**Ce que la sixième construction a donné**, en une fois, sans rien ajuster :

| | Avant | Après |
|---|---|---|
| Médianes de TI12, parents seuls de 1, 2, 3, 4 enfants ou plus | -0,9, +10,1, +22,3, +41,5 % | 0 % : à 1 € près, au lieu du 1 % exigé |
| Parents seuls, niveau de vie moyen (TI12, avec un enfant à charge) | +9 % | +1,5 % |
| TI13, parent seul sans emploi | +22,8 % | +10,04 %, encore hors tolérance |
| TI13, parent seul avec un emploi | +5,4 % | -0,9 % |
| Familles de deux enfants ou plus qui ont le droit | -4,0 % | -4,6 %, pour 5 % permis |
| Les 20 autres contrôles | | environ 1 point de différence au plus |

- **TI12 est gardé** : aucun contrôle n'a changé de côté, et la raison de l'utiliser tient toujours.
- **Le revenu de 2017 des parents seuls n'est jugé par rien.** Les fichiers `gap_none` et `gap_twice` donnent les deux bouts. Dire l'effet de cette fourchette à côté de chaque montant des parents seuls, dans le lot 14.
- **Si aucun enfant qui travaille ne gardait le droit, le premier contrôle échouerait** : -6,6 %.

### Ce que le lot 14 pourra conclure, écrit avant le calcul

Tableau du juge de la table, recopié avant de calculer une prestation.

**Pour les quatre.** Un total dans la tolérance dit que les données publiques et la loi donnent le bon ordre de grandeur. Il ne dit pas que les revenus sont justes. On suppose que tous demandent : un excédent ne s'explique pas par le non-recours, qui n'est pas mesuré. Un résultat se donne avec sa fourchette ; si un bout sort de la tolérance, le dire à côté. Rien sur les familles proches d'un plafond, ni sur un plafond déplacé de quelques centaines d'euros par unité de consommation. Âge du parent : « non vérifié » s'il échoue, sans échanger les parents.

| | On peut conclure | On ne peut pas |
|---|---|---|
| **AF** | L'ordre de grandeur des familles et de la dépense ; le partage par type et nombre d'enfants ; l'effet d'un changement de montants | Que les revenus sont justes : ils ne comptent presque pas ici. Qu'un succès ou un échec dise beaucoup : il reste 0,35 point de marge, et l'hypothèse sur les enfants qui travaillent en décide seule. La tranche 3 commence au-dessus du dernier décile publié, où la table n'a qu'une courbe supposée |
| **CF** | L'ordre de grandeur, si le total **et** le partage majoré / simple sont dans la tolérance | Qu'un total juste soit juste : les erreurs se compensent (couples de 4 enfants ou plus trop aisés, de 3 trop pauvres ; trop pauvres quand seul l'homme travaille ; mères de 3 enfants ou plus trop souvent avec un revenu, ce qui relève leur plafond). Non séparés : au-dessus du plafond, Paje à la place, pas de demande. Rien sur le plafond de deux revenus, ni sur le taux majoré des parents seuls sans `gap_*` |
| **ARS** | Le total de décembre ; l'effet d'un changement de montants ; le partage entre couples et parents seuls s'il est dans la tolérance | L'effet d'un plafond déplacé pour les parents seuls de 2 enfants ou plus sans `gap_*`, ni pour les couples sans `jobs_*` : les couples sans emploi sont trop aisés de 43 %, donc une partie des plus pauvres peut manquer |
| **Base Paje** | Le nombre de familles avec un enfant de moins de 3 ans qui la touchent ; la dépense | Le partage plein / partiel : un accord serait en partie de la chance, car rien ne lie le revenu à l'âge du plus jeune, et les emplois sont de janvier 2020 avec des revenus de 2017. Les mois de naissance sont fabriqués : rien par mois, ni sur le changement de règle des naissances d'avril 2018 |

**Ordre de lecture** : le total, puis le partage par plafond, puis les bouts de la fourchette. Un total juste avec un partage faux est une compensation, et se dit ainsi.

**Le seul chiffre jugé que l'hypothèse sur les parents seuls pourrait faire basculer** est le partage majoré / simple du CF : 4 à 6 points d'un bout à l'autre, pour 4 permis. C'est une estimation par raisonnement, sans calcul. L'écart probable entre parents seuls en 2017 est d'environ 1,5 fois celui de 2019, donc du côté de `gap_twice`.

**À fixer encore avant le lot 14, sans regarder de résultat :**

1. **Le rang des familles.** Les classer selon les seuils nationaux de niveau de vie, pas entre elles : la table n'a pas les ménages sans enfant. *Fait autrement* : un dixième est un dixième des familles avec enfants, selon leur revenu déclaré par unité de consommation, et l'écran le dit. Des seuils nationaux du revenu déclaré demanderaient une source de plus.
2. **Le jour de naissance.** Le 15, dans la fonction qui crée les personnes. *Depuis*, seul le mois compte : un droit commence le mois qui suit la naissance et finit avant le mois de l'anniversaire (`src/reformlab/computation/openfisca_corrections.py`).

**Des familles aux personnes** : `src/reformlab/computation/families.py`. Un couple ni marié ni pacsé fait deux foyers fiscaux.

**Pour les lots 15 et 16**, la table a le statut du logement. Le département est dans le recensement, mais il n'est pas repris : il aiderait à reconnaître une famille. Le loyer, l'épargne et les revenus de chaque mois n'y sont pas, et il faudra ajouter les logements sans enfant.

## 5. La taille

**100 000 familles, 360 000 personnes** : une ligne pour 84 familles. Il faut 100 lignes pour connaître un changement à 10 % près (`design/synthetic.md`) : le plus petit groupe jugé qui compte, les parents seuls de deux enfants au CF, et un plafond d'ARS déplacé de 1 % en ont plus.

| Familles inventées, année 2019, quatre prestations | Temps | Mémoire |
|---|---|---|
| 50 000, d'un bloc | 23 s | 2,0 Go |
| 100 000, par blocs de 25 000 | 24 s | 1,1 Go |
| 200 000, par blocs de 25 000 | 49 s | 1,1 Go |

Un processus. Doubler le temps pour comparer une réforme à la loi. Vider la mémoire après chaque bloc (`gc.collect`) : sans cela, 200 000 familles ont pris 5,4 Go.

**OpenFisca en 2019, allocation de base de la Paje.** Pour un enfant né avant avril 2018, il donne 189,85 € en décembre 2019. L'instruction officielle donne **185,54 €**, montant gelé [9], et les fichiers de la CNAF aussi. Corrigé dans le lot 14. Sans effet en 2026.

## 6. Les quatre prestations, comparées à celles de la CNAF

Le 31 décembre 2026, avec `validation/family_benefits_2019/study.py`, enregistré avant le premier calcul (`470d15e`). Les 54 écarts sont dans [`result.md`](../validation/family_benefits_2019/result.md) : 34 dans leur tolérance, 20 en dehors. **Les huit totaux, familles et dépense, sont en dehors : aucune des quatre prestations n'est vérifiée.** Rien n'a été ajusté.

| 2019, métropole, avant CRDS | Familles, écart | Dépense, écart | Permis | Bouts de la fourchette, dépense |
|---|---|---|---|---|
| Allocations familiales | -6,2 % | **-10,4 %** | 5 % | -13,1 à -9,2 % |
| Complément familial | -23,9 % | **-26,4 %** | 10 % | -29,3 à -24,2 % |
| Rentrée scolaire | -22,2 % | **-21,5 %** | 10 % | -23,9 à -19,8 % |
| Base de la Paje | -21,1 % | **-24,3 %** | 10 % | -25,1 à -23,1 % |

Aucun bout de la fourchette ne ramène une dépense dans sa tolérance. L'hypothèse sur les parents seuls (`gap_*`) ne décide donc de rien.

**Il y a eu deux calculs.** Le premier, le même jour, payait la base de la Paje avant la naissance de l'enfant. Il donnait -16,1 % pour cette dépense et -28,6 % pour celle du complément familial. Un relecteur a trouvé l'erreur en refaisant tout le calcul depuis les textes, sans OpenFisca. Le second corrige cette erreur et les autres, d'après la loi et non d'après l'écart : celui de la Paje a grandi. Les tolérances et la table n'ont pas changé. Le calcul du relecteur donne maintenant les mêmes huit écarts, au dixième de point.

### Ce qui est corrigé dans OpenFisca

Tout est dans `src/reformlab/computation/openfisca_corrections.py`, avec l'article de chaque règle, et sert à tous les calculs du projet. Une vingtaine de familles calculées à la main le vérifient (`tests/computation/test_family_benefits.py`).

- **Les mois.** Un enfant compte à partir du mois qui suit sa naissance, et jusqu'au mois qui précède l'anniversaire où le droit finit : 3, 20 ou 21 ans. OpenFisca versait la base de la Paje avant la naissance, et chaque prestation un mois de trop.
- **Les enfants nés ensemble** ont chacun leur allocation de base (article L. 531-3).
- **Un enfant né avant avril 2018** garde le montant gelé de 185,54 €.
- **Deux enfants du même âge, à partir de 14 ans** : l'un des deux donne la majoration (article L. 521-3).
- **Un enfant de 20 ans** compte aussi dans les plafonds qui réduisent son montant forfaitaire (article D. 521-2).
- **Un emploi avant 16 ans** ne retire aucun droit (article L. 512-3).
- **La rentrée scolaire** suit l'âge atteint dans l'année civile, sauf pour ceux qui ont 18 ans au 15 septembre (articles D. 543-1 et R. 543-2).

**Pas certain** : si un autre enfant naît après des jumeaux, ils gardent ici leurs deux allocations. La loi ne le dit pas en toutes lettres.

### D'où vient l'écart

Quatre causes possibles, regardées après le calcul et sans changer un résultat. **Le partage entre elles n'est pas mesuré.**

**1. Le champ est le même. La date, non.** Les deux comptent la métropole et tous les régimes, MSA comprise : avec l'outre-mer, la CNAF en compte 5 101,2 milliers, et 4 639,4 avec les seules CAF de métropole. Mais :

- le chiffre annuel de la CNAF est celui de juin (section 1). Le nôtre est la moyenne des douze mois ;
- notre table décrit le 1er janvier 2020. Un enfant parti de chez ses parents en 2019 y manque dès janvier 2019. Le nombre de familles payées y monte donc de janvier à décembre, quand celui de la CNAF reste stable (4 920 et 4 909 milliers, CAF, France entière). C'est une limite de la table.

| Allocations familiales, à la même date | CNAF | Écart |
|---|---|---|
| Comme jugé : moyenne de l'année contre chiffre annuel, milliers | 4 798,8 | -6,2 % |
| Juin contre juin, milliers | 4 798,8 | -6,3 % |
| Décembre contre décembre, estimé, milliers | environ 4 771 | -4,4 % |
| Dépense de décembre, estimée, M€ | environ 1 014 | -8,1 % |

La CNAF ne publie décembre que pour les CAF : je l'ai relevé au total des régimes par le rapport des deux totaux de l'année. **En décembre, le nombre de familles serait dans la tolérance, la dépense non.** Le verdict ne change pas, et le tableau du juge n'est pas corrigé ici.

**2. Les parents séparés : c'est là que manquent les familles des AF.** En décembre, même estimation (`study.py` l'affiche) :

| Familles qui touchent les AF | CNAF, milliers | Écart |
|---|---|---|
| Couple, 2 enfants | 2 551,4 | +0,6 % |
| Couple, 3 enfants ou plus | 1 181,1 | -1,9 % |
| Parent seul, 2 enfants | 675,6 | -10,5 % |
| Parent seul, 3 enfants ou plus | 290,3 | -21,4 % |
| Moins de 2 enfants à charge, d'après la CNAF | 72,4 | la table n'en a presque pas |

Les couples sont presque justes, à cette date. Il manque des parents seuls. La source ne dit pas qui sont les familles de moins de deux enfants à charge : des parents qui se partagent des enfants peuvent en faire partie. Le recensement met un enfant en résidence alternée dans un seul logement. La CNAF compte ses deux parents quand ils partagent les AF : **119 800 familles et 239 000 enfants fin 2017**, CAF, France entière, en hausse d'environ 11 % par an depuis 2015 [13]. Je n'ai pas trouvé le chiffre de 2019. Il manquerait donc à la table jusqu'à une famille sur deux de celles-là, soit 60 000 en 2017, un peu plus de 1 % des AF. Cela touche peu la dépense : chaque parent ne reçoit que sa part.

**3. Les familles de deux enfants : la table a bien le nombre du recensement.** L'INSEE publie 3 541 400 familles de deux enfants de moins de 25 ans en métropole en 2019, et 1 620 300 de trois ou plus [14]. Le fichier de 2020 dont vient la table, compté de la même façon, en a 3 519 700 et 1 602 900, soit 0,6 et 1,1 % de moins un an plus tard (`census_2020.csv`). La table garde ce nombre : 4 605 100 familles de deux enfants ou plus de moins de 20 ans, dans le fichier comme dans la table. **L'écart est donc dans ce que chacun appelle une famille, et non dans la construction.** Autre différence de définition : le recensement compte un étudiant majeur là où il loge [15], alors qu'il peut rester à charge pour la CNAF, avant 20 ans, tant qu'il n'est pas lui-même allocataire [16]. Le recensement a environ 354 000 étudiants de 18 et 19 ans qui vivent sans parent. On ne sait pas combien ouvrent encore un droit.

**4. Les revenus.** La dépense manque plus que les familles : par famille, les AF sont trop basses d'environ 4,5 %, car trop de familles dépassent un plafond (4,0 points de plus que les 10,0 % de la CNAF) et trop peu ont un enfant de 14 ans (2,0 points de moins). Pour les trois prestations sous plafond, c'est l'inverse : trop peu de familles sont en dessous. Le haut et le bas sont donc tous deux trop aisés, ce que les contrôles de la table disaient déjà pour les couples sans emploi (+43 %). Une règle y ajoute, qu'OpenFisca n'applique pas : après une séparation, la CNAF ne compte plus le revenu du parent parti, et elle réduit de 30 % ou ignore les salaires d'un chômeur [17]. L'effet n'est pas mesuré.

**Un excédent ou un manque ne dit rien du non-recours**, qui n'est pas mesuré : ici, tous demandent, et il manque quand même des familles.

### Ce qu'une réforme vaut sur cette table

Une réforme y tourne, comme sur toute table de familles, et reste marquée « non vérifiée ». Peut-on se fier à ce qu'elle ajoute à la dépense ? Quatre réformes que les chiffres de la CNAF permettent de calculer à la main, en décembre (`study.py`) :

| Ce que la réforme ajoute à la dépense de la prestation | Chiffres de la CNAF | Écart de la table sur ce % | Écart de la table en euros |
|---|---|---|---|
| Complément familial majoré augmenté de 10 % | 6,5 % | -13 % | -36 % |
| Complément familial simple augmenté de 10 % | 3,4 % | +32 % | -2 % |
| Allocations familiales entières à tous les revenus | 6,3 % | +58 % | +41 % |
| Trois quarts des allocations, au lieu de la moitié, entre les deux plafonds | 1,2 % | +77 % | +59 % |

- **Ni le % ni les euros n'est toujours le plus juste.** L'écran ne conseille donc plus l'un plutôt que l'autre : il dit seulement l'écart des dépenses avant la réforme.
- **Changer ce qui est versé au-dessus d'un plafond est moins sûr que changer un montant** : trop de familles sont ici au-dessus. L'écran le dit. Pour un plafond déplacé, il le dit aussi, par prudence : la CNAF ne publie pas de quoi le vérifier.

L'écart en euros applique le % de décembre, connu pour les seules CAF, à la dépense de l'année de tous les régimes : c'est une estimation.

**Pour se rapprocher des totaux**, il faudrait : les familles à la date jugée ; les deux parents d'un enfant en résidence alternée ; les étudiants avec leurs parents ; des revenus plus bas pour les couples sans emploi. Avec de nouvelles tolérances, fixées avant.

## 7. Sources

Toutes ouvertes le 31 décembre 2026. CNAF et INSEE : Licence Ouverte 2.0. Leurs fichiers sont fermés aux programmes (`robots.txt`) : une personne les télécharge.

| | Source | Publiée | SHA-256 |
|---|---|---|---|
| CNAF | `https://data.caf.fr/explore/dataset/` suivi du nom du fichier ; liste dans `published.csv` | mises à jour de novembre et décembre 2026 | |
| [1] | [INSEE, recensement 2020, individus localisés au canton-ou-ville](https://www.insee.fr/fr/statistiques/7706119) | 24/10/2023 | `f6f79f42b3d2` |
| [2] | [INSEE, les naissances en 2019](https://www.insee.fr/fr/statistiques/4768335?sommaire=4768339) | 03/05/2021 | `8ad2ddf2f9ce` |
| [3] | [INSEE, structure et distribution des revenus en 2017](https://www.insee.fr/fr/statistiques/4291712), `FILO2017_DEC_METROPOLE.xlsx`, feuilles `TYPMENR_4` et `_5`, ligne 7 | 23/01/2020 | `04814280d2ee` |
| [4] | [Idem, 2019](https://www.insee.fr/fr/statistiques/6036907), `FILO2019_DEC_METROPOLE.csv`, ligne 2, colonnes `TYM4…`, `TYM5…` | 17/01/2022 | `8d22206f90f9` |
| [5] | [INSEE, niveau de vie et revenu annuel des individus en 2019](https://www.insee.fr/fr/statistiques/5651302?sommaire=5651313), TI12 lignes 21 à 28, TI13 lignes 25 et 27 | 08/11/2021 | `1a5cbf089b20` |
| [6] | [INSEE Première 1841](https://www.insee.fr/fr/statistiques/5227614) | 03/03/2021 | |
| [7] | [INSEE Première 1492](https://www.insee.fr/fr/statistiques/1281400), figure 5 | 06/03/2014 | |
| [8] | [INSEE, la mobilité des niveaux de vie](https://www.insee.fr/fr/statistiques/fichier/2017610/REVPMEN16e_D3_mobilite.pdf), p. 72, figure 1 | édition 2016 | |
| [9] | Instruction DSS/SD2B/2019/65 du 25 mars 2019. L'adresse du ministère répond 404 ; lue dans [une copie syndicale](https://www.cfdt-ufetam.org/wp-content/uploads/2019/03/cir_25-03-19_revalorisation_prest_famille_metropole.pdf) | 25/03/2019 | |
| [10] | [CNAF, dossier d'étude n° 173](https://caf.fr/sites/default/files/medias/cnaf/Nous_connaitre/Recherche_et_statistiques/Dossiers_d_etudes/2014_DE_173_Non-recours_branche_famille_CNAF.pdf), section 1.3 | 2014 | `4772580bb311` |
| [11] | Code de la sécurité sociale, [données ouvertes LEGI](https://echanges.dila.gouv.fr/OPENDATA/LEGI/), état du 8 novembre 2026 : L. 512-3 et R. 512-2 ; R. 513-1, version en vigueur depuis le 1er décembre 2025 (`LEGIARTI000051720804`) et version de 2007 à 2025 (`LEGIARTI000006750594`) | | |
| [12] | [Service-Public.fr, contrat de professionnalisation](https://www.service-public.gouv.fr/particuliers/vosdroits/F15478), qui renvoie aux articles D. 6325-14 à D. 6325-18 du code du travail. Règle de décembre 2026 : je n'ai pas lu celle de 2020 | 30/12/2026 | |
| [13] | [CNAF, l'e-ssentiel n° 184](https://caf.fr/sites/default/files/medias/cnaf/Nous_connaitre/Recherche_et_statistiques/Essentiel/184_2019_ESSENTIEL_Residence_alternee_CNAF.pdf), dix ans de partage des allocations familiales en résidence alternée, 2007-2017 | 2019 | `e1f515184007` |
| [14] | [INSEE, recensement 2019, tableau FAM3](https://www.insee.fr/fr/statistiques/6454122?sommaire=6454128), métropole | 27/06/2022 | |
| [15] | [INSEE, définition de la population comptée à part](https://www.insee.fr/fr/metadonnees/definition/c1650) : un étudiant majeur est compté dans la commune où il loge, et « à part » dans celle de ses parents | | |
| [16] | [CAF, enfant à charge : quel impact sur les aides](https://caf.fr/allocataires/vies-de-famille/articles/enfant-charge-quel-impact-sur-les-aides-de-la-caf). Page de 2026 : je n'ai pas lu celle de 2019 | | |
| [17] | Code de la sécurité sociale, LEGI, comme [11] : R. 532-4, en vigueur depuis 2004 (`LEGIARTI000006750907`), et R. 532-7, version en vigueur depuis le 1er janvier 2020 (`LEGIARTI000041419439`). Je n'ai pas lu la version de 2019 | | |
