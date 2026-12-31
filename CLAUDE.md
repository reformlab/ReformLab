# ReformLab

Turnkey microsimulation of environmental policies on public data: "given today's data, here is the effect this policy would have, and with what uncertainty". French households first, for administrations. OpenFisca computes taxes and benefits; this project does the rest.

`HANDOVER.md`, while it exists, is where to pick up the work: decisions already taken, lots in order, when each one is done, how to work and be judged without a human.

## What works

- **Carbon taxes**, alone or several together, on a table with one row per household: revenue, effect on income by tenth of households, range of sensitivity. The effect is the difference with the carbon tax in force in France, or with none if the user chooses so. A run keeps every household, or only its results by group (`indicators/groups.py`).
- **Energy voucher** (`energy_voucher`), alone or with carbon taxes: the French scale of 2025, which the user can multiply by year, or change one ceiling or amount at a time. Only for a population with `tax_income` and `tax_units`. Not verified: no official costing. Say "households entitled", with the number of vouchers really sent next to it (`design/lot-10.md`).
- **Investment decisions**, if the user turns them on: households buy electric cars and leave gas and oil over the years, a little faster with a higher tax (`investment/`). Households that burn the same energy to two digits are followed as one, unless a condition reads this energy. They decide every year; the results keep one year in 1, 2, 5 or 10 (`step_years`), with what each household owns (`own_…`). Only for a population with a folder `decisions/`: one JSON file per decision, which gives each value with its source or its range. A user or an assistant can also send a decision with a run, with any number of options and conditions: `investment/examples/solar_panels.json` is a short one.
- **Aid for a purchase** (`purchase_aid`), alone or with the others: it changes the price, the aid or a barrier of one decision, so the chance of each option. From the screen too: the aid in step 1, the decisions turned on, copied or written in step 3. The State budget counts the aid, with the part that goes at most to those who would choose the same anyway. Not verified: no official costing. `fr-types-2019` has a decision on electric cars, whose example is an aid under an income ceiling (`design/lot-10.md`, 5.9); what was checked is in `validation/README.md`.
- **Reform of the French income tax** (`tax_benefit`), alone, for 2019, computed by OpenFisca on tax households, compared with an official costing (`design/lot-9.md`). From the screen, Python and the server. The gap to the costing is shown only for the exact values of the cut of 2020: any other reform is marked not verified.
- Everything else (subsidy, rebate, feebate, vehicle malus, energy poverty aid) is refused with a reason.
- **Populations** are folders with `data.*` and `recipe.json`: sources, steps, assumptions, checks against published figures. `fr-deciles-2017` (ten average households) and `fr-types-2019` (200,000 households made from published tables only, as `inputs/description.yaml` says) are compared with published amounts, gaps included (`tests/acceptance/test_published_figures.py`). `fr-foyers-2019` holds 153,761 types of tax households. A script builds `fr-households-2019`, 300,000 homes of the census, outside the repository, from public files already downloaded. A user can also upload a table: `population/table.py` holds its columns, units and refusals. Small tables for tests are in `tests/fixtures/populations/`.
- **Results** in full or by group: a run keeps every household, or only sums by tenth and up to three columns of the population.
- **Charts**: eight views of one run, alone or beside others, each with its question in the title, its range, a CSV and an image (`design/charts.md`).
- **An assistant** such as Claude tries up to 60 combinations of policies in one call, through a local MCP server. Same functions, figures and runs as the screen. How to connect it: `docs/src/content/docs/mcp.mdx`.

## Where things are

```
src/reformlab/
  computation/   adapter to OpenFisca; household formula for carbon taxes
  data/          weights, emission factors
  population/    format of a table of households, library of populations, methods to build one; pipeline/ makes households from tables or a survey, as a YAML file says (user page: make-a-population.mdx)
  templates/     policies (carbon_tax/, energy_voucher.py and tax_benefit.py are simulated); household_policies.py: one record per type, with its formula, its law and what it collects and pays; current_law.py, sensitivity.py; portfolios, sets saved by a user; parameters.py: what a user can change in a policy, one number at a time
  investment/    decisions of households: model.py is the logit over the years, decision.py and reader.py read the JSON files, run.py compares the law and the policies, aid.py counts the aid
  orchestrator/  year by year run (the core)
  indicators/    results by group of households: effects, revenue, welfare; views.py makes the table of each chart
  governance/    manifest of each run
  interfaces/    Python API
  server/        FastAPI; mcp.py holds the tools of an assistant, reading.py what they say of a run
frontend/        React 19, TypeScript, Vite, Tailwind 4
examples/populations/  scripts that build the populations from public files
notebooks/       guide of the Python API, run by the tests
validation/      published studies done again: script, data, published figure, ours, gap
tests/acceptance the real server without mocks: the judge of what works
website/, docs/  public site and documentation (Astro)
design/          architecture.md describes the code as it is; requirements, epics and UX describe more than what works
branding/        colours and logos, used by the frontend build
```

## Commands

```bash
uv run pytest tests/investment/test_car_aid.py    # while you write: the tests of the files you change, and no others
bash .claude/check.sh                             # once, at the end of a lot; or push, and GitHub runs the same, with the build, coverage and the Docker images
bash .claude/check.sh full                        # also real OpenFisca, large populations, downloads. GitHub runs them, except the downloads, each night and in each pull request that changes code or data (slow-tests.yml)

uv sync --locked --all-extras --dev
uv run pytest -n auto                             # default suite on every core; drop -n for a single file
uv run pytest -m integration tests/computation    # real OpenFisca, slow; up to 4 GB for one test, one process per test is safer
uv run ruff check src tests && uv run mypy src
REFORMLAB_PASSWORD=x uv run uvicorn reformlab.server.app:create_app --factory   # server on :8000; without a password every login fails
uv run --extra mcp reformlab-mcp                  # MCP server, for an assistant; tests/acceptance/test_mcp.py calls it
cd frontend && npm run dev                        # screen on :5173, talks to that server
cd frontend && npm ci && npm run typecheck && npm run lint && npm test && npm run build
```

## Rules

- A feature is done when a test without a mock proves it. Check economic values, not only a status code.
- Give the public source of every economic assumption and amount. When none exists, show the value as an assumption on screen and in the manifest, with its range. Never a silent one.
- Units: emissions in tCO2 per year, `income` is disposable income before the policy, `household_weight` is the number of households a row stands for. Tenths sort households by `income / consumption_units`, or by `income` without that column. A table with `tax_parts` holds tax households, never to be called households: `income` is then the reference tax income, and tenths use `income / tax_parts`.
- An amount given between two limits is spread inside them, never put at the middle. When a policy moves a threshold, check the change it makes, not only the level.
- Runs are reproducible, and each one records its policies, data and assumptions in a manifest.
- The MCP server computes nothing and holds no rule of its own: correct the route or the engine, never only `mcp.py`. A wrong name is refused, never ignored.
- Error answers say `what`, `why` and `fix`, in words a non-developer understands.
- What a person reads is in English and in French, side by side: `Text(en, fr)` in Python (`text.py`), `{"en": ..., "fr": ...}` in data files, `frontend/src/language/en.ts` and `fr.ts` for the screen, which chooses with `say()`. A text in one language fails the checks. French keeps one word per thing: ménage, dixième, fourchette, hypothèse, énergies (fuels), simulation (a run).
- Nobody uses the product yet: simplify rather than keep compatibility.
- `master` is protected on GitHub: work on a branch and open a pull request. Merging puts nothing online: only Lucas starts the Deploy and Docs workflows, by hand.
- The repository is public: no secret, personal data or weakness of the live server in it. Such notes go in a `*.local.md` file, which git ignores.
- Error toasts only for something the user clicked; automatic loading fails silently.

## Cloud sessions

- `.claude/cloud-setup.sh` installs the packages at the start of the session.
- Choose the environment named ReformLab: it reaches the whole internet. Default blocks INSEE, Eurostat and data.gouv.fr, which only `check.sh full` needs.
- Push after each commit: the machine is erased at the end. The full suite runs on GitHub, whose machines are free: here, `check.sh` uses all 4 cores, so one agent at a time.
- Files that git ignores are not there: grant application, deployment secrets, `*.local.md`.

## Frontend traps

- `npx tsc --noEmit` checks nothing here: use `npm run typecheck`.
- To test a screen, `openApp()` of `src/__tests__/open-app.tsx` opens the whole application in front of a server played by the test: no need to imitate its context.
- vitest can fail with every test green: a `vi.mock("@/api/...")` lacks a function that the screen now calls.
- Tests that use `localStorage` clear it in `beforeEach`, never in `afterEach`: the screen still mounted can write to it again, and the next test then fails when the machine is busy.
