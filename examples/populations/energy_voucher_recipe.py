# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""What two populations of France say of the energy voucher: its sources, its range, and the comparison with
published figures, those that fail included.
"""

from __future__ import annotations

import runpy
from pathlib import Path

import numpy as np
import pyarrow as pa
from french_figures import (
    POPULATIONS,
    Compared,
    explained,
    in_french,
)

from reformlab.data.weights import household_weights
from reformlab.governance.hashing import hash_file
from reformlab.population.synthesis import (
    Check,
    Figure,
    Source,
    Step,
)
from reformlab.templates.current_law import voucher_in_force
from reformlab.templates.energy_voucher import ENTITLED, simulate_energy_voucher
from reformlab.text import Text, number

STUDY = POPULATIONS.parents[1] / "validation" / "energy_voucher_2021" / "study.py"
POLICY = "energy_voucher"
YEAR = 2026

_READ = "2026-12-30"
_QUOTED = Text("not given: the figures are quoted", "non donnée : les chiffres sont cités")
SOURCES = [
    Source(
        "K",
        "Service-public.gouv.fr, Chèque énergie (F33667)",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F33667",
        "2025-10-17",
        _READ,
        _QUOTED,
    ),
    Source(
        "L",
        "DREES, Minima sociaux et prestations sociales 2022, fiche 35, Le chèque énergie",
        "https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-11/"
        "MINIMA22-MAJ%20Fiche%2035%20-%20Le%20ch%C3%A8que%20%C3%A9nergie.pdf",
        "2022-11",
        _READ,
        _QUOTED,
    ),
    Source(
        "M",
        "Cour des comptes, Le chèque énergie, tableau 12, page 63",
        "https://www.ccomptes.fr/sites/default/files/2022-02/20220224-rapport-cheque-energie.pdf",
        "2022-02-24",
        _READ,
        _QUOTED,
    ),
    Source(
        "N",
        "Sénat, projet de loi de finances pour 2027, rapport général n° 156, tome III, annexe 11, volume 1",
        "https://www.senat.fr/rap/l26-156-311-1/l26-156-311-1_mono.html",
        "2026-11-19",
        _READ,
        _QUOTED,
    ),
    Source(
        "P",
        "Sénat, projet de loi de finances pour 2027, avis n° 157, tome II",
        "https://www.senat.fr/rap/a26-157-2/a26-157-2_mono.html",
        "2026-11-19",
        _READ,
        _QUOTED,
    ),
]

NO_FILE = Text(
    "assumption: no open file gives this value", "hypothèse : aucun fichier ouvert ne donne cette valeur"
)
# The range of who is entitled to the voucher: the assumptions that each one changes in a description
RANGE: dict[str, tuple[dict[str, float], Text]] = {
    "voucher_all_income": (
        {"others_counted": 0},
        Text(
            "In a home with several tax households, the one with the electricity contract has all the income",
            "Dans un logement où vivent plusieurs foyers fiscaux, celui du contrat d'électricité a tout le "
            "revenu",
        ),
    ),
    "voucher_taxed_85": (
        {"taxed": 0.85},
        Text(
            "The reference tax income is 85% of the declared income, instead of 90%",
            "Le revenu fiscal de référence est de 85 % du revenu déclaré, au lieu de 90 %",
        ),
    ),
    "voucher_taxed_95": (
        {"taxed": 0.95},
        Text(
            "The reference tax income is 95% of the declared income, instead of 90%",
            "Le revenu fiscal de référence est de 95 % du revenu déclaré, au lieu de 90 %",
        ),
    ),
    "voucher_other_ranks": (
        {"same_rank": 0.67},
        Text(
            "Households do not have the same rank by declared income and by living standard: strength of the "
            "link 0.67, a correlation of 0.9",
            "Les ménages n'ont pas le même rang selon le revenu déclaré et selon le niveau de vie : force du "
            "lien 0,67, soit une corrélation de 0,9",
        ),
    ),
}


def made_again(folder: Path) -> Step:
    """Say that the files of ``RANGE`` were made by the same steps, with their fingerprints."""
    return Step(
        Text("Make the population again for the range", "Population refaite pour la fourchette"),
        Text(
            "The same steps with another assumption: sensitivity.json says which one. Each file holds the "
            "only column that changes, the tax income.",
            "Les mêmes étapes avec une autre hypothèse : sensitivity.json dit laquelle. Chaque fichier ne "
            "contient que la colonne qui change, le revenu fiscal.",
        ),
        [
            Figure(_fingerprint_of(path), hash_file(path))
            for path in (folder / f"{name}.parquet" for name in RANGE)
        ],
    )


def _fingerprint_of(path: Path) -> Text:
    return Text(f"SHA-256 of {path.name}", f"SHA-256 de {path.name}")


def entitled(households: pa.Table) -> tuple[np.ndarray, np.ndarray]:
    """Return the voucher of each row under the scale in force, and the households entitled to it."""
    voucher, _ = simulate_energy_voucher(households, voucher_in_force([YEAR]), YEAR)
    return voucher["energy_voucher"].to_numpy(), voucher[ENTITLED].to_numpy() * household_weights(households)


def figures_of_2025(households: pa.Table) -> list[Compared]:
    """Compare the voucher of 2025 with what was published."""
    voucher, count = entitled(households)
    in_2021 = runpy.run_path(str(STUDY))["published"]()["households"]
    overseas = 5_887.1 - float(in_2021["value"])  # L: all France, less mainland France
    return [
        Compared(
            Text("Mean energy voucher in 2025", "Chèque énergie moyen en 2025"),
            round(float(voucher @ count / count.sum()), 1),
            151.43,
            Text("EUR a year", "€ par an"),
            Text("Sénat (P), vouchers sent", "Sénat (P), chèques envoyés"),
            0.05,
            POLICY,
        ),
        Compared(
            Text(
                "Households entitled to the energy voucher in 2025",
                "Ménages ayant droit au chèque énergie en 2025",
            ),
            round(float(count.sum()) / 1e3, 1),
            5_500 - overseas,
            Text("thousand households", "milliers de ménages"),
            Text(
                "Sénat (N), about 5.5 million, less overseas: our calculation. It is the number of vouchers "
                "sent before 2025, under the former rule",
                "Sénat (N), environ 5,5 millions, moins l'outre-mer : notre calcul. C'est le nombre de "
                "chèques envoyés avant 2025, avec l'ancienne règle",
            ),
            float(in_2021["tolerance"]),
            POLICY,
            ours=True,
        ),
    ]


def checks_with_published_figures(households: pa.Table) -> list[Check]:
    """Compare the voucher of 2021, then the one of 2025, with what was published.

    The campaign of 2021 is that of ``validation/energy_voucher_2021``: the homes before they are joined to
    this population, with the rule and the incomes of 2021.
    """
    study = runpy.run_path(str(STUDY))
    ours, other_ranks, published = study["obtained"](), study["obtained"](0.67), study["published"]()
    thousands, euros = Text("thousand households", "milliers de ménages"), Text("EUR a year", "€ par an")
    share = Text("% of the households", "% des ménages")
    mainland = Text(
        "DREES (L), page 280, less the vouchers sent overseas: our calculation",
        "DREES (L), page 280, moins les chèques envoyés outre-mer : notre calcul",
    )
    model = Text(
        "Cour des comptes (M), table 12: a model of the ministry, for the voucher of 2019",
        "Cour des comptes (M), tableau 12 : un modèle du ministère, pour le chèque de 2019",
    )

    def ranks(tenth: int) -> Text:
        value = number(other_ranks[f"tenth_{tenth}"], ".0f")
        return Text(
            "Known error, not corrected. In a kind of home, the declared and the disposable incomes give "
            "the same order here. In real life benefits change it, so that vouchers go beyond tenth 2. "
            f"With a correlation of 0.9 between the two orders, this figure would be {value.en}%. The "
            "published one is itself the result of a model.",
            "Erreur connue, non corrigée. Dans un type de logement, le revenu déclaré et le revenu "
            "disponible donnent ici le même ordre. En réalité, les prestations le changent, et des chèques "
            "vont au-delà du 2e dixième. Avec une corrélation de 0,9 entre les deux ordres, ce chiffre "
            f"serait de {value.fr} %. Le chiffre publié est lui-même le résultat d'un modèle.",
        )

    campaign = {
        "households": (
            Text(
                "Households entitled to the energy voucher in 2021",
                "Ménages ayant droit au chèque énergie en 2021",
            ),
            thousands,
            mainland,
            None,
        ),
        "spending": (
            Text("Cost of the energy voucher in 2021", "Coût du chèque énergie en 2021"),
            Text("million EUR", "millions d'euros"),
            mainland,
            None,
        ),
        "mean": (
            Text("Mean energy voucher in 2021", "Chèque énergie moyen en 2021"),
            euros,
            Text.same("DREES (L), page 280"),
            None,
        ),
        **{
            f"tenth_{tenth}": (
                Text(
                    f"Households of tenth {tenth} entitled to the energy voucher in 2021",
                    f"Ménages du {in_french(tenth)} ayant droit au chèque énergie en 2021",
                ),
                share,
                model,
                None if tenth == 1 else ranks(tenth),
            )
            for tenth in (1, 2, 3)
        },
    }
    return [
        *(
            Check(
                name,
                round(float(ours[key]), 1),
                float(published[key]["value"]),
                unit,
                source,
                float(published[key]["tolerance"]),
                explanation,
                POLICY,
                ours=source == mainland,
            )
            for key, (name, unit, source, explanation) in campaign.items()
        ),
        *explained(figures_of_2025(households), {}),
    ]
