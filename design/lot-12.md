# Lot 12 : l'aide aux pompes à chaleur

Écrit puis codé le 31 décembre 2026. Le juge a été écrit et déposé avant tout calcul (`validation/heating_aid_2024/published.json`, commit `35eeb27`), et n'a pas bougé. La partie 8 dit où est chaque chose.

**But.** Dire ce que coûte une aide à remplacer une chaudière au gaz ou au fioul par une pompe à chaleur, combien de pompes elle ajoute, et combien va à ceux qui l'auraient achetée de toute façon.

**À savoir avant de lire la suite.** La règle a changé il y a trois semaines : l'État a payé cette aide jusqu'au 10 décembre 2026, les fournisseurs d'énergie la paient depuis. Et trois des cinq contrôles échouent : l'aide est ouverte quand même, « non vérifiée », avec ses écarts à côté du résultat (décision 13 de `HANDOVER.md`).

## 1. Les règles, avec leur date

Pages et textes relus le 31 décembre 2026. Legifrance refuse les programmes : les arrêtés sont lus dans les données ouvertes de la DILA.

| Terme | Valeur | En vigueur | Source |
|---|---|---|---|
| Aide de l'État (MaPrimeRénov'), travaux un par un | **0 €** : plus aucun dossier | depuis le 11 décembre 2026 | [Ministère, note du 10 décembre 2026](https://www.ecologie.gouv.fr/sites/default/files/documents/2026-12-10%20Bonification%20PAC%20et%20recencement%20des%20engagements%20vf.pdf) |
| Certificats pour une pompe air-eau à la place d'une chaudière au gaz, au fioul ou au charbon | Fiche x 5 / 3 / 5 / 5, plus 358 / 358 / 690 / 0 MWh cumac. Au plus 800 pour les deux premières catégories | depuis le 11 décembre 2026 | Arrêté du 8 décembre 2026, NOR ECOR2633054A, [données ouvertes de la DILA](https://echanges.dila.gouv.fr/OPENDATA/JORF/JORF_20261210-013632.tar.gz) ; mêmes chiffres sur la [page du ministère](https://www.ecologie.gouv.fr/politiques-publiques/coup-pouce-chauffage) |
| Les mêmes, avant | Fiche x 5 / 3 / 5 / 5, sans part fixe | jusqu'au 10 décembre 2026 | Arrêté du 5 novembre 2026, [mêmes données](https://echanges.dila.gouv.fr/OPENDATA/JORF/JORF_20261110-002231.tar.gz) |
| Fiche | 90,9 ou 109,2 MWh cumac selon l'efficacité, x 0,5 à 1 pour la surface, x 0,7 à 1,2 pour le climat | depuis le 1er janvier 2026 | [BAR-TH-171, version A78.4](https://www.ecologie.gouv.fr/sites/default/files/documents/BAR-TH-171%20vA78.4%20%C3%A0%20compter%20du%2001-01-2026_1.pdf). Une nouvelle version s'applique au 1er février 2027, avec les mêmes nombres : arrêté du 28 décembre 2026, NOR ECOR2633969A |
| Plafonds, une personne hors Île-de-France | 17 363 / 22 259 / 31 185 €, sur les revenus de 2024 | 2026 | [Anah, guide de septembre 2026](https://www.anah.gouv.fr/document/guide-des-aides-financieres-0226) |
| Les mêmes en 2027 | 17 898 / 22 945 / 32 146 €, soit 3,1 % de plus | opérations engagées à partir du 1er janvier 2027 (article 3 ; la notice dit le 2) | Arrêté du 17 décembre 2026, NOR ECOR2632298A, [mêmes données](https://echanges.dila.gouv.fr/OPENDATA/JORF/JORF_20261227-004758.tar.gz) |
| Prix d'un certificat | 13 € pour les revenus très modestes et modestes, 8 € pour les autres. Fourchette : 9,1 et 5,6 à 17,06 et 8,92 | novembre 2025 | **Le même que pour la voiture** ([lot 11](lot-10.md), 5.9) : une seule source, une seule fourchette |

Les quatre nombres d'une case sont pour les revenus très modestes, modestes, intermédiaires et supérieurs.

La décision garde les plafonds de 2026 et les revenus de 2024 pour toutes les années : les mêmes ménages passent dessous en 2027 si les revenus ont augmenté d'autant. Aucun texte trouvé ne rétablit l'aide de l'État en 2027, journaux officiels du 27 au 31 décembre compris. **À revoir avant de citer ces montants.**

**À l'écran**, « aujourd'hui » porte sa date : « Règles en vigueur le 11 décembre 2026, page du ministère consultée le 31 décembre 2026. L'État payait cette aide jusqu'au 10 décembre ; les fournisseurs d'énergie la paient depuis. »

## 2. Ce que reçoit un propriétaire

Maison de plus de 100 m², en euros. C'est notre calcul, avec un coefficient de climat moyen de 1,11 et les prix ci-dessus :

| Revenus | Très modestes | Modestes | Intermédiaires | Supérieurs |
|---|---|---|---|---|
| **Aujourd'hui, fournisseurs** | 10 400 | 8 980 | 9 960 | 4 440 |
| Avant, fournisseurs | 7 220 | 4 330 | 4 440 | 4 440 |
| Avant, État | 3 580 | 4 000 | 2 760 | 0 |

L'État donnait 5 000, 4 000 et 3 000 €. Les deux aides ensemble étaient limitées à 90, 75 et 60 % d'une dépense de 12 000 € au plus [Anah, guide de septembre 2026, page 16]. Au total, le 11 décembre, l'aide a donc **augmenté de 2 760 € pour les revenus intermédiaires** et de 650 € pour les modestes. Elle a baissé de 400 € pour les très modestes, à cause du maximum de 800 MWh cumac, et n'a pas bougé pour les supérieurs. Aucune page officielle que nous avons ouverte ne le dit, et ces écarts dépendent du prix des certificats.

## 3. La décision

Un fichier, `data/populations/fr-types-2019/decisions/heating.json`. Aucune ligne de moteur, aucun nouveau type : la politique `purchase_aid` change les valeurs.

- **Qui choisit** : les maisons chauffées au gaz ou au fioul dont la chaudière est remplacée, 4,07 % par an. Leurs choix de départ sont ceux de 2022 et 2023, pris dans l'enquête Trelo du SDES, comme dans `fr-households-2019`.
- **Quatre options** : chaudière de nouveau, pompe à chaleur, bois, radiateurs électriques.
- **Deux payeurs** pour la pompe : `energy_suppliers`, l'aide d'aujourd'hui, et `state`. **L'aide de l'État vaut 0 au départ, et c'est elle qu'une politique change**, par catégorie de revenu. Elle va aux propriétaires seulement. La limite commune de 90, 75 et 60 % reste : c'est une hypothèse, puisque la règle a disparu avec l'aide.
- **Le revenu qui compte** est celui de tout le logement, `tax_income_of_home`, avec le nombre de personnes. Pas de région dans la table : les plafonds hors Île-de-France pour tous, ceux d'Île-de-France dans la fourchette.
- **La fourchette** : rythme de remplacement, réaction aux coûts, poids de l'aide face au prix, aides mal connues, prix des certificats, efficacité des pompes, plafonds d'Île-de-France.

**Pas simulés**, à dire une fois : les toits, murs et fenêtres, que l'État ne paie plus un par un ; les rénovations d'ampleur ; les pompes géothermiques ; les offres avec un contrat de trois ans, mieux aidées ; les appartements ; le coût des certificats reporté sur le prix de l'énergie.

## 4. Le juge, écrit avant tout calcul

Source : [SDES, MaPrimeRénov' en 2024](https://www.statistiques.developpement-durable.gouv.fr/media/9635/download?inline), avec le barème de 2024. Les raisons de chaque tolérance sont dans `published.json`.

| | Contrôle | Publié | Tolérance |
|---|---|---|---|
| a | Aide moyenne de l'État pour une pompe air-eau | 3 600 € | 10 % |
| b | Aide moyenne d'un dossier par dixième, rapportée à la moyenne | 1,48 à 0,74 | 10 % dans chaque dixième |
| c | Aide pour les travaux à montant unique par catégorie | 615,5 M€ | 10 % |
| d | Dossiers par dixième | 5,7 à 15,3 % | 1,9 point d'écart moyen, la moitié de ce que donne une part égale à chaque dixième |
| e | Pompes aidées par l'État, par an, 2022 et 2023 | 137 100 | 25 %, l'écart entre les deux rythmes de remplacement publiés |

Pour (a) à (c), les dossiers par dixième sont donnés au modèle : ils jugent les revenus et le barème, pas la demande. Seuls (d) et (e) jugent la demande. Pour (e), l'aide de départ est celle de 2022 et 2023, avec les primes des fournisseurs du [guide d'avril 2022](https://www.ecologie.gouv.fr/sites/default/files/Guide%20MaPrimeR%C3%A9nov%27%20(Avril%202022).pdf) : 4 360 et 2 730 €. Nous attendions un résultat de 15 à 30 % trop bas : ce contrôle n'était pas aveugle.

Les travaux de (c) font 80 % de l'aide par geste. L'isolation et les fenêtres sont payées au m² ou à l'unité, que le SDES ne publie pas.

## 5. Ce que donnent les contrôles

Un essai a été fait hors du dépôt après l'écriture du juge. Refait avec le fichier du dépôt, il donne les mêmes chiffres. Aucune valeur n'a été changée pour s'approcher d'un chiffre publié.

| | Publié | Nous | |
|---|---|---|---|
| a | 3 600 € | 3 694 € | Dans la tolérance |
| b | | 1,14 au lieu de 0,77 dans le dixième 10 ; 0,75 au lieu de 0,83 dans le 6 | **Échoue** dans deux dixièmes |
| c | 615,5 M€ | 571 M€ | Dans la tolérance |
| d | | 3,1 points d'écart moyen | **Échoue** : trop de dossiers dans les dixièmes 5 à 7, aucun dans les 9 et 10 |
| e | 137 100 | 58 400 | **Échoue** : 57 % trop bas |

**Pourquoi (e) échoue.** Notre attente oubliait que près de la moitié des propriétaires de ces maisons (47 % ici) sont au-dessus des plafonds. Et le SDES compte toutes les pompes aidées, quoi qu'elles remplacent. À la place d'une chaudière, le modèle en donne 111 800 en 2023, tous revenus confondus. L'enquête dont il part en donne environ 112 000 : c'est attendu, et ne juge rien. Aucun chiffre trouvé ne sépare les deux.

**Pourquoi (b) et (d) échouent.** Sans doute parce que dans notre population, le revenu fiscal et le niveau de vie classent les logements presque dans le même ordre. C'est aussi l'erreur du chèque énergie. Nous n'en sommes pas certains.

**Ce que coûte l'aide d'aujourd'hui**, par rapport à aucune aide, par an : 691 M€ payés par les fournisseurs (477 à 834), dont au plus 483 (370 à 590) à des propriétaires qui auraient acheté de toute façon ; 25 400 pompes en plus (11 200 à 41 500).

## 6. « Et si l'État payait de nouveau ? »

C'est la question qu'un agent posera. Barème de septembre 2026, 5 000 / 4 000 / 3 000 €, le même qu'en février 2024. Première année, 2027. **Non vérifié.** La réponse dépend de ce que deviennent les certificats. L'étape 1 propose donc deux exemples, « Pompes à chaleur : l'État paie de nouveau » et « Pompes à chaleur : retour aux aides d'avant le 11 décembre 2026 » :

| | Certificats d'aujourd'hui gardés | Certificats d'avant le 11 décembre |
|---|---|---|
| Coût pour l'État | 11 M€ (0 à 94) | 157 M€ (119 à 230) |
| dont, au plus, à ceux qui l'auraient achetée de toute façon | 11 M€ (0 à 84) | 156 M€ (119 à 228) |
| Coût pour les fournisseurs d'énergie | +4 M€ (0 à 22) | -296 M€ (-383 à -190) |
| Pompes à chaleur | +470 (0 à 3 400) | -4 600 (-7 900 à -800) |

- **À gauche**, la limite commune est presque atteinte : l'État n'a presque rien à payer.
- **À droite**, les revenus intermédiaires et modestes reçoivent moins qu'aujourd'hui, donc moins de pompes. L'État paie environ la moitié de ce que les fournisseurs économisent.
- Pour avoir plus de pompes, il faudrait relever la limite commune, pas seulement rétablir la prime.

## 7. Ce que l'écran dit, et ne laisse pas conclure

- Résultats **non vérifiés**, avec les trois contrôles qui échouent à côté du résultat, et leur taille.
- **Les nombres et les totaux** peuvent être trop bas de plus de moitié. L'aide moyenne par pompe tombe juste.
- **Pas de lecture par dixième** : (b) et (d) échouent. La réponse « par revenu » demandée pour ce lot n'est donc pas fiable. Le dire là où l'écran propose les dixièmes.
- **Pas de prévision du nombre de dossiers.** Avec les mêmes montants pour une pompe air-eau, l'État en a aidé 148 800 en 2023 et 66 600 en 2024.
- Les choix de départ sont ceux de 2022 et 2023, lus avec l'aide d'aujourd'hui. Partir de l'aide de ces années ajouterait 3,1 points à la part des pompes.
- Le contrôle dans le temps de `validation/heating_france/` échoue toujours, 8,8 % prédits et 18,7 % observés. Il reste affiché.

## 8. Où est chaque chose

1. **La décision** : `data/populations/fr-types-2019/decisions/heating.json`, après la voiture dans `order.json`. Une simulation avec la voiture seule donne exactement les mêmes chiffres qu'avant.
2. **Les deux exemples** de la partie 6 : `src/reformlab/templates/packs/purchase_aid/`. Quand une décision a plusieurs exemples, l'étape 1 les montre chacun sous son nom, après l'aide où l'on écrit ses propres montants.
3. **Les cinq contrôles** : `validation/heating_aid_2024/study.py` et `result.md`, expliqués dans `validation/README.md`. `tests/acceptance/test_open_studies.py` garde les écarts connus : un écart qui bouge se voit.
4. **Les tests** : `tests/acceptance/test_heat_pump_aid.py`, par le vrai serveur, avec ce que paie l'État pour une maison refait à la main ; `tests/investment/test_heat_pump_aid.py` pour les montants de la partie 2 et le prix commun des certificats.

**Trouvé en regardant l'écran** : l'exemple ne pouvait pas être lancé. L'écran exigeait que chaque valeur de la décision connaisse tous les chauffages de la population, alors que les prix des chaudières ne concernent que le gaz et le fioul. Il ne le demande plus que pour ce que la politique change.

**Reste ouvert** : la réponse par dixième. Il faudrait que le revenu fiscal soit moins lié au niveau de vie dans la population, ce qui corrigerait aussi le chèque énergie.
