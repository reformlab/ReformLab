# Journal : cadre de décision

`proto/` et `files/`, cités ici, sont retirés : `git show f39ca73:design/decisions/<chemin>`.

Date : 30 décembre 2026. Tout ce qui est écrit ici avant « Résultats » l'a été avant de lancer le calcul.
Adresses, dates, codes de réponse et empreintes des fichiers téléchargés : `sources/index.tsv`.

## 1. Ce que je savais déjà, donc ce qui n'est pas un test aveugle

- J'ai vu les deux tableaux de transitions des chauffages (Tremi : 2019, Trelo : 2022-2023). Le contrôle C1 n'est pas aveugle. Je m'attends à ce qu'il échoue : à la main, prix et aides expliquent à peu près la moitié du mouvement.
- Je n'ai PAS regardé les choix de chauffage par statut d'occupation ni par revenu dans Tremi 2020. Seule la taille des échantillons a été lue (`proto/tremi_sizes.py` : 3 121 remplacements du questionnaire long, dont 159 chez des locataires et 2 054 chez des propriétaires, terminés en 2019). C2 et C3 sont aveugles.

## 2. Le modèle, fixé avant les calculs

- Pour chaque ménage r et chaque option o : valeur V = constante + s × (prix − aide connue + frein en euros + poids × facture annuelle × facteur d'actualisation) / 1 000. Probabilité P = exp V / somme des exp V, sur les options permises.
- Un frein sépare les ménages en deux parts (concernés, non concernés) ; P est la moyenne pondérée des deux.
- Les constantes sont lues sur les parts observées, l'année de base, freins et prix de l'année de base compris. Elles ne bougent plus ensuite.
- Un choix « dans » une option (« si on rénove, quoi ? ») : logit emboîté ; proximité lambda = 1 par défaut, ce qui redonne le logit simple. Variante lambda = 0,5.
- Effet attendu : on garde les probabilités, chaque ménage est réparti entre ses états possibles. Tirage : la même graine et les mêmes tirages de Gumbel pour la loi actuelle et la politique.

## 3. Valeurs de (b), fixées avant les calculs

Ménages : maisons chauffées au gaz de `hh2019b` (4,8 millions). Options et parts observées, Trelo 2023 figure 3 (2022-2023), sans « non précisé » : gaz 0,188 ; pompe à chaleur 0,048 ; bois 0,016 ; électrique 0,005 (part de tous les remplacements), ramenées à 1.
Prix : médianes Trelo 2023 figure 7 : 4 792 ; 14 992 (air/eau) ; 5 988 ; 2 242 euros.
Aides d'avril 2022 (guide MaPrimeRénov', aide + certificats, quatre catégories de revenu, plafond 90/75/60/40 % du prix) : pompe à chaleur 9 360/8 360/5 730/2 730 ; poêle à granulés 3 870/3 370/2 050/550 ; gaz 1 400/1 000/200/204 ; électrique 0. Catégorie lue sur `income` et `persons` (le revenu disponible remplace le revenu fiscal de référence : hypothèse).
Énergie 2023, SDES : gaz 127,62 ; électricité 236,45 ; granulés 113 euros/MWh PCI (ADEME). Pour 1 MWh de gaz brûlé avant : gaz neuf 0,84/1,06 ; pompe à chaleur 0,84/3 ; bois 0,84/0,80 ; électrique 0,84 (rendements 3CL-DPE 2021). 1 m3 = 10,2 kWh PCI environ (2,086 kgCO2/m3 du dépôt, divisé par 0,2045 kg/kWh PCI : à vérifier).
Sensibilité −0,0964 pour 1 000 euros (Res-IRF 4) ; fourchette −0,04 (Achtnicht 2010) à −0,18 (Schleich et al. 2020). Taux d'actualisation par dixième et durée 17 ans : ceux du dépôt.
Politiques : T = taxe de 44,6 à 100 euros/t avec TVA ; S = 3 000 euros de plus pour la pompe à chaleur.
Freins : F1 locataire (le décideur ne paie pas la facture : poids 0 ; fourchette 0 à 1 des logements loués) ; F2 aide non connue (54 % : 46,0 % des ménages qui ont fait des travaux connaissent MaPrimeRénov', Trelo figure 42) ; F3 crédit (option retirée si l'annuité, sur 15 ans à 3,9 %, de ce qui reste après l'aide et l'argent disponible dépasse 10 % du revenu ; argent disponible 0/0/5 000/5 000/10 000... par dixième : Res-IRF 4 ; variante 5 %).
Modèles comparés : deux options (gaz ou autre), quatre options, emboîté (gaz contre {pompe, bois, électrique}, lambda 0,5) avec la même sensibilité puis avec la même réaction propre de la pompe à chaleur, moins cher (pas de constante).

## 4. Contrôles, tolérances écrites avant

- **A** (mêmes chiffres qu'aujourd'hui) : écart relatif maximal 1e-9, par dixième, 2023 à 2035, loi actuelle et 100 euros/t. Pour le gaz : exact avec le taux de remplacement converti (voir plus bas), et écart annoncé, attendu autour de 1,3 % de l'effet, avec le taux publié de 4,07 %.
- **C1** (dans le temps) : constantes de 2019 (Tremi, maisons au gaz : 81,5 / 7,3 / 5,9 / 2,2, ramenées à 1), puis prix, aides et énergie de 2022-2023. Prévu contre Trelo 2022-2023. Réussi si la part de la pompe à chaleur ET celle du gaz sont à moins de 4 points.
- **C2** (bailleurs) : constantes lues sur les propriétaires occupants, remplacements terminés en 2019, par énergie d'avant (gaz seulement). Prévu pour les maisons louées avec F1, comparé à l'observé. Réussi si (i) la part de pompe à chaleur prévue est dans l'intervalle à 95 % de l'observé et (ii) plus proche que sans F1. Si moins de 30 observations : non concluant.
- **C3** (revenu) : une seule constante par option pour tous les propriétaires, prix, aides 2019 et taux d'actualisation selon le revenu. Prévu pour les trois classes de revenu de Tremi. Réussi si chaque classe est à moins de 3 points et si l'ordre est le bon.
- **D** (décision inventée) : trois options et une condition, sans toucher au moteur ; probabilités de deux ménages refaites à la main, écart maximal 1e-9.
- **E** (deux décisions, trois ans) : la somme des probabilités de chaque ménage vaut 1 à 1e-12 ; le tirage redonne l'effet attendu à moins de 3 écarts-types ; deux ménages refaits à la main.
Règles 2019 pour C1 et C3 (ADEME, juillet 2019) : crédit d'impôt 30 % du prix, dépense limitée à 8 000 euros par personne seule et 16 000 par couple, gaz limité à 3 350 ; certificats 4 000 (modestes et très modestes) ou 2 500 pour la pompe à chaleur, 1 200 ou 600 pour le gaz ; bois 30 %. Aide Anah non comptée (hypothèse). Prix 2019 : 4 863 / 14 315 / 5 350 / 2 000 ; énergie 91,1 / 177,9 / granulés 72.

## 5. Résultats, dans l'ordre
**A.** `proto/a_same_figures.py`. Voitures : écart relatif maximal 1,3e-15 (loi et taxe), 8,1310 % et 8,2799 % de voitures électriques en 2035 comme aujourd'hui (8,13 et 8,28). Gaz : 6,7e-16 avec le taux converti (4,0186 %), effet -0,3837 point ; avec 4,07 %, effet -0,3886 point, soit 1,28 % de plus. RÉUSSI.
**B.** `proto/b_heating.py`, sortie complète `proto/result_b.txt`. 81 708 lignes, 4,77 millions de maisons au gaz. En points de part du gaz parmi les systèmes remplacés : taxe T -3,28 (quatre options), -3,33 (deux options), -3,29 (emboîté) ; aide S -4,29 (quatre options), -4,44 ou -3,29 (emboîté selon la convention). Sensibilité de -0,04 à -0,18 : T de -1,34 à -6,27. Locataires : T passe à -2,89. Aide non connue (54 %) : S passe à -2,24. Crédit à 10 % du revenu : aucun effet, la limite n'est jamais atteinte avec les aides de 2022 ; à 5 % : +9 % sur S. Moins cher pour tous : 67 % de pompes à chaleur aujourd'hui au lieu de 18,7 % observés.
**C1.** ÉCHOUÉ. 2019 : 84,1 % gaz, 7,5 % pompe à chaleur. Prévu pour 2022-2023 : 83,8 et 8,8. Observé : 73,2 et 18,7. Prix, aides et énergie expliquent 15 % du mouvement (j'attendais la moitié : je me trompais, les aides de 2019 valaient déjà à peu près celles de 2022). Rien n'a été changé ensuite.
**C2.** Réussi au sens écrit, mais trompeur. Locataires, 80 réponses : pompe à chaleur observée 1,3 % (intervalle 0,2 à 7,4), prévue 6,1 avec le frein, 7,8 sans. Mais le gaz est gardé à 96,8 % contre 80,6 % prévus : « ne paie pas la facture » ne suffit pas à décrire un bailleur. Même lecture sur 2017-2019 (96 réponses).
**C3.** ÉCHOUÉ. Pompe à chaleur, propriétaires, trois classes : observé 10,8 / 8,0 / 8,5 ; prévu 7,1 / 8,3 / 9,4. Première classe à 3,7 points, ordre faux. L'intervalle à 95 % de la première classe est de 6,1 à 18,4 : l'échantillon ne tranche pas. L'aide Anah de 2019, non comptée, va aux revenus modestes : explication possible, non testée.
Conséquence retenue : les constantes se lisent par groupe (statut, revenu) dès que l'observé existe ; sinon une seule, et l'écart entre groupes est dit non expliqué.
**D.** `proto/d_invented.py`, `files/solar.json`. RÉUSSI : aucune ligne de modèle ajoutée (deux fonctions générales avaient été ajoutées au moteur avant d'écrire ce fichier : part entre deux limites, réaction dite en « % de ventes en plus si 10 % moins cher »). Quatre probabilités refaites à la main, écart nul. Prime de 1 000 / 2 000 euros : +8 100 à +8 600 installations par an environ (32 205 -> 33 744 et 72 288 -> 79 383), 92 % de la prime à des ménages qui auraient acheté. Part inconnue, de 0,1 à 1 % par option : le nombre ajouté va de 2 251 à 22 389, mais l'effet relatif reste +8,1 %.
**E.** `proto/e_two_decisions.py`, `files/roof.json`. RÉUSSI. 55 020 lignes, 3 ans, 8 situations au plus par ménage (toit x chauffage), 3 s ; chances de chaque ménage : somme 1 à 7e-16 ; deux ménages refaits à la main, écart 1e-16 ; tirage à +0,1 et +1,7 écart-type (dans les 3 annoncés). Pompe à chaleur permise seulement si le toit est fait : 0,25 % des maisons équipées en 2027 au lieu de 2,24 %. Gaz économisé, MWh/an pour 1 000 maisons : toit seul 197,7 + chauffage seul 816,3 = 1 014,0 ; ensemble 1 003,2. Ordre inversé : 2,244 au lieu de 2,239 %.
Ajout décidé ensuite, avant tout calcul : `together`, une option qui en réunit d'autres (prix ajoutés, énergie enchaînée). Sans part observée, sa constante est la somme des deux : en théorie, cela revient à deux choix indépendants. Contrôle F écrit avant : sur la même liste, P(toit) et P(pompe) doivent être celles de deux logits séparés, à 1e-9.
**F.** `proto/f_together.py`. RÉUSSI : sans lien par la facture, une liste {rien, toit, pompe, les deux} redonne deux logits séparés à 1e-17. Avec les factures, faire les deux vaut 909 euros de moins que la somme (ménage 0, refait à la main) : l'économie n'est pas comptée deux fois. Moteur réécrit pour cela : A, C, D, E redonnent les mêmes sorties, au caractère près.
**G.** `proto/g_speed.py`. Ménages identiques regroupés : 81 708 lignes deviennent 611, même effet à 2,5e-14 point, 0,42 s devient 0,006 s. Fusionner les situations chaque année (moyenne du gaz dans une situation) déplace la part des pompes de 2,2361 à 2,2358 % en trois ans. Prêt à taux zéro sur 15 ans : vaut 254 euros par 1 000 empruntés au taux de 3,9 %, 675 au taux de 19 %.
**H.** `proto/h_charging.py`. Recoupement NON aveugle, les deux chiffres étaient lus avant : si l'absence de place réservée était le seul frein, un ménage en appartement choisirait l'électrique 0,76 fois autant qu'en maison ; observé 0,58 brut, 0,73 toutes choses égales par ailleurs (SDES). Prime de 2 000 euros pour le toit : 85 % versée à des ménages qui auraient isolé ; Nauleau trouve 40 à 85 % pour le crédit d'impôt.

## 6. Ce qui a été corrigé en route
- J'attendais que prix et aides expliquent la moitié du mouvement 2019-2023 ; c'est 15 %.
- Deux articles téléchargés par erreur (dossiers `chlond`, `davis_ev`) : non cités.
- Rien n'a été réglé pour atteindre un chiffre. C1 et C3 restent échoués.

## 7. Sources ouvertes, avec licence quand je l'ai lue
SDES (licence ouverte, page `mentions-legales` lue) et Insee (Licence Ouverte 2.0, page `information/2008466` lue). Res-IRF 4 : GPL-3. Articles et documents de travail : licence non relevée, seuls des chiffres en sont repris. Adresses, codes et empreintes : `sources/index.tsv` ; chiffres de prix, aides et sensibilités déjà ouverts pour le lot 4 : `lot4/heating/*.csv`, chaque ligne avec sa source.
Refusés ou non ouverts, donc non cités comme lus : NBER (cinq articles), Journal of Economic Perspectives, Banque de France n° 716, Trésor (crédit d'impôt), HCSF, EconStor et Mannheim (contrôle anti-robot, non contourné), SGFGAS, Durrmeyer 2022, Risch 2020, Charlier 2015. Ouverts sur une notice seulement : versions publiées de Schleich 2016, Nauleau 2014, Grigolon 2018, D'Haultfoeuille 2014 (DOI vérifiés chez Crossref ; c'est le document de travail ou l'annexe qui a été lu).
