# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Copy the figures of 2019 that lots 15 and 16 need: ``published.csv`` and ``low_incomes.csv``.

Run: ``python design/lot-15/judge.py FOLDER``. It reads the files of FOLDER, and checks that each is the
one read on 31 December 2026. It downloads nothing without ``--download``.

- December 2019, by group: lines of that month in files of the CNAF, taken from the interface that
  data.gouv.fr gives to its copies, tabular-api.data.gouv.fr, which has no robots.txt. The one of
  static.data.gouv.fr closes the files themselves to programs. ``--download``, for a person, asks for the
  missing ones again: whether this may stay is for the owner of the project, see ``HANDOVER.md``.
  Metropolitan France is the sum of the departments whose code does not start with 97, 98, 99 or XX.
- The year 2019, all schemes: ``ben_tr_nat`` and ``dep_tr_nat``. data.gouv.fr has no copy of them, and
  the robots.txt of data.caf.fr closes the export to programs. A person saves them (CSV, semicolon)
  as FOLDER/ben_tr_nat.csv and FOLDER/dep_tr_nat.csv.
- DREES: typed by hand from the documents named on each line.
- Low incomes before any benefit, and part of the disposable income that comes from housing aid and from
  minimum incomes, by tenure, type of household and age: Filosofi 2019 of INSEE, files
  FILO2019_DEC_METROPOLE.csv, FILO2019_DEC_Pauvres_METROPOLE.csv, FILO2019_DISP_METROPOLE.csv and, for
  tenths of the living standard, FILO2019_TRDECILES_DISP_METROPOLE.csv, of the archive
  indic-struct-distrib-revenu-2019-SUPRA_csv.zip, page https://www.insee.fr/fr/statistiques/6036907.
  A person saves them: the robots.txt of INSEE closes .zip and .csv to programs.
"""

import csv
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

COPY = "https://tabular-api.data.gouv.fr/api/resources/{}/data/?{}"
SHA256 = {  # files read on 31 December 2026
    "FILO2019_DEC_METROPOLE": "1390b5b278a21b8e1f83b08e75997d57c023838127085417da20305e2f34dc82",
    "FILO2019_DEC_Pauvres_METROPOLE": "2a212878b827ca78e3cb8e57912527c95bab7ee327ba49dc4b19d2a693817512",
    "FILO2019_DISP_METROPOLE": "9728ef815f2a4db68895e04b4f4eb729f4acf5342a238f586fbe53a5e4976901",
    "FILO2019_TRDECILES_DISP_METROPOLE": "2e965a548f0c8b9178098d0b62011a6118d0ebc90000f96f559b345c1d8f96f4",
    "ben_tr_nat": "7a4f30f20340b210e3661bc95c9b8f019fcfbb6177e45d8cf6e106ee820eaad8",
    "dep_tr_nat": "9326084ca37dc7a2706e2c7d726dcaacac138a99d33b1d64659cd82a2e492c55",
    "al_s_statuetu_type_log_dep": "ca39f78bb33b6cab568d4802cd21a11726080f0b2955b1e22ca57ece493b0709",
    "al_s_type_log_zonegeo_dep": "7c5318b0d1d4f6e5a96dcea1117f982aea0d2c0ea6b20fffdef639f91e595b32",
    "al_s_type_parc_dep": "b7b4266984a46c03e09405df98e2c45479a1292b97c28559db9656dbebfec85e",
    "ppa_s_type_mtt_200_dep": "e7c6f7563e53cd1c534b791e9201355a4dc67763d29b5d1972077122e76bbb18",
    "ppa_s_type_sitfam_d_dep": "d94e51b03163a05e4982b686df439903d176559aa0e80802e3dbe80c8b71b265",
    "rsa_ppa_s_agg_sitfam_d_dep": "ee634c8bc9d17a83a12ce131e950554345ba77b9961628e715ea8b5b3464b9b4",
    "rsa_s_revtrim_200_dep": "58cd7852839332d34f822d7077783bea84edf97eead1ecabbd247b83712318a6",
    "rsa_s_type_mtt_200_dep": "e2bccd853a59dbd7c761da8bf28e3530d646699705b20e074dff7a2ce57db36b",
    "rsa_s_type_sitfam_d_dep": "f468f34346c7435aa7e0c1fce3e6fd06125953c84d734c87f0b3568c6b104bd1",
    "s_age_5_dep": "14c050dcf0e3c9c8cb4dfc1dadc753ae3a09492134b24039fc42d41d0e46ee09",
    "s_sitfam_d_dep": "cbac72a7a362dea700903b7d00ef36af4810d4d60c5c6cd4c898ba417a85d651",
}
YEARLY = (  # benefit, label, line of the spending, line of the number of homes
    ("housing", "APL", 1037, 98),
    ("housing", "ALF", 46, 97),
    ("housing", "ALS", 51, 499),
    ("housing", "all three", 45, 294),
    ("housing", "APL in a residence (foyer)", 1040, None),
    ("housing", "ALS of tenants who study", 1041, None),
    ("rsa", "with the Christmas bonus", 1047, 101),
    ("rsa", "Christmas bonus alone", 61, None),
    ("rsa", "single parent supplement", 1049, 299),
    ("ppa", "all", 465, 504),
    ("ppa", "single parent supplement", None, 106),
)
RESOURCES = {
    "al_s_type_log_zonegeo_dep": "9d79635e-fecc-4a1e-a09f-cd4cdb40ebe7",
    "al_s_statuetu_type_log_dep": "9dcdaade-9cc8-4530-9e5b-1000ade6f540",
    "al_s_type_parc_dep": "9420a5ee-aa17-4fee-99b1-b33b072324f6",
    "s_sitfam_d_dep": "5b72e78d-557e-4a18-a7cb-a29f67018e0b",
    "s_age_5_dep": "781fd111-cbe8-4262-b136-cd1e1a127d24",
    "rsa_s_type_sitfam_d_dep": "74e8be63-499d-4354-b5d0-6f36a8707dad",
    "ppa_s_type_sitfam_d_dep": "bac0fb0d-4361-4f04-bdc6-589251d7bac1",
    "rsa_ppa_s_agg_sitfam_d_dep": "5ad39951-5b8f-4dfe-aa67-9815e9b16e62",
    "rsa_s_revtrim_200_dep": "5f7d092b-d68d-4472-a855-d450d7d957cf",
    "rsa_s_type_mtt_200_dep": "b3f1f61d-24b2-4254-868f-d893e6309ae3",
    "ppa_s_type_mtt_200_dep": "5d69d066-844d-4bd1-81d3-b7dcf912388a",
}
GROUPS = (  # file, benefit, columns of the group, name of the benefit in the columns
    ("al_s_type_log_zonegeo_dep", "housing", ("Type logement", "Zone géographique"), "NDURAL"),
    ("al_s_statuetu_type_log_dep", "housing", ("Type logement", "Statut étudiant"), "NDURAL"),
    ("al_s_type_parc_dep", "housing", ("Type parc",), "NDURAL"),
    ("s_sitfam_d_dep", "housing", ("Situation familiale",), "NDURAL"),
    ("s_age_5_dep", "housing", ("Age responsable dossier",), "NDURAL"),
    ("rsa_s_type_sitfam_d_dep", "rsa", ("Type RSA", "Situation familiale"), "RSA"),
    ("s_age_5_dep", "rsa", ("Age responsable dossier",), "RSA"),
    ("rsa_s_revtrim_200_dep", "rsa", ("Revenu trimestriel",), "RSA"),
    ("rsa_s_type_mtt_200_dep", "rsa", ("Montant versé RSA",), "RSA"),
    ("ppa_s_type_sitfam_d_dep", "ppa", ("Type PPA", "Situation familiale"), "PPA"),
    ("s_age_5_dep", "ppa", ("Age responsable dossier",), "PPA"),
    ("ppa_s_type_mtt_200_dep", "ppa", ("Montant versé PPA",), "PPA"),
    ("rsa_ppa_s_agg_sitfam_d_dep", "rsa or ppa", ("RSA ou PPA",), "RSA_PPA"),
)
DD92 = "Les Dossiers de la DREES n° 92, February 2022"
ER1379 = "Études et Résultats n° 1379, July 2026"
ENTITLED = [  # homes entitled, whether they ask or not; the field is narrower than the CNAF's: see lot-15.md
    ("rsa", "2018, mean of quarters", "entitled", 1760, 2310, DD92, "table 8, line 1"),
    ("rsa", "2018, mean of quarters", "do not ask", 600, 750, DD92, "table 8, line 5"),
    *(
        ("rsa", "2018, mean of quarters", f"entitled, {group}", number, "", DD92, "table 11, column 2")
        for group, number in {
            "woman alone": 339,
            "man alone": 591,
            "woman with children": 465,
            "man with children": 50,
            "couple": 81,
            "couple with children": 235,
            "owner": 259,
            "tenant, HLM": 559,
            "tenant, private": 616,
            "housed for free": 328,
            "under 25": 34,
            "25 to 29": 320,
            "30 to 39": 448,
            "40 to 49": 431,
            "50 to 59": 389,
            "60 to 64": 140,
            "employee": 315,
            "self-employed": 126,
            "unemployed, with benefit": 165,
            "unemployed, without": 657,
            "inactive": 340,
            "work and unemployment": 159,
            "under 150 EUR per unit": 329,
            "150 to 299 EUR": 361,
            "300 to 449 EUR": 367,
            "over 449 EUR": 704,
            "with housing aid": 1046,
            "with prime d'activité": 391,
        }.items()
    ),
    ("ppa", "2021, 4th quarter", "entitled, low estimate", 6630, 2904, ER1379, "table 1, line 1"),
    ("ppa", "2021, 4th quarter", "entitled, high estimate", 7099, 3059, ER1379, "table 1, line 1"),
    ("ppa", "2021, 4th quarter", "do not ask", 3426, 1334, ER1379, "table 1, line 3"),
    *(  # 3,203,000 homes that ask, 3,426,000 that do not: the shares of table 2, added
        (
            "ppa",
            "2021, 4th quarter",
            f"entitled, {group}",
            round(32.03 * ask + 34.26 * not_ask),
            "",
            ER1379,
            "table 2",
        )
        for group, (ask, not_ask) in {
            "woman with children": (16, 6),
            "man with children": (2, 3),
            "woman alone": (26, 20),
            "man alone": (24, 33),
            "couple with children": (23, 26),
            "couple": (9, 12),
            "owner": (20, 34),
            "tenant": (65, 44),
            "housed for free": (15, 22),
            "housed by the parents": (13, 21),
            "tenth 1": (18, 11),
            "tenth 2": (21, 11),
            "tenth 3": (21, 14),
            "tenth 4": (16, 15),
            "tenth 5": (10, 17),
            "tenth 6": (6, 13),
            "tenths 7 to 10": (8, 20),
            "with housing aid": (47, 24),
            "with RSA": (15, 5),
            "couple, both work": (15, 25),
        }.items()
    ),
]


def checked(path: Path, name: str) -> Path:
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256[name]:
        raise ValueError(
            f"{path} is not the file read on 31 December 2026: check each line before you use it."
        )
    return path


def yearly(folder: Path, name: str) -> list[dict[str, str]]:
    with checked(folder / f"{name}.csv", name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


def december(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / f"{name}-2019-12.json"
    lines: list[dict[str, str]] = json.loads(checked(path, name).read_text(encoding="utf-8"))
    return [row for row in lines if row["Numéro département"][:2] not in ("97", "98", "99", "XX")]


INCOME_GROUPS = {
    "": "all",
    "TOL1": "owner",
    "TOL2": "tenant",
    "TLD2": "tenant, social housing",
    "TLD3": "tenant, private",
    "TYM1": "man alone",
    "TYM2": "woman alone",
    "TYM3": "couple without children",
    "TYM4": "couple with children",
    "TYM5": "one parent",
    "TYM6": "several families or unrelated persons",
    "AGE1": "under 30",
    "AGE2": "30 to 39",
    "AGE3": "40 to 49",
    "AGE4": "50 to 59",
    "AGE5": "60 to 74",
    "AGE6": "75 or more",
}


def low_incomes(folder: Path) -> list[list[str]]:
    """Declared income of the year by consumption unit, before tax and benefits, in EUR; then the part of
    the disposable income that comes from housing aid, and from the RSA, prime d'activité, AAH and Aspa."""
    values: dict[str, str] = {}
    for name in SHA256:
        if name.startswith("FILO2019"):
            with checked(folder / f"{name}.csv", name).open(encoding="utf-8-sig", newline="") as file:
                values |= {
                    name.split("_")[1] + key: value
                    for key, value in next(csv.DictReader(file, delimiter=";")).items()
                }
    declared = ("TP4019", "TP6019", "TP60Q219", "D119", "D219", "Q219")
    parts = ("PPLOGT19", "PPMINI19")
    return [
        [
            label,
            *(values[f"DEC{code}{column}"] for column in declared),
            *(values[f"DISP{code}{part}"] for part in parts),
        ]
        for code, label in INCOME_GROUPS.items()
    ] + [
        [f"tenth {tenth}", *("" for _ in declared), *(values[f"TRDECILESTR{tenth}{part}"] for part in parts)]
        for tenth in range(1, 11)
    ]


def download(folder: Path, name: str) -> None:
    """Ask for the lines of December 2019, 200 at a time."""
    rows: list[dict[str, str]] = []
    months = ("ppa", "rsa_ppa", "rsa_s_rev", "rsa_s_type_mtt")
    date = "2019-12-01" if name.startswith(months) else "2019-12"
    asked = {"Date référence__exact": date, "__id__sort": "asc", "page_size": 200}
    while True:
        page = urllib.parse.urlencode({**asked, "page": len(rows) // 200 + 1})
        with urllib.request.urlopen(COPY.format(RESOURCES[name], page)) as answer:
            found = json.load(answer)
        rows += found["data"]
        if not found["data"] or len(rows) >= found["meta"]["total"]:
            break
        time.sleep(0.2)
    text = json.dumps(rows, ensure_ascii=False)
    (folder / f"{name}-2019-12.json").write_text(text, encoding="utf-8")


def main(folder: Path) -> None:
    lines: list[tuple[object, ...]] = []
    spending, homes = yearly(folder, "dep_tr_nat"), yearly(folder, "ben_tr_nat")
    for benefit, label, spent, number in YEARLY:
        for name, rows, line in (("dep_tr_nat", spending, spent), ("ben_tr_nat", homes, number)):
            if line is not None:
                row, column = rows[line - 2], f"{name[:3]}_ts_regimes_metro"
                if row["annee"] != "2019":
                    raise ValueError(f"{name}, line {line} is not 2019: {row}")
                values = (
                    ("", round(float(row[column]), 1))
                    if line == spent
                    else (round(float(row[column]), 1), "")
                )
                lines.append(
                    (
                        benefit,
                        "2019",
                        "all schemes",
                        f"{label}: {row['prestations']}",
                        *values,
                        name,
                        line,
                        column,
                    )
                )
    for name, benefit, group, code in GROUPS:
        sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for row in december(folder, name):
            label = " / ".join(row[column] for column in group)
            sums[label][0] += float(row[f"Nombre foyers {code}"] or 0) / 1e3
            sums[label][1] += float(row.get(f"Montant total {code}") or 0) / 1e6
        where = (name, "2019-12, metropolitan", f"Nombre foyers {code}, Montant total {code}")
        for label, (number, amount) in sorted(sums.items()):
            lines.append((benefit, "2019-12", "CAF", label, round(number, 1), round(amount, 2) or "", *where))
    for benefit, date, label, number, amount, document, place in ENTITLED:
        lines.append((benefit, date, "DREES estimate", label, number, amount, document, place, ""))
    with (Path(__file__).parent / "published.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow("benefit date scheme group homes_thousand eur_million file lines columns".split())
        writer.writerows(lines)
    with (Path(__file__).parent / "low_incomes.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            [
                "group",
                "persons_under_40_percent",
                "persons_under_60_percent",
                "median_of_those_under_60_eur",
                "decile_1_eur",
                "decile_2_eur",
                "median_eur",
                "housing_aid_percent_of_disposable_income",
                "minimum_incomes_percent_of_disposable_income",
            ]
        )
        writer.writerows(low_incomes(folder))


if __name__ == "__main__":
    place = Path(sys.argv[1])
    if "--download" in sys.argv:
        for resource in RESOURCES:
            if not (place / f"{resource}-2019-12.json").exists():
                download(place, resource)
    main(place)
