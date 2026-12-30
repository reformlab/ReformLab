#!/bin/bash
# Runs the checks side by side. One line per check, and the end of the log of those that fail.
#   bash .claude/check.sh         what a change must pass before each push
#   bash .claude/check.sh full    also the guides, the real OpenFisca, large populations and public downloads
case "$1" in
  "" | full) ;;
  *) echo "Unknown option '$1'. Use: bash .claude/check.sh [full]"; exit 2 ;;
esac
cd "$(dirname "$0")/.." || exit 1
logs=$(mktemp -d) || exit 1
failed=0
names=()
pids=()

start() { # name, command
  local name=$1; shift
  ( SECONDS=0; "$@" > "$logs/$name.log" 2>&1; code=$?; echo "$SECONDS" > "$logs/$name.time"; exit $code ) &
  names+=("$name"); pids+=($!)
}

finish() {
  for i in "${!pids[@]}"; do
    local name=${names[$i]}
    if wait "${pids[$i]}"; then
      echo "ok      $name ($(cat "$logs/$name.time") s)  $(grep -E '(passed|Tests ).*' "$logs/$name.log" | tail -1 | tr -s ' ')"
    else
      failed=1
      echo "FAILED  $name, full log in $logs/$name.log"
      tail -25 "$logs/$name.log"
    fi
  done
  names=(); pids=()
}

guides() {
  for guide in demos/guides/[0-9]*.py; do
    MPLBACKEND=Agg uv run python "$guide" || { echo "Failed: $guide"; return 1; }
  done
}

# The downloads mostly wait for the network: they run beside everything else.
[ "$1" = "full" ] && start downloads uv run pytest -q -m network tests/population/loaders
start ruff uv run ruff check src tests
start mypy uv run mypy src
start python uv run pytest -q -n auto
start web-types npm --prefix frontend run typecheck
start web-lint npm --prefix frontend run lint
start web-tests npm --prefix frontend test
finish

if [ "$1" = "full" ]; then
  start openfisca uv run pytest -q -n 2 -m integration tests/computation
  start guides guides
  start web-build npm --prefix frontend run build
  finish
  start large uv run pytest -q -m "scale or nightly" tests/benchmarks tests/orchestrator
  finish
fi

[ $failed = 0 ] && rm -rf "$logs" && echo "Everything passes."
exit $failed
