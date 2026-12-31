# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""The decisions that households can take: those of the populations, the examples, those of a user."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends

from reformlab.computation.openfisca_api_adapter import CANNOT_BE_COMPUTED
from reformlab.investment import (
    Decision,
    InvestmentRun,
    assumptions_of,
    check_together,
    decisions_taken,
    list_examples,
    load_decisions,
    read_decision,
    values_of,
)
from reformlab.investment.decision import CHANGED_BY_A_POLICY, ROLES
from reformlab.orchestrator.panel import meaning
from reformlab.population.library import PopulationLibrary
from reformlab.population.table import PopulationError, column_names
from reformlab.rules.numbers import TENTH
from reformlab.server.dependencies import get_population_library
from reformlab.server.models import DecisionItem, DecisionOption, DecisionRequest, InvestmentParameter
from reformlab.templates.household_policies import POLICIES
from reformlab.templates.purchase_aid import STATE
from reformlab.text import Refusal, Text, in_both, listed, said

if TYPE_CHECKING:
    from reformlab.templates.schema import PolicyParameters

router = APIRouter()


@dataclass(frozen=True)
class _Known:
    """What a population says: the columns of its table, how to say their values, and its decisions."""

    id: str
    columns: list[str]
    words: Mapping[str, Mapping[str, Any]]
    decisions: tuple[Decision, ...]


def _known(library: PopulationLibrary) -> list[_Known]:
    """Read what every population says. One that cannot be used says so in the list of populations."""
    known = []
    for name in library.ids():
        try:
            found = library.find(name)
            columns, decisions = column_names(found.data_path), load_decisions(found.data_path.parent)
        except (PopulationError, OSError):
            continue
        known.append(_Known(name, columns, found.recipe.get("values", {}), decisions))
    return known


@router.get("", response_model=dict[str, list[DecisionItem]])
def list_decisions(
    library: PopulationLibrary = Depends(get_population_library),
) -> dict[str, list[DecisionItem]]:
    """List every decision, with the populations that can take it, and why the others cannot.

    Two populations can describe the same one, each with its own values: it is there twice.
    """
    known = _known(library)
    items = []
    for one in known:
        for i, decision in enumerate(one.decisions):
            asked = [before.id for before in one.decisions[: i + 1]]  # it can follow those before it
            items.append(_described(decision, asked, known, one.id))
    for name in list_examples():
        (decision,) = decisions_taken([name], ())
        items.append(_described(decision, [name], known))
    return {"decisions": items}


@router.post("", response_model=DecisionItem)
def check_decision(
    body: DecisionRequest, library: PopulationLibrary = Depends(get_population_library)
) -> DecisionItem:
    """Read a decision that a user wrote, or refuse it with what to correct.

    ``before``: the decisions that households take before this one, when it depends on them.
    """
    return _described(read_decision(body.written), [*body.before, body.written], _known(library))


def _described(
    decision: Decision,
    asked: Sequence[str | Mapping[str, Any]],
    populations: Sequence[_Known],
    of: str | None = None,
) -> DecisionItem:
    """Describe a decision for the screen, and check it with each population, or with the one it is ``of``."""
    problems = {}
    words: dict[str, Text] = {}  # of this decision, and of those before it: it can read their columns
    checked = [one for one in populations if of in (None, one.id)]
    for one in checked:
        try:
            taken = decisions_taken(asked, one.decisions)
            words |= {name: word for other in taken for name, word in other.words.items()}
            check_together(taken, (), [*one.columns, TENTH])
        except Refusal as exc:
            problems[one.id] = exc.why
    written, parameters = decision.written, parameters_of([decision])
    groups = {word for one in parameters if isinstance(one.value, dict) for word in (one.by, *one.value)}
    known = _words({one.by for one in parameters if one.by}, {}, populations)
    ways, keys = written.get("ways", [written]), iter(decision.names_of_options)
    return DecisionItem(
        id=decision.id,
        name=decision.name,
        population=of,
        who=_who(decision, words, populations),
        first_year=decision.first_year,
        options=[
            DecisionOption(
                id=option.id,
                key=next(keys),
                way=in_both(way.name) if len(decision.ways) > 1 else None,
                name=option.name,
                values={
                    key: name
                    for key in ("share", "price", "tax", "bill")
                    if (name := _value_behind(given.get(key)))
                },
                aid=_values_of_aid(given.get("aid", [])),
            )
            for way, its_own in zip(decision.ways, ways, strict=True)
            for option, given in zip(way.options, its_own["options"], strict=True)
        ],
        parameters=parameters,
        classes={name: [label for label, _ in rules] for name, rules in decision.classes.items()},
        words={word: said_so for word, said_so in known.items() if word in groups} | dict(decision.words),
        assumptions=[*([decision.check] if decision.check else []), *assumptions_of([decision])],
        populations=[one.id for one in checked if one.id not in problems],
        problems=problems,
        written=dict(written),
    )


def _value_behind(number: Any) -> str | None:
    """Return the name of the documented value that a number of a decision starts from."""
    name = number.get("value") if isinstance(number, Mapping) else number
    return name if isinstance(name, str) else None


def _values_of_aid(aid: Any) -> dict[str, str]:
    """Return the value behind what each payer gives."""
    parts = aid if isinstance(aid, list) else [{"paid_by": STATE, "amount": aid}]
    return {part["paid_by"]: name for part in parts if (name := _value_behind(part["amount"]))}


def _words(
    columns: Collection[str], own: Mapping[str, Text], populations: Sequence[_Known]
) -> dict[str, Text]:
    """Say columns and what they hold, in the words of the decisions, else in those of the populations."""
    words = {column: name for column in columns if (name := meaning(column))}
    for column in columns:
        for one in populations:
            words |= {value: Text(**word) for value, word in one.words.get(column, {}).items()}
    return words | dict(own)


def _who(decision: Decision, words: Mapping[str, Text], populations: Sequence[_Known]) -> Text:
    """Say which households decide: "Households with “Type of dwelling” = house and “Heating” = gas"."""
    said_so = []
    for column, accepted in decision.who.accepted.items():
        labels = _words([column], words, populations)
        name = labels.get(column, Text.same(column))
        if not isinstance(accepted, tuple):
            said_so.append(Text(f"“{name.en}” within limits", f"« {name.fr} » entre des limites"))
            continue
        values = listed([labels.get(str(value), str(value)) for value in accepted])
        said_so.append(Text(f"“{name.en}” = {values.en}", f"« {name.fr} » = {values.fr}"))
    if not said_so:
        return Text("All households", "Tous les ménages")
    both = Text(" and ".join(text.en for text in said_so), " et ".join(text.fr for text in said_so))
    return Text(f"Households with {both.en}", f"Les ménages avec {both.fr}")


def parameters_of(decisions: Sequence[Decision], *roles: str) -> list[InvestmentParameter]:
    """Return the values behind some decisions, with their source and their range: all, or those of a role."""
    return [
        InvestmentParameter(
            **{**entry, "role": ROLES[entry["role"]]},
            can_change=entry["role"] in CHANGED_BY_A_POLICY,
            tested_range=tested,
        )
        for entry, tested in values_of(decisions)
        if not roles or entry["role"] in roles
    ]


def investment_run(
    asked: Sequence[str | Mapping[str, Any]],
    changes: Mapping[str, Mapping[str, Any]],
    policies: Sequence[PolicyParameters],
    population_path: Path | None,
    years: range,
    reference: tuple[PolicyParameters, ...] | None,
    with_range: bool = True,
) -> InvestmentRun:
    """Prepare what households decide during a run, or refuse it with the reason.

    Args:
        asked: See ``decisions_taken``. A decision that a policy changes is taken too.
        changes: What the policies change in each decision.
        policies: Those computed on the table of households.
        reference: The laws that the effects are compared with. None: the absence of these policies.
        with_range: Whether every documented variant is needed: one calculation for each.
    """
    from reformlab.interfaces.api import load_population

    if population_path is None:
        raise Refusal(
            Text(
                "The investment decisions of households cannot be simulated",
                "Les décisions d'investissement des ménages ne peuvent pas être simulées",
            ),
            Text("No population was chosen", "Aucune population n'a été choisie"),
            Text("Choose a population", "Choisissez une population"),
        )
    if others := [policy for policy in policies if not POLICIES[policy.policy_type].formula]:
        name = POLICIES[others[0].policy_type].name
        possible = listed([about.name for about in POLICIES.values() if about.formula])
        raise Refusal(
            Text("These policies cannot be simulated together", "Ces politiques ne se simulent pas ensemble"),
            Text(
                f"Households cannot take decisions during a run about this policy: {name.en}",
                f"Les ménages ne peuvent pas décider pendant une simulation de cette politique : {name.fr}",
            ),
            Text(
                f"Simulate it without decisions, or keep among the policies: {possible.en}",
                f"Simulez-la sans décisions, ou gardez parmi les politiques : {possible.fr}",
            ),
        )
    own = load_decisions(population_path.parent)
    written = {read_decision(one).id for one in asked if isinstance(one, Mapping)}
    decisions = decisions_taken([*asked, *(name for name in changes if name not in written)], own)
    households = load_population(population_path).tables["default"]
    run = InvestmentRun(decisions, households, tuple(policies), years, changes=changes, reference=reference)
    try:
        # Computed here, it is kept: what is wrong is refused before the run starts
        run.entry if with_range else run.offers()
    except ValueError as exc:  # a year without a rate: the same answer as without these decisions
        fix = Text(
            "Correct the policy or the years simulated", "Corrigez la politique ou les années simulées"
        )
        raise Refusal(CANNOT_BE_COMPUTED, said(exc), fix) from exc
    return run
