# Journal : ménages synthétiques

Écrit au fil du travail, le 30 décembre 2026. La partie 1 est fixée **avant** tout résultat. La partie 2 suit l'ordre des calculs, erreurs comprises.

## 1. Fixé avant le premier calcul

### 1.1 Sources des tableaux

« Ouvert » : fichier lu par un programme. Licence des fichiers Insee et SDES : Licence Ouverte 2.0 selon les notes du dépôt (`french_figures.py`), non relue ici.

| Id | Source, année | Adresse | Ouvert |
|---|---|---|---|
| R20 | Insee, recensement 2020, individus localisés au canton-ou-ville, 19,7 M lignes | static.data.gouv.fr `…/20231023-122841/fd-indcvi-2020.parquet` (adresse entière dans `lot10wt/.../census_2020_tax_households.py`) | oui, déjà sur le disque |
| FI19 | Insee, Filosofi 2019, déciles de niveau de vie par caractéristique, métropole et départements | insee.fr/fr/statistiques/6036907 selon `lot9` (page non rouverte ici) | oui |
| B | SDES, EMP 2019, équipement en véhicules, feuilles 1, 2, 4.1, 4.2, 4.3 | statistiques.developpement-durable.gouv.fr/media/5038/download?inline, SHA-256 `1ab2d787…` identique à celui du dépôt | oui |
| D | SDES et Ceren, consommation par usage et parc de logements | …/media/6410/download?inline, `ac766d1f…` identique à celui du dépôt | oui |
| DPE24 | SDES et ONRE, parc de logements par étiquette au 1/1/2024 | …/media/7941/download?inline | oui |
| BDF17 | Insee, Budget de famille 2017, métropole, TM101 à TM107 | insee.fr/fr/statistiques/4648319 | oui |
| HVP21 | Insee, patrimoine début 2021 : fiche 2.6 (RPM2024-F26.xlsx) et Insee Focus 287 | insee.fr/fr/statistiques/7941421 ; /6689022 | oui |
| EPF19 | INE (Espagne), Encuesta de Presupuestos Familiares 2019, 20 817 ménages | ine.es/ftp/microdatos/epf2006/datos_2019.zip | oui, déjà sur le disque |
| REF | `fr-households-2019`, 485 602 lignes, bâtie sur l'enquête EMP par le script du dépôt | `scratchpad/hh2019b` | oui |

### 1.2 Choix de méthode

1. **Un ménage = une ligne**, toutes les lignes ont le même poids. Le nombre de lignes est un réglage.
2. **Départ** : soit N ménages identiques, soit N lignes d'un fichier, prises à intervalle régulier dans le fichier trié. Aucun tirage.
3. **Ajouter une caractéristique** : on ajuste ses parts à tous les tableaux donnés (ajustement proportionnel itératif), à partir d'une répartition commune ou d'un a priori, avec des zéros là où une règle interdit le cas. Puis les parts deviennent des ménages entiers par une suite régulière (nombre d'or), sur les lignes triées par toutes les autres caractéristiques : pas de graine.
4. **Ajouter un montant** : même ajustement sur des tranches (déciles publiés, classes de kilomètres), puis place régulière dans la tranche.
5. **Appariement** : donneurs rangés par strate ; la clé la moins importante tombe quand il reste moins de 5 donneurs (règle de Prometheus) ; donneurs pris à intervalle régulier selon leur poids.
6. **Lien jamais observé** : indépendant par défaut. Les deux extrêmes se construisent en attribuant la caractéristique dans l'ordre de l'autre variable (bornes de Fréchet).
7. **Règles** : vérifiées sur chaque ligne à la fin. Une seule ligne fausse arrête la construction, sauf part tolérée écrite avec sa raison.
8. Rien n'est réglé pour atteindre un chiffre. Si une tolérance est manquée, le résultat reste écrit.

### 1.3 Mesure des écarts

« **Ménages à déplacer** » : la moitié de la somme des écarts absolus entre deux répartitions, en % des ménages. 5 % veut dire que 5 ménages sur 100 sont dans la mauvaise case. C'est la moitié du SAE des articles.

### 1.4 Population A : France, tableaux seuls. 100 000 lignes

Donnés, à deux dimensions au plus :
- R20 (tableaux que je compte) : personnes ; personnes x occupation ; personnes x unités de consommation (moyenne) ; personnes x voitures ; occupation x voitures ; occupation x type de logement ; personnes x type de logement ; voitures x type de logement ; type x surface ; personnes x surface ; occupation x surface ; type x chauffage ; occupation x chauffage ; surface x chauffage.
- FI19 : déciles de niveau de vie de tous, par taille, par occupation. Les déciles comptent des personnes (Insee, Sources et méthodes Filosofi, § 10.3, lu par le lot 10).
- B : dixième x voitures ; dixième x classe de kilomètres ; dixième x carburant ; classe de kilomètres x carburant.
- D : gaz, fioul et GPL de 2019 ; logements par énergie de 2019 (une marge, qui corrige celle de 2020).

Mis de côté, avec tolérance :

| Id | Tableau non donné | Référence | Tolérance |
|---|---|---|---|
| A1 | chauffage x voitures | R20 | 5 % à déplacer |
| A2 | surface x voitures | R20 | 5 % |
| A3 | chauffage x personnes | R20 | 5 % |
| A4 | personnes x occupation x type | R20 | 5 % |
| A5 | type x chauffage x surface x voitures (celui de `fr-types-2019`) | R20 | 15 % |
| A6 | personnes x occupation x surface | R20 | 10 % |
| A7 | quintile x occupation | DPE24, revenus | 5 % |
| A8 | revenu disponible moyen, sans calage : 37 670 € | Insee, S6 du dépôt (2018) | 5 % |
| A9 | taxe carbone à 44,6 €/t, moyenne de chaque dixième | REF | 10 % |
| A10 | même taxe, ménage du 90e centile sur médiane, par dixième | REF | 20 % |
| A11 | même taxe, moyenne par chauffage x voitures, cases de plus de 2 % des ménages | REF | 15 % |
| A12 | part des ménages dont la taxe dépasse 1 % du revenu | REF | 3 points |

R20 et D n'ont pas la même année de chauffage : pour A1, A3 et A5, je compare à une version de A sans la marge de 2019.

### 1.5 Population B : France riche. 300 000 lignes

Départ : 300 000 logements du R20, donc leurs croisements sont observés. Ajouts, dans l'ordre :
1. niveau de vie, département par département : déciles FI19 de tous, par âge, par taille, par occupation ;
2. étiquette DPE : six tableaux DPE24 (type, surface, époque, énergie, occupation x type, région) ;
3. voitures : kilomètres et litres d'un ménage de l'EMP 2019 (donneurs : ceux de REF). Clés dans l'ordre : nombre de voitures, dixième, âge, personnes, Île-de-France ou non ;
4. gaz et fioul : surface x total D ;
5. dépenses : moyennes BDF17 par dixième (TM106) et par type de ménage (TM105) ;
6. patrimoine brut : quantiles HVP21 par âge et par quart de revenu.

Mis de côté :

| Id | Tableau non donné | Tolérance |
|---|---|---|
| B1 | part de F et G par quintile (DPE24, revenus) | 2 points par quintile |
| B2 | étiquette x quintile x occupation (DPE24, revenus) | 5 % à déplacer |
| B3 | D1, médiane et D9 de niveau de vie par **type** de ménage, métropole (FI19) | 5 % pour la médiane, 10 % pour D1 et D9 |
| B4 | médiane par type dans chaque département | 90 % des cases à moins de 5 % |
| B5 | voitures par ménage dans chaque dixième (B, feuille 1) : dit si l'indépendance entre voitures et revenu tient | 5 % |
| B6 | dépense totale moyenne par occupation (TM107) et par âge (TM102) | 5 % |
| B7 | patrimoine brut médian par catégorie sociale (F26, tableau 1) | 20 % |
| B8 | taxe carbone par dixième, contre REF | 10 % |
| B9 | revenu disponible moyen sans calage | 5 % |

B5 est mis de côté pour juger l'hypothèse. Le tableau est public : il a vocation à être donné ensuite. Je ferai donc B une seconde fois avec lui, annoncée ici, et je donnerai les deux résultats.

### 1.6 Population C : Espagne, 40 000 lignes, tableaux seuls, vérité connue

EPF19 donne tout sur le même ménage : revenu, logement, chauffage, carburants. J'en tire des tableaux à deux dimensions, je construis avec les **mêmes fonctions**, et je compare à l'enquête entière. C'est la seule mesure propre de ce que perdent les tableaux.

Donnés : communauté autonome ; communauté x taille de commune ; personnes ; communauté x occupation ; personnes x occupation ; déciles de revenu par unité de consommation, par personnes et par occupation ; type de logement par taille de commune et par occupation ; surface par type ; chauffage par type et par communauté ; carburant (aucun, essence, gazole, les deux) par dixième, par personnes, par taille de commune ; déciles de dépense de carburant par dixième ; dépense moyenne de gaz et fioul par énergie de chauffage.

Mis de côté : C1 chauffage x dixième (5 %) ; C2 occupation x chauffage x personnes (10 %) ; C3 dépense de carburant par personnes, moyenne (10 %) ; C4 taxe carbone par dixième (10 %) ; C5 90e centile sur médiane de la taxe (20 %) ; C6 la vérité de C4 est dans la fourchette « lien le plus fort, lien le plus faible » entre revenu et chauffage pour 10 dixièmes sur 10.

L'enquête a peu de lignes (20 817) : je mesure aussi son propre bruit, par deux moitiés, pour ne pas reprocher à la méthode ce qui vient de l'échantillon.

### 1.7 Autres mesures
Bruit du nombre de lignes : A à 25 000, 100 000 et 400 000. Reconstruction : deux fois, même SHA-256. Temps et mémoire de chaque étape.

### 1.8 Deux précisions, écrites avant le premier calcul
- **Entre deux déciles**, le logarithme du niveau de vie suit la courbe logistique (log p/(1-p)), prolongée aux deux bouts avec la pente du dernier décile. Formule fermée, sans bibliothèque, et une queue de Pareto en haut. Le lot 9 prenait la courbe normale, dont la queue est plus fine.
- **Tableaux qui se contredisent** : le dernier de la liste est tenu exactement, l'écart des autres est écrit.

## 2. Résultats, dans l'ordre

### 2.1 Population A (France, tableaux seuls)
Première construction : 1,5 s, 245 Mo, 21 étapes, toutes les règles tenues. Deux constructions : fichiers identiques octet pour octet.

Erreurs trouvées et corrigées avant de lire les résultats :
- l'ordre des énergies de chauffage était alphabétique dans les bornes : la description donne maintenant l'ordre (`link.order`) ;
- les nombres entiers lus dans un CSV devenaient des décimaux (`1.0`) : la comparaison ne trouvait aucune case ;
- un code de région « 01 » devenait le nombre 1.

Mis de côté : A1 3,9 % ; **A2 6,6 %, hors tolérance** (5) ; A3 2,1 ; A4 1,2 ; A5 8,4 ; A6 2,0 ; A7 3,0 (la population de l'enquête : 2,5) ; A8 -1,0 % ; A9 de -2,0 à +6,1 % ; A10 de +4 à +10 % ; A11 de -4 à +10 % ; A12 13,9 contre 11,7 (2,2 points). 11 sur 12.

A2 : 2,6 points viennent de ce que deux sources se contredisent. L'EMP compte plus de ménages à 3 voitures que le recensement, et le tableau de l'EMP est tenu en dernier. Le reste vient du lien surface x voitures, supposé.

Bornes, chauffage plus ou moins carboné rangé par niveau de vie : 1er dixième 51 à 171 €, 10e 124 à 307 €. Très large. Nombre de lignes : 25 000, 100 000 et 400 000 donnent la même taxe à 0,7 € près.

### 2.2 Population C (Espagne, vérité connue)
0,7 s. **C1 13,5 %, hors tolérance** (5 ; deux moitiés de l'enquête : 4,2). C2 6,4 %, dedans. **C3 hors tolérance** : +36 % pour une personne, -25 % pour cinq. **C4 hors tolérance** pour les dixièmes 1 à 3 : +27, +15, +11 % ; les autres de -6 à +6 %. **C5 hors tolérance** pour les dixièmes 1 à 3 (-21 à -35 %) et 6 (-20). **C6 : 7 dixièmes sur 10.**

Ce que cela apprend :
- L'indépendance entre revenu et chauffage est fausse en Espagne : la part sans chauffage baisse avec le revenu.
- **Les deux populations extrêmes bornent la pente entre pauvres et riches, pas chaque dixième.** Au milieu de l'échelle elles se croisent, et la vérité peut être en dehors. Mon critère C6 était donc mal posé.
- Un montant donné par dixième seulement est faux par taille de ménage.

### 2.3 Ajouté après ces résultats (annoncé avant de lancer)
1. C une seconde fois avec les deux tableaux qui manquaient : chauffage x dixième, et déciles de dépense de carburant par personnes. C1 et C3 ne sont plus des tests ; C2, C4 et C5 le restent. But : mesurer ce que rapporte un tableau.
2. France : dépense de gaz et de fioul par dixième dans Budget de famille 2017 (TM106), comparée à A et REF. C'est le seul croisement public du revenu et de l'énergie du logement. But : savoir si l'indépendance est fausse aussi en France.

### 2.4 Résultats de 2.3
- **C avec deux tableaux de plus** : dixièmes de +10,5 à -0,6 % (le premier dépasse de peu 10 %), les neuf autres dedans. C2 4,9 %. C5 toujours hors tolérance pour les dixièmes 1 à 3 et presque pour le 6 : la dépense de gaz est la même pour tous les ménages chauffés au gaz, il manque sa dispersion.
- **France** : en indices (moyenne 1), la dépense de gaz va de 0,66 à 1,53 entre le 1er et le 10e dixième dans BDF17, de 0,94 à 1,05 dans A, de 0,99 à 1,08 dans REF. **L'indépendance est donc fausse en France aussi, et `fr-types-2019` et `fr-households-2019` ont le même défaut.** Avec le profil de BDF17 et les mêmes totaux nationaux, la taxe du 1er dixième baisse de 102 à 93 €, celle du 10e monte de 197 à 212 € (étude OFCE, enquête de 2011 : 96 et 250). Réserve : BDF17 ne voit pas le gaz payé dans les charges d'un immeuble.

### 2.5 Force d'un lien, décidé avant de la programmer
Les extrêmes sont trop larges pour servir de fourchette. Le lien devient un nombre de -1 à 1 : 0 = indépendant, 1 = le plus fort possible. Dans chaque groupe, les ménages sont rangés par `force x rang + (1 - force) x suite régulière`. Usages : (a) un tableau publié règle la force (voitures x dixième dans B) ; (b) la force mesurée là où la vérité est connue (Espagne) donne une fourchette plausible là où elle ne l'est pas.

### 2.6 Population B, première construction
73 s, 1,3 Go. Dix règles tenues sur onze. **Une cassée : 11,9 % des ménages sont propriétaires avec un patrimoine sous 30 000 €.** Les tableaux de patrimoine donnent l'âge et le revenu, pas l'occupation : la règle a trouvé une incohérence que les tableaux ne montrent pas. Correction de la méthode, pas des lignes : une règle qui borne un montant sert maintenant **avant**, comme case interdite de l'ajustement, comme pour les caractéristiques. Les tableaux restent tenus.
Autre défaut : le calage des dépenses refaisait la recherche des groupes à chaque tour (34 s). Corrigé, sans effet sur le résultat attendu.

### 2.7 B jugée sur les tableaux mis de côté (rien de donné après coup)
| Id | Résultat | Verdict |
|---|---|---|
| B1 | F et G par quintile : publié 14,7 ; 14,2 ; 13,4 ; 12,7 ; 12,6. Obtenu 12,4 ; 13,5 ; 14,3 ; 14,5 ; 15,6. **La pente est à l'envers** | hors, quintiles 1 et 5 |
| B2 | 4,8 % à déplacer | dedans |
| B3 | médianes à 4 % près, sauf **familles monoparentales +18 %** | hors |
| B4 | 71 % des 534 cases à moins de 5 % (90 voulus) | hors |
| B5 | voitures du 1er dixième +46 %, du 2e +20 %, du 9e -11 % : **l'indépendance entre voitures et revenu est fausse** | hors |
| B6 | propriétaires +4,7 %, locataires -6,5 % ; par âge de -10 à +24 % | hors |
| B7 | médiane des ouvriers +226 %, des employés +245 %, des agriculteurs -65 % | hors |
| B8 | 1er dixième +18,5 %, 2e +10,5 %, les autres de -4,5 à +7,5 % | hors, à cause de B5 |
| B9 | -0,5 % | dedans |

Leçon : **un lien supposé est souvent faux, et presque toujours un tableau public existe pour le donner.** Sept fois sur neuf, l'hypothèse d'indépendance aurait donné un résultat faux sans prévenir.

### 2.8 B, seconde version : tous les tableaux publics donnés (écrit avant de lancer)
Ajouts : niveau de vie par type de ménage dans chaque département (FI19) ; étiquette par quintile et occupation (DPE24) ; patrimoine par catégorie sociale (HVP21, sans les retraités, dont l'ancien métier manque au recensement) ; dépenses par quintile et occupation (TM107) et par âge (TM102) ; force du lien entre voitures et niveau de vie, réglée sur la feuille 1 de l'EMP, au dixième près, parmi 0 ; 0,1 ; … ; 0,6.
B1 à B7 ne sont plus des tests. Nouveaux tableaux mis de côté :

| Id | Tableau jamais donné | Tolérance |
|---|---|---|
| N1 | part de F et G par département (DPE24, 96 valeurs ; seule la région est donnée) | 90 % des départements à moins de 3 points |
| N2 | taux de pauvreté à 60 % par type, âge et occupation (FI19) | 2 points |
| N3 | carburant par type de ménage, contre voitures x kilomètres de l'EMP (B, feuilles 1 et 4.2), en indices | 10 % |
| N4 | taxe carbone par dixième, contre REF | 10 % |
| N5 | dépense moyenne par catégorie sociale (TM103) | 10 % |
| N6 | patrimoine brut moyen par âge (seuls les quantiles sont donnés) | 15 % |

### 2.9 Force du lien voitures - niveau de vie
Écart avec la feuille 1 de l'EMP (voitures x dixième), ménages à déplacer : force 0 : 5,91 % ; 0,1 : 5,52 ; 0,2 : 5,34 ; **0,3 : 5,15** ; 0,4 : 5,17 ; 0,5 : 6,21 ; 0,6 : 8,42. Retenu : 0,3, le plus petit, comme annoncé. Le minimum est plat entre 0,2 et 0,4.

### 2.10 B2 jugée sur N1 à N6
Construction : 140 s (dont 128 pour le niveau de vie, 96 ajustements), 1,35 Go, règles tenues (10 lignes citées comme rares, 0,1 % au plus). Tableaux donnés : 0 à 0,6 % à déplacer, sauf l'étiquette par période de construction, 3,0 %.
| Id | Résultat | Verdict |
|---|---|---|
| N1 | 82 % des 96 départements à moins de 3 points (90 voulus), 90 % à moins de 5, écart moyen 2,1 points, corrélation 0,81. Les pires : Hautes-Alpes, Alpes-de-Haute-Provence, Lozère, Creuse, Ariège : le froid et l'altitude manquent | hors |
| N2 | 15 taux de pauvreté sur 15 à moins de 0,7 point ; ensemble 14,5 contre 14,5 % | dedans |
| N3 | part du carburant par type : +8, +10, -3, 0 % ; « autres ménages » (3 % des ménages) -43 % | dedans sauf « autres » |
| N4 | -3,1 à +2,7 % pour les dixièmes 1 à 9 ; **+13,2 % pour le 10e** | hors pour le 10e |
| N5 | dépenses par catégorie : de -23,5 % (cadres) à +22,5 % (agriculteurs) : le revenu n'est pas lié au métier, aucun tableau donné ne le dit | hors |
| N6 | patrimoine moyen par âge : -4 à +5 %, sauf **moins de 30 ans +49 %** (la queue ouverte au-dessus du 9e décile) | hors pour un âge |

### 2.11 Force du lien en Espagne, pour en faire une fourchette en France (écrit avant de lancer)
Population C, sans aucun tableau de plus, forces de 0 à 1 par pas de 0,1 entre chauffage et niveau de vie. Mesure : ménages à déplacer sur chauffage x dixième (vérité de l'enquête). La force la plus proche de la vérité sert de borne haute plausible en France, 0 de borne basse. Une seule valeur, un seul pays : c'est un ordre de grandeur, pas une mesure.

### 2.12 Résultat : une force de 0,4 reproduit l'Espagne au bruit près
Ménages à déplacer sur chauffage x dixième : force 0 : 13,3 % ; 0,1 : 10,6 ; 0,2 : 8,0 ; 0,3 : 5,5 ; **0,4 : 4,0** ; 0,5 : 6,0 ; 0,6 : 8,6 ; 1 : 14,2. Les deux moitiés de l'enquête diffèrent de 4,2 %. Un seul nombre suffit donc à dire un lien croissant.
France (A), fourchette de 0 à 0,4 : taxe du 1er dixième de 75 à 102 €, du 10e de 197 à 234 €, contre 51 à 171 et 124 à 307 € avec les deux extrêmes. À 0,2 la dépense de gaz va de 0,70 à 1,38 fois la moyenne ; Budget de famille 2017 donne 0,66 à 1,53. La valeur française est donc vraisemblablement entre 0,2 et 0,4, et **0 (ce que font les scripts d'aujourd'hui) est au bord de la fourchette**.

### 2.13 Arrêt de l'ajustement, et tout refait
Le niveau de vie de B2 atteignait 2 000 tours : l'arrêt demandait que les parts bougent de moins de 1e-7. Passé à 1e-5 : 47 s au lieu de 140 pour B2, taxe par dixième à 0,2 € près, tableaux tenus à 0,03 % près. Toutes les populations et tous les jugements ont été refaits avec ce réglage (`src/all.sh`, 3 min 8) ; ce sont les chiffres de `synthetic.md`. B2 construite deux fois : fichiers identiques.
**Découvert à cette occasion** : ce petit changement déplace la moitié des étiquettes et les trois quarts des donneurs d'une ligne à l'autre, alors que les totaux ne bougent pas. Un ménage pris seul n'est donc pas stable d'une version de la population à la suivante. Sans conséquence pour comparer deux politiques sur une même population ; à dire à qui comparerait deux populations ligne à ligne.

### 2.14 Dans l'outil
`read_table` et le moteur du dépôt lisent A et B2 sans avertissement et rendent la même taxe que mes calculs, 102,4 à 197,3 € et 100,3 à 218,7 € par ménage, en 1 et 3 s (`src/in_tool.py`). C, dont l'énergie est en euros, est refusée avec la bonne raison.

### 2.15 Liens
`links()` suit maintenant les classes et les dixièmes jusqu'à la colonne dont ils viennent. Croisements vus dans une source : A 18 sur 36, B2 18 sur 21, C 6 sur 15.

### 2.16 Pages de la fin
Ouvertes : guide TAXIPP 1.1 de l'IPP (2019, PDF), page INES de l'Insee, D'Orazio et al. 2006 (PDF Istat), CRAN synthpop et StatMatch, arXiv 2610.21784. **Non ouvertes** : pages GitHub (refus du relais de cette session), document Saphir de la DG Trésor (403), pages du JRC sur EUROMOD (service indisponible), HAL (contrôle anti-robot), site du CIRED (certificat refusé). Rien n'a été contourné.
- Dictionnaire du recensement relu : ACHLR 6 = 2006 à 2017, 7 = depuis 2018, comme supposé ; le fichier donne aussi le mode de transport domicile-travail (TRANS), le lieu de travail (ILT), le garage (GARL), le diplôme, l'activité et le contrat.

### 2.17 Références relues
Tous les DOI cités ont été relus sur Crossref avec leur titre. Trois étaient attachés à la mauvaise méthode et ont été déplacés : Ye 2017 et Lenormand 2013 parlent de fabrication sans enquête, Voas 2001 de mesures de qualité. L'optimisation combinatoire est Voas et Williamson 2000.
