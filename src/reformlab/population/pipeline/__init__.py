# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""Make a population, household by household, from published tables, a survey, or both.

A *description* is a YAML file, with the tables next to it. It is the same format in every country:
``tests/fixtures/spain-2019/description.yaml`` is an example. It holds:

- ``id``, ``title``, ``description``, ``years``, ``sources``, ``warnings``: what the recipe of the population
  says. Each source lists the ``tables`` that come from it, and a table without a source is refused;
- ``assumptions``: every number that the steps use, with its unit, its range, and its source or its reason.
  The steps name them. So a number is written once, and never without a range;
- ``start`` and ``steps``: ten words make the households, see below;
- ``rules``: what must be true of each household (``conditions.py``);
- ``names`` and ``values``: the words, in both languages, for the columns and for their values;
- ``columns``: the columns to keep in the file, all of them by default.

=========  =============================================================================  ================
start      the first households: identical ones, or homes of a survey or a census          ``steps.py``
add        one more characteristic, with the shares that all the tables given agree on     ``add.py``
link       in ``add``: makes it rise or fall with another one, that no table shows with it  ``add.py``
match      copies columns from a household of a survey that is alike                       ``steps.py``
amount     an amount in proportion to others, brought to a total or to means               ``steps.py``
rank       sorts the households and cuts them into equal groups, such as tenths            ``steps.py``
band       puts a column into classes                                                      ``steps.py``
mix        adds columns up                                                                 ``steps.py``
check      compares the households with a table that did not make them                     ``compare.py``
rules      forbid a case before it is given, then check each household                     ``build.py``
=========  =============================================================================  ================

All the households have the same weight. Nothing is drawn at random. How to make a population, step by step:
``docs/src/content/docs/make-a-population.mdx``. Literature, tests and limits: ``design/synthetic.md``.

    python -m reformlab.population.pipeline my-region/description.yaml data/populations/my-region

does the same as ``built = build(read_description(path), each_line=True)``, ``built.write(folder)`` and
``write_ranges(built, folder)``.
"""

from reformlab.population.pipeline.build import Built, Pair, build
from reformlab.population.pipeline.compare import Closeness, Compared, closeness
from reformlab.population.pipeline.description import Description, read_description
from reformlab.population.pipeline.ranges import write_ranges

__all__ = [
    "Built",
    "Closeness",
    "Compared",
    "Description",
    "Pair",
    "build",
    "closeness",
    "read_description",
    "write_ranges",
]
