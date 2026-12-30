#!/bin/bash
# Installs the packages when a Claude Code session starts in the cloud.
# On a computer it does nothing.
[ "$CLAUDE_CODE_REMOTE" = "true" ] || exit 0
cd "$CLAUDE_PROJECT_DIR" || exit 1
logs=$(mktemp -d)

uv sync --locked --all-extras --dev > "$logs/python.log" 2>&1 &
python=$!
(
  cd frontend || exit 1
  cmp -s package-lock.json node_modules/.installed-lock.json && exit 0
  npm ci && cp package-lock.json node_modules/.installed-lock.json
) > "$logs/web.log" 2>&1 &
web=$!

wait "$python" && echo "Python packages: installed." || echo "Python packages: FAILED, see $logs/python.log"
wait "$web" && echo "Web packages: installed." || echo "Web packages: FAILED, see $logs/web.log"
exit 0
