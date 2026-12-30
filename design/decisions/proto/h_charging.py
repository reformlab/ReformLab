"""(h) Charging place as a barrier, against the gap between houses and flats. NOT blind: both figures were read before."""
PLACE = {"house": 0.828, "flat": 0.627}       # households with a car and a reserved place, INSEE RP2023 (census_barriers.py)
SHARE = {"house": 0.207, "flat": 0.121}       # electric among new cars, 2022, SDES media/7186
ALL_ELSE_EQUAL = 0.056                        # SDES logit, same file, table 2: effect of living in a flat
print("electric in flats / in houses: %.2f if only the place stops them ; %.2f observed ; %.2f observed, all else equal" % (
    PLACE["flat"] / PLACE["house"], SHARE["flat"] / SHARE["house"], (SHARE["house"] - ALL_ELSE_EQUAL) / SHARE["house"]))
print("constant of the heat pump as euros: %.0f" % (1.439341 / 0.0964 * 1000), "; roof aid of 2,000 EUR, paid to households who would insulate anyway: %.0f %%" % (100 * 16.908 / 20.001))
