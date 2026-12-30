# Policies shipped with ReformLab

One YAML file per policy, in the folder of its type. `load_template("carbon-tax-flat-lump-sum-dividend")` reads one.

## Carbon taxes: simulated

All cover motor fuels, heating oil and natural gas. The rate of 2026 is the one in force in France since 2018, 44.60 EUR per tonne of CO2 ([guide 2026 of the ministry of ecology on energy taxation](https://www.ecologie.gouv.fr/sites/default/files/documents/Guide%202026%20sur%20fiscalit%C3%A9%20des%20%C3%A9nergies%202026.pdf), page 9). The rates of later years, and the weights by tenth of income, are illustrations: no official text gives them.

| File | Rate | What is done with the revenue |
|---|---|---|
| `carbon-tax-flat-no-redistribution` | Same for all | Kept by the State |
| `carbon-tax-flat-lump-sum-dividend` | Same for all | Same amount for each household |
| `carbon-tax-flat-progressive-dividend` | Same for all | More for low incomes |
| `carbon-tax-progressive-no-redistribution` | Higher for high incomes | Kept by the State |
| `carbon-tax-progressive-progressive-dividend` | Higher for high incomes | More for low incomes |

The formula is in `templates/carbon_tax/compute.py`, and the emission factors with their sources in `data/emission_factors.py`.

## Other types: described, not simulated

`subsidy`, `rebate`, `feebate`, `vehicle_malus` and `energy_poverty_aid` have values and no simulation. The server refuses them, because their amounts have no public source yet. Do not quote them.
