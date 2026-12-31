# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What the figures of an example family are worth, and what to check in its description.

The published figures are in ``validation/example_families/published.csv``: a test holds ``not_compared``
against this file.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

import pyarrow as pa

from reformlab.computation.example_families import Family
from reformlab.templates.benefits import LINES, benefit_parameters, monthly_minimum_wage
from reformlab.text import Text, number

OLD_AGE = 64  # from then on, a disabled person can receive the old-age minimum income
RENTS_COMPARED = (400, 700)
TAXED_WAGE_COMPARED = 3_400  # EUR gross a month: 30,000 of taxable income a year
HIGH_MONTHLY_INCOME = 10_000  # EUR: above, ask if it is the income of a year

#: What a person has to know to read the figures, said once.
LIMITS = (
    Text(
        "A family that you describe, which asks for all it is entitled to. This is neither a cost nor the "
        "average of families",
        "Une famille que vous décrivez, qui demande tout ce à quoi elle a droit. Ce n'est ni un coût, ni la "
        "moyenne des familles",
    ),
    Text(
        "The scale is the one of November 2026, as if benefits had always had it. The family has the same "
        "life every month, and everyone was born on 1 January: two children of the same age are twins. "
        "School start is paid once a year, and the income tax is the one of 2026 on the incomes of 2025: "
        "both are divided by twelve",
        "Le barème est celui de novembre 2026, comme si les prestations l'avaient toujours eu. La famille a "
        "la même vie tous les mois, et chacun est né un 1er janvier : deux enfants du même âge sont jumeaux. "
        "La rentrée scolaire est versée une fois par an, et l'impôt est celui de 2026 sur les revenus de "
        "2025 : les deux sont divisés par douze",
    ),
    Text(
        "Mainland France, private rental and not social housing, no savings, no alimony for a lone parent. "
        "Two adults declare their taxes together. A disabled adult has a rate of 80% or more and the card "
        "that lowers the tax. A pension is a retirement pension",
        "France métropolitaine, location dans le privé et non en HLM, pas d'épargne, pas de pension "
        "alimentaire pour un parent isolé. Deux adultes déclarent leurs impôts ensemble. Un adulte handicapé "
        "a un taux de 80 % ou plus et la carte qui réduit l'impôt. Une pension est une retraite",
    ),
    Text(
        "Left out: unemployment benefit, invalidity pension, students and their grants, childcare aid, the "
        "Christmas bonus, the grant for a birth, the increase of the AAH for independent living, the energy "
        "voucher and local aid",
        "Absents : allocations de chômage, pension d'invalidité, étudiants et bourses, aide à la garde "
        "d'enfants, prime de Noël, prime à la naissance, majoration de l'AAH pour la vie autonome, chèque "
        "énergie et aides locales",
    ),
    Text(
        "'Verified' means: with the law in force, for a family of a kind that we compared with published "
        "figures. For the others, the answer says which amounts were not compared, and why. A reform has no "
        "published figure: it is never verified",
        "« Vérifié » veut dire : avec la loi en vigueur, pour une famille d'une sorte que nous avons "
        "comparée à des chiffres publiés. Pour les autres, la réponse dit quels montants ne l'ont pas été, "
        "et pourquoi. Une réforme n'a pas de chiffre publié : elle n'est jamais vérifiée",
    ),
)

_RSA_AND_BONUS = {"rsa", "activity_bonus"}
_ALL_BUT_WAGES = set(LINES) - {"net_wages"}


@dataclass(frozen=True)
class NotCompared:
    """The lines never compared with a published figure for this kind of family, and what makes it so."""

    lines: list[str]
    because: list[Text]


def not_compared(family: Family) -> NotCompared:
    """Say which amounts of a family were never compared, with the law in force."""
    found = [(why, lines) for why, applies, lines in _kinds(family) if applies]
    concerned = set[str]().union(*(lines for _, lines in found))
    return NotCompared([name for name in LINES if name in concerned], [why for why, _ in found])


def _kinds(family: Family) -> Iterator[tuple[Text, bool, set[str]]]:
    """Return what no published family has, whether this one has it, and the lines that it changes."""
    adults, children = family.adults, family.children
    disabled = any(adult.disabled for adult in adults)
    earning = [adult for adult in adults if adult.wage]
    old = any(adult.age >= OLD_AGE for adult in adults)
    pension = any(adult.pension for adult in adults)
    yield Text("a pension", "une retraite"), pension, _ALL_BUT_WAGES - {"old_age_minimum"}
    yield (
        Text(
            f"a wage and an adult of {OLD_AGE} or more", f"un salaire et un adulte de {OLD_AGE} ans ou plus"
        ),
        old and bool(earning),
        {"old_age_minimum", "disability_aid"},
    )
    combined = disabled and (bool(earning) or pension or bool(children) or old)
    yield Text("a disability", "un handicap"), disabled and not combined, {"income_tax", "activity_bonus"}
    yield (
        Text(
            f"a disability with an income, a child or an adult of {OLD_AGE} or more",
            f"un handicap avec un revenu, un enfant ou un adulte de {OLD_AGE} ans ou plus",
        ),
        combined,
        _ALL_BUT_WAGES,
    )
    yield Text("two wages", "deux salaires"), len(earning) > 1, _ALL_BUT_WAGES
    yield Text("more than three children", "plus de trois enfants"), len(children) > 3, _ALL_BUT_WAGES
    yield (
        Text("a child under 3", "un enfant de moins de 3 ans"),
        min(children, default=3) < 3,
        _RSA_AND_BONUS,
    )
    young = [age for age in children if age < 3]
    yield (
        Text("twins under 3", "des jumeaux de moins de 3 ans"),
        len(set(young)) < len(young),
        {"young_child"},
    )
    yield (
        Text("a child of 14 or more", "un enfant de 14 ans ou plus"),
        max(children, default=0) >= 14,
        {"family_allowances", "school_start"},
    )
    yield (
        Text("an adult under 25", "un adulte de moins de 25 ans"),
        min(adult.age for adult in adults) < 25,
        _RSA_AND_BONUS,
    )
    yield Text("a home without a rent", "un logement sans loyer"), family.home != "tenant", _RSA_AND_BONUS
    low, high = RENTS_COMPARED
    yield (
        Text(
            f"a rent under {low} or above {high}, or another zone than 2",
            f"un loyer sous {low} ou au-dessus de {high}, ou une autre zone que la 2",
        ),
        family.home == "tenant" and not (family.zone == 2 and low <= family.rent <= high),
        {"housing_aid"},
    )
    yield (
        Text("a wage above the minimum wage", "un salaire au-dessus du Smic"),
        any(adult.wage > round(monthly_minimum_wage(), 2) for adult in earning),
        {"net_wages"},
    )
    highest = number(TAXED_WAGE_COMPARED, ",.0f")
    yield (
        Text(f"a wage above {highest.en} EUR", f"un salaire au-dessus de {highest.fr} €"),
        any(adult.wage > TAXED_WAGE_COMPARED for adult in earning),
        {"income_tax"},
    )


def remarks(families: Sequence[Family], changes: Mapping[str, float]) -> list[Text]:
    """Say what looks like a typing mistake, and what a reader may take for one."""
    return [*_on_families(families), *_on_changes(changes)]


def ranges_of_disability_aid(described: pa.Table, curve: pa.Table | None = None) -> Iterator[Text]:
    """Give the range of the AAH with a pension and a wage, which comes from two readings of the law.

    A curve by wage can meet the two together where the family described does not.
    """
    ends = [end for end in ("", "_after") if f"disability_aid{end}" in described.column_names]
    along = _largest_gaps(curve, ends) if curve is not None else {}
    for row in described.to_pylist():
        rank, ranges = row["family"], []
        for end in ends:
            pair = [row[f"disability_aid{one}{end}"] for one in ("_lowest", "")]
            if pair not in ranges:  # the change of the law may not touch it
                ranges.append(pair)
        gap = max(highest - lowest for lowest, highest in ranges)
        farthest = along.get(rank, 0)
        if max(gap, farthest) < 0.01:
            continue
        en, fr = [], []
        if gap >= 0.01:
            shown = [[number(value, ",.2f") for value in pair] for pair in ranges]
            en += [", then after the change ".join(f"{low.en} to {high.en}" for low, high in shown)]
            fr += [", puis après le changement ".join(f"{low.fr} à {high.fr}" for low, high in shown)]
            en, fr = [f"is {en[0]} EUR a month"], [f"est de {fr[0]} € par mois"]
        if farthest >= 0.01:
            most = number(farthest, ",.2f")
            en += [f"can be up to {most.en} EUR a month lower along the curve"]
            fr += [f"peut être plus basse de {most.fr} € par mois au plus le long de la courbe"]
        yield Text(
            f"Family {rank}: the disability allowance {' and '.join(en)}. The disposable income can be lower "
            "by as much. This is not checked with a pension and a wage together: the law takes 20% off some "
            "pensions, and we are not certain that a retirement pension is one of them. The amounts shown "
            "take these 20% off",
            f"Famille {rank} : l'AAH {' et '.join(fr)}. Le revenu disponible peut être plus bas d'autant. Ce "
            "n'est pas vérifié avec une pension et un salaire ensemble : la loi retire 20 % à certaines "
            "pensions, et nous ne sommes pas certains que la retraite en fasse partie. Les montants montrés "
            "retirent ces 20 %",
        )


def _largest_gaps(curve: pa.Table, ends: Sequence[str]) -> dict[int, float]:
    """Return, for each family, how far the two readings are at most along its curve."""
    gaps: dict[int, float] = {}
    for row in curve.to_pylist():
        for end in ends:
            gap = row[f"disability_aid{end}"] - row[f"disability_aid_lowest{end}"]
            gaps[row["family"]] = max(gap, gaps.get(row["family"], 0))
    return gaps


def _on_families(families: Sequence[Family]) -> Iterator[Text]:
    for rank, family in enumerate(families, 1):
        for income in (adult.wage + adult.pension for adult in family.adults):
            if income > HIGH_MONTHLY_INCOME:
                shown = number(income, ",.0f")
                yield Text(
                    f"Family {rank}: is {shown.en} EUR the income of a month? If it is the one of a year, "
                    "divide it by twelve",
                    f"Famille {rank} : {shown.fr} €, est-ce le revenu d'un mois ? Si c'est celui d'une "
                    "année, divisez-le par douze",
                )
        if not family.children and all(adult.age < 25 for adult in family.adults):
            yield Text(
                f"Family {rank}: the RSA starts at 25, or earlier with a child. Those who have worked for "
                "two of the last three years can receive it before, and are not counted",
                f"Famille {rank} : le RSA commence à 25 ans, ou plus tôt avec un enfant. Qui a travaillé "
                "deux des trois dernières années peut le recevoir avant, et n'est pas compté",
            )


def _on_changes(changes: Mapping[str, float]) -> Iterator[Text]:
    """The old-age minimum income is limited by an amount and by a ceiling: raise one alone, and it stays."""
    parameters = benefit_parameters()
    for end, whose in (
        ("one", Text("a person alone", "d'une personne seule")),
        ("couple", Text("two persons who receive it", "de deux personnes qui le reçoivent")),
    ):
        names = (f"old_age_amount_{end}", f"old_age_ceiling_{end}")
        values = {name: changes.get(name, parameters[name].in_force) for name in names}
        highest = max(values.values())
        if min(values.values()) < highest and any(changes.get(name) == highest for name in names):
            yield Text(
                f"The old-age minimum income of {whose.en} is above neither the highest amount nor the "
                "income guaranteed. To raise it, change both",
                f"Le minimum vieillesse {whose.fr} ne dépasse ni le montant le plus haut, ni le revenu "
                "garanti. Pour l'augmenter, changez les deux",
            )
