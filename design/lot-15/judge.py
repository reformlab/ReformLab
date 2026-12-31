# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Copy the figures of 2019 that will judge lots 15 and 16: ``published.csv``.

Run: ``python design/lot-15/judge.py FOLDER``.

- December 2019, by group: files of the CNAF, in the copy that data.gouv.fr serves itself. The script
  downloads the lines of that month into FOLDER. Metropolitan France is the sum of the departments
  whose code does not start with 97, 98, 99 or XX.
- The year 2019, all schemes: ``ben_tr_nat`` and ``dep_tr_nat``. data.gouv.fr has no copy of them, and
  the robots.txt of data.caf.fr closes the export to programs. A person saves them (CSV, semicolon)
  as FOLDER/ben_tr_nat.csv and FOLDER/dep_tr_nat.csv; the script checks that they are the files read.
- DREES: typed by hand from the documents named on each line.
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
    "ben_tr_nat": "7a4f30f20340b210e3661bc95c9b8f019fcfbb6177e45d8cf6e106ee820eaad8",
    "dep_tr_nat": "9326084ca37dc7a2706e2c7d726dcaacac138a99d33b1d64659cd82a2e492c55",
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
            "woman alone": 339, "man alone": 591, "woman with children": 465, "man with children": 50,
            "couple": 81, "couple with children": 235, "owner": 259, "tenant, HLM": 559,
            "tenant, private": 616, "housed for free": 328, "under 25": 34, "25 to 29": 320, "30 to 39": 448,
            "40 to 49": 431, "50 to 59": 389, "60 to 64": 140, "employee": 315, "self-employed": 126,
            "unemployed, with benefit": 165, "unemployed, without": 657, "inactive": 340,
            "work and unemployment": 159, "under 150 EUR per unit": 329, "150 to 299 EUR": 361,
            "300 to 449 EUR": 367, "over 449 EUR": 704,
        }.items()
    ),
    ("ppa", "2021, 4th quarter", "entitled, low estimate", 6630, 2904, ER1379, "table 1, line 1"),
    ("ppa", "2021, 4th quarter", "entitled, high estimate", 7099, 3059, ER1379, "table 1, line 1"),
    ("ppa", "2021, 4th quarter", "do not ask", 3426, 1334, ER1379, "table 1, line 3"),
    *(  # 3,203,000 homes that ask, 3,426,000 that do not: the shares of table 2, added
        ("ppa", "2021, 4th quarter", f"entitled, {group}", round(32.03 * ask + 34.26 * not_ask), "", ER1379, "table 2")
        for group, (ask, not_ask) in {
            "woman with children": (16, 6), "man with children": (2, 3), "woman alone": (26, 20),
            "man alone": (24, 33), "couple with children": (23, 26), "couple": (9, 12), "owner": (20, 34),
            "tenant": (65, 44), "housed for free": (15, 22), "tenth 1": (18, 11), "tenth 2": (21, 11),
            "tenth 3": (21, 14), "tenth 4": (16, 15), "tenth 5": (10, 17), "tenth 6": (6, 13),
            "tenths 7 to 10": (8, 20), "with RSA": (15, 5), "couple, both work": (15, 25),
        }.items()
    ),
]


def yearly(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / f"{name}.csv"
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256[name]:
        raise ValueError(f"{path} is not the file read on 31 December 2026: check each line before you use it.")
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


def december(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / f"{name}-2019-12.json"
    if not path.exists():
        rows: list[dict[str, str]] = []
        date = "2019-12-01" if name.startswith(("ppa", "rsa_ppa", "rsa_s_rev", "rsa_s_type_mtt")) else "2019-12"
        while True:
            page = {"Date référence__exact": date, "__id__sort": "asc", "page_size": 200, "page": len(rows) // 200 + 1}
            with urllib.request.urlopen(COPY.format(RESOURCES[name], urllib.parse.urlencode(page))) as answer:
                found = json.load(answer)
            rows += found["data"]
            if not found["data"] or len(rows) >= found["meta"]["total"]:
                break
            time.sleep(0.2)
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    lines: list[dict[str, str]] = json.loads(path.read_text(encoding="utf-8"))
    return [row for row in lines if row["Numéro département"][:2] not in ("97", "98", "99", "XX")]


def main(folder: Path) -> None:
    lines: list[tuple[object, ...]] = []
    spending, homes = yearly(folder, "dep_tr_nat"), yearly(folder, "ben_tr_nat")
    for benefit, label, spent, number in YEARLY:
        for name, rows, line in (("dep_tr_nat", spending, spent), ("ben_tr_nat", homes, number)):
            if line is not None:
                row, column = rows[line - 2], f"{name[:3]}_ts_regimes_metro"
                if row["annee"] != "2019":
                    raise ValueError(f"{name}, line {line} is not 2019: {row}")
                values = ("", round(float(row[column]), 1)) if line == spent else (round(float(row[column]), 1), "")
                lines.append((benefit, "2019", "all schemes", f"{label}: {row['prestations']}", *values, name, line, column))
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


if __name__ == "__main__":
    main(Path(sys.argv[1]))
