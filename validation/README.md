# Validation

Every comparison between ReformLab and figures published by others, kept with its data and its gaps, good or bad. A study enters here only if anyone can download its data, without an account or a request: otherwise a gap proves nothing.

| Study | What it checks | Computed by ReformLab | Figures |
| --- | --- | --- | --- |
| OFCE, January 2020: French carbon tax at 44.6 EUR/t | Tax by tenth of households and on average | Yes | [Sources and gaps](../data/populations/fr-deciles-2017/_sources.md), checked by `tests/acceptance/test_published_figures.py` |
| Train and Croissant: heating systems in California | The logit of the investment decisions: constants, then a cost that changes. Not the French values | Yes, `investment/logit.py` | [Result](heating_california/result.md), checked by `tests/acceptance/test_open_studies.py` |
| Tomás et al. 2023: tax on diesel in Spain | Loss by tenth of households, inequality | **Not yet**: a script alone, to know that the data is enough | [Result](spain_diesel/result.md) |

Each folder holds `study.py`, which says where the study and its data are, and `result.md`, which it writes. To do one again:

```bash
uv run python validation/heating_california/study.py
```

If `result.md` changes, the commit says why. Nothing is tuned to get closer to a study.

## Gaps not explained yet

Tax on diesel in Spain:

- Our losses are lower by about 0.01 point in every tenth.
- Revenue: 1.242 billion EUR published, VAT included. The study uses national sales of diesel, from CORES. The survey has 10.3 billion litres, 10.0 without the regions outside this tax.
- Spending on diesel: +4.8 % published, +6.8 % with the price rise and the elasticity of the study.
- Palma index: 0.886 published, 1.15 with our definition (share of the top tenth over share of the bottom four). The study does not give its definition.
