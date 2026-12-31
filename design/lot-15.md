# Lots 15 et 16 : aides au logement, RSA, prime d'activité

Étude du 31 décembre 2026. Aucune prestation n'est calculée ici. Les sections 1 et 2 ont été enregistrées avant le reste (`9e01b9c`).

**En huit lignes**

1. **Aides au logement (lot 15) : oui, à tenter.** Le recensement donne le statut du logement, deux fichiers ouverts donnent les loyers. Il manque les ménages sans enfant et le revenu selon le statut du logement.
2. **RSA : pas encore.** Il dépend de trois mois de revenus et des ménages les plus pauvres, ce que nos tables ont de moins sûr.
3. **Prime d'activité : non**, pas pour un chiffrage. Même la DREES, avec les vrais revenus de chaque mois, trouve sans droit 13 % des foyers payés.
4. **Un seul blocage pour tout : les ménages pauvres.** La section 2 donne les chiffres que la population doit retrouver avant tout calcul.
5. **`fr-families-2019` ne suffit pas** : 6 foyers sur 10 qui touchent ces aides n'ont pas d'enfant à charge.
6. **Trouvé** : un fichier ouvert de l'INSEE donne, pour 2,4 millions de salariés, les jours payés, le salaire et le chômage de 2019. C'est la piste pour les mois sans salaire.
7. **Recours** : montrer d'abord « si tous demandent », puis une fourchette publiée, la même avant et après la réforme. Jamais un taux réglé pour retrouver le total.
8. **À corriger dans `lot-10.md`** : la cible de 1,76 M de foyers pour le RSA est trop basse ; c'est 2,34 M.

## 1. Le juge : les chiffres publiés de 2019

Même année que les autres populations, France métropolitaine. Trois sortes de chiffres :

- **le total de l'année**, tous régimes (CNAF) : nombre moyen de foyers et dépense ;
- **le partage par groupe** en décembre 2019, caisses d'allocations familiales seules (CNAF). Il juge des **parts** ;
- **les foyers qui ont droit**, qu'ils demandent ou non (DREES, enquête et dossiers appariés). C'est ce que l'outil calcule.

| 2019 | Foyers payés, milliers | Dépense, M€ | `ben_tr_nat`, `dep_tr_nat` |
|---|---|---|---|
| Aides au logement, les trois | 6 052,6 | 15 887,9 | l. 294 ; l. 1037, 46 et 51 |
| … APL / familiale (ALF) / sociale (ALS) | 2 893,7 / 1 051,1 / 2 107,8 | 7 567,9 / 3 509,8 / 4 810,2 | l. 98, 97, 499 ; l. 1037, 46, 51 |
| RSA, sans la prime de Noël, créances et indus compris | 1 695,2 | 9 994,5 | l. 101 ; l. 1047 moins l. 61 |
| Prime d'activité | 4 178,3 | 9 401,3 | l. 504 ; l. 465 |

| Part des foyers, % | Logement | RSA payé | RSA, ont droit (2018) | Prime payée | Prime, ont droit (fin 2021) |
|---|---|---|---|---|---|
| Seul, sans enfant | 53,0 à 56,3 | 55,5 | 52,8 | 53,2 | 51,5 |
| Seul avec enfants | 20,1 à 21,6 | 31,3 | 29,3 | 19,6 | 13,3 |
| Couple sans enfant | 6,3 à 6,8 | 2,7 | 4,6 | 6,5 | 10,5 |
| Couple avec enfants | 17,3 à 18,6 | 10,5 | 13,4 | 19,6 | 24,5 |
| Parc public / privé (droits : locataires) | 40,7 / 59,3 | | 31,8 / 35,0 | | 54,1 ensemble |
| Propriétaire (logement : accédant) / logé gratuitement | 5,3 / hors champ | | 14,7 / 18,6 | | 27,2 / 18,6 |
| Zone 1 / 2 / 3, locataires | 17,2 / 48,0 / 34,8 | | | | |
| Étudiants et apprentis, locataires | 15,8 | exclus | exclus | | |
| Moins de 25 ans / 65 ans ou plus | 20,2 / 12,8 | 4,5 / 1,3 | 1,9 / hors champ | 17,5 / 0,3 | |
| **Aucun revenu dans le trimestre** | | **63,5** | | | |
| Touche aussi l'autre prestation | | 22,3 (prime) | 22,2 | 8,9 (RSA) | 9,8 |

- Première colonne : la borne basse des personnes seules retire les foyers-logements, en supposant que tous y vivent seuls. C'est mon hypothèse ; décembre 2019 en compte 436 400, 7,1 % des foyers et 6,3 % des montants.
- Dernière colonne : la DREES publie ces parts pour ceux qui touchent la prime et pour ceux qui ne la demandent pas ; je les ai additionnées, sur son estimation basse.
- **Aucun fichier ouvert de la CNAF, à ma connaissance, ne donne ces aides selon le revenu du foyer**, sauf le revenu trimestriel des foyers au RSA. L'INSEE comble une partie du trou : voir le contrôle par dixième, en fin de section 2.
- [`lot-15/published.csv`](lot-15/published.csv) donne les 201 chiffres avec leur fichier, leurs lignes et leurs colonnes ; [`lot-15/judge.py`](lot-15/judge.py) le refait.

**Pourquoi 1,76 M est trop bas.** `lot-10.md` proposait de viser 1,76 million de foyers ayant droit au RSA. Ce nombre est celui de l'enquête, qui compte 1,16 million de foyers payés quand les caisses en paient 1,7 : la cible serait trop basse de 25 %. Celle ci-dessous part des paiements réels.

## 2. Les tolérances, fixées avant le calcul

Honnêteté : je connaissais les essais grossiers du lot 10 (logement 4,18 M de foyers, RSA 1,47 M, prime 6,81 M) et les études sur le non-recours. Ses tolérances provisoires (15 % pour le total des aides au logement, 3 points pour des parts par dixième) sont remplacées. Rien d'autre n'a été compté avant ce commit.

| | Cible | Total | Parts | Pourquoi |
|---|---|---|---|---|
| **Logement**, sans les foyers-logements | 5,62 M de foyers ; 14,9 Md€ | **± 10 %** | ± 4 points : zone, parc, famille, âge, étudiants | 5 % d'erreur sur le revenu d'une personne seule à 12 000 € par an déplace son aide de 20 € par mois, soit 9 % de l'aide moyenne (219 €) |
| **RSA, ont droit** | 2,34 M (2,30 à 2,45) ; 13,2 Md€ | **± 15 %** | ± 4 points : famille, logement, âge, prime | La cible elle-même varie de 6 % ; le reste pour le revenu, qui réduit le RSA euro pour euro |
| … sans aucun revenu dans le trimestre | 63,5 % | | ± 5 points | Mesuré chez ceux qui sont payés, pas chez tous ceux qui ont droit |
| **Prime, ont droit** | 6,6 à 8,2 M ; 11,6 à 16,5 Md€ | Dans l'intervalle | ± 4 points : famille, logement, revenu, RSA | **Ne juge presque rien** : l'intervalle est trop large |

**D'où viennent les cibles.**

- Logement : total de l'année moins la part des foyers-logements en décembre.
- RSA : foyers payés, dont 91 % en logement ordinaire, divisés par la part de ceux qui demandent (66 %, de 63 à 67 %) ; dépense : 90 % en logement ordinaire, divisée par 68 %.
- Prime : la borne basse est l'estimation de la DREES fin 2021 ; la haute part des paiements de 2019 et du non-recours le plus fort (52 % des foyers, 46 % des montants).

Le calcul pour une personne seule prend les taux d'OpenFisca : 2,83 % pour la famille, 0,45 à 0,68 % pour le loyer.

**Ce qui se passe à la fin.**

- **Total hors tolérance** : la prestation reste refusée.
- **Total juste, groupe hors tolérance** : la prestation est montrée, le groupe est marqué « non vérifié ».
- **Prime d'activité** : tout réussir est nécessaire, pas suffisant. Elle reste « non vérifiée » : l'essai du lot 10, avec des revenus lissés sur l'année, tombait déjà dans l'intervalle.
- On ne corrige qu'une erreur trouvée dans une source, jamais un écart. Aucun de ces chiffres ne sert à construire la population.

### Avant toute prestation : la population a-t-elle assez de ménages pauvres ?

Ces prestations vivent du bas de la distribution, **avant** prestations et impôt. L'INSEE la publie par statut du logement et par type de ménage ([`lot-15/low_incomes.csv`](lot-15/low_incomes.csv), revenu déclaré par unité de consommation, 2019) :

| | Personnes sous 12 984 € (60 % de la médiane) | Leur revenu médian | 1er décile | 2e décile |
|---|---|---|---|---|
| Ensemble | 21,6 % | 7 880 € | 7 400 € | 12 350 € |
| Propriétaire | 9,2 % | 9 800 € | 13 420 € | 17 170 € |
| **Locataire HLM** | **54,6 %** | 6 930 € | 1 350 € | 5 120 € |
| Locataire du privé | 32,3 % | 7 200 € | 4 150 € | 8 770 € |
| Homme seul / femme seule | 25,4 / 24,0 % | 6 080 / 8 360 € | 3 770 / 7 020 € | 10 500 / 11 710 € |
| Couple sans / avec enfants | 8,0 / 19,9 % | 9 550 / 8 280 € | 14 090 / 8 300 € | 17 810 / 13 030 € |
| **Parent seul** | **44,4 %** | 6 520 € | 960 € | 5 690 € |

**Condition d'entrée** : pour chaque ligne, la part à **± 3 points** et le revenu médian des pauvres à **± 10 %**. Hors de là, ne pas lancer le calcul : corriger la table. Raison : 3 points sur 54,6 % font 5 % des locataires HLM pauvres, et 10 % sur 580 € par mois font 58 €, soit 10 % du RSA d'une personne seule (560 €). Si la table est construite avec ces chiffres, les retrouver ne prouve que la construction ; les juges restent ceux du tableau précédent.

### Ajouté après le premier commit, avant tout calcul

- **Contrôle par dixième.** L'INSEE donne la part des aides au logement dans le revenu disponible des trois premiers dixièmes : 12,3, 6,4 et 2,8 % ; locataires HLM 5,4 %, du privé 2,6 %. Tolérance : ± 15 % de la valeur (10 % pour l'aide, 5 % pour le revenu). Hors de là, le résultat par dixième est « non vérifié ». Tant que RSA et prime ne sont pas calculés, retirer du revenu leur part publiée avec l'AAH et le minimum vieillesse (19,2, 10,9 et 6,1 %).
- **Si le lot 15 laisse de côté les accédants** à la propriété : comparer aux seuls locataires, 5,32 M de foyers et 14,3 Md€, mêmes tolérances.
- **Assez de foyers sans rien ?** Fin 2019, les caisses payaient le RSA à 1,07 M de foyers sans aucun revenu dans le trimestre, dont environ 0,97 M en logement ordinaire si la part de 91 % vaut aussi pour eux. La population doit en contenir **au moins autant**, quel que soit le recours. C'est le test le plus simple. Le fichier dit « ressources du foyer sur le trimestre », sans préciser lesquelles.

## 3. Ce que la population doit porter

Pour les auteurs de `fr-families-2019` et de la France détaillée. « Recensement » : fichier détail Individus 2020.

| Colonne | Pour | Source ouverte | État |
|---|---|---|---|
| **Tous les ménages**, sans enfant compris | Tout | Recensement | **Manque** : 63 % des foyers aidés pour le logement, 58 % au RSA, 60 % à la prime |
| **Plusieurs foyers dans un logement** : un adulte de 25 ans chez ses parents a son propre RSA | RSA, prime | Recensement, lien et âge | Manque : 10 % des foyers au sens du RSA, 15 % pour la prime |
| **Statut du logement** : propriétaire, HLM, privé vide, meublé, gratuit | Tout | Recensement, `STOCD` | À ajouter. Ne distingue pas l'accédant |
| **Zone 1, 2, 3** | Logement | Recensement, canton-ou-ville ; zone par commune dans OpenFisca | À construire, approché |
| **Loyer du mois**, sans les charges | Logement | HLM : RPLS 2019, par département. Privé : carte des loyers 2018, par commune, loyers d'annonce, ramenés aux baux en cours par les observatoires locaux | À construire, avec pièces et surface du recensement |
| **Étudiant, boursier, apprenti** | Logement ; exclus du RSA | Recensement (`ETUD`, `EMPL`) | Boursier : pas trouvé, hypothèse |
| **Revenu de chacun en 2017** : salaire, chômage, pension, indépendant | Logement, droits de 2019 | Filosofi 2017, par statut du logement et par type, à part | Familles seulement, **tout compté en salaire** |
| **Revenu de chaque mois de 2019**, par nature et par personne | RSA, prime | INSEE, *Base tous salariés* 2019 [8] : début, fin, jours payés, salaire net, chômage, âge, sexe, département | **Manque.** Je n'ai lu que le dictionnaire. Sans le ménage ni les indépendants |
| **Sans emploi aujourd'hui** | Logement : abattement | Recensement, `TACT` | Janvier 2020, à raccorder au revenu de 2017 |
| **Épargne et biens** | Logement au-delà de 30 000 €, RSA | INSEE, patrimoine début 2024 [9], par niveau de vie | Lien avec le statut du logement pas trouvé : calculer avec et sans |
| AAH, pension alimentaire, titre de séjour | RSA, prime | Pas trouvé | Hypothèse à afficher |

**Les chiffres de pauvreté à respecter, dans l'ordre**

1. **Avant prestations** : [`lot-15/low_incomes.csv`](lot-15/low_incomes.csv), selon le statut du logement **et** selon le type de ménage. Une table juste par type peut être fausse pour les HLM.
2. **Au moins 0,97 M de foyers sans aucun revenu pendant trois mois.**
3. **Niveau de vie médian des plus pauvres**, une fois les prestations calculées (INSEE, TI12 et TI13, 2019, relevés dans `fr-families-2019`) : sans emploi, 11 210 €, en couple comme seul avec enfants ; parent seul de trois enfants, 13 450 €, de quatre ou plus, 11 010 €. **C'est là que `fr-families-2019` est de 22 à 42 % trop haut.** Un RSA calculé dessus serait faux, sans que son total le montre forcément.
4. **À la fin**, à montrer sans le viser : 14,5 % de personnes pauvres ; 35,4 % en HLM, 22,1 % chez les locataires du privé, 29,0 % dans les familles d'un parent seul (Filosofi 2019).

**Le loyer compte moins que le revenu.** En 2021, 79 % des locataires aidés avaient un loyer au moins égal au plafond (92 % pour l'ALF et l'ALS, 64 % pour l'APL) [10] : le montant du loyer ne change alors presque plus rien.

**Pour contrôler les mois fabriqués** : chez les foyers à la prime ou au RSA qui ont travaillé en 2023, l'écart entre le meilleur et le pire mois de salaire dépasse 1 004 € une fois sur deux, et 92 % changent d'au moins 50 € d'un mois à l'autre [7]. Ce sont des foyers payés, pas tous ceux qui ont droit.

## 4. Le recours

| | Ne demandent pas | Source |
|---|---|---|
| RSA | 34 % des foyers, 32 % des montants (2018) ; 33 à 37 % des foyers (fin 2021) | [4], [6] |
| Prime d'activité | 48 à 52 % des foyers, 43 à 46 % des montants (fin 2021) | [5] |
| Aides au logement | **Aucune mesure nationale trouvée.** Moins de 1 % à la CAF du Havre en 2000, chez des familles qu'elle connaissait déjà | [11] |

**Ma recommandation, en cinq lignes**

1. **Montrer d'abord « si tous ceux qui y ont droit demandent ».** C'est ce que l'outil calcule, et ce que la DREES permet de juger.
2. **Pour le coût, multiplier par la part publiée**, en fourchette : RSA 63 à 68 %, prime 54 à 57 %. Le même taux pour tous, avant et après la réforme. Logement : 100 %, écrit comme une hypothèse.
3. **Ne jamais choisir le taux pour retrouver le total payé.** Ma cible du RSA vient déjà de ce total : le retrouver ne prouverait rien de plus. L'écart qui reste s'affiche.
4. **Les taux par groupe se montrent à côté**, hors du calcul : ils viennent de la même enquête que le juge.
5. **Dire qu'une réforme change aussi le recours.** Celle de janvier 2019 aurait à elle seule ajouté 18 % de foyers à la prime, mieux informés (étude citée par la DREES [5]).

## 5. Ce qui ne sera pas conclu, et mon avis

- **Le coût d'une réforme de la prime d'activité** : si tous demandaient, la dépense monterait de 77 à 85 % [5].
- **Qui est aidé, ménage par ménage**, et l'effet près d'un seuil.
- L'emploi, les départements, l'outre-mer, les foyers-logements, les fraudes et les trop-perçus.
- **2019 n'est pas aujourd'hui.** Depuis janvier 2021, les aides au logement ne lisent plus les revenus d'il y a deux ans. En 2025, les trois mois lus par le RSA et la prime ont été décalés d'un mois (lu dans OpenFisca, à vérifier dans les textes).

**Le lot 16 peut-il être assez juste, avec des données ouvertes, pour une administration ? Non, pas comme un chiffrage.**

- **La référence elle-même se trompe.** Avec une vraie enquête, la DREES trouve sans droit 17 % des foyers payés au RSA et 39 % de ceux payés à la prime (2018) [4] ; encore 13 % pour la prime avec les revenus réels de chaque mois (2021) [5]. Une table fabriquée ne fera pas mieux.
- **Pour la prime, rien ne permettrait de voir l'erreur** : la cible va de 6,6 à 8,2 M de foyers.
- **Pour le RSA, le juge est sérieux.** S'il est passé un jour, montrer le RSA avec sa fourchette. Sinon, il reste refusé.

**Ce que je ferais, dans l'ordre**

1. **Lot 15**, dès que la population a tous les ménages, le statut du logement et assez de ménages pauvres.
2. **Des cas types** pour le RSA et la prime : l'utilisateur décrit une famille et lit ses droits avant et après. Aucune population à fabriquer.
3. **RSA**, après un essai du fichier des salariés : ses mois sans salaire, répartis dans les ménages, laissent-ils au moins 0,97 M de foyers sans revenu ?
4. **Prime d'activité : ne pas l'ouvrir en total.** La décision 8 de `HANDOVER.md` (« ouvrir, non vérifiée ») vise une politique sans chiffre officiel. Ici, les chiffres existent, et ils disent que nous ne saurions pas si nous sommes faux.

**À décider par Lucas.** Le fichier des salariés est un `.zip`, que le `robots.txt` de l'INSEE ferme aux programmes. Une personne peut-elle le télécharger (55 Mo, page [8]) ?

## 6. Sources

Ouvertes le 31 décembre 2026, sauf mention. SHA-256 : début.

| | Source | Où elle a été lue | SHA-256 |
|---|---|---|---|
| [1] | CNAF, `ben_tr_nat`, `dep_tr_nat`. Licence Ouverte 2.0 | Copies de cette machine, prises sur data.caf.fr le 31 décembre à 00:50 UTC, avant de lire son `robots.txt`, qui ferme `/api/` | `7a4f30f20340`, `9326084ca37d` |
| [2] | CNAF, décembre 2019, 11 fichiers par groupe. Licence Ouverte 2.0 | Interface `tabular-api.data.gouv.fr`, qui n'a pas de `robots.txt` | Dans `judge.py` |
| [3] | INSEE, Filosofi 2019, revenus déclarés et disponibles, métropole | Copies de cette machine, prises le 30 décembre ; [page](https://www.insee.fr/fr/statistiques/6036907) | Dans `judge.py` |
| [4] | DREES, [dossier 92](https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-02/DD92.pdf), février 2022, tableaux 4, 8 et 11 | Page du site | `0c96600a3fb6` |
| [5] | DREES, [Études et résultats 1379](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2026-07/ER1379_Non-recours_PA.pdf), juillet 2026, tableaux 1 et 2. « Reproduction autorisée sous réserve de la mention des sources » | Page du site | `222853d711e0` |
| [6] | DREES, [Études et résultats, non-recours au RSA fin 2021](https://drees.solidarites-sante.gouv.fr/publications-communique-de-presse/etudes-et-resultats/260506-non-recours-au-rsa-fin-2021), 2026 | Page du site | `3a56bfef7133` |
| [7] | CNAF, [Analyses statistiques n° 8](https://caf.fr/sites/default/files/medias/cnaf/Nous_connaitre/Recherche_et_statistiques/Analyses_statistiques/CNAF_n%C2%B08_Analyses_statistiques.pdf), 2026 | Page du site | `5dbc3162176c` |
| [8] | INSEE, [Base tous salariés 2019, fichier détail](https://www.insee.fr/fr/statistiques/5542536), 2 359 527 salariés | Dictionnaire de la page ; **fichier non ouvert** | `faf2a1dd12e1` |
| [9] | INSEE, [montants de patrimoine brut](https://www.insee.fr/fr/statistiques/8894780), début 2024 | Page du site | `1d114bf09ef0` |
| [10] | Ministère du logement, [aides personnelles au logement, bilan 2021](https://www.ecologie.gouv.fr/sites/default/files/Chiffres-clefs-APL-2021.pdf), p. 27 | Page du site | `7b806f500672` |
| [11] | CNAF, dossiers d'étude 12 (2000) et 173 (2014) | caf.fr | `1a75f213ebd6`, `4772580bb311` |
| [12] | Loyers : carte 2018 et observatoires (data.gouv.fr `5fc7bd499a1944cb674fd064`, `56fd90e8c751df174ac485cb`, Licence Ouverte 2.0), RPLS du SDES (licence non lue) | Lus pour le lot 10 | Dans `lot-10/sources.tsv` |

**Ce que je n'ai pas pu ouvrir** : le bilan 2019 des aides au logement (page introuvable, 404) ; la page de l'OCDE sur l'instabilité des revenus (refusée, 403) ; les mentions légales de la DREES (404), donc pas de licence lue pour [4] et [6]. **Je n'ai pas de source vérifiée** pour le croisement revenu, statut du logement et type de ménage ensemble, ni pour le patrimoine des locataires. Règles et pages peuvent avoir changé depuis : relire avant de coder.
