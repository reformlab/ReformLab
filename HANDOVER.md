# Handover ReformLab

État au 30 décembre 2026. Fichier de travail : à supprimer après le premier déploiement réussi, une fois les décisions prises.

**En cas de contradiction, ce fichier prime sur `design/`**, qui décrit plus que ce qui marche.

## L'essentiel

La taxe carbone fonctionne du choix de la politique jusqu'aux résultats, à l'écran comme en Python, sur des ménages tirés de statistiques publiques. Le résultat retrouve des chiffres publiés, écarts expliqués ou signalés comme inexpliqués (`data/populations/fr-deciles-2017/_sources.md`).

**Commité sur la branche `cloud`.** Le travail part du commit `8efd8175`. Pousser `cloud` lance les tests sur GitHub sans déployer ; seul `master` déploie.

| Étape | État |
| --- | --- |
| 1. Une vraie simulation | Fait |
| 2. Un résultat crédible | Fait, relu par un juge indépendant |
| 3. CI bloquante et lancement depuis l'écran | Fait, relu deux fois ; CI jamais exécutée sur GitHub |
| 4. Nettoyage | Fait, sauf le code qui dépend des deux décisions ci-dessous |
| 5. Epic 30 (`design/epics.md`), interface seulement | Pas commencé |

## Ce que Lucas doit décider

1. **Décisions d'investissement** (véhicule, chauffage) : le calcul existe, mais le serveur ne l'a jamais utilisé. Les réglages ont été retirés de l'écran. Les brancher, ou supprimer aussi leur code ?
2. **Prochaine politique après la taxe carbone ?** Chacune demande des paramètres sourcés, pas les montants actuels.

## Décisions prises

- Le revenu vient de sources réelles. Les autres populations fournies ne sont que des données de test.
- Tonnes de CO2 par an partout.
- Les administrations d'abord.
- Travail sur une branche, puis pull request : `master` est protégé sur GitHub depuis le 30 décembre 2026.
- Aucune compatibilité à préserver.

## Nettoyage

Fait : BMAD, ses copies pour les autres assistants, les fiches de stories et le code web jamais affiché. Tout reste dans l'historique git (`git show 8efd8175:<chemin>`). `design/epics.md` cite encore des fiches retirées.

Gardé exprès :

- **`_bmad-output/grant-applications/`** : dossier NLnet, ignoré par git. Ce Mac en a peut-être la seule copie. Ne jamais supprimer `_bmad-output/` en entier.
- `_bmad-output/{strategy,communication,presentations}/`, `ideas.md` et `project-context.md` : à garder ou non, au choix de Lucas.
- Les écrans des décisions d'investissement, jamais affichés, selon la décision 1 : `frontend/src/components/engine/{InvestmentDecisions*,TechnologyStep,CalibrationPanel}`, `ui/switch`, `api/technology-sets.ts` et leurs tests.
- `src/reformlab/calibration/` et `src/reformlab/templates/{feebate,rebate,subsidy}/`, que ni le serveur ni l'API Python n'utilisent, selon la décision 2. Des tests et le guide 10 de `demos/` s'en servent.

Quelques fonctions de `frontend/src/api/` ne servent plus qu'à des tests.

Restes locaux, hors de git : des fichiers BMAD dans `_bmad/`, `.agents/`, `.gemini/`, `.opencode/` et `.claude/skills/`, puis `logs/`, `scratch/`, `dist/`, `site/`.

## Limites connues

**Économie**

- Statique : consommation et revenus de 2017 pour toutes les années simulées, sauf la variante « réaction des ménages ».
- La fourchette montre l'effet de données différentes, une à la fois. Ce n'est pas un intervalle de confiance.
- Dix ménages moyens : aucune différence à l'intérieur d'un dixième, donc pas de gagnants et de perdants au sein d'un même dixième.
- Le point de comparaison est l'absence de toute taxe carbone, pas la loi actuelle (44,6 €/t).
- Hors TVA.
- Les variables OpenFisca de l'epic 29 (aide de 150 € sous 20 000 €, malus au-delà de 118 g/km) ont des montants inventés. Elles sont refusées au lancement.
- Une population qui décrit des personnes et des familles, et non une ligne par ménage, ne calcule que la loi en vigueur.
- L'indicateur de bien-être et `indicators/portfolio_comparison.py` restent à revoir : poids de la référence seulement pour le premier, comparaisons croisées sans signification pour le second.

**Écran**

- Une population fabriquée par fusion de sources ne peut être ni ouverte ni simulée : le serveur ne la garde pas.
- Un lien direct vers `#results/comparison` revient à `#results`.
- Une politique composée mais non enregistrée n'est pas simulée ; l'écran de lancement le dit.
- L'explorateur compte des lignes, pas des ménages pondérés ; il le dit aussi.
- Un paquet de réplication ne reproduit que la simulation d'une seule politique ; pour plusieurs, il le refuse.
- Les simulations d'un ensemble de politiques enregistrées avant ces changements n'ont pas de fourchette.

## À faire avant l'epic 30 : `DESIGN.md`

Proposé, pas commencé. `DESIGN.md` est un [format publié par Google Labs](https://github.com/google-labs-code/design.md), encore en version « alpha », qui décrit à un agent l'apparence d'un produit. L'epic 30 ne touche que l'interface : autant l'avoir avant.

1. Créer un `DESIGN.md` court à la racine, en y **déplaçant** les règles d'écran de `branding/visual-identity-guide.md` (couleurs, typographie, mise en page, graphiques, composants). Le logo, les présentations et les textes de marque restent dans le guide. Ne pas copier le fichier d'une autre marque.
2. Ajouter `.claude/rules/design.md`, limité par `paths:` à `frontend/` et `website/`, qui demande de lire `DESIGN.md`. Claude Code ne le lit pas de lui-même, et un import dans `CLAUDE.md` le chargerait à chaque session.
3. Comparer avec `branding/theme.css`, qui garde les valeurs utilisées par l'application. En cas d'écart, le montrer à Lucas, ne pas choisir.
4. Corriger l'ancienne adresse `_bmad-output/branding/visual-identity-guide.md` dans `branding/theme.css` et `design/ux-design-specification.md`.
5. Vérifier avec `npx @google/design.md lint DESIGN.md`.

L'apparence de l'application ne change pas.

## À essayer plus tard

- **Graphify** ([dépôt](https://github.com/Graphify-Labs/graphify), paquet `graphifyy`) : une carte du code que l'agent interroge. Essai prévu sur une copie de `src/`, hors du dépôt et sans `graphify install`. Poser trois questions du type « qu'est-ce qui dépend de ceci ? », avec et sans l'outil, et ne le garder que si les réponses sont nettement meilleures. Rien n'est installé.

## Avant le premier déploiement

Fusionner une pull request dans `master` déploie, une fois les tests passés.

- **L'image Docker n'a jamais été construite.** Docker était arrêté. Vérifier la construction en arm64, le démarrage, et que le serveur peut écrire dans `/home/appuser/.reformlab`.
- `config/deploy.yml` ajoute un volume `reformlab-saved` pour les travaux enregistrés. Les populations déposées à la main dans `/data/reformlab` ne sont plus lues : l'image contient les siennes.
- Points de sécurité à régler : dans `SECURITE.local.md`, hors de git parce que le dépôt est public.

## Non vérifié

- GitHub Actions, Kamal, les secrets et le serveur en ligne.
- Le chargement de sources externes (INSEE, SDES, ADEME) : `_bmad-output/ideas.md` signale des chargeurs cassés.
- L'accessibilité avec un lecteur d'écran.

## Pièges

- Les guides de `demos/` ouvrent des fenêtres et attendent qu'on les ferme : lancer avec `MPLBACKEND=Agg`.
- Le hook Stop (`.claude/settings.json`) lance les tests du frontend dès qu'un fichier de `frontend/src` change.
- L'image du frontend (`frontend/Dockerfile`) installe des paquets pour processeurs ARM : elle ne se construit sans doute pas dans une session cloud, qui est en x86.
