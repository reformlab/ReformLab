# ReformLab: inventory of present capabilities against the basic needs of a microsimulation tool

Method: repository read only (state of the working tree on 2026-12-31). No test suite run, no web search. Paths are relative to `/home/user/ReformLab/`. Line numbers are those of the files as read; "not found in the repository" means a search of `src/reformlab/`, `data/populations/`, `examples/populations/`, `validation/` and `design/` gave nothing. Quick status per need: **covered / partly / absent** is my reading of the files, to be checked by the report writer where marked "inference".

Summary table (details and quotes below):

| Need | Status | Where |
| --- | --- | --- |
| Price elasticity of energy use | Partly: one variant of the range, never the central result | `src/reformlab/templates/sensitivity.py:189-209` |
| Erosion of the tax base | Partly: only in that variant, and through investment decisions | same; `HANDOVER.md:176` |
| Pass-through to prices | Implicit 100 %, not written as an assumption | `src/reformlab/templates/carbon_tax/compute.py:5-7, 306-322` |
| Revenue recycling | Partly: keep, equal dividend, dividend by tenth, energy voucher | `src/reformlab/templates/schema.py` (CarbonTaxParameters) |
| Effects by income tenth, winners/losers, share of income, spread inside a group | Covered | `src/reformlab/indicators/groups.py`, `views.py` |
| Gini, Palma, poverty rate, energy poverty | Absent in the product (Gini/Palma only in one validation script) | `validation/spain_diesel/study.py:147-` |
| By territory, rural/urban | Absent in shipped data; possible if the user's table has the column | `src/reformlab/orchestrator/panel.py:44-60` |
| By heating energy, household type, tenure, cars | Covered on `fr-types-2019` | columns of `data/populations/fr-types-2019/data.parquet` |
| Welfare measure (equivalent variation, surplus) | Absent: "welfare" is the change of disposable income | `src/reformlab/indicators/tables.py:193-224` |
| Ageing of data to the policy year | Absent: incomes, prices and number of households stay those of the data year | `HANDOVER.md:67, 378` |
| Weight calibration | Partly: at build time of a population only | `src/reformlab/population/synthesis.py:216` |
| Indirect effects (non-energy goods, input-output) | Absent | not found |
| VAT on the carbon tax | Absent in the central result; in the behaviour variant and in investment decisions | `compute.py:318-322`, `sensitivity.py:205`, `investment/run.py:55-58, 236` |
| Labour supply | Absent, stated | `src/reformlab/computation/tax_households.py:185-189` |
| Non-take-up | Absent in the calculation; published count shown beside | `src/reformlab/templates/energy_voucher.py:12-13, 55-64` |
| Macro feedback | Absent | not found |
| Multi-year projection | Partly: rates by year and stock of equipment; incomes and prices fixed | `HANDOVER.md:67, 378` |
| Uncertainty | Partly: range of sensitivity, one documented input at a time, not a confidence interval | `sensitivity.py:3-9` |
| Change in emissions | Absent as an output | not found |
| Investment decisions | Covered for electric cars (and gas heating on two populations), logit | `src/reformlab/investment/` |
| Tax-benefit through OpenFisca | Partly: 12 parameters of the 2019 income tax only | `src/reformlab/templates/tax_benefit.py:39-91` |

## 1. Consumption responses: is there a price elasticity in the carbon tax computation?

### Takeaway
A price elasticity exists, but only as one variant ("behavioural_response") of the sensitivity range; the central result of every run, the household panel and all charts assume unchanged energy use. Values are -0.45 (transport fuels) and -0.2 (housing energy), from one working paper, the same for every income tenth, with no short-run/long-run distinction written.

### Cited Findings
- The central formula is static: `tax = quantity x kg of CO2 per unit / 1000 x rate x (1 - exemption) x multiplier of the tenth` — [compute.py:5-7](src/reformlab/templates/carbon_tax/compute.py). The assumption recorded in every manifest is "Households burn as much energy as before within the year, whatever the tax" — [compute.py:314-317](src/reformlab/templates/carbon_tax/compute.py).
- The elasticity is a field of a sensitivity variant: `class PriceResponse: elasticity: float; price: float` ("Price elasticity of consumption, negative"; "Price per unit of the energy column, taxes included") — [sensitivity.py:34-44](src/reformlab/templates/sensitivity.py).
- How it is applied: `added_tax = (rate - variant.observed_rate) * kg / 1000 * (1 + variant.vat)`; `reaction = (1 + added_tax / response.price) ** response.elasticity`; the energy column is multiplied by this factor — [sensitivity.py:202-209](src/reformlab/templates/sensitivity.py). It is a constant-elasticity response to the gap between the simulated rate and the rate already in observed prices. The rate is the one each row really pays (`rate_paid`, with exemptions and multipliers by tenth), so the factor is computed row by row — [sensitivity.py:164-186](src/reformlab/templates/sensitivity.py).
- But the result of a variant is only kept as aggregates: `VariantResult` holds `revenue`, `mean_tax`, `mean_tax_by_decile`, `budget`, `mean_effect`, `mean_effect_by_decile` — [sensitivity.py:76-90](src/reformlab/templates/sensitivity.py). The module header: "The same simulation is run once per variant. The lowest and the highest results give a range of sensitivity." — [sensitivity.py:5-8](src/reformlab/templates/sensitivity.py).
- Project's own statement of the limit: "Statique : consommation et revenus de l'année de la population pour toutes les années simulées, sauf la variante « réaction des ménages »" — [HANDOVER.md:378](HANDOVER.md).
- Values and sources: `"observed_rate": 44.6, "vat": 0.2`, elasticity -0.45 for `energy_transport_fuel` and `energy_transport_diesel` (prices 1.507 and 1.44 EUR/l), -0.2 for `energy_heating_fuel` and `energy_natural_gas` (prices 0.931 and 0.8981) — [fr-types-2019/sensitivity.json:132-161](data/populations/fr-types-2019/sensitivity.json). Source "S10": "Douenne, document de travail FAERE 2018.10, partie 3 | Élasticités-prix de -0,45 (transport) et -0,2 (logement)" — [fr-types-2019/_sources.md:182](data/populations/fr-types-2019/_sources.md); same in [published_national.csv:32-33](data/populations/fr-deciles-2017/published_national.csv).
- The elasticities were not re-read at the source for the 2019 populations: "Non relu : les montants par dixième de S12 et les élasticités de S10, repris de `fr-deciles-2017`" — [fr-types-2019/_sources.md:185](data/populations/fr-types-2019/_sources.md).
- Not differentiated by income: one number per energy column in the JSON above; a `scale` factor can be given "one number, or ten, one per tenth", but `price_response` has one elasticity per column — [sensitivity.py:55-58](src/reformlab/templates/sensitivity.py).
- At the current rate the reaction is nil by construction: "les consommations sont celles de 2019, avec 44,6 €/t déjà dans les prix. Elle est donc nulle à ce taux. Le butane et le propane réagissent comme le fioul" — [fr-types-2019/_sources.md:128](data/populations/fr-types-2019/_sources.md).
- A user cannot choose the elasticity from the screen, and an uploaded table has none: "Depuis l'écran, on ne peut pas encore : choisir l'élasticité des ménages : elle vient du fichier `sensitivity.json` de la population, qu'une table envoyée n'a pas" — [design/lot-7.md:46-48](design/lot-7.md).
- Through the Python API a user can pass their own elasticity: the Spanish study builds `Variant("study", ..., price_response={LITRES: PriceResponse(ELASTICITY, price)})` with `PRICE_RISE, ELASTICITY = 0.087, -0.201  # section 3.1 of the study, short term` — [validation/spain_diesel/study.py:42, 135-143](validation/spain_diesel/study.py).
- In that validation the redistribution is computed without reaction: "Households do not react to the price here, so the tax and the aid are 2 % higher." — [study.py:122-125](validation/spain_diesel/study.py); "Our aid is that of the simulation where households do not react: with their reaction, it would be 2 % lower." — [validation/README.md:40](validation/README.md).
- Interaction with investment decisions is flagged as possible double counting: "La variante « réaction des ménages » (S10) s'ajoute aux achats. Une partie de cette réaction est peut-être déjà dans les achats." — [fr-deciles-2017/_sources.md:107](data/populations/fr-deciles-2017/_sources.md).
- Design position: reduced use (driving less, lower heating) is kept out of the decision framework and left to "une élasticité, dans `carbon_tax/sensitivity.py`" — [design/decisions.md:41](design/decisions.md). (The file is in fact `templates/sensitivity.py`.)

### Inferences
- Status "partly covered": the machinery (constant elasticity, per row, per energy, with VAT) exists and is validated on a Spanish study, but it is a bound of a range, not a mode of simulation. A user asking "what happens with elasticity -0.3" from the screen cannot get it.
- No cross-price elasticities, no income elasticity, no elasticity by income group or by rural/urban, no distinction between short and long run for the French values: none appears in the files read. The only "short term" label is on the Spanish value.
- The loss counted for a household under the variant is the tax paid on the reduced quantity; no welfare loss from the forgone consumption is computed (see section 4).

### Gaps
- Whether S10 (Douenne 2018) values are short-run or long-run: not written in the repository.
- A plan to make the reaction the central case or a user choice: not found in `HANDOVER.md` lots or `design/`. `design/prd.md:260-264` only says behavioural responses were "Phase 2" in the original plan, later replaced by the discrete choice model (`design/prd.md:179`).

## 2. Revenue: erosion of the tax base, pass-through to prices

### Takeaway
The central revenue is static (quantity of the data year times the rate). Erosion appears only in the behaviour variant of the range and when investment decisions are turned on. Pass-through to consumer prices is implicitly 100 % and is not listed among the assumptions; VAT on the tax and the tax paid by firms and administrations are excluded and said so.

### Cited Findings
- Revenue is the weighted sum of the static tax: `redistribution = _redistribution(policy, float(tax @ weights), deciles, weights)` — [compute.py:170-171](src/reformlab/templates/carbon_tax/compute.py).
- Under the variant, the revenue of the variant is recomputed on reduced quantities: `revenue=float(tax @ weights)` after `_apply(...)` — [sensitivity.py:279, 309](src/reformlab/templates/sensitivity.py). Example in the data notes: "Réaction des ménages au prix (S10, prix de F) | 4,80 | 164 | 91 | 207" (nil at 44.6 EUR/t) — [fr-types-2019/_sources.md:124](data/populations/fr-types-2019/_sources.md).
- Loss of other energy taxes on the litres no longer bought is not counted: "Tax paid is not the revenue of the study. Ours does not take off the tax of today that is lost on the litres no longer bought." — [validation/README.md:41](validation/README.md).
- With investment decisions, the base erodes over the years: "La recette, elle, baisse avec le parc qui brûle du carburant : 9,9 Md€ en 2035 au lieu de 11,2 en 2026" (tax of 100 EUR/t) — [HANDOVER.md:176](HANDOVER.md). The budget view has a bar `moved_<type>` for "Effect of new choices" on a law that no policy of the user is about — [household_policies.py:163-180](src/reformlab/templates/household_policies.py), [design/architecture.md:114](design/architecture.md).
- Excluded and stated: "VAT on the carbon tax is not counted, nor the tax paid by firms and administrations" — [compute.py:318-322](src/reformlab/templates/carbon_tax/compute.py). Size of the VAT omission: "Avec la TVA à 20 %, les ménages paient 224 € en moyenne au lieu de 187 €" — [fr-deciles-2017/_sources.md:7](data/populations/fr-deciles-2017/_sources.md).
- Current law is reduced to one rate: `CURRENT_LAW_RATE = 44.6`, "The rate of 2018, kept since for most products, applies to every simulated year. Not counted: the excise on heating gas went from 8.45 EUR/MWh in 2018 to 16.66 in August 2026..." — [current_law.py:25-38](src/reformlab/templates/current_law.py).
- Pass-through: a search for "pass-through"/"répercussion" in `src/`, `data/populations/`, `examples/populations/` and `validation/spain_diesel/` returned nothing. The list of assumptions written to the manifest (`income_concept`, `behavioural_response`, `not_counted`, `household_weights`, `tenths`, emission factors) has no entry on it — [compute.py:306-359](src/reformlab/templates/carbon_tax/compute.py).

### Inferences
- Full pass-through is built into the formula (households pay rate x emissions) and into the variant (`added_tax / price`). Since the project rule is "no silent value", this is an assumption that is currently silent.
- Revenue from firms, and any effect on VAT receipts or on other excise receipts, are outside the budget shown.

### Gaps
- No option to count VAT in the central result was found.

## 3. Revenue recycling

### Takeaway
A user can keep the revenue, give it back as an equal amount per household, or share it by income tenth with weights; an energy voucher can be combined with the tax. Fixed-amount transfers, transfers to a group other than a tenth, tax cuts financed by the revenue, and subsidy/rebate/feebate/malus types are not available; a general "targeted aid" (lot 18) is in progress.

### Cited Findings
- "`redistribution_type`: what is done with all the revenue of this tax. "" keeps it, "lump_sum" gives the same amount to each household, "progressive_dividend" gives more to some tenths of households. `income_weights`: only with "progressive_dividend", the weight of each tenth" — docstring of `CarbonTaxParameters` in [schema.py](src/reformlab/templates/schema.py); implementation and refusal of any other name in [compute.py:265-303](src/reformlab/templates/carbon_tax/compute.py).
- Partial recycling by stacking two taxes: "To pay back only the rise of today's tax, simulate two: the one in force, which keeps its revenue, and the rise alone, which pays it back." — same docstring.
- The dividend is per household (`shares * revenue / recipients`, weights = households), not per person or per consumption unit — [compute.py:295-303](src/reformlab/templates/carbon_tax/compute.py).
- Rates can also differ by tenth (`progressive_rate_multipliers`) and by energy (`exemptions`, `covered_categories`) — same docstring; five ready examples in `src/reformlab/templates/packs/carbon_tax/`.
- Energy voucher: French scale of 2025, a multiplier per year (0 to 10) and each ceiling or amount changeable — `EnergyVoucherParameters` in [schema.py](src/reformlab/templates/schema.py); `CEILINGS`, `AMOUNTS` in [energy_voucher.py:38-45](src/reformlab/templates/energy_voucher.py). It is not tied to the tax revenue: each policy of a set is computed alone, then added — [design/architecture.md:79](design/architecture.md).
- Not possible from the screen: "verser une aide d'un montant fixe, ou à un groupe de ménages autre qu'un dixième" — [design/lot-7.md:49](design/lot-7.md).
- Income tax reform cannot be combined: "A set refuses two energy vouchers, and a reform of the income tax with anything else." — [design/architecture.md:79](design/architecture.md).
- Refused types: "Everything else (subsidy, rebate, feebate, vehicle malus, energy poverty aid) is refused with a reason." — [CLAUDE.md](CLAUDE.md); "A type without a record is refused." — [design/architecture.md:114](design/architecture.md). Only four types have a record: `carbon_tax`, `energy_voucher`, `purchase_aid`, `tax_benefit` — [household_policies.py:87-131](src/reformlab/templates/household_policies.py).
- Planned: lot 18 "Aide ciblée générale : qui, combien, quand, sur n'importe quelle colonne ; à recevoir ou à payer, chaque année ou à l'achat. Remplace subvention, remise, bonus-malus, malus et aide à la précarité, encore refusés | Prioritaire, en cours" — [HANDOVER.md:38](HANDOVER.md); decision 13 "Pouvoir tout modéliser" — [HANDOVER.md:62-66](HANDOVER.md).

### Inferences
- Classic recycling options of the literature that are missing today: transfer per person or per consumption unit, transfer by territory or by heating energy, cut of income tax or social contributions, cut of VAT. Lot 18 would cover the targeted transfers; tax cuts as recycling are not planned in the files read.
- In the Spanish validation, the third published variant (aid to rural households) is listed in `design/lot-7.md:14` but only the two "tenths 1 to 4" and "tenths 1 to 7" variants are computed in `study.py`; consistent with no targeting by a column today.

### Gaps
- `design/lot-17.md` is cited by `HANDOVER.md:37` but is not in `design/` (not found in the repository).

## 4. Indicators

### Takeaway
Covered: mean effect in EUR and as a share of income by tenth or by any population column (up to three, two on a chart), winners and losers with mean gain and loss, dispersion inside a group, distribution of amounts, scatter, State budget, by year. Absent from the product: Gini, Palma, poverty rate, energy poverty or effort rate on energy spending, emissions, a welfare measure other than the change of disposable income.

### Cited Findings
- Table of groups: `winners`, `losers`, `gains`, `losses`, sums of each amount, by year, tenth and chosen columns; a winner/loser is a change of more than one cent — [groups.py:3-18, 50, 152-153](src/reformlab/indicators/groups.py). At most three grouping columns: `MAX_COLUMNS = 3` — [groups.py:43](src/reformlab/indicators/groups.py); a column must have 50 different values or fewer — [panel.py:29-30](src/reformlab/orchestrator/panel.py).
- View `means`: `mean_income`, `mean_effect`, `share_of_income` (= 100 x effect / income before), `losers`, `unchanged`, `winners`, `entitled` — [views.py:187-204](src/reformlab/indicators/views.py).
- Seven views: effect in EUR, winners and losers, effect as share of income, dispersion (p10/p25/p50/p75/p90), distribution of amounts by band, one point per row, State budget — [design/charts.md:13-21](design/charts.md); quantiles in [views.py:67](src/reformlab/indicators/views.py).
- Horizontal heterogeneity: a line names "la colonne de la population dont l'effet dépend davantage que du dixième" (share of variance explained, at least 5 points more than tenths); example "le nombre de voitures explique environ 51 % de la variance, et le dixième environ 5 %" — [design/charts.md:39](design/charts.md), [views.py:207-246](src/reformlab/indicators/views.py).
- Columns available for grouping on `fr-types-2019`: `persons`, `family`, `age_band`, `tenure`, `cars`, `dwelling`, `heating`, `surface_band`, `income_decile` (read from `data/populations/fr-types-2019/data.parquet`, 200,000 rows). No region, department or density column in it.
- Territory: the code knows the labels `commune_density`, `region`, `region_code`, `department` if a table has them — [panel.py:44-58](src/reformlab/orchestrator/panel.py); but the regional indicator and its table were removed ("Indicateur par région, avec sa table de régions : un indicateur se groupe par une colonne des résultats") — [HANDOVER.md:213](HANDOVER.md), and the public site's promise of results by region is listed as false — [HANDOVER.md:371](HANDOVER.md).
- Statistics by group (count, mean, median, sum, min, max) and budget of the State (revenue, cost, balance, cumulated) — [tables.py:38, 69-135](src/reformlab/indicators/tables.py).
- "Welfare": `winners_and_losers(..., welfare_field: str = "disposable_income", ...)` — the field compared between two runs is disposable income — [tables.py:193-224](src/reformlab/indicators/tables.py).
- Gini, Palma, poverty: a case-insensitive search for `gini|palma|poverty|pauvret` in `src/reformlab/**/*.py` returned nothing. Gini and Palma are computed inside one validation script: "The script does the rest: the price of a litre, the loss from the tax paid, the two indices." — [validation/README.md:35](validation/README.md); `def palma(values)` — [validation/spain_diesel/study.py:147-149](validation/spain_diesel/study.py).
- Range on indicators: "Elle n'est calculée que par dixième, en euros, et pour les montants de l'État." — [design/charts.md:52](design/charts.md); "Pas de fourchette quand on lit les effets par une autre colonne que le dixième : l'écran le dit." — [HANDOVER.md:241](HANDOVER.md).
- `fr-deciles-2017` cannot show winners and losers inside a tenth (ten average households) — [HANDOVER.md:380](HANDOVER.md).
- Deliberately not done: curves, map, pie, second axis, three crossed dimensions, chart settings — [design/charts.md:46-52](design/charts.md).

### Inferences
- The standard inequality and poverty block of a tax-benefit microsimulation (Gini before/after, poverty rate at 60 % of the median, poverty gap) is absent, although the panel holds `income`, `disposable_income`, weights and `consumption_units`, so it is computable.
- Energy-specific effort indicators (share of income spent on energy, energy poverty at 8 % or 10 %) are absent; the populations hold quantities of energy but no energy bills or prices in the panel. `design/lot-10.md:64` says the former `energy_poverty_aid` used an "invented threshold of 8 %" and was removed.
- Effects are per household; no per-person or per-consumption-unit effect was found in the views.

### Gaps
- Whether the screen shows a per-consumption-unit effect anywhere: not checked in `frontend/`.

## 5. Data: populations, ageing, calibration, uploaded tables

### Takeaway
Three populations are shipped (ten average households 2017; 200,000 synthetic households 2019; 153,761 types of tax households 2019), each with a traceable recipe and checks against published figures; a fourth (485,602 rows) is built by a script outside the repository. Nothing is aged to the policy year at run time: energy use, incomes and number of households are those of the data year for every simulated year. Weights are calibrated only when a population is built. A user table needs three columns plus energy.

### Cited Findings
- `fr-deciles-2017`: 10 rows; columns `household_id, household_weight, income, energy_transport_fuel, energy_transport_diesel, energy_heating_fuel, energy_natural_gas` (read from `data/populations/fr-deciles-2017/data.csv`); recipe year 2017.
- `fr-types-2019`: 200,000 rows; columns `household_id, household_weight, income, consumption_units`, four energy columns, `tax_income, tax_units, tax_income_per_part, tax_income_of_home, income_decile, persons, family, age_band, tenure, cars, dwelling, heating, surface_band` (read from `data.parquet`). "Aucun ménage réel n'est copié : ils sont faits pour redonner tous à la fois des tableaux publiés par l'INSEE et le SDES." — [fr-types-2019/_sources.md:3](data/populations/fr-types-2019/_sources.md).
- `fr-foyers-2019`: 153,761 rows; columns `income, tax_parts, situation, over_65, children, shared_children, adult_children, half_part_box, wages, pensions, flat_tax_income, school_reduction, gifts, care_home, overseas_reduction` (read from `data.parquet`); steps include "Calibrate: The weights closest to the first ones that give at once: tax households and income by bracket..." — `data/populations/fr-foyers-2019/recipe.json`.
- `fr-households-2019`: "485 602 lignes tirées de l'enquête mobilité et du recensement, hors du dépôt"; "Hors tolérance : le logement (-10,2 %) et les dixièmes 9 et 10 (-18 à -25 %)" — [HANDOVER.md:228](HANDOVER.md); not published (decision 10) — [HANDOVER.md:55](HANDOVER.md).
- Checks against published totals (44.6 EUR/t, unchanged use, VAT excluded): motor fuels 2.91 vs 3.13 bn EUR (-7.0 %), housing 1.88 vs 2.1 (-10.2 %, out of tolerance), total 4.80 vs 5.2 (-7.8 %) — [fr-types-2019/_sources.md:15-21](data/populations/fr-types-2019/_sources.md).
- Mixed years: "voitures et kilomètres de mai 2018 à avril 2019, énergie du logement, chauffage et niveaux de vie de 2019, logements du recensement de 2020, revenus fiscaux de 2023 pour toutes les années" — [fr-types-2019/_sources.md:145](data/populations/fr-types-2019/_sources.md).
- No ageing at run time: "Revenus et nombre de ménages ne bougent pas d'une année à l'autre : à voir après." — [HANDOVER.md:67](HANDOVER.md); "Statique : consommation et revenus de l'année de la population pour toutes les années simulées" — [HANDOVER.md:378](HANDOVER.md); "A year only chooses the rates: two years with the same ones have the same results" — [sensitivity.py:273](src/reformlab/templates/sensitivity.py).
- Build-time adjustments exist: homes brought back to 2019 by a factor per heating energy — [HANDOVER.md:230](HANDOVER.md); tax incomes of 2023 from deciles growth and CPI (+12.7 % 2019-2023) — [fr-types-2019/_sources.md:169-170](data/populations/fr-types-2019/_sources.md).
- Calibration methods: "`calibrate` changes the weights as little as possible to give several totals at once" — [synthesis.py:11, 216](src/reformlab/population/synthesis.py); IPF was removed, "reviendra pour une population régionale" — [design/lot-6.md:182, 238](design/lot-6.md).
- Pipeline from tables: "une nouvelle population se fait avec une description et des tableaux, sans nouveau code de méthode" (lot 10 ter, from script; from the screen: remaining) — [HANDOVER.md:27, 330-350](HANDOVER.md); a "France riche" prototype with department, age, occupation, energy label, wealth exists in design only — [design/synthetic.md:8](design/synthetic.md).
- Uploaded table: required `household_id`, `household_weight`, `income`; optional `consumption_units`; energy in litres per year (petrol, diesel, heating oil), m³ per year (gas), or `carbon_emissions` in tCO2 per year; `tax_income` and `tax_units` for the voucher — [table.py:52-121](src/reformlab/population/table.py). "A file is never corrected or converted: it is refused with the lines concerned, or read as it is with a warning." — [table.py:5-6](src/reformlab/population/table.py). A table with `tax_parts` is read as tax households — [table.py:122-140](src/reformlab/population/table.py).
- An uploaded table has no `sensitivity.json`, so no documented range and no behaviour variant — [design/lot-7.md:48](design/lot-7.md); route refusal "No range for this run" — [server/routes/indicators.py:363-382](src/reformlab/server/routes/indicators.py).
- Known data weaknesses: link between income and heating is an assumption (strength 0.2, range 0 to 0.4) that moves the first tenth's tax "de 73 à 101 €"; no two-wheelers, no overseas; Swiss emission factors "à remplacer par la Base Carbone" — [fr-types-2019/_sources.md:146, 154-155](data/populations/fr-types-2019/_sources.md).
- Persons/families population (lot 13) not published; "Une population qui décrit des personnes et des familles, et non une ligne par ménage, ne calcule que la loi en vigueur." — [HANDOVER.md:33, 111, 383](HANDOVER.md).

### Inferences
- Need "age the data to the policy year (uprating of incomes, prices, demography)": absent. A run for 2026-2035 uses 2019 quantities, 2019 disposable incomes and 2019 household counts; only the stock of cars/heating moves when decisions are on.
- Need "user's own data": covered for carbon tax and voucher, with strict units; no reweighting or ageing tool is offered to the user at run time.
- No real survey microdata (Budget de famille, ERFS, Phébus) is in the product; `design/lot-7.md:40-42` says no open file of these was found.

### Gaps
- Electricity, wood, district heating, LPG as separate columns: not in `COLUMNS` (LPG is counted in the heating-oil column per `_sources.md:128`); electricity use not found.

## 6. Indirect effects

### Takeaway
Absent. Only direct household use of petrol, diesel, heating oil and natural gas is taxed; no carbon content of other goods, no input-output table, no VAT on the tax in the central result.

### Cited Findings
- Taxed columns are four: `energy_transport_fuel`, `energy_transport_diesel`, `energy_heating_fuel`, `energy_natural_gas` — [compute.py:41-49](src/reformlab/templates/carbon_tax/compute.py).
- "Taxe hors TVA, payée par les ménages seulement : ni entreprises, ni administrations." — [fr-deciles-2017/_sources.md:124](data/populations/fr-deciles-2017/_sources.md); "Hors TVA." — [HANDOVER.md:381](HANDOVER.md).
- VAT of 20 % is used in two places only: the behaviour variant (`vat` in the consumer price) — [sensitivity.py:60, 205](src/reformlab/templates/sensitivity.py); and the cost seen by buyers in investment decisions (`VAT ... "VAT paid on the carbon tax"`) — [investment/run.py:55-58, 229-236](src/reformlab/investment/run.py).
- A search for `input.output|indirect` in `src/reformlab/**/*.py` returned nothing.
- Spending by item (327 items of Budget de famille 2017) is listed as a possible later step of the synthetic pipeline, "TVA, alimentation" — [design/synthetic.md:200](design/synthetic.md).

### Inferences
- A reader comparing with studies that include indirect emissions or VAT will find ReformLab amounts lower by construction; the 187 vs 224 EUR example above quantifies the VAT part for 2017.

### Gaps
- No plan for indirect carbon content found in `HANDOVER.md`.

## 7. Other margins: labour supply, non-take-up, macro feedback, multi-year projection

### Takeaway
Labour supply and macro feedback are absent and said to be out of the decision framework. Non-take-up is not simulated: every entitled household gets the voucher, with the published number of vouchers shown beside. Multi-year runs exist, but only rates and equipment change over the years.

### Cited Findings
- Income tax: "Nobody works, declares or gives more or less because of the reform." — [tax_households.py:185-189](src/reformlab/computation/tax_households.py).
- Out of the decision framework: "l'emploi (un autre modèle, sur les salaires), le recours aux prestations (un taux publié par prestation, dans `tax_benefit`), déménager (rien d'ouvert ici)" — [design/decisions.md:41](design/decisions.md). No take-up rate was found in `src/reformlab/templates/tax_benefit.py` (it lists 12 income tax parameters only).
- Voucher take-up: "Every household entitled to the voucher gets it here. In real life some do not: since 2025, part of them must ask for it. The State sent 4.2 million vouchers in 2025, for 632 million EUR..." — [energy_voucher.py:55-64](src/reformlab/templates/energy_voucher.py); returned with each run as an assumption — [energy_voucher.py:270](src/reformlab/templates/energy_voucher.py) and in the server answer — [server/routes/indicators.py:194](src/reformlab/server/routes/indicators.py). Gap: "The official figure, 4.2 million, counts the vouchers sent. Ours, 5.1 million, counts the households entitled." — [validation/README.md:87](validation/README.md).
- For social benefits, non-take-up is named as a blocker: "RSA, prime d'activité et logement resteront « non vérifiés » tant qu'il n'y a ni mois, ni loyers, ni non-recours" — [design/lot-10.md:18](design/lot-10.md); tuning a random non-take-up on a total is rejected — [design/lot-10.md:440](design/lot-10.md).
- Macro: a search for `macro` in `src/reformlab/**/*.py` returned nothing; `design/prd.md:367` mentions "optional connectors to external physical or macro modules" as a growth-phase idea only.
- Multi-year: "For each year, `run_years` calls the steps in order... the state of a year is the start of the next one." — [design/architecture.md:25](design/architecture.md). Decision 14: "l'enchaînement annuel marche ; il manque le choix du pas, ce que possède chaque ménage chaque année dans les résultats détaillés..., et la mémoire (voitures et panneaux ensemble : plus de 10 Go avec la fourchette, 1,4 Go sans)" — [HANDOVER.md:67](HANDOVER.md).
- Voucher scale is frozen: "The scale of 2025... applies to every simulated year." — [energy_voucher.py:47-52](src/reformlab/templates/energy_voucher.py). Income tax reform is for one year, 2019 incomes — [tax_benefit.py:6-7, 17](src/reformlab/templates/tax_benefit.py).

### Inferences
- No inflation, no income growth, no energy price path for the tax runs; in investment decisions, energy prices and aid enter the cost of options through the decision files, but a price trajectory for household bills in the tax computation was not found.
- Amounts of a 2030 run are therefore in the euros and structure of the data year; the files do not state a price base for future years.

### Gaps
- Whether the decision files carry a projected energy price path (role `cost` or `later`) was not read in detail.

## 8. Uncertainty

### Takeaway
Each run can show a "range of sensitivity": the same simulation redone once per documented variant of the population's inputs (and of each decision file), lowest and highest kept. It is explicitly not a confidence interval; variants are one at a time, have no probability, and exist only by tenth, in EUR, and for State amounts.

### Cited Findings
- "It is not a confidence interval: the variants have no probability, and errors nobody documented are not in it." — [sensitivity.py:7-8](src/reformlab/templates/sensitivity.py); server answer: `"reading": "range of sensitivity to documented inputs, not a confidence interval"` — [server/routes/indicators.py:473](src/reformlab/server/routes/indicators.py); "La fourchette montre l'effet de données différentes, une à la fois." — [HANDOVER.md:379](HANDOVER.md).
- Variants of `fr-types-2019` (11): `all_cars_litres`, `official_total`, `other_distribution` (OFCE split by tenth), `same_use_by_home`, `behavioural_response`, `heating_without_link`, `heating_stronger_link`, and four on the voucher's incomes (`voucher_all_income`, `voucher_taxed_85`, `voucher_taxed_95`, `voucher_other_ranks`) — [fr-types-2019/sensitivity.json](data/populations/fr-types-2019/sensitivity.json).
- Three kinds of variant: `scale` (one factor or ten by tenth on energy columns), `price_response`, `data` (the population made again with another assumption) — [sensitivity.py:47-73](src/reformlab/templates/sensitivity.py). Only variants relevant to the policies are kept (`depends_on`: energy or incomes) — [sensitivity.py:242-245](src/reformlab/templates/sensitivity.py).
- Income tax: the reform is recomputed by OpenFisca on each alternative population file (`no_flat_tax_income`, `no_reductions`, `same_incomes`, `twice_flat_tax_income` in `data/populations/fr-foyers-2019/`) — [tax_sensitivity.py:25-52](src/reformlab/computation/tax_sensitivity.py). Result: "The estimate of the Government is below our whole range, 5,194 to 5,585 million EUR." — [validation/README.md:59](validation/README.md).
- Decisions: each file has its own variants (14 for `car.json` of `fr-types-2019`, e.g. `car_buyers_low/same/high`, `electric_cars_slow/fast`, `aid_partly_paid`) — `data/populations/fr-types-2019/decisions/car.json`; "Sept hypothèses qui complètent une valeur mesurée n'ont pas de fourchette, et l'écran le dit." — [HANDOVER.md:174](HANDOVER.md).
- Limits: the range reaches the official estimate because one variant copies its total, "Que ce chiffre soit dans la fourchette ne prouve donc rien" — [HANDOVER.md:247](HANDOVER.md); variants do not cumulate — [fr-types-2019/_sources.md:129](data/populations/fr-types-2019/_sources.md); cost: up to 35 s for 485,602 households — [HANDOVER.md:231](HANDOVER.md).

### Inferences
- No sampling error, no Monte Carlo on parameters, no joint variation: uncertainty about elasticities, for instance, is not explored (one value per energy).
- The policy parameter sweep is a different thing: an assistant can try up to 60 combinations per call (CLAUDE.md), the screen compares up to 5 runs (`HANDOVER.md:372`).

### Gaps
- None beyond the above.

## 9. Emissions

### Takeaway
A run does not report emissions or their change. Emission factors are used to compute the tax, and energy quantities change under the behaviour variant and investment decisions, but no output column, indicator or view in tCO2 was found.

### Cited Findings
- Factors: `KG_CO2_PER_UNIT`, `HOUSEHOLD_FUEL_FACTORS` in `src/reformlab/data/emission_factors.py`, used in [compute.py:23-27, 109](src/reformlab/templates/carbon_tax/compute.py); listed in the manifest assumptions — [compute.py:348-359](src/reformlab/templates/carbon_tax/compute.py).
- Output columns of a household result: `household_id, income, carbon_tax, redistribution, disposable_income` (+ weight) — [compute.py:173-184](src/reformlab/templates/carbon_tax/compute.py). Names a run computes or adds up (`_NAMES_OF_THE_RUN`) contain no emission quantity — [panel.py:33-42](src/reformlab/orchestrator/panel.py).
- A search for `emission|co2` in `src/reformlab/indicators`, `orchestrator`, `interfaces`, `server` found only `emission_factors_source` (an assumption label) — [server/reading.py:52](src/reformlab/server/reading.py); in `investment/` only the factor used to price the tax — [investment/run.py:17, 235](src/reformlab/investment/run.py).
- Investment decisions report shares of equipment ("seulement des parts, pour le pays et par dixième") — [HANDOVER.md:67](HANDOVER.md).
- Factors are Swiss ones, "à remplacer par la Base Carbone" — [fr-types-2019/_sources.md:155](data/populations/fr-types-2019/_sources.md).

### Inferences
- For an environmental policy tool, "tonnes avoided" and cost per tonne are basic outputs and are absent; the inputs to compute a first-order figure (quantities, factors, elasticity variant, equipment paths) are all in the code.

### Gaps
- `design/prd.md:358` speaks of "macro emission trajectories" as a by-product of vintage tracking; that module was removed (`HANDOVER.md:201`). No current plan for an emissions output was found.

## 10. Investment decisions

### Takeaway
A generic logit over the years: a decision is a JSON file (who, at what yearly rate, between which options, at what cost, with which barriers); constants are read on observed shares, the cost sensitivity comes from published studies. Shipped: electric car purchase on `fr-types-2019` and `fr-deciles-2017`, gas heating replacement on `fr-deciles-2017` (and houses on gas for `fr-households-2019`, outside the repository); a solar panel example. Two out-of-sample checks on French heating fail and are shown as failures.

### Cited Findings
- Model: "chance of an option = exp(value) / sum of exp(values), with value = constant + sensitivity × cost; cost = price − aid + bills of the years to come, discounted" — [design/architecture.md:88-91](design/architecture.md); [investment/model.py:3-26](src/reformlab/investment/model.py). "Nobody is drawn at random: each household is split between its situations." — [model.py:22-23](src/reformlab/investment/model.py).
- Seven roles of values (`owned`, `chosen`, `reaction`, `cost`, `barrier`, `tax`, `later`) — [design/architecture.md:95-103](design/architecture.md).
- Car decision data (`fr-types-2019`): stock and purchases by tenth of standard of living (SDES), price 36,150 EUR, certificates aid, `car_sensitivity` by tenth "[-0.045, -0.077, ..., -0.0152]" from "Institut des politiques publiques, Perspectives budgétaires, June 2026, chapter 4, table A4.1", fuel cost weight 0.91, interest 6 %, 15 years from "Grigolon, Reynaert and Verboven, AEJ: Economic Policy, 2018, online appendix, table B.4", barrier `flat_effect` -0.43 — `data/populations/fr-types-2019/decisions/car.json` (values list).
- Heating decision data (`fr-deciles-2017`): who = homes on gas; options "gas again" / "another system"; replacement 4.07 % a year (Tremi 2020), 68.6 % keep gas (Trelo 2023), sensitivity -0.0964 and discount rates by tenth 19 % to 3.2 % from CIRED Res-IRF 4 — `data/populations/fr-deciles-2017/decisions/heating.json`.
- What policies change: "a carbon tax, through the price of energy, and a `purchase_aid`, which gives new values to a `cost` or to a `barrier` of one decision" — [design/architecture.md:105](design/architecture.md). Aid budget with the part going "at most to households that would take the same the same year anyway" (windfall), additional takers, cost of each — [design/architecture.md:107](design/architecture.md).
- Size of the tax effect: "Une taxe de 100 €/t change peu les achats (8,28 % de voitures électriques en 2035 au lieu de 8,13 %)" — [HANDOVER.md:176](HANDOVER.md).
- Validation: California heating study reproduces the logit; French heating over time and by income "Both checks fail" (heat pumps predicted 8.8 % vs 18.7 % observed; "How a policy changes the choices of one income class is not reliable") — [validation/README.md:8-9, 24-31](validation/README.md). Electric car bonus: 17.9 % fewer cars without the 2022 bonus vs 18.9 % published, "The two checks are weak" — [validation/README.md:13, 89-102](validation/README.md).
- Limits: "La taxe change le choix au moment d'un achat, pas la date de l'achat, ni l'usage de la voiture ou du chauffage. L'effet sur le revenu ne compte ni le prix de la voiture ou du chauffage, ni l'énergie économisée ou achetée à la place." — [fr-deciles-2017/_sources.md:105-106](data/populations/fr-deciles-2017/_sources.md); "The effect on incomes does not [count]: it says neither the price of what is chosen, nor the aid." — [design/architecture.md:107](design/architecture.md). No age of equipment yet — [HANDOVER.md:203](HANDOVER.md).
- State: engine done, screen in progress (lot 10 bis) — [HANDOVER.md:26](HANDOVER.md); heating aid (lot 12) designed, not coded, "trois contrôles sur cinq échouent, dont le nombre de pompes, 57 % trop bas" — [HANDOVER.md:32](HANDOVER.md); not simulated: insulation, deep renovation, flats — [design/lot-12.md:49](design/lot-12.md).

### Inferences
- This is the product's distinctive block, but the income effect shown to the user omits the capital cost and the energy saved after an investment, so distributional results with decisions on are incomplete on the household side.

### Gaps
- Details of `fr-households-2019/decisions/heating.json` (in `examples/populations/`) not read.

## 11. Tax-benefit scope through OpenFisca

### Takeaway
One reform family is open: the French income tax on 2019 incomes, with 12 changeable parameters (four thresholds and four rates of the scale, three parameters of the discount, one rate of the reduction for modest incomes), on tax households, alone. All other OpenFisca parameters and all benefits are refused or not yet open; family benefits, housing aid, RSA and a "typical families" calculator are planned lots.

### Cited Findings
- "OpenFisca has thousands of parameters. Only those whose effect the population of tax households can show are here." — [tax_benefit.py:5-7](src/reformlab/templates/tax_benefit.py); the 12 parameters — [tax_benefit.py:39-81](src/reformlab/templates/tax_benefit.py); refusal text "Only the scale of the income tax, its discount on low taxes and its reduction for modest incomes are simulated. The population does not say who receives benefits, nor how many children families with high incomes have" — [tax_benefit.py:84-91](src/reformlab/templates/tax_benefit.py).
- Accuracy: law exact on nine Senate families within one euro; cost 5,513 M EUR vs 5,040 published (+9.4 %, tolerance 10 %); level of the tax +25 % (before tax credits); "Écrire « comparé à un chiffrage officiel, écart de 9 % », jamais « validé »" — [HANDOVER.md:278-281](HANDOVER.md), [validation/README.md:51-71](validation/README.md). Only the exact 2020 cut shows the gap; "any other reform is marked not verified" — [CLAUDE.md](CLAUDE.md).
- Limits: "Réforme de l'impôt : revenus de 2019, sans crédits d'impôt, par foyer fiscal et non par ménage." — [HANDOVER.md:382](HANDOVER.md); "Not compared: the effect by tenth of standard of living, published by INSEE. It needs households." — [validation/README.md:71](validation/README.md); runs on tax households and on households "are not compared" — [design/architecture.md:77](design/architecture.md).
- The energy voucher is computed by ReformLab, not OpenFisca ("whose scale and rule are those of 2021") — [energy_voucher.py:9-10](src/reformlab/templates/energy_voucher.py).
- OpenFisca-France 177.1.10; 118 benefit parameters of 2026 compared with official texts, no gap — [HANDOVER.md:95](HANDOVER.md), `design/benefits-2026.md`.
- Planned: lot 13 persons/families population (in correction), lot 14 family benefits (after 13), lot 15 housing aid (studied), lot 16 RSA and prime d'activité ("les données ouvertes ne suffisent pas pour un total"), lot 17 typical families for all OpenFisca benefits (in progress) — [HANDOVER.md:33-37](HANDOVER.md).

### Inferences
- A combined run "carbon tax + income tax cut as recycling" is impossible today (different units, refusal of sets).
- Compared with a general tax-benefit microsimulation, the present OpenFisca scope is a proof that the platform is not tied to carbon (the stated aim of lot 9, `HANDOVER.md:276`), not a tax-benefit model.

### Gaps
- `design/lot-17.md` not found in the repository.

## 12. What the design documents say is next, or out of scope

### Takeaway
The stated priority is breadth of policies (targeted aid, purchase and heating aid, then benefits), synthetic data pipelines and year-by-year dynamics. None of the lots in `HANDOVER.md` is about consumption elasticities as a central result, emissions outputs, inequality or poverty indices, VAT or indirect effects, ageing of incomes and prices, or labour supply.

### Cited Findings
- Priority order: "fiabiliser la taxe carbone (fait), puis ouvrir toutes les politiques publiques. D'abord l'environnement... Ensuite les prestations" — [HANDOVER.md:46](HANDOVER.md); lot 18 general targeted aid is "Prioritaire, en cours" — [HANDOVER.md:38](HANDOVER.md).
- Orders of magnitude are assumed: "l'outil donne des ordres de grandeur, et c'est assumé. Dire les limites une fois, à un endroit, avec une fourchette à côté du résultat." — [HANDOVER.md:60](HANDOVER.md).
- Dynamics: step choice, equipment per household per year, memory; incomes and household numbers "à voir après" — [HANDOVER.md:67](HANDOVER.md).
- Known limits of the economics, listed once: static, range not a confidence interval, no VAT, income tax limits — [HANDOVER.md:376-384](HANDOVER.md).
- Out of the decision framework: reduced use (an elasticity), employment, take-up, moving — [design/decisions.md:41](design/decisions.md).
- Public site promises more than the tool does (results by region, stock by age and insulation, optimiser, Europe); "Lucas veut que l'outil rattrape le site" — [HANDOVER.md:370-373, 392](HANDOVER.md).
- `design/prd.md`, `epics.md` and the UX specification "describe more than what works" — [design/architecture.md:3](design/architecture.md), [HANDOVER.md:5](HANDOVER.md); `prd.md:531` (FR20, indicators by geography) is such a requirement not met today.
- Nobody uses the product yet — [CLAUDE.md](CLAUDE.md) (Rules).

### Inferences
- The roadmap extends the list of policies and decisions (the "plus"), while several basic needs of an environmental microsimulation remain at the level of a stated limit: behavioural reaction as a central scenario with user-set elasticities, emissions avoided, VAT, ageing of data to the policy year, inequality and poverty indices, territorial breakdown.
- Most of these are close to existing code (the elasticity variant, the panel with weights and consumption units, the emission factors), so the gap is more one of product choices than of architecture. This is my reading, not a statement found in the files.

### Gaps
- No document ranks these basic needs against the lots; no user feedback is in the repository.
