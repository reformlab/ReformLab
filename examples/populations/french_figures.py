# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Published French figures that several populations share: sources, and results to compare with.

The names are those of the pages ``_sources.md`` of the populations.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pyarrow as pa

from reformlab.data.weights import household_weights
from reformlab.population.synthesis import Check, Source
from reformlab.templates.carbon_tax.compute import tax_by_row
from reformlab.templates.current_law import CURRENT_LAW_RATE
from reformlab.templates.schema import CarbonTaxParameters
from reformlab.templates.sensitivity import SENSITIVITY_FILE
from reformlab.text import Text, number

POPULATIONS = Path(__file__).resolve().parents[2] / "data" / "populations"
DECILES_2017 = POPULATIONS / "fr-deciles-2017"

_SDES = "https://www.statistiques.developpement-durable.gouv.fr"
INSEE_LICENCE = "Licence Ouverte 2.0 (https://www.insee.fr/fr/information/2008466)"
_SDES_LICENCE = f"Licence Ouverte ({_SDES}/mentions-legales)"
_UNKNOWN = Text("not checked", "non vérifiée")
_NO_DATE = Text("not given", "date non donnée")
# Copied for an earlier version, from a page that did not answer when the sources were read again
_NOT_READ = Text("not read again", "page non rouverte")

_SURVEY_PAGE = f"{_SDES}/resultats-detailles-de-lenquete-mobilite-des-personnes-de-2019"
_READ_ON = "2026-12-30"

# A to F are files, downloaded and read as a whole. The figures of S1 to S15 were copied by hand
# from their pages, so there is no file to recognise.
_SOURCES = [
    Source(
        "A",
        "SDES, Enquête mobilité des personnes 2018-2019, données individuelles anonymisées",
        _SURVEY_PAGE,
        "2024-12-16",
        _READ_ON,
        _SDES_LICENCE,
        f"{_SDES}/media/5052/download?inline",
        "bf8bf76fcdf4b7700701ff91832e484ec79a0651be53dda9d753069d1be450e3",
    ),
    Source(
        "B",
        "SDES, Équipement des ménages en véhicules - EMP 2019, tableaux 1, 2, 4.2 et 4.3",
        _SURVEY_PAGE,
        "2021-12-22",
        _READ_ON,
        _SDES_LICENCE,
        f"{_SDES}/media/5038/download?inline",
        "1ab2d7876ae719dd1bbb789adcf6a60e84d0449ec611389c84bccd8c70624c28",
    ),
    Source(
        "C",
        "INSEE, Logements ordinaires en 2023, recensement de la population, fichier détail",
        "https://www.insee.fr/fr/statistiques/9070285",
        "2026-10-15",
        _READ_ON,
        INSEE_LICENCE,
        "https://www.insee.fr/fr/statistiques/fichier/9070285/RP2023_logemt.parquet",
        "5c3c036df350bb21b4a5109f647f1609683c540ecc5c7d193a801f512bf2e137",
    ),
    Source(
        "D",
        "SDES (source Ceren), Consommation d'énergie par usage et parc de logements par énergie de chauffage",
        f"{_SDES}/consommation-denergie-par-usage-et-parc-de-logements-par-energie-de-chauffage",
        "2026-07-17",
        _READ_ON,
        _SDES_LICENCE,
        f"{_SDES}/media/6410/download?inline",
        "ac766d1f06f1d51c3a2a666fe298d5e78f7d0927acd8e7d1597bda2a8923e7cc",
    ),
    Source(
        "E",
        "SDES, Bilan de la circulation en 2022, tableau G3.b",
        f"{_SDES}/bilan-de-la-circulation-en-2022",
        "2023-11-16",
        _READ_ON,
        _SDES_LICENCE,
        f"{_SDES}/media/6815/download?inline",
        "cef7c00cebd8222b1a9843a24ae4258305a7fb58f5e967367f9d6f9409c5caac",
    ),
    Source(
        "F",
        "SDES, Bilan énergétique de la France pour 2019, séries longues",
        f"{_SDES}/bilan-energetique-de-la-france-pour-2019",
        "2021-01-27",
        _READ_ON,
        _SDES_LICENCE,
        f"{_SDES}/media/4257/download?inline",
        "f09c1c68ccfecd2483547c60e053bb793d0ab0422d9690672e3be55eb2cc931b",
    ),
    Source(
        "S1",
        "INSEE, Budget de famille 2017, tableau TF106",
        "https://www.insee.fr/fr/statistiques/4648335",
        "2020-09-15",
        _READ_ON,
        INSEE_LICENCE,
    ),
    Source(
        "S2",
        "INSEE, Ménages selon la structure familiale",
        "https://www.insee.fr/fr/statistiques/2381514",
        "2026-06-25",
        _READ_ON,
        INSEE_LICENCE,
    ),
    Source(
        "S3",
        "SDES, Bilan énergétique de la France pour 2017",
        f"{_SDES}/bilan-energetique-de-la-france-pour-2017",
        "2019-02-18",
        _READ_ON,
        _SDES_LICENCE,
    ),
    Source(
        "S4",
        "SDES, Les comptes des transports en 2017, figure G3-4",
        f"{_SDES}/les-comptes-des-transports-en-2017-"
        "55e-rapport-de-la-commission-des-comptes-des-transports-de-la",
        "2018-08-23",
        _READ_ON,
        _SDES_LICENCE,
    ),
    Source(
        "S5",
        "OFEV, Facteurs d'émission de CO2, tableaux 1 et 2",
        "https://www.bafu.admin.ch/dam/fr/sd-web/NlGIhzJ8OW0t/Faktenblatt_CO2-Emissionsfaktoren_01-2026_FR.pdf",
        "2026-01",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S6",
        "INSEE, Revenu disponible des ménages, figure 2",
        "https://www.insee.fr/fr/statistiques/5371205?sommaire=5371304",
        "2021-05-27",
        _READ_ON,
        INSEE_LICENCE,
    ),
    Source(
        "S7",
        "INSEE, Niveau de vie des personnes, figures 1 et 2",
        "https://www.insee.fr/fr/statistiques/5371207?sommaire=5371304",
        "2021-05-27",
        _READ_ON,
        INSEE_LICENCE,
    ),
    Source(
        "S8",
        "INSEE, Niveaux de vie, figure 1",
        "https://www.insee.fr/fr/statistiques/4238393",
        "2019-11-19",
        _READ_ON,
        INSEE_LICENCE,
    ),
    Source(
        "S9",
        "Callonnec, Gouëdard, Jolivet, Contribution climat-solidarité, partie 2 et tableau 3",
        "https://portail.documentation.developpement-durable.gouv.fr/pub/"
        "ITMOUV00253925-fiche-technique-sur-contribution-climat-solidarite.html",
        "2019-03",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S10",
        "Douenne, document de travail FAERE 2018.10, partie 3",
        "http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf",
        "2018",
        _NOT_READ,
        _UNKNOWN,
    ),
    Source(
        "S11",
        "Citepa, Evolution des émissions de CO₂ dans le secteur des Transports en France hexagonale",
        "https://www.citepa.org/wp-content/uploads/2026/06/2026_Analyse_Evolution_Emission_GES_Transport.pdf",
        "2026-06",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S12",
        "Malliet, OFCE Policy brief 62, page 8, tableau 1 et graphique 6 (enquête de 2011)",
        "https://ife.eco/ofce/pdf/pbrief/2020/OFCEpbrief62.pdf",
        "2020-01",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S13",
        "Directive 2009/28/CE, annexe III",
        "https://www.legislation.gov.uk/eudr/2009/28/annex/III",
        "2009",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S14",
        "Ecalle, La taxation des carburants, FIPECO",
        "https://www.fipeco.fr/pdf/Carburants2021.pdf",
        "2021-09-30",
        _READ_ON,
        _UNKNOWN,
    ),
    Source(
        "S15",
        "Ministère de la Transition écologique, Guide 2026 sur la fiscalité des énergies",
        "https://www.ecologie.gouv.fr/sites/default/files/documents/"
        "Guide%202026%20sur%20fiscalit%C3%A9%20des%20%C3%A9nergies%202026.pdf",
        _NO_DATE,
        _READ_ON,
        _UNKNOWN,
    ),
]
SOURCES = {source.id: source for source in _SOURCES}


# The same steps, assumption and variants in several populations
SPLIT = Text("Split by shares", "Répartition selon des parts observées")
SCALE = Text("Scale to a total", "Ajustement à un total publié")
BOTTLED_GAS = (
    Text(
        "Bottled and tank gas counted as heating oil",
        "Gaz en bouteille ou en citerne compté comme du fioul domestique",
    ),
    Text("same energy, in litres of heating oil", "même énergie, en litres de fioul"),
    None,
    Text(
        "0 to 11% less CO2 from these homes for the part that is bottled or tank gas",
        "de 0 à 11 % de CO2 en moins pour ces logements, sur la part qui est du gaz en bouteille ou en "
        "citerne",
    ),
)
NO_COLUMN_FOR_BOTTLED_GAS = Text(
    "The engine has no separate column for these gases.",
    "Le moteur de calcul n'a pas de colonne séparée pour ces gaz.",
)
OTHER_DISTRIBUTION = Text(
    "Same national total, shared between tenths as in the OFCE study of 2020",
    "Même total national, réparti entre dixièmes comme dans l'étude de l'OFCE de 2020",
)


def households_adjust(rate: float, year: int) -> Text:
    """Return the label of the variant where households react to the price."""
    shown = number(rate, "g")
    return Text(
        f"Households adjust energy use to the gap between this rate and the {shown.en} EUR/tCO2 in {year} "
        "prices",
        f"Les ménages adaptent leur consommation d'énergie à l'écart entre ce taux et les {shown.fr} €/tCO2 "
        f"déjà compris dans les prix de {year}",
    )


def national_figures(folder: Path) -> dict[str, float]:
    """Return the values of ``published_national.csv``, by key."""
    with (folder / "published_national.csv").open(encoding="utf-8") as file:
        return {row["key"]: float(row["value"]) for row in csv.DictReader(file)}


def figures_by_tenth(path: Path) -> dict[str, np.ndarray]:
    """Return the columns of a table with one line per tenth, from the poorest."""
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return {name: np.array([float(row[name]) for row in rows]) for name in rows[0]}


def write_variants(folder: Path, variants: Sequence[Mapping[str, Any]]) -> None:
    """Write ``sensitivity.json``: what else each uncertain input could be, with its source."""
    text = json.dumps(variants, default=asdict, indent=2, ensure_ascii=False)
    (folder / SENSITIVITY_FILE).write_text(text + "\n", encoding="utf-8")


def in_french(tenth: int) -> str:
    """Return the name of a tenth: ``1er dixième``, ``2e dixième``."""
    return f"{tenth}{'er' if tenth == 1 else 'e'} dixième"


class Compared(NamedTuple):
    """A result of a population and the published figure, before saying why they differ. See ``Check``."""

    name: Text
    obtained: float
    published: float
    unit: Text
    source: Text
    tolerance: float
    policy: str = ""
    ours: bool = False


def explained(
    figures: Sequence[Compared], explanations: Mapping[str, Text], otherwise: Text | None = None
) -> list[Check]:
    """Return the checks, with the reason of each gap out of tolerance, by English name of the check.

    A gap without a reason gets ``otherwise``. Without it, the population is refused.
    """
    if unknown := set(explanations) - {figure.name.en for figure in figures}:
        raise ValueError(f"no check is named {sorted(unknown)}")
    checks = []
    for name, obtained, published, unit, source, tolerance, policy, ours in figures:
        gap = abs(obtained / published - 1)
        why = explanations.get(name.en, otherwise if gap > tolerance else None)
        checks.append(Check(name, obtained, published, unit, source, tolerance, why, policy, ours))
    return checks


def carbon_tax_checks(
    households: pa.Table, tenths: np.ndarray, explanations: Mapping[str, Text]
) -> list[Check]:
    """Return the checks on the carbon tax, see ``carbon_tax_figures`` and ``explained``."""
    return explained(carbon_tax_figures(households, tenths), explanations)


def carbon_tax_figures(households: pa.Table, tenths: np.ndarray) -> list[Compared]:
    """Compare what households pay at 44.6 EUR/tCO2, VAT excluded, with published amounts."""
    weights = household_weights(households)
    everyone = np.ones(len(weights), dtype=np.int64)

    def paid(*fuels: str) -> np.ndarray:
        policy = CarbonTaxParameters(rate_schedule={2019: CURRENT_LAW_RATE}, covered_categories=fuels)
        return tax_by_row(households, policy, 2019, everyone) * weights

    count = weights.sum()
    motor, homes = paid("transport_fuel"), paid("heating_fuel", "natural_gas")
    total = motor + homes
    by_tenth = np.bincount(tenths, total)[1:] / np.bincount(tenths, weights)[1:]
    published = figures_by_tenth(DECILES_2017 / "published_results.csv")["carbon_component_eur"]
    billions, euros = Text("bn EUR a year", "Md€ par an"), Text("EUR a year", "€ par an")
    in_part_2 = Text("S9, part 2.1, 2019", "S9, partie 2.1, 2019")
    figures = [
        (
            Text("Tax paid on motor fuels", "Taxe payée sur les carburants"),
            *(motor.sum() / 1e9, 3.1313, billions, Text("S9, table 3, 2019", "S9, tableau 3, 2019"), 0.10),
        ),
        (
            Text("Tax paid on energy at home", "Taxe payée sur l'énergie du logement"),
            *(homes.sum() / 1e9, 2.1, billions, in_part_2, 0.10),
        ),
        (
            Text("Tax paid in total", "Taxe payée au total"),
            *(total.sum() / 1e9, 5.2, billions, in_part_2, 0.10),
        ),
        (
            Text("Tax paid by household", "Taxe payée par ménage"),
            *(total.sum() / count, 176.0, euros, Text.same("S12, page 8, 2011"), 0.10),
        ),
        *(
            (
                Text(f"Tax paid by tenth {tenth}", f"Taxe payée par le {in_french(tenth)}"),
                *(mean, amount, euros, Text("S12, graph 6, 2011", "S12, graphique 6, 2011"), 0.15),
            )
            for tenth, (mean, amount) in enumerate(zip(by_tenth, published, strict=True), start=1)
        ),
    ]
    return [
        Compared(name, round(float(value), 4), float(amount), *others)
        for name, value, amount, *others in figures
    ]
