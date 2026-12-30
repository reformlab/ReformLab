# fr-deciles-2017 : sources, méthode et comparaison

Dix ménages moyens, un par dixième de niveau de vie, chacun représentant 2 947 840 ménages (France, 2017). Données consultées le 30 décembre 2026. Reconstruire : `uv run python examples/populations/fr_deciles_2017.py`.

## Comparaison avec les chiffres publiés

Composante carbone à 44,6 €/tCO2, consommation inchangée, **hors TVA**. Avec la TVA à 20 %, les ménages paient 224 € en moyenne au lieu de 187 €.

| Payé par les ménages | Publié | ReformLab | Écart | Sans les biocarburants |
| --- | --- | --- | --- | --- |
| Carburants (S9, année 2019) | 3,13 Md€ | 3,59 Md€ | +15 % | 3,26 Md€ (+4 %) |
| Logement (S9, année 2019) | 2,1 Md€ | 1,92 Md€ | -9 % | 1,92 Md€ (-9 %) |
| Total (S9, année 2019) | 5,2 Md€ | 5,51 Md€ | +6 % | 5,18 Md€ (0 %) |
| Moyenne par ménage (S12, enquête de 2011) | 176 € | 187 € | +6 % | 176 € (0 %) |

L'ordre de grandeur est retrouvé. Mais **le total tombe juste en partie parce que deux écarts se compensent** : trop sur les carburants, pas assez sur le logement.

**Carburants, +0,46 Md€. Deux causes, l'une constatée, l'autre probable.**

- 0,20 Md€ : trop de litres. Les ménages achèteraient ici 32,0 milliards de litres (S3). Les statistiques de circulation en comptent 30,2 pour toutes les voitures et les deux-roues, voitures de société et étrangères comprises (S4). ReformLab en compte donc probablement trop. S4 ne couvre pas l'outre-mer.
- 0,31 Md€ : les biocarburants, cause probable mais non prouvée. S9 multiplie des émissions par le taux : 68,7 MtCO2 × 44,6 € = 3 064 M€, le montant de son tableau 3 pour les voitures. Les litres des voitures dans S4 donnent 74,5 Mt avec les biocarburants et 67,6 Mt sans. S9 semble donc les avoir retirés, comme le fait l'inventaire national (S11, page 7). Mais S9 ne le dit pas, et S4 cite 72,4 MtCO2e pour les voitures en 2017. La vraie taxe porte sur le litre entier : 11,8 centimes par litre de gazole et 10,2 par litre d'essence en 2018 (S14), contre 11,7 et 10,3 ici.
- Les deux corrections ensemble donnent 3,08 Md€, soit 2 % de moins que S9.

**Logement, -0,18 Md€. Expliqué pour moins de la moitié.** 2017 était une année douce : une météo normale ajoute 0,08 Md€. Le reste, 0,10 Md€, n'est pas expliqué : le tableau 2 de S9, consacré au résidentiel, n'a pas pu être lu.

**Moyenne de 176 € (S12). Écart non expliqué.** L'étude donne aussi les émissions directes : 4,25 tCO2e par ménage en moyenne, contre 4,19 tCO2 ici (-1 %). Mais 4,25 × 44,6 fait 190 €, pas 176 €. L'étude ne dit pas ce qui est retiré. L'accord obtenu sans les biocarburants peut donc être une coïncidence.

**Par dixième de niveau de vie** (euros par ménage) :

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Publié (S12) | 96 | 123 | 138 | 152 | 168 | 192 | 195 | 206 | 241 | 250 |
| ReformLab | 109 | 138 | 155 | 180 | 193 | 197 | 216 | 210 | 228 | 245 |
| Écart | +13 % | +12 % | +12 % | +18 % | +15 % | +3 % | +11 % | +2 % | -5 % | -2 % |

Le profil de ReformLab est plus plat : les ménages modestes paient plus que dans S12, les plus aisés un peu moins. S12 utilise l'enquête de 2011, ReformLab celle de 2017. Rien ne permet ici de séparer l'effet de l'année de celui de la méthode.

**Ce que cette comparaison prouve, et ne prouve pas.** Elle vérifie la chaîne de calcul et les ordres de grandeur. Ce n'est pas une validation indépendante : les références et ReformLab s'appuient en partie sur les mêmes statistiques du SDES et de l'INSEE.

## Fourchette

Une variante à la fois, dans `sensitivity.json`. C'est une plage de sensibilité, pas un intervalle de confiance. Contenir un chiffre publié ne prouve rien : la plage est large.

| Variante | Md€ | € par ménage | 1er dixième | 10e dixième |
| --- | --- | --- | --- | --- |
| Valeur centrale | 5,51 | 187 | 109 | 245 |
| Consommation déclarée dans l'enquête | 4,57 | 155 | 90 | 206 |
| Litres comptés par les statistiques de circulation (S4) | 5,31 | 180 | 105 | 237 |
| Facteurs d'émission des tarifs français, carburants (S14) | 5,53 | 187 | 109 | 246 |
| Sans les biocarburants | 5,18 | 176 | 102 | 231 |
| Autre répartition entre dixièmes (S12, enquête de 2011) | 5,51 | 187 | 92 | 283 |
| Météo normale | 5,59 | 190 | 110 | 249 |
| Réaction des ménages à l'écart avec les 30,5 €/t des prix de 2017 | 5,44 | 184 | 107 | 242 |

- La borne basse vient d'une enquête qui enregistre moins d'énergie que ce qui a été vendu : 20 % de moins pour les carburants. C'est un plancher, pas un scénario plausible.
- Cette même variante convertit les bouteilles de butane au prix du gaz de ville, faute d'un prix à part.
- Les facteurs d'émission du gaz et du fioul ne varient pas, faute d'une seconde source.
- La fourchette ne couvre pas ce qui a changé depuis 2017 (véhicules, chauffage, prix, revenus). Ces changements peuvent compter davantage que la fourchette elle-même.

## Achats de voitures et de chauffages

Au choix de l'utilisateur, les ménages achètent des voitures et des chauffages au fil des ans. Le dossier `decisions/` a un fichier par décision, `car.json` et `heating.json`, qui donne chaque valeur avec sa source, ou avec sa mention d'hypothèse et sa fourchette. Seule la TVA, commune à toutes, est dans le code (`investment/run.py`). L'écran et le manifeste les reprennent.

- **Voitures** : le parc électrique de chaque dixième part du 1er janvier 2023. Chaque année, une partie des voitures est remplacée par des neuves ou des occasions, dont une part électrique. Une voiture électrique est remplacée aussi souvent qu'une autre.
- **Chauffage** : la part des logements au gaz et au fioul suit la statistique jusqu'en 2024, puis continue comme en 2024.
- **Taxe** : l'écart avec la taxe en vigueur change le coût de chaque achat, donc la part de ceux qui choisissent l'électrique ou quittent le gaz (modèle logit). Avec la taxe en vigueur, rien ne change.
- **Énergie taxée** : celle de 2017, multipliée par la part de l'équipement qui brûle encore du carburant, du fioul ou du gaz, rapportée à celle de 2017.

Le modèle est un logit : `log(part / (1 - part)) = constante + sensibilité × coût`. Chaque valeur y a un seul rôle, écrit à côté d'elle et montré à l'écran :

| Rôle | Valeurs | D'où elles viennent |
| --- | --- | --- |
| Calibrer la constante | Achats de 2022 par dixième, puis parts nationales de 2023 à 2025 ; part des chaudières à gaz remplacées par du gaz | Statistiques observées |
| Dire comment un coût change le choix | Sensibilité, poids du carburant futur, taux d'intérêt, durée | Études publiées : une part observée ne dit rien de la réaction à un coût |
| Dire ce que la taxe ajoute au coût | Kilomètres, consommation, TVA | Statistiques et loi |
| Dire ce qui est possédé et remplacé | Parc de 2023, achats par an, logements au gaz et au fioul | Statistiques observées |
| Dire la suite après la dernière année observée | Part électrique en 2035, sortie du gaz et du fioul | Hypothèses, avec fourchette |

- La constante a une partie par dixième (achats de 2022) et une partie par an, la même pour tous (évolution nationale depuis 2022). L'écart entre dixièmes reste donc celui de 2022.
- La moyenne des dixièmes ne retombe pas exactement sur la part nationale, et c'est voulu : en 2022, 18,43 % contre 18,30 % pour les voitures neuves, 1,31 % contre 1,21 % pour les occasions. Les dixièmes laissent de côté les acheteurs dont le niveau de vie est inconnu, qui achètent moins d'électrique.

Voitures électriques parmi celles des ménages, au 1er janvier :

| | 2023 | 2024 | 2025 | 2026 |
| --- | --- | --- | --- | --- |
| Calculé | 1,25 % | 1,76 % | 2,29 % | 2,81 % |
| Publié (SDES, parc des particuliers) | 1,20 % | 1,74 % | 2,27 % | 2,76 % |

- L'écart de départ vient des voitures dont le niveau de vie du propriétaire est inconnu : la table par dixième les laisse de côté.
- Ce contrôle porte sur le calcul du parc à partir des achats, pas sur la réaction à la taxe. Les parts de logements au gaz et au fioul jusqu'en 2024 sont des données d'entrée : les retrouver ne prouve rien.
- La réaction des acheteurs de voitures est contrôlée à part. Retirer le bonus de 2022 (5 375 € par voiture) ferait baisser les ventes de voitures électriques de 20 % ; l'Institut des politiques publiques trouve 19 % (juin 2026, tableau 4.1). La sensibilité vient de la même étude : le calcul est donc cohérent avec elle, sans la confirmer.
- La réaction des ménages qui changent de chauffage n'a été comparée à aucun résultat observé.

Effet d'une taxe de 100 €/t dès 2026, en 2035 :

| | Loi actuelle | 100 €/t | Fourchette à 100 €/t |
| --- | --- | --- | --- |
| Voitures électriques | 8,13 % | 8,28 % | 8,02 à 16,24 % |
| Logements au gaz | 28,78 % | 28,39 % | 22,25 à 32,81 % |

La taxe change donc peu les achats. La fourchette vient surtout de ce que les ménages achèteront de toute façon.

Limites propres à ces achats :

- La taxe change le choix au moment d'un achat, pas la date de l'achat, ni l'usage de la voiture ou du chauffage.
- L'effet sur le revenu ne compte ni le prix de la voiture ou du chauffage, ni l'énergie économisée ou achetée à la place.
- La variante « réaction des ménages » (S10) s'ajoute aux achats. Une partie de cette réaction est peut-être déjà dans les achats.
- Règlement (UE) 2023/851 : la fin des voitures neuves émettant du CO2 en 2035 n'est qu'une borne haute, car sa révision était en discussion fin 2026. À revérifier.

## Méthode

- **Carburants** : dépense moyenne par ménage (S3) divisée par le prix à la pompe, au partage essence et gazole des voitures (S4). Le même partage est appliqué à tous les dixièmes, faute de donnée. Prix de l'essence : SP95. Contrôle : ces 31,95 milliards de litres contiennent environ 26,1 Mtep, contre 26,4 Mtep d'énergie pour les déplacements des ménages dans S3 (figure 5.2.1), soit 1 % d'écart.
- **Gaz et produits pétroliers du logement** : consommation nationale du résidentiel (S3) divisée par le nombre de ménages (S2). Le butane et le propane sont comptés comme du fioul, ce qui surestime un peu leur CO2 (73,7 contre 65,5 tCO2/TJ, S5).
- **Répartition entre dixièmes** : profil des dépenses de l'enquête Budget de famille (S1). Hypothèse : tous les ménages paient le même prix. Le code 0452 réunit le gaz de ville et les bouteilles de butane ; il sert de profil au gaz naturel. Les produits pétroliers, butane compris, suivent le code 0453, celui des combustibles liquides.
- **Part fossile d'un litre** (variante sans biocarburants) : S3 donne la part des biocarburants dans l'énergie. Elle est convertie en litres avec S13, en comptant tout le biocarburant de l'essence comme de l'éthanol pur.
- **Factures jointes électricité et gaz** (S1, code 0450) : 38,6 % attribués au gaz, pour retrouver le rapport gaz sur électricité de S3.
- **Revenu** : niveau de vie moyen par dixième (S7, 2018) multiplié par le nombre d'unités de consommation (S12, enquête de 2011), puis calé sur le revenu disponible moyen de 2017 (S6), ramené en euros 2017 avec S7 et S8. C'est la donnée la plus fragile. Elle ne change ni la taxe ni la recette, mais elle change le poids de la taxe dans le revenu.

## Limites

- **L'effet d'une réforme est compté par rapport à la loi actuelle, réduite à une taxe de 44,6 €/t sans reversement** sur les carburants, le fioul et le gaz, pour chaque année simulée (S15 : taux de 2018, tarifs maintenus depuis pour la plupart des produits). L'absence de toute taxe carbone reste au choix ; c'est elle qui sert à la comparaison avec les chiffres publiés ci-dessus.
- **Hausses de l'accise non comptées dans la loi actuelle.** Gaz de chauffage : 8,45 €/MWh de 2018 à 2020, 16,37 en 2024, 16,66 depuis août 2026. Fioul domestique : 15,62 €/MWh en 2024, 16,66 depuis août 2026 (S15, pages 18 et 26). S15 ne les présente pas comme un prix du carbone. Une partie finance l'électricité des zones non interconnectées : 5,93 €/MWh depuis août 2026.
- Les prix de 2017, et donc les consommations de ce fichier, contenaient 30,5 €/t. Les effets supposent une consommation inchangée ; seule la variante de réaction des ménages en tient compte.
- Taxe hors TVA, payée par les ménages seulement : ni entreprises, ni administrations.
- Niveaux de vie par dixième de personnes (S7), appliqués à des dixièmes de ménages.
- Des moyennes seulement : aucun gagnant ni perdant à l'intérieur d'un dixième.
- Pas d'aides, pas de chèque énergie, pas de fiscalité d'outre-mer particulière.
- Facteurs d'émission suisses (S5), à remplacer par la Base Carbone. Ceux des carburants redonnent les tarifs français à 1,5 % près (S14).
- Revenu moyen de S6 en France métropolitaine, nombre de ménages de S2 avec l'outre-mer hors Mayotte.

## Sources

| | Référence | Données utilisées |
| --- | --- | --- |
| S1 | [INSEE, Budget de famille 2017, tableau TF106](https://www.insee.fr/fr/statistiques/4648335), 15 septembre 2020 | Dépenses par ménage et par dixième, codes 0450, 0451, 0452, 0453, 0722 |
| S2 | [INSEE, Ménages selon la structure familiale](https://www.insee.fr/fr/statistiques/2381514), 25 juin 2026 | 29 478,4 milliers de ménages en 2017, France hors Mayotte |
| S3 | [SDES, Bilan énergétique de la France pour 2017](https://www.statistiques.developpement-durable.gouv.fr/bilan-energetique-de-la-france-pour-2017), février 2019 | Dépenses, consommations, prix, biocarburants, conversions |
| S4 | [SDES, Les comptes des transports en 2017](https://www.statistiques.developpement-durable.gouv.fr/les-comptes-des-transports-en-2017-55e-rapport-de-la-commission-des-comptes-des-transports-de-la), figure G3-4 | Essence 9 597 et gazole 19 932 milliers de m³, voitures ; 697 milliers de m³, deux-roues, comptés en essence |
| S5 | [OFEV, Facteurs d'émission de CO2](https://www.bafu.admin.ch/dam/fr/sd-web/NlGIhzJ8OW0t/Faktenblatt_CO2-Emissionsfaktoren_01-2026_FR.pdf), janvier 2026, tableaux 1 et 2 | Facteurs et pouvoirs calorifiques |
| S6 | [INSEE, Revenu disponible des ménages](https://www.insee.fr/fr/statistiques/5371205?sommaire=5371304), figure 2 | 37 400 € par ménage en 2017, en euros 2018, France métropolitaine |
| S7 | [INSEE, Niveau de vie des personnes](https://www.insee.fr/fr/statistiques/5371207?sommaire=5371304), figures 1 et 2 | Niveau de vie moyen par dixième de personnes, 2018 |
| S8 | [INSEE, Niveaux de vie](https://www.insee.fr/fr/statistiques/4238393), figure 1 | 23 920 € en 2017, en euros 2017 |
| S9 | [Callonnec, Gouëdard, Jolivet, Contribution climat-solidarité](https://portail.documentation.developpement-durable.gouv.fr/pub/ITMOUV00253925-fiche-technique-sur-contribution-climat-solidarite.html), mars 2019, partie 2 et tableau 3 | 5,2 Md€ en 2019, dont 3 131,3 M€ de carburants et 2,1 Md€ de chauffage ; 68,7 MtCO2 pour les voitures ; 30,5 €/t en 2017 |
| S10 | [Douenne, document de travail FAERE 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf), partie 3 | Élasticités-prix de -0,45 (transport) et -0,2 (logement) |
| S11 | [Citepa, Evolution des émissions de CO₂ dans le secteur des Transports en France hexagonale](https://www.citepa.org/wp-content/uploads/2026/06/2026_Analyse_Evolution_Emission_GES_Transport.pdf), juin 2026, page 7 | Agrocarburants comptés hors du total national |
| S12 | [Malliet, OFCE Policy brief 62](https://ife.eco/ofce/pdf/pbrief/2020/OFCEpbrief62.pdf), janvier 2020 | 176 € en moyenne (page 8) ; revenus et émissions directes (tableau 1, page 7) ; montants par dixième mesurés sur le graphique 6 (page 9) |
| S13 | [Directive 2009/28/CE, annexe III](https://www.legislation.gov.uk/eudr/2009/28/annex/III), copie du gouvernement britannique | Énergie par litre : gazole 36, essence 32, biodiesel 33, éthanol 21 MJ |
| S14 | [Ecalle, La taxation des carburants, FIPECO](https://www.fipeco.fr/pdf/Carburants2021.pdf), 30 septembre 2021 | Composante carbone en 2018 : 11,8 centimes par litre de gazole, 10,2 par litre de SP95-E5 |
| S15 | [Ministère de la Transition écologique, Guide 2026 sur la fiscalité des énergies](https://www.ecologie.gouv.fr/sites/default/files/documents/Guide%202026%20sur%20fiscalit%C3%A9%20des%20%C3%A9nergies%202026.pdf), pages 6, 8, 9, 17, 18, 25 et 26 | Composante carbone : 30,5 €/t en 2017, 44,6 €/t en 2018, tarifs maintenus depuis pour la plupart des produits ; accise sur le gaz et le fioul de chauffage ; TVA à 20 % |

Les montants par dixième de S12 ne sont pas écrits dans l'étude. Ils ont été mesurés sur les barres du graphique 6. Contrôle : leur moyenne donne 176,1 €, pour 176 € dans le texte.

Les tableaux de S1 ont été recopiés depuis le fichier CSV de l'INSEE et relus une seconde fois. Les sous-postes retombent sur le total 045 à 1 € près.
