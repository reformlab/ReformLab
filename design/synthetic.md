# Fabriquer des ménages un par un à partir de tableaux publiés

Étude et prototype du lot 10 ter, 30 décembre 2026. Le code du produit qui en vient est `src/reformlab/population/pipeline/`, écrit ensuite. Détail, choix fixés avant les calculs et essais ratés : `journal.md`. Chiffres : mes calculs, sauf mention.

**En bref**
1. **Ça marche.** Des tableaux publiés seuls donnent 100 000 ménages entiers et cohérents en 1,3 s et 230 Mo. Leur taxe carbone par dixième est à -2 à +6 % de celle de la population bâtie sur l'enquête.
2. **La même description, avec d'autres tableaux, donne l'Espagne**, dont je connais la vérité par son enquête, sans une ligne de code de plus.
3. **Une France riche est possible dès aujourd'hui** : 300 000 ménages avec département, âge, famille, métier, occupation, logement, étiquette énergie, chauffage, voitures, carburant, revenu, dépenses et patrimoine. 47 s, 1,4 Go. Quinze taux de pauvreté jamais donnés sortent à 0,6 point près ; cinq autres comparaisons manquent encore quelque part (§ 6).
4. **Le vrai danger est le lien que l'on ne voit pas.** Supposer que deux caractéristiques sont indépendantes a donné un résultat faux dans 7 comparaisons sur 9. Presque à chaque fois, un tableau public existait : il suffisait de le donner.
5. **Quand il n'existe pas, un seul nombre suffit** : la force du lien, de -1 à 1. En Espagne, 0,4 reproduit le croisement revenu et chauffage au bruit près de l'enquête. Cette force donne la fourchette.
6. **Nos populations d'aujourd'hui supposent 0 entre revenu et chauffage.** Budget de famille dit autre chose : la taxe du 1er dixième serait plutôt de 75 à 102 €, celle du 10e de 197 à 234 €.
7. **Aucun paquet ne nous remplace.** La méthode tient en 500 lignes avec numpy et pyarrow, sans tirage au sort.

## 1. Ce qui se fait aujourd'hui, et ce que j'en retiens
« Ouvert » : lu. † : seulement le résumé ou la notice, donc à relire avant de citer plus loin.

| Méthode | Il lui faut | Mieux que la nôtre | Traçable et refait à l'identique | Ici |
|---|---|---|---|---|
| Ajustement proportionnel (IPF) ; revue de Chapuis et al. 2022 (ouvert) | des tableaux | c'est notre cœur | oui | **retenu** |
| À deux niveaux, ménage et personne : IPU (Ye 2009, décrit par Yaméogo), Konduri 2016† | une enquête et des tableaux | tient aussi des totaux de personnes | oui | non : nos totaux de personnes passent par `counted` (§ 3) |
| Reconstruction, une caractéristique après l'autre, sans enquête : de Mooij 2024 (ouvert, GenSynthPop), Ye 2017†, Lenormand 2013† | des tableaux | rien, c'est notre démarche | oui | **retenu** |
| Optimisation combinatoire : Voas 2000† | une enquête par zone | petites zones | avec une graine | non |
| Poids entiers : Lovelace 2013†, Smith 2017 (ouvert) | des poids | Smith : une suite régulière colle mieux aux parts qu'un tirage | oui | **retenu** : suite régulière |
| Calage, entropie : Deville et Särndal 1992†, 1993† | une enquête et des totaux | garde les liens de l'enquête | oui | **gardé** pour une enquête (`calibrate`) |
| Réseaux bayésiens, Gibbs, modèles hiérarchiques : Sun 2015†, Hu 2018†, Kukic 2024† | une enquête riche, une graine | liens complexes, personnes dans le ménage | en partie, difficile à expliquer | non : il faut les microdonnées |
| Copules : Jutras-Dubé 2024† | une enquête d'ailleurs, des marges d'ici | transporte les liens d'une région à l'autre | oui | **l'idée est reprise** : la force du lien (§ 5) |
| Autoencodeurs, GAN : Borysov 2019†, Garrido 2020†, Kim 2023† | beaucoup de microdonnées | cas rares jamais vus | non | non. Je n'ai pas de source vérifiée sur les modèles de diffusion |
| Appariement d'enquêtes : D'Orazio 2006 (ouvert), Prometheus (ouvert) | deux enquêtes | recopie des variables entières | oui, si l'ordre est fixe | **retenu**, sans tirage |

Yaméogo et al. 2021 (ouvert) comparent quatre méthodes sur Nantes : de 0,9 % d'erreur pour l'ajustement à 4,4 % pour le calage. Dans mes essais, le choix des tableaux compte bien plus que cela. La qualité s'y mesure par l'erreur absolue (TAE, SAE), le SRMSE ou un test Z (Chapuis, de Mooij, Voas 2001†). Je garde la moitié du SAE, qui se lit comme des « ménages à déplacer », et je juge d'abord sur des tableaux jamais donnés.

**Les modèles français et EUROMOD**

| Modèle | Ménages de départ | Comment on ajoute l'énergie ou la consommation |
|---|---|---|
| Prometheus, CGDD, 2025 (ouvert) | enquête logement 2013 | Donneurs de l'EMP 2019 tirés dans des groupes : 7 critères, 5 donneurs au moins, sinon le dernier critère tombe. 62 % des ménages gardent les 7 |
| TAXIPP 1.1, IPP, 2019 (ouvert) | déclarations de revenus et ERFS, accès réservé | Plus proche voisin. Pour comparer des groupes de revenus, « Budget de famille » donne de bonnes moyennes ; pour la dispersion dans un groupe, il faut un autre appariement |
| INES, Insee, Drees, Cnaf (page ouverte) | enquête ERFS, 40 000 ménages | calage sur marges pour changer d'année, imputation du reste |
| Saphir, DG Trésor ; Res-IRF, CIRED ; EUROMOD, JRC | non ouverts : accès refusé ou site indisponible | je n'affirme rien |

**Populations ouvertes de la France.** `eqasim` (documentation et code ouverts, GPL v2) fabrique les régions françaises pour les transports, avec le recensement, Filosofi et l'enquête de déplacements ; son revenu est tiré dans les déciles de la commune, ou ajusté par `bhepop2`. Une prépublication d'octobre 2026 (arXiv 2610.21784, ouverte) couvre la France, l'Espagne et l'Italie. **Je n'en ai trouvé aucune avec le chauffage, l'étiquette énergie, le carburant ou le patrimoine.** C'est la place de ReformLab.

**Trois choix viennent de cette lecture, ou s'y appuient** : la suite régulière au lieu de lignes à poids variables (Smith) ; la règle des 5 donneurs (Prometheus) ; les règles de cohérence placées **dans** l'ajustement, parce qu'elles réduisent aussi l'incertitude (D'Orazio).

**Les paquets Python** (fiches PyPI ouvertes ; pages GitHub inaccessibles depuis cette session)

| Paquet | Licence | Dernière version | Poids, dépendances | Verdict |
|---|---|---|---|---|
| ipfn | MIT | 1.4.4, déc. 2021 | 10 Ko ; pandas | l'ajustement seul, 30 lignes chez nous |
| populationsim | non dite sur PyPI | 0.10.0, nov. 2025 | 12 dépendances, exclut Python 3.13 | impossible, et demande une enquête |
| humanleague | MIT | 2.5.0, déc. 2026 | 408 Ko ; pandas | le plus proche, mais ni montants, ni règles, ni recette |
| bhepop2 | CeCILL-B | 2.0.2, oct. 2026 | 46 Ko ; scipy, scikit-learn, plotly | le revenu seulement |
| samplics ; balance ; sdv | MIT ; MIT ; BUSL-1.1 | sept. ; nov. ; déc. 2026 | 2,4 Mo ; 15 et 25 dépendances | sondages, repondération, apprentissage d'une enquête |
| synthpop (Python) ; synthpop, StatMatch (R) | BSD ; GPL | 2018 ; sept. 2026, janv. 2025 | - ; R | à l'abandon ; bons, mais en R |

**Conseil : garder notre code.** humanleague ferait gagner une trentaine de lignes et ajouterait pandas.

## 2. Ce que l'on donne, ce que l'on reçoit
On donne un dossier : une description et des tableaux CSV. On reçoit `data.parquet`, une ligne par ménage, et `recipe.json`. Trois départs, un seul format :
- **des tableaux seulement** : `start: {households: 29253104, rows: 100000}`, soit 100 000 ménages identiques que les étapes remplissent ;
- **une enquête ou un recensement** : `start: {file: homes.parquet, weight: weight, rows: 300000, sorted_by: [department, tenure]}` ;
- **les deux** : l'enquête d'abord, puis des tableaux, ou une enquête comme réserve de donneurs (`match`).

`fr-types-2019` écrite ainsi. C'est la population A du prototype : elle ajoute les personnes et l'occupation à celle d'aujourd'hui.

```yaml
id: fr-types-2019
start: {households: 29253104, rows: 100000}
steps:
- {add: persons, tables: [persons.csv]}
- {amount: consumption_units, means: [units_by_persons.csv]}
- {add: tenure, tables: [persons_tenure.csv]}
- {add: living, tables: [living_all.csv, living_size.csv, living_tenure.csv], counted: people, shape: logistic}
- {rank: income_decile, of: living, into: 10}
- {amount: income, multiply: [living, consumption_units]}
- {add: cars, tables: [persons_cars.csv, tenure_cars.csv, tenth_cars.csv]}
- {add: dwelling, tables: [persons_dwelling.csv, cars_dwelling.csv, tenure_dwelling.csv]}
- {add: surface_band, tables: [persons_surface_band.csv, tenure_surface_band.csv, dwelling_surface_band.csv]}
- {add: heating, tables: [surface_band_heating.csv, tenure_heating.csv, dwelling_heating.csv, heating_2019.csv],
   link: {to: living, strength: 0.2, range: [0, 0.4], order: [wood or other, district, electricity, oil, gas]}}
- {add: km_per_car, when: {cars: {min: 1}}, tables: [km_all.csv, tenth_km.csv]}
- {add: car_fuel, when: {cars: {min: 1}}, otherwise: none, tables: [km_fuel.csv, tenth_fuel.csv]}
- {amount: energy_transport_fuel, when: {car_fuel: petrol}, multiply: [km_per_car, cars], by: 0.067}
- {amount: energy_natural_gas, when: {heating: gas}, multiply: [surface], total: 12802438707.6}
rules:
- {name: "no car, no motor fuel", when: {cars: 0}, must: {energy_transport_fuel: 0, energy_transport_diesel: 0}}
- {name: "energy costs less than half of the income", must: {energy_share: {max: 0.5}}, tolerated: 0.5, why: "…"}
sources: [...]   # comme dans les recettes d'aujourd'hui : adresse, date, licence, SHA-256, tableaux qui en viennent
```

Coupé ici : nombre exact de personnes, classes, surface moyenne, gazole, fioul, noms en deux langues. La description complète, avec 0,2, est `data/populations/fr-types-2019/inputs/description.yaml`. L'Espagne, avec les mêmes mots, d'autres tableaux et un autre ordre :

```yaml
id: es-tables-2019
start: {households: 18742156, rows: 40000}
steps:
- {add: community, tables: [community.csv]}
- {add: persons, tables: [persons.csv]}
- {add: tenure, tables: [community_tenure.csv, persons_tenure.csv]}
- {add: living, tables: [living_all.csv, living_persons.csv, living_tenure.csv], counted: people, shape: logistic}
- {add: heating, tables: [community_heating.csv, dwelling_heating.csv]}
- {add: motor_spending, when: {motor: [petrol, diesel, both]}, tables: [motor_all.csv, motor_tenth.csv], shape: logistic}
```

**Un tableau** a une ligne par cas, avec les noms de colonnes de l'outil. Trois sortes : `tenure,cars,count` (ou `share`) ; `tenure,from,to,share` pour des tranches ou des déciles ; `heating,mean` pour des moyennes.

## 3. La méthode, étape par étape
| Mot | Ce qu'il fait | Ce qu'il suppose | Ce qui peut être faux, et comment on le voit |
|---|---|---|---|
| `start` | N ménages identiques, ou N lignes prises à intervalle régulier dans un fichier trié | le fichier représente la population | nombre de lignes : 25 000 ou 400 000 donnent la même taxe à 1 € près |
| `add` | cherche les parts les plus proches de la répartition commune qui respectent **tous** les tableaux, puis place les ménages avec une suite régulière | ce qu'aucun tableau ne montre ne compte pas | tableaux qui se contredisent : le dernier est tenu, l'écart des autres est écrit |
| `add` sur des tranches | la même chose sur des déciles, puis une place dans la tranche. Entre deux déciles, une courbe log-logistique | la forme entre les déciles et au-delà | la queue du haut : patrimoine moyen des moins de 30 ans, +49 % |
| `link` | fait monter ou descendre une caractéristique avec une autre, d'une force de -1 à 1 | un lien qui va toujours dans le même sens | la fourchette du § 5 |
| `match` | copie les colonnes d'un ménage d'enquête semblable ; un critère tombe s'il reste moins de 5 donneurs | à critères égaux, les ménages se valent | part appariée avec tous les critères : 92 % dans B |
| `amount` | montant proportionnel, ramené à un total national ou à des moyennes de groupes | la même intensité pour tous : gaz par m² | dispersion trop faible : en Espagne, -20 à -30 % en bas |

Tous les ménages ont le même poids : c'est « au ménage près ». La suite est celle du nombre d'or, sur les lignes triées par toutes les autres caractéristiques. Il n'y a **ni tirage ni graine**, et deux constructions donnent le même fichier, octet pour octet. 100 000 lignes suffisent pour la France, 300 000 avec les départements.

`counted` dit qui compte dans un tableau : les déciles de Filosofi comptent des personnes, ceux des enquêtes des ménages. `rank`, `band` et `mix` font des dixièmes, des classes et des sommes.

**Dans `synthesis.py`**, je garde la recette, les sources, les hypothèses, `calibrate` et `scale_to_total` (lot 9). Je remplace `split_by_shares`, qui coupe les lignes en poids inégaux et ne tient qu'un tableau à la fois, et le revenu égal pour tout un dixième. Je retire `even_tenths` : le rang fait les dixièmes.

## 4. La cohérence, ménage par ménage
Une règle s'écrit `when` (qui), `must` (ce qui doit être vrai), et rien d'autre. Elle sert **deux fois** : **avant**, comme case interdite de l'ajustement, donc le ménage impossible n'est jamais créé et les tableaux restent tenus ; **après**, sur chaque ligne. Une ligne fausse arrête la construction : « 35 786 lignes sur 300 000 : propriétaire avec moins de 30 000 € de patrimoine, par exemple les lignes 3, 7 et 11 ». Rien n'est corrigé en silence. Un cas rare mais réel, comme un revenu presque nul une année, s'écrit avec `tolerated` et `why`, et la recette le montre.

L'exemple est vrai. Les tableaux de patrimoine donnent l'âge et le revenu, pas l'occupation : 11,9 % des ménages étaient propriétaires et sans patrimoine. La règle a trouvé ce que les tableaux ne disaient pas ; placée avant, elle l'a réglé.

À la fin, les trois populations tiennent leurs règles (9 pour A, 11 pour B, 4 pour l'Espagne) : aucune ligne fausse, et 0,1 % au plus de cas rares déclarés. Les règles vraies partout (pas de voiture, pas de carburant ; unités de consommation entre 1 et le nombre de personnes) seront dans le code, les autres dans la description.

## 5. Les liens : vus, estimés ou supposés
La recette donne un tableau de toutes les paires : **vu** (avec la source), **estimé** (avec la force et ce qui l'a fixée) ou **supposé** (avec la fourchette). Paires vues : 18 sur 36 dans A, 18 sur 21 dans B, 6 sur 15 dans C.

**Mesuré en Espagne**, où l'enquête donne la vérité. Part du gaz par dixième, sans lien : 32 à 34 % partout ; en vérité, de 16 à 50 %. « Ménages à déplacer » : combien de ménages sur 100 sont dans la mauvaise case.

| Force du lien entre revenu et chauffage | 0 | 0,2 | 0,3 | **0,4** | 0,5 | 0,6 | 1 | deux moitiés de l'enquête |
|---|---|---|---|---|---|---|---|---|
| Ménages à déplacer, % | 13,3 | 8,0 | 5,5 | **4,0** | 6,0 | 8,6 | 14,2 | 4,2 |

**Pour la France**, aucun fichier ouvert ne donne le revenu et le chauffage d'un même ménage. Trois niveaux de réponse, taxe carbone à 44,6 €/t, en € par ménage :

| | 1er dixième | 10e dixième |
|---|---|---|
| Aujourd'hui, force 0 | 102 | 197 |
| **Fourchette proposée, 0 à 0,4** | **75 à 102** | **197 à 234** |
| Extrêmes possibles, -1 à 1 | 51 à 171 | 124 à 307 |
| Étude de l'OFCE, sur une enquête de 2011 | 96 | 250 |

**0,2 est retenu pour la France**, avec la fourchette de 0 à 0,4. Le gaz consommé va alors de 0,71 à 1,38 fois la moyenne du 1er au 10e dixième ; « Budget de famille 2017 » donne 0,66 à 1,53, sans voir le gaz payé dans les charges. À 0, il va de 0,97 à 1,03.

**Ces deux forces ont été choisies en regardant un tableau, qui ne vérifie donc plus le résultat.** En Espagne, 0,4 et sa fourchette de 0,3 à 0,5 viennent du croisement de l'enquête entre revenu et chauffage. En France, 0,2 a été choisi avec « Budget de famille 2017 » sous les yeux. Chaque recette le dit. Ce que l'Espagne prouve encore : un seul nombre suffit à décrire ce lien, et le chauffage par occupation, jamais regardé pour choisir, s'améliore avec lui (5,6 % puis 3,6 % de ménages mal placés).

**Deux avertissements.** Les deux extrêmes encadrent la pente entre pauvres et riches, pas chaque dixième : en Espagne la vérité n'y est que 7 fois sur 10. Et une force entre voitures et revenu se mesure, elle : 0,3 en France, réglée sur le tableau de l'enquête de mobilité.

**Jusqu'au résultat final.** Aucun mécanisme nouveau : la population est construite aux deux bouts de la fourchette, et l'écart de chaque dixième va dans `sensitivity.json`, que l'écran montre déjà.

## 6. La qualité : ce que le prototype a donné
Chaque comparaison et sa tolérance étaient écrites avant le calcul, et aucun réglage n'a servi à en passer une. B et C ont eu une seconde version, avec plus de tableaux : les deux résultats sont là.

| A, tableaux seuls, contre la population de l'enquête | Écart | Tolérance |
|---|---|---|
| Taxe par dixième : 102 à 204 €, contre 103 à 197 ; total 4,87 Md€ contre 4,76 | -1,9 à +6,1 % ; +2 % | 10 % |
| Taxe du 9e ménage sur 10, dans chaque dixième | +4 à +10 % | 20 % |
| Revenu moyen, sans calage : 37 296 € contre 37 670 publiés | -1,0 % | 5 % |
| Personnes x occupation x logement | 1,2 % à déplacer (28,9 avec les totaux seuls) | 5 % |
| Logement x chauffage x surface x voitures | 8,4 % (40,7) | 15 % |
| **Surface x voitures** | **6,6 %** (20,0) | 5 %, manquée |
| Ménages dont la taxe dépasse 1 % du revenu : 13,8 % contre 11,7 | 2,1 points | 3 points |

Onze sur douze. Dimension par dimension, il faut déplacer 0 à 6 % des ménages ; les plus loin sont personnes x dixième (5,6 %) et surface x voitures (5,7 %). **Attention** : les voitures par dixième viennent de la même enquête des deux côtés. Ce tableau mesure ce que l'on perd à n'avoir que des tableaux, pas la vérité. L'Espagne la mesure.

**C, Espagne, contre l'enquête.** Sans tableau reliant revenu et chauffage, la taxe des trois premiers dixièmes est trop haute de 27, 15 et 11 %, les autres à 6 % près. Avec ce tableau et la dépense de carburant par taille de ménage : +11 % pour le premier, puis -1 à +8 %. Le bruit de l'enquête va jusqu'à 14 %.

**B, France riche.** Première version, avec peu de tableaux : sept comparaisons sur neuf manquées. Le premier dixième avait 46 % de voitures en trop, les logements F et G étaient chez les riches, les ouvriers avaient trois fois leur patrimoine. J'ai alors **donné** ces tableaux, et mis de côté six autres :

| Tableau jamais donné | Résultat | Tolérance |
|---|---|---|
| Pauvreté par famille, âge et occupation, 15 taux | tous à 0,6 point près ; ensemble 14,5 % contre 14,5 | 2 points |
| Part du carburant par type de ménage | -3 à +10 % ; « autres ménages » -43 % | 10 % |
| Taxe par dixième, contre l'enquête | -3,1 à +2,7 % ; **10e : +13 %** | 10 % |
| Passoires énergétiques par département | 81 % à moins de 3 points ; Hautes-Alpes 11 % au lieu de 30 : le froid et l'altitude manquent | 90 % |
| Patrimoine moyen par âge | -4 à +5 % ; moins de 30 ans +49 % | 15 % |
| **Dépenses par métier** | cadres -24 %, ouvriers +22 % : aucun tableau donné ne relie métier et revenu | 10 % |

**Un seul des six est entièrement dans sa tolérance** ; les cinq autres la manquent dans une case au moins. A et B passent dans l'outil sans avertissement, et son moteur donne la même taxe.

**Comment la recette le dira.** Trois listes : tableaux donnés (« retrouvés à 0,6 % près, sauf l'époque de construction, 3 % »), tableaux gardés de côté (« 1 sur 6 dans la tolérance, et voici où les autres manquent »), liens. Tolérances par défaut : 1 % à déplacer pour un tableau donné, 5 % pour un croisement de côté, 10 % pour un montant par groupe. Une tolérance manquée demande une explication, comme aujourd'hui.

## 7. Ce que l'on peut construire maintenant pour la France
Par ordre de valeur pour l'effort. « Fait » : dans B.

| Dimension | Fichier public, année | État | Questions ouvertes |
|---|---|---|---|
| Personnes, âge, famille, occupation, logement, surface, époque, chauffage, voitures, métier, département | Insee, recensement 2020, individus | fait, tout est vu ensemble | qui est touché, et où |
| Niveau de vie | Insee, Filosofi 2019, 96 départements, par âge, taille, occupation, famille | fait | aides sous condition de revenu |
| Étiquette énergie | SDES et ONRE, 1er janvier 2024 | fait, 7 tableaux | rénovation, interdiction de louer. 500 000 ménages des deux premiers quintiles possèdent un logement F ou G au gaz ou au fioul : ordre de grandeur |
| Kilomètres, litres, âge et énergie de la voiture principale | SDES, enquête de mobilité 2019 | fait, 11 500 donneurs | malus, leasing, zones à faibles émissions |
| Dépenses totales ; patrimoine brut | Insee, Budget de famille 2017 ; patrimoine début 2021 | fait | effort, capacité à investir, reste à charge |
| **Revenu par métier**, puis **climat et altitude** | tableaux à trouver, non ouverts | les deux premiers manques | dépenses par métier ; passoires de montagne |
| Trajet et lieu de travail, garage, diplôme, contrat | recensement 2020, colonnes déjà là | à recopier | télétravail, vélo, borne de recharge |
| Dépenses par poste, 327 postes | Budget de famille 2017, mêmes tableaux | petite étape par poste | TVA, alimentation |
| Loyers | carte des loyers 2018 (ministère, ANIL) et parc social (SDES), ouverts au lot 10 | un tableau par département | aides au logement (lot 15) |
| Salaires, retraites, prestations | OpenFisca, depuis les revenus de `fr-foyers-2019` | plus long : deux unités | impôt et taxe carbone ensemble |

## 8. Des chaînes qui continuent de marcher
- **Les tableaux sont dans le dépôt**, avec leur source. Une population se refait donc sans réseau, même si l'Insee déplace une page.
- **Les gros fichiers restent en cache** (`~/.reformlab`), avec leur SHA-256 : c'est déjà le travail de `download.py`.
- **Une source qui change arrête la construction** : « le SDES a remplacé ce fichier ; comparez, puis changez l'empreinte dans la description ». Jamais d'acceptation seule.
- **Un contrôle chaque semaine.** Il n'existe pas : aucun travail programmé dans `.github/workflows`, et les tests `network` ne tournent qu'à la main. À écrire : `sources.yml`, 35 lignes, `schedule` et bouton. Il télécharge chaque source, compare l'empreinte et les colonnes, refait les populations, et nomme ce qui a cassé. Je crois que GitHub suspend ces travaux après 60 jours sans activité : à vérifier.
- **Mesuré** : A, 1,3 s et 230 Mo ; 400 000 lignes, 5 s et 570 Mo ; B, 47 s et 1,4 Go, plus 14 s et 1,7 Go pour lire une fois le recensement. Loin des 5 Go.

## 9. L'écran et l'API
**Fait.** L'écran, l'API et l'assistant modifient le même objet : la description de ce document et ses tableaux. Rien n'est donc une impasse : ce que l'écran écrit se télécharge, se relit en ligne de commande, et revient à l'écran.

**API** : `POST /api/populations/build` reçoit la description et les CSV, ou un ZIP. Réponse : la population avec sa recette, chaque ligne de ses tableaux à côté de ce que donnent les ménages, ou un refus avec `what`, `why`, `fix`. `keep=false` essaie sans rien garder. Quatre autres routes donnent l'exemple, relisent des fichiers, les rendent en ZIP, et rendent ceux d'une population faite ici. L'assistant a `describe_population` et `make_population`, sur les mêmes fonctions.

**Le serveur est public.** `server/making.py` lance donc la ligne de commande dans un autre processus, sans aucun réglage du serveur, dans un dossier à lui, effacé ensuite : 100 fichiers et 5 Mo au plus, 100 000 lignes, 25 secondes, 2 Go, une population à la fois. Un tableau ne se lit que dans ce dossier. Mesuré : 10 000 lignes, 0,5 s, et 0,8 s avec la fourchette ; 100 000 lignes, 1,1 s et 3,7 s.

**La fourchette** : une fourchette écrite avec deux nombres, `[600, 800]`, refait la population à chaque bout (`ranges.py`). Une fourchette en mots n'est que montrée.

**Écran**, « Fabriquer une population » : un exemple en un clic, ses propres tableaux, ou un fichier.
1. Les tableaux se collent comme ils sont publiés. La page propose ce que contient chaque colonne, et dit en une phrase ce que le tableau donne : « Donne : surface, selon type de logement ». L'ordre des étapes se calcule.
2. Combien de ménages : le total du premier tableau qui les compte, avec sa source.
3. Les énergies : la moyenne de chaque groupe, un total à répartir, ou tant pour chaque voiture.
4. Une ligne par lien que rien ne montre : aucun, un peu, beaucoup, ou l'inverse. 0,2 [0 ; 0,4] et 0,5 [0,3 ; 0,7] sont **nos valeurs de départ, sans source** : l'écran l'écrit comme hypothèse, et chacune se change.
5. En haut, une phrase : « 38 des 38 chiffres des tableaux sont redonnés à 2 points près », puis chaque tableau ligne par ligne. Un tableau gardé de côté (`check`) ne fait pas les ménages : il les vérifie.

**Ce que l'écran ne montre pas, et garde** : partir d'une enquête, `match`, `mix`, `rules`, `counted`, `partial`, `separately_by`, `mean_at_top`, `highest`, `threshold_by`. Il le dit, et nomme ceux qu'un fichier contient. Les commentaires du YAML, eux, sont perdus dès que l'écran change quelque chose.

## 10. Le changement de code
Lignes estimées avant de l'écrire, avec les textes en deux langues.

| Fichier | + | - |
|---|---|---|
| `population/pipeline.py` : les 9 mots, les règles, les liens, la phrase de chaque étape en deux langues | 600 | |
| `population/synthesis.py` : `split_by_shares`, `even_tenths` | | 75 |
| `examples/populations/readers.py` : un lecteur par fichier public, qui écrit les CSV | 250 | |
| `fr_types_2019.py` (800) : restent les comparaisons et les variantes | | 500 |
| `fr_households_2019.py` (475) : reste la lecture des donneurs | | 280 |
| deux descriptions YAML et leurs tableaux ; l'Espagne en jeu de test | 350 | |
| route, modèles, onglet de l'écran ; `sources.yml` et son test | 335 | |
| tests : `test_pipeline.py`, moins ceux des fonctions retirées | 300 | 90 |

**Ce qui disparaît des cinq scripts** : ménages par voitures, répartition par le recensement, mise à l'échelle des dixièmes, revenu moyen par dixième, phrases d'étapes. `fr_deciles_2017.py` ne change pas : dix ménages moyens, notre comparaison la plus simple. `fr_foyers_2019.py` et `census_2020_tax_households.py` non plus : foyers fiscaux, calage du lot 9. Les convertir n'est utile que si cela retire des lignes.

Aucune dépendance nouvelle : PyYAML est déjà là.

**Ordre**
1. `pipeline.py`, avec l'Espagne comme test : vérité connue, petite, un autre pays.
2. `fr-types-2019` par une description, à la place du script. La force 0,2 et sa fourchette arrivent ici : les résultats publiés changent, la page de comparaison aussi.
3. `fr-households-2019` sur le recensement, avec étiquette, dépenses et patrimoine. Le fichier du recensement écrit par le lot 10 sert de départ.
4. Le contrôle de chaque semaine.
5. La route, puis l'écran : fait, voir le § 9.
6. Revenu par métier, climat.

**Fini quand**
- la France et l'Espagne se font avec le même code et deux descriptions ;
- un test sans imitation reconstruit l'Espagne et retrouve ses tableaux à 1 % près, et la taxe par dixième dans les écarts du § 6 ;
- une ligne incohérente arrête la construction, avec un exemple ;
- la recette donne chaque paire vue, estimée ou supposée, et le résultat final a sa fourchette ;
- deux constructions sur deux machines donnent le même SHA-256 ;
- le contrôle programmé, lancé avec une empreinte fausse, nomme la bonne source ;
- une personne qui n'a pas lu ce document fait une population d'une région avec cinq tableaux.

## 11. Les limites, une fois pour toutes
- **Des ordres de grandeur** : environ 5 % sur la taxe moyenne d'un dixième ; plus de 20 % sur l'écart entre ménages d'un même dixième pauvre.
- Années mêlées, de 2017 (dépenses) à 2024 (étiquettes), ramenées à 2019 par les totaux d'énergie seulement.
- Un ménage pris seul n'est pas stable : un tableau à peine changé déplace la moitié des étiquettes d'une ligne à l'autre, sans changer les totaux. On compare des politiques sur une même population, pas deux populations ligne à ligne.
- La force de 0,4 vient d'un seul pays et d'une seule paire. La France seule dira si 0,2 est bon.
- L'identité octet pour octet est prouvée sur cette machine seulement.

## 12. Références
Ouvertes : Chapuis et al. 2022, 10.18564/jasss.4762 ; Yaméogo et al. 2021, 10.18564/jasss.4482 ; Smith et al. 2017, 10.18564/jasss.3550 ; de Mooij et al. 2024, 10.1007/s10458-024-09680-7 ; D'Orazio et al. 2006, istat.it/en/files/2014/04/jos-2006-221.pdf ; CGDD, document de travail 70, mars 2025 (Prometheus) ; IPP, guide TAXIPP, novembre 2019, ipp.eu ; INES, insee.fr/fr/information/2021951 ; arXiv 2610.21784.

† DOI vérifiés par Crossref, article non ouvert : Voas 2000, 10.1002/1099-1220(200009/10)6:5<349::aid-ijpg196>3.0.co;2-5 ; Ye 2017, 10.18564/jasss.3533 ; Konduri 2016, 10.3141/2563-08 ; Voas 2001, 10.1080/13615930120086078 ; Lenormand 2013, 10.18564/jasss.2319 ; Lovelace 2013, 10.1016/j.compenvurbsys.2013.03.004 ; Deville 1992, 10.1080/01621459.1992.10475217, et 1993, 10.1080/01621459.1993.10476369 ; Sun 2015, 10.1016/j.trc.2015.10.010 ; Hu 2018, 10.1214/16-ba1047 ; Kukic 2024, 10.1016/j.trc.2024.104770 ; Jutras-Dubé 2024, 10.1016/j.trc.2024.104830 ; Borysov 2019, 10.1016/j.trc.2019.07.006 ; Garrido 2020, 10.1016/j.trc.2020.102787 ; Kim 2023, 10.1016/j.trc.2023.104053 ; Hörl 2021, 10.1016/j.trc.2021.103291 (eqasim).

Données, adresses et empreintes : `journal.md`, § 1.1. Licence Ouverte 2.0 pour l'Insee et le SDES selon les notes du dépôt ; licence de l'INE espagnol non lue. Ye 2009 : cité par Yaméogo, non ouvert.
