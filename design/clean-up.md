# Nettoyer les branches et le dépôt

Pour un agent qui travaille **sur l'ordinateur de Lucas**. Une session cloud ne peut pas supprimer une branche (GitHub lui répond 403). Lucas a demandé ce ménage le 31 décembre 2026. Quand tout est fait, supprimer ce fichier et les phrases de `HANDOVER.md` qui en parlent.

## 1. Les branches de GitHub à supprimer

Comparées le 31 décembre 2026, fichier par fichier, avec `master` et les branches gardées.

| Branche | Pourquoi |
|---|---|
| `claude/wip-decisions-code` | **La première.** Elle contient un fichier tiré de `fr-households-2019`, qui ne doit pas être publié. Son code a été remplacé |
| `cloud` | Tout est dans `master` |
| `claude/wip-lot-8bis`, `claude/wip-lot-10`, `claude/wip-mcp`, `claude/wip-openfisca`, `claude/wip-corrections-8bis`, `claude/wip-decisions-engine`, `claude/wip-synthetic-code` | Tous leurs fichiers sont dans l'historique de `master` |
| `claude/wip-lot-12` | Brouillon, remplacé par `claude/wip-heating-aid`. Seuls trois essais `draft_*.txt` n'y sont pas repris |
| `claude/wip-decisions`, `claude/wip-synthetic` | Premiers essais et journaux, remplacés par `design/decisions.md` et `design/synthetic.md` |
| `epic-24`, `epic-26` | Avril 2026. Ancien écran en cinq étapes, abandonné, et ses documents de suivi. Ce travail n'est pas dans `master` et n'y manque pas |

**À ne pas toucher** : `master`, `claude/gifted-clarke-r0ktsc`, et les autres `claude/wip-…` : elles portent le travail décrit dans `HANDOVER.md`, « Reprendre ici ».

**À demander à Lucas** : `review` et `claude/practical-goldberg-75cm6c`, le même contenu deux fois. Une autre session y a écrit des recherches sur EUROMOD et la microsimulation (`reports/`, `research_notes/`), qui ne sont nulle part ailleurs.

Le premier passage montre seulement ce qui serait supprimé. Il laisse une branche qui a bougé depuis la comparaison, ou qui a une pull request ouverte : dans ce cas, demander à Lucas.

```bash
cat > /tmp/clean-branches.sh <<'SCRIPT'
#!/usr/bin/env bash
# Without argument: show. With "delete": delete on GitHub.
git fetch --quiet --prune origin || exit 1
compared=1798711200 # 31 December 2026, 10:00 UTC
for branch in claude/wip-decisions-code cloud claude/wip-lot-8bis claude/wip-lot-10 claude/wip-mcp \
  claude/wip-openfisca claude/wip-corrections-8bis claude/wip-decisions-engine claude/wip-synthetic-code \
  claude/wip-lot-12 claude/wip-decisions claude/wip-synthetic epic-24 epic-26; do
  last=$(git log -1 --format=%ct "refs/remotes/origin/$branch" -- 2>/dev/null)
  [ -z "$last" ] && { echo "$branch: already gone"; continue; }
  [ "$last" -gt "$compared" ] && { echo "$branch: LEFT, it moved since it was compared"; continue; }
  open=$(gh api "repos/reformlab/ReformLab/pulls?state=open&head=reformlab:$branch" --jq length) || exit 1
  [ "$open" != 0 ] && { echo "$branch: LEFT, it has an open pull request"; continue; }
  if [ "$1" = delete ]; then git push --quiet origin --delete "$branch" && echo "$branch: deleted"
  else echo "$branch: would be deleted"; fi
done
SCRIPT
bash /tmp/clean-branches.sh
```

Puis, si la liste est celle du tableau :

```bash
bash /tmp/clean-branches.sh delete
```

Vérifier ce qui reste :

```bash
git ls-remote --heads origin
```

## 2. Les branches `claude/wip-…` gardées, plus tard

Supprimer une branche dès que son lot est dans `master`. `claude/wip-families` part tout de suite après son intégration, faite en un seul commit. Avant, cette commande liste les versions de fichiers que la branche est seule à avoir, comparée à `master` :

```bash
branch=claude/wip-heating-aid
git rev-list --objects origin/master | cut -d' ' -f1 | sort > /tmp/known.txt
git ls-tree -r "origin/$branch" | awk '{print $3 "\t" $4}' | sort | join -t "$(printf '\t')" -v1 - /tmp/known.txt | cut -f2
```

Une version intermédiaire d'un fichier qui est dans `master` ne compte pas. Un fichier absent de `master` est à montrer à Lucas avant de supprimer.

## 3. L'ordinateur de Lucas

Le script du point 1 n'agit que sur GitHub. Sur l'ordinateur, montrer d'abord, ne rien forcer :

```bash
git branch -vv | grep ': gone]'
```

```bash
git worktree list
```

`git branch -d` (jamais `-D`) refuse une branche dont le travail n'est pas fusionné : la laisser, et le dire à Lucas. `demos/`, s'il est là, n'est pas dans git : montrer ce qu'il contient avant d'y toucher. **Ne jamais supprimer `_bmad-output/` en entier**, ni `git clean -x` : le dossier de subvention et les notes `*.local.md` n'existent que là.

## 4. Dans le dépôt

**Retirés avec ce document**, encore lisibles avec `git show f39ca73:<chemin>` :

- `design/decisions/proto/` et `design/decisions/files/` : le prototype des décisions, remplacé par `src/reformlab/investment/`. Il lisait l'ancienne table `fr-households-2019`, refaite depuis. Ses contrôles, ratés compris, restent dans `design/decisions/journal.md`.
- `scripts/` : `add-spdx-headers.py`, déjà passé, et `check_ai_usage.py`, qui ne concerne pas le projet. Rien ne les appelait. `.gitignore` cite déjà `scripts/` : une copie locale peut contenir d'autres fichiers, les montrer à Lucas.

**Vérifié, rien à retirer** : aucune fonction Python sans usage (`vulture`), aucun fichier ni paquet de l'écran inutile (`knip`).

**Au choix de Lucas**, rien ne s'en sert dans le code :

- `_bmad-output/{strategy,communication,presentations}/`, `ideas.md`, `project-context.md` (environ 330 ko, février à avril 2026).
- `design/prd.md`, `design/epics.md`, `design/ux-design-specification.md` (environ 250 ko) : ce qui était voulu au printemps, plus que ce qui existe. `design/architecture.md` et `CLAUDE.md` les citent.
- `website/public/logo-reform-lab.svg` : aucune page ne l'utilise, mais il est peut-être lié de l'extérieur.
- `HANDOVER.md` : les sections des lots faits peuvent partir une fois les derniers lots fusionnés.

## Ce que cela n'efface pas

GitHub garde un moment les anciens commits, lisibles par qui connaît leur identifiant. Pour les effacer tout de suite, seul Lucas peut le demander au support de GitHub. Ne pas écrire ces identifiants dans le dépôt.
