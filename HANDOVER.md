# Handover ReformLab

État au 30 décembre 2026. Fichier de travail : à supprimer une fois le nettoyage fait.

**En cas de contradiction, ce fichier prime sur `design/` et `sprint-status.yaml`**, qui décrivent plus que ce qui marche.

## L'essentiel

La taxe carbone fonctionne du choix de la politique jusqu'aux résultats, à l'écran comme en Python, sur des ménages tirés de statistiques publiques. Le résultat retrouve des chiffres publiés, écarts expliqués ou signalés comme inexpliqués (`data/populations/fr-deciles-2017/_sources.md`).

**Rien n'est commité ni poussé.** Le travail part du commit `8efd8175`.

| Étape | État |
| --- | --- |
| 1. Une vraie simulation | Fait |
| 2. Un résultat crédible | Fait, relu par un juge indépendant |
| 3. CI bloquante et lancement depuis l'écran | Fait, relu deux fois ; CI jamais exécutée sur GitHub |
| 4. Nettoyage | Préparé, suppressions en attente de l'accord de Lucas |
| 5. Epic 30 (`design/epics.md`), interface seulement | Pas commencé |

## Ce que Lucas doit décider

1. **Commiter ?** Un commit sur `master` ne déploie rien ; c'est le push qui déploie. Il y a de nouveaux fichiers : `git add -A`, pas seulement `git commit -a`.
2. **Supprimer l'ancienne méthode et le code mort ?** Liste plus bas.
3. **Décisions d'investissement** (véhicule, chauffage) : le calcul existe, mais le serveur ne l'a jamais utilisé. Les réglages ont été retirés de l'écran. Les brancher, ou supprimer aussi leur code ?
4. **Prochaine politique après la taxe carbone ?** Chacune demande des paramètres sourcés, pas les montants actuels.

## Décisions prises

- Le revenu vient de sources réelles. Les autres populations fournies ne sont que des données de test.
- Tonnes de CO2 par an partout.
- Les administrations d'abord.
- Retrait de BMAD à l'étape 4, en gardant les documents utiles.
- Travail direct sur `master`, aucune compatibilité à préserver.

## Nettoyage restant

Déjà déplacés : `branding/` (sert au build du frontend) et `design/` (PRD, architecture, UX, guides, epics).

**Commiter d'abord** : git refuse sinon, et `sprint-status.yaml` contient des changements de Lucas sur l'epic 30 qui ne sont pas encore dans git.

**1. Ancienne méthode.** Tout est dans l'historique git, donc récupérable.

```bash
git rm -r -q _bmad .agents .gemini .opencode .claude/skills bmad-assist.yaml bmad-assist-anthropic.yaml bmad-assist-zai.yaml _bmad-output/implementation-artifacts _bmad-output/planning-artifacts _bmad-output/archive tests/test_overnight_build.sh data/populations/fr-synthetic-2024/data.parquet.bak
```

Cette commande enlève aussi `tests/test_overnight_build.sh` et la sauvegarde `data.parquet.bak`, qui ne servent plus. Il restera des fichiers ignorés par git dans ces dossiers (dont des scripts BMAD, absents de l'historique mais publiés par leur auteur), à effacer à la main. Retirer ensuite les lignes BMAD de `.gitignore`, `CLAUDE.md` et `.vscode/tasks.json`.

**Ne jamais supprimer `_bmad-output/` en entier** : `_bmad-output/grant-applications/` (dossier NLnet, 10 fichiers) est ignoré par git, et ce Mac en a peut-être la seule copie. `strategy/`, `communication/`, `presentations/` et `ideas.md` ne relèvent pas de la méthode : à garder ou non, au choix de Lucas.

**2. Code web jamais affiché** : 36 fichiers (environ 4 300 lignes) et leurs 14 fichiers de tests. Essayé sur une copie : le site se construit et les 879 tests restants passent. La liste comprend les réglages des décisions d'investissement (`InvestmentDecisions*`, `TechnologyStep`, `technology-sets`) : les retirer de la commande si la décision 3 est de les brancher.

```bash
cd frontend/src
git rm -q api/{exogenous,technology-sets}.ts \
  components/comparison/{DetailPanel,DimensionRegistry,ExecutionMatrix,ExogenousDimension,FiscalTab,WelfareTab}.tsx components/comparison/index.ts \
  components/comparison/__tests__/{DimensionRegistry.test.ts,ExecutionMatrix.test.tsx} \
  components/engine/{CalibrationPanel,InvestmentDecisionsAccordion,InvestmentDecisionsWizard,TechnologyStep}.tsx \
  components/engine/__tests__/{InvestmentDecisionsWizard,TechnologyStep}.test.tsx \
  components/population/PopulationComparisonView.tsx \
  components/screens/{AssumptionsReview,Configuration,ParameterEditing,PopulationSelection,TemplateSelection}Screen.tsx \
  components/screens/__tests__/ConfigurationScreen.test.tsx \
  components/simulation/{CrossMetricPanel,DistributionalChart,ModelConfigStepper,MultiRunChart,PopulationDistributionChart,ScenarioCard,SelectionGrid,SummaryStatCard}.tsx \
  components/simulation/__tests__/{CrossMetricPanel,DistributionalChart,ModelConfigStepper,MultiRunChart,PopulationDistributionChart,ScenarioCard,SelectionGrid}.test.tsx \
  components/ui/{card,dialog,sheet,switch,table}.tsx \
  hooks/{useExecutionMatrix,usePortfolioCloneDialog,usePortfolioLoadDialog,usePortfolioSaveDialog}.ts \
  hooks/__tests__/usePortfolioSaveDialog.nameFreeze.test.ts \
  __tests__/workflows/investment-decisions-journey.test.tsx
```

Il reste ensuite des fonctions d'`api/`, des parties d'`AppContext.tsx` et des données de `data/mock-data.ts` sans usage.

**3. Python atteint ni par le serveur ni par l'API Python** : `calibration/` (environ 2 100 lignes) et `templates/{feebate,rebate,subsidy}/`. Des tests et le guide 10 de `demos/` les utilisent : à retirer avec eux. À garder si l'une de ces politiques est la prochaine.

**4. Restes locaux ignorés par git** : `logs/`, `scratch/`, `dist/`, `site/`, dossiers vides `frontend/frontend/` et `frontend/data/`.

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

## Avant le premier déploiement

Un push sur `master` déploie, une fois les tests passés.

- **L'image Docker n'a jamais été construite.** Docker était arrêté. Vérifier la construction en arm64, le démarrage, et que le serveur peut écrire dans `/home/appuser/.reformlab`.
- `config/deploy.yml` ajoute un volume `reformlab-saved` pour les travaux enregistrés. Les populations déposées à la main dans `/data/reformlab` ne sont plus lues : l'image contient les siennes.
- Points de sécurité à régler : dans `SECURITE.local.md`, hors de git parce que le dépôt est public.

## Non vérifié

- GitHub Actions, Kamal, les secrets et le serveur en ligne.
- Le chargement de sources externes (INSEE, SDES, ADEME) : `_bmad-output/ideas.md` signale des chargeurs cassés.
- L'accessibilité avec un lecteur d'écran.

## Pièges

- `npx tsc --noEmit` ne vérifie rien ici : utiliser `npm run typecheck`.
- Les guides de `demos/` ouvrent des fenêtres et attendent qu'on les ferme : lancer avec `MPLBACKEND=Agg`.
- Le hook Stop (`.claude/settings.json`) lance les tests du frontend dès qu'un fichier de `frontend/src` change.
