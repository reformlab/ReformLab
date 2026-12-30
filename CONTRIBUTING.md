# Contributing to ReformLab

## Setup

```bash
git clone https://github.com/reformlab/ReformLab.git
cd ReformLab
uv sync --locked --all-extras --dev
cd frontend && npm ci
```

## Standards

All checks must pass before submitting:

```bash
uv run ruff check src/ tests/
uv run mypy src/
uv run pytest -n auto
```

```bash
cd frontend
npm run typecheck
npm run lint
npm test
```

`bash .claude/check.sh` runs all of them, with the tests on the real server.

## Submitting

1. Fork the repository
2. Create a feature branch (`git checkout -b my-feature`)
3. Make your changes
4. Ensure all checks pass (see above)
5. Open a pull request against `master`
