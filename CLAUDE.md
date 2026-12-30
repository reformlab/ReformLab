# ReformLab

Turnkey microsimulation of environmental policies on public data: "given today's data, here is the effect this policy would have, and with what uncertainty". French households first, for administrations. OpenFisca computes taxes and benefits; this project does the rest.

`HANDOVER.md`, while it exists, is where to pick up the work: decisions already taken, lots in order, when each one is done, how to work and be judged without a human.

## What works

- **Carbon taxes**, alone or several together, on a table with one row per household: revenue, effect on income by tenth of households, range of sensitivity. The effect is the difference with the carbon tax in force in France, or with none if the user chooses so.
- **Investment decisions**, if the user turns them on: households buy electric cars and leave gas and oil over the years, a little faster with a higher tax (`investment/`). Only for a population with an `investment.json`, which gives each value with its source or its range.
- Everything else (subsidy, rebate, feebate, vehicle malus, energy aid) is refused with a reason. Some OpenFisca variables for them exist in `computation/`, with invented amounts.
- `data/populations/fr-deciles-2017` is built from public statistics and reproduces a published figure (`tests/acceptance/test_published_figures.py`). The other populations are test data.

## Where things are

```
src/reformlab/
  computation/   adapter to OpenFisca; household formula for carbon taxes
  data/          populations, weights, emission factors, loaders
  templates/     policies (carbon_tax/ is the one simulated), portfolios, registry of saved work
  investment/    cars and heating systems bought: logit.py is the model, calibration.py its values, by role
  orchestrator/  year by year run (the core); discrete_choice/, vintage/, calibration/ plug into it, not used by the server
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
bash .claude/check.sh                             # before each push, about 4 minutes; GitHub adds the guides, the build, coverage and the Docker images
bash .claude/check.sh full                        # also guides, real OpenFisca, large populations, downloads

uv sync --locked --all-extras --dev
uv run pytest -n auto                             # default suite on every core; drop -n for a single file
uv run pytest -m integration tests/computation    # real OpenFisca, slow
uv run ruff check src tests && uv run mypy src
REFORMLAB_PASSWORD=x uv run uvicorn reformlab.server.app:create_app --factory   # server on :8000; without a password every login fails
cd frontend && npm run dev                        # screen on :5173, talks to that server
cd frontend && npm ci && npm run typecheck && npm run lint && npm test && npm run build
```

## Rules

- A feature is done when a test without a mock proves it. Check economic values, not only a status code.
- Give the public source of every economic assumption and amount. When none exists, show the value as an assumption on screen and in the manifest, with its range. Never a silent one.
- Units: emissions in tCO2 per year, `income` is disposable income before the policy, `household_weight` is the number of households a row stands for.
- Runs are reproducible, and each one records its policies, data and assumptions in a manifest.
- Error answers say `what`, `why` and `fix`, in words a non-developer understands.
- Nobody uses the product yet: simplify rather than keep compatibility.
- `master` is protected on GitHub: work on a branch and open a pull request. Merging puts nothing online: only Lucas starts the Deploy and Docs workflows, by hand.
- The repository is public: no secret, personal data or weakness of the live server in it. Such notes go in a `*.local.md` file, which git ignores.
- Error toasts only for something the user clicked; automatic loading fails silently.

## Cloud sessions

- `.claude/cloud-setup.sh` installs the packages at the start of the session.
- Choose the environment named ReformLab: it reaches the whole internet. Default blocks INSEE, Eurostat and data.gouv.fr, which only `check.sh full` needs.
- Push after each commit: the machine is erased at the end. One agent at a time runs `check.sh`, which uses all 4 cores.
- Files that git ignores are not there: grant application, deployment secrets, `*.local.md`.

## Frontend traps

- `npx tsc --noEmit` checks nothing here: use `npm run typecheck`.
- vitest can fail with every test green: a `vi.mock("@/api/...")` lacks a function that the screen now calls.
- Tests that use `localStorage` clear it in `beforeEach`, never in `afterEach`: the screen still mounted can write to it again, and the next test then fails when the machine is busy.
