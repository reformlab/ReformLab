# Validation

Every comparison between ReformLab and figures published by others, kept with its data and its gaps, good or bad. A study enters here only if anyone can download its data, without an account or a request: otherwise a gap proves nothing.

| Study | What it checks | Computed by ReformLab | Figures |
| --- | --- | --- | --- |
| OFCE, January 2020: French carbon tax at 44.6 EUR/t | Tax by tenth of households and on average | Yes | [Sources and gaps](../data/populations/fr-deciles-2017/_sources.md), checked by `tests/acceptance/test_published_figures.py` |
| Train and Croissant: heating systems in California | The logit of the investment decisions: constants, then a cost that changes. Not the French values | Yes, `investment/model.py` | [Result](heating_california/result.md), checked by `tests/acceptance/test_open_studies.py` |
| SDES, surveys Tremi 2020 and Trelo 2023: heating systems in French houses on gas | The logit on choices that it did not see: from 2019 to 2022-2023, then by income. **Both checks fail** | Yes, with the decision of `fr-households-2019` | [Result](heating_france/result.md), checked by the same file as expected failures |
| Tomás et al. 2023: tax on diesel in Spain | A tax on a survey of real households, in another country: loss by tenth, revenue paid back, inequality | Yes | [Result](spain_diesel/result.md), checked by the same file, in `check.sh full` |
| Sénat, report 140 of 2019-2020: French income tax cut of 2020 | A reform outside the environment, on tax households: cost, winners, gain by tenth, nine families | Yes, with OpenFisca | [Result](income_tax_2020/result.md), checked by `tests/computation/test_income_tax_reform.py`, in `check.sh full` |
| DREES and Cour des comptes, 2022: French energy voucher of 2021 | An aid under ceilings of tax income: households entitled, cost, mean, bands of income, sizes, first tenths | Yes | [Result](energy_voucher_2021/result.md), checked by `tests/acceptance/test_open_studies.py` |
| CNAF, family benefits of 2019 | Four benefits under French law: families, spending, kinds of families, ages and ceilings. **The eight totals fail: no benefit is verified on this population** | Yes, with OpenFisca | [Result](family_benefits_2019/result.md), checked by `tests/population/test_fr_families_2019.py` once the table is built |
| Institut des politiques publiques, June 2026, and SDES: bonus for electric cars in France, 2022 and 2024 | An aid to buy a car: what is sold without it, its mean, who buys under the median income and in flats. **The two checks are weak** | Yes, with the decision on cars of `fr-types-2019` | [Result](electric_cars_2022/result.md), checked by the same file |
| INE, household budget survey of Spain, 2019 | Households made from tables only: do they show what no table gave? | Yes, `population/pipeline/` | [Result](spain_households/result.md), checked by `tests/population/test_pipeline.py`, and the tables by `check.sh full` |

Each folder holds `study.py`, which says where the study and its data are, and `result.md`, which it writes. To do one again:

```bash
uv run python validation/heating_california/study.py
```

If `result.md` changes, the commit says why. Nothing is tuned to get closer to a study.

## Gaps of heating systems in French houses

The model of `fr-households-2019` gives back the choices observed in 2022-2023, because its constants are read on them. These two checks ask what it was not told. The tolerances, 4 and 3 points, were set before any calculation. Both fail, and nothing was changed to make them pass.

- **Over time.** With the constants of 2019 and the prices, aid and energy prices of 2022-2023, heat pumps rise from 7.6 to 8.8 % of choices. They rose to 18.7 %: costs explain about one sixth of the move, in log-odds. The rest is not in the model: habits, installers, advertising, rules to come. So a simulation keeps the tastes of 2022-2023, and says so.
- **By income.** Below 18,000 EUR a year, 10.8 % of owners chose a heat pump in 2019, and the model gives 7.0 %. It gives more to high incomes, whose interest rate is lower. This survey does not show that. In 2019 it has 113 answers below 18,000 EUR, so its own margin is several points. How a policy changes the choices of one income class is not reliable. The mean of all houses is less exposed.

The study runs on `fr-households-2019`, put together in 444 types by `homes.py`. Neither is in the repository, so these figures are checked only on a machine where both scripts have run. With these types, a tax of 100 EUR/t takes 2.86 points from gas boilers, and 2.89 with the 485,602 lines.

## Gaps of the tax on diesel in Spain

The survey has 19,700 homes, without the regions outside this tax. ReformLab reads it as the table of any user, sorts the homes, computes the tax with or without the reaction of households, and pays it back. The script does the rest: the price of a litre, the loss from the tax paid, the two indices. The emission factor cancels out, so this study does not check it.

The losses follow the published ones, tenth by tenth, within 5 %, and the reform changes inequality in the same direction. What differs:

- **Tax paid, 16 % lower.** The study counts all the diesel sold to households, from the national statistics of CORES. The survey has 10.0 billion litres. The amounts of the study imply about 12 billion: our deduction, the study does not write it.
- **Aid, 11 % lower, for the same reason.** The gap is smaller because the study seems to divide the tax by all the homes of Spain, and we divide it by those of the regions that pay it. Our aid is that of the simulation where households do not react: with their reaction, it would be 2 % lower.
- **Tax paid is not the revenue of the study.** Ours does not take off the tax of today that is lost on the litres no longer bought. This gap goes the other way: without it, the first one would be wider.
- **Gini and Palma indices of today, lower by up to 0.006.** With the homes of every region, the survey gives exactly the published ones, 0.313 and 0.886. The study says that it leaves out the Canary Islands, Ceuta and Melilla, so our figures do too.
- **Palma index, a smaller fall**: 0.007 instead of 0.010 with the aid to tenths 1 to 4, 0.004 instead of 0.006 with the aid to tenths 1 to 7. Our aid is lower, which explains a part of it.

Not explained:

- Our losses are lower in eight tenths of households out of ten, by 2 % on average over all.
- The rise of the price: the study writes "just over 9 euro cents" a litre and 8.7 %. In the survey, 8.7 % is 10.5 cents. The study may count its cents without VAT.
- Spending on diesel: +4.8 % published, +6.9 % with the price rise and the elasticity of the study.

## Gaps of the French income tax cut of 2020

ReformLab applies the law exactly: the nine families of the Senate report are found again within one euro. On [tax households](../data/populations/fr-foyers-2019/_sources.md) rebuilt from open data, it gives the right order of magnitude and the right spread of the cut of 2020, with a cost 9 % above the official one. It does not validate the level of the tax (+25 %), nor reforms aimed at high incomes or large families.

The tolerances were set before any calculation and have not moved. The published tax was never used to make the population.

- **Cost, 9.4 % higher, just within the tolerance of 10 %.** It is within because of two tax reductions, for care homes (-34 million EUR) and overseas (-36), whose split by income and family is an assumption. Without either one the cost is 10.1 % higher, without both 10.8 %: out of the tolerance. Gifts and schools move it by 2 million.
- **These reductions could only lower the cost.** They were added in one attempt, with the method written beforehand, after we had written that nothing more would be corrected. The reason was a known part of the law that was missing. Being under 10 % therefore confirms nothing.
- **The estimate of the Government is below our whole range**, 5,194 to 5,585 million EUR.
- **Income tax of 2019, 25 % higher: out of the tolerance.** Ours is before tax credits, the published one after them. Of the gap of 18.9 billion EUR, 9.1 come from incomes above 100,000 EUR: credits would have to be about 10,000 EUR for each, which nothing proves. Ours also has about 1.0 billion of the contribution on high incomes in it. We do not know if the published one has it.
- **Number of tax households that pay: right in total, by two errors that offset each other.** Under 15,000 EUR, 1.34 million pay and none in ours. From 30,000 to 50,000 EUR, 5.66 million pay and 7.07 in ours.
- **The 82,000 tax households that lose with this cut, as it was voted, are an artefact**, not an effect of the reform. With another reform, losers can be real. `fr_foyers_2019.py` gives some capital income at the flat tax to every tax household of a bracket of income, when only some have any. Without this income, nobody loses more than 1 EUR, and INSEE finds nobody who loses.
- **INSEE counts households of metropolitan France**, not tax households, with incomes brought to 2021. Its cost, 5,390 million EUR, is 7 % above that of the Government: this gap mixes the year and who is counted.
- **The grid of incomes was made finer after a first result.** With steps of 500 EUR, the gain of tenth 3 was 21 % above the published one, out of the tolerance of 20 %. With 250 or 125 EUR, it is 6 % above: the grid was too coarse. The cost did not move, and the gap on the winners grew from 4.8 to 6.1 %. These are the figures of the choice. With OpenFisca-France 177.1.10, now used, the gaps are 19.6 % with 500 EUR, 5.6 % with 250 and 9.1 % with 125.

Not explained:

- 6 % too many winners.
- The year of the incomes used by the Government: the report does not give it in what was read.

Not compared: the effect by tenth of standard of living, published by INSEE. It needs households.

## Gaps of the French energy voucher of 2021

The scale is the exact one: four households computed by hand are found again to the euro, at each ceiling too. Tax incomes are rebuilt from the census and the deciles of INSEE: see the [population](../data/populations/fr-types-2019/_sources.md). They give the right number of households, cost, mean voucher, bands of income and sizes. They do not give the right tenths.

The tolerances were set before any calculation and have not moved. No published figure on the voucher was used to make the population.

- **Households 5.6 % lower, cost 5.2 % lower: within the tolerance of 10 %.** The published number is brought to mainland France by our own calculation.
- **Tenth 2, 75 % of the households instead of 60 %, and tenth 3, 7 % instead of 20 %: out of the tolerance of 15 %. Known errors, not corrected.** Among households alike, ours have the same order by declared and by disposable income. In real life, benefits change it. With a correlation of 0.9 between the two orders, tenths 2 and 3 would be at 59 and 30 %: a value in between would give the published ones. We do not choose it: it would set the model on the answer. The results show the correlation of 0.9 as a part of the range.
- **The published tenths come from a model too**, Prometheus of the ministry, for the voucher of 2019. It is not a count.
- **A first version was out of the tolerance**, with a mean voucher of 138 EUR. It was 8.8 points away from published deciles of income, for lack of room under the first one. The fit of the deciles was corrected for this reason. Less than 0.1 % of the households are now on the wrong side of a decile.

Not compared:

- **The money by tenth**: we found no official figure.
- **The rule in force since 2025.** The official figure, 4.2 million, counts the vouchers sent. Ours, 5.1 million, counts the households entitled. Since 2025 a part of them must ask for it. Only the mean voucher can be compared: 147.9 against 151.4 EUR.

## Gaps of the French family benefits of 2019

About twenty families computed by hand from the law are found again within 0.1 EUR. OpenFisca is corrected where it leaves the law: `src/reformlab/computation/openfisca_corrections.py`. On [families](../examples/populations/fr-families-2019/_sources.md) made from the census and the tables of INSEE, the benefits are 10 to 26 % below what the CNAF counted. 34 figures of 54 are within their tolerance. The eight totals are not. The table is not published, so only the gaps are given.

The figures and the tolerances were written before the table was built. A reform runs on this population all the same, marked not verified, with the gap beside its result. The rule written before said that it would be refused: the owner of the project changed it afterwards, and the verdict did not move.

- **The benefits were computed twice.** The first time, the base allowance was paid before the birth of the child, and its spending was 16.1 % too low. The law was then followed, not the gap: it is now 24.3 %. The same eight gaps come out of another calculation, written from the law without OpenFisca.
- **Family allowances: 6.2 % too few families, 10.4 % too little money, for 5 % allowed.**
- **The table has as many families as the census, so the gap is in what is counted.** The CNAF pays both parents of a child in alternating residence who share the allowance: 119,800 families at the end of 2017, in the whole of France. The census puts the child in one home. We found no figure for 2019.
- **The date matters too.** The published number is the one of June, ours is the mean of twelve months, on a table of 1 January 2020. In December, our own estimate brings the families to 4.4 % too few, within the tolerance, and the money to 8.1 % too little, still out of it. We compare as we wrote we would, so the result stays.
- **Family supplement, back-to-school allowance and base allowance: 21 to 24 % too few families.** Too few are under the ceilings. The poorest couples are too well off in this table: by 43 % at the median when neither works. The CNAF also ignores the income of a parent who left, and all or part of the earnings of the unemployed. OpenFisca does not.
- **A change of what is paid over a ceiling is less sure than a change of amount.** Four reforms can be computed with published figures. For two that pay more over a ceiling, the cost here is 41 and 59 % too high. For two that raise an amount, it is 2 and 36 % too low. The words beside a result say so.
- **How much each cause explains is not measured**, and take-up is not either.

## Gaps of the aid to buy an electric car in France

The two checks were chosen in `design/lot-10.md`, with tolerances of 5 points and 15 % written after rough trials. Both pass. Neither proves much, and no other one was looked for.

- **Without the bonus of 2022, 17.9 % fewer electric cars, against 18.9 % published.** The reactions by tenth come from the same chapter as the published figure, so this mostly says that a model with two choices sums them up well. It does not say that they are right. With the reactions of another study, the fall is 7.7, 15.0 or 22.5 %: this is the range on screen.
- **A mean bonus of 6,000 EUR, against 5,375: 12 % higher.** The bonus of 2022 had no income condition, and 27 % of the mean price is above its limit. So every car gets the most, and this check only finds the scale again. In real life, some cars got less or nothing. The scale comes from the trade press: the official text could not be opened.

What the model misses, without a tolerance:

- **Too few electric cars under the median income: 21.0 % of the aided cars of 2024, against 23.2 %.** So an aid under an income ceiling is too low, in cost and in cars. The range has a case, never the central one, where low incomes buy the published part: 3,000 EUR more then cost 155 million EUR instead of 143, for 6,900 cars instead of 6,600. On the former population of 1,680 types, where all the households of a tenth had the same tax incomes, ours was 18.0 %. Ours starts from the buyers of 2022, by tenth of standard of living. We count the 3,000 EUR more that the bonus of 2024 gave under the median, but not the scrapping aid, which was also for low incomes.
- **This figure was wrong at first, 15.6 %.** The median of 15,400 EUR is for the incomes of 2022, and the population has those of 2023. It is now compared with the ceiling that followed, 16,300 EUR. We read it as the median of 2023, and no page we opened says so.
- **Flats: 13.5 % of the new cars bought are electric, against 12.1 %. Houses: 20.0 %, against 20.7 %.** The model takes from the survey the effect of a flat at the same age, income, family and place. The raw gap between the two is wider than that.

Not compared: the number of electric cars. For 2022 SDES counts 125,000 bought by households, and the institute 93,400.

## Gaps of the households of Spain made from tables

A population made from tables has no line to compare with a real household, except where a survey is free for all. This study takes one, computes 20 small tables from it, makes 40,000 households from these tables alone, and looks at what no table gave. It judges the method, not a policy.

Found again:

- **Each table given**, with less than 0.2 % of the households in a wrong case.
- **Income by number of persons**, within 3 %.
- **Who heats with what by income, with the link**: 3.5 % of the households in a wrong case, against 13.2 % without it. Two halves of the survey differ by 4.1 %, so no method could do much better. The strength of 0.4 was chosen on this very table: this shows that one number is enough, not that 0.4 is right elsewhere.
- **Heating by tenure**, not used to choose the strength: 3.6 % in a wrong case with the link, 5.6 % without.
- **Spending on gas by tenth**, within 13 %. Without the link, it is 69 % too high in the first tenth and 35 % too low in the last.

Missed:

- **Motor fuel by number of persons**: 39 % too high for one person, 22 % too low for five or more. The tables say who buys fuel by number of persons, and how much by tenth, but not how much by number of persons. A pair that no table shows, and that no link gives, comes out too flat.
- **A strength does not travel.** It is 0.4 in Spain, where gas is the heating of the towns and of the better off. In another country it is an assumption, with its range.
