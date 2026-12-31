# Supprimer les branches qui ne servent plus

Pour un agent qui travaille **sur l'ordinateur de Lucas**. Une session cloud ne peut pas supprimer une branche (GitHub lui répond 403). Lucas a demandé ce nettoyage le 31 décembre 2026. Supprimer ce fichier, et la phrase de `HANDOVER.md` qui en parle, quand c'est fait.

## À supprimer

Comparées le 31 décembre 2026, fichier par fichier, avec `master` et les branches gardées.

| Branche | Pourquoi |
|---|---|
| `claude/wip-decisions-code` | **La première.** Elle contient un fichier tiré de `fr-households-2019`, qui ne doit pas être publié. Son code a été remplacé |
| `cloud` | Tout est dans `master` |
| `claude/wip-lot-8bis`, `claude/wip-lot-10`, `claude/wip-mcp`, `claude/wip-openfisca`, `claude/wip-corrections-8bis` | Tous leurs fichiers existent dans une branche gardée |
| `claude/wip-decisions`, `claude/wip-synthetic` | Premiers essais et journaux, remplacés par `design/decisions.md` et `design/synthetic.md` |
| `epic-24`, `epic-26` | Avril 2026. Ancien écran en cinq étapes, abandonné, et ses documents de suivi. Ce travail n'est pas dans `master` et n'y manque pas |

## À ne pas toucher

`master`, `claude/gifted-clarke-r0ktsc`, et toute autre branche `claude/wip-…` : des agents y sauvegardent leur travail.

## Comment faire

Le premier passage montre seulement ce qui serait supprimé. Il laisse une branche qui a bougé depuis la comparaison, ou qui a une pull request ouverte : dans ce cas, demander à Lucas.

```bash
cat > /tmp/clean-branches.sh <<'SCRIPT'
#!/usr/bin/env bash
# Without argument: show. With "delete": delete on GitHub.
git fetch --quiet --prune origin || exit 1
compared=1798704000 # 31 December 2026, 08:00 UTC
for branch in claude/wip-decisions-code cloud claude/wip-lot-8bis claude/wip-lot-10 claude/wip-mcp \
  claude/wip-openfisca claude/wip-corrections-8bis claude/wip-decisions claude/wip-synthetic epic-24 epic-26; do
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

Le script n'agit que sur GitHub. Une copie locale d'une de ces branches peut avoir un travail jamais envoyé : la laisser, et le dire à Lucas.

## Plus tard, pour les autres branches `claude/wip-…`

Une branche peut partir quand son lot est « Fait » dans le tableau de `HANDOVER.md` **sur `master`**, et que cette commande n'affiche aucun fichier utile. Elle liste les versions de fichiers que la branche est seule à avoir, comparée à `master` :

```bash
branch=claude/wip-lot-9
git rev-list --objects origin/master | cut -d' ' -f1 | sort > /tmp/known.txt
git ls-tree -r "origin/$branch" | awk '{print $3 "\t" $4}' | sort | join -t "$(printf '\t')" -v1 - /tmp/known.txt | cut -f2
```

Une version intermédiaire d'un fichier qui est dans `master` ne compte pas. Un fichier absent de `master` est à montrer à Lucas avant de supprimer.

## Ce que cela n'efface pas

GitHub garde un moment les anciens commits, lisibles par qui connaît leur identifiant. Pour les effacer tout de suite, seul Lucas peut le demander au support de GitHub. Ne pas écrire ces identifiants dans le dépôt.
