// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * What the screen says in English. `fr.ts` says the same, and the type check fails when a text is missing there.
 * A sentence with values is a function, so that each language keeps its own order of words.
 */

import type { TenthsBy, Unit } from "@/api/types";
import type { StageKey } from "@/types/workspace";
import type { Fuel, LawReform } from "@/utils/policies";

export interface HelpEntry {
  summary: string;
  tips: string[];
  words: { word: string; meaning: string }[];
}

/** Tenths of households, such as "1 to 4", and whether there are several. */
export interface Tenths {
  text: string;
  many: boolean;
}

const tenths = ({ text, many }: Tenths) => `${many ? "tenths" : "tenth"} ${text}`;

export const en = {
  // How figures and lists are written
  locale: "en-US",
  decimalSign: ".",
  euros: (figure: string, scale: "" | "M" | "bn" = "") => `€${figure}${scale && ` ${scale}`}`,
  percent: (figure: string) => `${figure}%`,
  millions: (figure: string) => `${figure} million`,
  fileSize: (figure: string, scale: "M" | "G") => `${figure} ${scale}B`,
  and: " and ",
  or: "; or ",
  colon: ": ",
  to: (low: string, high: string) => `${low} to ${high}`,
  /** Numbers in a row. */
  series: (first: number, last: number) => `${first} to ${last}`,
  /** Written on two lines, it breaks between the two ends. */
  range: (low: string, high: string, between = " ") => `from ${low}${between}to ${high}`,

  language: "Language",
  close: "Close",
  add: "Add",
  save: "Save",
  delete: "Delete",
  notKnown: "not known",
  /** Instead of a part of a page that met an error. */
  partFailed: "This part of the page could not be shown. Your policies and your runs are safe: open something else, or load the page again.",
  source: "Source",
  sourcesAndChecks: "Sources and checks",
  firstAPopulation: "Choose a population first.",
  tryExample: "Try the example",

  steps: {
    title: "Steps",
    names: { policies: "Policy", population: "Population", run: "Run", results: "Results" } as Record<StageKey, string>,
    step: (number: number, name: string, done: boolean) => `Step ${number}: ${name}${done ? ", done" : ""}`,
    next: (name: string) => `Next: ${name}`,
    gone: "No longer in the library",
    ready: "Ready",
    expandLeft: "Expand left panel",
    collapseLeft: "Collapse left panel",
    expandRight: "Expand right panel",
    collapseRight: "Collapse right panel",
  },

  top: {
    firstPage: "ReformLab, first page",
    documentation: "Documentation",
    sourceCode: "Source code on GitHub",
    noAnswer: "The server does not answer: nothing can be run or saved.",
  },

  errors: {
    noAnswer: "The server does not answer",
    answered: (status: number) => `The server answered with error ${status}, without saying why`,
    tryAgain: "Check your connection, then try again",
    unexpected: (message: string) => `This page met an error: ${message}`,
  },

  login: {
    tagline: "See the impact before the vote.",
    shared: "Shared workspace password",
    password: "Password",
    enterPassword: "Enter password",
    checking: "Authenticating...",
    enter: "Enter workspace",
    failed: "You could not enter",
    footer: "Open-source · Open-data-first · France & Europe",
  },

  welcome: {
    title: "ReformLab estimates who gains and who loses with a carbon tax, an energy voucher, or a reform of the income tax or of family benefits in France, and how sure these figures are.",
    example: (name: string) => `${name}. Everything is chosen: you only have to run it.`,
    start: "Start with my own policy",
    startText: "Choose a policy and its values, then a population, then run it.",
  },

  example: {
    name: "Example: a higher carbon tax, paid back equally",
    note:
      "This is an example, not a proposal. It keeps today's carbon tax of €44.60 per tonne of CO2, adds €55.40 to reach " +
      "€100, and pays the extra back to every household in equal parts. A household that uses little fuel gets back more " +
      "than it pays; one that uses a lot pays more than it gets back.",
    today: "Carbon tax in force today",
    extra: "Extra carbon tax, paid back equally",
  },

  scenarios: {
    title: "Scenarios",
    new: "New scenario",
    name: "Name of this scenario",
    replace: "Replace",
    what: "A scenario is the policies, the population and the choices of step 3. It is saved in this browser only.",
    saved: "Saved scenarios",
    isSaved: (name: string) => `"${name}" is saved in this browser`,
    noRoom: "The scenario was not saved: this browser has no room left",
    makeRoom: "Delete a saved scenario, then try again",
    lose: "Lose the policies of step 1?",
    loseText: "They are not saved: what you are opening takes their place.",
    loseThem: "Lose them and continue",
    keepThem: "Keep them",
  },

  deletion: {
    of: (name: string) => `Delete ${name}`,
    question: "Delete?",
    forEveryone: "Delete for everyone?",
    keep: "Keep",
  },

  /** What a carbon tax can apply to: alone, then in a sentence. */
  fuels: { transport_fuel: "motor fuels", heating_fuel: "heating oil", natural_gas: "natural gas" } as Record<Fuel, string>,
  theFuels: { transport_fuel: "motor fuels", heating_fuel: "heating oil", natural_gas: "natural gas" } as Record<Fuel, string>,
  noFuel: "no fuel",
  units: { household: "households", tax_household: "tax households", family: "families with children" } as Record<Unit, string>,

  policies: {
    title: "Choose a policy",
    open: "Open saved policies",
    save: "Save these policies",
    toAdd: "Policies to add",
    kind: "Kind of policy",
    already: "This scenario already has this policy: change its values, or remove it first.",
    addOne: (name: string) => `Add ${name}`,
    ofScenario: "Policies of this scenario",
    none: "Add a policy from the list: you can then change its values.",
    valuesByYear: (years: string) => `Values for ${years}, the years to simulate: you can change these years in step 3.`,
    addFirst: "Add a policy first.",
    notOpened: (name: string) => `"${name}" was not opened`,

    remove: "Remove",
    removeOne: (name: string) => `Remove ${name}`,
    fuelsTaxed: "Fuels taxed",
    tickFuel: "Tick at least one fuel",
    rate: "Rate, in € per tonne of CO2",
    multiplier: "Amounts multiplied by: 1 keeps them, 2 doubles them, 0 removes them",
    scale: "Change its values one by one",
    everyYear: "The same every year",
    orByYear: "or by year:",

    inForce: (value: string) => `In force: ${value}`,
    between: (low: string, high: string) => `from ${low} to ${high}`,
    outOfBounds: (low: string, high: string) => `Must be from ${low} to ${high}`,
    putBack: (value: string) => `Put back ${value}`,
    putBackOne: (label: string) => `Put back the value in force: ${label}`,
    valuesInForce: "Values in force",
    valuesOfReform: "Values of the reform",
    aboutLimits: "The limits only catch typing mistakes: they have no source.",
    changed: (label: string, now: string, before: string) => `${label}: ${now} instead of ${before}`,

    noRate: "no value",
    times: (values: string) => `amounts × ${values}`,
    otherValues: "with other values than the law",
    perTonne: (rate: string) => `${rate} per tonne`,
    withRate: (name: string, rate: string, fuels: string | null) => `${name}, ${rate}${fuels === null ? "" : ` on ${fuels}`}`,
    lower: (share: string, fuel: string) => `The rate is ${share} lower on ${fuel}.`,
    multiplied: (values: string) => `The rate is multiplied, from the lowest tenth to the highest: ${values}.`,
    kept: "The State keeps what the tax brings in.",
    paidBackEqually: "All that the tax brings in is paid back, the same amount to every household.",
    paidBackByTenth: (shares: string) =>
      "All that the tax brings in is paid back, more to some tenths of households than to others. " +
      `Shares, from the lowest tenth to the highest: ${shares}.`,
    unknownUse: (name: string) => `Unknown use of the revenue: ${name}.`,
  },

  rateProblems: {
    missing: "Value required",
    negative: "Must be 0 or more",
    unclear: (thousands: string, decimal: string) => `Unclear: write ${thousands} or ${decimal}`,
    noNumber: "Must be a number",
  },

  sets: {
    openTitle: "Open saved policies",
    none: "Nothing is saved yet.",
    policies: (count: number) => `${count} ${count === 1 ? "policy" : "policies"}`,
    name: "Name",
    description: "Description, if useful",
    replaces: (name: string) => `This replaces "${name}" for everyone who can open this ReformLab.`,
    shared: "Everyone who can open this ReformLab sees the policies you save.",
    saving: "Saving…",
    saveChanges: "Save the changes",
    isSaved: (name: string) => `"${name}" is saved`,
    notSaved: "The policies were not saved",
    notDeleted: (name: string) => `"${name}" was not deleted`,
    modified: (name: string) => `${name} (modified)`,
    withScenario: (name: string) => `Saved with the scenario "${name}"`,
    nowhere: "Not saved",
  },

  populations: {
    title: "Choose a population",
    upload: "Upload your own table",
    loading: "Loading populations…",
    none: "No population is available: upload your own table.",
    notDeleted: "The population was not deleted",
    all: "All populations",
    uploaded: "Uploaded",
    builtIn: "Built-in",
    checks: (passed: number, total: number) => `${passed} of ${total} checks pass`,
    size: (rows: string, one: boolean, count: string, units: string) => `${rows} ${one ? "row" : "rows"} for ${count} ${units}`,
    noUse: "cannot be used",
    choose: "Choose",
    chosen: "Chosen",
    explore: "Explore",
    exploreText: "See the rows and the figures of each column",
    sourcesText: "See where the figures come from and how they compare with published ones",
    beforeUse: "Before you use it",
    /** By what the population counts. */
    onlyFor: {
      household: "This population counts households: a reform of the law cannot use it.",
      tax_household: "This population counts tax households, without their energy use: only a reform of the income tax can use it.",
      family: "This population only holds families with children, not all households: only a reform of family benefits can use it.",
    } as Record<Unit, string>,
    table: "Table",
    profile: "Profile",
    summary: "Summary",
    loadingData: "Loading data…",
    notShown: (why: string) => `These data cannot be shown. ${why}`,
  },

  upload: {
    dropHere: "Drop a CSV or Parquet file here, or ",
    chooseOne: "choose one",
    dropZone: "Drop zone for population file",
    file: "Table of households",
    columns: "One row per household, with these columns:",
    column: (label: string, unit: string | null, rule: string) => `${label}${unit === null ? "" : `, in ${unit}`}, ${rule}`,
    required: "Required",
    oneOfThese: "At least one of these",
    optional: "Optional",
    shared: "Everyone who can open this ReformLab sees the file you send.",
    guide: "How to prepare a table",
    sending: (file: string) => `Sending and checking ${file}…`,
    notSent: (file: string) => `${file} was not sent`,
    another: "Send another file",
    added: (size: string) => ` is in the library: ${size}.`,
    use: "Use it in the scenario",
  },

  table: {
    types: { integer: "whole", float: "number", string: "text", boolean: "yes/no" } as Record<string, string>,
    filter: "filter…",
    none: "No rows match the current filters",
    shown: (from: string, to: string, count: string) => `Showing ${from}–${to} of ${count}`,
    amongAll: (total: string) => ` (filtered from ${total})`,
    amongFirst: (loaded: string, total: string) => ` (among the first ${loaded} rows of the table, which has ${total})`,
    page: (number: number, total: number) => `Page ${number} / ${total}`,
    previous: "Previous page",
    next: "Next page",
  },

  profile: {
    columns: "Columns",
    kinds: { numeric: "numeric", categorical: "categorical" },
    shortKinds: { numeric: "num", categorical: "cat" },
    count: "Count",
    households: "What the rows stand for (household_weight)",
    rows: "Rows of the file",
    inRows: "This column is counted in rows.",
    empty: "This column is empty.",
    same: (value: string) => `The value is the same everywhere: ${value}.`,
    histogram: (column: string) => `Distribution of ${column}`,
    percentiles: "Percentiles",
    box: "The line covers at least 80%: at most 10% are below it, and at most 10% above. The box covers the middle half, and the thick line inside is the median.",
    column: "Column",
    number: "count",
    min: "min",
    max: "max",
    mean: "mean",
    median: "median",
    deviation: "std",
    nulls: "nulls",
    valuesOf: (column: string) => `Value counts for ${column}`,
    unique: (count: string) => `${count} different values. The chart shows the most frequent, 20 at most.`,
    crossWith: "Cross-tabulate with",
    crossColumn: "Cross-tab column selector",
    selectColumn: "Select column…",
    cross: (one: string, other: string) => `Cross-tab: ${one} × ${other}`,
    truncated: (pairs: string) => `Only the ${pairs} most frequent pairs are counted.`,
    otherValues: "All other values",
    missing: "(missing)",
    choose: "Select a column to profile",
  },

  summary: {
    overview: "Dataset Overview",
    rows: "rows",
    standFor: (units: string) => `${units} they stand for`,
    columns: "columns",
    types: "Column Types",
    numeric: (count: number) => `${count} numeric`,
    categorical: (count: number) => `${count} categorical`,
    completeness: "Completeness",
    column: "Column",
    type: "Type",
    nulls: "Empty cells",
    distinct: "Distinct values",
  },

  recipe: {
    uploaded: "This is a file that you sent. ReformLab checked its format. It does not know where its figures come from.",
    checks: "Checks against other figures",
    noChecks: "This population has not been compared with a published figure.",
    pass: (passed: number, total: number) => `${passed} of ${total} pass.`,
    doNotRely: "Do not rely on this population for the figures that fail.",
    figure: "Figure",
    obtained: "This population",
    comparedWith: "Compared with",
    ours: "our calculation",
    unit: "Unit",
    gap: "Gap",
    accepted: "Accepted",
    result: "Result",
    passes: "Passes",
    fails: "Fails",
    assumptions: "Assumptions",
    noAssumptions: "No assumption is recorded for this population.",
    otherValues: (values: string) => `Other plausible values: ${values}`,
    noSource: "No public source gives this value.",
    steps: "How it was made",
    noSteps: "The steps are not recorded for this population.",
    seed: (seed: number) => `Random draw started from ${seed}, so it always gives the same result.`,
    sources: "Sources",
    noSources: "No source is recorded for this population.",
    publishedOn: (date: string) => `Published: ${date}`,
    readOn: (date: string) => `read: ${date}`,
    licence: (name: string) => `licence: ${name}`,
    exactFile: "Exact file used",
    fingerprint: (sha: string) => `, fingerprint (SHA-256) ${sha}`,
  },

  run: {
    title: "Run the simulation",
    years: "Years to simulate",
    firstYear: "First year",
    lastYear: "Last year",
    onlyYear: (year: number) => `${year} only: the population has the incomes of that year.`,
    comparedWith: "Effects compared with",
    todaysLaw: (laws: string) => `Today's law${laws && `: ${laws}`}`,
    keptOnServer: "Results kept on the server",
    what: "What will be simulated",
    policy: (count: number): string => (count > 1 ? "Policies" : "Policy"),
    policyLine: (name: string, rate: string, fuels: string | null) => `${name}: ${rate}${fuels === null ? "" : ` on ${fuels}`}`,
    population: "Population",
    change: "Change",
    running: "Running…",
    wait: "The results open by themselves when they are ready.",
    noMemory: "This run needs more memory than the server has",
    lessMemory: "Simulate fewer years, or choose a population with fewer rows",
    notFinished: "The simulation did not finish",
  },

  whyNoRun: {
    noRate: (name: string, years: string) => `"${name}" has no value for ${years}: give one in step 1.`,
    noFuel: (name: string) => `"${name}" taxes no fuel: tick one in step 1.`,
    noChange: "The reform changes nothing yet: give a new value in step 1.",
    wrongValue: (label: string) => `"${label}": correct this value in step 1.`,
    noPolicy: "Choose a policy in step 1.",
    noPopulation: "Choose a population in step 2.",
    populationGone: "The population of this scenario is no longer in the library: choose another one in step 2.",
    otherPopulation: (why: string) => `${why} Choose another one in step 2.`,
    yearsReversed: "The last year comes before the first one.",
    tooManyYears: (most: number) => `A run covers ${most} years at most.`,
    noColumn: (names: string) => `This population has no column ${names} to group the results by.`,
    noPurchases: "This population does not describe cars and heating systems.",
    purchasesFrom: (year: number) =>
      `Investment decisions start in ${year} at the earliest: change the start year, or turn them off.`,
  },

  investment: {
    title: "Investment decisions",
    choice: "Let households buy cars and heating systems over the years",
    on: "The energy taxed falls as electric cars and other heating systems spread. A carbon tax above or below today's changes what households choose at each purchase.",
    off: "Without them, households keep the car and the heating system of the population, whatever the year.",
    values: (count: number) => `Values used and their sources (${count})`,
    assumption: "assumption",
    byTenth: (values: string) => `by tenth: ${values}`,
    tested: (low: string, high: string) => `Range tested: from ${low} to ${high}`,
    notTested: "No range tested for this value.",
  },

  kept: {
    title: "Results kept",
    all: "Keep every household",
    allText: "You can export the households, and choose later the column that groups the results.",
    groups: "Keep groups only",
    groupsText:
      "Totals by year and tenth of households, and by the columns you choose. The effects, the budget and the range are the " +
      "same. No export of the households, and no other column later.",
    rows: (count: string, one: boolean) => `${count} ${one ? "row" : "rows"} per year`,
    atMost: (rows: string) => `At most ${rows}`,
    lessThan: (size: string) => `less than ${size}`,
    about: (low: string, high: string) => `about ${low} to ${high}`,
    onDisk: (size: string) => `${size} on disk`,
    groupBy: (most: number) => `Group by tenth, and by up to ${most} columns`,
    noColumn: "This population has no column to group by. The results are kept by tenth of households.",
    columnGone: (name: string) => `This population has no column ${name} to group by: untick it.`,
    values: (shown: string, count: number) => `${shown}… (${count} values)`,
    empty: "empty",
  },

  runs: {
    title: "All runs",
    text: (most: number) => `Open a run, or tick up to ${most} of them to compare them below: the first one you tick is the reference.`,
    compare: (run: string) => `Compare ${run}`,
    notDeleted: "The run was not deleted",
    noName: "Run without a name",
    noPopulation: "Population not recorded",
    purchases: "with purchases of cars and heating systems",
    comparedWith: (point: string) => `compared with ${point}`,
    onlyGroups: "only groups kept",
    notFinished: "did not finish",
    gone: "results no longer on the server",
    more: (count: number) => `and ${count} more`,
    fewer: "Show less",
  },

  results: {
    title: "Results",
    notFinished: "This run did not finish, so it has no results.",
    gone: "The results of this run are no longer on the server. Run it again to see them.",
    loading: "Loading the runs…",
    runGone: "This run is no longer on the server.",
    notRun: "This scenario has not been run yet, or it was changed since its last run.",
    goToRun: "Go to step 3",
  },

  /** What the effects start from, as a thing then in a sentence, and how tenths are sorted. */
  points: { current_law: "today's law", law_before: "the law before the reform", none: (missing: string) => `${missing}` },
  under: { current_law: "under today's law", law_before: "before the reform", none: (missing: string) => `with ${missing}` },
  /** The policies that a comparison with none of them leaves out, one after the other: "no carbon tax and no energy voucher". */
  missing: { one: (name: string) => `no ${name}`, between: " and ", any: "none of these policies" },
  sorted: {
    standard_of_living: {
      lowest: "lowest standard of living",
      highest: "highest standard of living",
      fromTo: (first: number, last: number) => `from the lowest standard of living (${first}) to the highest (${last})`,
      note: "Standard of living is the income divided by the consumption units of the household, so that large and small households can be compared.",
    },
    income_per_part: {
      lowest: "lowest income per part",
      highest: "highest income per part",
      fromTo: (first: number, last: number) => `from the lowest income per part (${first}) to the highest (${last})`,
      note: "Tax households are sorted by their reference tax income divided by their number of tax parts, so that large and small families can be compared.",
    },
    declared_income: {
      lowest: "lowest declared income",
      highest: "highest declared income",
      fromTo: (first: number, last: number) => `from the lowest declared income (${first}) to the highest (${last})`,
      note: "Families are sorted by the income that the parents declared for 2017, on which the benefits of 2019 depend, divided by the consumption units of the family, so that large and small families can be compared.",
    },
    income: {
      lowest: "lowest incomes",
      highest: "highest incomes",
      fromTo: (first: number, last: number) => `from the lowest incomes (${first}) to the highest (${last})`,
      note: "Households are sorted by income whatever their size: this population does not give their consumption units.",
    },
  } as Record<TenthsBy, Record<"lowest" | "highest" | "note", string> & Record<"fromTo", (first: number, last: number) => string>>,

  effects: {
    title: "Who pays?",
    notAvailable: (why: string) => `The effect on households is not available: ${why}.`,
    loading: "Loading the effect on households…",
    by: "By",
    tenth: "Tenth",
    year: "Year shown",
    tax: "Tax paid by households, before VAT",
    taxOfFile: "Tax paid by the households of the file, before VAT",
    paid: "Paid to households",
    budget: "Change in the State budget, before VAT",
    aid: (payer: "state" | "energy_suppliers", year: number, cost: string, range: string) =>
      `${payer === "state" ? "Aid from the State" : "Aid from energy suppliers, outside the State budget,"} ` +
      `for what households choose: ${cost} in ${year}, ${range}.`,
    windfall: (amount: string) =>
      `Up to ${amount} more goes to households that would choose the same in the same year without this policy.`,
    withdrawn: (amount: string) => `Up to ${amount} is taken from households that still choose the same in the same year.`,
    changedMind: "The rest of the cost comes from households whose choice changes.",
    everyone: "All households, on average",
    oneTenth: (number: number, which: string | null) => `Tenth ${number}${which === null ? "" : ` (${which})`}`,

    whoPays: (year: number, answer: string, unsure: Tenths | null) =>
      `On average in ${year}, ${answer}.` +
      (unsure ? ` But ${tenths(unsure)} can gain or lose, depending on the inputs tested.` : ""),
    noneChanges: "no tenth of households gains or loses income",
    allGain: (statePays: boolean) =>
      `every tenth of households gains income${statePays ? ": the State pays, as it gives up or pays back what today's tax brings in" : ""}`,
    allLose: (stateGains: boolean) => `every tenth of households loses income${stateGains ? ": the State receives it" : ""}`,
    lose: (some: Tenths) => `${tenths(some)} ${some.many ? "lose" : "loses"} income`,
    gain: (some: Tenths) => `${tenths(some)} ${some.many ? "gain" : "gains"} income`,
    loseAndGain: (lose: Tenths, gain: Tenths) =>
      `${tenths(lose)} ${lose.many ? "lose" : "loses"} income and ${tenths(gain)} ${gain.many ? "gain" : "gains"} some`,

    /** `laws` are the parts of today's law that the policies replace, empty when a policy adds to it. */
    noneStart: (none: string, laws: string) => `Compared with ${none}, not with today's law${laws && `: ${laws}`}.`,
    todayStart: (laws: string) => `Compared with today's law, the same in every year simulated${laws && `: ${laws}. The policies replace it`}.`,
    eachReplaces: "Each run only replaces the part of the law that its policies change.",
    taxToday: (rate: string, fuels: string) => `Today's carbon tax is ${rate} per tonne on ${fuels}, and none of it is paid back to households.`,
    replacedEverywhere: "A carbon tax also replaces the one of today on the fuels that it leaves out.",
    onlyTax: (fuels: string) => `The policies only tax ${fuels}.`,
    onlyTaxNow: (fuels: string, others: string) => `The policies only tax ${fuels}: there is no longer any tax on ${others}.`,
    laterRises: "Later rises of the excise on heating fuels are not counted.",

    uneven: "The ten groups do not hold a tenth of the households each: this population has few rows, or many equal incomes.",

    whatRange: "The range runs from the lowest to the highest result when one documented input changes at a time. It is not a confidence interval.",
    noRange: (why: string) => `No uncertainty range: ${why}.`,
    loadingRange: "Range being computed…",
    averages: (households: string) => `Averages of ${households} households: they hide winners and losers within a group.`,
    leftOut: "VAT on the tax is not counted, nor the tax paid by firms and administrations.",
    population: (name: string) => `Population: ${name}.`,
    estimates: (years: string, purchases: boolean) =>
      `${purchases ? "Incomes, distances driven and needs for heating" : "Incomes and energy use"} are estimates for ${years}, ` +
      "whatever the year simulated: the range does not cover what changed since.",

    income: (under: string) => `Income ${under}`,
    effect: "Effect",
    share: "Share of income",
    range: "Range",
    howToRead: "How to read these figures",
    whereRange: "Where the range comes from",
    inYear: (year: number) => `In ${year}`,
    lowest: "Lowest result, and the input that gives it",
    highest: "Highest result, and the input that gives it",
    taxByInput: "Tax paid by households with each input",
    listed: "The sources are listed in step 2, under Sources and checks.",
    official: (amount: string, gap: string, above: boolean, outside: boolean) =>
      `Official costing: ${amount}${outside ? ", outside the range" : ""}. This result is ${gap} ${above ? "above" : "below"} it. Source:`,
    notVerified: "Not verified: ReformLab has no official costing to compare this result with.",
  },

  /** Instead of the same words of `effects`, which are those of a carbon tax: `beside` one, or `alone`. */
  otherPolicies: {
    beside: {
      allGain: (statePays: boolean) => `every tenth of households gains income${statePays ? ": the State pays" : ""}`,
    },
    alone: {
      title: "Who gains, who loses?",
      budget: "Change in the State budget",
      leftOut: "Taxes and the other benefits do not change.",
      taxByInput: "Change in the State budget with each input",
      estimates: (years: string) =>
        `The population describes ${years}, whatever the year simulated: the range does not cover what changed since.`,
    },
  },

  /** What the results of an energy voucher say. */
  voucher: {
    byInput: "Households entitled to the voucher with each input",
    entitled: "Households entitled to the voucher",
    haveRight: "Entitled to the voucher",
    lose: "Lose income",
    knownErrors: "Known errors on the energy voucher, explained in step 2 under Sources and checks:",
    knownError: (name: string, here: string, other: string, unit: string) => `${name}: ${here} here, ${other} (${unit})`,
    published: (figure: string) => `${figure} published`,
    calculated: (figure: string) => `${figure} in another calculation of ours`,
  },

  /** What the results of any reform of the law say. */
  reform: {
    cost: "Cost to the State",
    costOrGain: "Cost to the State (below zero, a gain)",
    gain: "Gain for the State",
    winners: "Households that gain",
    losers: "Households that lose",
    onAverage: (amount: string) => `${amount} a year on average`,
  },
  /** What is said of each reform of the law, from the choice of its values to its results. */
  reforms: {
    tax_benefit: {
      name: "Reform of the income tax",
      about: (year: number) => `Simulated alone, for ${year} only, with a population of tax households.`,
      alone: "A reform of the income tax is simulated alone: remove what this scenario has first.",
      fromLaw: (year: number) => `Start from the law applied to the incomes of ${year}, and change its values yourself.`,
      values: (year: number) => `Change the values you want. "In force" means the law applied to the incomes of ${year}.`,
      without: (year: number) => `The law applied to the incomes of ${year}, without the reform`,
      notHouseholds: "This population counts households, but a reform of the income tax needs tax households.",
      start: "Compared with the law before the reform, applied to the same incomes: nobody changes their behaviour.",
      limits: "Before you conclude on losers, on one kind of family or on high incomes, read the limits of the population in step 2, under Before you use it.",
      /** Instead of the same ones of `effects`. */
      effects: {
        title: "Who gains, who loses?",
        loadingRange: "Range being computed, about 30 s…",
        income: (under: string) => `Reference tax income minus tax, ${under}`,
        leftOut: "Income is the reference tax income minus the income tax: benefits and tax credits are not counted.",
        taxByInput: "Cost to the State with each input",
        estimates: (years: string) => `The incomes are estimates for ${years}.`,
      },
    },
    family_benefits: {
      name: "Reform of family benefits",
      about: (year: number) => `Simulated alone, for ${year} only, with your own table of families with children. ReformLab has none that gives the published totals back.`,
      alone: "A reform of family benefits is simulated alone: remove what this scenario has first.",
      fromLaw: (year: number) => `Start from the law of ${year}, and change its values yourself.`,
      values: (year: number) => `Change the values you want. "In force" means the law of ${year}.`,
      without: (year: number) => `The law of ${year}, without the reform`,
      notHouseholds: "This population counts households, but a reform of family benefits needs families with children, and the age of each child.",
      start: "Compared with the law before the reform, for the same families: nobody changes their behaviour.",
      limits: "Before you conclude on one type of family, read the limits of the population in step 2, under Before you use it.",
      effects: {
        title: "Who gains, who loses?",
        loadingRange: "Range being computed, a few minutes…",
        income: (under: string) => `Disposable income, benefits included, ${under}`,
        leftOut:
          "The State is here the State and Social Security, which pays family benefits. Only these benefits change: RSA and the activity bonus, which count part of them as income, are not computed again. " +
          "Amounts are before the CRDS, 0.5% taken from them. Every family that has the right to a benefit receives it.",
        taxByInput: "Cost to the State with each input",
        estimates: (years: string) => `The incomes and the families are estimates for ${years}.`,
      },
    },
  } as Record<LawReform, {
    name: string; alone: string; notHouseholds: string; start: string; limits: string;
    about: (year: number) => string; fromLaw: (year: number) => string; values: (year: number) => string; without: (year: number) => string;
    effects: Record<"title" | "loadingRange" | "leftOut" | "taxByInput", string> & Record<"income" | "estimates", (text: string) => string>;
  }>,

  /** What the results of a reform of family benefits say of each benefit. */
  benefits: {
    each: "What each benefit costs in a year",
    benefit: "Benefit",
    byLaw: "Before the reform",
    withReform: "With the reform",
    change: "Change",
    notVerified: "The amounts of the law are checked family by family, not the totals: on public data, this calculation pays 10 to 29% less than what was paid in 2019, depending on the benefit. Before you conclude, compare the amounts before the reform with those that the CNAF publishes.",
    knownErrors: "Known errors on family benefits, explained in step 2 under Sources and checks:",
  },

  equipment: {
    title: (year: number) => `Cars and heating systems on 1 January ${year}`,
    notAvailable: (why: string) => `Cars and heating systems are not available: ${why}.`,
    loading: "Loading cars and heating systems…",
    share: "Share",
    today: "Today's law",
    policy: "This policy",
    effect: "Effect, in points",
    text: (rate: string) =>
      `Today's law is a carbon tax of ${rate} per tonne. What is bought in a year counts from the next 1 January. ` +
      "In each range, one documented value changes at a time. A value that moves both shares alike leaves the effect as it is.",
    everyYear: "Every year",
    year: "Year",
    byTenth: "By tenth of income",
    leftOut: "What this leaves out",
  },

  details: {
    title: "Downloads and details of this run",
    csv: "Every household and year, for a spreadsheet.",
    parquet: "The same table, for Python or R.",
    package: "Replication package",
    packageText:
      "The same table with the record of the run: policies, assumptions and the fingerprint of the file of households. " +
      "This file is not inside.",
    packageGuide: "How to do the run again",
    failed: "The download failed",
    noHouseholds: "This run only kept its results by group. To export the households, run it again and keep every household.",
    notAvailable: (why: string) => `The details are not available: ${why}.`,
    rowsKept: "Rows kept",
    rows: (count: string, groups: boolean) =>
      `${count}, ${groups ? "one per group of households and year" : "one per row of the population and year"}`,
    purchases: "Cars and heating systems bought",
    simulated: "Simulated",
    notSimulated: "Not simulated",
    notRecorded: "Not recorded",
    started: "Started",
    finished: "Finished",
    population: "Identifier of the population",
    run: "Identifier of the run",
    record: "Identifier of its record",
    version: "Version of the calculation",
    columns: "Columns",
  },

  charts: {
    colours: "What the colours stand for",
    image: "Image",
    figures: "Show the figures",
    hide: "Hide the figures",
    moreLines: (shown: number) => `The first ${shown} lines. The CSV file has them all.`,
    noImage: "This browser could not make the image",
    failed: "This chart could not be drawn: choose something else to look at. The rest of the page is not affected.",
  },
  views: {
    look: "Look at",
    then: "then by",
    colour: "Colours by",
    nothing: "nothing else",
    loading: "Loading the chart…",
    notShown: "This view cannot be shown",
    year: "Year",
    tenth: "Tenth of households",
    run: "Run",
    others: "Other values",

    looks: {
      effect: "Effect in euros",
      winners: "Winners and losers",
      share: "Effect as a share of income",
      spread: "Spread",
      distribution: "Number by amount",
      points: "One point per row",
      budget: "State budget",
    },
    questions: {
      effect: (byYear: boolean): string => (byYear ? "Does the average effect change over the years?" : "Who gains and who loses, on average?"),
      winners: (byYear: boolean): string => (byYear ? "Does the number of losers change over the years?" : "How many gain, and how many lose?"),
      share: (byYear: boolean): string => (byYear ? "Does the effect weigh more on incomes over the years?" : "Is the effect large next to their income?"),
      spread: () => "Within a group, is the effect the same for all?",
      distribution: () => "How many gain or lose each amount?",
      points: (_byYear: boolean, sorted: TenthsBy): string =>
        `With the same ${{ standard_of_living: "standard of living", income: "income", income_per_part: "income per part", declared_income: "declared income" }[sorted]}, is the effect the same?`,
      budget: () => "What does the State receive, and what does it gain or lose?",
    },

    effect: (under: string) => `Income with the policies minus income ${under}, in euros per household and year.`,
    share: (under: string) => `What each group gains or loses, in % of its income ${under}.`,
    winners: (under: string) => `Share of households whose income falls, stays the same or rises, compared with their income ${under}.`,
    losers: (under: string) => `Share of households whose income falls, compared with their income ${under}. The table of figures also gives those who gain.`,
    spread:
      "Change in income, in euros per household and year. The line covers at least 80% of the households of the group: at most 10% are below it, " +
      "and at most 10% above. The box covers the middle half, and the thick line inside is the median.",
    distribution: "Share of households, by what they gain or lose in a year.",
    points: (from: string) =>
      `Each point is a row of the population, and its area follows the number of households that it stands for. Above zero, income rises; from left to right, ${from}.`,
    from: { standard_of_living: "the standard of living rises", income: "incomes rise", income_per_part: "the income per part rises", declared_income: "the declared income rises" } as Record<TenthsBy, string>,
    budget: (under: string, weighted: boolean) =>
      `Totals of each year. The change in the budget is compared with the situation ${under}: above zero, the State gains. ` +
      "The other bars add up to it. What the State pays, or already received in that situation, is below zero. What it already paid is above." +
      (weighted ? "" : " The population has no weights: these are the totals of its rows, not of a country."),
    newChoices:
      "“Effect of new choices” is what changes in a law that no policy modifies, because households choose something else: with more electric cars, less tax on fuel.",

    whom: (year: number | null, by: string | null, then: string | null) => {
      const groups = [by, then].filter(Boolean).join(", then by ");
      const said = [year === null ? "" : `in ${year}`, groups && `by ${groups}`].filter(Boolean).join(", ");
      return said && `${said.charAt(0).toUpperCase()}${said.slice(1)}.`;
    },
    byTenth: (fromTo: string) => `tenth of households, ${fromTo}`,
    merged: (values: number) => `The ${values} values that the fewest have are together, under "Other values".`,
    someOnly: (column: string, values: string) => `${column}: only ${values} are drawn.`,
    sampled: (drawn: string, rows: string) => `${drawn} rows of ${rows}, taken at regular steps from the lowest to the highest.`,
    outside: (share: string) => `The most extreme, ${share} of all, are out of the frame.`,
    noGroupRange: "There is no range by group: it is computed by tenth only.",
    fewRows: (most: number, few: number, all: number) =>
      `Groups of fewer than ${most} rows of the population: ${few} of ${all}. A row is one household, or several that are alike. ` +
      "The figures of these groups are fragile, and the table tells which ones they are.",
    blackLine: "The black line is the range: from the lowest to the highest result when one assumption changes.",
    dependsMore: (column: string, lowest: string, highest: string) =>
      `The effect varies more with "${column}" than with the tenth: from ${lowest} to ${highest} on average, depending on the group.`,
    seeIt: "Show it",
    alone: "This population has a single row in each group: it cannot tell how much households of the same group differ.",

    rows: "Rows of the population",
    households: "Number of households",
    ofAll: "Share of households",
    losing: "Households whose income falls",
    many: (count: string) => `${count} households`,
    lose: "Income falls",
    same: "Income stays the same",
    gain: "Income rises",
    loses: "Loss",
    gains: "Gain",
    lowest: "Lowest",
    highest: "Highest",
    below: (share: string) => `At most ${share} are below`,
    half: "Median",
    sortedBy: { standard_of_living: "Standard of living, in € per year", income: "Income, in € per year", income_per_part: "Income per part, in € per year", declared_income: "Declared income per consumption unit, in € per year" } as Record<TenthsBy, string>,
    amount: "Change in income",
    noChange: "No change",
    losesMore: (amount: string) => `Loss of ${amount} or more`,
    gainsMore: (amount: string) => `Gain of ${amount} or more`,
    losesUpTo: (amount: string) => `Loss of less than ${amount}`,
    gainsUpTo: (amount: string) => `Gain of less than ${amount}`,
    losesBetween: (low: string, high: string) => `Loss of ${low} to less than ${high}`,
    gainsBetween: (low: string, high: string) => `Gain of ${low} to less than ${high}`,
    received: "Paid by households",
    change: "Change in the State budget",
  },

  comparison: {
    title: "Runs side by side",
    table: "Difference from the first run",
    notPossible: (why: string) => `These runs cannot be compared. ${why}.`,
    otherStart: (starts: string) =>
      `These runs do not have the same starting point, so their effects cannot be compared: ${starts}. Run them again against today's law.`,
    start: (run: string, point: string) => `${run} is compared with ${point}`,
    point: (point: string, rate: string) => `${point} (${rate} per tonne)`,
    otherUnits: (units: string) => `These runs cannot be compared: their amounts are not for the same thing (${units}).`,
    noYear: "These runs have no year in common.",
    year: "Year compared",
    export: "Export CSV",
    otherPopulations: "These runs use different populations: their differences do not come from the policies alone.",
    otherSorting:
      "These runs do not sort households in the same way, by income or by standard of living: compare all households, not tenth by tenth.",
    purchases: (runs: string) =>
      `Households buy cars and heating systems in ${runs} only: the differences do not come from the policies alone.`,
    everyone: "All households",
    minus: (run: string, reference: string) => `${run} minus ${reference}`,
    loadingRanges: "Ranges being computed: they will join the chart and the table.",
    ranges:
      "Ranges run from the lowest to the highest result when one documented input changes at a time. They are not confidence " +
      "intervals. For a difference, the same input changes in both runs.",
    noRange: (run: string, why: string) => `No range for ${run}: ${why}.`,
  },

  help: {
    title: "Help",
    /** Added to step 3 when households can buy: not for a reform of the law. */
    purchases: "Investment decisions let households buy cars and heating systems over the years. The values used and their sources are listed below the box",
    welcome: {
      summary: "A study takes four steps, in the panel on the left. You can go back to any of them.",
      tips: [
        "Policy: the carbon taxes, the energy voucher or the reform of the law to simulate, and their values",
        "Population: the households, tax households or families they apply to",
        "Run: the years, and what the effects are compared with",
        "Results: who pays, who gains, and the range of the figures",
      ],
      words: [],
    } as HelpEntry,
    policies: {
      summary: "Choose what to simulate: carbon taxes, an energy voucher, or a reform of the income tax or of family benefits.",
      tips: [
        "Several taxes add up: the screen says so when they apply to the same fuels",
        "The taxes you choose replace the one in force today. To raise it, choose a tax with the new total rate, or add a second tax to one of €44.6",
        "The energy voucher you choose replaces the one in force. It is simulated alone, or with carbon taxes: multiply its amounts, or change its ceilings and amounts one by one",
        "A reform of the income tax starts from the cut of 2020, or from the law: change the values you want, one click puts them back",
        "A reform of family benefits changes the amounts, the ceilings and the shares of the law of 2019, one by one",
        "You do not need to save to run. Save to find the policies again, or to share them",
      ],
      words: [
        { word: "Rate", meaning: "What is paid for each tonne of CO2 that the fuels give off. In France it has been €44.6 since 2018." },
        { word: "Tax household", meaning: "The persons on one tax declaration (foyer fiscal). Two partners who are neither married nor in a PACS are two tax households." },
        { word: "Part", meaning: "What the income is divided by before the scale applies: 1 for a single person, 2 for a couple, and a half or a whole one for each child." },
      ],
    } as HelpEntry,
    population: {
      summary: "Choose a population built from public statistics, or your own table. A carbon tax needs households, an energy voucher needs households with their tax income, a reform of the income tax needs tax households, a reform of family benefits needs families with children.",
      tips: [
        "Sources and checks shows where the figures come from, what was supposed, and how the totals compare with published ones",
        "A table that you upload is checked first, and refused with a reason if something is wrong",
        "You can delete the tables that were uploaded, not the built-in populations",
      ],
      words: [
        { word: "Row", meaning: "One row can stand for many households, tax households or families that are alike. Its weight (household_weight) says how many." },
        { word: "Check", meaning: "A total computed on the population, next to the figure that a public institution published, or that we calculated another way: it is then marked 'our calculation'. It fails when the gap is larger than the tolerance." },
      ],
    } as HelpEntry,
    run: {
      summary: "Each year is computed twice: with the policies, and with what you compare them with.",
      tips: [
        "Results kept on the server: keep only groups to save space. The effects are the same, but the rows of the population can no longer be downloaded",
      ],
      words: [],
    } as HelpEntry,
    results: {
      summary: "Above zero, income goes up. Below zero, it goes down.",
      tips: [
        "Choose above the chart what it shows, and by which groups: by tenth, by year, or by what the population says of its households, such as their heating",
        "Under each chart: its figures in a table, and the chart as an image or its figures as a CSV file",
        "Each run is kept: find it again in the list, and tick several to compare them",
      ],
      words: [
        { word: "Tenth", meaning: "Households are sorted by income, divided by their consumption units when the population gives them, tax households by income per tax part, and families by the income declared two years before. They are then split into ten groups of the same size, unless many have the same income." },
        { word: "Range", meaning: "How far a figure moves when one documented input changes. It is not a confidence interval. Lower on the page, a table names the input behind each end." },
      ],
    } as HelpEntry,
    onePopulation: {
      summary: "The rows, the figures of each column, a summary, and how the population was made.",
      tips: [
        "Table: click a column header to sort, type in a filter box to keep some rows",
        "Profile: choose a column on the left to see how its values are spread, and a second one under Cross-tabulate with to see both together",
        "Summary: columns with more than 10% of empty cells are in amber, more than 50% in red",
      ],
      words: [
        { word: "Percentile", meaning: "10% are below the 10th percentile (p10), half are below the median." },
      ],
    } as HelpEntry,
  },
};

export type Texts = typeof en;
