# Feebate Template Pack

This pack contains templates for feebate policy scenarios.

## Available Templates

### feebate-vehicle-emissions

**Purpose:** Model vehicle emissions-based feebate systems (bonus-malus schemes).

**Mechanism:**
- Households with vehicles above the pivot point pay fees (malus)
- Households with vehicles below the pivot point receive rebates (bonus)
- Symmetric rates can create revenue-neutral design

**Key parameters:**

| Parameter | Description |
|-----------|-------------|
| `pivot_point` | Threshold value (g CO2/km) - average emissions level |
| `fee_rate` | EUR per g/km above pivot (fee for high emitters) |
| `rebate_rate` | EUR per g/km below pivot (rebate for low emitters) |
| `covered_categories` | Vehicle types included in the scheme |

**Example output per household:**
- `fee_amount`: EUR fee paid (if above pivot)
- `rebate_amount`: EUR rebate received (if below pivot)
- `net_impact`: rebate_amount - fee_amount
- `metric_value`: Household's vehicle emissions (g/km)

**Computation formulas:**
```
If vehicle_emissions > pivot_point:
    fee = (vehicle_emissions - pivot_point) * fee_rate
    rebate = 0

If vehicle_emissions < pivot_point:
    fee = 0
    rebate = (pivot_point - vehicle_emissions) * rebate_rate

net_impact = rebate - fee
```

**Assumptions:**
1. One vehicle per household (can be extended for multi-vehicle)
2. Pivot point set at population average for revenue neutrality
3. Fee and rebate rates are symmetric by default
4. Households at exactly pivot point pay/receive nothing

## Data Requirements

The population table should include:

| Column | Type | Required | Description |
|--------|------|----------|-------------|
| `household_id` | int64 | Yes | Unique household identifier |
| `income` | float64 | Yes | Annual household income (EUR) for decile analysis |
| `vehicle_emissions_gkm` | float64 | Yes | Vehicle CO2 emissions (g/km) |

## Status

The server refuses this policy: its amounts have no public source and nothing computes it.
