# Lot 6 : méthode proposée

Écrit le 30 décembre 2026. Tous les chiffres « obtenus » sortent d'un prototype de 486 lignes, que le code du lot 6 remplace. Les chiffres « publiés » S1, S9 et S12 sont ceux déjà recopiés dans `data/populations/fr-deciles-2017/` : je ne les ai pas rouverts à la source.

**En bref.** Une population détaillée se construit avec trois opérations simples et sans tirage au sort. Elle retrouve la recette nationale à 8 % près et les huit premiers dixièmes à 10 % près. Elle échoue sur les deux dixièmes les plus aisés (-18 % et -23 % par rapport à l'OFCE) : c'est écrit plus bas, sans arrangement.

## 1. La méthode recommandée

Trois opérations, les mêmes pour toutes les populations :

- **partir** d'une table de ménages avec un poids (une enquête, ou des ménages moyens tirés de tableaux publiés) ;
- **répartir** chaque ligne selon un tableau de parts (« parmi les ménages semblables, 36 % se chauffent au gaz ») ;
- **caler** une colonne par un seul facteur pour que son total national soit le total publié.

| Étape | Ce qui est fait | Pourquoi cela suffit |
| --- | --- | --- |
| 1. Ménages et voitures | Une ligne par ménage de l'enquête mobilité (13 825 ménages, 29,25 millions avec les poids). Litres de chaque voiture = kilomètres des 12 derniers mois × litres aux 100 km, par énergie. | Revenu, lieu, voitures, kilomètres et consommation sont observés dans le même ménage. Rien à relier. |
| 2. Tableau du recensement | Le fichier des logements (26,6 millions de lignes) est réduit à un tableau : résidences principales par département, statut d'occupation, nombre de voitures, taille du ménage, âge, maison ou appartement, combustible, surface. | Seul ce tableau sert ensuite. Un tableau publié plus grossier peut donc le remplacer (partie 2). |
| 3. Chauffage | Chaque ménage de l'étape 1 est partagé en plusieurs lignes (maison ou appartement × gaz, fioul ou autre × surface), avec les parts observées au recensement chez les ménages du même département, statut, nombre de voitures, taille et âge. | Pas de tirage, donc pas de graine ni de bruit, et les parts du recensement sont reproduites exactement. Groupe de moins de 100 logements : on élargit le groupe (135 ménages sur 13 825). |
| 4. Quantités de gaz et de fioul | Proportionnelles à la surface, puis un facteur par énergie pour retrouver le total national (Ceren, 2019). | Le recensement ne mesure aucune consommation : le total publié est la seule mesure. |
| 5. Revenu | Niveau de vie moyen du dixième (INSEE) × unités de consommation du ménage, calé sur le revenu moyen publié. | Le fichier public ne donne que le dixième. C'est la donnée la plus fragile, comme dans fr-deciles-2017. |
| 6. Contrôles et trace | Comparaison aux chiffres publiés non utilisés (partie 4), écriture de `recipe.json` (partie 5). | |

Résultat du prototype : 485 602 lignes (35 par ménage d'enquête), 4,2 Mo en parquet.

**Ce dont une taxe carbone sur le chauffage et les voitures a vraiment besoin** : poids, revenu, unités de consommation, litres d'essence, litres de gazole, m³ de gaz, litres de fioul. Tout le reste (département, statut, logement, voitures) sert à relier les sources et à grouper les résultats.

| Lien | Nature | D'où il vient |
| --- | --- | --- |
| Revenu ↔ voitures, kilomètres, énergie | **Observé** | Même ménage dans l'enquête mobilité |
| Voiture ↔ consommation | Observé pour 77 % des voitures, **estimé** pour 23 % | « Ne sait pas » remplacé par la moyenne des voitures de même énergie |
| Combustible ↔ logement, statut, département, voitures | **Observé** | Même logement au recensement |
| Revenu ↔ combustible | **Estimé** | Par les caractères communs aux deux sources. Hypothèse : à caractères égaux, le chauffage ne dépend plus du revenu |
| Revenu ↔ surface du logement | **Non observé** | Même hypothèse. C'est la faiblesse principale (partie 4) |
| Surface → consommation | **Supposé** | Proportionnel. Fourchette : de « pareil pour tous » à « proportionnel » |
| Montant du revenu | Dixième observé, montant **supposé** | Moyenne du dixième |

Trois surprises dans les fichiers, à connaître :

- La copie de l'enquête sur data.gouv.fr est déposée par un tiers (« Mobility ») et date de la version 2. Le SDES publie une **version 3** (décembre 2024) sur son site. Les tables ménages et véhicules sont identiques octet pour octet ; prendre celle du SDES.
- Le fichier public de l'enquête **ne dit pas si le logement est une maison ou un appartement**, et ne contient aucun chauffage. Il donne en revanche le département et le bailleur HLM.
- La consommation aux 100 km vaut 9999 (« ne sait pas ») pour 4 271 voitures sur 18 693.

## 2. Sans fichier détaillé

Le même code, avec d'autres entrées :

- étape 1 : au lieu des ménages de l'enquête, 40 ménages moyens (dixième × 0, 1, 2, 3 voitures ou plus) lus dans les tableaux que le SDES publie avec l'enquête : équipement, énergie et kilométrage par dixième ;
- étape 3 : les parts nationales de chauffage au lieu des parts par groupe.

Essai fait (`step1b_from_published_tables.py`) : 1 680 lignes, recette de 4,81 Md€ contre 4,76 avec les fichiers détaillés, mêmes moyennes par dixième à 3 % près pour les carburants. Deux limites : le partage essence-gazole est faux (9,9 milliards de litres d'essence au lieu de 7,2), parce que le kilométrage publié par dixième ne distingue pas l'énergie ; et les litres aux 100 km ne sont dans aucun tableau que j'ai ouvert. J'ai repris 6,70 et 6,34 du fichier détaillé : sans lui, c'est une hypothèse à afficher.

Une ligne de poids 300 000 vaut 300 000 ménages identiques : inutile de les écrire un par un. Ce chemin donne donc des types de ménages, pas la dispersion à l'intérieur d'un type.

## 3. Sources

| | Référence | Utilisé | Ouvert par moi |
| --- | --- | --- | --- |
| A | SDES, [Enquête mobilité des personnes 2018-2019](https://www.statistiques.developpement-durable.gouv.fr/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019), données individuelles, zip `/media/5052/download?inline`, fichiers du 13/12/2024, France métropolitaine. `tcm_men` : `pond_menC, decile_rev_uc, COEFFUC, NPERS, DEP_RES, STOC, PROPRI, AGEPR, DENSITECOM_RES`. `q_voitvul` : `pond_veh, energie_agrege, energie_fin, KVROUL, KVKM1ANV, KVCONS, age` | Étape 1 | Oui, avec le dictionnaire et le document d'accompagnement |
| B | Même page, « Équipement des ménages en véhicules » (xlsx, `/media/5038`), tableaux 1, 2 et 4.2 | Partie 2 ; contrôle des poids | Oui |
| C | INSEE, [Logements ordinaires en 2023, fichier détail](https://www.insee.fr/fr/statistiques/9070285), paru le 15/10/2026, `RP2023_logemt.parquet`, 547 Mo téléchargés. Colonnes `CATL, METRODOM, COMMUNE, STOCD, VOIT, INPER, AGEMEN8, TYPL, CMBL, SURF, IPONDL, CHFL, ACHL` | Étape 2 | Oui, avec `varmod_logemt_2023.csv` |
| D | SDES (source Ceren), [Consommation d'énergie par usage et parc de logements](https://www.statistiques.developpement-durable.gouv.fr/consommation-denergie-par-usage-et-parc-de-logements-par-energie-de-chauffage), publié le 17/07/2026, xlsx `/media/6410` | Totaux 2019 : gaz 132,7 TWh, fioul 49,7, GPL 8,9 (PCI, climat réel). Parc 2023 pour le contrôle | Oui |
| S1, S5 à S9, S12 | Voir `fr-deciles-2017/_sources.md` | Revenu, conversions, contrôles | **Non** : valeurs reprises du dépôt |

Licence : les mentions légales du SDES, que j'ai lues, placent ses données sous licence ouverte, avec mention de la source et de la date de mise à jour. **Je n'ai pas trouvé la page équivalente de l'INSEE** : à vérifier. À signaler aussi : le recensement 2023 décrit les logements de 2021 à 2025, l'enquête mobilité mai 2018 à avril 2019. Le fioul recule vite (2,99 millions de logements en 2019, 2,25 en 2023 selon D).

## 4. Contrôles, avec les chiffres obtenus

Taxe de 44,6 €/t, hors TVA. Aucun de ces chiffres publiés n'a servi à construire la population, sauf mention.

| | Publié | Obtenu | Écart | fr-deciles-2017 |
| --- | --- | --- | --- | --- |
| Carburants, Md€ (S9, 2019) | 3,13 | 2,88 | -8 % | 3,59 (+15 %) |
| Logement, Md€ (S9, 2019) | 2,1 | 1,88 | -10 % | 1,92 (-9 %) |
| Total, Md€ (S9) | 5,2 | 4,76 | -8 % | 5,51 (+6 %) |
| Moyenne par ménage, € (S12) | 176 | 163 | -7 % | 187 (+6 %) |
| Litres des ménages, milliards | 29,5 toutes voitures, 2017 (S4) | 25,4 | -14 % | 32,0 |

Le total du logement n'est **pas** un contrôle : il est calé sur D. Celui des carburants en est un vrai : il sort de l'enquête sans calage. Il manque les deux-roues (non comptés, environ 2 % des litres selon S4) et l'outre-mer.

| Dixième | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Publié S12, € | 96 | 123 | 138 | 152 | 168 | 192 | 195 | 206 | 241 | 250 |
| Obtenu, € | 102 | 123 | 143 | 157 | 165 | 172 | 188 | 188 | 197 | 193 |
| Écart | +6 % | 0 % | +3 % | +3 % | -2 % | -10 % | -4 % | -8 % | **-18 %** | **-23 %** |
| fr-deciles-2017 | +13 % | +12 % | +12 % | +18 % | +15 % | +3 % | +11 % | +2 % | -5 % | -2 % |
| Carburants : indice obtenu | 49 | 65 | 83 | 94 | 103 | 108 | 122 | 123 | 128 | 126 |
| Carburants : indice S1, 2017 | 56 | 68 | 78 | 91 | 106 | 108 | 120 | 116 | 132 | 124 |
| Gaz : indice obtenu | 98 | 100 | 96 | 100 | 97 | 97 | 98 | 100 | 105 | 108 |
| Gaz : indice S1, 2017 | 63 | 80 | 95 | 91 | 92 | 95 | 104 | 101 | 111 | 167 |

Ce que cela dit :

- **Carburants : bon.** Le profil par dixième suit l'enquête Budget de famille à 7 points près, sans avoir été construit avec elle.
- **Gaz : profil trop plat.** La méthode donne presque autant de gaz à chaque dixième. Cause probable : les ménages aisés ont des logements plus grands, et aucun fichier ouvert ne relie le revenu à la surface. Réserve : S1 mesure des factures, et un quart des logements au gaz ont un chauffage collectif (2,6 millions sur 10,5 au recensement), payé dans les charges ; S1 sous-estime donc sans doute le gaz des ménages modestes. La vérité est entre les deux.
- **Dixièmes 9 et 10 : échec.** Même en répartissant le chauffage comme S1, il reste -20 % et -13 %. L'écart vient donc aussi des carburants, où l'enquête de 2019 est d'accord avec S1 (2017) mais pas avec S12 (enquête de 2011). Je ne sais pas séparer l'effet de l'année de celui de la méthode.
- Fourchette des deux hypothèses de chauffage : dixième 1 de 102 à 113 €, dixième 10 de 188 à 193 €. Elle ne couvre pas l'écart avec S12.
- Tableau du recensement contre le parc du Ceren 2023 (autre source) : gaz -3 %, fioul et GPL +6 %, maisons -0,2 %, total 0,0 %. Surface moyenne -8 % : les milieux de tranche sous-estiment, surtout la dernière (« 120 m² ou plus », comptée 140).
- Poids de l'enquête : 46,2 % de ménages sans voiture au premier dixième et 11 224,5 km par voiture, exactement les chiffres publiés par le SDES (B).
- Ce que dix ménages moyens ne montrent pas : au premier dixième, 26 % des ménages ne paient rien, la médiane est à 81 € et un ménage sur dix paie plus de 239 €.

**Tolérance proposée** : ±10 % sur chaque total national, ±15 % sur chaque dixième. Raison : c'est l'ordre des écarts entre sources publiques elles-mêmes (S1 enregistre 20 % de carburant de moins que les ventes ; Ceren et bilan de l'énergie diffèrent de 7 % sur le gaz de 2017). Aujourd'hui : totaux dans la tolérance, 8 dixièmes sur 10. Ne pas élargir la tolérance pour faire passer les deux derniers : les afficher comme écart non expliqué.

## 5. La trace

Un fichier `recipe.json` par population, à côté de `data.parquet`, écrit par le script de construction et jamais à la main. Chaque calcul recopie dans son manifeste l'identifiant de la population, l'empreinte de `data.parquet`, celle de `recipe.json` et la liste des hypothèses (champs `data_hashes` et `assumptions`, qui existent). Le format des hypothèses est celui d'`investment.json`.

```json
{"population": "fr-menages-2019", "reference_year": 2019,
 "sources": [{"id": "A", "title": "SDES, Enquête mobilité des personnes 2018-2019, V3",
   "file": "https://www.statistiques.developpement-durable.gouv.fr/media/5052/download?inline",
   "sha256": "bf8bf76f…", "published": "2024-12-13", "downloaded": "2026-12-30", "licence": "Licence ouverte"}],
 "steps": [{"step": 1, "method": "litres = km x L/100 km", "seed": null,
   "counts": {"cars_read": 18693, "l100_filled": 4373, "km_filled": 178, "cars_energy_unknown": 258}},
  {"step": 3, "method": "split by census shares", "keys": ["department","tenure","cars","persons","age"],
   "min_census_rows": 100, "seed": null, "counts": {"5 keys": 13690, "4 keys": 103, "3 keys": 32}},
  {"step": 4, "method": "scale to total", "column": "energy_natural_gas", "total": "132.7 TWh (D)", "factor": 14.835}],
 "assumptions": [{"name": "heating_use", "label": "Gas and oil use proportional to surface",
   "value": "exponent 1", "range": "exponent 0 to 1", "assumption": "No public file measures it"}],
 "checks": [{"name": "motor fuel revenue", "obtained": 2.88, "published": 3.13, "source": "S9", "tolerance": 0.10, "passed": true}],
 "output": {"file": "data.parquet", "sha256": "…", "lines": 485602, "households": 29253104}}
```

`seed` reste dans le format : il vaut `null` tant qu'aucune étape ne tire au sort.

## 6. La table d'un utilisateur

CSV ou parquet, une ligne par ménage.

| Colonne | Unité | Règle |
| --- | --- | --- |
| `household_id` | | Obligatoire, sans doublon |
| `household_weight` | ménages | Obligatoire, supérieur à 0. Mettre 1 si chaque ligne est un ménage |
| `income` | €/an, revenu disponible avant la politique | Obligatoire |
| `consumption_units` | | Facultatif. S'il est là, les dixièmes sont ceux du niveau de vie (`income` divisé par ce nombre) |
| `energy_transport_fuel`, `energy_transport_diesel`, `energy_heating_fuel` | litres/an | Au moins une colonne d'énergie |
| `energy_natural_gas` | m³/an | |
| Autres colonnes | | Gardées. Celles qui ont au plus 50 valeurs peuvent servir à grouper |

Refusé, avec `what`, `why`, `fix` : colonne obligatoire absente ; case vide ou non numérique ; poids ou énergie négatifs ; identifiant en double (signe d'une table de personnes) ; aucune colonne d'énergie. Signalé sans refuser, à l'écran et dans le manifeste : une colonne d'énergie absente, comptée zéro ; un revenu médian sous 3 000 € (sans doute mensuel) ; plus de 20 000 litres par ménage (sans doute des kWh). Aucune conversion d'unité : une conversion automatique serait une valeur silencieuse.

Point à corriger dans l'outil : il classe aujourd'hui les ménages par `income`. Avec des ménages de tailles différentes, ce ne sont pas les dixièmes de niveau de vie des études publiées. D'où `consumption_units`.

## 7. Résultats complets ou groupés

Un seul choix au lancement : `keep` vaut `households` ou `groups`, avec `group_by`, au plus trois colonnes de la population (le dixième est toujours ajouté).

- Dans les deux cas, le calcul écrit `groups.parquet` : par année et par groupe, le nombre de ménages et les **sommes pondérées** (taxe, revenu, émissions par énergie), plus le nombre de ménages perdants. Des sommes, pas des moyennes : on peut regrouper davantage ensuite sans erreur.
- `panel.parquet` n'est écrit que pour `households`.
- Les effets par dixième et la recette se lisent dans `groups.parquet`. Ce qui exige chaque ménage (médiane dans un groupe, autre découpage) répond, sans `panel.parquet`, par une erreur qui dit de relancer en gardant les ménages.

À vérifier par celui qui code : les routes d'indicateurs lisent aujourd'hui `panel.parquet` et répondent 409 sans lui.

## 8. Achats de voitures et de chauffages : ce que la population doit porter

Pour simuler les achats ménage par ménage, il faut de chacun l'équipement de départ et son âge.

| Variable | Nature | Source |
| --- | --- | --- |
| Énergie de la voiture, âge, kilomètres annuels, année d'acquisition | **Observé** (âge absent pour 4 % des voitures) | A. Âge moyen 10,3 ans ; 16 % des voitures acquises dans l'année |
| Litres aux 100 km | Observé à 77 % | A |
| Nombre de voitures, revenu, statut d'occupation, bailleur HLM | **Observé** | A |
| Combustible, chauffage collectif ou individuel, maison ou appartement, surface, période de construction | Observé au recensement, **estimé** pour le ménage | C, par l'étape 3 |
| Pompe à chaleur ou électrique direct | **Estimé** : le recensement dit seulement « électricité » | Parts nationales par type de logement, D |
| Âge du chauffage | **Supposé** : aucune source ouverte | À afficher avec sa fourchette |
| Qui décide (un locataire, un chauffage collectif ne choisissent pas) | Règle à écrire à partir de variables observées | A et C |

Limite à trancher par celui qui code : 35 % des ménages ont plusieurs voitures. Le prototype garde celle qui roule le plus (`main_car_*`).

**Usage par `investment/`.** `logit.py` a déjà ce qu'il faut pour de vrais ménages : le choix entre plusieurs options (`shares`), les constantes calées sur des parts observées par équipement de départ (`calibrate`), le tirage reproductible (`draw`). Chaque ménage comparerait garder ou remplacer, avec un coût qui dépend de ses propres kilomètres et de sa surface. Cibles publiées possibles pour les constantes : le parc de voitures par énergie au 1er janvier, par niveau de vie (SDES, déjà cité dans `investment.json`) ; le parc de résidences principales par énergie de chauffage et type de logement, 2016 à 2024 (D). Réserve : ces deux sources donnent des stocks, donc des variations nettes. Les passages d'un équipement précis à un autre ne sont pas publiés dans ce que j'ai ouvert ; les déduire est une hypothèse. La sensibilité au coût, elle, ne vient que d'études.

**Ordre.** Le calcul d'aujourd'hui travaille par dixième, avec des parts tirées de statistiques sourcées : court, vérifié sur le parc électrique publié, mais tous les ménages d'un dixième réagissent pareil. La population détaillée ajoute qui peut choisir et qui y gagne (gros rouleur, propriétaire d'une maison au fioul). Garder ce calcul ; un test vérifie que la population, agrégée par dixième, redonne les entrées d'`investment.json` ; le choix ménage par ménage vient ensuite, une fois ce test vert.

## 9. Garder et supprimer

`src/reformlab/population/` : utilisé seulement par la route `data_fusion` et un exemple.

| | Jugement |
| --- | --- |
| `methods/uniform.py` | Supprimer. Tirer au hasard efface le lien entre revenu et chauffage : c'est la variante « parts nationales » du contrôle, la plus mauvaise. |
| `methods/conditional.py` | Remplacer. L'idée est la bonne (relier par les caractères communs), mais il apparie deux fichiers ligne à ligne par tirage. La répartition par tableau fait la même chose sans hasard, en 30 lignes. |
| `methods/ipf.py` | Supprimer. La méthode n'en a pas besoin : les poids de l'enquête sont déjà calés. À reprendre dans git le jour où il faudra une population régionale. |
| `pipeline.py`, `assumptions.py`, `validation.py` | Remplacer par l'écriture de `recipe.json` et par les contrôles de la partie 4. |
| `loaders/` | Garder le téléchargement avec empreinte (`http_download.py`). Les chargeurs par institution ne servent pas à la méthode. |
| Route et écran `data_fusion` | Disparaissent avec le reste. Réversible, mais c'est un écran visible : à noter dans HANDOVER. |

Cible : un module de 250 lignes environ (empreinte, répartir, caler, écrire la recette) et un script par population dans `examples/populations/`, comme pour fr-deciles-2017.

`data/populations/` : garder `fr-deciles-2017` (petite, rapide, test des chiffres publiés). Ajouter `fr-menages-2019`. Supprimer `fr-synthetic-2024` (formules inventées) et `french-household-example-2024` (pas de données) ; une quarantaine de fichiers de tests les citent, c'est le gros du travail.

## 10. Ordre de travail

| | Étape | Fini quand |
| --- | --- | --- |
| 1 | Format d'entrée et `consumption_units` | Un test sur le vrai serveur refuse chaque cas de la partie 6 avec son message, et classe par niveau de vie |
| 2 | Module et script de construction | `fr-menages-2019` se reconstruit d'une commande, à l'identique, et `recipe.json` porte les empreintes |
| 3 | Contrôles | Un test compare aux chiffres publiés avec les tolérances ; les dixièmes 9 et 10 sont affichés comme écart non expliqué, pas masqués |
| 4 | Recette dans le manifeste | Le manifeste d'un calcul donne les empreintes et les hypothèses de la population |
| 5 | Résultats groupés | Un calcul avec `groups` n'écrit pas `panel.parquet` et donne la même recette et les mêmes effets par dixième |
| 6 | Chemin sans fichier détaillé | La population de 1 680 lignes se construit avec le même module |
| 7 | Suppressions | Plus rien ne cite les deux populations de test ni l'ancien paquet |

Risques, du plus grand au plus petit :

1. **Le lien entre revenu et chauffage n'est vérifiable nulle part ménage par ménage**, et le contrôle par dixième échoue en haut de l'échelle. Piste non vérifiée : un tableau publié de surface par niveau de vie (enquête Logement de l'INSEE).
2. **Années mélangées** : mobilité 2018-2019, logements 2021-2025, totaux d'énergie 2019. Je n'ai pas ouvert de recensement plus ancien.
3. **485 602 lignes** : le moteur n'a été vu qu'avec 100 000. Repli : garder la surface moyenne au lieu des sept tranches, soit environ six lignes par ménage.
4. Le dixième de l'enquête repose sur un revenu déclaré, et les dixièmes 7 et 8 pèsent 13,9 % et 6,5 % des ménages au lieu de 10 %. Je n'ai pas trouvé l'explication.
5. L'étape 2 met 9 minutes en Python pur : la récrire avec un regroupement pyarrow.
6. Publier dans un dépôt public un fichier dérivé ligne à ligne de l'enquête : la licence lue le permet, mais l'historique git ne s'efface pas. Décision de Lucas.

## 11. Ce qui est décidé pour le code

Écrit avant de coder, pour que les trois parties (données, format, résultats) avancent en même temps. Il prime sur les parties 5 à 10 quand il diffère.

**Un dossier par population**, le même pour celles qui sont fournies, construites ou chargées par un utilisateur :

| Fichier | Contenu |
| --- | --- |
| `data.parquet` ou `data.csv` | Une ligne par ménage, colonnes de la partie 6 |
| `recipe.json` | Tout ce qu'il faut savoir d'elle : voir plus bas. Remplace `descriptor.json`, `schema.json`, `source.json` et les fichiers `.meta.json` et `.manifest.json` |
| `investment.json`, `sensitivity.json`, `_sources.md` | Facultatifs, inchangés |
| `persons.parquet` | **Réservé au lot 9** : une ligne par personne, avec `person_id`, `household_id`, `tax_household_id`, `family_id`. Le lot 6 ne le lit pas, et rien de ce qu'il écrit ne doit l'empêcher |

`recipe.json` : `id`, `title`, `description`, `years`, `sources` (`id`, `title`, `url`, `file`, `sha256`, `published`, `downloaded`, `licence`), `steps` (`method`, `description`, `seed`, `counts`), `assumptions` (`name`, `label`, `value`, `unit`, `range`, et `source` ou `assumption`), `checks` (`name`, `obtained`, `published`, `unit`, `source`, `tolerance`, `passed`, `explanation`), `warnings`, `output` (`file`, `sha256`, `rows`, `households`). Un fichier chargé par un utilisateur n'a que `id`, `title` (le nom du fichier), `warnings` et `output`.

**`src/reformlab/population/`**, réécrit : `table.py` (colonnes, unités, lecture, refus et avertissements), `library.py` (trouver, lister, ajouter, supprimer un dossier), `synthesis.py` (répartir, caler, écrire la recette), `download.py` (l'ancien `http_download.py`, avec empreinte et date).

**Colonnes.** `carbon_emissions` (tCO2/an) peut remplacer les colonnes d'énergie, comme aujourd'hui. Les colonnes de `table.py` sont la seule liste d'unités du projet. La vérification a lieu au chargement par l'écran et à chaque lecture d'un fichier par `load_population` ou par un calcul.

**Résultats.** Le tableau d'un calcul garde, en plus des montants, le poids, `consumption_units` et chaque colonne de la population qui a au plus 50 valeurs différentes : on peut donc grouper après coup. `keep` vaut `households` (par défaut) ou `groups` ; `group_by` nomme au plus trois colonnes. `groups.parquet` est écrit dans les deux cas, et l'écran lit les effets là. Une ligne par année, dixième et combinaison des colonnes ; le dixième 0 n'existe pas dans le fichier, il se calcule en sommant.

**Deux populations nouvelles**, avec le même code :

- `fr-types-2019` : 1 680 types de ménages, tirés de tableaux publiés (partie 2). Petite, faite d'agrégats : elle est dans le dépôt et dans l'image du serveur.
- `fr-households-2019` : 485 602 lignes, tirées de l'enquête mobilité et du recensement (partie 1). Un script la construit, elle n'est **pas** dans le dépôt : l'historique git ne s'efface pas, et la licence du fichier de l'INSEE n'est pas vérifiée. Lucas peut décider de la publier.

**Méthodes.** Partir d'une enquête ou de tableaux publiés, répartir selon des parts, caler sur un total. Le calage sur plusieurs totaux à la fois (IPF) reviendra pour une population régionale ; l'ancien est dans git.
