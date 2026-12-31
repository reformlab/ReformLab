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

## Income tax: simulated with OpenFisca

`income-tax-cut-2020` is the cut of the finance law for 2020, on the incomes of 2019. It needs a population of tax households, such as `fr-foyers-2019`, and is simulated alone. `templates/tax_benefit.py` lists the parameters that a user can change, with their unit and bounds. The bounds are ours, without a source. `official_cost` gives what the State expected the reform to cost: results are compared with it, as long as the values are those of the file.

## Family benefits: simulated with OpenFisca

`family-allowances-same-for-all` pays the allocations familiales in full whatever the income, with the law of 2019: an illustration, without an official text or costing. It needs a table of families with children that the user brings: on `fr-families-2019`, built by a script of `examples/populations/`, the four benefits are too far from the published ones, and any reform is refused. It is simulated alone. `templates/family_benefits.py` lists the parameters that a user can change. The bounds are ours, without a source.

## Aid for a purchase: simulated

`aid-solar-panels` gives 1,000 EUR to each household that installs solar panels: an illustration, not the amount of an official text. An aid names a decision of households, here the example `investment/examples/solar_panels.json`, and the new values of its costs. The effect is the difference with the decision as it is today.

## Energy voucher: simulated

`energy-voucher-france` is the energy voucher (chèque énergie) in force: the scale of 2025, read on [service-public.gouv.fr](https://www.service-public.gouv.fr/particuliers/vosdroits/F33667), page checked by its authors on 17 October 2025. The rate of a year multiplies the amounts. It needs a population that says the tax income and the size of each household, such as `fr-types-2019`. The formula is in `templates/energy_voucher.py`: every household entitled to the voucher gets it.
