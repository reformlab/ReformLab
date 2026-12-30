# Rebate Template Pack

This pack contains templates for rebate policy scenarios.

## Available Templates

### rebate-progressive-income

**Purpose:** Model progressive redistribution of environmental policy revenues.

**Distribution methods:**
- `lump_sum`: Equal per-capita dividend to all households
- `progressive_dividend`: Income-weighted dividend (lower income = higher rebate)

**Key parameters:**

| Parameter | Description |
|-----------|-------------|
| `rate_schedule` | Base rebate amount per capita (used with external rebate pool) |
| `rebate_type` | Distribution method: "lump_sum" or "progressive_dividend" |
| `income_weights` | Decile weights for progressive distribution |

**Example output per household:**
- `rebate_amount`: EUR amount received
- `income_decile`: Income decile assignment (1-10)

**Progressive dividend formula:**
```
weighted_population = Sum(income_weight[decile] * count[decile])
rebate_household = (income_weight[household_decile] * rebate_pool) / weighted_population
```

**Assumptions:**
1. Rebate pool comes from external source (e.g., carbon tax revenue)
2. All households receive some rebate (no eligibility requirements)
3. Progressive weighting transfers purchasing power from high to low income
4. Weights are relative - sum doesn't need to equal any specific value

## Data Requirements

The population table should include:

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| `household_id` | int64 | Yes | Unique household identifier |
| `income` | float64 | Yes | Annual household income (EUR) for decile assignment |

## Status

The server refuses this policy: its amounts have no public source and nothing computes it.
