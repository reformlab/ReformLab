# Handover ReformLab

État au 31 décembre 2026, 11 h UTC : travail arrêté à la demande de Lucas, près de la limite de tokens. Ce fichier est la mémoire du projet entre deux sessions : un agent qui arrive doit pouvoir reprendre avec `CLAUDE.md` et lui, sans lire de conversation. À supprimer après le premier déploiement réussi, une fois les lots finis.

`design/architecture.md` décrit le code tel qu'il est. **Pour le reste de `design/`, ce fichier prime** : exigences, epics et UX décrivent plus que ce qui marche.

## Reprendre ici

Aucun agent ne tourne, aucun rappel n'est programmé. `master` contient tout jusqu'à la pull request 18. Le reste est dans des branches `claude/wip-…`, une par lot. Leur historique est fait de sauvegardes : **les intégrer toujours en un seul commit** (`git merge --squash origin/claude/wip-…`), depuis `master` à jour, puis enregistrer de nouveau `server-answers.json` au lieu de résoudre son conflit à la main (`REFORMLAB_RECORD=1`, `tests/acceptance/test_screen_answers.py` et `test_views.py`), en comparant champ par champ.

Dans cet ordre, une pull request chacun :

| Lot | Branche | Où il en est | Reste |
| --- | --- | --- | --- |
| 17, familles types | `claude/wip-next` | Calcul accepté par le juge. Écran fini, dans les deux langues. Déjà réuni avec la pull request 18 | Suite complète et OpenFisca réel sur GitHub (pas encore lancés sur la version réunie), puis le juge lit l'écran |
| 14, années et mémoire, suite | `claude/wip-lot-9` (graphique), `claude/wip-memory-check` | Graphique de ce que possèdent les ménages : complet, tests à relancer. Contrôle de mémoire avant une simulation : à moitié | Voir « Suite des années » plus bas |
| 12, pompes à chaleur | `claude/wip-heating-aid` | Codé, deux exemples à l'écran. Trois contrôles sur cinq échouent contre le SDES (58 000 pompes aidées par an au lieu de 137 100), c'est écrit à côté du résultat | Relancer `validation/heating_aid_2024/study.py` avec le moteur corrigé, mettre à jour les chiffres qui bougent, puis le juge |
| 18, aide ciblée | `claude/wip-targeted-aid`, puis `claude/wip-targeted-aid-screen` | Aide ou prélèvement annuel, taxe à l'achat : les huit défauts du juge sont corrigés | Le juge ; puis budget fermé, part d'une autre politique, rang de revenu, part de la médiane, et le bonus payé par son malus (`design/lot-18.md`, « Où reprendre ») ; puis l'écran. Conflits dans `investment/run.py` ; `situations.py` passe dans `rules/` |
| 13 et 14, prestations familiales | `claude/wip-families` | Huit points du juge corrigés. Dépenses de 10 à 26 % sous celles de la Cnaf : 34 chiffres sur 54 dans la tolérance, aucun des 8 totaux | Lancer les tests Python de la fusion, vérifier l'article L. 552-1 ou ne citer que service-public, puis le juge. **Un seul commit obligatoire**, puis supprimer la branche |
| Population depuis l'écran | `claude/wip-population-screen` | Dix points du juge corrigés | Coller cinq tableaux dans un vrai navigateur, mettre à jour `make-a-population.mdx`, `api-reference.mdx`, `mcp.mdx` et `design/synthetic.md`, puis le juge |
| 15 et 16, ressources minimales | aucune | Étudié (`design/lot-15.md`) | Aides au logement, RSA et prime d'activité dans un seul type, après 17, 13 et 14 |

**Suite des années** (`investment/`) :

- Contrôle de mémoire : `InvestmentRun.size()` suit d'abord 100 types de ménages. Deux tests de `tests/interfaces/test_memory_warning.py` échouent, car leur simulation tient maintenant dans 2 Go : l'agrandir. Conflit dans quatre fichiers avec `master` : `Model` n'a plus `changed` ni `limited`, prendre les énergies de `read_exactly`.
- Comparer deux simulations de pas différents : trier les années, dire celles qui manquent, comparer les mêmes. La page de résultats et le CSV ne disent pas que des années manquent.
- `api-reference.mdx` : dire que `own_electric_cars` compte ceux qui remplissent `{"car": ["electric"]}`, et que `fiscal` compte l'aide de l'État.
- Avec `owned`, un logement au fioul qui choisit d'un coup « chaudière à gaz, 10 % de gaz en moins » ne consomme aucun gaz. Aucune décision livrée ne le fait.
- Refuser une fourchette à l'envers par dixième ou par groupe, et un prix absurde.
- Mesurer la simulation des voitures avec 1, 2 et 4 fils de calcul (`OPENBLAS_NUM_THREADS`), puis fixer le nombre dans l'image et les tests.
- Depuis Python ou l'assistant, deux décisions sur le même achat comptent toutes les deux.

**Vérifier d'abord** : la première nuit des tests lents (1er janvier, 2 h 41 UTC) dans l'onglet Actions ; et les barèmes, qui changent le 1er janvier et le 1er avril 2027 (prestations, plafonds de l'Anah).

**Questions pour Lucas**, aucune ne bloque :

1. Les scripts qui téléchargent des fichiers fermés aux programmes par `robots.txt` peuvent-ils le faire quand une personne les lance ?
2. Une personne peut-elle télécharger la « Base tous salariés 2019 » de l'INSEE ?
3. Des moyennes de l'ancienne table détaillée sont dans `design/lot-10.md`, `validation/README.md` et `validation/heating_france/result.md` : les garder ? L'agent propose que oui.
4. Le lien de 0,2 entre revenu et chauffage au gaz (fourchette de 0 à 0,4) et les 19 % de ménages qui ne connaissent pas l'aide conviennent-ils ?
5. Relire ce que le site public promet, avant toute mise en ligne.
6. Le ménage des branches et du dépôt, avec ce qui reste à son choix : `design/clean-up.md`.

Les rapports complets des juges ne sont pas dans le dépôt, car ils citent des chiffres de tables non publiées. Lucas les a reçus dans la conversation du 31 décembre.

## Où en est le projet

La taxe carbone fonctionne du choix de la politique jusqu'aux résultats, à l'écran comme en Python, sur des ménages tirés de statistiques publiques ou sur la table d'un utilisateur. Le résultat est comparé à des chiffres publiés, écarts expliqués ou signalés comme inexpliqués (`_sources.md` de chaque population).

| Lot | But | État |
| --- | --- | --- |
| 0 | Travailler et vérifier entièrement dans le cloud | Fait |
| 1 | Réparer les téléchargements de données publiques | Fait |
| 2 | Comparer la taxe carbone à la loi actuelle | Fait |
| 3 | Corriger les limites connues de l'écran | Fait |
| 4 | Brancher les décisions d'investissement | Fait |
| 5 | Vérifier les images Docker | Fait |
| 5 bis | Simplifier : moins de code, moins de tests, rien en double | Fait |
| 6 | Données de chacun, populations synthétiques détaillées et tracées, résultats complets ou agrégés | Fait |
| 7 | Refaire des études à données ouvertes | Fait |
| 8 | Un écran clair pour une administration | Fait |
| 8 bis | L'écran en français et en anglais, avec un bouton | Fait |
| 9 | Une réforme fiscale hors environnement, pour valider la plateforme | Fait |
| 10 | Chèque énergie, seul ou avec une taxe carbone | Fait, avec une barre par loi remplacée dans le budget de l'État |
| 10 bis | Un seul cadre de décision : options, barrières, préférences | Fait, moteur et écran : écrire une décision, lui donner une aide, lire qui la reçoit |
| 10 ter | Fabriquer des ménages synthétiques à partir de tableaux agrégés | Chaîne, page d'aide, `fr-types-2019` refaite (200 000 ménages) et France détaillée, script seulement : fait. Fabrication depuis l'écran : voir « Reprendre ici » |
| 10 quater | Plusieurs graphiques clairs pour un même résultat | Fait : huit vues, acceptées par le juge |
| 10 quinquies | Serveur MCP, pour essayer beaucoup de combinaisons | Fait |
| 11 | Aide à l'achat d'une voiture | Fait, acceptée par le juge : 143 M€ par an pour l'État, pour 3 000 € sous le plafond (non vérifié : pas de chiffrage officiel) |
| 11 bis | Malus automobile | À modéliser sans attendre les données (décision 13), par le lot 18. Pour des chiffres français : le service de l'Agence européenne pour l'environnement était en panne les 30 et 31 décembre 2026. À réessayer |
| 12 | Aide au chauffage. L'État ne paie plus les pompes à chaleur par MaPrimeRénov' depuis le 10 décembre 2026 : les certificats des fournisseurs d'énergie les remplacent | Codé, pas encore jugé : voir « Reprendre ici » |
| 13 | Une population avec personnes, familles et foyers fiscaux | Script seulement : `fr-families-2019` n'est pas publiée (décision de Lucas). S'intègre avec le 14, en un seul commit, car les premiers commits de l'agent contiennent la table |
| 14 | Prestations familiales | Codé, à rejuger : voir « Reprendre ici » |
| 15 | Aides au logement | Étudié (`design/lot-15.md`). Avec le RSA et la prime d'activité, dans un seul type « ressources minimales », après le 14 et le 17 |
| 16 | RSA, puis prime d'activité | Étudié (`design/lot-15.md`). Avec le 15 ; l'écart aux chiffres officiels sera affiché. Une famille à la fois : lot 17 |
| 17 | Familles types : l'utilisateur décrit une famille et lit ses droits avant et après une réforme, pour toutes les prestations d'OpenFisca. Aucune population à fabriquer | Calcul accepté, écran à juger : voir « Reprendre ici » |
| 18 | **Aide ciblée générale** : qui, combien, quand, sur n'importe quelle colonne ; à recevoir ou à payer, chaque année ou à l'achat. Remplace subvention, remise, bonus-malus, malus et aide à la précarité, encore refusés | **Prioritaire.** Aide annuelle et taxe à l'achat codées, à rejuger : voir « Reprendre ici » |

Un lot marqué « Fait » l'est quand cette ligne est dans `master`.

## Décisions de Lucas

Prises le 30 décembre 2026. Elles ne sont plus à redemander.

1. **Priorité** : fiabiliser la taxe carbone (fait), puis ouvrir **toutes les politiques publiques**. D'abord l'environnement : chèque énergie, bonus-malus, aides à l'achat et à la rénovation. Ensuite les prestations : RSA, prime d'activité, aides au logement, prestations familiales.
2. **Décisions d'investissement** (véhicule, chauffage) : les brancher, de l'écran aux résultats.
3. **Publication** : l'agent ouvre et fusionne les pull requests quand les tests et le juge sont d'accord. Mettre en ligne reste un geste de Lucas (GitHub, onglet Actions, Deploy, Run workflow).
4. **Source publique introuvable** : avancer avec une hypothèse signalée comme telle à l'écran et dans le manifeste, avec sa fourchette. Jamais de valeur silencieuse.
5. **Un code auditable, simple, sans redondance.** Un test par règle, un seul chemin par calcul, aucun commentaire d'historique. Vaut pour tous les lots.
6. **Un juge allégé** : voir « Le juge ».
7. **Lot 6** : un agent Fable a conçu la méthode, un autre juge le résultat, Opus écrit le code. L'outil doit pouvoir simuler une population synthétique détaillée, même sans fichier détaillé de l'INSEE ou du SDES.
8. **Politique sans chiffrage officiel à comparer** : l'ouvrir quand même, marquée « non vérifiée » à l'écran et dans le manifeste.
9. **Langue de l'écran** : français et anglais, avec un bouton.
10. **`fr-households-2019`** : ne pas la publier. Le script suffit.
11. **Ce que l'utilisateur attend** (30 décembre 2026, « je te laisse juge ») : un seul cadre de décision qui s'applique à tout (choix du modèle, barrières, préférences) et facile à prendre en main ; un serveur MCP pour essayer beaucoup de combinaisons ; des données synthétiques sur beaucoup de dimensions ; des graphiques très clairs, avec plusieurs vues.
12. **Précisions de Lucas** (30 décembre 2026) :
    - **Décisions** : un modèle très générique. L'utilisateur définit n'importe quelle option d'investissement, une ou plusieurs, et des choix conditionnels. Le modèle est probabiliste, de type logit : une politique change des probabilités, pas des réponses.
    - **Données synthétiques** : le plus important est que les chaînes de fabrication marchent. À partir de tableaux agrégés et de quelques données, reconstituer des ménages un par un, cohérents.
    - **Limites des données** : l'outil donne des ordres de grandeur, et c'est assumé. Dire les limites une fois, à un endroit, avec une fourchette à côté du résultat. Ne pas les répéter partout. Chercher d'abord ce que les données publiques permettent déjà, et partir de la littérature.
    - **Graphiques** : nuages de points, barres groupées et empilées, distributions, tout ce qui aide à analyser.
13. **Pouvoir tout modéliser** (Lucas, 31 décembre 2026 : « pouvoir simuler des subventions ciblées qui fonctionnent, et pas forcément d'avoir les données disponibles pour toutes les politiques »). Le mécanisme passe avant les données :
    - une politique se définit par qui la reçoit, combien et quand, sur n'importe quelle colonne de la population ;
    - l'absence de données ouvertes, ou un écart avec un chiffre officiel, **ne ferme plus une politique**. Elle tourne, et l'écart connu est écrit une fois à côté du résultat ;
    - ne sont refusés que les calculs impossibles : une colonne absente, des règles qui se contredisent, un nombre qui n'a pas de sens. Le refus dit quoi ajouter ;
    - remplace la règle fixée au lot 13 (« une prestation hors tolérance reste refusée ») et l'attente de données pour les lots 11 bis et 12.
14. **Les années s'enchaînent** (Lucas, 31 décembre 2026) : les ménages investissent, la population change en N+1, on doit le voir, puis on recommence en N+2. L'utilisateur choisit le pas (tous les ans, tous les 5 ans…). La mémoire est un critère à part entière : plusieurs décisions, 200 000 ménages et des dizaines d'années doivent tenir sur un petit serveur. **Fait** : ce que possède chaque ménage chaque année (`own_…`), le pas (`step_years` : 1, 2, 5 ou 10 ans) et la mémoire, qui ne dépend plus du nombre de variantes. Le pas ne garde que moins de résultats : les ménages décident toujours chaque année, car décider une fois tous les 5 ans fait perdre un quart des voitures électriques en 2046 (`design/architecture.md`). En cours : le graphique de ce que possèdent les ménages. Revenus et nombre de ménages ne bougent pas d'une année à l'autre : à voir après.
15. **Rythme des tests** (Lucas, 31 décembre 2026 : « ok pour le nouveau rythme de tests, sans rien supprimer »). Pendant l'écriture : les tests des fichiers modifiés. À la fin d'un lot : la suite complète, une fois, sur GitHub. Chaque nuit, et dans chaque pull request qui change le code ou les données : le vrai OpenFisca, les grandes populations et `fr-types-2019` refaite depuis ses tableaux (`slow-tests.yml`). Rien n'entre dans `master` sans la suite complète et ces tests lents au vert. La France détaillée ne se refait qu'à la main : ses fichiers publics ne se téléchargent pas par programme. Mesuré ce jour-là sur GitHub : dix tests sur 1 200 prennent 7 minutes de calcul sur les 16 de la suite, répartis sur deux processus. À essayer quand les voitures tiendront dans moins de 1 Go : quatre processus.

Plus anciennes :

- Le revenu vient de sources réelles.
- Tonnes de CO2 par an partout.
- Les administrations d'abord.
- Aucune compatibilité à préserver.

L'agent décide seul de tout ce qui est réversible et le note ici. Il ne s'arrête que pour ce qui ne se défait pas : mettre en ligne, supprimer une donnée sans autre copie, engager une dépense, publier au nom de Lucas ailleurs que dans ce dépôt.

## Comment travailler seul

1. Lire `CLAUDE.md`, puis ce fichier. Prendre le premier lot qui n'est pas fait.
2. Partir de `master` à jour. Si le lot est gros, le couper en pull requests qui passent chacune les tests.
3. Écrire d'abord le test qui prouve le « Fini quand » du lot, sans mock. Puis coder.
4. Pendant l'écriture, lancer les tests des fichiers modifiés. À la fin du lot, la suite complète une fois : pousser, et GitHub la lance (ou `bash .claude/check.sh` ici). Une réponse enregistrée périmée ne se voit qu'avec le vrai OpenFisca : `slow-tests.yml` le lance dans chaque pull request qui change le code. Pousser après chaque commit : la machine cloud est effacée à la fin.
5. Faire juger par un agent neuf (règles ci-dessous). Corriger, rejuger. Après trois refus : laisser la branche poussée sans la fusionner, noter ici ce qui bloque par une pull request séparée, et passer au lot suivant.
6. Ouvrir la pull request, avec le verdict du juge dans sa description et le tableau des lots à jour dans ses fichiers. `gh pr` est refusé dans le cloud : passer par `gh api repos/reformlab/ReformLab/pulls`.
7. Avant de fusionner : `check`, `frontend`, `images` et les deux `slow` verts sur GitHub (les `slow` ne partent pas quand seuls des textes changent ; GitHub n'exige que `check` et `frontend`, le reste est à vérifier par celui qui fusionne), verdict « accepté », et aucun `push` parmi les déclencheurs de `deploy.yml` et `docs.yml` sur la branche. Sinon, fusionner mettrait en ligne. `tests/test_ci_quality_gates.py` le contrôle pour tous les workflows.

### Règles apprises en route

**Téléchargements.** Le fichier `robots.txt` de l'INSEE ferme aux programmes ses `.xls`, `.xlsx`, `.csv` et `.zip` ; ceux de data.caf.fr et de data.drees.solidarites-sante.gouv.fr ferment `/api/` et `/explore/dataset/*/download` ; celui de static.data.gouv.fr ferme `/resources`, donc aussi les copies que data.gouv.fr sert lui-même (lus le 31 décembre 2026). Des agents en ont téléchargé avant de lire cette règle. Depuis, aucun agent n'en prend de nouveau : utiliser les copies déjà là, avec leur date et leur empreinte. Le contrôle hebdomadaire des sources lit ces règles et s'y tient. **À décider par Lucas** : `examples/populations/fr_foyers_2019.py`, `census_2020_tax_households.py`, `design/lot-13/judge.py` et `design/lot-15/judge.py` (option `--download`) peuvent-ils garder ces téléchargements, quand une personne les lance à la main ? Et une personne peut-elle télécharger la *Base tous salariés* 2019 de l'INSEE (55 Mo, un `.zip`) ? Elle donnerait les mois sans salaire qu'il faut pour le RSA.

Le travail en cours de chaque agent se sauvegarde dans une branche `claude/wip-…` (accord de Lucas). Le cloud n'a pas le droit de supprimer une branche (refus 403) : celles qui ne servent plus se suppriment depuis l'ordinateur de Lucas, comme le dit `design/clean-up.md`. Aucun fichier de données tiré de `fr-households-2019`, même en moyennes, ne part dans le dépôt : ni commit, ni sauvegarde. Ne pas en ouvrir de pull request vers `master`.

**`fr-families-2019` n'est pas publiée : script seulement** (Lucas, 31 décembre 2026). Chaque ligne suit une famille du fichier du recensement de l'INSEE, avec un revenu fabriqué ; d'après le juge, 12 777 lignes sur 100 000 ne correspondent qu'à une seule famille de ce fichier, et on pourrait prendre le revenu inventé pour le vrai. Même règle que `fr-households-2019` : aucune table, ni extrait, ni moyenne, dans un commit ou une sauvegarde. La sauvegarde automatique l'avait envoyée par erreur le 31 décembre à 02:24 dans la branche publique `claude/wip-lot-13` : Lucas l'a supprimée le jour même. La table reste dans les premiers commits de la branche locale du lot 13. **Ce lot s'intègre donc en un seul commit** (`git merge --squash`), jamais avec son historique ; ses sauvegardes vont dans `claude/wip-families`.

**Une simulation faite par une version antérieure doit être relancée.** Quand ce qu'une simulation garde change de forme, augmenter `VERSION` dans `server/result_store.py` : l'écran le dit alors à l'utilisateur au lieu de lire de travers.

### Le juge

Un sous-agent qui n'a pas vu le travail se faire. Lui donner le lot tel qu'écrit ici et la branche, jamais les explications de l'auteur. Il ne modifie rien. Il doit :

- lancer lui-même les vérifications, puis essayer de faire échouer la fonction avec des cas à lui ;
- refaire à la main au moins un calcul économique, et le comparer à une source publiée ;
- chercher les valeurs sans source, les tests affaiblis ou supprimés, les textes qui promettent plus que ce qui marche ;
- répondre « accepté » ou « refusé », avec pour chaque défaut le fichier, la ligne et le moyen de le reproduire.

Il ne refuse que pour un chiffre faux, un travail perdu ou une action courante cassée, dans un usage normal. Tout le reste (cas rares, réponses artificiellement lentes, formulations) est une remarque : la corriger si c'est court, sinon la noter ici.

**Écart à la règle des trois refus, le 31 décembre 2026** : les décisions (10 bis) ont eu trois refus, puis ont été acceptées ; le chèque (10) en a eu quatre. À chaque fois, une cause nouvelle et courte. Le quatrième portait sur une ligne, un axe qui écrivait -2 Md€ pour -1,5 : le juge a donné la correction et accepté le lot avec elle, sans nouvelle lecture. Elle est faite, avec son test, et les deux simulations qu'il voulait revoir ont été regardées à l'écran.

Un juge LLM partage les angles morts de l'auteur. Pour l'économie, l'arbitre final est `tests/acceptance/test_published_figures.py`, pas son avis.

### Le cloud

- Environnement à choisir au lancement : **ReformLab** (tout internet). « Default » bloque l'INSEE, Eurostat et data.gouv.fr.
- Machine mesurée le 30 décembre 2026 : 4 cœurs, 16 Go de mémoire, 59 Go de disque libres. `check.sh full` monte à 3,5 Go de mémoire et ne consomme presque pas de disque. La limite est le temps de calcul.
- `check.sh` prend environ 4 minutes, `check.sh full` environ 7. Un seul agent à la fois le lance : deux en même temps se gênent. Les agents qui lisent ou cherchent peuvent être plusieurs.
- Un seul agent écrit dans le dossier. Pour en faire écrire deux, donner au second son propre worktree, avec ses paquets installés (environ 1,2 Go).
- Une session par lot : le contexte reste court, et ce fichier fait le lien.

## Les lots

### Lot 1. Téléchargements de données publiques (fait, puis retiré au lot 6)

Quatre sources étaient téléchargées, puis fusionnées au hasard sur un écran dédié. Aucune fusion de ces sources n'avait toutes les colonnes qu'une simulation demande : le lot 6 a retiré l'écran et ces lecteurs. Ce qu'ils ont appris sert encore :

- L'INSEE répond « erreur 500 » pour un fichier retiré : ce cas ressemble à une panne.
- Le lien du SDES porte le millésime (`millesime=2026-06`) : le changer pour lire l'édition suivante. Je n'ai pas vérifié combien de temps un millésime reste en ligne.
- Les effectifs de véhicules n'ont ni région ni âge : le fichier par commune ne les donne plus.
- Paris, Lyon et Marseille sont deux fois dans le fichier des communes de l'INSEE, en entier et par arrondissement.

### Lot 2. Comparer à la loi actuelle (fait)

L'effet d'une réforme est compté par rapport à la taxe carbone en vigueur, 44,6 €/t sans reversement (`src/reformlab/templates/carbon_tax/current_law.py`), ou par rapport à l'absence de taxe si l'utilisateur le choisit au lancement. L'écran et le manifeste disent lequel. Une année simulée sans taux est refusée : lue comme zéro, elle montrerait la fin de la taxe en vigueur. Preuve : `tests/acceptance/test_current_law.py`.

- Les hausses de l'accise sur le gaz et le fioul de chauffage depuis 2018 ne sont pas comptées : le guide officiel ne les présente pas comme un prix du carbone (`_sources.md`, Limites).
- `tests/acceptance/test_published_figures.py` demande l'absence de taxe. Ne changer ni ses montants, ni ses tolérances.

### Lot 3. Limites de l'écran (fait)

- Un lien direct (`#results/comparison`) ouvre la page demandée, dès la première visite.
- L'étape 1 montre toujours ce qui sera simulé, enregistré ou non : les politiques non enregistrées appartiennent au scénario (`unsavedPolicies`), donc cloner, rouvrir ou recommencer un scénario ne les mélange pas. Une réponse lente du serveur n'efface pas ce que l'utilisateur a changé depuis son clic (`policies-shown-are-simulated.test.tsx`). L'écran dit si elles ne sont pas enregistrées.
- Plusieurs politiques s'additionnent. Les cinq réglages « en cas de conflit » n'agissaient sur rien : ils sont retirés, et l'écran nomme les politiques qui portent sur la même chose les mêmes années.
- L'explorateur ouvre la population demandée, même si le scénario en utilise une autre.
- L'explorateur compte en ménages ou en lignes, au choix, quand le fichier a des poids.
- Un paquet de réplication refait aussi une simulation de plusieurs politiques.
- Une politique enregistrée ne contient plus le chemin de la machine.
- Le bouton « Upload » et l'écran de fusion des sources ont été refaits ou retirés au lot 6.

Epic 30, points vérifiés : « 0 rows » vient d'un fichier illisible ou vide, et la carte le dit maintenant (30.1). Un nouveau scénario s'appelle « Untitled (population) », puis prend le nom de l'ensemble de politiques dès qu'il est enregistré ou choisi ; il garde « Untitled » tant que rien n'est enregistré, faute de nom à donner (30.2). Le nom de la population n'est plus précédé de « FR » quand il ne commence pas par « France ».

Retiré : la page `live-policy-catalog` de la documentation et son exemple. Ils présentaient comme disponibles des politiques que le serveur refuse.

### Lot 4. Décisions d'investissement (fait)

Une case dans l'étape Scénario : les ménages achètent des voitures électriques et quittent le gaz et le fioul au fil des ans. Seule `fr-deciles-2017` le permet, à partir de 2023. Méthode, contrôles et limites : `_sources.md` de cette population.

- Le calcul est nouveau : `src/reformlab/investment/`, par dixième, sans tirage au sort. Les valeurs de l'ancien code n'avaient pas de source ; aucune n'est reprise.
- Chaque valeur est dans `decisions/car.json` et `decisions/heating.json`, avec sa source ou sa mention d'hypothèse. Sept hypothèses qui complètent une valeur mesurée n'ont pas de fourchette, et l'écran le dit. L'écran et le manifeste les montrent toutes. Pour changer une valeur : ce fichier, puis les tests.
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

**Contrôlé** : 18 simulations de référence, refaites sur le vrai serveur après chaque étape, donnent les mêmes lignes de résultats au chiffre près. Seule la médiane change (0,09 % au plus) : elle était approchée, elle est exacte.

**Modèle d'investissement.** Lucas : c'est un logit, donc un module à part ; tout le reste est dans le calibrage, c'est-à-dire quels paramètres on prend et ce qu'on utilise. Depuis le lot 10 bis, le modèle est dans `investment/model.py`, la lecture d'une décision et le rôle de ses valeurs dans `decision.py`, les ménages répartis entre leurs situations dans `situations.py`, le calcul dans `run.py`.

- `discrete_choice/`, `calibration/` et `vintage/` refaisaient ce logit ménage par ménage, en 7 100 lignes, avec des coûts et des valeurs sans source. Le dernier commit qui les contient est `4859c9e`.
- Repris dans `model.py` : le choix entre plusieurs options (`shares`) et les constantes calées sur des parts observées (`calibrate`). Le tirage reproductible (`draw`), qu'aucun calcul n'utilisait, est dans le commit `695dd6d`. Mêmes probabilités que l'ancien code à 10⁻¹⁵ près. Calé sur 2022 et 2023, le modèle annonce le parc électrique de 2026 (`tests/investment/`).
- À écrire quand la population portera l'âge des équipements : chaque année ils vieillissent d'un an, une part est remplacée, et seuls ceux qui remplacent ou achètent choisissent.
- Non repris, exprès : la sensibilité au coût calée sur des parts observées, qui ne la disent pas. Elle vient d'études.

**Retiré, et par quoi c'est remplacé.** Tout reste dans l'historique git.

- Registre, énumération et fichiers à part pour chaque type de politique : une classe avec son nom (`templates/schema.py`). Une réforme écrite comme différence d'une autre : `dataclasses.replace`.
- Scénarios enregistrés sur le serveur, versions de schéma, fichiers de workflow, table des versions d'OpenFisca acceptées : rien ne les lisait. L'écran garde les scénarios dans le navigateur.
- Variables OpenFisca de l'aide, du malus et du chèque énergie : montants inventés. À récrire avec un barème publié quand ces politiques seront simulées.
- Mode « replay » et avertissement « non validé » : toute simulation passe par le vrai moteur.
- Comparaisons deux à deux et classement du « meilleur » ensemble : une comparaison de deux à cinq calculs (`/api/comparison`).
- Indicateur par région, avec sa table de régions : un indicateur se groupe par une colonne des résultats. Celles de la population y sont depuis le lot 6.
- Champs du manifeste jamais remplis, journaux d'étapes : retirés. Un calcul enregistré avant s'ouvre encore ; avec décisions d'investissement, sa fourchette demande de le relancer.
- Paquet de réplication en dossier avec index : un seul fichier ZIP, refait et comparé par les tests.
- Les onze guides de `demos/` et huit documents d'architecture : `notebooks/quickstart.ipynb`, exécuté par les tests, et `design/architecture.md`.

**Changé** : un mode de redistribution inconnu est refusé, au lieu d'être ignoré ; les dixièmes sont toujours pondérés et faits année par année ; `tests/server/test_api_reference.py` compare la page publique de l'API aux vraies routes.

**Laissé exprès** : au lot 8, `utils/naming.ts` et les deux plus gros tests de l'écran (`PoliciesStageScreen`, `PortfolioCompositionPanel`).

### Lot 6. Données de chacun, et populations synthétiques (fait)

But donné par Lucas le 30 décembre 2026 : l'outil ne dépend pas des données d'entrée. Chacun peut apporter les siennes ; une population synthétique, construite à partir de statistiques publiques, permet des scénarios plausibles à ceux qui n'en ont pas. Méthode et décisions : `design/lot-6.md`.

- **Table d'un utilisateur.** Le bouton « Upload » envoie le fichier au serveur, qui le garde ou dit quoi corriger, ligne par ligne. Colonnes, unités et refus sont dans `population/table.py` ; la page publique `your-own-table.mdx` les explique. Rien n'est converti. Preuve : `tests/acceptance/test_own_table.py`.
- **Une recette par population** (`recipe.json`) : empreinte et date de chaque source, étapes, hypothèses, comparaison avec des chiffres publiés, ratés compris. L'écran la montre et le manifeste en copie les hypothèses et l'empreinte.
- **Deux populations nouvelles**, faites par des scripts (`examples/populations/`) avec les méthodes de `population/synthesis.py` : `fr-types-2019`, tirée de tableaux publiés, dans le dépôt (1 680 types au lot 6, 200 000 ménages depuis le lot 10 ter) ; `fr-households-2019`, hors du dépôt, faite ici de 485 602 lignes de l'enquête mobilité et du recensement, puis refaite sur le recensement au lot 10 ter. Total payé à 8 % sous l'estimation officielle. **Hors tolérance** : le logement (-10,2 %) et les dixièmes 9 et 10 (-18 à -25 %), non expliqués en entier.
- **Fourchette** : `sensitivity.json`, écrit par les mêmes scripts. Un facteur s'applique à tous ou par dixième.
- **Logements ramenés à 2019** : le recensement lu décrit 2021 à 2025, et le fioul reculait vite. Un facteur par énergie de chauffage, tiré du SDES, corrige le nombre de logements avant de les répartir.
- **Résultats complets ou groupés** : `keep` et `group_by`, à l'écran, en Python et par l'API. Les effets se lisent par dixième ou par une colonne de la population. Preuve : `tests/acceptance/test_groups.py`. Pour 485 602 ménages, l'ancienne France détaillée, et 10 ans : 100 à 120 Mo si on garde tout, moins de 0,2 Mo par groupes, 5 à 9 secondes dans les deux cas. La fourchette de cette simulation prend jusqu'à 35 secondes ; le serveur répond aux autres pendant ce temps.
- **Dixièmes de niveau de vie** quand la population donne `consumption_units`, de revenu sinon. L'écran dit lesquels.
- **Retirés** : l'écran de fusion des sources et ses lecteurs (INSEE, Eurostat, ADEME, SDES), les populations inventées, les badges de confiance.

**À la main de Lucas**

- Relire le texte du site public : il promettait des connecteurs et disait que les données restent sur la machine.

**Reste, sans gravité**

- Pas de fourchette quand on lit les effets par une autre colonne que le dixième : l'écran le dit.
- Les décisions n'existent que pour `fr-deciles-2017` et ne se chargent pas depuis l'écran.
- La loi actuelle est française dans le code.
- `/api/comparison` et les indicateurs `distributional` et `fiscal` ne sont plus appelés par l'écran : ils servent à l'API.
- Les seuils des avertissements (3 000 € de revenu médian, 20 000 litres) sont des garde-fous, sans source.
- Dans un CSV, une ligne vide n'est pas comptée : les numéros de ligne des refus qui suivent sont décalés d'autant.
- La fourchette va jusqu'à l'estimation officielle, dont une variante reprend le total. Que ce chiffre soit dans la fourchette ne prouve donc rien, et `_sources.md` le dit.

### Lot 7. Refaire des études à données ouvertes

Décidé par Lucas le 30 décembre 2026 : une étude dont les données ne sont pas en accès libre est inutile ici, car un écart ne prouve rien.

**Fait** : deux études, refaites par l'outil sur leurs propres données. La taxe sur le gazole en Espagne (Tomás et al. 2023, enquête de l'INE) : pertes par dixième et inégalités. Le choix du chauffage en Californie (Train et Croissant), qui valide le logit des décisions d'investissement. S'y ajoute la note de l'OFCE de janvier 2020 (176 € par ménage), comparée à des statistiques publiques. Chiffres, écarts et ce qui reste sans explication : `validation/`, une étude par dossier. Études écartées faute de données ouvertes : `design/lot-7.md`.

L'enquête espagnole (170 Mo) se télécharge : son test ne tourne que dans `check.sh full`.

### Lot 8. Un écran clair pour une administration (fait)

**Fini quand** : une personne qui ne connaît pas l'outil choisit une taxe, la lance et dit qui paie, sans aide ni mot de code.

- **Première page** : une phrase sur ce que fait l'outil, un exemple prêt à lancer, ou sa propre politique. L'exemple porte la taxe de 44,60 à 100 €/t et rend le surplus à parts égales ; l'écran dit que ce n'est pas une proposition.
- **Quatre étapes** : politique, population, lancement, résultats. Un seul bouton pour lancer, un seul endroit pour les années et les options.
- **Résultats** : une phrase répond à « qui paie ? », puis les montants, le graphique et la fourchette. Un tableau nomme la donnée derrière chaque bout de la fourchette.
- **Énergies taxées** : carburants, fioul, gaz, au choix pour chaque taxe.
- **Un résultat porte toujours les politiques et les taux qu'il a calculés**, à l'écran, dans la comparaison et dans le CSV, quel que soit le nom donné.
- **Travail non enregistré** : l'écran demande avant de le remplacer, et avant de supprimer.
- **Paquet de réplication** : il se télécharge depuis les résultats, et un test rejoue un run à partir de lui.
- **Retirés** : les politiques créées de zéro, dont le serveur ignorait des champs, la graine aléatoire à l'écran, qui ne changeait aucun résultat, et les anciennes fenêtres de réglage et de comparaison.

### Lot 8 bis. L'écran en français et en anglais

**Fini quand** : tout ce qu'on lit à l'écran change de langue avec un bouton, y compris ce que le serveur envoie (refus, recettes des populations, noms des variantes, modèles de politiques). Un test échoue si un texte manque dans l'une des deux langues.

### Lot 9. Une réforme fiscale hors environnement

Demande de Lucas : montrer que la plateforme n'est pas liée au carbone. **Fait : le calcul et l'écran sont acceptés par deux juges, avec de vrais calculs lancés depuis le navigateur** (coût en 8 à 12 s, fourchette environ 30 s plus tard). Méthode : `design/lot-9.md`.

- **La réforme** : baisse de l'impôt sur le revenu de 2020, calculée par OpenFisca sur `fr-foyers-2019` (153 761 types de foyers fiscaux faits de données ouvertes).
- **La loi est exacte** : les neuf familles du rapport du Sénat sont retrouvées à un euro près.
- **Le chiffrage est approché** : coût de 5 513 M€ pour 5 040 publiés (+9,4 %, tolérance 10 %), gagnants +6,3 %, gain moyen +1,5 %. Écrire « comparé à un chiffrage officiel, écart de 9 % », jamais « validé ».
- **Ne pas conclure** sur le niveau de l'impôt (+25 %), les hauts revenus ni les familles nombreuses. Les 82 000 perdants de la baisse de 2020, telle qu'elle a été votée, sont un artefact de la population. Avec une autre réforme, les perdants peuvent être réels : 27,5 % des foyers fiscaux perdent si le premier taux est de 12 % au lieu de 11 %.

`reform-run.json` et `reform-answers.json`, que lisent les tests de l'écran, se réenregistrent avec `REFORMLAB_RECORD=1` et le test d'intégration `reads_its_effects`.

**Fini quand** : la réforme se choisit et se lit à l'écran, dans les deux langues, avec ses écarts.

### Lots 10 et suivants. Toutes les politiques publiques

Demande de Lucas du 30 décembre 2026 : « Il faut l'ensemble des politiques publiques ». L'étude est faite : `design/lot-10.md` donne, pour chaque politique, la règle et sa source, les données ouvertes, le chiffrage officiel, la population, et le « fini quand » de chaque lot. À lire avant d'en commencer un.

- **Les cinq types décrits sans calcul** (`rebate`, `feebate`, `subsidy`, `vehicle_malus`, `energy_poverty_aid`) laissent la place à trois vrais : `energy_voucher`, `car_purchase`, `renovation_aid`. Leurs montants étaient inventés. Rendre l'argent d'une taxe existe déjà dans `carbon_tax`.
- **Chèque énergie** : deux contrôles échouent sur le prototype (2e et 3e dixièmes). Ils restent écrits comme échecs connus et se lisent à l'écran. Ne pas régler le modèle pour les faire passer.
- **Malus** : l'ouvrir « non vérifié » (décision 8), dès qu'une donnée ouverte donne les ventes par CO2 et masse. Sans elle, dire à l'écran pourquoi il manque, et ne rien inventer.
- **Mémoire** : aucune étape au-dessus de 5 Go.
- **Lot 13, ce que la population doit porter** : mois et année de naissance des enfants (la majoration des allocations familiales passe de 14 à 18 ans pour ceux nés depuis le 1er mars 2012), nombre de personnes qui travaillent, parent isolé, ressources de N-2. Prévoir la place, pour les lots 15 et 16, du loyer, de la zone, du statut du logement, de l'épargne et des revenus de chaque mois.
- **Lot 14, prêts** : allocations familiales, complément familial, rentrée scolaire, allocation de base de la Paje. Comparer aux totaux de la CNAF **avant** CRDS (`af`, `cf`, `ars`, `paje_base`) : ses fichiers comptent ainsi. Les fiches publiques et les virements aux familles sont après CRDS. En 2019, OpenFisca paie 4,31 € de trop par mois pour les enfants nés avant avril 2018 (Paje) : à corriger ou à annoncer. Compter et annoncer les familles de deux enfants jumeaux : OpenFisca semble leur retirer 76,51 € par mois à tort (lecture de l'article L. 521-3, à confirmer par la Cnaf). Soutien familial hors du lot : la pension alimentaire manque.
- **Lots 15 et 16** : simuler un mois à partir de juillet 2026, et mettre `departement_experimentation_rsa` à vrai pour tous (la loi lit les revenus d'il y a 4, 3 et 2 mois). Sans cela, la prime d'activité peut être fausse de 25 € par mois.
- **Année 2027** : ne pas la simuler avant d'avoir lu les deux lois promulguées (budget et sécurité sociale, jugées par le Conseil constitutionnel le 30 décembre 2026). OpenFisca prolonge 2026.

**Fini quand**, pour chaque politique : elle se lance de l'écran, un test sans mock compare le résultat à un chiffre officiel, ou elle est marquée « non vérifiée ».

### Lot 10 bis. Un seul cadre de décision

**Avant** : deux choix seulement (voiture électrique ou non, garder le gaz ou non), à deux options, pour dix ménages moyens. Les barrières ne sont pas séparées des préférences : tout est dans une constante calée sur les parts observées. Ni isolation, ni type de pompe à chaleur, ni locataire, ni crédit.

**Le cadre** : une décision est un ensemble d'options, chacune avec une probabilité pour chaque ménage (logit). L'utilisateur définit les options, une ou plusieurs décisions, et des choix conditionnels (« si le ménage rénove, quels travaux ? »). Toute décision se décrit par les mêmes questions. Une politique change un coût, une condition ou une barrière, donc les probabilités.

1. Qui peut choisir ? (propriétaire, plafond de revenu)
2. Quand ? (panne, renouvellement, départ d'une aide)
3. Entre quelles options ?
4. Combien coûte chacune ? (prix, aide, énergie, taxe)
5. Qu'est-ce qui l'arrête ? (crédit, copropriété, recharge, aide mal connue)
6. Que préfère-t-il, et à quel point le coût compte-t-il ?

**Étude faite** (`design/decisions.md`, essais dans `design/decisions/journal.md`). Une décision est un fichier JSON : une liste d'options, qui, quand, combien, et `only_if` pour toutes les conditions. Des panneaux solaires ont été ajoutés sans ligne de modèle. Les deux choix actuels redonnent leurs chiffres à 1e-15 près. Deux contrôles sur trois échouent, et restent des échecs visibles.

Code, une demande par étape :

1. **Fait.** Les deux choix actuels passent par le nouveau moteur, à 1e-9 près (1 706 chiffres comparés), et l'ancien code disparaît. Ensuite, le remplacement du chauffage est compté à 4,07 % par an, le chiffre publié, au lieu de 4,02 % : l'effet d'une taxe de 100 € sur les logements au gaz en 2035 passe de -0,384 à -0,389 point.
2. Le chauffage des maisons à quatre options (gaz, pompe à chaleur, bois, électrique), avec le frein du bailleur. L'effet publié de la taxe change alors : c'est dit dans la demande.
3. Une décision écrite par l'utilisateur, par fichier puis à l'écran, et les probabilités avant et après par groupe.
4. Le toit et les murs (lot 12), la voiture selon le logement (lot 11).

Reste à faire dans le moteur, après la fusion de la mémoire (`investment/`) :

- Depuis Python ou l'assistant, deux décisions sur le même achat comptent toutes les deux. À l'écran, la copie remplace l'original. Le dire dans la réponse, ou le refuser quand elles remplissent la même colonne.

Choix faits en l'absence de Lucas, à revoir s'il le souhaite : 19 % des ménages ne connaissent pas l'aide par défaut, avec 54 % à l'autre bout de la fourchette (deux questions de la même enquête) ; l'étape 2 est séparée de l'étape 1.

Les lots 11 et 12 s'écrivent dans ce cadre.

**Fini quand** : les deux choix actuels passent par ce cadre avec les mêmes résultats, un utilisateur ajoute sa propre décision, à plusieurs options et avec une condition, sans écrire de code, le résultat donne les probabilités avant et après la politique, chaque barrière a une source ou une fourchette, et l'écran la montre avec un réglage simple.

### Lot 10 ter. Fabriquer des ménages synthétiques

**Avant** : un script par population, long (370 à 670 lignes), avec trois opérations communes. Personne d'autre ne pouvait en faire une facilement.

**Le but** : décrire une population (d'où partent les ménages, quels tableaux agrégés les complètent, quels totaux respecter), et obtenir des ménages un par un, cohérents, avec leur recette. **Étude faite** (`design/synthetic.md`, prototype dans `design/synthetic/`). Des tableaux publiés seuls donnent 100 000 ménages entiers en 1,3 s, sans tirage au sort. Le même code fait l'Espagne et une France riche (département, âge, métier, étiquette énergie, patrimoine). Le danger est un lien que personne n'a donné : la recette dira de chaque paire de colonnes si elle est vue, estimée ou supposée.

Code, dans cet ordre. **Les étapes 1 à 4 sont faites.**

1. `population/pipeline/`, avec une population dont on connaît la vérité comme test.
2. `fr-types-2019` par une description, à la place de son script. Le lien entre revenu et chauffage y passe de 0 à 0,2, avec une fourchette de 0 à 0,4.
3. La France détaillée, `fr-households-2019` : 300 000 logements du recensement et 39 colonnes, par une description (`examples/populations/fr-households-2019/description.yaml`). Script seulement : `fr_households_2019.py DOSSIER FICHIERS`, 4 Go et 20 minutes, à partir de fichiers publics déjà téléchargés, qu'il nomme. Contrôles et tolérances fixés avant la première construction (`bd1dd49`) ; ceux qui échouent sont dans la recette avec leur raison. La condition d'entrée du lot 15 sur les ménages pauvres n'est pas remplie en entier. L'ancienne façon (`fr_households_steps.py`, `tax_income_of_homes.py`) est supprimée.
4. Un contrôle des sources chaque semaine, sur GitHub. Les fichiers de l'INSEE et de `static.data.gouv.fr` sont fermés aux robots : personne ne les surveille.
5. La route du serveur, puis l'écran : une population à partir de ses propres tableaux.
6. Revenu par métier, climat et altitude : les deux premiers manques. Dans la France détaillée, l'énergie du logement ne dépend donc ni de l'étiquette, ni du département : l'écran prévient.

Choix faits en l'absence de Lucas, à revoir s'il le souhaite :

- La population faite de tableaux seuls remplace `fr-types-2019` dans le dépôt : aucune ligne n'y vient d'une enquête, comme aujourd'hui.
- Le lien de 0,2 change des résultats publiés : la taxe carbone du premier dixième passe de 101 à 91 € par ménage, celle du dernier de 194 à 207 €. Il se règle dans `inputs/description.yaml`. « Budget de famille 2017 » montre que ce lien existe. Le coût des chèques d'aujourd'hui passe de 765 à 755 M€.

**Fini quand** : une nouvelle population se fait avec une description et des tableaux, sans nouveau code de méthode ; les tableaux donnés sont retrouvés, les règles de cohérence sont vérifiées ménage par ménage, et la recette dit ce qui est observé, estimé ou supposé ; un contrôle lance régulièrement les chaînes et signale une source qui a changé.

### Lot 10 quater. Des graphiques clairs

**Fait** : 8 202 valeurs recalculées par le juge, aucune différence. Jamais essayé : Firefox, Safari, un lecteur d'écran.

**Demandé** : un même résultat se lit de plusieurs façons : effet moyen en euros ou en part du revenu, gagnants et perdants, dispersion dans un groupe, évolution par année, recettes et dépenses de l'État, deux dimensions croisées. Formes : barres groupées et empilées, nuage de points (un point par ménage ou par type, taille selon le poids), distributions et déciles. Chaque vue répond à une question écrite en titre, dans les deux langues, et se télécharge en image et en CSV.

### Lot 10 quinquies. Serveur MCP

Brancher un assistant sur l'outil : lister les populations et les politiques, lancer une ou plusieurs combinaisons, lire les effets, leur fourchette et leurs limites, comparer. Il utilise l'API Python sur la machine de l'utilisateur : il n'attend pas la mise en ligne. L'accès à distance, lui, demande d'abord un accès par utilisateur.

**Fait** : un assistant neuf a répondu juste à neuf questions, dont une parmi 22 combinaisons, avec les fourchettes et les limites. Taxe carbone : 20 combinaisons en 2 s environ. Impôt sur le revenu : 35 s chacune, parce que la loi en vigueur est recalculée à chaque fois. Jamais essayé dans Claude Desktop, sur un Mac ni sous Windows : à Lucas de suivre une fois `docs/src/content/docs/mcp.mdx` sur son ordinateur. Piste pour les administrations : un fichier `.mcpb`, qui s'installe en un clic selon le guide de Claude, reste à étudier.

## Avant la première mise en ligne, avec Lucas

- Lots 1 à 5 finis, ou les restes acceptés.
- Points de sécurité : dans `SECURITE.local.md`, sur l'ordinateur de Lucas seulement, parce que le dépôt est public. Un agent cloud ne les voit pas.
- `config/deploy.yml` ajoute un volume `reformlab-saved` pour les travaux enregistrés. Les populations déposées à la main dans `/data/reformlab` ne sont plus lues : l'image contient les siennes.
- Jamais vérifiés : Kamal, les secrets, le serveur en ligne, l'accessibilité avec un lecteur d'écran.
- **Promesses du site public** (`website/src/`, relues le 31 décembre 2026), à trancher par Lucas :
  - Fausses : licence « MIT » (`Footer.astro:35`, c'est AGPL-3.0) ; résultats par région (`UseCases:23`, `HowItWorks:22`, `Features:38`) ; suivi du parc par âge et isolation (`UseCases:34`, `HowItWorks:30`, `Features:22`, `Comparison:5`, `FAQ:46`, `FAQ:80`) ; optimiseur (`HowItWorks:30`, `BeforeAfter:7`) ; résumés pour décideurs (`HowItWorks:22`) ; comparer deux empreintes de manifeste (`UseCases:39`) ; relancer un manifeste (`FAQ:71`, possible en Python seulement).
  - Trop larges : l'Europe (`Closing:21`, `Footer:17`, `Comparison:8`, `FAQ:8`, `FAQ:80`, `Layout.astro:8`), quand seule la France a des populations ; « Bring your own models » (`Comparison:9`), en écrivant du Python ; « 9 scenario combinations » (`Features:30`) : l'écran en compare 5, l'assistant 60.
  - Non vérifiées : ce qui est dit de PolicyEngine et d'EUROMOD, « Nothing like this exists in Europe » (`Comparison`), la vitesse et la mémoire (`FAQ:54`, `FAQ:58`).
  - Avec le lot 10, les textes sur les politiques simulées sont corrigés.

## Limites connues de l'économie

- Statique : consommation et revenus de l'année de la population pour toutes les années simulées, sauf la variante « réaction des ménages ».
- La fourchette montre l'effet de données différentes, une à la fois. Ce n'est pas un intervalle de confiance.
- `fr-deciles-2017` a dix ménages moyens : aucune différence à l'intérieur d'un dixième, donc pas de gagnants et de perdants au sein d'un même dixième. Les populations de 2019 en montrent.
- Hors TVA.
- Réforme de l'impôt : revenus de 2019, sans crédits d'impôt, par foyer fiscal et non par ménage.
- Une population qui décrit des personnes et des familles, et non une ligne par ménage, ne calcule que la loi en vigueur.
- Les simulations d'un ensemble de politiques enregistrées avant ces changements n'ont pas de fourchette.

## Nettoyage

Fait : BMAD, ses copies pour les autres assistants, les fiches de stories et le code web jamais affiché. Tout reste dans l'historique git (`git show 8efd8175:<chemin>`). `design/epics.md` cite encore des fiches retirées.

- **`_bmad-output/grant-applications/`** : dossier NLnet, ignoré par git. Le Mac de Lucas en a peut-être la seule copie. Ne jamais supprimer `_bmad-output/` en entier.
- `_bmad-output/{strategy,communication,presentations}/`, `ideas.md` et `project-context.md` : à garder ou non, au choix de Lucas.
- Le site public (`website/`) promet plus que l'outil ne fait : suivi des équipements par âge, aides à l'énergie, aides sociales, balayage de paramètres. Lucas veut que l'outil rattrape le site (décision 1). Son texte reste à revoir par Lucas avant la mise en ligne.

## Pièges

- Le hook Stop (`.claude/settings.json`) lance les tests du frontend dès qu'un fichier de `frontend/src` a changé sans être commité.
