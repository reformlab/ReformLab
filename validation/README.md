# Validation

Every comparison between ReformLab and figures published by others, kept with its data and its gaps, good or bad. A study enters here only if anyone can download its data, without an account or a request: otherwise a gap proves nothing.

| Study | What it checks | Computed by ReformLab | Figures |
| --- | --- | --- | --- |
| OFCE, January 2020: French carbon tax at 44.6 EUR/t | Tax by tenth of households and on average | Yes | [Sources and gaps](../data/populations/fr-deciles-2017/_sources.md), checked by `tests/acceptance/test_published_figures.py` |
| Train and Croissant: heating systems in California | The logit of the investment decisions: constants, then a cost that changes. Not the French values | Yes, `investment/logit.py` | [Result](heating_california/result.md), checked by `tests/acceptance/test_open_studies.py` |
| Tomás et al. 2023: tax on diesel in Spain | A tax on a survey of real households, in another country: loss by tenth, revenue paid back, inequality | Yes | [Result](spain_diesel/result.md), checked by the same file, in `check.sh full` |

Each folder holds `study.py`, which says where the study and its data are, and `result.md`, which it writes. To do one again:

```bash
uv run python validation/heating_california/study.py
```

If `result.md` changes, the commit says why. Nothing is tuned to get closer to a study.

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
