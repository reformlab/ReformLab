# Journal, étude du lot 10

Les prototypes `proto/` et leurs résultats, sauf ceux des prestations et du bonus, ont été supprimés quand le code du produit les a remplacés. Ils sont dans le commit `7acd04a`.

## 30 décembre 2026
- Lu : CLAUDE.md, HANDOVER.md, design/architecture.md, design/lot-6.md, _sources.md des populations, investment.json, src/reformlab/investment/, templates/schema.py et packs/, lot 9 (lot9wt).
- Ouvert (dl/index.tsv donne adresse et SHA-256) : DREES Minima sociaux 2022 fiche 35 et 2024 fiche 36 ; Cour des comptes, Le chèque énergie, février 2022 (143 p.) et ses données (zip, ODbL) dont la note CGDD du 8 mars 2021 (Prometheus). Assemblée nationale (rapport 2932, 2026) en maintenance le 30/12. vie-publique.fr demande JavaScript : non contourné.
- Chiffres officiels du chèque 2021 (RFR 2019, donc même année que nos revenus) : DREES 2022, tableau 2 p. 280 : 5 887 100 ménages, 148 € en moyenne ; part 1 UC / 1,25-2 UC / 2 UC et + : 46/34/20 % ; tranches 45/9/9/36 %. Série révisée (DREES 2024, graphique 1) : 5 939 milliers en 2021.
- Par dixième (chèque 2019, RFR 2017, métropole, modèle Prometheus du CGDD) : Cour des comptes 2022, tableau 12 p. 63 : D1 2 794 milliers (99,0 %), D2 1 690 (59,9 %), D3 553 (19,6 %) ; total 5 358 milliers (données de la Cour, TAB 20-1), 144 € en moyenne (TAB 20-3).
- budget.gouv.fr renvoie une page Incapsula, Légifrance un 403 : non contournés. Le Sénat s'ouvre.
- Sénat, rapport général PLF 2027 (l26-156-311-1) et avis énergie (a26-157-2), ouverts le 30/12/2026. FAIT MAJEUR : depuis la campagne 2025 (loi 2025-127 art. 173, arrêté du 31/7/2025), le chèque énergie se juge au FOYER FISCAL du titulaire du contrat d'électricité, plus au ménage (taxe d'habitation). Un chèque par logement. Barème inchangé (5 700/6 800/7 850/11 000). OpenFisca 175.0.18 garde la règle du ménage et les seuils de 2021 (10 800, 5 600, 6 700, 7 700).
  Campagne 2024 : 5,5 M automatiques ; 2025 : 3,8 M auto + 0,4 M sur demande = 4,2 M, 632 M€ émis, moyenne 151,43 € ; 2026 : 4,5 M auto, 682 M€ ; PLF 2027 : 5,1 M attendus, 755 M€ AE / 699 M€ CP.
- Bonus écologique : plus sur le budget de l'État, financé par les CEE.
- Malus CO2 et masse 2026 : service-public F35947 (vérifié 21/02/2026) et F35950 (01/03/2026). Coup de pouce véhicules électriques (ex-bonus) : F34014 -> F39188 (20/11/2026) : aucun montant réglementaire. MaPrimeRénov' : F35083 (01/09/2026).
- Anah, chiffres clés 2025 (ménages) : 307 731 logements, 3 812,5 M€ ; par geste 187 425 / 600,3 M€ (propriétaires occupants 180 612 / 576,4 M€).
- SDES, MaPrimeRénov' par geste 2024 (media 9634, 9635) et ampleur 2024 (9601, 9637) : nombre, coût, aide MPR et CEE par type de geste et par dixième de niveau de vie. Très utile.
- ADEME Car Labelling (data.gouv, lov2, 15/12/2026) : 3 604 modèles neufs avec CO2, masse, prix et malus, mais SANS nombre de ventes. SDES RSVERO (media 7226) : immatriculations 2010-2025 par énergie, masse et CO2 MOYENS seulement. Base de l'Agence européenne (CO2 par voiture immatriculée) : site en panne le 30/12/2026, non ouverte.

## Prototype du chèque énergie : choix et tolérances écrits AVANT tout calcul (30/12/2026, 20 h 10 UTC)

**Cible.** Campagne 2021 : revenus (RFR) de 2019, plafond 10 800 EUR par UC fiscale, taxe d'habitation au 1er janvier 2020.
Même année de revenus que nos populations. Officiel : DREES 2022 fiche 35 (5 887 100 ménages, 148 EUR en moyenne, répartitions
par UC et par tranche, France entière) ; série révisée DREES 2024 (5 939 000 avec réclamations).
Champ du prototype : France métropolitaine (déciles Filosofi). Officiel ramené à la métropole en retirant
35,3 % des ménages des DROM (DREES 2022, p. 281, texte ; ménages des DROM comptés dans le recensement 2020).
Par dixième : Cour des comptes 2022, tableau 12 (modèle Prometheus du CGDD, chèque 2019, RFR 2017, plafond 10 700) : 99,0 / 59,9 / 19,6 %.
Ce n'est pas la même année : c'est une seconde référence, moins solide.

**Tolérances.** Nombre de ménages : 10 %. Montant total : 10 %. Montant moyen : 5 %. Parts par UC et par tranche : 5 points.
Nombre couvert dans D1 et D2 : 15 %. D3 : 15 % aussi (je m'attends à un écart, les rangs se croisent).
Rattachement à l'énergie : nombre de bénéficiaires à 2 % du calcul direct ; énergie et taxe par dixième inchangées à 1e-6 près.

**Méthode.**
1. Recensement 2020, individus : un ménage = un logement ordinaire. Type (6 types Filosofi), âge de la personne de référence,
   statut d'occupation, nombre de personnes, UC OCDE, foyers fiscaux (règles de lot 9).
2. Ménages formés seulement d'étudiants de 25 ans au plus : retirés (déclarés par leurs parents). Variante : gardés.
3. Revenu déclaré par UC : grille, calage (raking) sur les neuf déciles Filosofi 2019 de chaque type, âge, occupation, taille.
4. RFR = 0,9 x revenu déclaré (abattement de 10 %, CGI art. 83 et 158-5). Variantes 0,85 et 0,95 : hypothèse, sans source.
5. Même calage sur les revenus disponibles. Dans une même ligne (type x âge x occupation x taille), le rang ne change pas du
   revenu déclaré au disponible : hypothèse. Elle donne le dixième de niveau de vie.
6. Règle de 2021 : RFR du ménage / UC fiscale (1 ; 0,5 ; 0,3), barème du décret, montant par ménage éligible. Envoi automatique :
   comparé aux chèques ENVOYÉS, pas aux chèques utilisés.
7. Règle de 2025 (foyer fiscal du titulaire du contrat) sur les mêmes revenus : revenu partagé entre foyers selon le nombre d'adultes
   qui travaillent ou ont une pension. Hypothèse. Titulaire = personne de référence. Hypothèse.
8. Rattachement à fr-households-2019 : dixième x personnes (5) x occupation x âge. A l'intérieur, RFR et énergie supposés indépendants.
Rien ne sera ajusté après coup. Variantes : déciles pesés par ménage ou par personne ; type seul au lieu des quatre critères.

## OpenFisca 175.0.18, un cas par prestation, valeur écrite à la main avant l'appel (proto/of_cases.py)
- cheque_energie 2021, 3 personnes, RFR 2019 12 000 : main 176, OpenFisca 176. OK.
- rsa mai 2024, seul, sans aide au logement : 635,71 / 635,71. Avec aide au logement : 559,42 (= 635,71 - 12 %). OK.
- ppa mai 2024, seul, 1 398,70 EUR net : main 258,33 ; OpenFisca 234,76. Expliqué : OpenFisca fait la moyenne de février, mars (montant 595,25)
  et avril (622,63) : (2 x 222,98 + 258,33)/3 = 234,76. Je n'ai pas vérifié dans un texte que la CAF fait ainsi.
- af mai 2024, 2 enfants : 149,26 ; nettes 148,51. ars 2024, un enfant de 6 à 10 ans : 418,49. asf, 2 enfants : 393,68 brut (mon chiffre à la main était net). OK.
- als mai 2024, seul, zone 2, loyer 400, sans revenu : L 278,28 + C 58,08 - Pp 37,91 - 5 = 293,45, moins CRDS = 291,98. OK, avec les paramètres d'OpenFisca.
- eligibilite_anah : plafonds de 2019 écrits en dur (14 360 / 18 409 hors IdF). Plafonds de 2026 : 17 363 / 22 259. PERIME, aucun montant.
- Aucune variable pour le bonus, le malus, le coup de pouce, MaPrimeRénov' (recherche dans model/ et parameters/).
- Chargement du système 6 s, chaque cas 1 à 3 s.

## Prototype, dans l'ordre
- Étape 1 (proto/census_homes.py, 3 min) : 29 451 578 ménages en métropole, 769 000 dans les DROM ; 562 000 ménages d'étudiants. Restent 28,9 M contre 27,98 M
  ménages fiscaux dans Filosofi 2019 (+3 %). Non corrigé.
- Déciles Filosofi : comptent-ils des ménages ou des personnes ? Le mélange des groupes ne tranche pas (écarts de 1 point dans les deux cas). Pages INSEE ouvertes :
  rien de clair. CHOIX avant tout résultat : des personnes (mon souvenir de la définition, à vérifier) ; variante : des ménages.
- Résultat 1, valeurs centrales (proto/result_central.txt) : 5 212 k chèques, 717 M€, moyenne 137,6 €. Tranches 36,8/11,6/11,6/40,1 % ; UC 44,7/35,3/19,9 % ;
  D1 99,9 %, D2 62,3 %, D3 8,6 %. MAIS le calage laisse un écart de 8,8 points à un décile publié : la méthode annoncée n'est pas respectée. A comprendre
  (contrôle des entrées, sans regarder la cible).
- Cause, trouvée sans la cible (proto/fit.py) : sous le 1er décile, je prolongeais une courbe. Or 10 % des familles monoparentales déclarent moins de 960 EUR par UC
  et 10 % des locataires HLM moins de 1 350 : la courbe prolongée des autres groupes ne laisse pas de place à ces ménages. Les déciles publiés se contredisent
  avec ma prolongation, pas entre eux.
- CORRECTION DE MÉTHODE APRÈS le résultat 1 (comme les cases de 250 EUR du lot 9) : on n'impose que ce que l'INSEE publie, 10 % de chaque groupe entre deux déciles ;
  la forme à l'intérieur vient de l'ensemble des ménages (uniforme sous le 1er décile). Les bornes des cases deviennent les déciles publiés eux-mêmes.
  Le résultat 1 reste écrit ; les tolérances ne bougent pas ; plus aucun changement de méthode central ensuite.
- Résultat 2 (méthode corrigée, tous les déciles rendus à 0,1 point ; proto/result_central_2.txt) : 5 197 k chèques, 783 M€, moyenne 150,8 €.
  Tranches 46,0/9,1/10,2/34,6 % ; UC 44,9/35,2/19,9 %. D1 100 %, D2 73,4 %, D3 6,8 %. C'est le résultat central, il ne bougera plus.
- Variantes (proto/result_variants.txt) :
    central                                        homes    28849  cheques    5197 k   783.5 MEUR  mean  150.8  D1-D3 % [100.   73.4   6.8]  bands [46.   9.1 10.2 34.6]  units [44.9 35.2 19.9]
    RFR = 0.85 x declared                          homes    28849  cheques    5676 k   843.2 MEUR  mean  148.5  D1-D3 % [100.   84.3  12.2]  bands [44.5  9.6  9.9 35.9]  units [45.  35.5 19.5]
    RFR = 0.95 x declared                          homes    28849  cheques    4751 k   730.2 MEUR  mean  153.7  D1-D3 % [99.6 61.6  3.4]  bands [47.9  9.  10.  33.1]  units [44.8 34.8 20.3]
    homes of students kept                         homes    29452  cheques    5344 k   803.1 MEUR  mean  150.3  D1-D3 % [100.   74.5   6.9]  bands [46.   9.1 10.3 34.6]  units [46.  34.6 19.4]
    deciles by type of home only                   homes    28849  cheques    5295 k   795.1 MEUR  mean  150.2  D1-D3 % [100.   79.3   4.2]  bands [46.4  8.2 10.6 34.9]  units [43.1 40.2 16.7]
    deciles count homes                            homes    28849  cheques    5309 k   789.8 MEUR  mean  148.8  D1-D3 % [99.3 74.9  9.8]  bands [44.7  9.1 10.3 35.9]  units [44.3 35.6 20.1]
    rank correlation 0.95: share covered by tenth % [95.2 62.2 18.9  3.6  0.2  0.   0.   0.   0.   0. ]
    rank correlation 0.9: share covered by tenth % [90.1 56.7 23.   8.   2.2  0.2  0.   0.   0.   0. ]
    tax household of the contract, part by earners homes    28849  cheques    5850 k   850.9 MEUR  mean  145.5  D1-D3 % [99.8 75.3 18.8]  bands [44.8  9.1 10.1 36. ]  units [52. 33. 15.]
    tax household of the contract, part 0.5        homes    28849  cheques    6047 k   875.2 MEUR  mean  144.7  D1-D3 % [100.   77.1  22.2]  bands [44.   9.2 10.1 36.7]  units [51.  33.9 15.1]
    tax household of the contract, part 0.7        homes    28849  cheques    5248 k   776.5 MEUR  mean  148.0  D1-D3 % [99.8 72.7  9.3]  bands [46.   9.3 10.6 34.1]  units [52.  32.  16.1]
    tax household of the contract, part 1.0        homes    28849  cheques    4853 k   722.7 MEUR  mean  148.9  D1-D3 % [98.5 63.7  6. ]  bands [47.3  9.   9.9 33.8]  units [53.6 30.3 16.1]
    homes with one tax household, k 23400.338376114898 several 5448.683270833949
    cheques in homes with several tax households: home rule 980.0023159442034 contract rule 1645.7140803743262

## Étape suivante, choix écrits avant : rattacher le droit au chèque à fr-households-2019, puis taxe carbone + chèque
- Réforme d'illustration : taxe carbone de 44,6 à 100 EUR/t (toutes énergies) et chèque doublé. Aucune réaction des ménages. Effet = avec la réforme - droit en vigueur.
- Deux façons : A. couper chaque ligne en autant de lignes que de droits possibles ; B. un tirage systématique par ligne (une ligne = un droit), sans ligne de plus.
- Contrôles : énergie et taxe par dixième inchangées (1e-6) ; bénéficiaires à 2 % du calcul direct, ramené au même nombre de ménages ; B à 1 % de A.
- Sensibilité du rattachement : clé complète (dixième, personnes, occupation, âge) contre dixième seul.
- Résultat (proto/result_combined.txt) :
    homes whose key is not in the census table, k 0.0
    carbon tax in force, MEUR 4763.656009133992  extra for 100 EUR/t 5917.1870606731645
    A full key: homes with a cheque 5137 k (direct, same number of homes 5270 k, gap -2.5 %), cost of doubling 789 MEUR
       % with a cheque  [100.   69.7   5.9   0.    0.    0.    0.    0.    0.    0. ]
       extra tax EUR    [127.5 152.8 177.4 194.7 204.8 213.8 233.2 233.9 244.8 239.9]
       extra cheque EUR [205.5  60.5   3.7   0.    0.    0.    0.    0.    0.    0. ]
       % losers, both   [22.3 68.7 86.1 89.8 91.4 92.7 94.7 94.4 94.9 92.4]
       losers, all: 82.7 %
    A tenth and units only: homes with a cheque 5266 k (direct, same number of homes 5270 k, gap -0.1 %), cost of doubling 802 MEUR
       % with a cheque  [100.   73.5   6.5   0.    0.    0.    0.    0.    0.    0. ]
       extra tax EUR    [127.5 152.8 177.4 194.7 204.8 213.8 233.2 233.9 244.8 239.9]
       extra cheque EUR [205.6  64.5   4.2   0.    0.    0.    0.    0.    0.    0. ]
       % losers, both   [22.7 68.  85.9 89.7 91.4 92.7 94.7 94.4 94.9 92.4]
       losers, all: 82.7 %
    same average cheque for all in a tenth (what a table of tenths can do): % losers [22.  69.8 86.  89.8 91.4 92.7 94.7 94.4 94.9 92.4]
    tax alone: % losers [75.3 83.1 86.5 89.8 91.4 92.7 94.7 94.4 94.9 92.4]
    B one draw per line: homes with a cheque 5154 k (direct, same number of homes 5270 k, gap -2.2 %), cost of doubling 789 MEUR
       % with a cheque  [100.   70.    6.2   0.    0.    0.    0.    0.    0.    0. ]
       extra tax EUR    [127.5 152.8 177.4 194.7 204.8 213.8 233.2 233.9 244.8 239.9]
       extra cheque EUR [205.2  60.7   3.9   0.    0.    0.    0.    0.    0.    0. ]
       % losers, both   [22.5 68.1 85.9 89.8 91.4 92.7 94.7 94.4 94.9 92.4]
       losers, all: 82.7 %
    lines: A 749802  B 485602
- Contrôles : A -2,5 % et B -2,2 % contre le calcul direct : HORS de la tolérance de 2 %. L'enquête et le recensement n'ont pas la même composition du 2e dixième. B à 0,3 % de A : dans la tolérance.

## Sources ouvertes pour les prestations et les voitures (30/12/2026)
- DREES, jeu 336 « Minima sociaux, RSA et prime d'activité » (Licence Ouverte 2.0, modifié le 11/12/2026) : métropole, 31/12/2019 : RSA 1 707 800 allocataires,
  prime d'activité 4 357 200. Dépenses 2019 (France, EUROS CONSTANTS DE 2025) : RSA 13 555 M€, prime 11 336 M€ ; 2025 : 12 634 et 10 715 M€.
- DREES DD92 (févr. 2022), p. du fichier texte l. 1626 et 1903 : non-recours RSA 34 % en 2018, 600 000 foyers non-recourants et 1,16 M recourants EN MÉTROPOLE, MÉNAGES ORDINAIRES.
  DREES ER 1370 (avril 2026) : 33 à 37 % fin 2021. DREES ER 1379 (juillet 2026) : prime d'activité, 48 à 52 % fin 2021 (43 à 46 % en masse : à relire dans le tableau).
- DREES, comptes de la protection sociale éd. 2025, fiche 10 : logement 16,9 Md€ en 2019, 16,1 en 2024. Fiche 8 : AF 12,7 en 2019, 13,8 en 2024 ; CF 2,3 / 2,5 ; ASF 1,8 / 3,3 ; ARS 2,0 / 2,2.
- DREES minima sociaux 2022 fiche 34 : 6 673 400 foyers avec une aide au logement fin 2020, +129 000 en un an.
- IPP, Perspectives budgétaires, chapitre 4 bonus-malus (juin 2026 ; le fichier servi aujourd'hui date du 5/10/2026) : 490 000 voitures neuves de ménages en 2022, bonus 502 M€,
  malus 101 M€ seulement (548 M€ de recettes totales) : les ENTREPRISES paient l'essentiel du malus. Sans bonus : -18,9 % de voitures électriques. Déficit bonus-malus 604 M€ en 2024.
- Site ecologie.gouv.fr, bilan 2019 des aides au logement : 404.

## Essai grossier des prestations, choix écrits AVANT (aucune tolérance : c'est un test de faisabilité)
Même table de ménages que le chèque, types 1 à 5 (sans les 10 % de ménages « complexes »), OpenFisca, décembre 2019 (x 12), revenus constants toute l'année et
égaux en 2017, 2018 et 2019 ; salaires avant 60 ans, pensions après ; couples : un ou deux actifs selon le recensement, moitié-moitié ; enfants de 8 ou 16 ans (selon les UC) ;
loyer 500 EUR (privé) ou 350 (HLM), zone 2 ; propriétaires sans aide au logement. Droits complets, sans non-recours. On compare aux effectifs de fin 2019.
Je m'attends à trop peu de prime d'activité (pas de temps partiel ni de mois sans emploi) et à une erreur sur le RSA (qui déclare zéro n'est pas toujours au RSA).
- Résultat (proto/result_benefits.txt ; 4 min, 7,8 Go de mémoire, 87 069 familles, 25,9 M de ménages sur 28,8 M) : droits complets, puis chiffre officiel
    RSA 1 465 k, 6,1 Md€ | 1 707,8 k allocataires, 13,6 Md€ (euros de 2025) ; éligibles 2018 en ménage ordinaire environ 1,76 M (1,16 + 0,6)
    prime d'activité 6 807 k, 16,0 Md€ | 4 357 k allocataires, 11,3 Md€ (euros de 2025) ; éligibles fin 2021 : 6,6 à 7,1 M
    aides au logement 4 180 k, 9,9 Md€ | environ 6 544 k, 16,9 Md€
    AF 4 607 k, 10,8 Md€ | 5 101 k, 12,7 Md€    CF 943 k, 2,35 | 907 k, 2,3    ARS 2 769 k, 2,04 | 3 135 k, 2,0    ASF 1 823 k, 4,1 | 803 k, 1,8
- Lecture : ce qui ne dépend que des enfants et du revenu annuel (AF, CF, ARS) tombe à -10, +4 et -12 % en nombre (champ plus petit : ni DROM, ni 10 % de ménages complexes).
  RSA : deux fois trop peu d'argent, le revenu annuel lissé cache les mois sans rien. Logement : loyers et zones inventés, étudiants absents. ASF : OpenFisca la donne à tout
  parent isolé, faute de savoir qui reçoit une pension. Prime : bon nombre d'éligibles par hasard ou non, je ne sais pas ; je m'attendais à moins. Rien n'est vérifié ici.

## Filosofi après 2021 (ouvert le 30/12/2026)
- INSEE, Sources et méthodes Filosofi, juin 2023, § 10.3 : les quantiles écartent « 25 % des personnes ». Les déciles comptent donc des PERSONNES : choix central confirmé.
- INSEE, note d'accompagnement Filosofi 2023 (29/4/2026) : le millésime 2022 n'a pas été produit ; celui de 2023 ne publie plus de déciles par type de ménage, âge ou occupation
  (seulement médiane et taux de pauvreté, par âge, sexe et occupation), et interdit de comparer aux anciens. DERNIÈRE ANNÉE POSSIBLE pour notre méthode : 2021.

## Règle de 2025, choix écrits AVANT de calculer (30/12/2026)
Même table, revenus déclarés de 2019 portés à 2023 : croissance de chaque décile AVANT redistribution (ERFS, IP 2063, tableau complémentaire 1, euros constants) x prix 2019-2023
(INSEE, série 001759970 : 104,23 -> 117,47, soit 1,127), interpolée entre déciles. Nombre de ménages de 2020 inchangé. Plafonds 5 700 / 6 800 / 7 850 / 11 000, montants inchangés.
Officiel : campagne 2025, 4,2 M de chèques (3,8 envoyés d'office + 0,4 demandés), 632 M€, 151,43 € (Sénat) ; métropole : moins 271 k (35,3 % des ménages des DROM, part de 2021). Environ 3,93 M.
Ce chiffre compte des chèques ENVOYÉS et le Sénat écrit que l'envoi ne touche plus tous les éligibles : on doit trouver PLUS. Critère : nombre >= 3,93 M ; moyenne à 5 % de 151,43 €.
Aucun autre critère : le nombre d'éligibles de 2025 n'est publié nulle part que je connaisse. Partage du revenu entre foyers : mêmes variantes que plus haut (0,5 ; 0,7 ; 1 ; par actifs).
- Résultat (proto/result_rule_2025.txt) : règle de 2025, revenu partagé par actifs : 5 048 k, 754,0 M€, 149,4 € ; fourchette du partage et du RFR : 4 233 à 5 442 k, 647 à 806 M€. Critères tenus
  (au-dessus de 3 930 k ; moyenne à -1,3 %). Ancienne règle, mêmes revenus : 4 510 k, 698 M€. L'écart de 1,1 M avec l'officiel mélange non-recours et erreur du modèle : je ne sais pas les séparer.
  Le PLF 2027 attend 5,1 M de chèques (France entière) : même ordre, mais ce n'est pas une preuve.

## Voitures : ce que le logit actuel dit d'un bonus, choix écrits AVANT (30/12/2026)
Question : sans le bonus de 2022, combien de voitures électriques neuves en moins ? IPP 2026, tableau 4.1 : -18,9 %. Le modèle actuel ne connaît que deux choix (électrique, autre).
Calcul : coût de l'électrique + bonus moyen (502 M€ / 93 400 = 5 375 EUR), sensibilités de investment.json (IPP, tableau A4.1), parts de 2022 par dixième (SDES). Aucun effet sur le nombre d'acheteurs.
Tolérance : 5 points. Contrôle en partie circulaire : les sensibilités viennent du même chapitre. Variante : Malgouyres et al. (-0,0183 ; -0,0367 ; -0,0569).
- Résultat (proto/result_bonus.txt) : -17,7 % (IPP -18,9 %), dans la tolérance ; variantes -7,8 / -15,1 / -22,5 %. SDES compte 125 488 électriques neuves pour des ménages, l'IPP 93 400 : champs différents.
- SDES, MaPrimeRénov' par geste 2024, tableaux 6 et 7 relus (media/9635) : aide moyenne par logement 3 190 €, de 4 720 (D1) à 2 370 (D8) ; par geste : pompe air/eau 3 600 € pour 14 900 € de travaux.
- Assemblée nationale, rapport 2932 : nouvel essai le 30/12, toujours « en maintenance ». Non ouvert.
- service-public F39280 (vérifié 31/07/2026), leasing social : RFR par part <= 16 880 €, aide de 29 % du prix, 6 500 € au plus (9 000 si fabriquée en Europe, + 500).

## Une table publiable : fr-types-2019 découpée par droit au chèque, choix écrits AVANT (30/12/2026)
fr-types-2019 (1 680 types, dans le dépôt) n'a ni personnes ni revenu fiscal. On coupe chaque type selon la distribution, dans son dixième, de (classe d'UC fiscale, RFR par UC par pas de
500 EUR jusqu'à 20 000, puis « au-dessus »). Énergie et droit supposés indépendants dans un dixième. Un seuil qui tombe dans une case : le RFR de la case est son milieu (le seuil bouge d'au plus 250 EUR).
Tolérances : bénéficiaires et montant à 2 % du calcul direct ; taxe carbone inchangée à 1e-6 ; perdants par dixième à 3 points de ceux de fr-households-2019.
- Un premier essai a demandé 13 Go et le noyau l'a arrêté (mon processus seul, d'après dmesg). Refait par morceaux.
- Résultat 1 (proto/result_types_1.txt), cases de 500 EUR : 53 760 lignes ; bénéficiaires 18,52 % contre 18,01 % en direct = +2,8 %, HORS tolérance ; montant -0,6 % ; taxe inchangée ;
  perdants D1 27,3 % contre 22,3 (+5,0, HORS), D2 71,9 contre 68,7 (+3,2, HORS), les autres à moins de 1 point.
  Cause du premier : le plafond de 10 800 tombe dans la case 10 500-11 000, comptée entière. Correction de méthode : mettre les seuils des barèmes 2021 et 2025 parmi les bornes des cases.
    lines 60984  by tenth [14112 15120  9576  8568  6552  4032  1512   504   504   504]
    cheques 5270 k = 0.1802 of homes, direct 0.1801; amount 27.16 EUR a home, direct 27.16
    extra carbon tax, MEUR 5946.065762289619 before the split 5946.065762289619
    % losers, tax and cheque doubled [26.8 70.8 85.6 89.2 91.2 92.3 94.8 94.2 95.  92.9]
    size, kB 46

## Mémoire (30/12/2026) : un processus de 13 Go arrêté par le noyau vers 20 h 31 UTC (pid 7273)
- C'était le mien : le premier essai de proto/types.py. Il n'avait rien écrit ; aucun autre résultat n'est coupé (fichiers result_*.txt relus, homes.parquet complet : 60 456 lignes, 29 451 578
  ménages en métropole, identique à une reconstruction). dmesg ne montre qu'un seul processus arrêté.
- Depuis, chaque prototype est lancé avec `ulimit -v 6000000`. Pics mesurés (proto/result_memory.txt) : cheque.py 1,7 Go ; types.py, par morceaux, 1,7 Go ;
  census_homes.py 3,9 Go après correction (l'ancienne version dépassait 5 Go : 13 colonnes par logement au lieu d'un seul code). Seul benefits.py reste au-dessus : 7,8 Go pour 87 069 familles et
  24 mois. C'est un RÉSULTAT : des prestations mensuelles sur une grande table ne tiennent pas chez un utilisateur ; il faut calculer par paquets de 20 000 familles, ou moins de types.
- Pics mesurés en plus : variants.py 2,7 Go ; rule_2025.py 1,7 ; together.py 1,7. cheque.py et combined.py relancés après l'allègement : mêmes résultats (écarts d'arrondi seulement).

## Fin (30/12/2026)
lot-10.md écrit. Les tolérances proposées pour les lots 11, 14, 15 et 16 l'ont été après les essais grossiers de cette étude ; celles des lots 11 bis, 12 et 13 avant tout calcul.
