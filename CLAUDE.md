# ReformLab

Turnkey microsimulation of environmental policies on public data: "given today's data, here is the effect this policy would have, and with what uncertainty". French households first, for administrations. OpenFisca computes taxes and benefits; this project does the rest.

`HANDOVER.md`, while it exists, says what was decided, what is left to do and what is known to be wrong.

## What works

- **Carbon taxes**, alone or several together, on a table with one row per household: revenue, effect on income by tenth of households, range of sensitivity.
- Everything else (subsidy, rebate, feebate, vehicle malus, energy aid) is refused with a reason. Some OpenFisca variables for them exist in `computation/`, with invented amounts.
- `data/populations/fr-deciles-2017` is built from public statistics and reproduces a published figure (`tests/acceptance/test_published_figures.py`). The other populations are test data.

## Where things are

```
src/reformlab/
  computation/   adapter to OpenFisca; household formula for carbon taxes
  data/          populations, weights, emission factors, loaders
  templates/     policies (carbon_tax/ is the one simulated), portfolios, registry of saved work
  orchestrator/  year by year run (the core); discrete_choice/, vintage/, calibration/ plug into it
  indicators/    effects by tenth, revenue, welfare
  governance/    manifest of each run
  interfaces/    Python API
  server/        FastAPI
frontend/        React 19, TypeScript, Vite, Tailwind 4
tests/acceptance the real server without mocks: the judge of what works
website/, docs/  public site and documentation (Astro)
design/          product requirements, architecture, UX, guides: they describe more than what works
branding/        colours and logos, used by the frontend build
```

## Commands

```bash
uv sync --locked --all-extras --dev
uv run pytest                                     # default suite
uv run pytest -m integration tests/computation    # real OpenFisca, slow
uv run ruff check src tests && uv run mypy src
cd frontend && npm ci && npm run typecheck && npm run lint && npm test && npm run build
```

## Rules

- A feature is done when a test without a mock proves it. Check economic values, not only a status code.
- Never invent an economic assumption or an amount: give its source, or ask.
- Units: emissions in tCO2 per year, `income` is disposable income before the policy, `household_weight` is the number of households a row stands for.
- Runs are reproducible, and each one records its policies, data and assumptions in a manifest.
- Error answers say `what`, `why` and `fix`, in words a non-developer understands.
- Nobody uses the product yet: simplify rather than keep compatibility.
- A push on `master` deploys once the checks pass.
- The repository is public: no secret, personal data or weakness of the live server in it. Such notes go in a `*.local.md` file, which git ignores.
- Error toasts only for something the user clicked; automatic loading fails silently.

## Cloud sessions

- `.claude/cloud-setup.sh` installs the packages at the start of the session.
- Work on a branch and open a pull request. Never push to `master` from the cloud.
- The tests need no outside site. Public data does: `www.insee.fr`, `ec.europa.eu` and `www.data.gouv.fr` must be allowed in the environment.
- Files that git ignores are not there: grant application, deployment secrets, `*.local.md`.

## Frontend traps

- `npx tsc --noEmit` checks nothing here: use `npm run typecheck`.
- vitest can fail with every test green: a `vi.mock("@/api/...")` lacks a function that the screen now calls.
- Tests of the first launch must call `localStorage.clear()` in `beforeEach`.
