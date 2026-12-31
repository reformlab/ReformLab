# How ReformLab works

This page describes the code as it is. `prd.md`, `epics.md` and `ux-design-specification.md` describe what was wanted, and go further than what exists. Commands and rules are in `CLAUDE.md`.

## One run, from the screen to the results

```mermaid
flowchart LR
    Screen["Screen (frontend/)"] --> Server["server/routes/runs.py"]
    Notebook --> API
    Server --> API["interfaces/api.py"]
    API --> Loop["orchestrator/runner.py<br/>one pass per year"]
    Loop --> Engine["computation/<br/>amounts of each household"]
    Engine --> Panel["Panel: one row per household and year"]
    API --> Manifest["governance/manifest.py"]
    Panel --> Groups["Groups: one row per year, tenth and combination of columns"]
    Groups --> Indicators["indicators/"]
    Panel --> Store["server/result_store.py"]
    Groups --> Store
    Manifest --> Store
```

1. The screen sends the policies, the population, the years and the options to `POST /api/runs`.
2. `interfaces/api.py` reads the policy, loads the households and starts the loop. `run_scenario` simulates one policy, `run_policy_set` several together. A notebook calls the same functions.
3. For each year, `run_years` calls the steps in order. A step is a function `(year, state) -> state`. The first one computes the policies with the engine; the state of a year is the start of the next one.
4. The engine returns a table: income, tax, redistribution and disposable income of each household.
5. `compare_with_current_law` simulates the same households with the law in force for the types of policy of the run: the carbon tax, the energy voucher, or both. The effect of a policy is the difference. A reform of the income tax already has both: the engine computes the law of the year with and without the changes, on the same incomes.
6. The tables of all years become one panel. It also carries what the population says of each household: its weight, its consumption units and every column with 50 different values or fewer. The manifest records the policies, the SHA-256 of the data, the versions and each assumption with its source.
7. `keep_groups` adds up the households by year, tenth and the columns chosen. A run asked with `keep="groups"` then leaves its households out.
8. The server saves the groups, the panel if it is kept, and the manifest in one folder per run, with the `version` of its format: a run of an older one is refused, and has to be done again. Effects and budget are read from the groups. A median, another column or an export reads the panel.

## The screen

React, in `frontend/src`. Everything the user chooses is one object, the `Scenario` of `types/workspace.ts`: policies, population, years and options. The browser keeps it, and only the button of step 3 sends it.

| Folder | What it does | Start reading at |
|---|---|---|
| `utils/` | The rules without a screen: how a scenario changes, what prevents a run, how policies and runs are called | `scenario.ts`, `policies.ts`, `runs.ts` |
| `contexts/` | What the steps share: the scenario, the step open, the lists of the server, the run | `AppContext.tsx` |
| `components/screens/` | The first page, one file per step, and `FamiliesScreen.tsx` beside them | `RunStageScreen.tsx` |
| `components/simulation/` | Editor of the rates, effects, range and details of a run | `RunEffects.tsx`, `effects.ts` |
| `language/` | What the screen says, one file per language with the same type | `index.ts`, `en.ts`, `fr.ts` |
| `api/` | One function per route of the server | `client.ts`, `types.ts` |

- **The place is in the address**: `#population/fr-types-2019` is a step and what is open in it. The welcome page has none.
- **Example families are beside the steps.** They need neither a population nor a run: the page keeps its families and its last answer in the tab (`utils/families.ts`), asks `/api/families`, and nothing is saved on the server.
- **What is shown is what runs.** Policies travel with the run, whether they are saved or not. Before something replaces policies saved nowhere, the screen asks.
- **A run says what it computed.** Its policies and the name of its population are saved with it: titles, comparisons and exports read them there, never in the scenario on screen or in a name.
- **An answer that comes late changes nothing** if the user changed the scenario since.
- **Changing the language asks nothing from the server.** It sends every text in both, runs keep both, and the screen chooses when it draws (`say`).

## Packages

| Package | What it does | Start reading at |
|---|---|---|
| `templates/` | Policies: one class of values per type, their files, the sets saved by a user. Those computed on households are listed in `household_policies.py`, their law in force is in `current_law.py` and the range of their results in `sensitivity.py` | `schema.py`, `policy_format.py`, `household_policies.py` |
| `templates/carbon_tax/`, `templates/energy_voucher.py` | Formula of the carbon taxes, and scale and formula of the energy voucher | `compute.py` |
| `templates/purchase_aid.py` | The aids for what households buy, put together by decision for `investment/` | |
| `templates/parameters.py`, `tax_benefit.py`, `benefits.py` | What a user can change in a policy, one number at a time: the list of the income tax, and the one of the benefits, whose amounts and official texts are in `benefit_amounts.json` | |
| `computation/` | Engines. `openfisca_api_adapter.py` applies the formula of a policy to a table of households, and calls OpenFisca for the income tax. `tax_households.py` turns a table of tax households into what OpenFisca reads, `tax_sensitivity.py` gives the range. `example_families.py` computes families that a user describes, without a population or a run; `example_family_notes.py` says what their figures are worth. `openfisca_corrections.py` corrects OpenFisca where it leaves the law, for all of them | `adapter.py`, `types.py` |
| `orchestrator/` | The loop over the years and the panel | `runner.py`, `steps.py`, `panel.py` |
| `investment/` | Decisions of households over the years | `model.py`, `decision.py`, `aid.py` |
| `indicators/` | Results by group of households and the effects read from them, statistics, budget, winners and losers, and the table of each chart | `groups.py`, `tables.py`, `views.py` |
| `governance/` | Manifest, hashes, replication package, memory check | `manifest.py`, `replication.py` |
| `data/` | Weights of households, emission factors | `weights.py`, `emission_factors.py` |
| `population/` | Columns and units of a table, what is refused, the folder of each population, methods to build one. `pipeline/` makes households from tables or a survey, as a description in YAML says | `table.py`, `library.py`, `synthesis.py`, `pipeline/description.py` |
| `interfaces/` | Python API | `api.py`, `result.py` |
| `server/` | HTTP routes over the Python API, saved runs, uploaded populations, and the tools of an assistant, which call the functions of the routes | `app.py`, `routes/`, `mcp.py` |
| `visualization/` | Charts and tables for notebooks | `plotting.py` |

## Choices that hold everything together

- **The engine can be replaced.** Anything with `compute(population, policy, period)` and `version()` is an engine. Only `computation/` imports OpenFisca.
- **Inputs do not change.** Policies, populations and states are frozen dataclasses. To change one value, make a copy with `dataclasses.replace`.
- **Tables are PyArrow tables**, saved as Parquet.
- **Weights everywhere.** A row stands for `household_weight` households. Every total, mean, median and tenth uses it (`data/weights.py`).
- **Tenths are computed in one place**, `household_tenths`, on the income before any policy, within each year. Households are sorted by income divided by their consumption units when the population has them, by income when it has not, and the answers say which. Tax households are sorted by income divided by their parts.
- **The unit is read in one place**, `unit_of`: a table with `tax_parts` holds tax households. A carbon tax refuses them, a reform of the income tax refuses households, and runs of both kinds are not compared.
- **Groups hold sums, never means.** Rows of `groups.parquet` can be put together without error: the effect by tenure is a sum over the tenths. A name of the population never replaces an amount of the run: it becomes `population_<name>`, and the manifest says so.
- **Only amounts that add up are put together.** Each policy of a set is computed alone, then `add_up` adds what each one changes. A set refuses two energy vouchers, and a reform of the income tax with anything else.
- **No silent value.** An amount has a public source, or it is shown as an assumption with its range, on screen and in the manifest. A name of parameter that a policy does not have is refused, and so is a cell that breaks the rule of its column.
- **An error says `what`, `why` and `fix`.** The server refuses what it cannot simulate instead of returning zeros.
- **A run can be done again.** The same inputs give the same panel, and a replication package checks it. No policy draws at random today; a step that does would use the seed of its year, and the seed is in the manifest.

## The investment model

A decision is a JSON object: who decides, at what rate each year, between which options, at what cost. It is a file in the folder `decisions/` of a population, or a user sends it with a run. `reader.py` describes the format, and `examples/solar_panels.json` is a short one. The chance of each option is a logit, in `model.py`:

```
chance of an option = exp(value) / sum of exp(values), with value = constant + sensitivity × cost
cost = price − aid + bills of the years to come, discounted
```

What else holds a household back, such as a flat where a car is hard to charge, is written in `hurdle`, in euros: it is added to this cost, and the screen never shows it as a price.

Constants are read on observed shares, among those who decide when each decision before it has been taken once: a battery is for those who have panels. They then stay as they are. All the rest is calibration: each value of the file has its source or its range, and one of the seven roles that `decision.py` names:

| Role | What the values say |
|---|---|
| `owned` | What households own, and how much of it they replace each year |
| `chosen` | What buyers chose: this sets the constants |
| `reaction` | How buyers react to a cost: this is the sensitivity, taken from published studies only |
| `cost` | Prices, aid, bills, and what turns one unit into another |
| `barrier` | What some households leave out when they choose: a landlord does not count the bill, an aid is not known |
| `tax` | What the tax adds to the cost of a car or of heating |
| `later` | What comes after the last year observed |

Each household is split between its possible situations (`situations.py`): nobody is drawn at random. Households that the decisions cannot tell apart are followed as one, and so are those that burn the same energy to two digits, unless a condition of a decision reads this energy. This is exact when no choice counts a bill; `InvestmentRun._followed` says how close it is otherwise. Decisions are taken in the order of `order.json`, then those of the user: each one sees what the ones before it changed. `run.py` follows the same years under the law and under the policies, and gives the range from the variants of each file.

Memory does not grow with the variants, and little with the years. The model gives one year at a time and forgets it, decisions that cannot change each other are followed one after the other, and of each variant only sums by group are kept: the effects, the choices and what households own. They are computed in one pass and saved with the run (`range.json`, `choices.parquet`), for every column that can group the results: a page of results never follows households again. A run that keeps every household also has, for each one and each year, what it can expect to own on 1 January, with the policies and under the law (`own_…`, see `orchestrator/panel.py`). `governance/memory.py` counts this pass before a run.

A run can keep one year in 2, 5 or 10 (`step_years`), and always the last one. Every year is simulated all the same, for each decision and each policy, then the years between are reduced to one row of sums (`left_out`), which only totals since the first year read. Households could have chosen once in five years instead, with a rate of 1 - (1 - rate)^5: it was tried from 2026 to 2046 with a tax of 100 EUR and an aid of 3,000 EUR from the State for electric cars, on 2,500 rows of `fr-types-2019` and, for homes on gas, with the tax alone on the ten households of `fr-deciles-2017`. It gives other results.

| In 2046, with the policies | Every year | Once in 2 years | In 5 years | In 10 years |
|---|---|---|---|---|
| Electric cars, % of cars | 23.89 | 21.99 | 17.52 | 12.86 |
| Effect of the policies on them, points | +1.70 | +1.57 | +1.23 | +0.86 |
| Homes on gas, % | 22.86 | 22.87 | 22.89 | 22.91 |

Homes barely move, but almost half of the electric cars are missing with one choice in ten years: many cars are replaced within ten years, and the share that is electric rises each year (we did not check how much each of the two explains). A trial on solar panels gave a small fraction of the installations, because "nothing" then counted as the choice of the whole step. Keeping fewer results has none of these gaps.

Two kinds of policy change what is chosen: a carbon tax, through the price of energy, and a `purchase_aid`, which gives new values to a `cost` or to a `barrier` of one decision: an aid, a price, better informed households. The route of runs takes the aids out of the set and gives them to `InvestmentRun`; the other policies are computed on the table of households, with the energy that these then burn. Without a carbon tax among them, the one in force stays on both sides. A decision is off unless the user turns it on or an aid changes it.

On screen, an aid is a card of step 1 and a decision a line of step 3. Both use the same table, one block by option, which `POST /api/runs/options` fills with today's amounts. `DecisionEditor.tsx` writes the JSON object itself, and `POST /api/decisions` reads it at each change: the screen has no rule of its own, and shows each refusal beside its field, which `Refusal.where` names. A decision written there has an id of its own (`own_…`, never shown), kept in the file, the scenario and the aid. A copy fills the same column as its original and takes its place in the run, on the screen only: from Python or the assistant, both count. Drafts live in the scenario. The scenario in progress belongs to the tab; the saved ones are common to all tabs, and read again before each write. It leaves out the energy used after each option, several markets and barriers: a copy keeps them, a file can hold them.

What the policies add to the aid is counted in `aid.py`, by payer: the State, or energy suppliers with their certificates. It is what those who take an option receive, minus the same under the law, each on its own path: after some years, those who choose are not the same on both. The manifest keeps it for each decision, with its range, and with three figures: how much goes at most to households that would take the same the same year anyway, how many more take the option in the year and since the first year, and the cost of each of these. `budget` counts the part of the State beside the tax. The effect on incomes does not: it says neither the price of what is chosen, nor the aid.

## How to add something

**A type of policy.** `templates/energy_voucher.py` is the example to follow. Each amount needs a source.

1. A class with its values and its name in `templates/schema.py`. Files, saved sets and manifests then know it.
2. Its record in `POLICIES` of `templates/household_policies.py`: its name, its formula, the law in force with its source, the column that the State receives, the one that it pays to households with the name of this amount, and the inputs that change its results. The comparison with the law, the budget, the range, the refusals and the sentences of the screen read this record: none has the name of a type in it. What each policy pays to households has its own line, with its range, on the page of a run, in the comparison and for an assistant. A total follows when several policies pay. A formula is a function `(households, policy, year) -> (results, assumptions)`. A policy computed elsewhere has neither formula nor law here: it comes with its own comparison, as the reform of the income tax and the aid for a purchase do, and its record only names what it replaces. A run keeps what each law gives, `current_law_<type>`, below zero for a tax: the budget has one bar by law replaced. A law that no policy of the user is about has a bar of its own when new choices change what it takes or gives (`moved_<type>`): it is neither paid nor replaced. A type without a record is refused.
3. The text of the class says the unit, the bounds and the possible values of each value: an assistant reads it to use the policy.
4. The columns it needs from a population, in `population/table.py`.
5. An example in `templates/packs/`: the catalogue of the screen shows it.
6. What a user can change: `can_change`, a list of `Parameter` (`templates/parameters.py`), and `changes`, the new values by name, in the class. The form on screen needs no more code: `/api/templates` gives the list and `ParametersForm.tsx` draws it.
7. On screen, nothing: the names come from the record, and the sentences are composed from them. The words of a carbon tax, such as "before VAT", only show when a run has one.

```python
@dataclass(frozen=True)
class ParkingLevyParameters(PolicyParameters, policy_type="parking_levy"):
    levy: float = 50.0
```

**A population.** A folder in `data/populations/` with `data.csv` or `data.parquet`, and `recipe.json`: title, years, sources, steps, assumptions, comparison with published figures. `energy_voucher` in the recipe gives the highest ceiling that the table can answer, the columns that say nothing about who is entitled, and what a small move of a ceiling is worth. The screen shows the recipe, and the manifest of a run copies its assumptions and its SHA-256. `population/table.py` is the only list of columns, units and refusals, for shipped and uploaded tables alike. `sensitivity.json` gives other values of its uncertain inputs, as one factor or one per tenth, or names another file of the folder where the whole population is made with another assumption: this is the range on screen. `decisions/` allows investment decisions. `population/pipeline/` makes the households one by one from a description, a YAML file with its tables, and writes their recipe: see its page in `docs/`, "Make a population". A script in `examples/populations/` writes these tables from the public files, then the checks and the range: `fr_types_2019.py` is the example to follow, with the `_sources.md` of its population. `fr_households_2019.py` makes the detailed France from files that a person has downloaded, and takes from the description of `fr-types-2019` what the two share. `fr_foyers_2019.py` makes tax households with `calibrate` of `population/synthesis.py`. Three files are shared: `census_2020_tax_households.py` reads the census once, `energy_voucher_recipe.py` holds the range and the checks of the voucher, and `french_figures.py` the published figures. A check that says something about one policy only has its type in `policy`: when it fails, the results of this policy show it. A check against a figure that we calculated has `ours`: nothing then calls this figure published. `averages` in `recipe.json` says that each row is the average of many households. If it gives the SHA-256 of the data, a table changed since is refused: build the recipe again.

**A step of the yearly loop.** A function `(year, state) -> state`, given to `run_scenario(steps=...)`. It runs after the computation.

**A text that a person reads.** In English and in French: `Text(en, fr)` of `text.py` in Python, `{"en": ..., "fr": ...}` in JSON and YAML files, a line in `language/en.ts` and the same one in `language/fr.ts` for the screen. A sentence with values is a function, since the order of words differs. What programs read has one language, English: names of columns, `str(error)`. What the user wrote is never translated.

**A chart.** A function in `indicators/views.py` that returns a flat table, one line per bar, box or point, then its line in `_VIEWS`. `POST /api/views` gives it to the screen, which draws it with a component of `frontend/src/components/charts/` and computes nothing. See `charts.md`.

**An indicator.** If sums are enough, a function that takes the table of groups, as `effects` in `indicators/groups.py`: it then works for every run. Else a function in `indicators/tables.py` that takes the panel and returns an `IndicatorResult`, then a line in `SimulationResult.indicators` and in `routes/indicators.py`.

## Settings of the server

| Variable | Effect |
|---|---|
| `REFORMLAB_PASSWORD` | Password of the app. Without it every login fails |
| `REFORMLAB_ENV=dev` | Opens the interactive documentation at `/api/docs` |
| `REFORMLAB_CORS_ORIGINS` | Addresses allowed to call the API from a browser |
| `REFORMLAB_DATA_DIR` | Folder that holds `populations/`, the ones shipped |
| `REFORMLAB_UPLOADED_POPULATIONS_DIR` | Folder of the populations uploaded |
| `REFORMLAB_REGISTRY_PATH` | Folder of the policy sets saved |
| `REFORMLAB_SKIP_MEMORY_WARNING`, `REFORMLAB_MEMORY_MULTIPLIER` | Turns off or adjusts the memory check |

## A run that fails

1. Read `what`, `why` and `fix` in the answer of the server: they name the column, the year or the value refused.
2. If the message is "An internal error occurred", the log of the server has the trace.
3. A run saved is in `~/.reformlab/results/<run_id>/`: `metadata.json` has its status, its policies and the name of its population, `manifest.json` its inputs, `groups.parquet` its results by group, `panel.parquet` its rows if the run kept them, `range.json` its range once somebody has asked for it. A run that is refused leaves nothing there. `metadata.json` also has the `version` of this format. A run of an older version, or with damaged files, stays in the list with its name and its date: it can only be run again or deleted, and it never hides the others.
