# Journal : cadre de décision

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
