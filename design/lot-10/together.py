"""Prototype, step 6: a carbon tax and a cheque in one run, with the code of today (`add_up`), against the law in force."""
import sys; sys.path[:0] = [sys.argv[1], sys.argv[5]]
import io, contextlib, time
with contextlib.redirect_stdout(io.StringIO()):
    sys.argv = [sys.argv[0], *sys.argv[1:]]; exec(open(sys.argv[1] + "/combined.py").read())
from reformlab.orchestrator.steps import add_up
right = np.stack([D[k] for k in range(4)])  # one right per line (B)
def cheque(factor):
    v = (right * amount).sum(0) * factor
    return pa.table({"household_id": pop["household_id"], "income": pop["income"].cast(pa.float64()), "energy_cheque": v, "disposable_income": inc + v})
def tax(rate): return simulate_household_carbon_tax(pop, current_law([2026], rate), 2026)[0].drop_columns([WEIGHT])
WEIGHT = "household_weight"
t0 = time.time(); types = ["carbon_tax", "energy_voucher"]
law, reform = (add_up([tax(r), cheque(f)], types) for r, f in ((44.6, 1), (100.0, 2)))
print("columns", reform.column_names, "seconds", round(time.time() - t0, 2))
change = reform["disposable_income"].to_numpy() - law["disposable_income"].to_numpy()
expected = (right * amount).sum(0) - extra
print("largest gap to the sum of the two effects, EUR", np.abs(change - expected).max())
print("mean effect by tenth, EUR", by(change) / by(np.ones(len(w)))); print("budget of the State, MEUR", -(change @ w) / 1e6)
