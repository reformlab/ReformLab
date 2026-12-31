# ReformLab

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![CI](https://github.com/reformlab/ReformLab/actions/workflows/ci.yml/badge.svg)](https://github.com/reformlab/ReformLab/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/downloads/)

Microsimulation of environmental policies on public data, built on [OpenFisca](https://openfisca.org).

## What it does

ReformLab says what an environmental policy would change for households, from public data: who pays, who gains, what the State collects, and how sure these figures are. OpenFisca computes taxes and benefits; ReformLab brings the households, the years, the comparison with the law in force, the indicators, and a record of everything a result depends on.

## Quick start

```bash
git clone https://github.com/reformlab/ReformLab.git
cd ReformLab
uv sync --all-extras --dev
uv run pytest -n auto
```

To open the app, start the server, then the screen in a second terminal:

```bash
REFORMLAB_PASSWORD=local uv run uvicorn reformlab.server.app:create_app --factory
```

```bash
cd frontend && npm ci && npm run dev
```

The first page offers two ways in: an example, a higher carbon tax paid back in equal parts to French households built from public INSEE and SDES statistics (`data/populations/fr-types-2019`), or your own policy.

## What works today

Carbon taxes are simulated, alone or several together, with or without a dividend, on French households. So are the energy voucher (chèque énergie), alone or with carbon taxes, with its amounts and its ceilings, and a reform of the French income tax, alone, on the tax households of 2019. A reform of French family benefits runs on a table of families: yours, or the one that a script builds from public data, where [the money paid is 10 to 29 % too low](validation/family_benefits_2019/result.md). Results show the revenue, the change in household income by tenth of households, and how far they move when a documented input changes. An aid for a purchase, such as solar panels or an electric car, changes what households choose. Nothing else is simulated: no vehicle malus, no rebate, no aid against energy poverty.

Households can also buy electric cars and leave gas and oil over the years, a little faster with a higher tax. This option is off by default, and each of its values has its source or its range.

You can also use [your own table of households](docs/src/content/docs/your-own-table.mdx), in CSV or Parquet. The app checks it, and says what to correct.

## Use it

- **On screen**, in four steps: policy, population, run, results.
- **From Python**: [`notebooks/quickstart.ipynb`](notebooks/quickstart.ipynb) goes from a policy to a result that someone else can check.
- **Over HTTP**: the screen calls a FastAPI server that other programs can call too. See [the API reference](docs/src/content/docs/api-reference.mdx).
- **With an assistant**: Claude, or another one that speaks MCP, tries up to 60 combinations of policies in one call on your computer, and explains the results with their range and their limits. See [how to connect it](docs/src/content/docs/mcp.mdx).

## Read the code

[`design/architecture.md`](design/architecture.md) follows one run from the screen to the results, says what each package does, and how to add a policy, a population or an indicator.

## Live services

| Service | URL | Description |
| --- | --- | --- |
| Website | <https://reform-lab.eu> | Public website |
| App | <https://app.reform-lab.eu> | Simulation frontend |
| API | <https://api.reform-lab.eu> | FastAPI backend |
| Logs | <https://logs.reform-lab.eu> | Container log viewer (Dozzle) |
| Monitor | <https://monitor.reform-lab.eu> | System metrics dashboard (Glances) |

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE).

## Citation

If you use ReformLab in academic work, please cite it using the metadata in [CITATION.cff](CITATION.cff).
