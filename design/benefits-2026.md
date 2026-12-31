# Les prestations de 2026 : OpenFisca comparé aux textes officiels

Étude du 30 décembre 2026, avant les lots 14 à 16. Version : OpenFisca-France 177.1.10. Chaque montant officiel a été lu dans le texte cité en section 6. Le test [`tests/computation/test_benefit_amounts.py`](../tests/computation/test_benefit_amounts.py) refait la comparaison : il échoue si une nouvelle version d'OpenFisca change un montant.

**En huit lignes**

1. **Les montants sont justes.** 118 paramètres comparés, aux dates où ils changent en 2026 : aucun écart.
2. OpenFisca contient les hausses d'avril et d'octobre 2026, et le Smic de décembre. La phrase contraire de [`lot-10.md`](lot-10.md) valait pour une version plus ancienne.
3. **Les calculs suivent la loi au centime ou à l'euro près**, sauf quatorze écarts (section 3). L'outil en corrige neuf : jumeaux de moins de 3 ans, jumeaux de 14 ans ou plus, mois de la Paje, âge de la rentrée scolaire, complément familial après une réforme, AAH avec le minimum vieillesse, avec un loyer élevé, avec un salaire, avec une retraite et un salaire.
4. Écart gênant pour le RSA et la prime d'activité : OpenFisca lit les revenus des trois derniers mois. La loi lit, depuis 2025, ceux d'il y a quatre, trois et deux mois. Une option d'OpenFisca corrige cela.
5. Pour des jumeaux de 14 ans ou plus, OpenFisca oublie 76,51 € par mois d'allocations familiales. L'outil le corrige.
6. **Prêts** : complément familial, rentrée scolaire, allocation de base de la Paje, et allocations familiales sauf ces jumeaux.
7. **Prêts avec réserve** : soutien familial, RSA, prime d'activité, aides au logement, minimum vieillesse, AAH. Le calcul est bon une fois les écarts de la section 3 corrigés ; ce sont les données sur les ménages qui manquent.
8. **Absents d'OpenFisca** : le congé supplémentaire de naissance et le nouveau mode de calcul de l'aide à la garde d'enfants.

## 1. Les montants

En euros par mois, avant CRDS, en métropole, sauf mention contraire. « = » : pareil qu'à la date précédente. L'écart est partout de **0**.

### Ceux qui changent en 2026

| Montant | 1er janv. | 1er avril | 1er juil. | 1er oct. | 30 déc. | Dernière valeur | Officiel | Source |
|---|---|---|---|---|---|---|---|---|
| Base des prestations familiales (BMAF) | 474,37 | 478,16 | = | = | = | 04/2026 | identique | [1] |
| RSA, une personne | 646,52 | 651,69 | = | = | = | 04/2026 | identique | [2] |
| Prime d'activité, base | 633,21 | 638,28 | = | = | = | 04/2026 | identique | [2] |
| Prime d'activité, bonification au plus, en part de la base | 29,101 % | 37,7 % | = | = | = | 04/2026 | identique | [5] |
| Prime d'activité, bonification au plus à partir de (heures de Smic) | 120 | 138 | = | = | = | 04/2026 | identique | [5] |
| AAH | 1 033,32 | 1 041,59 | = | = | = | 04/2026 | identique | [2] |
| Âge de la majoration des allocations familiales | 14 ans | 18 ans | = | = | = | 03/2026 | identique | [5] |
| Smic horaire brut | 12,02 | = | 12,31 | = | 12,51 | 12/2026 | identique (hausses au 1er juin et au 1er décembre) | [6] |
| Smic mensuel brut | 1 823,03 | = | 1 867,02 | = | 1 897,35 | 12/2026 | identique | [6] |
| Loyer plafond, zone 1 : seul / couple / 1 enfant / enfant en plus | 333,14 / 401,78 / 454,10 / 65,89 | = | = | 336,97 / 406,40 / 459,32 / 66,65 | = | 10/2026 | identique | [7] |
| Loyer plafond, zone 2 | 290,34 / 355,38 / 399,89 / 58,21 | = | = | 293,68 / 359,47 / 404,49 / 58,88 | = | 10/2026 | identique | [7] |
| Loyer plafond, zone 3 | 272,12 / 329,88 / 369,88 / 53,01 | = | = | 275,25 / 333,67 / 374,13 / 53,62 | = | 10/2026 | identique | [7] |
| Forfait de charges / par enfant | 60,59 / 13,74 | = | = | 61,29 / 13,90 | = | 10/2026 | identique | [7] |
| Participation minimale au loyer (P0) | 39,56 | = | = | 40,01 | = | 10/2026 | identique | [7] |

### Ceux qui ne changent pas en 2026

| Prestation | OpenFisca et texte officiel, identiques | Dernière valeur | Source |
|---|---|---|---|
| Allocations familiales | 32 % de la BMAF pour 2 enfants (153,01 €), 41 % par enfant de plus (196,05 €), majoration pour âge 16 % (76,51 €), forfait 20,234 % (96,75 €) ; moitié au-delà du 1er plafond, quart au-delà du 2e | | [1] [5] |
| … plafonds annuels, 2 enfants | 79 980 € et 106 604 € ; + 6 664 € par enfant | 01/2026 | [3] |
| Complément familial | 41,65 % (199,15 €) ; majoré 62,48 % (298,75 €) ; plafond de base 24 853 €, + 25 % pour chacun des 2 premiers enfants, + 30 % ensuite, + 9 989 € si deux revenus ou parent isolé | 01/2026 | [1] [3] |
| Rentrée scolaire, par an | 89,72 / 94,67 / 97,95 % (429,01 / 452,67 / 468,36 €) ; plafond 22 274 €, + 30 % par enfant | 01/2026 | [1] [3] |
| Soutien familial | 42,2 % par enfant (201,78 €) ; 56,25 % sans aucun parent (268,97 €) | 11/2022 | [1] |
| Paje, allocation de base | 41,65 % (199,15 €) ou 20,825 % (99,58 €) ; plafonds de base 24 853 € et 29 694 € ; + 9 989 € et + 11 936 € si deux revenus ou parent isolé | 01/2026 | [1] [3] |
| RSA et prime d'activité, famille | + 50 % (2e personne), + 30 % (3e et 4e), + 40 % (enfant suivant) ; parent isolé d'un jeune enfant : 128,412 % + 42,804 % par enfant | 2009 et 2016 | [5] |
| … forfait logement | 12 % / 16 % / 16,5 % du montant pour 1, 2, 3 personnes | 2009 et 2016 | [5] |
| … pente de la prime | 59,85 % des revenus du travail s'ajoutent ; la bonification commence à 59 heures de Smic | 04/2025 | [5] |
| … RSA versé dès | 6 € | 2009 | [5] |
| Aides au logement, abattement R0, par an | 5 235 (seul) / 7 501 (couple) / 8 947 (1 enfant) / 9 148 / 9 498 / 9 851 / 10 202 / 10 554 ; + 346 | 01/2025 | [7] |
| … participation personnelle | P0 : 8,5 % du loyer et des charges au moins ; taux famille 2,83 à 1,73 % ; taux loyer 0,45 et 0,68 % | | [7] |
| … baisses | réduite au-delà de 3,4 fois le loyer plafond en zone 1, 2,5 fois ailleurs ; nulle à 4 et 3,1 fois ; − 5 € ; rien sous 10 € (sauf APL) | | [7] |
| Minimum vieillesse (Aspa), par an | 12 523,14 € seul ; 19 442,21 € en couple ; dès 65 ans | 01/2026 | [4] |

Les R0 ne bougent pas en 2026, ni en 2027 : c'est un gel voulu, pas un oubli d'OpenFisca [10].

## 2. Les familles

Métropole, novembre 2026, sans épargne. « Loi » : calcul à la main avec le barème officiel, ou chiffre publié dans une fiche publique (**en gras**, [8]). Aucun simulateur officiel n'a été utilisé : celui de la Caf refuse les accès automatiques.

| Famille | Prestation | Loi | OpenFisca | Écart |
|---|---|---|---|---|
| Une personne sans revenu, sans aide au logement | RSA | **651,69** | 651,69 | 0 |
| Une personne sans revenu, loyer 400, zone 2 | RSA ; logement | 573,49 ; 308 | 573,49 ; 308 | 0 |
| Couple, 2 enfants (5 et 8 ans), sans revenu, loyer 600, zone 2 | RSA | **1 022,75** | 1 021,99 | **− 0,76** |
| | logement | 498 | 498 | 0 |
| Parent seul, enfant de 5 ans, sans revenu, loyer 450, zone 2 | RSA ; logement | 713,54 ; 431 | 713,54 ; 431 | 0 |
| Une personne, 900 € nets, loyer 650, zone 1 | prime d'activité ; logement | 243,32 ; 194 | 243,32 ; 194 | 0 |
| Une personne, 1 500 € nets, loyer 400, zone 2 | prime d'activité | 227,48 | 227,47 | − 0,01 |
| Couple, 2 enfants, un salaire de 1 500 € nets, loyer 600, zone 2 | prime d'activité | 587,77 | 587,00 | **− 0,77** |
| | logement | 293 | 293 | 0 |
| 3 enfants, 87 000 € de ressources en 2024 | allocations familiales, nettes | **317,65** | 317,82 | **+ 0,17** |
| 3 enfants, 24 300 € en 2024 | complément familial, net | **198,16** | 198,15 | − 0,01 |
| Enfants de 7 et 12 ans, 20 000 € en 2024 | rentrée scolaire, nette, par an | **877,28** | 877,28 | 0 |
| Bébé, 22 000 € en 2024 | Paje, allocation de base, après CRDS | **198,16** | 198,16 | 0 |
| Bébé, 35 000 € en 2024 | la même, à taux partiel | **99,08** | 99,08 | 0 |
| Retraité, pension 800 € | minimum vieillesse | **243,59** | 243,59 | 0 |
| Couple retraité, pension 1 000 € | minimum vieillesse | **620,18** | 620,18 | 0 |
| Personne handicapée sans revenu | AAH | **1 041,59** | 1 041,59 | 0 |
| Salaire net passé de 1 500 à 1 000 € en août | prime d'activité | 278,83 | 304,51 | **+ 25,68** |
| Jumeaux de 18 ans, 20 000 € en 2024 | allocations familiales | 229,52 | 153,01 | **− 76,51** |
| Une personne, 14 900 € de ressources, loyer 400, zone 2 | logement | 0 | 6 | **+ 6** |
| Exemple du ministère, janvier 2024 : couple, 2 enfants, 11 500 €, loyer 500, zone 2 | logement | **406** | 406 | 0 |

## 3. Les écarts, et quoi en faire

| Écart | Ce que dit le texte | Que faire |
|---|---|---|
| **Mois de revenus**, RSA et prime d'activité | Moyenne d'il y a 4, 3 et 2 mois depuis le 28 février 2025 [5]. OpenFisca prend 3, 2 et 1 | Mettre l'entrée `departement_experimentation_rsa` à vrai pour tous : OpenFisca donne alors 278,83 € |
| **Jumeaux de 14 ans ou plus** | Tous les enfants sauf le plus âgé ouvrent droit à la majoration [5]. OpenFisca l'écarte pour deux enfants du même âge, et le dit dans son code | Corrigé dans `computation/openfisca_corrections.py`, pour tous les calculs. Ma lecture du texte est à confirmer par la Cnaf |
| **Aide au logement de 5 à 10 €** (hors APL) | Le seuil de 10 € se juge après la baisse de 5 €. OpenFisca le juge avant | Le dire. Petit : moins de 10 € par ménage touché |
| **AAH et minimum vieillesse** | L'AAH complète une pension ou le minimum vieillesse sans dépasser son propre montant (CSS, L. 821-1). OpenFisca verse les deux en entier dès 64 ans | Corrigé dans les familles types : entrée `aah_base_non_cumulable`, avec la part de chacun (CSS, D. 815-1) |
| **Loyer élevé et AAH** | L'aide au logement ne baisse pas avec le loyer si l'un des deux adultes reçoit l'AAH (CCH, D. 823-16). OpenFisca connaît l'exception, mais la lit dans une entrée à part, `handicap` | Corrigé dans les familles types : `handicap` est vrai pour qui reçoit l'AAH |
| **Complément familial avec un enfant de moins de 3 ans** | Tous les enfants doivent avoir 3 ans (CSS, L. 522-1). OpenFisca ne l'applique que si la Paje est versée : une réforme qui la retire donnerait le complément | Corrigé dans `computation/openfisca_corrections.py`, pour tous les calculs |
| **Jumeaux de moins de 3 ans** | Une allocation de base pour chacun (CSS, L. 531-3 ; fiche F2552). OpenFisca en verse une seule | Corrigé au même endroit |
| **Mois de l'allocation de base** | Du mois après la naissance au mois avant les 3 ans (fiche F2552). OpenFisca la verse aussi avant la naissance, et un mois de trop à un enfant qui n'est pas né le premier du mois | Corrigé au même endroit |
| **Âge de la rentrée scolaire** | 6 ans avant le 1er février suivant ; 11 et 15 ans dans l'année (CSS, R. 543-2). OpenFisca lit l'âge au 1er décembre | Corrigé au même endroit. Les familles types naissent le 1er janvier : l'âge donné est celui de l'année. Écrit à côté du chiffre |
| **Minimum vieillesse et salaire** | La part du salaire non comptée suit le Smic du 1er janvier (CSS, R. 815-29). Les familles types prennent celui de novembre : jusqu'à + 13 € par mois, + 22 € pour un couple | Écrit à côté du chiffre |
| **AAH et salaire** | Les revenus comptés sont ceux retenus pour l'impôt, donc après 10 % de frais, puis viennent les abattements de 80 et 40 % (CSS, R. 532-3, R. 821-4-1 et D. 821-9). OpenFisca ne retire pas les 10 % : − 8 € par mois pour 500 € bruts, − 74 € pour 1 500 €, − 116 € pour 2 350 €, et rien à 2 600 € où la loi donne 114 € | Corrigé dans les familles types : entrée `aah_base_ressources_deconjugalisee`. « Non vérifié » à côté du chiffre : aucun montant officiel trouvé pour confirmer cette lecture |
| **AAH, retraite et salaire** | La retraite compte après 10 %, puis après 20 % si elle est une des « pensions » de R. 821-4, II, 2° : je n'en suis pas certain. OpenFisca ne retire ni l'un ni l'autre, et ôte 30 % du salaire, ce que R. 532-5 réserve à qui vient de cesser son activité | Corrigé de la même façon, avec les 20 %. L'autre lecture est donnée à côté : 327 à 435 € pour une retraite de 600 € et un salaire de 900 € |
| **Allocations déduites du RSA** | Celles qui sont versées, donc après CRDS. OpenFisca les prend avant : − 0,76 € | Rien |
| **Avril à juin 2026** | Les décrets disent : à compter du 1er avril. Le ministère dit : au fil des déclarations, à compter de juin [2]. OpenFisca l'applique au RSA dès avril, et le mélange à l'ancien pour la prime d'activité | Simuler un mois à partir de juillet. Je ne suis pas certain du montant que la Caf applique mois par mois |

L'écart de 0,17 € juste au-dessus d'un plafond des allocations familiales vient de la fiche publique, qui compte en montants nets. OpenFisca suit le texte (D. 521-1), qui compte avant CRDS : rien à faire.

Autres limites, sans chiffre : OpenFisca prend le salaire net, alors que la loi prend le « montant net social » ; il ne teste pas la nationalité pour l'aide au logement.

## 4. Les réformes votées en 2025 et 2026

| Réforme | En vigueur ? | Dans OpenFisca ? | Source |
|---|---|---|---|
| Majoration des allocations familiales à 18 ans, et non 14, pour les enfants nés depuis le 1er mars 2012 | Oui, 1er mars 2026 | Oui, si la date de naissance est donnée | [5] [11] |
| Prime d'activité : bonification plus forte (37,7 %, atteinte à 138 heures de Smic) | Oui, 1er avril 2026 | Oui | [2] [5] |
| Congé supplémentaire de naissance : 1 ou 2 mois payés à 70 % puis 60 % du salaire plafonné | Oui, 1er juillet 2026 | **Non** | [9] |
| Aide à la garde d'enfants (CMG) en emploi direct, nouveau calcul | Oui, 1er septembre 2025 | **Non** : ancien calcul | [1] |
| Aides au logement : étudiants étrangers hors Union européenne, seulement s'ils remplissent les conditions d'une bourse | Oui, 1er juillet 2026 | **Non** | [7] |
| Aides au logement : abattement R0 gelé en 2026 | Oui | Oui | [7] |
| … et en 2027 | Au 1er janvier 2027 | Oui, de fait | [10] |
| RSA et prime d'activité : la part de l'employeur à la complémentaire compte comme revenu | Ressources reçues depuis janvier 2027 | **Non** | [11] |
| Loi de finances pour 2027 : ni hausse des aides au logement en octobre, ni de la prime d'activité en avril ; certains étudiants rattachés à un foyer aisé perdent l'APL | **Pas encore** | Non | [12] |
| Loi de financement de la sécurité sociale pour 2027 : un an de résidence pour certaines prestations familiales ; minimum vieillesse réduit pour les propriétaires et les personnes logées gratuitement | **Pas encore** ; un décret est prévu pour le minimum vieillesse | Non | [13] |
| Allocation de solidarité unifiée (RSA, prime d'activité et logement calculés ensemble) | **Non** : projet de loi | Non | [14] |

« Pas encore » : le Conseil constitutionnel a jugé les deux lois le 30 décembre 2026 et n'a pas censuré ces mesures (une réserve sur la condition de résidence). Leur promulgation n'était pas au Journal officiel que j'ai lu, arrêté au 30 décembre. **À vérifier avant toute simulation de 2027**, avec le gel éventuel des prestations familiales en avril : une annexe du projet le suppose, je n'ai trouvé aucun article qui le décide.

Pour 2027, OpenFisca prolonge les valeurs de 2026. Les plafonds de 2027 sont déjà publiés : rentrée scolaire 22 474 € et + 6 742 € par enfant ; Paje 25 077 € et 29 961 €, avec + 10 079 € et + 12 043 € [11].

## 5. Ce qui est prêt

| Prestation | Verdict | Ce qu'il faut dans la population | Ce qui manque |
|---|---|---|---|
| Allocations familiales | **Prêt**, sauf jumeaux | Nombre d'enfants, **mois et année de naissance**, ressources de N-2 | |
| Complément familial | **Prêt** | Les mêmes, et : deux revenus ou un, parent isolé | |
| Rentrée scolaire | **Prêt** | Les mêmes, et : enfant scolarisé de 6 à 18 ans | |
| Paje, allocation de base | **Prêt** | Les mêmes ; enfant de moins de 3 ans | |
| Soutien familial | **Avec réserve** | Parent isolé, pension alimentaire reçue ou non | La pension : pas dans les tableaux publiés utilisés jusqu'ici |
| RSA | **Avec réserve** | Revenus **de chaque mois**, sur 4 mois ; isolement ; logement (locataire, propriétaire, logé) ; épargne ; aide au logement | Revenus par mois, non-recours (34 % en 2018, voir `lot-10.md`) |
| Prime d'activité | **Avec réserve** | Les mêmes, **par personne** | Les mêmes ; non-recours |
| Aides au logement | **Avec réserve** | **Loyer, zone**, type de bailleur, salaires sur 12 mois, étudiant, boursier, épargne au-delà de 30 000 € | Loyers par zone et par revenu ; baisse de loyer des HLM non vérifiée |
| Minimum vieillesse | **Avec réserve** | Âge, pensions, autres revenus, vie en couple | Non-recours ; durée de résidence |
| AAH | **Avec réserve** | Taux de handicap, revenus | Le taux de handicap : pas dans les tableaux publiés utilisés jusqu'ici |
| Prime à la naissance | Montant juste (1 098,57 €), **non testé** sur une famille | Mois de naissance attendu | |
| PreParE | Montants justes, **non testé** sur une famille | Arrêt de travail d'un parent, durée travaillée avant | Le choix des parents |
| Garde d'enfants (CMG) | **Pas prêt** | Heures, coût, mode de garde | Le calcul de septembre 2025 |
| Congé supplémentaire de naissance | **Pas prêt** | Salaire, naissance, choix des parents | Tout le calcul |
| Allocation de solidarité unifiée | **Pas prêt** | | Une loi |

« Prêt » porte sur la règle et les montants. Aucun total national n'a été comparé ici : c'est le travail des lots 14 à 16.

**Net ou brut.** Les totaux nationaux de la CNAF sont **avant** CRDS (`lot-13.md`, section 1) : les comparer à `af`, `cf`, `ars`, `paje_base`. Les fiches publiques et les Caf donnent les montants **après** CRDS (0,5 %) : 152,25 € pour deux enfants, et non 153,01. Comparer avec `af_nettes_crds`, `cf_net_crds`, `ars_nette_crds`, `asf_nette_crds`, `ppa_nette_crds`. Le RSA, l'AAH et le minimum vieillesse n'ont pas cet écart dans les fiches.

## 6. Les sources, ouvertes le 30 décembre 2026

1. *Instruction interministérielle n° DSS/2B/2026/46 du 20 mars 2026 relative à la revalorisation au 1er avril 2026 des prestations familiales* […] : <https://bulletins-officiels.social.gouv.fr/sites/textes-officiels/files/2026-03/SFHS2607952J.pdf>
2. *Revalorisation annuelle des prestations sociales au 1er avril 2026*, ministère du Travail et des Solidarités, 31 mars 2026 : <https://solidarites.gouv.fr/revalorisation-annuelle-des-prestations-sociales-au-1er-avril-2026> ; les trois décrets du 30 mars 2026 : n° 2026-220 (RSA, JORFTEXT000053733826), n° 2026-222 (prime d'activité, JORFTEXT000053733855), n° 2026-229 (AAH, JORFTEXT000053734356), à l'adresse de [10]
3. *Instruction interministérielle n° DSS/2B/2025/177 du 18 décembre 2025 relative à la revalorisation, au 1er janvier 2026, des plafonds de ressources d'attribution de certaines prestations familiales* […] : <https://bulletins-officiels.social.gouv.fr/sites/textes-officiels/files/2025-12/SFHS2535630J_0.pdf>
4. *Circulaire Cnav 2025-29*, 22 décembre 2025 : <https://legislation.lassuranceretraite.fr/Pdf/circulaire_cnav_2025_29_22122025.pdf>
5. Codes en vigueur au 8 novembre 2026, données ouvertes LEGI de la direction de l'information légale et administrative : <https://echanges.dila.gouv.fr/OPENDATA/LEGI/>. Code de la sécurité sociale : L. 521-3, D. 521-1 et R. 521-1 (allocations familiales), L. 522-1, D. 522-1 et D. 522-2 (complément), D. 815-1, R. 815-1 et R. 815-29 (minimum vieillesse), L. 821-1 (AAH, version du 23 juillet 2026), D. 843-1 à D. 843-3, R. 843-1, R. 844-1 à R. 844-5 (prime d'activité). Code de l'action sociale et des familles : R. 262-1, R. 262-7, R. 262-9 à R. 262-11, R. 262-39 (RSA). CRDS : ordonnance n° 96-50 du 24 janvier 1996, articles 14 et 19
6. *Salaire minimum interprofessionnel de croissance (Smic)*, Insee, 3 décembre 2026 : <https://www.insee.fr/fr/statistiques/1375188> ; décret n° 2025-1228 du 17 décembre 2025 (JORFTEXT000053042520) ; arrêté du 22 mai 2026 (JORFTEXT000054126589) ; décret n° 2026-1082 du 25 novembre 2026 (JORFTEXT000055143987)
7. *Arrêté du 27 septembre 2019 relatif au calcul des aides personnelles au logement et de la prime de déménagement* (JORFTEXT000039160329), articles 6 à 16, versions du 10 septembre 2025 et du 1er octobre 2026 ; code de la construction et de l'habitation, L. 822-2, R. 822-3, D. 823-16 et D. 823-17. Même adresse que [5]. Exemple de 406 € : *Les aides personnelles au logement, Éléments de calcul*, avril 2024 : <https://www.ecologie.gouv.fr/sites/default/files/documents/Brochure-bareme-2024-APL.pdf>
8. Fiches de service-public.gouv.fr, à l'adresse `https://www.service-public.gouv.fr/particuliers/vosdroits/` suivie du numéro : F13213 (allocations familiales, 1er décembre 2026), F13214 (complément, 1er avril 2026), F1878 (rentrée, 4 août 2026), F2552 (Paje, 1er avril 2026), F815 (soutien familial, 1er avril 2026), F19778 (RSA, 1er avril 2026), F2882 (prime d'activité, 1er décembre 2026), F16871 (Aspa, 23 juin 2026), F12242 (AAH, 14 septembre 2026), F2300 (Smic, 1er décembre 2026), F1989 (frais professionnels : 10 %, de 509 à 14 555 € par personne, 15 avril 2026), F415 (retraites : 10 %, au moins 454 € par pensionné, 15 avril 2026)
9. *Congé supplémentaire de naissance : un nouveau droit pour mieux accompagner les parents dès le 1er juillet 2026*, ministère du Travail et des Solidarités : <https://solidarites.gouv.fr/conge-supplementaire-de-naissance>
10. *Décret n° 2026-1329 du 28 décembre 2026 relatif au calcul des aides personnelles au logement pour l'année 2027* (JORFTEXT000055379597), données ouvertes du Journal officiel : <https://echanges.dila.gouv.fr/OPENDATA/JORF/>
11. Même adresse : décret n° 2026-138 du 27 février 2026 (JORFTEXT000053594174) ; décret n° 2026-1129 du 2 décembre 2026 (JORFTEXT000055194799) ; arrêtés du 18 décembre 2026 sur les plafonds de 2027 (JORFTEXT000055333481 et JORFTEXT000055346299)
12. *Décision n° 2026-919 DC du 30 décembre 2026*, Conseil constitutionnel : <https://www.conseil-constitutionnel.fr/decision/2026/2026919DC.htm>
13. *Décision n° 2026-918 DC du 30 décembre 2026*, Conseil constitutionnel : <https://www.conseil-constitutionnel.fr/decision/2026/2026918DC.htm> ; texte final de l'article sur le minimum vieillesse : <https://www.senat.fr/tableau-historique/plfss2027.html>
14. *Avis du CNLE sur le projet de loi ASU : l'amorce d'une réforme de la protection sociale qui ne dit pas son nom ?*, ministère du Travail et des Solidarités, mai 2026 : <https://solidarites.gouv.fr/avis-du-cnle-sur-le-projet-de-loi-asu-lamorce-dune-reforme-de-la-protection-sociale-qui-ne-dit-pas-son-nom>

**Sites qui ont refusé.** Légifrance (erreur 403), remplacé par les données ouvertes de la même administration ; info.gouv.fr (403) ; urssaf.fr et boss.gouv.fr (connexion coupée) ; vie-publique.fr (page vide) ; simulateur de caf.fr (protégé contre les robots) ; Assemblée nationale (en maintenance).

**Non vérifié.** La baisse de loyer des HLM ; les barèmes des accédants, des foyers et de l'outre-mer ; les abattements de l'AAH avec un salaire, et les 20 % sur une retraite ; le texte complet des deux lois pour 2027, lues à travers les décisions du Conseil constitutionnel et le tableau du Sénat. Les étrangers, les familles recomposées et la garde alternée n'ont pas été testés.
