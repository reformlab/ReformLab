# Handover ReformLab

État au 30 décembre 2026. Ce fichier est la mémoire du projet entre deux sessions : un agent qui arrive doit pouvoir reprendre avec `CLAUDE.md` et lui, sans lire de conversation. À supprimer après le premier déploiement réussi, une fois les lots finis.

`design/architecture.md` décrit le code tel qu'il est. **Pour le reste de `design/`, ce fichier prime** : exigences, epics et UX décrivent plus que ce qui marche.

## Où en est le projet

La taxe carbone fonctionne du choix de la politique jusqu'aux résultats, à l'écran comme en Python, sur des ménages tirés de statistiques publiques. Le résultat retrouve des chiffres publiés, écarts expliqués ou signalés comme inexpliqués (`data/populations/fr-deciles-2017/_sources.md`).

| Lot | But | État |
| --- | --- | --- |
| 0 | Travailler et vérifier entièrement dans le cloud | Fait |
| 1 | Réparer les téléchargements de données publiques | Fait |
| 2 | Comparer la taxe carbone à la loi actuelle | Fait |
| 3 | Corriger les limites connues de l'écran | Fait |
| 4 | Brancher les décisions d'investissement | Fait |
| 5 | Vérifier les images Docker | Fait |
| 5 bis | Simplifier : moins de code, moins de tests, rien en double | Fait |
| 6 | Données de chacun, populations synthétiques détaillées et tracées, résultats complets ou agrégés | À faire |
| 7 | Retrouver les résultats d'articles publiés | À faire |
| 8 | Un écran clair pour une administration | À faire |
| 9 | Une réforme fiscale hors environnement, pour valider la plateforme | À faire |

Un lot à la fois, dans cet ordre. Un lot marqué « Fait » l'est quand cette ligne est dans `master`.

## Décisions de Lucas

Prises le 30 décembre 2026. Elles ne sont plus à redemander.

1. **Priorité** : fiabiliser la taxe carbone. Pas de nouvelle politique avant la fin des lots.
2. **Décisions d'investissement** (véhicule, chauffage) : les brancher, de l'écran aux résultats.
3. **Publication** : l'agent ouvre et fusionne les pull requests quand les tests et le juge sont d'accord. Mettre en ligne reste un geste de Lucas (GitHub, onglet Actions, Deploy, Run workflow).
4. **Source publique introuvable** : avancer avec une hypothèse signalée comme telle à l'écran et dans le manifeste, avec sa fourchette. Jamais de valeur silencieuse.
5. **Un code auditable, simple, sans redondance.** Un test par règle, un seul chemin par calcul, aucun commentaire d'historique. Vaut pour tous les lots.
6. **Un juge allégé** : voir « Le juge ».
7. **Lot 6** : un agent Fable a conçu la méthode, un autre juge le résultat, Opus écrit le code. L'outil doit pouvoir simuler une population synthétique détaillée, même sans fichier détaillé de l'INSEE ou du SDES.

Plus anciennes :

- Le revenu vient de sources réelles. Les autres populations fournies ne sont que des données de test.
- Tonnes de CO2 par an partout.
- Les administrations d'abord.
- Aucune compatibilité à préserver.

L'agent décide seul de tout ce qui est réversible et le note ici. Il ne s'arrête que pour ce qui ne se défait pas : mettre en ligne, supprimer une donnée sans autre copie, engager une dépense, publier au nom de Lucas ailleurs que dans ce dépôt.

## Comment travailler seul

1. Lire `CLAUDE.md`, puis ce fichier. Prendre le premier lot qui n'est pas fait.
2. Partir de `master` à jour. Si le lot est gros, le couper en pull requests qui passent chacune les tests.
3. Écrire d'abord le test qui prouve le « Fini quand » du lot, sans mock. Puis coder.
4. Lancer `bash .claude/check.sh`. Pousser après chaque commit : la machine cloud est effacée à la fin.
5. Faire juger par un agent neuf (règles ci-dessous). Corriger, rejuger. Après trois refus : laisser la branche poussée sans la fusionner, noter ici ce qui bloque par une pull request séparée, et passer au lot suivant.
6. Ouvrir la pull request, avec le verdict du juge dans sa description et le tableau des lots à jour dans ses fichiers. `gh pr` est refusé dans le cloud : passer par `gh api repos/reformlab/ReformLab/pulls`.
7. Avant de fusionner : `check`, `frontend` et `images` verts sur GitHub, verdict « accepté », et aucun `push` parmi les déclencheurs de `deploy.yml` et `docs.yml` sur la branche. Sinon, fusionner mettrait en ligne. `tests/test_ci_quality_gates.py` le contrôle pour tous les workflows.

### Le juge

Un sous-agent qui n'a pas vu le travail se faire. Lui donner le lot tel qu'écrit ici et la branche, jamais les explications de l'auteur. Il ne modifie rien. Il doit :

- lancer lui-même les vérifications, puis essayer de faire échouer la fonction avec des cas à lui ;
- refaire à la main au moins un calcul économique, et le comparer à une source publiée ;
- chercher les valeurs sans source, les tests affaiblis ou supprimés, les textes qui promettent plus que ce qui marche ;
- répondre « accepté » ou « refusé », avec pour chaque défaut le fichier, la ligne et le moyen de le reproduire.

Il ne refuse que pour un chiffre faux, un travail perdu ou une action courante cassée, dans un usage normal. Tout le reste (cas rares, réponses artificiellement lentes, formulations) est une remarque : la corriger si c'est court, sinon la noter ici.

Un juge LLM partage les angles morts de l'auteur. Pour l'économie, l'arbitre final est `tests/acceptance/test_published_figures.py`, pas son avis.

### Le cloud

- Environnement à choisir au lancement : **ReformLab** (tout internet). « Default » bloque l'INSEE, Eurostat et data.gouv.fr.
- Machine mesurée le 30 décembre 2026 : 4 cœurs, 16 Go de mémoire, 59 Go de disque libres. `check.sh full` monte à 3,5 Go de mémoire et ne consomme presque pas de disque. La limite est le temps de calcul.
- `check.sh` prend environ 4 minutes, `check.sh full` environ 7. Un seul agent à la fois le lance : deux en même temps se gênent. Les agents qui lisent ou cherchent peuvent être plusieurs.
- Un seul agent écrit dans le dossier. Pour en faire écrire deux, donner au second son propre worktree, avec ses paquets installés (environ 1,2 Go).
- Une session par lot : le contexte reste court, et ce fichier fait le lien.

## Les lots

### Lot 1. Téléchargements de données publiques (fait)

Les quatre sources sont lues comme elles sont publiées fin 2026, et `check.sh full` contrôle des chiffres publiés dans les vrais fichiers. Les colonnes à lire sont décrites dans chaque fichier de `src/reformlab/population/loaders/`. Si un producteur change encore son format, l'erreur nomme la colonne manquante, ou cite la réponse du producteur quand il refuse la demande (`http_download.py`). Une copie plus ancienne sert si le réseau ou le serveur du producteur est en panne. L'INSEE répond « erreur 500 » pour un fichier retiré : ce cas ressemble à une panne, et l'ancienne copie sert aussi, avec un avertissement dans le journal du serveur.

- Le lien du SDES porte le millésime (`millesime=2026-06` dans `sdes.py`) : le changer pour lire l'édition suivante. Je n'ai pas vérifié combien de temps un millésime reste en ligne.
- Les effectifs de véhicules n'ont ni région ni âge : le fichier par commune ne les donne plus.
- Paris, Lyon et Marseille sont deux fois dans le fichier des communes de l'INSEE, en entier et par arrondissement. Le tableau reste tel que publié ; la description de la source et la documentation le disent.
- La fusion retire de la seconde source les colonnes qui portent le même nom, même si leur sens diffère (`value` de deux tables d'Eurostat). L'onglet des hypothèses le dit.

### Lot 2. Comparer à la loi actuelle (fait)

L'effet d'une réforme est compté par rapport à la taxe carbone en vigueur, 44,6 €/t sans reversement (`src/reformlab/templates/carbon_tax/current_law.py`), ou par rapport à l'absence de taxe si l'utilisateur le choisit au lancement. L'écran et le manifeste disent lequel. Une année simulée sans taux est refusée : lue comme zéro, elle montrerait la fin de la taxe en vigueur. Preuve : `tests/acceptance/test_current_law.py`.

- Les hausses de l'accise sur le gaz et le fioul de chauffage depuis 2018 ne sont pas comptées : le guide officiel ne les présente pas comme un prix du carbone (`_sources.md`, Limites).
- `tests/acceptance/test_published_figures.py` demande l'absence de taxe. Ne changer ni ses montants, ni ses tolérances.

### Lot 3. Limites de l'écran (fait)

- Un lien direct (`#results/comparison`) ouvre la page demandée, dès la première visite.
- L'étape 1 montre toujours ce qui sera simulé, enregistré ou non : les politiques non enregistrées appartiennent au scénario (`unsavedPolicies`), donc cloner, rouvrir ou recommencer un scénario ne les mélange pas. Une réponse lente du serveur n'efface pas ce que l'utilisateur a changé depuis son clic (`policies-shown-are-simulated.test.tsx`). L'écran dit si elles ne sont pas enregistrées.
- Plusieurs politiques s'additionnent. Les cinq réglages « en cas de conflit » n'agissaient sur rien : ils sont retirés, et l'écran nomme les politiques qui portent sur la même chose les mêmes années.
- Une population fabriquée par fusion est gardée par le serveur, s'ouvre, se supprime, et se simule si elle a `household_id`, `income` et `carbon_emissions`. Sinon l'écran et l'erreur nomment les colonnes absentes. Aucune fusion des sources publiques d'aujourd'hui ne les a toutes.
- La méthode « conditional » garde ce qui existe des deux côtés et dit combien de lignes sont écartées. Communes de l'INSEE (2021) et voitures du SDES : 34 833 lignes gardées, 96 écartées. La bibliothèque et l'explorateur le redisent à chaque ouverture (`merge_assumptions`).
- L'explorateur ouvre la population demandée, même si le scénario en utilise une autre.
- L'explorateur compte en ménages ou en lignes, au choix, quand le fichier a des poids.
- Un paquet de réplication refait aussi une simulation de plusieurs politiques.
- Une politique enregistrée ne contient plus le chemin de la machine.
- **Reste** : le bouton « Upload » de la bibliothèque n'envoie pas le fichier. `PopulationUploadZone` ne lit que le début du fichier dans le navigateur, puis montre une carte que le serveur ne connaît pas. L'API, elle, accepte un fichier (`POST /api/populations/upload`).
- Une population fusionnée recevait deux colonnes inventées (« garde son équipement » pour tous) et l'année 2025. Les deux sont retirées.

Epic 30, points vérifiés : « 0 rows » vient d'un fichier illisible ou vide, et la carte le dit maintenant (30.1). Un nouveau scénario s'appelle « Untitled (population) », puis prend le nom de l'ensemble de politiques dès qu'il est enregistré ou choisi ; il garde « Untitled » tant que rien n'est enregistré, faute de nom à donner (30.2). Le nom de la population n'est plus précédé de « FR » quand il ne commence pas par « France ».

Retiré : la page `live-policy-catalog` de la documentation et son exemple. Ils présentaient comme disponibles des politiques que le serveur refuse.

### Lot 4. Décisions d'investissement (fait)

Une case dans l'étape Scénario : les ménages achètent des voitures électriques et quittent le gaz et le fioul au fil des ans. Seule `fr-deciles-2017` le permet, à partir de 2023. Méthode, contrôles et limites : `_sources.md` de cette population.

- Le calcul est nouveau : `src/reformlab/investment/`, par dixième, sans tirage au sort. Les valeurs de l'ancien code n'avaient pas de source ; aucune n'est reprise.
- Chaque valeur est dans `investment.json`, avec sa source ou sa mention d'hypothèse. Sept hypothèses qui complètent une valeur mesurée n'ont pas de fourchette, et l'écran le dit. L'écran et le manifeste les montrent toutes. Pour changer une valeur : ce fichier, puis les tests.
- Preuve : `tests/acceptance/test_investment_decisions.py`. Le parc électrique calculé pour 2024 à 2026 retombe sur la statistique à 0,05 point près.
- Une taxe de 100 €/t change peu les achats (8,28 % de voitures électriques en 2035 au lieu de 8,13 %). La recette, elle, baisse avec le parc qui brûle du carburant : 9,9 Md€ en 2035 au lieu de 11,2 en 2026.
- Retirés : l'assistant en cinq étapes, l'écran des décisions, `/api/decisions` et `/api/discrete-choice`. Aucun ne montrait de résultat.
- Le test des 100 000 ménages, vide jusque-là, est écrit.

### Lot 5. Images Docker (fait)

`python3 config/check_images.py` construit les trois images (serveur, écran, site public) et les essaie : le serveur démarre, simule une taxe carbone et retrouve la recette publiée, puis un nouveau conteneur retrouve ce résultat dans `/home/appuser/.reformlab` ; l'écran et le site répondent. GitHub le fait à chaque push sur une machine ARM, comme celle du serveur (travail `images` de `ci.yml`), sans rien publier. Le déploiement attend qu'il passe.

- `images` n'est pas exigé par la protection de `master` : regarder qu'il est vert avant de fusionner. Lucas peut l'ajouter aux vérifications obligatoires.
- L'écran transmet `/api/` à `api.reform-lab.eu` et ne démarre pas si cette adresse n'existe pas encore : la créer avant la première mise en ligne.
- Dans le cloud, le Docker de la machine doit être démarré (`dockerd`), et les images ne se construisent pas telles quelles à cause du proxy. S'en remettre à GitHub.

### Lot 5 bis. Simplifier (fait)

| Lignes | Avant | Après |
| --- | --- | --- |
| Python | 56 019 | 17 639 |
| Tests Python | 89 399 | 20 254 |
| Écran | 17 771 | 16 551 |
| Tests de l'écran | 17 607 | 14 588 |

Un tiers du Python restant est `src/reformlab/population/`, que le lot 6 remplace.

**Contrôlé** : 18 simulations de référence, refaites sur le vrai serveur après chaque étape, donnent les mêmes lignes de résultats au chiffre près. Seule la médiane change (0,09 % au plus) : elle était approchée, elle est exacte.

**Modèle d'investissement.** Lucas : c'est un logit, donc un module à part ; tout le reste est dans le calibrage, c'est-à-dire quels paramètres on prend et ce qu'on utilise. `investment/` suit ce découpage : le logit (`logit.py`), les valeurs et leur rôle (`calibration.py`), les achats de chaque année (`purchases.py`), le calcul (`run.py`).

- `discrete_choice/`, `calibration/` et `vintage/` refaisaient ce logit ménage par ménage, en 7 100 lignes, avec des coûts et des valeurs sans source. Le dernier commit qui les contient est `4859c9e`.
- Repris dans `logit.py`, pour une population de vrais ménages : le choix entre plusieurs options (`shares`), les constantes calées sur des parts observées, par équipement de départ si besoin (`calibrate`), le tirage reproductible (`draw`). Mêmes probabilités que l'ancien code à 10⁻¹⁵ près. Calé sur 2022 et 2023, le modèle annonce le parc électrique de 2026 (`tests/investment/`).
- À écrire quand la population portera l'âge des équipements : chaque année ils vieillissent d'un an, une part est remplacée, et seuls ceux qui remplacent ou achètent choisissent.
- Non repris, exprès : la sensibilité au coût calée sur des parts observées, qui ne la disent pas. Elle vient d'études.

**Retiré, et par quoi c'est remplacé.** Tout reste dans l'historique git.

- Registre, énumération et fichiers à part pour chaque type de politique : une classe avec son nom (`templates/schema.py`). Une réforme écrite comme différence d'une autre : `dataclasses.replace`.
- Scénarios enregistrés sur le serveur, versions de schéma, fichiers de workflow, table des versions d'OpenFisca acceptées : rien ne les lisait. L'écran garde les scénarios dans le navigateur.
- Variables OpenFisca de l'aide, du malus et du chèque énergie : montants inventés. À récrire avec un barème publié quand ces politiques seront simulées.
- Mode « replay » et avertissement « non validé » : toute simulation passe par le vrai moteur.
- Comparaisons deux à deux et classement du « meilleur » ensemble : une comparaison de deux à cinq calculs (`/api/comparison`).
- Indicateur par région, avec sa table de régions : un indicateur se groupe par une colonne des résultats. Celles de la population y entrent au lot 6.
- Champs du manifeste jamais remplis, journaux d'étapes : retirés. Un calcul enregistré avant s'ouvre encore ; avec décisions d'investissement, sa fourchette demande de le relancer.
- Paquet de réplication en dossier avec index : un seul fichier ZIP, refait et comparé par les tests.
- Les onze guides de `demos/` et huit documents d'architecture : `notebooks/quickstart.ipynb`, exécuté par les tests, et `design/architecture.md`.

**Changé** : un mode de redistribution inconnu est refusé, au lieu d'être ignoré ; les dixièmes sont toujours pondérés et faits année par année ; `tests/server/test_api_reference.py` compare la page publique de l'API aux vraies routes.

**Laissé exprès** : au lot 6, `population/`, `data/synthetic.py`, `server/routes/populations.py` et `data_fusion.py` ; au lot 8, `utils/naming.ts` et les deux plus gros tests de l'écran (`PoliciesStageScreen`, `PortfolioCompositionPanel`).

### Lot 6. Données de chacun, et populations synthétiques

But donné par Lucas le 30 décembre 2026 : l'outil ne dépend pas des données d'entrée. Chacun peut apporter les siennes ; une population synthétique, construite à partir de statistiques publiques, permet des scénarios plausibles à ceux qui n'en ont pas.

La méthode est conçue et essayée : voir `design/lot-6.md` (sources, étapes, chiffres obtenus, format de la table, ordre de travail). À trancher en codant : publier la population tirée de l'enquête, ou la construire par un script. Par défaut, le script.

- **Personnes, foyers fiscaux, familles.** Le lot 9 en a besoin. Le format d'entrée doit les prévoir dès le départ, même si la taxe carbone n'utilise que le ménage.
- **Import d'un fichier** : le bouton « Upload » de l'écran n'envoie rien au serveur et affiche un nombre de lignes deviné d'après la taille du fichier. À réparer en premier.
- **Format d'entrée** documenté et vérifié au chargement : colonnes, unités, poids. Aujourd'hui, un fichier chargé se simule s'il a un identifiant, un revenu et des énergies ou des émissions. La loi actuelle est française dans le code, et `investment.json` ne se charge pas.
- **Population synthétique détaillée**, un ménage par ligne, calée sur des totaux publiés (INSEE, SDES), à la place de `fr-synthetic-2024` dont les formules sont inventées et de `french-household-example-2024`. Principe posé par Lucas : elle doit pouvoir se construire sans fichier détaillé d'enquête. Ces fichiers existent pourtant, en accès libre, et relient mieux les variables entre elles. SDES, enquête mobilité 2018-2019 : 13 825 ménages avec dixième de revenu, voitures, énergie et kilomètres, ouvert et vérifié. INSEE, recensement, logements 2023 : combustible de chauffage et nombre de voitures, sans revenu, d'après son dictionnaire.
- **Plusieurs méthodes, entièrement tracées.** Le tirage uniforme, le tirage par groupes et le calage (IPF) existent dans `population/methods/`. Une population fusionnée garde sa recette et ses hypothèses. Il manque l'empreinte et la date de chaque fichier source, et la recette dans le manifeste du calcul.
- **Contrôle** : la comparer à des chiffres publiés qui n'ont pas servi à la construire. Les liens entre variables que les totaux ne donnent pas (revenu, chauffage et voiture d'un même ménage) sont des hypothèses, à montrer avec leur fourchette.
- **Résultats : tout, ou des agrégats au choix.** Demande de Lucas : pouvoir garder chaque ménage, ou seulement des résultats groupés selon quelques dimensions choisies, pour gagner de la place. Aujourd'hui, un calcul garde toujours une ligne par ménage et par an (`panel.parquet`), et l'écran ne groupe que par dixième de revenu.

### Lot 7. Refaire des études à données ouvertes

Décidé par Lucas le 30 décembre 2026 : une étude dont les données ne sont pas en accès libre est inutile ici, car un écart ne prouve rien.

Deux études retenues, données téléchargées et premiers chiffres refaits hors de l'outil : la taxe sur le gazole en Espagne (Tomás et al. 2023, enquête de l'INE), et le choix du chauffage en Californie (Train et Croissant), qui valide le logit des décisions d'investissement. La seconde est faite et testée. Méthode et études écartées : `design/lot-7.md`. **Traces de validation à garder** : `validation/`, une étude par dossier. Déjà en place : la note de l'OFCE de janvier 2020 (176 € par ménage), comparée à des statistiques publiques.

**Fini quand** : les deux études ont leur test, qui passe par l'outil, avec chaque écart expliqué ou affiché comme non expliqué.

### Lot 8. Un écran clair pour une administration

Vu en se servant de l'écran le 30 décembre 2026 :

- La démonstration montre +187 € pour tous les dixièmes : elle simule le taux d'aujourd'hui avec un dividende égal, alors que l'État garde la recette dans la loi. Exact, mais illisible sans explication.
- Des mots du code sont affichés (`RATE_SCHEDULE`, « 0 PARAMS », l'identifiant d'un modèle comme titre).
- Les populations de test sont mêlées à la vraie.
- L'étape 1 n'est pas cochée alors qu'une politique est choisie. Au premier lancement, « Run Simulation » reste grisé tant qu'on n'a pas cliqué sur la démonstration.
- Une politique créée de zéro montre des champs que le serveur ignore.
- Le paquet de réplication ne se télécharge pas depuis l'écran.
- « New Scenario » et « Load » effacent sans demander des politiques non enregistrées.
- Avec plusieurs taxes, le message ne dit pas laquelle n'a pas de taux.
- Tout est en anglais. **À demander à Lucas au début du lot** : français, anglais, ou les deux.

**Fini quand** : une personne qui ne connaît pas l'outil choisit une taxe, la lance et dit qui paie, sans aide ni mot de code.

### Lot 9. Une réforme fiscale hors environnement

Demande de Lucas : montrer que la plateforme n'est pas liée au carbone. Une réforme qu'OpenFisca sait calculer (impôt sur le revenu, prestation), comparée à un chiffrage publié. Demande des personnes, des foyers fiscaux et des familles dans la population. Aujourd'hui, une telle table ne calcule que la loi en vigueur.

**Fini quand** : un test sans mock retrouve un chiffrage officiel, source et écart affichés.

### Plus tard, une fois l'outil en ligne

Un serveur MCP au-dessus de l'API, pour brancher un assistant sur l'outil (demande de Lucas, 30 décembre 2026) : lister les populations, lancer une taxe, lire les effets et leur fourchette, comparer. Prévoir d'abord un accès par utilisateur.

## Avant la première mise en ligne, avec Lucas

- Lots 1 à 5 finis, ou les restes acceptés.
- Points de sécurité : dans `SECURITE.local.md`, sur l'ordinateur de Lucas seulement, parce que le dépôt est public. Un agent cloud ne les voit pas.
- `config/deploy.yml` ajoute un volume `reformlab-saved` pour les travaux enregistrés. Les populations déposées à la main dans `/data/reformlab` ne sont plus lues : l'image contient les siennes.
- Jamais vérifiés : Kamal, les secrets, le serveur en ligne, l'accessibilité avec un lecteur d'écran.

## Limites connues de l'économie

- Statique : consommation et revenus de 2017 pour toutes les années simulées, sauf la variante « réaction des ménages ».
- La fourchette montre l'effet de données différentes, une à la fois. Ce n'est pas un intervalle de confiance.
- Dix ménages moyens : aucune différence à l'intérieur d'un dixième, donc pas de gagnants et de perdants au sein d'un même dixième.
- Hors TVA.
- Une population qui décrit des personnes et des familles, et non une ligne par ménage, ne calcule que la loi en vigueur.
- Les simulations d'un ensemble de politiques enregistrées avant ces changements n'ont pas de fourchette.

## Nettoyage

Fait : BMAD, ses copies pour les autres assistants, les fiches de stories et le code web jamais affiché. Tout reste dans l'historique git (`git show 8efd8175:<chemin>`). `design/epics.md` cite encore des fiches retirées.

- **`_bmad-output/grant-applications/`** : dossier NLnet, ignoré par git. Le Mac de Lucas en a peut-être la seule copie. Ne jamais supprimer `_bmad-output/` en entier.
- `_bmad-output/{strategy,communication,presentations}/`, `ideas.md` et `project-context.md` : à garder ou non, au choix de Lucas.
- Le site public (`website/`) promet plus que l'outil ne fait : suivi des équipements par âge, aides sociales, balayage de paramètres. Son texte est à revoir par Lucas.
- `scripts/check_ai_usage.py` ne concerne pas le projet : à garder ou non, au choix de Lucas.

## Pièges

- Le hook Stop (`.claude/settings.json`) lance les tests du frontend dès qu'un fichier de `frontend/src` a changé sans être commité.
