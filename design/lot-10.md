# Lots 10 et suivants : toutes les politiques publiques, l'environnement d'abord

Étude du 30 décembre 2026. **Le lot 10 est écrit, écran compris** : la section 5.8 dit ce qui a été fait et ce qui diffère de l'étude. Les autres lots sont à faire. [`lot-10/`](lot-10/) garde les essais que le produit n'a pas encore remplacés, le journal (ordre des choix, des tolérances et des résultats), les [données trouvées pour les lots suivants](lot-10/data.md) et la liste des fichiers ouverts.

`fr-types-2019` a été refaite ensuite, à partir de tableaux publiés (lot 10 ter). Ses chiffres ci-dessous sont ceux d'avant ; ceux d'aujourd'hui sont dans sa page [`_sources.md`](../data/populations/fr-types-2019/_sources.md).

**En dix lignes**

1. Le premier lot est le **chèque énergie** : règle simple, chiffres officiels solides, aucune réaction à supposer, et il complète la taxe carbone.
2. Le modèle trouve **5,20 M de ménages et 783 M€** pour la campagne 2021 en métropole ; l'officiel donne environ 5,62 M et 831 M€. Nombre, total, moyenne, tranches et tailles : dans les tolérances fixées avant.
3. **Deux contrôles échouent** : la part couverte des 2e et 3e dixièmes (73 % contre 60 %, 7 % contre 20 %). La cause probable est connue, elle n'est pas corrigée.
4. **La règle a changé en 2025** : le droit se juge au foyer fiscal du titulaire du contrat, plus au ménage. OpenFisca ne le sait pas. Le projet calcule donc le chèque lui-même.
5. Une taxe carbone et un chèque s'additionnent **déjà** avec le code actuel. Il manque une chose : comparer à la loi en vigueur de chaque politique, pas seulement de la taxe carbone.
6. **Un seul tronc de population** (les logements du recensement, avec personnes et foyers), et des vues faites à partir de lui. On ajoute des colonnes à `fr-types-2019` et `fr-households-2019`, on ne crée pas une population par politique.
7. `rebate`, `feebate`, `subsidy`, `vehicle_malus` et `energy_poverty_aid` disparaissent. Trois types les remplacent : `energy_voucher`, `car_purchase`, `renovation_aid`. Les prestations passent par `tax_benefit`.
8. **Voitures** : le logit actuel, sans bonus, perd 17,7 % des électriques neuves (IPP : 18,9 %). Il ne peut pas calculer un malus : aucune donnée ouverte trouvée ne donne les ventes par CO2, masse et revenu. La seule source connue était en panne le 30 décembre.
9. **Rénovation** : les aides par dixième et par type de travaux sont publiées. Un chiffrage à nombre de dossiers constant est honnête, pas une prévision de dossiers. **L'État ne paie plus ces travaux un par un depuis le 10 décembre 2026** : les certificats d'économies d'énergie ont pris le relais pour les pompes à chaleur ([`lot-12.md`](lot-12.md)).
10. **Prestations** : OpenFisca les calcule bien cas par cas. Sur la population, seules les prestations familiales sous forme annuelle tombent près des chiffres. RSA, prime d'activité et logement resteront « non vérifiés » tant qu'il n'y a ni mois, ni loyers, ni non-recours. Des loyers ouverts existent : voir [`data.md`](lot-10/data.md).

## 1. Les politiques, une par une

Essais faits avec OpenFisca-France 175.0.18, la version d'alors. Chaque cas a été calculé à la main **avant** l'appel (`lot-10/of_cases.py`).

### 1.1 Règle et moteur

| Politique | Règle, année, source ouverte | OpenFisca : variable, cas à la main |
|---|---|---|
| **Chèque énergie** | 2025 : revenu fiscal de référence (RFR) de N-2 par unité de consommation (UC) fiscale sous 11 000 € ; de 48 à 277 € ; un par logement [service-public F33667, vérifié 17/10/2025]. Jusqu'en 2024 : même calcul, au ménage | `cheque_energie` : 3 personnes, RFR 12 000, 2021 : 176 = 176. **Périmé** : seuils de 2021 (10 800), règle du ménage |
| **Malus CO2 et masse** | 2026 : 50 € à 108 g, 2 205 € à 140 g, 22 380 € à 170 g, plafond 80 000 € [F35947, 21/02/2026] ; masse : 10 €/kg dès 1 500 kg, jusqu'à 30 €/kg dès 2 000 kg [F35950, 01/03/2026]. 2027 : dès 103 g, plafond 90 000 € | Aucune variable |
| **Aide à l'achat d'une voiture** | Le bonus de l'État a **fini le 1er juillet 2025**. « Coup de pouce » payé par les certificats d'économie d'énergie : tranches de RFR par part, prix ≤ 47 000 €, **aucun montant fixé par la règle** [F39188, 20/11/2026]. Location sociale : RFR par part ≤ 16 880 €, 29 % du prix, 6 500 € au plus, 9 000 € si fabriquée en Europe [F39280, 31/07/2026] | Aucune variable |
| **MaPrimeRénov'** | **Jusqu'au 10 décembre 2026** pour les gestes ; l'ampleur continue. Plafonds par taille et région (1 personne hors Île-de-France : 17 363 / 22 259 / 31 185 €). Par geste, pompe air/eau 5 000 / 4 000 / 3 000 € ; géothermie 11 000 / 9 000 / 6 000 € ; réseau de chaleur 1 200 / 800 / 400 €. Ampleur : 80 / 60 / 45 / 10 % du HT, sur 30 000 ou 40 000 € au plus [F35083, 01/09/2026 : page dépassée pour les gestes, voir [`lot-12.md`](lot-12.md)] | `eligibilite_anah` : plafonds de 2019 écrits en dur (14 360 / 18 409), aucun montant. **Périmé** |
| **RSA** | Montant de base moins ressources des 3 derniers mois, forfait logement | `rsa`, mai 2024, seul, sans revenu : 635,71 = 635,71 ; avec aide au logement : 559,42 |
| **Prime d'activité** | Trois mois de salaires, bonification par personne | `ppa`, mai 2024, 1 398,70 € net : 258,33 à la main, **234,76** dans OpenFisca, qui fait la moyenne de trois mois dont deux à l'ancien montant. Expliqué, pas vérifié dans un texte de la CAF |
| **Aides au logement** | Loyer, zone, ressources, famille | `als`, seul, zone 2, loyer 400 : 291,98 = 291,98, avec les paramètres d'OpenFisca |
| **Prestations familiales** | Nombre et âge des enfants, revenu de N-2 | `af`, 2 enfants : 149,26 ; `ars`, 6-10 ans, 2024 : 418,49 ; `asf`, 2 enfants : 393,68 brut (391,72 net à la main). Justes |

Derniers paramètres présents : avril 2025 pour le RSA, la prime d'activité et la base des allocations familiales. Les montants et réformes de 2026 sont dans [`data.md`](lot-10/data.md), partie 4. La version 177.1.10 d'OpenFisca-France, celle du projet désormais, en a presque tout : voir [`benefits-2026.md`](benefits-2026.md). Le budget de 2027 a été adopté le 18 décembre 2026, sa promulgation n'a pas été trouvée au 30 : revérifier avant chaque lot.

### 1.2 Population, chiffre à comparer, réaction, limites

| Politique | Ce que la population doit dire ; où le trouver | Chiffrage officiel | Réaction des ménages | À ne pas croire |
|---|---|---|---|---|
| **Chèque énergie** | RFR et UC du foyer du titulaire. Recensement 2020 + déciles Filosofi 2019 (INSEE, ouverts) | 2021 : 5 887 100 ménages, 148 € [DREES 2022, fiche 35, p. 280]. 2025 : 4,2 M, 632 M€. 2026 : 4,5 M d'office, 682 M€. 2027 : 5,1 M attendus [Sénat, PLF 2027] | Aucune | Le nombre de chèques **utilisés** : 16 % ne l'étaient pas en 2023 [DREES 2024, fiche 36] |
| **Malus** | Voiture neuve achetée, CO2, masse. Prix et CO2 de 3 604 modèles, **sans les ventes** [ADEME Car Labelling]. Ventes par énergie, CO2 et masse **moyens** [SDES RSVERO] | 2022 : 548 M€, dont **101 M€ seulement payés par des ménages** [IPP 2026, ch. 4] | Choix d'un autre modèle | Toute répartition du malus par revenu |
| **Aide voiture** | Revenu par part ; achats par dixième et énergie, 2022 [SDES] | 2022 : bonus 502 M€ aux ménages ; sans lui, -18,9 % d'électriques neuves [IPP 2026, tableau 4.1] | Logit `investment/` | Le montant du coup de pouce : il dépend du vendeur |
| **MaPrimeRénov'** | Propriétaire, logement de plus de 15 ans, RFR, région. **Dossiers par dixième** [SDES] | Par geste 2024 : 241 158 logements, 784,7 M€ ; ampleur 2024 : 91 888, 2 387 M€ [SDES]. 2025 : 307 731 logements, 3 812,5 M€ [Anah] | Nombre de dossiers : inconnu | Une prévision de dossiers |
| **RSA** | Personnes, familles, **revenus de chaque mois**, non-recours | Fin 2019, métropole : 1 707 800 foyers [DREES, jeu 336]. Non-recours : 34 % en 2018, 33 à 37 % fin 2021 [DREES DD92, ER 1370] | Emploi : ne pas le simuler | Le total sans non-recours |
| **Prime d'activité** | Les mêmes | Fin 2019 : 4 357 200 foyers. Fin 2021 : 6,6 à 7,1 M d'éligibles, 48 à 52 % ne demandent pas [ER 1379, tableau 1] | Idem | Idem |
| **Aides au logement** | **Loyer**, zone, étudiants | Fin 2020 : 6 673 400 foyers [DREES 2022, fiche 34] ; 16,9 Md€ en 2019, 16,1 en 2024 [CPS 2025, fiche 10] | Aucune à court terme | Tout, tant que le loyer est inventé |
| **Prestations familiales** | Enfants, âge, revenu annuel ; pension alimentaire pour l'ASF | 2019, puis 2024, Md€ : AF 12,7 / 13,8 ; complément familial 2,3 / 2,5 ; ASF 1,8 / 3,3 ; rentrée scolaire 2,0 / 2,2 [CPS 2025, fiche 8] | Aucune | L'ASF, sans savoir qui reçoit une pension |

Pour les prestations, un contrôle **par dixième** existe : part de chaque prestation dans le niveau de vie en 2021 [INSEE, Revenu et patrimoine des ménages 2024, fiche 5, figure 3].

### 1.3 Les types déjà décrits dans `schema.py`

Leurs montants sont inventés et le serveur les refuse. **Les supprimer tous les cinq**, avec leurs modèles dans `packs/`.

| Type actuel | Verdict | Pourquoi |
|---|---|---|
| `rebate` | Supprimer | Rendre de l'argent n'est pas une politique, c'est l'usage d'une recette : `carbon_tax` le fait déjà (`redistribution_type`, `income_weights`) |
| `feebate` | Supprimer | Bonus + malus, avec un pivot et un taux qu'aucune loi française n'a. Ses deux moitiés vont dans `car_purchase` |
| `vehicle_malus` | Fondre dans `car_purchase` | Un taux de 50 € par gramme n'est pas le barème, qui n'est pas une droite |
| `subsidy` | Remplacer par `renovation_aid` | Un pourcentage pour une « catégorie » ne dit ni les travaux, ni les plafonds |
| `energy_poverty_aid` | Remplacer par `energy_voucher` | La règle vraie ne regarde pas la part de l'énergie dans le revenu (seuil inventé de 8 %) |

## 2. Une population pour tous, ou plusieurs ?

**Réponse : un tronc commun, et des vues de ce tronc.**

Le tronc est la table des **logements du recensement 2020** : type de famille, âge, occupation, personnes, UC, nombre de foyers fiscaux, personnes du foyer de référence, actifs, voitures. `census_2020_tax_households.py` la construit : **22 962 lignes, 28,85 M de logements en métropole sans les étudiants seuls, 28 s, 3,4 Go**, à partir d'un fichier de 533 Mo que chacun télécharge. Elle est dans le dépôt, 76 Ko, sans les voitures ni les étudiants seuls. Les revenus viennent des neuf déciles Filosofi de chaque type, âge, occupation et taille : calage à 0,07 point près.

| Vue | Contenu | Dans le dépôt | Sert à |
|---|---|---|---|
| `fr-types-2019` | Énergie + **deux colonnes** (section 5) | Oui | Taxe carbone, chèque, les deux ensemble |
| `fr-households-2019` | Idem, 485 602 lignes, un droit tiré par ligne | **Non, script** (décidé) | Détail par département, logement, âge |
| `fr-foyers-2019` | Foyers fiscaux, comme au lot 9 | Oui | Impôt sur le revenu |
| `fr-families-2019` (lot 13) | Personnes, familles, foyers | Oui, si la licence et la taille le permettent | Prestations, puis impôt. **Remplace alors `fr-foyers-2019`** |

### Essai de l'assemblage

**Ces essais sont ceux de l'étude. Les chiffres du produit sont en 5.8.** Droit au chèque rattaché à l'énergie, règle de 2021, revenus de 2019. Tolérance fixée avant : 2 % du calcul direct.

| Façon | Lignes | Ménages aidés contre calcul direct | Taxe carbone | Perdants, D1 / D2 |
|---|---|---|---|---|
| `fr-households-2019`, chaque ligne coupée par droit | 749 802 | -2,5 % **hors tolérance** | inchangée | 22,3 / 68,7 % |
| `fr-households-2019`, un droit tiré par ligne | 485 602 | -2,2 % **hors tolérance** | inchangée | 22,5 / 68,1 % |
| `fr-types-2019`, cases de RFR de 500 € | 53 760 | +2,8 % **hors tolérance** | inchangée | 27,3 / 71,9 % |
| `fr-types-2019`, cases de 500 € **coupées aux seuils de la loi** | 60 984 | +0,1 % | inchangée | 26,8 / 70,8 % |

- L'écart de `fr-households-2019` vient de la composition du 2e dixième, différente entre l'enquête mobilité et le recensement. Le dire, ne pas le corriger.
- Avec les types, il y a 4,5 points de perdants en plus dans le 1er dixième (tolérance : 3, **dépassée**). L'écran doit donner les perdants avec cette marge.

### Ce que cet assemblage rend faux

- **RFR et énergie sont supposés indépendants** dans un même dixième. Un ménage pauvre et gros consommateur est aussi fréquent qu'au hasard, donc les perdants sont incertains, pas les totaux.
- **Le rang est supposé le même** en revenu déclaré et en revenu disponible, dans une même sorte de ménage. C'est la cause probable de l'échec sur D2 et D3 : avec une corrélation des rangs de 0,95, la couverture devient 95 / 62 / 19 / 4 % pour D1 à D4, tout près du 99 / 60 / 20 officiel. **Ne pas retenir 0,95** pour autant : ce serait régler le modèle sur la réponse. Le lot 13 calculera les prestations, donc le vrai écart entre les deux revenus.
- **Le partage du revenu entre foyers d'un même logement** (5,4 M de logements ont plusieurs foyers) n'est publié nulle part que je connaisse. Il fait varier le nombre de chèques de 2025 de 4,2 à 5,2 M.
- **Les étudiants seuls** (562 000 logements) sont retirés : leurs parents les déclarent.
- Rien n'est mensuel. Les DROM n'y sont pas, alors que 35 % de leurs ménages ont le chèque.

### Jusqu'à quelle année ?

La méthode **ne peut pas dépasser 2021** : l'INSEE n'a pas produit Filosofi 2022, et celui de 2023 ne publie plus de déciles par type, âge ou occupation [note d'accompagnement du 29/04/2026]. Rester en 2019, année de toutes les populations, et **porter les revenus à l'année voulue** : croissance de chaque décile avant redistribution (Enquête revenus fiscaux et sociaux, Insee Première 2063) fois les prix (1,127 de 2019 à 2023). C'est une hypothèse, à afficher.

### Ce que cela coûte

Un script commun au recensement (il remplace la moitié de `census_2020_tax_households.py`) et deux colonnes de plus. Pas de population à maintenir en plus. **Limite de mémoire à tenir : 5 Go.** Un premier essai de découpage des types en a pris 13 et le système l'a arrêté ; le même calcul par morceaux tient en 1,7 Go. Le recensement, lui, ne tient sous 5 Go qu'avec un seul code par logement.

## 3. Les effets ensemble

**Règle unique** : l'effet d'un ensemble de politiques est la somme, pour chaque ménage, de (revenu avec la politique) moins (revenu avec la loi en vigueur **du même type de politique**). Une politique absente de l'ensemble ne change pas, donc ne compte pas.

`policy_set_step` et `add_up` (`orchestrator/steps.py`) le font déjà. Vérifié sans toucher au code sur les 485 602 lignes : l'écart entre l'effet total et la somme des deux effets est de 3 × 10⁻¹¹ €, en 0,5 s.

**Illustration** : taxe carbone de 44,6 à 100 €/t et chèque doublé, sans réaction des ménages, règle de 2021. Ce n'est pas une prévision.

| Dixième | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Taxe en plus, € par ménage | 127 | 153 | 177 | 195 | 205 | 214 | 233 | 234 | 245 | 240 |
| Chèque en plus, € | 205 | 60 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Effet moyen, € | +78 | -92 | -174 | -195 | -205 | -214 | -233 | -234 | -245 | -240 |
| Perdants, % | 22 | 69 | 86 | 90 | 91 | 93 | 95 | 94 | 95 | 92 |

L'État gagne 5,13 Md€ : 5,92 de taxe, moins 0,79 de chèque. Donner à tous le chèque moyen de leur dixième change peu les perdants (22 / 70 / 86 %) : la dispersion des revenus compte pour le **nombre** de chèques et les plafonds, peu pour les perdants par dixième.

### Le plus petit changement de code

1. `templates/carbon_tax/current_law.py` devient `templates/current_law.py`. Une fonction : `law_in_force(types, years)` rend la politique en vigueur de chaque type présent.
2. `compare_with_current_law` (`interfaces/api.py`) lance cet ensemble au lieu de la seule taxe carbone. Le reste ne bouge pas.
3. L'entrée `comparison_point` du manifeste donne la loi en vigueur de chaque type.

### Qui calcule quoi, dans quel ordre

| Ordre | Quoi | Qui | Pourquoi |
|---|---|---|---|
| 1 | Impôt et prestations, en **un seul appel** même s'il y a plusieurs réformes | OpenFisca | Ils dépendent les uns des autres : l'aide au logement réduit le RSA |
| 2 | Aides sous condition de RFR : chèque, MaPrimeRénov', aide voiture | Projet | Absentes ou périmées dans OpenFisca. Lisent le RFR de l'étape 1 |
| 3 | Achats de voitures et de chauffage | Projet, `investment/` | Dépendent des aides et de la taxe |
| 4 | Taxe carbone sur l'énergie qui reste | Projet | Ce qui ne brûle plus ne paie plus |

Tant que le lot 13 n'est pas fait, l'étape 1 et l'étape 2 ne vivent pas sur la même population. **Refuser** alors un ensemble « impôt + chèque », avec la raison, plutôt que d'additionner deux populations.

## 4. Voitures et rénovation

### 4.1 Ce que `investment/` sait faire

Par dixième, sans tirage : la part des voitures neuves ou d'occasion qui sont électriques, et la part des logements au gaz qui le quittent. Un coût déplace cette part selon une sensibilité par dixième (`investment.json`). **Un bonus est un coût en moins : le modèle sait déjà le lire.**

Essai (`lot-10/bonus.py`), tolérance de 5 points fixée avant : supprimer le bonus moyen de 2022 (502 M€ / 93 400 = 5 375 €).

| | IPP 2026 | Modèle actuel | Avec les sensibilités de Malgouyres et al. |
|---|---|---|---|
| Électriques neuves des ménages | -18,9 % | **-17,7 %** | -7,8 / -15,1 / -22,5 % |

Contrôle **en partie circulaire** : les sensibilités viennent du même chapitre de l'IPP. Il suggère que deux choix suffisent pour cette question, pas que la sensibilité est juste. La vraie fourchette est celle de droite.

### 4.2 Ce qui manque

| Manque | Source ouverte ? |
|---|---|
| Ventes de voitures neuves par CO2 **et** masse | Base de l'Agence européenne pour l'environnement : page ouverte, **service en panne les 30 et 31 décembre 2026, à réessayer** (503), sans copie officielle trouvée. Elle décide du lot 11 bis |
| Ventes par CO2 **et** revenu | Rien trouvé. L'IPP utilise des données non publiques |
| Prix, CO2, masse par modèle | Oui : ADEME Car Labelling, 3 604 modèles, licence ouverte |
| Travaux par type, coût, aide | Oui : SDES 2024, tableau 7. Pompe air/eau : 64 800 gestes, 14 900 € de travaux, 3 600 € d'aide |
| Dossiers et aide par dixième | Oui : SDES 2024, tableau 6 et graphique 2 |
| Travaux par type **et** dixième | Pas trouvé : supposer la même répartition, et le dire |
| Réaction des dossiers à l'aide | Pas de source française ouverte trouvée. Res-IRF (CIRED) a des sensibilités, déjà utilisées pour le chauffage |

Repères pour MaPrimeRénov' par geste, 2024 (SDES, tableau 6 ; parts des dossiers, graphique 2) :

| Dixième | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Part des dossiers, % | 5,7 | 7,3 | 10,8 | 12,8 | 14,2 | 15,3 | 14,9 | 10,9 | 5,8 | 2,4 |
| Aide moyenne, € | 4 720 | 4 520 | 4 090 | 3 590 | 3 100 | 2 660 | 2 420 | 2 370 | 2 410 | 2 460 |

### 4.3 Honnête ou non

| À montrer | À ne pas montrer |
|---|---|
| Aide à l'achat : coût et électriques en plus, par dixième, avec la fourchette de sensibilité | Le malus payé par dixième |
| Malus : recette totale des ménages, marquée « non vérifiée », si la base européenne s'ouvre | L'effet du malus sur les marques, le poids ou l'industrie |
| MaPrimeRénov' : ce que coûterait un autre barème **pour les dossiers de 2024** | Le nombre de dossiers après réforme |
| Qui a droit à MaPrimeRénov' (propriétaires sous les plafonds) | « X % des ménages y gagnent » : très peu en demandent une |

**MaPrimeRénov' par geste a pris fin le 10 décembre 2026.** Cette étude avait lu la page de septembre 2026, qui ne listait déjà plus, en métropole, que pompes à chaleur, réseau de chaleur, cuve à fioul et audit. Le barème de 2024 sert encore à juger le calcul : les pompes à chaleur y font 22,5 % des gestes (66 600 sur 295 500) et 32 % des aides environ. La règle en vigueur et sa source sont dans [`lot-12.md`](lot-12.md), les barèmes des deux années dans [`data.md`](lot-10/data.md), partie 3.

## 5. Premier lot, en détail : le chèque énergie (lot 10)

### 5.1 Règle et formule

Pour chaque ligne, avec `tax_income` le RFR du foyer du titulaire du contrat et `tax_units` ses UC fiscales (1 ; +0,5 pour la 2e personne ; +0,3 pour chaque suivante) :

```
r      = tax_income / tax_units
classe = 1 UC | entre 1 et 2 UC | 2 UC et plus
chèque = multiplicateur(année) × montant[classe][tranche de r]     0 si r ≥ plafond
```

| RFR par UC (2025) | < 5 700 | 5 700 à 6 800 | 6 800 à 7 850 | 7 850 à 11 000 |
|---|---|---|---|---|
| 1 UC | 194 | 146 | 98 | 48 |
| Entre 1 et 2 UC | 240 | 176 | 113 | 63 |
| 2 UC et plus | 277 | 202 | 126 | 76 |

Source : service-public F33667, vérifié le 17/10/2025. En 2021 : mêmes montants, seuils 5 600 / 6 700 / 7 700 / 10 800.

**L'utilisateur change** : le multiplicateur par année (1 = loi en vigueur), les quatre seuils, les douze montants. Rien d'autre.

**À la main, pour les tests** : seul, RFR 5 000 : 194 €. Trois personnes, 12 000 : 1,8 UC, 6 667 € par UC, 176 €. Couple et deux enfants, 22 000 : 2,1 UC, 10 476 €, 76 €. Même famille, 23 100 : 11 000 € tout juste, **0 €** (« inférieur à 11 000 »).

### 5.2 Hypothèses à afficher, avec leur fourchette

| Hypothèse | Centre | Fourchette | Source |
|---|---|---|---|
| RFR / revenu déclaré (abattement de 10 %) | 0,90 | 0,85 à 0,95 | Abattement : CGI, art. 83 et 158-5, **que je n'ai pas pu ouvrir** (Légifrance refuse). Fourchette : hypothèse |
| Part du revenu au foyer du titulaire (la personne de référence), si plusieurs foyers | Au prorata des actifs et retraités | 0,5 à 1 | Aucune |
| Croissance des revenus 2019-2023 | Par décile, 1,12 à 1,16 | - | INSEE, IP 2063 ; prix, série 001759970 |
| Rang inchangé, du revenu déclaré au disponible | Oui | Corrélation 0,9 à 1 | Aucune |
| Revenus et barème après 2025 | Inchangés | - | À dire à l'écran |
| Tous ceux qui ont droit au chèque le reçoivent | Oui | - | Faux : voir 5.4 |

### 5.3 Modèle contre officiel, campagne 2021, métropole

Tolérances fixées le 30/12 à 20 h 10 UTC, avant tout calcul. Officiel ramené à la métropole : 5 887 100 moins 35,3 % des ménages des DROM (mon calcul, moyenne supposée la même).

| | Officiel | Modèle | Écart | Tolérance | |
|---|---|---|---|---|---|
| Ménages | environ 5 616 000 | 5 197 000 | -7,5 % | 10 % | oui |
| Total | environ 831 M€ | 783 M€ | -5,7 % | 10 % | oui |
| Moyenne | 148 € | 150,8 € | +1,9 % | 5 % | oui |
| Part par tranche de RFR, % | 45 / 9 / 9 / 36 | 46,0 / 9,1 / 10,2 / 34,6 | ≤ 1,4 pt | 5 pt | oui |
| Part par classe d'UC, % | 46 / 34 / 20 | 44,9 / 35,2 / 19,9 | ≤ 1,2 pt | 5 pt | oui |
| 1er dixième couvert | 99,0 % | 100,0 % | +1 % | 15 % | oui |
| 2e dixième | 59,9 % | 73,4 % | **+23 %** | 15 % | **non** |
| 3e dixième | 19,6 % | 6,8 % | **-65 %** | 15 % | **non** |

Par dixième, l'officiel est lui-même un modèle (Prometheus, ministère de l'Écologie), pour le chèque **2019** [Cour des comptes 2022, tableau 12, p. 63]. Montant par dixième du modèle : **586 / 185 / 12,5 M€**, puis presque rien. **Je n'ai trouvé aucun montant officiel par dixième.**

Une première version donnait 5 212 000 ménages et 717 M€, moyenne 137,6 €, hors tolérance. Elle s'écartait de 8,8 points de déciles publiés, faute de place sous le premier décile. La méthode de calage a été corrigée pour cette raison ; les tolérances n'ont pas bougé.

Variantes, en milliers de ménages : RFR à 0,85 : 5 676 ; à 0,95 : 4 751 ; étudiants gardés : 5 344 ; déciles comptés par ménage : 5 309. L'INSEE compte des **personnes** (Sources et méthodes Filosofi, § 10.3) : le choix central est le bon.

### 5.4 Règle de 2025, revenus portés à 2023

| | Chèques | Total | Moyenne |
|---|---|---|---|
| Envoyés en 2025, France [Sénat, PLF 2027] | 4,2 M, soit environ 3,93 en métropole (mon calcul) | 632 M€ | 151 € |
| Logements du recensement, **droits** | 5,05 M | 754 M€ | 149 € |
| Leur fourchette | 4,23 à 5,44 M | 647 à 806 M€ | 148 à 153 € |
| **`fr-types-2019`, ce que l'écran montrera** | 5,12 M | 764 M€ | 149 € |
| Sa fourchette | 4,30 à 5,51 M | 656 à 816 M€ | 148 à 153 € |

`fr-types-2019` a 29,25 M de ménages, le recensement 28,85 M sans les étudiants seuls : c'est tout l'écart entre ces lignes. Le modèle compte les droits, l'officiel les chèques envoyés. Le Sénat écrit que l'envoi automatique ne touche plus tous les éligibles depuis 2025. **L'écart de 1,1 à 1,2 M mêle donc ce non-recours et l'erreur du modèle.** Un repère : le même rapport compte environ 5,5 M de ménages y ayant droit, soit 5,23 M sans l'outre-mer (mon calcul), et 1,3 M d'entre eux sans chèque en 2025. `fr-types-2019` est à 2 % de ce nombre. Réserve : ce sont les chèques envoyés avant 2025, avec l'ancienne règle. L'écran montre les droits et cite le nombre envoyé à côté. Ne pas inventer de taux de recours.

### 5.5 Fichiers à changer

Fait, sauf `frontend/`. Voir 5.8 pour ce qui a changé en route.

| Fichier | Changement |
|---|---|
| `templates/schema.py`, `templates/packs/` | `EnergyVoucherParameters` (`energy_voucher`) : `rate_schedule` = multiplicateur par année, `ceilings`, `amounts`. Cinq types et leurs modèles supprimés |
| `templates/energy_voucher.py` (nouveau, environ 60 lignes) | Barème en vigueur, sa source, `simulate_energy_voucher(table, policy, year)` : mêmes colonnes de sortie que la taxe carbone (`income`, `energy_voucher`, `disposable_income`) |
| `templates/current_law.py` (déplacé), `interfaces/api.py` | Section 3 |
| `computation/openfisca_api_adapter.py` | Un aiguillage de plus. Table sans `tax_income` : refus avec quoi, pourquoi, comment |
| `population/table.py` | `tax_income` (€ par an) et `tax_units` (UC), facultatives. L'une sans l'autre : refus |
| `examples/populations/` | Script commun du recensement ; `fr_types_2019.py` et `fr_households_2019.py` l'utilisent |
| `data/populations/fr-types-2019/` | Table refaite (168 284 lignes au lieu de 1 680, puis 185 123 au lot 11), recette, sources, une table par variante comme `fr-foyers-2019` |
| `server/routes/templates.py`, `categories.py`, `server/models.py` | `LIVE_READY_TYPES`, catégories |
| `frontend/` : `typeConstants.ts`, `policyTypes.ts`, `naming.ts`, `effects.ts`, `api/types.ts` | Nouveau type, textes en deux langues, anciens types retirés |
| `validation/energy_voucher_2021/` | L'étude 5.3, avec la règle du ménage, par **la même fonction** |

Les tests qui citent les cinq types supprimés sont à revoir : au plus 11 fichiers Python et 10 fichiers de l'écran (`grep -rl "feebate\|rebate\|vehicle_malus\|subsidy\|energy_poverty"`).

### 5.6 Tests

1. Les quatre cas à la main de 5.1, et chaque seuil à 1 € près.
2. Doubler le multiplicateur double la dépense et ne change pas le nombre de ménages.
3. Le chèque en vigueur comparé à la loi : zéro pour chaque ménage. Taxe + chèque : somme des deux effets, ménage par ménage.
4. `fr-types-2019` : taxe carbone inchangée à 10⁻⁶ près, les chiffres publiés déjà testés compris.
5. Acceptation, vrai serveur : la campagne 2021 avec les tolérances de 5.3. **Les deux contrôles qui échouent sont écrits comme échecs connus**, valeur comprise, comme les écarts de `fr-foyers-2019` : ni tolérance élargie, ni test retiré.
6. Table sans `tax_income`, ou ensemble « impôt + chèque » : refus en mots simples.

### 5.7 À l'écran

- **Choisir** : « Chèque énergie », un nombre par année (« 1 = montants d'aujourd'hui »), les seuils et montants repliés.
- **Lire** : ménages aidés, coût, gain moyen par dixième, perdants. Une phrase : « Ce sont les ménages qui ont droit au chèque. En 2025, 4,2 millions l'ont reçu. »
- **Douter** : la fourchette 4,3 à 5,5 M, et « La part aidée du 2e et du 3e dixième s'écarte des chiffres publiés ».
- **Fini quand** : quelqu'un choisit à l'écran une taxe à 100 €/t et un chèque doublé, lit l'effet par dixième, le coût, la fourchette et les écarts ; les tests de 5.6 passent ; le juge accepte.

### 5.8 Ce qui est écrit (30 décembre 2026)

**Changer un plafond de 100 €.** Le premier juge a refusé le lot pour une erreur ici : chaque ménage était au milieu de sa tranche de 250 €, et relever le dernier plafond de 100 €, comme la loi en 2021, donnait zéro sans un mot. Les revenus sont maintenant répartis dans la tranche, selon le poids. La loi ne bouge pas : 5 115 368 ménages et 764,5 M€. Effet par rapport à la loi, `fr-types-2019`, ménages puis M€ :

| Plafonds | Avant | Maintenant | Calcul tous les 10 € |
|---|---|---|---|
| Dernier +50 € | 0 ; 0 | 26 700 ; 1,54 | 26 800 ; 1,55 |
| Dernier +100 € | 0 ; 0 | 53 000 ; 3,06 | 53 500 ; 3,09 |
| Dernier +150 € | 132 000 ; 7,6 | 79 700 ; 4,60 | 80 200 ; 4,63 |
| Dernier -100 € | -112 000 ; -6,5 | -56 100 ; -3,24 | -54 700 ; -3,16 |
| Tous +1 % | 0 ; 4,9 | 58 200 ; 8,28 | 58 900 ; 8,45 |
| Tous +2 % | 132 000 ; 17,3 | 116 500 ; 16,52 | 117 000 ; 16,69 |
| Dernier +500 € | 292 000 ; 16,8 | 291 600 ; 16,82 | 292 400 ; 16,88 |
| Dernier +1 000 € | 663 000 ; 37,8 | 663 000 ; 37,80 | 664 500 ; 37,90 |

Quand les quatre plafonds bougent ensemble, de -2 000 à +9 000 €, l'erreur sur un changement de 50, 100 ou 250 € ne dépasse pas 20 000 ménages et 1,3 M€, dans la table et ses cinq variantes ; sur le niveau, 0,5 %. En dessous de 50 €, elle peut atteindre près de la moitié de l'effet : la recette dit que le résultat ne veut rien dire. Un test le refait pour les six tables.

Dans `fr-households-2019`, reconstruite le même jour, la loi n'a pas bougé non plus (4 974 000 ménages, 759,8 M€). L'erreur y est plus grande, parce que chaque ligne n'a qu'un revenu, tiré au sort : 47 000 ménages et 2,76 M€ pour le dernier plafond +100, contre 53 500 et 3,09 M€. Pour 50 à 250 €, elle ne dépasse pas 35 000 ménages et 4 M€, dans les six tables. Sa recette le dit.

Le même défaut a été cherché ailleurs. Les cinq variantes de la fourchette l'avaient : corrigées. Les tailles de foyer n'ont que trois valeurs, et l'utilisateur ne peut pas changer leurs bornes. L'impôt sur le revenu change de façon continue autour d'un seuil : un pas de 250 € n'y crée pas de saut (raisonnement, pas un nouveau calcul). Sur son propre tableau, l'utilisateur a les revenus qu'il donne : un tableau de peu de lignes a le même défaut, que l'outil ne peut pas corriger.

**La taille de la table a été choisie sur la précision quand on change les plafonds, avant toute nouvelle comparaison avec un chiffre officiel.** L'étude coupait les revenus tous les 500 €, et aux plafonds de la loi : juste pour la loi, faux dès que l'utilisateur les change. Écart au calcul tous les 25 €, avec chaque ménage au milieu de sa tranche, quand les quatre plafonds bougent ensemble de -2 000 à +9 000 € :

| Pas de revenu par unité | Nombre de ménages, au pire | Coût, au pire |
|---|---|---|
| 1 000 € | 6,5 % | 5,5 % |
| 500 € | 3,3 % | 1,8 % |
| **250 €, retenu** | **1,4 %** | **0,9 %** |
| 125 € | 0,9 % | 0,4 % |

La table a **168 284 lignes** (185 123 depuis le lot 11, voir 5.9). L'estimation de 107 352, donnée avant l'écriture, valait pour la règle de 2021 et les revenus de 2019 : avec le foyer du contrat et les revenus de 2023, il y a plus de cas différents. Elle pèse 0,7 Mo, et ses cinq variantes 3,6 Mo : c'était 0,3 et 1,6 avant de répartir les revenus dans chaque tranche.

| Temps mesuré, taxe et chèque, machine partagée | 1 an | 10 ans |
|---|---|---|
| Simulation | 0,4 à 0,8 s | 1,4 à 2,4 s |
| Fourchette (13 calculs par an) | 1,1 à 2,5 s | 1,8 s, ou 4 s si le taux change chaque année |

Mémoire : 0,6 Go. Deux années aux mêmes taux ne sont calculées qu'une fois dans la fourchette, qui prenait 8 à 10 s avant.

**Quatre erreurs connues.** Aucune tolérance n'a bougé, rien n'a été réglé. Où chacune est écrite : les 2e et 3e dixièmes dans la recette, `validation/` et la réponse du serveur ; les perdants dans la recette et la réponse ; l'écart de `fr-households-2019` dans sa propre recette et dans `_sources.md` seulement.

| Contrôle | Publié ou autre calcul | Obtenu | Tolérance |
|---|---|---|---|
| 2e dixième ayant le chèque, 2021 | 59,9 % | 73,4 % | 15 % |
| 3e dixième, 2021 | 19,6 % | 6,8 % | 15 % |
| `fr-households-2019` contre `fr-types-2019`, ménages ayant droit au chèque | 5 115 000 | 4 975 000 (-2,8 %) | 2 % |
| Perdants du 1er dixième, taxe à 100 €/t et chèque doublé, `fr-types-2019` contre `fr-households-2019` | 24,6 % | 28,6 % | 3 points |

**Depuis, la France détaillée a été refaite** par une description, comme `fr-types-2019` (`design/synthetic.md`). Les deux dernières lignes comparaient avec l'ancienne table : elles ont disparu avec elle. Le contrôle des perdants n'est pas remplacé : nous n'avons pas trouvé de chiffre publié pour le refaire.

**Taxe à 100 €/t et chèque doublé, `fr-types-2019`, règle de 2025** (remplace l'illustration de la section 3) :

| Dixième | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Effet moyen, € par ménage | +64 | -98 | -171 | -194 | -209 | -215 | -236 | -236 | -242 | -233 |
| Perdants, % | 29 | 72 | 85 | 89 | 91 | 92 | 95 | 94 | 95 | 93 |

L'État gagne 5,18 Md€ de plus qu'avec la loi : 5,95 de taxe, moins 0,76 de chèque.

**Ce qui diffère de l'étude.**

- Les revenus au-dessus de 20 000 € par unité sont ensemble. Un plafond plus haut est donc refusé sur ces populations, avec la raison, et accepté sur le tableau d'un utilisateur.
- Dans `fr-households-2019`, le revenu fiscal est tiré parmi les logements du même dixième, nombre de personnes, statut d'occupation et âge. L'étude ne regardait que le dixième et les personnes.
- Deux chèques dans un même ensemble : refus, et l'écran n'en propose pas de second.
- L'écran laisse choisir une population sans revenu fiscal, comme `fr-deciles-2017` : le refus vient au lancement, avec la population à prendre.
- Les plafonds et les montants valent pour toutes les années : seul le multiplicateur change d'une année à l'autre. Des plafonds par année demanderaient une autre forme de paramètre, à l'écran comme dans l'impôt sur le revenu.
- Par voiture, logement ou chauffage, la réponse du serveur prévient de ne pas conclure sur ceux qui ont droit au chèque.

### 5.9 Lot 11 : l'aide à l'achat d'une voiture (31 décembre 2026)

Une décision, `data/populations/fr-types-2019/decisions/car.json`, une colonne, `tax_income_per_part`, et un juge, `validation/electric_cars_2022/`. Aucun nouveau type : la politique `purchase_aid` change les valeurs de la décision.

**Deux marchés, neuf et occasion**, et non un choix entre les deux. Une aide ne change donc pas le nombre de voitures neuves. Selon l'IPP, 51 % des acheteurs que l'aide fait changer viennent de là : cette part n'est pas comptée, et l'écran le dit. Pour la compter, il faudrait un choix emboîté, où l'aide change le premier choix à travers le second.

**La règle d'aujourd'hui**, lue sur des pages officielles le 31 décembre 2026 :

| Terme | Valeur | Source |
|---|---|---|
| Bonus de l'État | Aucun depuis le 1er juillet 2025 | SDES, aides de 2024 |
| Certificats par voiture | 49,1 MWh cumac | Fiche TRA-EQ-117, version A83-6, du 1er juin 2026 |
| Coefficient | 9, ou 12 si la voiture et sa batterie sont européennes | service-public.gouv.fr F39188, vérifié le 20 novembre 2026, jusqu'au 31 août 2029 |
| Plafond | 16 880 € par part : déciles 1 à 5 | Arrêté du 5 novembre 2026, en vigueur le 16 novembre |
| Prix d'un certificat | 13 €/MWh cumac sous le plafond, 8 au-dessus. **Un seul prix pour tout l'outil**, avec une seule fourchette : de 9,1 et 5,6 à 17,06 et 8,92 | Ministère, communiqué du 26 novembre 2025 ; haut de la fourchette : note du 13 novembre 2026, prix à terme pour 2027 |

Soit **5 745 € sous le plafond et 3 535 € au-dessus**. Aucune règle ne fixe ce montant : la fourchette va de 30 % de moins, ce que les fournisseurs avaient versé fin octobre 2026, à un tiers de plus, si toutes les voitures étaient européennes. Le prix à terme de 2027 donne 7 540 et 3 940 € : il est dans cette fourchette. Ce ne sont pas des dépenses de l'État.

Le coefficient 15 ou 20 de ceux qui roulent beaucoup pour leur travail finit le 31 décembre 2026 : il n'est pas dans la décision. Pour 2027, aucun autre changement trouvé sur une page officielle. **À revoir avant de citer ces montants.**

**Une part n'est pas une unité de consommation.** `tax_units` compte des unités ; le plafond de la voiture est par part. La colonne `tax_income_per_part` additionne les revenus de tous les foyers fiscaux du logement et les divise par toutes leurs parts, comme le demande [service-public.gouv.fr](https://www.service-public.gouv.fr/particuliers/vosdroits/F34014). Lire l'un pour l'autre donnerait 32 % des ménages sous le plafond au lieu de 42 %. Les revenus n'ont pas de paliers : 100 € de plafond en plus ajoutent 0,3 à 0,5 % des ménages, entre 14 900 et 18 900 €.

**Habiter un appartement** réduit les chances de choisir l'électrique, à revenu, âge, famille et lieu égaux [SDES, acheteurs de 2022]. Tout cet écart est attribué à la recharge, avec une fourchette qui descend à 0. Dans le fichier, il est dans la formule du prix, divisé par la sensibilité au prix : le logit perd ainsi exactement 0,43, quel que soit le dixième.

**Ce que cela donne.** 3 000 € de l'État sous le plafond, en plus de l'aide d'aujourd'hui, première année, avec la fourchette :

| | Résultat | Fourchette |
|---|---|---|
| Voitures électriques neuves en plus | 6 600 | 1 600 à 8 100 |
| Coût pour l'État | 143 M€ | 125 à 178 |
| dont pour des ménages qui l'auraient achetée sans cette aide, au plus | 127 M€ | 110 à 154 |
| Coût pour les fournisseurs d'énergie, à cause des voitures en plus | 31 M€ | 8 à 46 |

Aucun chiffrage officiel de cette aide : résultat **non vérifié**, et **trop bas** pour deux raisons :

- **Les revenus modestes.** Le modèle leur donne 21,0 % des voitures aidées de 2024, contre 23,2 % publiés. Un cas de la fourchette leur donne la part publiée : 155 M€ et 6 900 voitures. Il ne devient pas la valeur centrale, car il est réglé sur la réponse.
- **Les acheteurs venus de l'occasion** ne sont pas comptés : il manque des voitures et du coût, et le coût par voiture en plus est trop élevé.

Ce qui fait les bornes : pour les voitures, des acheteurs qui réagissent moins (en bas) et l'aide donnée à toutes les voitures électriques (en haut) ; pour le coût, des revenus plus élevés de 5,6 % (en bas) et la même aide à toutes (en haut). Les réactions utilisées, par dixième, sont plus fortes dans les dixièmes 2 à 6 que toutes celles de l'autre étude : même sa valeur la plus haute donne moins de voitures.

**Ce que la nouvelle population a changé**, sans toucher à la décision :

| | 1 680 types | 200 000 ménages |
|---|---|---|
| Coût pour l'État | 122 M€ (107 à 152) | 143 M€ (125 à 178) |
| Voitures en plus | 5 700 (1 400 à 6 900) | 6 600 (1 600 à 8 100) |
| Ménages sous le plafond | 41 % | 42 % |
| Voitures aidées de 2024 sous la médiane, 23,2 % publiés | 18,0 % | 21,0 % |

Dans l'ancienne table, tous les types d'un dixième avaient les mêmes revenus fiscaux. Dans la nouvelle, chaque ménage a le sien, lié à son âge et à sa famille.

Écarts avec les chiffres publiés, bons et mauvais : [`validation/README.md`](../validation/README.md).

## 6. L'ordre des lots

| Lot | Contenu | Fini quand | Dépend de | Risque |
|---|---|---|---|---|
| **10** | Chèque énergie, loi en vigueur de chaque politique, ménage des types | Voir 5.7 | Lots 8 bis et 9 fusionnés | **Faible.** Écrit (5.8) |
| **11** | Aide à l'achat d'une voiture, revenu par part. Écrit (5.9), avec le type `purchase_aid` au lieu de `car_purchase` | Sans le bonus de 2022 : -18,9 % à 5 points près ; barème réel de 2022 : bonus moyen à 15 % de 5 375 €. Ne pas comparer les totaux : le SDES compte 125 000 électriques neuves, l'IPP 93 400 | 10. `investment.json` pour `fr-types-2019` (retire `fr-deciles-2017`) | **Moyen.** Sensibilités du simple au triple |
| **11 bis** | Malus réel, CO2 et masse | Recette des ménages 2022 à 25 % de 101 M€ | Base européenne ouverte : service en panne les 30 et 31 décembre 2026, à réessayer | **Fort.** Sans elle, **ne pas le faire** : pas fait |
| **12** | Aide aux pompes à chaleur : une décision sur le chauffage, sans nouveau type. **Conçu, pas codé** : [`lot-12.md`](lot-12.md) | Cinq contrôles, tolérances écrites avant tout calcul (`validation/heating_aid_2024/`). Trois échouent dans un essai hors du dépôt | 11 | **Fort.** La règle a changé le 11 décembre 2026 |
| **13** | Tronc complet : personnes, familles, foyers. OpenFisca par paquets | Impôt du lot 9 à l'identique de ses tolérances ; `fr-foyers-2019` retirée ; couverture D2 et D3 du chèque recalculée | 9, 10 | **Fort.** Le plus gros lot |
| **14** | Prestations familiales, sauf ASF | AF, complément familial, rentrée : nombre et total à 10 % | 13 | **Faible** |
| **15** | Aides au logement | Tolérances fixées dans `lot-15.md` | 13, loyers par zone. Loyers trouvés (`lot-15.md`) | **Fort** |
| **16** | RSA, puis prime d'activité | Tolérances fixées dans `lot-15.md` : la cible de 1,76 M pour le RSA était trop basse | 13, revenus mensuels, non-recours | **Fort.** « Non vérifié » probable |

Les tolérances des lots 11 bis, 12 et 13 sont fixées avant tout calcul. Celles des lots 11, 14, 15 et 16 le sont **après** les essais grossiers de cette étude : le dire dans ces lots.

**Pourquoi les prestations sont si tard.** Essai grossier avec OpenFisca sur les mêmes ménages (décembre 2019, droits complets, 87 069 familles, sans les ménages complexes, sans tolérance : c'est un test de faisabilité) :

| | Essai | Officiel | Lecture |
|---|---|---|---|
| AF | 4,61 M ; 10,8 Md€ | 5,10 M ; 12,7 | Champ plus petit : ni DROM, ni ménages complexes |
| Complément familial | 0,94 M ; 2,35 | 0,91 M ; 2,3 | Bon |
| Rentrée scolaire | 2,77 M ; 2,0 | 3,14 M ; 2,0 | Correct |
| ASF | **1,82 M** ; 4,1 | 0,80 M ; 1,8 | Faux : donnée à tout parent isolé |
| RSA | 1,47 M ; **6,1** | 1,71 M ; 13,6 (euros de 2025) | Faux : un revenu lissé cache les mois sans rien |
| Prime d'activité | 6,81 M ; 16,0 | 4,36 M reçoivent ; 11,3 (euros de 2025) | Près des 6,6 à 7,1 M d'éligibles, peut-être par chance |
| Aides au logement | **4,18 M** ; 9,9 | environ 6,5 M ; 16,9 | Faux : loyers inventés, pas d'étudiants |

Quatre minutes, **7,8 Go** : trop pour un utilisateur. Calculer par paquets de 20 000 familles.

### Ce qu'il ne faut pas faire

- **Régler le modèle sur un total** (non-recours tiré au hasard jusqu'à retrouver le nombre du RSA, corrélation de rang à 0,95) : le contrôle ne contrôlerait plus rien.
- **Fusionner au hasard des enquêtes** sans dire ce que cela suppose. Le lot 6 l'a retiré.
- **Simuler l'emploi** après une réforme du RSA ou de la prime : aucune donnée ouverte ne le permet.
- **Écrire une règle à la fois dans OpenFisca et dans le projet.** Le chèque est ici ; s'il entre un jour à jour dans OpenFisca, retirer le nôtre.
- **Le malus des sociétés** : ce ne sont pas des ménages. Le dire, car c'est l'essentiel de la recette.

## 7. Sources et reproduction

`lot-10/sources.tsv` donne l'adresse, la réponse et le SHA-256 de chaque fichier ouvert. Ceux que les calculs utilisent :

| Source | Année | Licence | SHA-256 (début) |
|---|---|---|---|
| INSEE, recensement, fichier détail Individus (`fd-indcvi-2020.parquet`) | 2020 | [Licence Ouverte 2.0](https://www.insee.fr/fr/information/2008466), page [7706119](https://www.insee.fr/fr/statistiques/7706119). La copie de data.gouv.fr, que le script lit, dit « licence non spécifiée » : citer la page de l'INSEE | `f6f79f42b3d2` |
| INSEE, Filosofi, déciles déclarés et disponibles, métropole | 2019 | Idem | `1390b5b278a2`, `9728ef815f2a` |
| INSEE, Insee Première 2063, données | 2023 | Idem | `0dea3c4c1836` |
| INSEE, prix, série 001759970 | 2019-2025 | Idem | `0c1652f99ce4` |
| [DREES, Minima sociaux 2022, fiche 35](https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/MINIMA22-MAJ%20Fiche%2035%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf) | 2021 | Chiffres cités | `7f1e9f8b6a10` |
| [Cour des comptes, Le chèque énergie](https://www.ccomptes.fr/sites/default/files/2022-02/20220224-rapport-cheque-energie.pdf) | 2022 | Données ODbL | `5d4d15d8f535` |
| [Sénat, PLF 2027, rapport](https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html) et [avis](https://www.senat.fr/rap/a26-157-2/a26-157-2_mono.html) | 2026 | Chiffres cités | `74a01af582e1`, `5121465f7d6b` |
| [IPP, Perspectives budgétaires, ch. 4](https://www.ipp.eu/wp-content/uploads/2026/06/chapitre_Bonus_malus_eco.pdf) | 2026 | Chiffres cités | `88b80dffecde` |
| [SDES, MaPrimeRénov' par geste 2024](https://www.statistiques.developpement-durable.gouv.fr/les-renovations-energetiques-par-geste-aidees-par-maprimerenov-en-2024), données (media/9635) | 2024 | À vérifier | `a353664065e2` |
| [Anah, chiffres clés 2025](https://www.anah.gouv.fr/action/chiffres-cles-2025-menages) | 2025 | Etalab 2.0 | `921ceec64e8c` |
| [ADEME Car Labelling](https://www.data.gouv.fr/datasets/ademe-car-labelling) | 2026 | Licence ouverte 2.0 | `3e1c25363beb` |
| [DREES, jeu 336](https://data.drees.solidarites-sante.gouv.fr/explore/dataset/336_minima-sociaux-rsa-et-prime-d-activite/) | 2019-2025 | Licence ouverte 2.0 | `324369fc203d` |

**Autres pages citées, ouvertes** : service-public [F33667](https://www.service-public.gouv.fr/particuliers/vosdroits/F33667), [F35947](https://www.service-public.gouv.fr/particuliers/vosdroits/F35947), [F35950](https://www.service-public.gouv.fr/particuliers/vosdroits/F35950), [F39188, servie à l'adresse F34014](https://www.service-public.gouv.fr/particuliers/vosdroits/F34014), [F39280, servie à F39711](https://www.service-public.gouv.fr/particuliers/vosdroits/F39711), [F35083](https://www.service-public.gouv.fr/particuliers/vosdroits/F35083) ; DREES [2024, fiche 36](https://drees.solidarites-sante.gouv.fr/sites/default/files/2024-10/MS24%20-%20Fiche%2036%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf), [2022, fiche 34](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/MINIMA22-MAJ%20Fiche%2034%20-%20Les%20aides%20au%20logement.pdf), [CPS 2025, fiche 8](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2026-05/CPS2025%20-%20Fiche%2008%20-%20Le%20risque%20famille.pdf), [fiche 10](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2026-05/CPS2025%20-%20Fiche%2010%20-%20Le%20risque%20logement.pdf), [DD92](https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-02/DD92.pdf), [ER 1370](https://drees.solidarites-sante.gouv.fr/publications-communique-de-presse/etudes-et-resultats/260506-non-recours-au-rsa-fin-2021), [ER 1379](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2026-07/ER1379_Non-recours_PA.pdf) ; SDES [immatriculations](https://www.statistiques.developpement-durable.gouv.fr/media/7226/download?inline), [ampleur 2024](https://www.statistiques.developpement-durable.gouv.fr/media/9637/download?inline) ; INSEE [prestations par dixième](https://www.insee.fr/fr/statistiques/7941379), [note Filosofi 2023](https://www.insee.fr/fr/metadonnees/source/fichier/Note_accompagnement_Filosofi_2023.pdf), [Sources et méthodes Filosofi](https://www.insee.fr/fr/metadonnees/source/fichier/Sources_methodes_Filosofi_juin2023.pdf).

**Non ouverts**, sans contourner : Légifrance (403), budget.gouv.fr (page de protection), rapport 2932 de l'Assemblée nationale sur le chèque énergie (« en maintenance », deux essais le 30/12), base CO2 de l'Agence européenne (panne), bilan 2019 des aides au logement (404). La loi 2025-127 (art. 173) n'est connue que par le Sénat et service-public.

**Relancer.** Le chèque : `examples/populations/census_2020_tax_households.py` (une fois, 532 Mo à télécharger, 3,4 Go de mémoire), `fr_types_2019.py`, `fr_households_2019.py`, puis `validation/energy_voucher_2021/study.py`. Le bonus :

```
.venv/bin/python -I design/lot-10/bonus.py src data/populations/fr-deciles-2017/investment.json
```

`of_cases.py` demande OpenFisca. `benefits.py` (7,8 Go) lit des prototypes supprimés : ils sont dans le commit `7acd04a`.
