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

## Aid or tax on a purchase: simulated

`aid-solar-panels` gives 1,000 EUR to each household that installs solar panels: an illustration, not the amount of an official text. An aid names a decision of households, here the example `investment/examples/solar_panels.json`, and the new values of its costs. The effect is the difference with the decision as it is today.

`bonus-malus-next-car` adds an aid to one option and a tax to another: 4,000 EUR for the electric cars of the five lowest tenths, 2,000 EUR to pay on the heavy ones. Its decision, `investment/examples/next_car.json`, is invented too. Any option of any decision takes such an aid or tax, without a change of the decision.

## Energy voucher: simulated

`energy-voucher-france` is the energy voucher (chèque énergie) in force: the scale of 2025, read on [service-public.gouv.fr](https://www.service-public.gouv.fr/particuliers/vosdroits/F33667), page checked by its authors on 17 October 2025. The rate of a year multiplies the amounts. It needs a population that says the tax income and the size of each household, such as `fr-types-2019`. The formula is in `templates/energy_voucher.py`: every household entitled to the voucher gets it.

## Targeted aid or levy: simulated

An amount that households receive or pay each year, for whom and how much you want: conditions and calculations on any column of the population. `reformlab/rules/reader.py` says how they are written. Each file is an illustration: no official text gives these aids.

| File | Who | How much |
|---|---|---|
| `aid-gas-homes` | The first three tenths, heated with gas | 200 EUR |
| `rebate-by-tenth` | Everyone | One amount for each tenth |
| `aid-falling-with-income` | Below 13,000 EUR of income by consumption unit | 300 EUR, less as income rises |
| `aid-high-energy-bills` | The first three tenths, with a high energy bill | Half of what is too high, 500 EUR at most. Some do not claim it |
| `levy-second-car` | Households with several cars, less the first two tenths | Paid by them: 50 EUR for each car after the first, 100 EUR from 2030 |
