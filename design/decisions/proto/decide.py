"""One model for every decision of a household: who faces it, what it can choose, how likely each option is.

A decision is a dictionary read in a JSON file. Rows are households, or groups of households. A policy
changes the dictionary (an aid, a condition, a barrier) or the prices of energy, never this file.
"""
import copy
import itertools
import numpy as np

NONE = {"bills": 1.0, "aid": 1.0}  # what a household without any barrier counts


def read(value, rows):
    """A number, a column {"column", "times"}, or a value for each group {"by", "values"}, for each row."""
    n = len(rows["_home"])
    if isinstance(value, dict) and "column" in value:
        return np.asarray(rows[value["column"]], float) * value.get("times", 1)
    if isinstance(value, dict):
        groups, at = np.unique(rows[value["by"]], return_inverse=True)
        return np.array([float(value["values"][str(g)]) for g in groups])[at]
    return np.broadcast_to(np.asarray(value, float), (n,))


def meets(rule, rows):
    """The one condition of the format: each column named holds a value of the list, or is within limits."""
    ok = np.ones(len(rows["_home"]), bool)
    for column, wanted in (rule or {}).items():
        if column == "choice":  # a choice inside another one: handled by the tree, not by a column
            continue
        if isinstance(wanted, dict):
            ok &= (rows[column] >= wanted.get("min", -np.inf)) & (rows[column] <= wanted.get("max", np.inf))
        else:
            ok &= np.isin(rows[column], wanted)
    return ok


def energy_after(option, rows):
    """Energy a year once the option is taken. Always from what the home burns now: never a sum of savings."""
    after = {}
    for column, change in option.get("energy", {}).items():
        now = rows[column]
        after[column] = (
            read(change["is"], rows) if "is" in change
            else now * change.get("times", 1) + change.get("plus", 0) * rows[change["of"]] if "of" in change
            else now * change.get("times", 1) + change.get("plus", 0)
        )
    return after


def aid_of(option, price, rows):
    aid = option.get("aid", 0)
    if not isinstance(aid, dict) or "amount" not in aid:
        return np.minimum(read(aid, rows), price)
    amount = read(aid["amount"], rows) * meets(aid.get("only_if"), rows)
    return np.minimum(amount, price * read(aid.get("at_most_share", 1), rows))


def leaves(decision):
    """Each final choice, and the parts it adds up: the choice it sits in, the options it joins, itself."""
    named = {o["name"]: o for o in decision["options"]}
    inside = {name: o.get("only_if", {}).get("choice") for name, o in named.items()}
    return [
        (o, [named[n] for n in filter(None, (inside[name], *o.get("together", ())))] + [o])
        for name, o in named.items()
        if name not in inside.values()
    ]


def factor(decision, rows):
    """What one euro of bill a year counts on the day of the choice."""
    rate, years = read(decision["interest"], rows), decision["years"]
    return np.where(rate > 0, (1 - (1 + rate) ** -years) / np.where(rate > 0, rate, 1), years) * decision.get("bill_weight", 1)


def cases(decision, rows):
    """Each barrier splits households in two: those it stops, those it does not. All combinations."""
    barriers = decision.get("barriers", [])
    for hit in itertools.product((False, True), repeat=len(barriers)):
        share, effect = np.ones(len(rows["_home"])), []
        for barrier, on in zip(barriers, hit, strict=True):
            part = read(barrier.get("share", 1), rows) * meets(barrier.get("who"), rows)
            share = share * (part if on else 1 - part)
            effect += [barrier["then"]] * on
        if share.any():
            yield share, effect


def values(decision, rows, prices, effects=()):
    """Value of each option (columns) for each row, without its constant. Minus infinity: cannot be taken."""
    found = []
    years, scale = factor(decision, rows), read(decision["sensitivity"], rows) / 1000
    bills = min([e.get("bills", 1) for e in effects], default=1)
    known = min([e.get("aid", 1) for e in effects], default=1)
    for _, parts in leaves(decision):
        can, cost, after = np.ones(len(years), bool), np.zeros(len(years)), dict(rows)
        for part in parts:
            price = read(part.get("price", 0), rows)
            aid = aid_of(part, price, rows) * known
            changed = energy_after(part, after)
            bill = sum((read(prices[c], rows) * (changed[c] - after[c]) for c in changed), start=np.zeros(len(years)))
            after.update(changed)
            cost = cost + price - aid + years * bills * (bill + read(part.get("bill", 0), rows))
            can &= meets(part.get("only_if"), rows)
            for e in effects:
                cost = cost + e.get("adds_cost", {}).get(part["name"], 0)
                can &= part["name"] not in e.get("forbids", ())
                if "loan_limit" in e:
                    left = np.maximum(price - aid - read(e["cash"], rows), 0)
                    a_year = left * e["loan_rate"] / (1 - (1 + e["loan_rate"]) ** -e["loan_years"])
                    can &= a_year <= e["loan_limit"] * rows["income"]
        found.append(np.where(can, scale * cost, -np.inf))
    return np.array(found).T


def choose(value, nests):
    """Logit; options inside another one compete with each other first. ``nests``: (columns, closeness)."""
    if nests == "cheapest":
        return (value == value.max(1, keepdims=True)) / (value == value.max(1, keepdims=True)).sum(1, keepdims=True)
    inside, upper = np.zeros_like(value), np.full((len(value), len(nests)), -np.inf)
    for k, (columns, closeness) in enumerate(nests):
        v = value[:, columns] / closeness
        top = v.max(1, keepdims=True)
        odds = np.where(np.isfinite(top), np.exp(v - np.where(np.isfinite(top), top, 0)), 0)
        total = odds.sum(1, keepdims=True)
        inside[:, columns] = odds / np.where(total > 0, total, 1)
        with np.errstate(divide="ignore"):
            upper[:, k] = closeness * (top[:, 0] + np.log(total[:, 0]))
    top = upper.max(1, keepdims=True)
    if not np.isfinite(top).all():
        raise ValueError("some households have no option left: every decision needs one that is always possible")
    outer = np.exp(upper - top)
    outer /= outer.sum(1, keepdims=True)
    for k, (columns, _) in enumerate(nests):
        inside[:, columns] *= outer[:, [k]]
    return inside


def nests_of(decision):
    if decision.get("model") == "cheapest":
        return "cheapest"
    groups = {}
    for i, (option, parts) in enumerate(leaves(decision)):
        top = parts[0] if "choice" in option.get("only_if", {}) else option
        groups.setdefault(top["name"], [[], top.get("closeness", 1.0)])[0].append(i)
    return [tuple(g) for g in groups.values()]


def constants_of(decision, rows):
    """Constant of each option for each row, zero when none was calibrated."""
    known, options = decision.get("constants"), leaves(decision)
    if known is None:
        return np.zeros((len(rows["_home"]), len(options)))
    groups, at = np.unique(rows[decision["group"]], return_inverse=True) if "group" in decision else (["all"], 0)
    table = np.array([known[str(g)] for g in groups])
    return np.broadcast_to(table[at], (len(rows["_home"]), len(options)))


def probabilities(decision, rows, prices, shift=0.0):
    """Chance of each option for each row that faces the decision."""
    constants = 0 if decision.get("model") == "cheapest" else constants_of(decision, rows) + shift
    return sum(
        share[:, None] * choose(values(decision, rows, prices, effects) + constants, nests_of(decision))
        for share, effects in cases(decision, rows)
    )


def observed(decision, group="all"):
    """Observed share of each option, nan when it is not given. Options that join others may leave it out."""
    share = [o.get("share", np.nan) for o, _ in leaves(decision)]
    return np.array([s["values"][group] if isinstance(s, dict) else s for s in share], float)


def settle(decision, end=0.5):
    """Replace a share known only between two limits by one value: 0 the lowest, 1 the highest, 0.5 between."""
    decision = copy.deepcopy(decision)
    for option in decision["options"]:
        if isinstance(option.get("share"), dict) and "between" in option["share"]:
            low, high = option["share"]["between"]
            option["share"] = low * (high / low) ** end
    return decision


def sensitivity_from_sales(decision, rows):
    """How many % more are sold if all is 10 % cheaper: the same thing as a sensitivity, for people."""
    w, share = rows["_weight"] * rows["_chance"], np.nan_to_num(observed(decision))
    spent = sum(s * np.average(read(o.get("price", 0), rows), weights=w) for s, (o, _) in zip(share, leaves(decision), strict=True))
    bought = sum(s for s, (o, _) in zip(share, leaves(decision), strict=True) if "price" in o)
    return -(decision["sales_if_10_percent_cheaper"] / 10) / (spent / bought / 1000 * (1 - bought))


def start(decision, rows):
    """Add what only this decision knows, the same for all at the start: {"panels": "none"}. Never replaces a column."""
    return {**{c: np.full(len(rows["_home"]), v) for c, v in decision.get("start", {}).items()}, **rows}


def calibrate(decision, rows, prices):
    """Read the constants on the shares observed, for the prices, aids and barriers of that year."""
    decision = {**settle(decision), "constants": {}}
    rows = pick(rows, meets(decision.get("who"), rows))
    if "sales_if_10_percent_cheaper" in decision:
        decision["sensitivity"] = sensitivity_from_sales(decision, rows)
    nests, parts = nests_of(decision), [(s, values(decision, rows, prices, e)) for s, e in cases(decision, rows)]
    closeness = np.ones(len(leaves(decision)))
    for columns, c in nests:
        closeness[columns] = c
    labels = rows[decision["group"]] if "group" in decision else np.full(len(rows["_home"]), "all")
    names = [o["name"] for o, _ in leaves(decision)]
    joins = {i: [names.index(n) for n in o["together"]] for i, (o, _) in enumerate(leaves(decision)) if "together" in o and "share" not in o}
    for group in np.unique(labels):
        at = labels == group
        w, given, c = rows["_weight"][at] * rows["_chance"][at], observed(decision, str(group)), np.zeros(len(names))
        rest = [i for i in np.flatnonzero(np.isnan(given)) if i not in joins]
        if len(rest) > 1 or (given <= 0).any() or np.nansum(given) > 1 + 1e-9 or (not rest and not joins and abs(given.sum() - 1) > 1e-9):
            raise ValueError(f"{decision['name']}: give the share of every option but one, above 0, adding up to 1 at most")
        for _ in range(5000):
            p = np.average(sum(s[at, None] * choose(v[at] + c, nests) for s, v in parts), axis=0, weights=w)
            if not p.all():
                raise ValueError(f"{decision['name']}: nobody can take an option that is observed")
            wanted = np.where(np.isnan(given), p, given)
            if rest:
                wanted[rest] += 1 - wanted.sum()
            if np.abs(gap := np.log(wanted / p)).max() < 1e-13:
                break
            c = c + closeness.min() * gap
            for i, those in joins.items():  # as if each were chosen without looking at the other
                c[i] = c[those].sum() - (len(those) - 1) * c[rest[0]]
        decision["constants"][str(group)] = (c - c[0]).tolist()
    return decision


# --- several decisions, one after the other, over the years ---------------------------------------------------

def pick(rows, at):
    return {k: v[at] for k, v in rows.items()}


def join(parts):
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def merge(rows, columns):
    """Add up the chances of a household to be in the same situation: few situations, whatever the years."""
    key = rows["_home"].astype(np.int64)
    for c in columns:
        codes = np.unique(rows[c], return_inverse=True)[1]
        key = key * (codes.max() + 1) + codes
    _, first, at = np.unique(key, return_index=True, return_inverse=True)
    chance = np.bincount(at, rows["_chance"])
    out = pick(rows, first)
    for c, v in rows.items():
        if v.dtype.kind == "f" and c not in ("_chance", "_weight"):
            out[c] = np.bincount(at, v * rows["_chance"]) / chance
    return {**out, "_chance": chance}


def shift_of(decision, year, rows):
    """How the shares observed in the whole country moved since the year of the constants."""
    now, then, options = {}, {}, leaves(decision)
    for i, (option, _) in enumerate(options):
        series = option.get("share_by_year")
        if series is None:
            continue
        then[i] = series["values"][str(series["base"])]
        if str(year) in series["values"]:
            now[i] = series["values"][str(year)]
        else:  # the shares follow what households own, for example for used cars
            (column, value), = series["then_follows"].items()
            w = rows["_weight"] * rows["_chance"]
            now[i] = min(1.0, series["times"] * w[rows[column] == value].sum() / w.sum())
    rest = lambda s: (1 - sum(s.values())) or 1.0
    clip = lambda s: min(max(s, 1e-12), 1 - 1e-12)
    return np.array([np.log(clip(now[i]) / clip(then[i])) if i in now else np.log(rest(now) / rest(then)) for i in range(len(options))]) if now else 0.0


def step(decision, rows, prices, year, rng=None):
    """One decision, one year. Without ``rng`` each household is split between its options; with it, one is drawn."""
    faces = meets(decision.get("who"), rows)
    inside, shift = pick(rows, faces), shift_of(decision, year, rows)
    if not faces.any():
        return rows, inside, np.zeros((0, len(leaves(decision))))
    p = probabilities(decision, inside, prices, shift)
    rate = read(decision.get("rate", 1), inside)
    if rng is not None:  # draws are made for every household, so that a policy does not move those of others
        n = len(faces)
        face, taste = rng.random(n)[faces], rng.gumbel(size=(n, p.shape[1]))[faces]
        with np.errstate(divide="ignore"):
            taken = (np.log(p) + taste).argmax(1)
        chance = (face < rate)[:, None] * (taken[:, None] == np.arange(p.shape[1]))
    else:
        chance = rate[:, None] * p
    parts = [pick(rows, ~faces), {**inside, "_chance": inside["_chance"] * (1 - chance.sum(1))}]
    for i, (_, parts_of) in enumerate(leaves(decision)):
        new = {**inside, "_chance": inside["_chance"] * chance[:, i]}
        for part in parts_of:
            new.update(energy_after(part, new))
            new.update({c: np.full(len(chance), v) for c, v in part.get("sets", {}).items()})
        parts.append(new)
    rows = join([pick(q, q["_chance"] > 0) for q in parts])
    return rows, inside, chance


def run(decisions, rows, years, prices, seed=None):
    """Every year, every decision in the order of the list. Yields the year, the rows and what was chosen."""
    columns = sorted({c for d in decisions for o in d["options"] for c in o.get("sets", {})})
    for year in years:
        chosen = {}
        for k, decision in enumerate(decisions):
            rng = None if seed is None else np.random.default_rng([seed, year, k])
            rows, inside, chance = step(decision, rows, prices[year], year, rng)
            chosen[decision["name"]] = (inside, chance)
            rows = merge(rows, columns)
        yield year, rows, chosen
