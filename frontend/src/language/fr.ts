// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/**
 * Ce que l'écran dit en français, avec les mêmes noms que dans `en.ts`. Les espaces insécables avant : ; ? ! % € et
 * dans les guillemets sont ajoutées par `index.ts` : écrire ici des espaces ordinaires.
 */

import type { Tenths, Texts } from "./en";

const ordinal = (tenth: number | string) => (String(tenth) === "1" ? "1er" : `${tenth}e`);
const inTenths = ({ text, many }: Tenths) => (many ? `dans les dixièmes ${text}` : `dans le ${ordinal(text)} dixième`);

export const fr: Texts = {
  locale: "fr-FR",
  decimalSign: ",",
  euros: (figure, scale = "") => `${figure}\u00a0${{ "": "", M: "M", bn: "Md" }[scale]}€`,
  percent: (figure) => `${figure} %`,
  fileSize: (figure, scale) => `${figure}\u00a0${scale}o`,
  and: " et ",
  or: " ; ou ",
  colon: " : ",
  to: (low, high) => `de ${low} à ${high}`,
  series: (first, last) => `${first} à ${last}`,
  range: (low, high, between = " ") => `de ${low}${between}à ${high}`,

  language: "Langue",
  close: "Fermer",
  add: "Ajouter",
  save: "Enregistrer",
  delete: "Supprimer",
  notKnown: "non connu",
  source: "Source",
  sourcesAndChecks: "Sources et vérifications",
  firstAPopulation: "Choisissez d'abord une population.",
  tryExample: "Essayer l'exemple",

  steps: {
    title: "Étapes",
    names: { policies: "Politique", population: "Population", run: "Simulation", results: "Résultats" },
    step: (number, name, done) => `Étape ${number} : ${name}${done ? ", faite" : ""}`,
    next: (name) => `Suivant : ${name}`,
    gone: "N'est plus dans la liste",
    ready: "Disponibles",
    expandLeft: "Déplier le panneau de gauche",
    collapseLeft: "Replier le panneau de gauche",
    expandRight: "Déplier le panneau de droite",
    collapseRight: "Replier le panneau de droite",
  },

  top: {
    firstPage: "ReformLab, page d'accueil",
    documentation: "Documentation (en anglais)",
    sourceCode: "Code source sur GitHub",
    noAnswer: "Le serveur ne répond pas : rien ne peut être simulé ni enregistré.",
  },

  errors: {
    noAnswer: "Le serveur ne répond pas",
    answered: (status) => `Le serveur a répondu par l'erreur ${status}, sans dire pourquoi`,
    tryAgain: "Vérifiez votre connexion, puis réessayez",
    unexpected: (message) => `Cette page a rencontré une erreur : ${message}`,
  },

  login: {
    tagline: "Voir les effets avant le vote.",
    shared: "Mot de passe commun à tous les utilisateurs",
    password: "Mot de passe",
    enterPassword: "Saisir le mot de passe",
    checking: "Vérification…",
    enter: "Entrer",
    failed: "La connexion a échoué",
    footer: "Logiciel libre · Données publiques · France et Europe",
  },

  welcome: {
    title: "ReformLab estime qui, parmi les ménages français, paie une taxe carbone, qui y gagne, et à quel point ces chiffres sont sûrs.",
    example: (name) => `${name}. Tout est déjà choisi : il ne reste qu'à lancer la simulation.`,
    start: "Partir de ma propre politique",
    startText: "Choisissez une taxe et son taux, puis les ménages, et lancez la simulation.",
  },

  example: {
    name: "Exemple : une taxe carbone plus élevée, rendue à parts égales",
    note:
      "Ceci est un exemple, pas une proposition. Il garde la taxe carbone actuelle, de 44,60 € par tonne de CO2, y ajoute " +
      "55,40 € pour atteindre 100 €, et rend ce supplément à tous les ménages à parts égales. Un ménage qui consomme peu de " +
      "carburant, de fioul et de gaz reçoit plus qu'il ne paie ; un ménage qui en consomme beaucoup paie plus qu'il ne reçoit.",
    today: "Taxe carbone en vigueur",
    extra: "Taxe carbone supplémentaire, rendue à parts égales",
  },

  scenarios: {
    title: "Scénarios",
    new: "Nouveau scénario",
    name: "Nom de ce scénario",
    replace: "Remplacer",
    what: "Un scénario réunit les politiques, la population et les choix de l'étape 3. Il n'est enregistré que dans ce navigateur.",
    saved: "Scénarios enregistrés",
    isSaved: (name) => `« ${name} » est enregistré dans ce navigateur`,
    noRoom: "Le scénario n'a pas été enregistré : ce navigateur n'a plus de place",
    makeRoom: "Supprimez un scénario enregistré, puis réessayez",
    lose: "Perdre les politiques de l'étape 1 ?",
    loseText: "Elles ne sont pas enregistrées : ce que vous ouvrez va les remplacer.",
    loseThem: "Les perdre et continuer",
    keepThem: "Les garder",
  },

  deletion: {
    of: (name) => `Supprimer ${name}`,
    question: "Supprimer ?",
    forEveryone: "Supprimer pour tout le monde ?",
    keep: "Garder",
  },

  fuels: { transport_fuel: "carburants", heating_fuel: "fioul domestique", natural_gas: "gaz naturel" },
  theFuels: { transport_fuel: "les carburants", heating_fuel: "le fioul domestique", natural_gas: "le gaz naturel" },
  noFuel: "aucune énergie",
  units: { household: "ménages", tax_household: "foyers fiscaux" },

  policies: {
    title: "Choisir une politique",
    open: "Ouvrir des politiques enregistrées",
    save: "Enregistrer ces politiques",
    toAdd: "Politiques à ajouter",
    addOne: (name) => `Ajouter ${name}`,
    notInList: (names, why) => `Absent de cette liste : ${names} (${why}).`,
    ofScenario: "Politiques de ce scénario",
    none: "Ajoutez une politique de la liste : vous pourrez ensuite changer son taux.",
    ratesFor: (years) => `Taux pour ${years}, les années à simuler, que vous pouvez changer à l'étape 3.`,
    addFirst: "Ajoutez d'abord une politique.",
    notOpened: (name) => `« ${name} » n'a pas été ouvert`,

    remove: "Retirer",
    removeOne: (name) => `Retirer ${name}`,
    fuelsTaxed: "Énergies taxées",
    tickFuel: "Cochez au moins une énergie",
    rate: "Taux, en € par tonne de CO2",
    everyYear: "Le même chaque année",
    orByYear: "ou par an :",

    noRate: "sans taux",
    perTonne: (rate) => `${rate} par tonne`,
    withRate: (name, rate, fuels) => `${name}, ${rate}${fuels === null ? "" : ` sur ${fuels}`}`,
    lower: (share, fuel) => `Le taux est réduit de ${share} sur ${fuel}.`,
    multiplied: (values) => `Le taux est multiplié, du 1er au 10e dixième de ménages, par : ${values}.`,
    kept: "L'État conserve la recette de la taxe.",
    paidBackEqually: "Toute la recette de la taxe est rendue aux ménages, à parts égales.",
    paidBackByTenth: (shares) =>
      "Toute la recette de la taxe est rendue aux ménages, davantage à certains dixièmes qu'à d'autres. " +
      `Parts, du 1er au 10e dixième : ${shares}.`,
    unknownUse: (name) => `Usage inconnu de la recette : ${name}.`,
    notSimulated: "Pas encore simulée : une simulation avec cette politique est refusée.",
  },

  rateProblems: {
    missing: "Valeur obligatoire",
    negative: "Doit être positif ou nul",
    unclear: "Ambigu : écrivez 1000 pour mille, 1,0 pour un",
    noNumber: "Doit être un nombre",
  },

  sets: {
    openTitle: "Ouvrir des politiques enregistrées",
    none: "Rien n'est encore enregistré.",
    policies: (count) => `${count} ${count === 1 ? "politique" : "politiques"}`,
    name: "Nom",
    description: "Description, si elle est utile",
    replaces: (name) => `Ceci remplace « ${name} » pour toutes les personnes qui ont accès à ce ReformLab.`,
    shared: "Toutes les personnes qui ont accès à ce ReformLab voient les politiques que vous enregistrez.",
    saving: "Enregistrement…",
    saveChanges: "Enregistrer les changements",
    isSaved: (name) => `« ${name} » est enregistré`,
    notSaved: "Les politiques n'ont pas été enregistrées",
    notDeleted: (name) => `« ${name} » n'a pas été supprimé`,
    modified: (name) => `${name} (modifié)`,
    withScenario: (name) => `Enregistrées avec le scénario « ${name} »`,
    nowhere: "Non enregistrées",
  },

  populations: {
    title: "Choisir les ménages",
    upload: "Envoyer votre tableau",
    loading: "Chargement des populations…",
    none: "Aucune population n'est disponible : envoyez votre tableau.",
    notDeleted: "La population n'a pas été supprimée",
    all: "Toutes les populations",
    uploaded: "Envoyée",
    builtIn: "Fournie",
    checks: (passed, total) => `${passed} vérifications réussies sur ${total}`,
    size: (rows, one, count, units) => `${rows} ${one ? "ligne" : "lignes"} pour ${count} ${units}`,
    noUse: "inutilisable",
    choose: "Choisir",
    chosen: "Choisie",
    explore: "Explorer",
    exploreText: "Voir les lignes et les chiffres de chaque colonne",
    sourcesText: "Voir d'où viennent les chiffres et leur écart avec les chiffres publiés",
    beforeUse: "Avant de l'utiliser",
    table: "Tableau",
    profile: "Colonnes",
    summary: "Résumé",
    loadingData: "Chargement des données…",
    notShown: (why) => `Ces données ne peuvent pas être affichées. ${why}`,
  },

  upload: {
    dropHere: "Déposez ici un fichier CSV ou Parquet, ou ",
    chooseOne: "choisissez-en un",
    dropZone: "Zone où déposer le fichier",
    file: "Tableau de ménages",
    columns: "Une ligne par ménage, avec ces colonnes :",
    column: (label, unit, rule) => `${label}${unit === null ? "" : `, en ${unit}`}, ${rule}`,
    required: "Obligatoire",
    oneOfThese: "Au moins une de celles-ci",
    optional: "Facultative",
    shared: "Toutes les personnes qui ont accès à ce ReformLab voient le fichier que vous envoyez.",
    guide: "Comment préparer un tableau (en anglais)",
    sending: (file) => `Envoi et vérification de ${file}…`,
    notSent: (file) => `${file} n'a pas été envoyé`,
    another: "Envoyer un autre fichier",
    added: (size) => ` est dans la liste : ${size}.`,
    use: "L'utiliser dans le scénario",
  },

  table: {
    types: { integer: "entier", float: "nombre", string: "texte", boolean: "oui/non" },
    filter: "filtrer…",
    none: "Aucune ligne ne correspond aux filtres",
    shown: (from, to, count, total) =>
      `Lignes ${from} à ${to} sur ${count}${total === null ? "" : ` (retenues parmi ${total})`}`,
    page: (number, total) => `Page ${number} / ${total}`,
    previous: "Page précédente",
    next: "Page suivante",
  },

  profile: {
    columns: "Colonnes",
    kinds: { numeric: "nombres", categorical: "catégories" },
    shortKinds: { numeric: "nb", categorical: "cat" },
    count: "Compter",
    households: "Ce que les lignes représentent (household_weight)",
    rows: "Les lignes du fichier",
    inRows: "Cette colonne est comptée en lignes.",
    empty: "Cette colonne est vide.",
    same: (value) => `La valeur est la même partout : ${value}.`,
    histogram: (column) => `Répartition de ${column}`,
    percentiles: "Centiles",
    box: "Le trait couvre 80 % des cas : 10 % sont au-dessous et 10 % au-dessus. Le rectangle couvre la moitié centrale, et le trait épais à l'intérieur est la médiane.",
    column: "Colonne",
    number: "nombre",
    min: "minimum",
    max: "maximum",
    mean: "moyenne",
    median: "médiane",
    deviation: "écart-type",
    nulls: "vides",
    valuesOf: (column) => `Nombre par valeur de ${column}`,
    unique: (count) => `${count} valeurs différentes. Le graphique montre les plus fréquentes, 20 au plus.`,
    crossWith: "Croiser avec",
    crossColumn: "Colonne à croiser",
    selectColumn: "Choisir une colonne…",
    cross: (one, other) => `Croisement : ${one} × ${other}`,
    truncated: (pairs) => `Seules les ${pairs} paires les plus fréquentes sont comptées.`,
    otherValues: "Toutes les autres valeurs",
    missing: "(vide)",
    choose: "Choisissez une colonne",
  },

  summary: {
    overview: "Vue d'ensemble",
    rows: "lignes",
    standFor: (units) => `${units} représentés`,
    columns: "colonnes",
    types: "Types de colonnes",
    numeric: (count) => `${count} de nombres`,
    categorical: (count) => `${count} de catégories`,
    completeness: "Cases remplies",
    column: "Colonne",
    type: "Type",
    nulls: "Cases vides",
    distinct: "Valeurs distinctes",
  },

  recipe: {
    uploaded: "Ce fichier a été envoyé par un utilisateur. ReformLab a vérifié son format, mais ne sait pas d'où viennent ses chiffres.",
    checks: "Comparaison avec les chiffres publiés",
    noChecks: "Cette population n'a été comparée à aucun chiffre publié.",
    pass: (passed, total) => `${passed} vérifications réussies sur ${total}.`,
    doNotRely: "N'utilisez pas cette population pour les chiffres dont la vérification échoue.",
    figure: "Chiffre",
    obtained: "Cette population",
    published: "Publié",
    unit: "Unité",
    gap: "Écart",
    accepted: "Accepté",
    result: "Résultat",
    passes: "Réussie",
    fails: "Échouée",
    assumptions: "Hypothèses",
    noAssumptions: "Aucune hypothèse n'est notée pour cette population.",
    otherValues: (values) => `Autres valeurs plausibles : ${values}`,
    noSource: "Aucune source publique ne donne cette valeur.",
    steps: "Comment elle a été construite",
    noSteps: "Les étapes ne sont pas notées pour cette population.",
    seed: (seed) => `Tirage au sort de graine ${seed} : il donne toujours le même résultat.`,
    sources: "Sources",
    noSources: "Aucune source n'est notée pour cette population.",
    publishedOn: (date) => `Publication : ${date}`,
    readOn: (date) => `consultation : ${date}`,
    licence: (name) => `licence : ${name}`,
    exactFile: "Fichier exact utilisé",
    fingerprint: (sha) => `, empreinte (SHA-256) ${sha}`,
  },

  run: {
    title: "Lancer la simulation",
    years: "Années à simuler",
    firstYear: "Première année",
    lastYear: "Dernière année",
    comparedWith: "Effets mesurés par rapport à",
    compareWith: {
      current_law: "La loi actuelle : la taxe carbone déjà comprise dans les prix",
      no_carbon_tax: "L'absence de toute taxe carbone",
    },
    keptOnServer: "Résultats conservés sur le serveur",
    what: "Ce qui sera simulé",
    policy: (count) => (count > 1 ? "Politiques" : "Politique"),
    policyLine: (name, rate, fuels) => `${name} : ${rate} sur ${fuels}`,
    population: "Population",
    change: "Modifier",
    running: "Simulation en cours…",
    wait: "Les résultats s'ouvrent d'eux-mêmes dès qu'ils sont prêts.",
    noMemory: "Cette simulation demande plus de mémoire que le serveur n'en a",
    lessMemory: "Simulez moins d'années, ou choisissez une population qui a moins de lignes",
    notFinished: "La simulation ne s'est pas terminée",
  },

  whyNoRun: {
    noRate: (name, years) => `« ${name} » n'a pas de taux pour ${years} : donnez-en un à l'étape 1.`,
    noFuel: (name) => `« ${name} » ne taxe aucune énergie : cochez-en une à l'étape 1.`,
    noPolicy: "Choisissez une politique à l'étape 1.",
    noPopulation: "Choisissez une population à l'étape 2.",
    populationGone: "La population de ce scénario n'est plus dans la liste : choisissez-en une autre à l'étape 2.",
    yearsReversed: "La dernière année précède la première.",
    tooManyYears: (most) => `Une simulation couvre ${most} ans au plus.`,
    noColumn: (names) => `Cette population n'a pas de colonne ${names} pour grouper les résultats.`,
    noPurchases: "Cette population ne décrit pas les voitures et les chauffages.",
    purchasesFrom: (year) =>
      `Les achats de voitures et de chauffages sont simulés à partir de ${year} : changez la première année, ou désactivez-les.`,
  },

  investment: {
    title: "Achats de voitures et de chauffages",
    choice: "Les ménages achètent des voitures et des chauffages au fil des années",
    on: "L'énergie taxée diminue à mesure que les voitures électriques et les autres chauffages se répandent. Une taxe carbone plus forte ou plus faible que l'actuelle change ce que les ménages choisissent à chaque achat.",
    off: "Sans ces achats, les ménages gardent la voiture et le chauffage qu'ils ont dans la population, quelle que soit l'année.",
    values: (count) => `Valeurs utilisées et leurs sources (${count})`,
    assumption: "hypothèse",
    byTenth: (values) => `par dixième : ${values}`,
    tested: (low, high) => `Fourchette testée : de ${low} à ${high}`,
    notTested: "Aucune autre valeur n'est testée.",
  },

  kept: {
    title: "Résultats conservés",
    all: "Conserver chaque ménage",
    allText: "Vous pourrez exporter les ménages, et choisir plus tard la colonne qui groupe les résultats.",
    groups: "Ne conserver que des groupes",
    groupsText:
      "Totaux par année et par dixième de ménages, et selon les colonnes que vous choisissez. Les effets, le budget et la " +
      "fourchette sont les mêmes. Les ménages ne pourront pas être exportés, et aucune autre colonne ne pourra être choisie plus tard.",
    rows: (count, one) => `${count} ${one ? "ligne" : "lignes"} par an`,
    atMost: (rows) => `Au plus ${rows}`,
    lessThan: (size) => `moins de ${size}`,
    about: (low, high) => `environ ${low} à ${high}`,
    onDisk: (size) => `${size} sur le disque`,
    groupBy: (most) => `Grouper par dixième, et selon ${most} colonnes au plus`,
    noColumn: "Cette population n'a aucune colonne pour grouper. Les résultats sont conservés par dixième de ménages.",
    columnGone: (name) => `Cette population n'a pas de colonne ${name} pour grouper : décochez-la.`,
    values: (shown, count) => `${shown}… (${count} valeurs)`,
    empty: "vide",
  },

  runs: {
    title: "Toutes les simulations",
    text: (most) => `Ouvrez une simulation, ou cochez-en jusqu'à ${most} pour les comparer plus bas : la première cochée sert de référence.`,
    compare: (run) => `Comparer ${run}`,
    notDeleted: "La simulation n'a pas été supprimée",
    noName: "Simulation sans nom",
    noPopulation: "Population non notée",
    purchases: "avec achats de voitures et de chauffages",
    noTax: "par rapport à l'absence de taxe carbone",
    onlyGroups: "groupes seulement",
    notFinished: "non terminée",
    gone: "résultats supprimés du serveur",
  },

  results: {
    title: "Résultats",
    notFinished: "Cette simulation ne s'est pas terminée : elle n'a pas de résultats.",
    gone: "Les résultats de cette simulation ne sont plus sur le serveur. Relancez-la pour les voir.",
    loading: "Chargement des simulations…",
    runGone: "Cette simulation n'est plus sur le serveur.",
    notRun: "Ce scénario n'a pas encore été simulé, ou il a changé depuis sa dernière simulation.",
    goToRun: "Aller à l'étape 3",
  },

  points: { current_law: "la loi actuelle", no_carbon_tax: "l'absence de taxe carbone" },
  under: { current_law: "avec la loi actuelle", no_carbon_tax: "sans taxe carbone" },
  sorted: {
    standard_of_living: {
      lowest: "niveau de vie le plus bas",
      highest: "niveau de vie le plus élevé",
      whoIsWho: (first, last) => `Le ${ordinal(first)} dixième a le niveau de vie le plus bas, le ${ordinal(last)} le plus élevé.`,
      fromTo: (first, last) => `du niveau de vie le plus bas (${first}) au plus élevé (${last})`,
      note: "Le niveau de vie est le revenu divisé par le nombre d'unités de consommation du ménage, ce qui permet de comparer les grands ménages et les petits.",
    },
    income: {
      lowest: "revenus les plus bas",
      highest: "revenus les plus élevés",
      whoIsWho: (first, last) => `Le ${ordinal(first)} dixième a les revenus les plus bas, le ${ordinal(last)} les plus élevés.`,
      fromTo: (first, last) => `des revenus les plus bas (${first}) aux plus élevés (${last})`,
      note: "Les ménages sont classés par revenu, quelle que soit leur taille : cette population ne donne pas leurs unités de consommation.",
    },
  },

  effects: {
    title: "Qui paie ?",
    notAvailable: (why) => `L'effet sur les ménages n'est pas disponible : ${why}.`,
    loading: "Chargement de l'effet sur les ménages…",
    by: "Par",
    tenthOfHouseholds: "Dixième de ménages",
    tenth: "Dixième",
    year: "Année affichée",
    tax: "Taxe payée par les ménages, hors TVA",
    taxOfFile: "Taxe payée par les ménages du fichier, hors TVA",
    budget: "Variation du budget de l'État, hors TVA",
    everyone: "Ensemble des ménages, en moyenne",
    oneTenth: (number, which) => `${ordinal(number)} dixième${which === null ? "" : ` (${which})`}`,

    whoPays: (year, answer, unsure) =>
      `En moyenne en ${year}, ${answer}.` +
      (unsure ? ` Mais il peut baisser ou augmenter ${inTenths(unsure)}, selon les hypothèses testées.` : ""),
    noneChanges: "le revenu ne change dans aucun dixième de ménages",
    allGain: (statePays) =>
      `le revenu augmente dans tous les dixièmes de ménages${statePays ? " : l'État paie, puisqu'il renonce à ce que rapporte la taxe actuelle, ou le rend" : ""}`,
    allLose: (stateGains) => `le revenu baisse dans tous les dixièmes de ménages${stateGains ? " : l'État reçoit cet argent" : ""}`,
    lose: (some) => `le revenu baisse ${inTenths(some)}`,
    gain: (some) => `le revenu augmente ${inTenths(some)}`,
    loseAndGain: (lose, gain) => `le revenu baisse ${inTenths(lose)} et augmente ${inTenths(gain)}`,

    noTaxStart: "Effets mesurés par rapport à l'absence de toute taxe carbone, et non à la loi actuelle : en France, les prix de l'énergie comprennent déjà une taxe carbone.",
    todayStart: (rate, fuels) =>
      `Effets mesurés par rapport à la loi actuelle, comptée pour chaque année simulée comme une taxe carbone de ${rate} par tonne sur ${fuels}, dont rien n'est rendu aux ménages.`,
    replaced: "Les politiques remplacent cette taxe.",
    replacedEverywhere: "Les politiques remplacent cette taxe, y compris sur les énergies qu'elles ne taxent pas.",
    onlyTax: (fuels) => `Les politiques ne taxent que ${fuels}.`,
    onlyTaxNow: (fuels, others) => `Les politiques ne taxent que ${fuels} : il n'y a plus de taxe sur ${others}.`,
    laterRises: "Les hausses ultérieures de l'accise sur les énergies de chauffage ne sont pas comptées.",

    uneven: "Les dix groupes ne réunissent pas chacun un dixième des ménages : cette population a peu de lignes, ou beaucoup de revenus identiques.",
    chart: (under, groups) => `Revenu avec cette politique moins revenu ${under}, en euros par ménage et par an, ${groups}`,
    byTenth: (fromTo) => `par dixième de ménages, ${fromTo}`,
    byGroup: (name) => `par groupe de ménages : ${name}`,
    perHousehold: (amount) => `${amount} par ménage et par an`,
    groupsNotShown: (why) => `Ces groupes ne peuvent pas être affichés : ${why}.`,
    loadingGroups: "Chargement des groupes…",

    whatRange: "La fourchette va du résultat le plus bas au plus élevé quand une seule hypothèse documentée change à la fois. Ce n'est pas un intervalle de confiance.",
    noRange: (why) => `Pas de fourchette : ${why}.`,
    loadingRange: "Chargement de la fourchette…",
    noGroupRange: "Il n'y a pas de fourchette par groupe : elle n'est calculée que par dixième.",
    averages: (households, byGroup) =>
      `Ce sont des moyennes sur ${households} ménages : elles masquent les gagnants et les perdants à l'intérieur d'un même ${byGroup ? "groupe" : "dixième"}.`,
    leftOut: "La TVA sur la taxe n'est pas comptée, ni la taxe payée par les entreprises et les administrations.",
    population: (name) => `Population : ${name}.`,
    estimates: (years, purchases) =>
      `${purchases ? "Les revenus, les distances parcourues et les besoins de chauffage" : "Les revenus et les consommations d'énergie"} sont des ` +
      `estimations pour ${years}, quelle que soit l'année simulée : la fourchette ne tient pas compte de ce qui a changé depuis.`,

    figures: (byGroup) => `Chiffres par ${byGroup ? "groupe" : "dixième"}`,
    households: "Ménages",
    income: (under) => `Revenu ${under}`,
    effect: "Effet",
    share: "Part du revenu",
    range: "Fourchette",
    whereRange: "D'où vient la fourchette",
    inYear: (year) => `En ${year}`,
    lowest: "Résultat le plus bas, et hypothèse qui le donne",
    highest: "Résultat le plus élevé, et hypothèse qui le donne",
    taxByInput: "Taxe payée par les ménages selon chaque hypothèse",
    listed: "Les sources figurent à l'étape 2, sous « Sources et vérifications ».",
  },

  equipment: {
    names: {
      electric_cars: "Voitures électriques, parmi les voitures des ménages",
      gas_homes: "Logements chauffés au gaz",
      oil_homes: "Logements chauffés au fioul ou au gaz en bouteille",
    },
    title: (year) => `Voitures et chauffages au 1er janvier ${year}`,
    notAvailable: (why) => `Les voitures et les chauffages ne sont pas disponibles : ${why}.`,
    loading: "Chargement des voitures et des chauffages…",
    share: "Part",
    today: "Loi actuelle",
    policy: "Cette politique",
    text: (rate) =>
      `La loi actuelle est une taxe carbone de ${rate} par tonne. Ce qui est acheté une année compte à partir du 1er janvier suivant. ` +
      "La fourchette est celle de la politique, quand une seule valeur documentée change à la fois.",
    everyYear: "Chaque année",
    year: "Année",
    byTenth: "Par dixième de ménages",
    leftOut: "Ce qui n'est pas pris en compte",
  },

  details: {
    title: "Téléchargements et détails de cette simulation",
    csv: "Chaque ménage et chaque année, pour un tableur.",
    parquet: "Le même tableau, pour Python ou R.",
    package: "Paquet de réplication",
    packageText:
      "Le même tableau, avec la fiche de la simulation : politiques, hypothèses et empreinte du fichier des ménages. " +
      "Ce fichier n'est pas dans le paquet.",
    packageGuide: "Comment refaire la simulation (en anglais)",
    failed: "Le téléchargement a échoué",
    noHouseholds: "Cette simulation n'a conservé que ses résultats par groupe. Pour exporter les ménages, relancez-la en conservant chaque ménage.",
    notAvailable: (why) => `Les détails ne sont pas disponibles : ${why}.`,
    rowsKept: "Lignes conservées",
    rows: (count, groups) => `${count}, ${groups ? "une par groupe de ménages et par année" : "une par ligne de la population et par année"}`,
    purchases: "Achats de voitures et de chauffages",
    simulated: "Simulés",
    notSimulated: "Non simulés",
    notRecorded: "Non noté",
    started: "Début",
    finished: "Fin",
    population: "Identifiant de la population",
    run: "Identifiant de la simulation",
    record: "Identifiant de sa fiche",
    version: "Version du calcul",
    columns: "Colonnes",
  },

  charts: {
    colours: "Signification des couleurs",
    image: "Image",
    figures: "Voir les chiffres",
    hide: "Masquer les chiffres",
    moreLines: (shown) => `Les ${shown} premières lignes. Le fichier CSV les contient toutes.`,
    noImage: "Ce navigateur n'a pas pu créer l'image",
  },
  views: {
    look: "Regarder",
    then: "puis par",
    colour: "Couleurs par",
    nothing: "rien d'autre",
    loading: "Chargement du graphique…",
    notShown: "Cette vue ne peut pas être affichée",
    year: "Année",
    tenth: (households) => `Dixième de ${households}`,
    run: "Simulation",
    others: "Autres valeurs",
    one: { household: "ménage", tax_household: "foyer fiscal" },

    looks: {
      effect: "Effet en euros",
      winners: "Gagnants et perdants",
      share: "Effet en part du revenu",
      spread: "Dispersion dans un groupe",
      distribution: "Répartition des montants",
      points: "Un point par ligne",
      budget: "Budget de l'État",
    },
    questions: {
      effect: (byYear) => (byYear ? "L'effet moyen change-t-il au fil des années ?" : "Qui gagne et qui perd, en moyenne ?"),
      winners: (byYear) => (byYear ? "Le nombre de perdants change-t-il au fil des années ?" : "Combien gagnent, combien perdent ?"),
      share: (byYear) => (byYear ? "L'effet pèse-t-il davantage sur les revenus au fil des années ?" : "L'effet est-il important par rapport au revenu ?"),
      spread: () => "Dans un même groupe, l'effet est-il le même pour tous ?",
      distribution: () => "Combien gagnent ou perdent chaque montant ?",
      points: (_, sorted) => `À ${{ standard_of_living: "niveau de vie", income: "revenu" }[sorted]} égal, l'effet est-il le même ?`,
      budget: () => "Que reçoit l'État, et que rend-il ?",
    },

    effect: (under, one) => `Revenu avec les politiques moins revenu ${under}, en euros par ${one} et par an.`,
    share: (under) => `Ce que chaque groupe gagne ou perd, en % de son revenu ${under}.`,
    winners: (under, households) => `Part des ${households} dont le revenu baisse, ne change pas ou augmente, par rapport à leur revenu ${under}.`,
    losers: (under, households) => `Part des ${households} dont le revenu baisse, par rapport à leur revenu ${under}. Le tableau des chiffres donne aussi ceux qui gagnent.`,
    spread: (households, one) =>
      `Variation du revenu, en euros par ${one} et par an. Le trait couvre 80 % des ${households} du groupe : 10 % sont au-dessous et 10 % au-dessus. ` +
      "Le rectangle couvre la moitié centrale, et le trait épais à l'intérieur est la médiane.",
    distribution: (households) => `Part des ${households}, selon ce qu'ils gagnent ou perdent en un an.`,
    points: (households, from) =>
      `Chaque point est une ligne de la population, et sa surface suit le nombre de ${households} qu'elle représente. Au-dessus de zéro, le revenu augmente ; de gauche à droite, ${from}.`,
    from: { standard_of_living: "le niveau de vie s'élève", income: "les revenus s'élèvent" },
    budget: (under, taxed, weighted) =>
      `Totaux de chaque année. La variation du budget est mesurée par rapport à la situation ${under} : au-dessus de zéro, l'État gagne.` +
      (taxed ? " Comme l'État y perçoit déjà un impôt, cette variation n'est pas la différence entre les deux autres barres." : "") +
      (weighted ? "" : " La population n'a pas de poids : ce sont les totaux de ses lignes, et non ceux d'un pays."),

    whom: (year, by, then) => {
      const groups = [by, then].filter(Boolean).join(", puis par ");
      const said = [year === null ? "" : `en ${year}`, groups && `par ${groups}`].filter(Boolean).join(", ");
      return said && `${said.charAt(0).toUpperCase()}${said.slice(1)}.`;
    },
    byTenth: (households, fromTo) => `dixième de ${households}, ${fromTo}`,
    merged: (values) => `Les ${values} valeurs les moins fréquentes sont réunies sous « Autres valeurs ».`,
    someOnly: (column, values) => `${column} : seuls ${values} sont représentés.`,
    sampled: (drawn, rows) => `${drawn} lignes sur ${rows}, prises à intervalles réguliers de la plus basse à la plus élevée.`,
    outside: (share) => `Les cas les plus extrêmes, ${share} de l'ensemble, sont hors du cadre.`,
    alone: "Cette population n'a qu'une ligne par groupe : elle ne permet pas de voir les écarts à l'intérieur d'un groupe.",

    households: (households) => `Nombre de ${households}`,
    ofAll: (households) => `Part des ${households}`,
    lose: "Le revenu baisse",
    same: "Le revenu ne change pas",
    gain: "Le revenu augmente",
    loses: "Perte",
    gains: "Gain",
    lowest: "Bas de la fourchette",
    highest: "Haut de la fourchette",
    below: (share) => `${share} sont au-dessous de`,
    half: "Médiane",
    sortedBy: { standard_of_living: "Niveau de vie, en € par an", income: "Revenu, en € par an" },
    amount: "Variation du revenu",
    noChange: "Aucun changement",
    losesMore: (amount) => `Perte de plus de ${amount}`,
    gainsMore: (amount) => `Gain de ${amount} ou plus`,
    losesUpTo: (amount) => `Perte de moins de ${amount}`,
    gainsUpTo: (amount) => `Gain de moins de ${amount}`,
    losesBetween: (low, high) => `Perte de ${low} à ${high}`,
    gainsBetween: (low, high) => `Gain de ${low} à ${high}`,
    received: (households) => `Payé par les ${households}`,
    givenBack: (households) => `Rendu aux ${households}`,
    change: "Variation du budget de l'État",
  },

  comparison: {
    title: "Effet sur le revenu des ménages",
    notPossible: (why) => `Ces simulations ne peuvent pas être comparées. ${why}.`,
    otherStart: (starts) =>
      `Ces simulations n'ont pas le même point de départ : leurs effets ne peuvent pas être comparés. ${starts}. Relancez-les avec le même.`,
    start: (run, point) => `${run} est mesurée par rapport à ${point}`,
    point: (point, rate) => `${point} (${rate} par tonne)`,
    noYear: "Ces simulations n'ont aucune année en commun.",
    year: "Année comparée",
    export: "Exporter en CSV",
    otherPopulations: "Ces simulations portent sur des populations différentes : leurs écarts ne viennent pas des seules politiques.",
    otherSorting:
      "Ces simulations ne classent pas les ménages de la même façon, par revenu ou par niveau de vie : comparez l'ensemble des ménages, pas les dixièmes un à un.",
    purchases: (runs) =>
      `Les ménages n'achètent des voitures et des chauffages que dans ${runs} : les écarts ne viennent pas des seules politiques.`,
    chart: (under, fromTo) =>
      `Revenu avec chaque politique moins revenu ${under}, en euros par ménage et par an, par dixième de ménages, ${fromTo}`,
    everyone: "Ensemble des ménages",
    minus: (run, reference) => `${run} moins ${reference}`,
    ranges:
      "Les fourchettes vont du résultat le plus bas au plus élevé quand une seule hypothèse documentée change à la fois. Ce ne sont " +
      "pas des intervalles de confiance. Pour un écart, la même hypothèse change dans les deux simulations.",
    noRange: (run, why) => `Pas de fourchette pour ${run} : ${why}.`,
  },

  help: {
    title: "Aide",
    welcome: {
      summary: "Une étude se fait en quatre étapes, dans le panneau de gauche. Vous pouvez revenir à chacune.",
      tips: [
        "Politique : les taxes carbone à simuler, et leurs taux",
        "Population : les ménages auxquels elles s'appliquent",
        "Simulation : les années, et la situation à laquelle on compare",
        "Résultats : qui paie, qui gagne, et la fourchette des chiffres",
      ],
      words: [],
    },
    policies: {
      summary: "Choisissez ce qu'il faut simuler. Seules les taxes carbone sont calculées aujourd'hui.",
      tips: [
        "Plusieurs taxes s'additionnent : l'écran le dit quand elles portent sur les mêmes énergies",
        "Les taxes que vous choisissez remplacent celle qui est en vigueur. Pour l'augmenter, choisissez une taxe au nouveau taux total, ou ajoutez une seconde taxe à une taxe de 44,6 €",
        "Il n'est pas nécessaire d'enregistrer pour simuler. Enregistrez pour retrouver les politiques, ou pour les partager",
      ],
      words: [
        { word: "Taux", meaning: "Ce qui est payé pour chaque tonne de CO2 que les énergies dégagent. En France, il est de 44,6 € depuis 2018." },
      ],
    },
    population: {
      summary: "Choisissez les ménages : une population construite à partir de statistiques publiques, ou votre propre tableau.",
      tips: [
        "« Sources et vérifications » montre d'où viennent les chiffres, ce qui a été supposé, et l'écart entre les totaux et les chiffres publiés",
        "Un tableau que vous envoyez est d'abord vérifié. S'il est refusé, l'écran dit pourquoi",
        "Vous pouvez supprimer les tableaux envoyés, pas les populations fournies",
      ],
      words: [
        { word: "Ligne", meaning: "Une ligne peut représenter de nombreux ménages semblables. Son poids (household_weight) dit combien." },
        { word: "Vérification", meaning: "Un total calculé sur la population, à côté du chiffre publié par une institution publique. Elle échoue quand l'écart dépasse la tolérance." },
      ],
    },
    run: {
      summary: "Chaque année est calculée deux fois : avec les politiques, et sans elles, dans la situation à laquelle on compare.",
      tips: [
        "Achats de voitures et de chauffages : les ménages remplacent les leurs au fil des années. Les valeurs utilisées et leurs sources figurent sous la case à cocher",
        "Résultats conservés sur le serveur : ne conservez que des groupes pour gagner de la place. Les effets sont les mêmes, mais les ménages ne peuvent plus être téléchargés",
      ],
      words: [],
    },
    results: {
      summary: "Au-dessus de zéro, le revenu des ménages augmente. Au-dessous, il baisse.",
      tips: [
        "Changez l'année au-dessus du graphique. Si la population en dit plus sur ses ménages, groupez-les aussi par logement ou par chauffage",
        "Chaque simulation est conservée : retrouvez-la dans la liste, et cochez-en plusieurs pour les comparer",
      ],
      words: [
        { word: "Dixième", meaning: "Les ménages sont classés selon leur revenu, divisé par leurs unités de consommation quand la population les donne, puis répartis en dix groupes. Ces groupes ont la même taille, sauf si de nombreux ménages ont le même revenu." },
        { word: "Fourchette", meaning: "De combien un chiffre varie quand une hypothèse documentée change. Ce n'est pas un intervalle de confiance. Sous le graphique, un tableau nomme l'hypothèse qui donne chaque extrémité." },
      ],
    },
    onePopulation: {
      summary: "Les lignes, les chiffres de chaque colonne, un résumé, et comment la population a été construite.",
      tips: [
        "Tableau : cliquez sur le titre d'une colonne pour trier, écrivez dans une case de filtre pour ne garder que certaines lignes",
        "Colonnes : choisissez une colonne à gauche pour voir la répartition de ses valeurs, et une seconde sous « Croiser avec » pour voir les deux ensemble",
        "Résumé : les colonnes qui ont plus de 10 % de cases vides sont en orange, plus de 50 % en rouge",
      ],
      words: [
        { word: "Centile", meaning: "10 % des ménages sont au-dessous du 10e centile (p10), la moitié au-dessous de la médiane." },
      ],
    },
  },
};
