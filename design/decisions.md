# Un seul cadre pour les décisions des ménages

Étude du 30 décembre 2026, avec un prototype. Son journal est dans `decisions/journal.md` ; son code est retiré, lisible avec `git show f39ca73:design/decisions/proto/<fichier>`. Aucun code du produit n'est écrit. Prix, aides et lois sont datés : à relire avant de coder.

**En dix lignes**

1. Une décision est une liste d'options. Pour chaque ménage et chaque option, l'outil calcule **une probabilité, avant et après la politique**. C'est le premier résultat, et l'effet final en découle.
2. Six questions suffisent à décrire les deux choix actuels, le chauffage à quatre options, l'isolation du toit et des panneaux solaires. Une politique change une réponse, donc les probabilités.
3. Une décision nouvelle est un fichier, ou quelques lignes à l'écran. Les panneaux solaires ont été ajoutés **sans une ligne de modèle**.
4. Un seul mot, « seulement si », couvre toutes les conditions : sur le ménage, sur une autre option, sur un achat passé.
5. Modèle par défaut : le logit pour chaque ménage. Une variante au choix : des options « qui se ressemblent » (logit emboîté). Rien d'autre.
6. **Le choix du modèle compte moins que deux nombres** : la sensibilité au coût (effet de la taxe multiplié par 0,4 à 1,9) et la part des ménages qui connaissent l'aide (effet de l'aide divisé par 2).
7. Les deux choix actuels redonnent les chiffres d'aujourd'hui, à 1e-15 près.
8. Une part observée ne sépare pas les freins des préférences. Un frein n'est isolé que s'il a **sa propre donnée**. Le reste s'affiche en euros, comme « non expliqué ».
9. Sur trois contrôles, **deux échouent** : prix et aides n'expliquent que 15 % de l'essor des pompes à chaleur de 2019 à 2023, et le modèle ne retrouve pas l'ordre des revenus (échantillon petit). L'outil sert à comparer avec et sans politique, pas à prévoir un niveau.
10. À ouvrir dans l'ordre : chauffage des maisons à quatre options, voiture selon le logement, isolation du toit et des murs.

## 1. Le cadre en une page

La valeur d'une option, pour un ménage : `V = constante + s × (prix − aide connue + frein en euros + facture d'une année × nombre d'années qui comptent)`. Sa probabilité est `exp(V) / somme des exp(V)` sur les options permises. La constante est lue sur les parts observées une année de base, puis ne bouge plus.

| Question | Ce qu'elle devient | Politique qui la change |
|---|---|---|
| **Qui** peut choisir ? | Une condition sur les colonnes du ménage (`who`) | Aide réservée, interdiction |
| **Quand** ? | Une part des ménages chaque année (`rate`), ou tous les ans avec une option « ne rien faire » | Obligation à la vente, prime à la casse |
| **Entre quoi** ? | La liste des options, avec leurs conditions (`only_if`) | Interdiction : une option disparaît |
| **Combien** ? | Prix, aide, énergie avant et après | Taxe carbone, aide à l'achat, malus, MaPrimeRénov' |
| **Qu'est-ce qui l'arrête** ? | Un frein : il retire une option, ajoute un coût, ou touche une part des ménages | Prêt, information, versement automatique |
| **Que préfère-t-il** ? | La constante de chaque option, et `s`, le poids du coût | Rien. Une politique ne change pas les goûts |

| Politique | Comment elle agit | Ce qu'il faut dire |
|---|---|---|
| Taxe carbone | Prix de l'énergie, donc facture de chaque option | Le revenu rendu n'agit pas sur le choix |
| Chèque énergie | Presque rien : c'est un revenu. Compté comme aide aux travaux s'il est dépensé ainsi | Pas de source trouvée sur cette part : 0 par défaut |
| Aide à l'achat, malus | Prix de l'option, moins l'aide ou plus le malus | Aide de l'État aux voitures finie le 1er juillet 2025 |
| Aide à la rénovation | Aide selon le revenu et la taille, plafond en part du prix | Seule la part des ménages qui la connaît la compte |
| Prêt à taux zéro | Lève le frein du crédit, et vaut 254 € par 1 000 € empruntés (15 ans, taux de marché 3,9 %) | À 19 % de taux personnel, il vaudrait 675 € : ne pas compter le crédit deux fois |
| Interdiction, obligation | Option retirée, ou `who` et `rate` changés | Les constantes ne disent rien d'une situation jamais vue |
| Information, versement automatique | La part « ne connaît pas l'aide » baisse | Les constantes ne bougent pas : aujourd'hui change |

**N'entre pas dans le cadre**, parce qu'il n'y a pas de liste d'options avec une part observée : rouler moins et baisser le chauffage (une élasticité, dans `carbon_tax/sensitivity.py`), l'emploi (un autre modèle, sur les salaires), le recours aux prestations (un taux publié par prestation, dans `tax_benefit`), déménager (rien d'ouvert ici).

**Probabilités ou tirage ?**
- **Par défaut : les probabilités.** Chaque ménage est réparti entre ses situations possibles (toit fait ou non, gaz ou pompe). Le résultat est exact, sans bruit, sans graine. Gagnants et perdants se comptent aussi : chaque situation a son poids. Trois ans, deux décisions : 8 situations au plus par ménage, 3 secondes pour 55 020 lignes.
- **Tirage : seulement pour donner un ménage par ligne** à un autre outil, ou un parcours. La graine est notée dans le manifeste, et le même hasard sert avec et sans la politique : un ménage ne change que si la politique le fait changer. Jamais sur une petite table (`fr-types-2019`, 1 680 types).

**Plusieurs décisions, et des conditions** (sans lien entre elles : deux décisions, rien à écrire)

| Cas | Ce qu'on écrit | Ce que c'est |
|---|---|---|
| Une pompe seulement si le toit est isolé | `"only_if": {"roof": ["done"]}` | Une règle : l'option manque aux autres |
| Si on rénove, quels travaux ? | `"only_if": {"choice": "Rénover"}` | Un logit emboîté |
| Dépend de l'achat de l'an dernier | la même règle, sur une colonne qu'une autre décision remplit (`sets`) | Une suite dans le temps |
| L'un ou l'autre | deux lignes de la même liste | Options exclusives |
| Les deux ensemble | `"together": ["Isoler le toit", "Pompe à chaleur"]` | Prix ajoutés, énergies enchaînées |

L'ordre de la liste compte : une décision voit la même année ce que les précédentes ont fait, et l'année suivante le reste. L'écran l'affiche comme « d'abord, ensuite ».

**Une économie n'est jamais comptée deux fois**, car l'énergie est toujours calculée à partir de ce que le logement brûle maintenant. Essai, MWh de gaz évités par an pour 1 000 maisons : toit seul 197,7 ; chauffage seul 816,3 ; somme 1 014,0 ; ensemble **1 003,2**.

## 2. Un logit suffit-il ?

| Modèle | Change la réponse à quelle question | Données | Ce qu'il ne sait pas faire |
|---|---|---|---|
| Part fixe | Aucune : pas de réaction | Une part | Répondre à une politique |
| Moins cher | Borne haute | Prix | Aujourd'hui serait à 67 % de pompes au lieu de 19 |
| **Logit par ménage** (défaut) | Qui réagit | Prix, facture, parts | Report proportionnel : une option prend aux autres selon leur part |
| **Emboîté** (au choix) | D'où viennent les clients d'une option aidée | Un nombre de plus, la proximité | Le lire sur une part observée : c'est une hypothèse, de 0,5 à 1 |
| Goûts différents (mixte, classes) | La même, en plus souple | Choix répétés ou plusieurs marchés | S'estimer avec une part par option |

**Le report proportionnel** (IIA) est la limite connue du logit [Train, ch. 3 et 4]. Il disparaît en partie ici : ménages, aides et freins diffèrent, et la moyenne n'a plus cette propriété. Les freins font des classes définies par des données au lieu de classes estimées. Un modèle mixte peut approcher tout modèle de choix [Train, ch. 6], mais rien d'ouvert en France ne permet d'en lire les paramètres pour chaque décision. Pratique publiée : logit à effets individuels sur un panel français de 23 879 ménages [Nauleau 2014], logit emboîté pour le bonus-malus [D'Haultfœuille et al. 2011], logit mixte pour les voitures en Europe [Grigolon et al. 2018, annexe] et pour le chauffage dans plusieurs pays [Schleich et al. 2020].

**Mesuré** sur les 4,77 millions de maisons au gaz qui remplacent leur système (81 708 lignes). Aujourd'hui : gaz 73,2 %, pompe 18,7, bois 6,2, électrique 1,9. Points de part, après une taxe qui passe de 44,6 à 100 €/t (**T**, environ 209 € par an) et 3 000 € de plus pour la pompe (**S**) :

| | T : gaz | S : gaz | S : pompe |
|---|---|---|---|
| Quatre options, logit | **−3,28** | **−4,29** | **+4,77** |
| Deux options (gaz ou autre) | −3,33 | impossible | impossible |
| Emboîté 0,5, même sensibilité | −3,29 | −4,44 | +6,31 |
| Emboîté 0,5, même réaction de la pompe à S | −2,48 | −3,29 | +4,77 |
| Sensibilité −0,04 / −0,18 (au lieu de −0,0964) | −1,34 / −6,27 | −1,70 / −8,48 | +1,89 / +9,38 |
| Moins cher | −20,6 | −25,1 | +31,1 |

**Recommandation.** Le logit par ménage, une variante « ces options se ressemblent », et « personne ne change » comme point de comparaison. « Moins cher » reste une borne écrite dans la fourchette, pas un modèle à choisir.

## 3. Freins et préférences

Aujourd'hui, une infinité de couples (frein, constante) donnent la même part observée. La recherche dit la même chose du taux d'actualisation « implicite » : il mélange préférences, erreurs et freins extérieurs [Schleich et al. 2016]. **Règle : un frein sort de la constante seulement s'il a sa propre donnée.** Deux gestes à ne pas confondre :

- **Changer une hypothèse sur aujourd'hui** (« 54 % ne connaissent pas l'aide ») : les constantes sont relues. Aujourd'hui ne bouge pas, la réaction change.
- **Une politique lève le frein** : les constantes restent. Aujourd'hui change.

Ce qui permet de vérifier un frein : comparer des ménages qui l'ont et d'autres non (locataires et propriétaires, maison et appartement), ou une réforme qui ne change que lui. Ouvrir l'éco-prêt à de nouveaux logements a fait +22 % de rénovations les deux premières années, puis plus rien de significatif [Eryzhenskiy et al. 2025].

**À l'écran**, la constante se lit en euros : « Une fois comptés le prix, l'aide et la facture, les ménages font comme si la pompe à chaleur coûtait 14 900 € de plus que le gaz. Ce montant mélange habitude, chantier et freins non mesurés. »

| Frein | Comment il entre | Donnée ouverte | Fourchette | Effet mesuré |
|---|---|---|---|---|
| **Bailleur** : qui choisit ne paie pas la facture | Facture comptée 0 | 25,8 % de locataires privés, 14,5 % sociaux ; 42 % des logements au gaz ou fioul, logés gratuitement compris [RP 2023] | 0 à 100 % des loués | T : −2,89 au lieu de −3,28 |
| **Aide inconnue** | Aide comptée 0 pour cette part | 54 % de ceux qui ont fait des travaux ne connaissent pas MaPrimeRénov' ; 19,3 % des non-demandeurs disent ne pas savoir [Trelo 2023, fig. 42 et 44] | 19 à 54 % | S sur la pompe : +4,05 à +2,51 au lieu de +4,77 |
| **Crédit** | Option retirée si la mensualité dépasse une part du revenu | Raison « argent » : 47,9 % des propriétaires sous 18 000 €, 22,8 % au-dessus de 38 000 [Tremi 2020] ; limite de 10 % [Res-IRF 4] | 5 à 10 % du revenu | Aucun à 10 % ; S +5,19 à 5 % |
| **Copropriété** | Option retirée au ménage seul | Chaudière collective : 44,7 % des appartements au gaz [RP 2023] | 0 à 100 % : aucune source sur le vote | Non essayé |
| **Place de recharge** | Voiture électrique retirée à cette part | Sans place réservée : 17,2 % en maison, 37,3 % en appartement [RP 2023] | 0 à 100 % d'entre eux | Pas encore dans le modèle ; recoupement en section 4 |
| **Démarches** | Coût ajouté | « Trop complexe » : 6,9 % [Tremi 2020]. En euros, **pas de source** | Hypothèse, 0 à 2 000 € | Non essayé |

| Préférence | Valeur | Fourchette, source |
|---|---|---|
| Poids du coût, chauffage | −0,0964 pour 1 000 € | −0,04 [Achtnicht 2010, Allemagne] à −0,18 [Schleich et al. 2020, Pologne] ; valeur de Res-IRF 4. Une étude britannique est plus haut, −0,4 pour 1 000 £ [ICF pour DESNZ 2024] |
| Poids du coût, voiture | Par dixième, −0,015 à −0,081 | IPP, juin 2026, tableau A4.1 ; auteurs prudents sur le premier dixième |
| Taux d'actualisation | 19 % (dixièmes 1-2) à 3,2 % (9-10) | Res-IRF 4. À 3,2 % pour tous, T passe de −3,28 à −4,26. Il contient déjà une part du crédit |
| Goût pour le système présent | La constante | Lue sur les parts, jamais saisie |

## 4. Décisions à ouvrir, dans l'ordre

| | Qui, quand | Options, coûts | Freins | Calé sur | À vérifier sur | État |
|---|---|---|---|---|---|---|
| **1. Chauffage des maisons** | Gaz puis fioul ; 4,07 % par an | Même énergie, pompe, bois, électrique : 4 792, 14 992, 5 988, 2 242 € [Trelo 2023, fig. 7] | Bailleur, aide, crédit | Transitions 2022-2023 [Trelo, fig. 3] | Tremi 2020, par statut et revenu (fait, ci-dessous) | **Prêt** |
| **2. Voiture neuve ou d'occasion** | Taux d'achat par dixième | Électrique ou non ; ensuite hybride | Place de recharge | Achats 2022 par dixième [SDES] | Sans bonus : −17,7 % contre −18,9 % [IPP], déjà fait ; maison contre appartement [SDES] | **Prêt** : ajouter le logement |
| **3. Toit, puis murs** | Propriétaires de maison, tous les ans | Rien, toit 3 765 €, murs 8 958 € [Trelo, fig. 6] ; gaz −7,2 et −7,8 % mesurés [Insee 2025-16] | Aide, crédit | 5,99 % et 2,07 % des maisons en 2019 [Tremi] | Rythme par cinquième de revenu [Trelo, fig. 34] | **Presque** : la population ne dit pas ce qui est déjà isolé |
| **4. Panneaux solaires** | Propriétaires de maison | 3 ou 6 kWc | Toit, crédit | Raccordements 2025-2026 [SDES] | Rien trouvé | Exemple, « non vérifié » |
| **5. Appartements** | Chaudière individuelle | Comme 1 | Bailleur | 89,1 % gardent le gaz [Trelo] | Rien trouvé | Après 1 |
| Rénovation d'un immeuble, vélo, ne plus avoir de voiture | | | | | | **Ce serait inventer** aujourd'hui |

Isoler le toit fait baisser le gaz de 7 % en vrai, bien moins que les gains théoriques : ne jamais prendre un gain de calcul thermique sans le dire.

**Les contrôles du prototype**, tolérances écrites avant :

| Contrôle | Résultat | Verdict |
|---|---|---|
| Constantes de 2019, prix et aides de 2022-2023 : pompe et gaz à 4 points près | Prévu 8,8 et 83,8 %, observé 18,7 et 73,2 % | **Échec** |
| Constantes des propriétaires, prévoir les locataires (80 réponses) : pompe dans l'intervalle, et mieux avec le frein | Observé 1,3 % [0,2 ; 7,4], prévu 6,1 avec le frein, 7,8 sans | Réussi, mais le gaz gardé est de 97 %, prévu 81 |
| Une constante pour tous les revenus : pompe à 3 points près, dans le bon ordre | Observé 10,8 / 8,0 / 8,5 ; prévu 7,1 / 8,3 / 9,4 | **Échec** ; premier intervalle large, 6,1 à 18,4 |

Ce qu'on en tire : **lire les constantes par groupe** (propriétaire ou locataire, revenu) dès que l'enquête le permet ; prendre la dernière année observée comme base ; écrire une tendance nationale observée comme telle, jamais comme un effet des prix. Recoupements non aveugles : si seule la place de recharge comptait, un appartement choisirait l'électrique 0,76 fois autant qu'une maison ; le SDES trouve 0,58 brut, 0,73 toutes choses égales. Une prime de 2 000 € pour le toit irait à 85 % à des ménages qui l'auraient isolé ; Nauleau trouve 40 à 85 % pour le crédit d'impôt.

## 5. Le format

Un fichier par décision, dans `decisions/` de la population. **Le strict nécessaire** : pour la décision, un nom, qui, et le poids du coût ; pour chaque option sauf une, un prix et une part observée. Tout le reste a une valeur neutre.

```json
{"name": "Panneaux solaires",
 "start": {"panels": "none"}, "who": {"dwelling": ["house"], "tenure": ["owner"], "panels": ["none"]},
 "options": [
  {"name": "Rien"},
  {"name": "Petite installation, 3 kWc", "price": 9000, "share": 0.00233,
   "energy": {"electricity": {"plus": -1.32}}, "bill": -22, "sets": {"panels": "3 kWc"}},
  {"name": "Grande installation, 6 kWc", "price": 16000, "share": 0.00523,
   "energy": {"electricity": {"plus": -1.98}}, "bill": -51, "sets": {"panels": "6 kWc"},
   "only_if": {"surface_band": ["100 to 119 m2", "120 m2 or more"]}}],
 "sales_if_10_percent_cheaper": 6.5, "interest": 0.05, "years": 20,
 "sources": {"share": "SDES, solaire, 3e trimestre 2026", "energy": "Hypothèse : 40 % puis 30 % consommés sur place"}}
```

Les deux choix d'aujourd'hui et le troisième :
```json
{"name": "gas boiler to replace", "who": {"heating": ["gas"]}, "rate": 0.0407,
 "options": [{"name": "gas again", "share": 0.686, "sets": {"heating": "gas"}},
             {"name": "leaves gas", "energy": {"energy_natural_gas": {"is": 0}}, "sets": {"heating": "other"}}],
 "sensitivity": -0.0964, "interest": {"by": "tenth", "values": {"1": 0.19, "10": 0.032}}, "years": 17}

{"name": "new car", "group": "tenth", "rate": {"by": "tenth", "values": {…}},
 "options": [{"name": "electric", "share": {"by": "tenth", "values": {…}}, "share_by_year": {…}, "energy": {…}, "sets": {"car": "electric"}},
             {"name": "petrol or diesel", "energy": {…}, "sets": {"car": "other"}}],
 "sensitivity": {"by": "tenth", "values": {…}}, "bill_weight": 0.91, "interest": 0.06, "years": 15}

{"name": "Isoler le toit", "start": {"roof": "to do"}, "who": {"dwelling": ["house"], "tenure": ["owner"], "roof": ["to do"]},
 "options": [{"name": "Ne rien faire"},
             {"name": "Isoler le toit", "price": 3765, "share": 0.06, "energy": {"gas": {"times": 0.9284}}, "sets": {"roof": "done"}}],
 "sensitivity": -0.0964, "interest": 0.05, "years": 30}
```

- **Un nombre** peut être une valeur, une valeur par groupe (`by`, `values`), ou une colonne (`column`, `times`). `start` donne l'état de départ de ce que la population ne dit pas : une hypothèse, affichée.
- **Une aide** s'écrit comme une option : `{"amount": …, "only_if": …, "at_most_share": 0.9}`. **Un frein** : `{"name", "who", "share", "then"}`, où `then` vaut `{"bills": 0}`, `{"aid": 0}`, `{"forbids": […]}`, `{"adds_cost": {…}}` ou une limite de crédit. **Une politique** nomme ce qu'elle change et depuis quand : une aide sur une option, une part d'un frein, une option interdite.
- **Part inconnue** : `{"between": [0.001, 0.01]}`. Essai sur les panneaux, 1 000 et 2 000 € de prime : de 2 251 à 22 389 installations de plus, mais toujours **+8,1 %**. L'effet relatif reste lisible, le nombre ne l'est pas : l'écran montre les deux.
- **Sensibilité inconnue** : l'écran demande « si tout était 10 % moins cher, combien de ventes en plus ? ». Par défaut 5 à 20 % (panneaux 6,5 % [Gillingham et Tsvetanov 2019] ; pompes 5 à 22 %, calcul fait à partir des sensibilités ci-dessus).
- **Colonnes** : `income`, les énergies, puis selon la décision `tenure`, `dwelling`, `heating`, `surface_band`, `persons`, `department`, `cars`. S'il en manque une pour `who` ou `only_if`, la décision est grisée, avec le nom de la colonne. S'il en manque une pour un frein, le frein seul est grisé. Jamais de valeur inventée. Aujourd'hui `fr-types-2019` n'a pas `tenure`, et `fr-deciles-2017` n'a aucune de ces colonnes : il garde les deux choix actuels.

## 6. L'écran

Trois positions, le même calcul derrière. La deuxième est celle par défaut quand la population le permet ; elle compte le bailleur et l'aide inconnue à 19 %, et le dit en une ligne.
```
 QUAND LA POLITIQUE CHANGE, LES MÉNAGES…
 ( ) ne changent pas d'équipement
 (•) réagissent comme observé
 ( ) je règle leurs freins et leurs préférences

 Décisions, dans l'ordre                              Chaque année    Source
 [x] 1. Remplacer le chauffage au gaz                 4 % des maisons  Enquête 2023
 [x] 2. Acheter une voiture                           13 à 24 % du parc  Achats 2022
 [ ] 3. Isoler le toit                                6 % des maisons  Enquête 2020
 [x] 4. Panneaux solaires              non vérifiée   0,8 % en prennent  À vous
 [ + Ajouter une décision ]

 ▾ PANNEAUX SOLAIRES     Qui : [maison ▾] [propriétaire ▾]   Quand : [chaque année ▾]
   Option               Prix      Aide    Énergie par an         Part aujourd'hui   Seulement si
   Rien                 –         –       –                      le reste           –
   Petite, 3 kWc        9 000 €   0 €     −1,32 MWh électricité  0,23 %             –
   Grande, 6 kWc        16 000 €  0 €     −1,98 MWh électricité  0,52 %             surface ≥ 100 m²
   [ + Ajouter une option ]     [ ] Je ne connais pas la part : entre [ ] et [ ] %
   Si tout était 10 % moins cher, les achats augmenteraient de [ 6,5 ] %     (source)

 ▾ FREINS (troisième position seulement)
   Le propriétaire bailleur ne regarde pas la facture   [x]  100 % des logements loués   0 ▬▬▬▬● 100
   Ne connaissent pas l'aide                            [x]   19 % des ménages          19 ●▬▬▬▬ 54
   N'ont pas accès au crédit                            [ ]   au-delà de 10 % du revenu
   [ ] Une politique supprime ce frein à partir de [2027]
 ▾ PRÉFÉRENCES
   Le coût compte        un peu ▬▬●▬▬▬ beaucoup        (entre −0,04 et −0,18)
   Ces options se ressemblent : [pompe à chaleur] [bois] [électrique]
```

Le résultat, d'abord les probabilités, puis d'où vient l'effet :
```
 SUR 100 MAISONS AU GAZ QUI CHANGENT DE CHAUFFAGE       sans la taxe   avec    écart (fourchette)
 Gardent le gaz       ███████████████████████            73,2          69,9    −3,3 (−1,3 à −6,3)
 Pompe à chaleur      ██████                             18,7          21,1    +2,4
 CO2 évité : 89 t par an pour 1 000 choix. Sans réaction des ménages : 0.
 [ Voir par revenu, statut, département ]  [ Qui change ? ]  [ Limites ]
```

- Tout résultat s'écrit « à comportement inchangé + réaction = total ». C'est le même run avec un poids du coût nul.
- Les mots logit, constante, emboîté restent dans la page Limites et le manifeste. **Une** fourchette à côté du résultat, sur le nombre qui compte le plus. Un clic donne la source, l'année, la valeur, les bornes. Une valeur sans source porte la marque « hypothèse ».
- Graphiques utiles ici : barres groupées et empilées des probabilités avant et après, par revenu ou statut ; nuage « chance avant, chance après » ; distribution du changement de probabilité. Ils lisent tous la même table : groupe, option, avant, après, poids.

## 7. Le changement de code

| Fichier (lignes estimées, ±30 %) | Avant | Après |
|---|---|---|
| `investment/logit.py`, `purchases.py`, `calibration.py`, et `investment.json` | 81 + 176 + 135 | supprimés ; un JSON par décision |
| `investment/model.py`, à partir de `proto/decide.py` | 0 | ~320 |
| `investment/decision.py` : lire, vérifier, refuser avec quoi, pourquoi, que faire | 0 | ~120 |
| `investment/run.py` : taxes, aides, variantes, manifeste | 211 | ~190 |
| Serveur : lister, vérifier et lancer des décisions ; probabilités par groupe | | +120, −40 |
| Écran : `InvestmentDecisions.tsx`, `RunEquipment.tsx` | 220 | ~450 |
| Tests | 506 | ~550 |

Python du module : 624 lignes aujourd'hui, environ 650 après, pour n'importe quelle décision au lieu de deux.

**Dans l'ordre.** (1) Les deux choix passent par le nouveau chemin, l'ancien disparaît dans la même demande. (2) Le chauffage à quatre options remplace « gaz ou non ». (3) Les aides et l'écran. (4) Le toit. L'outil pour les agents (MCP) n'a rien de plus à savoir : une décision est un JSON, un appel en compare plusieurs.

**Même résultat qu'aujourd'hui, à 1e-9 près**, par dixième et par année, de 2023 à 2035. Voitures : 8,131 et 8,280 % d'électriques en 2035, écart 1,3e-15. Gaz : −0,3837 point, écart 7e-16. Un détail : le code actuel applique 4,07 % aux logements au gaz au début de l'année d'une façon qui revient à 4,0186 % dans le nouveau. Garder 4,0186 donne l'identique ; écrire 4,07, le chiffre publié, change l'effet de 1,3 %. Je recommande l'identique d'abord, puis 4,07 dans une demande à part.

Vitesse : regrouper les ménages identiques avant le calcul (81 708 lignes deviennent 611) donne le même effet à 2,5e-14 point, 70 fois plus vite.

## 8. Tests et limites

**Tests** : les deux choix à 1e-9 ; deux ménages refaits à la main par décision ; les probabilités font 1 ; une décision ajoutée par fichier passe par le vrai serveur ; un tirage redonne l'effet attendu à 3 écarts-types ; le gaz évité par deux travaux est inférieur à la somme ; deux options jointes sans lien de facture redonnent deux logits séparés (fait : 1e-17) ; colonne manquante, part nulle, ménage sans option : refus en clair. Les deux contrôles échoués restent des tests **attendus comme échecs**, visibles à l'écran.

**Limites, une seule page à l'écran :**
1. L'effet d'une politique est un ordre de grandeur : de 0,4 à 1,9 fois la valeur centrale selon la sensibilité.
2. Le niveau futur n'est pas prévu : prix et aides expliquent 15 % du mouvement des pompes à chaleur entre 2019 et 2023. Le reste (offre, artisans, normes, habitudes) est dans la constante.
3. Les sensibilités retenues pour le chauffage viennent d'enquêtes d'intention, pas d'achats.
4. Entre groupes de revenu, l'écart observé n'est pas expliqué ; entre locataires et propriétaires, seulement en partie.
5. Les prix ne réagissent pas : si une aide fait monter les prix, l'effet est plus faible.
6. Une situation jamais vue (interdiction, aide de 100 %) sort de ce que les parts observées permettent de dire.

## Sources

Adresses complètes, dates, empreintes et refus : `journal.md` et `sources/index.tsv`. SDES et Insee : licence ouverte. DOI vérifiés chez Crossref ; quand la version publiée est payante, c'est le document de travail qui a été lu.

- **Recensement 2023**, Insee, mes comptages : `insee.fr/fr/statistiques/fichier/9070285/RP2023_logemt.parquet`. **Tremi 2020** (mes comptages) et **Trelo 2023**, SDES : `statistiques.developpement-durable.gouv.fr/media/4899`, `/media/9929`, `/9930`, `/9912`, `/9913`. **Voitures 2022**, SDES : `/media/7271`, `/media/7186`. **Solaire**, SDES : `/media/9909`.
- **Insee-SDES 2025-16**, Baba Moussa, Pauron, Salomond, Sixou, version de septembre 2026 : `insee.fr/fr/statistiques/fichier/version-html/8607754/DT2025-16.pdf`.
- **Res-IRF 4**, CIRED, GPL-3 : `github.com/CIRED/Res-IRF4`. **IPP**, Perspectives budgétaires, juin 2026, ch. 4 (voir `design/lot-10.md`).
- **Train** 2009, *Discrete Choice Methods with Simulation*, 2e éd. : `eml.berkeley.edu/books/choice2.html`.
- **Nauleau** 2014, 10.1016/j.eneco.2014.08.011, lu en FEEM 2014.026. **D'Haultfœuille, Givord, Boutin**, 10.1111/ecoj.12089, lu en Insee G2011/14. **Grigolon, Reynaert, Verboven** 2018, 10.1257/pol.20160078, annexe seule. **Schleich, Gassmann, Faure, Meissner** 2016, 10.1016/j.enpol.2016.07.044, lu en Fraunhofer S04/2016. **Schleich et al.** 2020, Fraunhofer S05/2020. **Achtnicht** 2010, ZEW 10-094. **Gillingham, Tsvetanov** 2019, 10.3982/QE919. **Eryzhenskiy, Giraudet, Segú** 2025 : `urfos.github.io/assets/pdf/EPTZ_halWP_v3.pdf`.
