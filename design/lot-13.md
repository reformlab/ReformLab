# Lots 13 et 14 : la table des familles, et ce qui la jugera

Étude du 31 décembre 2026. Les chiffres du juge et les tolérances ont été enregistrés (`18c742a`) avant de compter les familles du recensement et avant les essais des sections 3 à 5. Depuis, aucune tolérance n'a changé. Aucune prestation n'a encore été calculée sur une vraie table.

**En huit lignes**

1. **Année : 2019.** Tout existe pour cette année : prestations, recensement, revenus de 2017 et de 2019.
2. **Le juge** : 102 chiffres de la CNAF, par prestation, type de famille, nombre d'enfants, âge du parent et plafond.
3. **Les familles existent déjà** dans un fichier ouvert, le recensement : parents, enfants avec leur année de naissance, emploi de chacun. Rien à inventer pour cela.
4. **Il manque trois choses** : le mois de naissance, le revenu, son partage entre les parents. Des tableaux donnent les deux premières, à part.
5. **La recette marche** avec le constructeur de populations : 100 000 familles en 2 s. Il ne sait pas passer de la famille aux personnes : une fonction à écrire, juste avant OpenFisca.
6. **Le calcul est léger** : 24 s et 1,1 Go pour 100 000 familles et l'année entière.
7. **Le premier contrôle passe de peu** : 4,0 % de familles de deux enfants ou plus en moins que d'allocataires, pour 5 % permis.
8. **Deux corrections pour le lot 14** : comparer avant CRDS et non après ; OpenFisca paie 4,31 € de trop par mois à une partie des bébés de 2019.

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

Colonnes `ben_ts_regimes_metro` et `dep_ts_regimes_metro`. Le nombre annuel semble être une moyenne des mois : l'écart avec cette moyenne est de 0,2 à 0,3 %. La source ne le dit pas.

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

[`lot-13/published.csv`](lot-13/published.csv) donne les 102 chiffres avec leur fichier, leurs lignes et leurs colonnes ; [`lot-13/judge.py`](lot-13/judge.py) le refait. Les parts laissent de côté les cas que notre table ne peut pas contenir : familles « sans enfant à charge » (1,0 % des AF), ressources ou tranche inconnues.

**Ces montants sont avant CRDS.** Preuve : les cases du fichier qui ne comptent qu'une à trois familles. Pour la rentrée scolaire, 828 cases sur 848 ne s'expliquent que par le montant avant CRDS, aucune par le seul montant après. Même constat pour la Paje (186 € et non 185) et les AF. Je n'ai pas pu le vérifier pour le CF. **Le lot 14 compare donc `af`, `cf`, `ars` et `paje_base`.** `HANDOVER.md` demande les variables nettes de CRDS : c'était mon conseil, il est faux.

## 2. Les tolérances, fixées avant le calcul

Honnêteté : le prototype du lot 10 était connu (AF 10,8 Md€, CF 2,35, ARS 2,04, sur neuf logements sur dix). Aucune population n'a été calculée entre-temps. L'ordre des commits le montre.

| | Familles et dépense | Parts par groupe | Pourquoi |
|---|---|---|---|
| AF | **± 5 %** | ± 2 points | Presque sans condition : tout écart vient du nombre de familles |
| CF, ARS, base Paje | **± 10 %** | ± 4 points | Les 5 % des familles, plus 5 % pour les revenus : 1 % d'erreur sur les revenus déplace environ 1,6 % des bénéficiaires de l'ARS chez les couples de deux enfants, 0,7 % chez les parents seuls d'un enfant |

- **Total hors tolérance** : la prestation reste refusée. **Total juste, groupe hors tolérance** : la prestation est montrée, le groupe est marqué « non vérifié ».
- Aucun de ces chiffres ne sert à construire la table. On ne corrige qu'une erreur trouvée dans une source, jamais un écart.

**Vu après coup, sans rien changer au tableau** : le recensement compte 4 605 100 familles de deux enfants ou plus de moins de 20 ans, soit **4,0 % de moins** que les AF. Les parts sont justes : couples 56,2 et 25,5 %, parents seuls 13,2 et 5,0 %, majoration 24,5 %. Il ne reste donc qu'un point de marge. Causes probables, non mesurées : les enfants en résidence alternée (480 000 en 2020 [6]) comptent dans un seul logement mais peuvent ouvrir des droits dans deux, et les étudiants partis de chez leurs parents.

**Le CF est le moins sûr** : 1 160 400 familles ont trois enfants ou plus de 3 à 20 ans, et 870 800 le touchent, soit 75 %. Les autres doivent dépasser le plafond, toucher la Paje à la place, ou ne pas demander : la table ne sépare pas ces causes. S'il sort de la tolérance, il reste refusé.

**Avant toute prestation, vérifier la table** : déciles de revenu par type de famille [3, 4] ; niveau de vie médian par nombre d'enfants et par personnes en emploi [5], après calcul des prestations et de l'impôt ; nombre de familles du recensement. Un échec se montre, il ne se règle pas.

### Ce qui ne sera pas conclu

- **Le recours.** On suppose que tous ceux qui ont droit demandent. Je n'ai pas trouvé de mesure vérifiée pour ces quatre prestations. Une étude de la CNAF de 2014 existe (dossier d'étude n° 173) ; son site était en maintenance, je ne l'ai pas lue.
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
| [5] Revenus fiscaux et sociaux 2019 | Niveau de vie médian par type x nombre d'enfants (TI12), par type x personnes en emploi (TI13) | Revenu déclaré. **À garder comme contrôle** |
| [7] Revenus dans les couples, 2011 | Revenu de l'homme x revenu de la femme, 5 tranches | Enfants, année récente |

**Les ressources d'il y a deux ans ne sont pas à deviner** : les droits de 2019 lisent les revenus de 2017, et l'INSEE publie leurs déciles. De 2017 à 2019, ils montent de 3 à 5 % pour les couples avec enfants, de 2 à 3 % pour les parents seuls (sauf le premier décile, qui baisse). Le revenu de 2019 ne sert qu'à classer les familles en dixièmes.

**Croisements qu'aucun tableau ouvert ne donne**, à ma connaissance :

- revenu x emploi des deux parents x nombre d'enfants : un lien supposé, avec sa fourchette ;
- partage du revenu entre les parents x revenu : il décide du plafond relevé pour deux revenus (8 521 € de plus par an pour le CF en 2019, paramètre d'OpenFisca) ;
- revenu de 2017 x revenu de 2019 d'une même famille : l'INSEE donne une variation sur un an, en 2012-2013, et la dit peu fiable en niveau [8] ;
- mois de naissance x frères et sœurs, résidence alternée x revenu, emploi et famille en 2017, âge des enfants des allocataires.

## 4. La recette

Essayée avec le constructeur de `design/synthetic.md` (`1b5eb10`), sur 100 000 familles tirées du vrai fichier : 2 s, 0,6 Go, fichier de 1,7 Mo. Le revenu médian est juste à 0,2 % près pour les couples, 1,2 % pour les parents seuls.

```yaml
start: {file: families.parquet, rows: 100000, sorted_by: [home, jobs, children, born_1, born_2, parent_age]}
steps:
- {add: month_1, tables: [births_by_month.csv]}                       # une table par enfant, jusqu'à 6
- {add: month_2, when: {children: {min: 2}}, tables: [births_by_month_2.csv]}
- {band: size, of: persons, classes: {2: 2, 3: 3, 4: 4, 5: 5}}
- add: couple_2017                                                     # revenu déclaré par unité
  when: {home: couple with children}
  tables: [couple_2017.csv, size_2017.csv]
  partial: [size_2017.csv]                                             # 4 et 5 personnes seulement
  counted: persons
  shape: logistic
  link: {to: jobs, strength: jobs_and_income}                          # supposé, 0,3 à 0,7
- {add: alone_2017, when: {home: one parent}, tables: [alone_2017.csv], counted: persons, shape: logistic,
   link: {to: jobs, strength: jobs_and_income}}
- {mix: living_2017, of: {couple_2017: 1, alone_2017: 1}}
- {amount: income_2017, multiply: [living_2017, consumption_units]}
rules:
- name: {en: Two children of the same year are twins, fr: Deux enfants de la même année sont jumeaux}
  when: {children: {min: 2}, born_2: {min: born_1, max: born_1}}
  must: {month_2: {min: month_1, max: month_1}}
```

[`lot-13/census.py`](lot-13/census.py) écrit `families.parquet`. **Ces étapes suffisent pour une ligne par famille.** Ce qui manque :

1. **Passer aux personnes.** Le constructeur garde une ligne par famille, et son auteur ne prévoit pas de table par personne. Une fonction du projet lit la ligne et crée les parents et les enfants ; [`lot-13/size.py`](lot-13/size.py) montre l'assemblage. Un couple ni marié ni pacsé fait deux foyers fiscaux.
2. **Le partage du revenu entre les parents** : une étape `add` de plus, avec [7] ou une hypothèse.
3. **Un écart minimal entre deux naissances** : 2,0 % des familles de deux enfants ou plus ont moins de neuf mois entre les deux premiers. Une règle ne sait pas additionner des mois. Sans effet visible sur les totaux : le laisser et le dire.
4. **La force du lien entre 2017 et 2019** : avec 0,9, 11 % des familles gagnent 10 % ou plus ; avec 0,8, 28 %. L'INSEE trouve environ un quart des personnes en un an [8]. Prendre 0,8, avec une fourchette de 0,6 à 0,9 : c'est une hypothèse.

**Pour les lots 15 et 16**, le recensement donne déjà le statut du logement et le département. Le loyer, l'épargne et les revenus de chaque mois n'y sont pas, et il faudra ajouter les logements sans enfant.

## 5. La taille

**100 000 familles, 360 000 personnes** : une ligne pour 84 familles. Le plus petit groupe jugé qui compte (parents seuls de deux enfants au CF, 14 500 familles) a 170 lignes. Un plafond d'ARS déplacé de 1 % touche environ 400 lignes ; il en faut 100 pour connaître le changement à 10 % près (`design/synthetic.md`).

| Familles inventées, année 2019, quatre prestations | Temps | Mémoire |
|---|---|---|
| 50 000, d'un bloc | 23 s | 2,0 Go |
| 100 000, par blocs de 25 000 | 24 s | 1,1 Go |
| 200 000, par blocs de 25 000 | 49 s | 1,1 Go |

Un processus. Doubler le temps pour comparer une réforme à la loi. Vider la mémoire après chaque bloc (`gc.collect`) : sans cela, 200 000 familles ont pris 5,4 Go.

**OpenFisca en 2019, allocation de base de la Paje.** Pour un enfant né avant avril 2018, il donne 189,85 € en décembre 2019. L'instruction officielle donne **185,54 €**, montant gelé [9], et les fichiers de la CNAF aussi. J'estime l'excès à 1 ou 2 % de la dépense de l'année, à mesurer sur la table. À annoncer ou à corriger dans le lot 14. Sans effet en 2026.

## 6. Sources

Toutes ouvertes le 31 décembre 2026. CNAF et INSEE : Licence Ouverte 2.0.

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
