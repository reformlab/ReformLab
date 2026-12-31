# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Copy the figures of 2019 that will judge lot 14 from the open files of the CNAF: ``published.csv``.

Run: ``python design/lot-13/judge.py FOLDER``. It downloads nothing: ``data.caf.fr`` closes its files to
programs in its ``robots.txt``. FOLDER holds them (170 MB); the script names the one that lacks and its page.
Metropolitan France is the sum of the departments whose code does not start with 97, 98, 99 or XX.
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

PAGE = "https://data.caf.fr/explore/dataset/{}/"
YEARLY = {  # file and line of the spending, then of the number of families
    "af": ("dep_tr_nat:437", "ben_tr_nat:493"),
    "cf": ("dep_tr_nat:1029", "ben_tr_nat:287"),
    "ars": ("dep_tr_nat:438", "ben_tr_nat:288"),
    "ab": ("dep_tr_nat:1033", "ben_tr_nat:90"),
}
GROUPS = (  # file, benefit, column of the group, date
    ("af_s_tx_dep", "af", "af_tx", "2019-12"),
    ("af_s_majo_dep", "af", "af_majo", "2019-12"),
    ("s_sitfam_d_dep", "af", "sitfam_d", "2019-12"),
    ("s_age_5_dep", "af", "age_5", "2019-12"),
    ("cf_s_majo_dep", "cf", "cf_majo", "2019-12"),
    ("s_sitfam_d_dep", "cf", "sitfam_d", "2019-12"),
    ("s_age_5_dep", "cf", "age_5", "2019-12"),
    ("ars_s_type_sitfam_d_dep", "ars", "ars_type", "2019"),
    ("ars_s_type_sitfam_d_dep", "ars", "sitfam_d", "2019"),
    ("ars_s_type_age_5_dep", "ars", "age_5", "2019"),
    ("ab_s_tx_dep", "ab", "ab_tx", "2019-12"),
    ("s_sitfam_d_dep", "ab", "sitfam_d", "2019-12"),
    ("s_age_5_dep", "ab", "age_5", "2019-12"),
)


def read(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / f"caf-{name}" / "data.csv"
    if not path.exists():
        raise FileNotFoundError(f"put the CSV file of {PAGE.format(name)}, separated by ';', in {path}")
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


def main(folder: Path) -> None:
    files: dict[str, list[dict[str, str]]] = {}
    lines: list[tuple[object, ...]] = []
    for benefit, (spending, families) in YEARLY.items():
        for place, column in ((spending, "dep_ts_regimes_metro"), (families, "ben_ts_regimes_metro")):
            name, line = place.split(":")
            row = files.setdefault(name, read(folder, name))[int(line) - 2]
            if row["annee"] != "2019":
                raise ValueError(f"{name}, line {line}: the file has changed, this is not 2019: {row}")
            values = ("", row[column]) if place == spending else (row[column], "")
            lines.append((benefit, "2019", "all schemes", row["prestations"], *values, name, line, column))
    for name, benefit, group, date in GROUPS:
        sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for row in files.setdefault(name, read(folder, name)):
            if row["dtreffre"] == date and row["numdep"][:2] not in ("97", "98", "99", "XX"):
                sums[row[group]][0] += float(row[f"indfoy_{benefit}"] or 0) / 1e3
                sums[row[group]][1] += float(row.get(f"indmtt_{benefit}") or 0) / 1e6
        where = (name, f"dtreffre={date}, metropolitan", f"indfoy_{benefit}, indmtt_{benefit}")
        for label, (number, amount) in sorted(sums.items()):
            lines.append((benefit, date, "CAF", label, round(number, 3), round(amount, 3) or "", *where))
    with (Path(__file__).parent / "published.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow("benefit date scheme group families_thousand eur_million file lines columns".split())
        writer.writerows(lines)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
