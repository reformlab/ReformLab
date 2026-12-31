# EUROMOD (JRC) as a reference design for a microsimulation tool — state as of 2026

Research date: 31 December 2026. Anything published after mid-2026 may have changed since; version numbers and coverage move with each annual release.

**How to read these notes.** Three levels of evidence are used and marked on each line:

- **[opened]** — I downloaded and read the document itself (full text or the passage quoted).
- **[abstract]** — I opened only the abstract page on IDEAS/RePEc, not the full paper. Findings are the authors' own summary; no number beyond the abstract was checked.
- **[search summary — not verified]** — the fact comes from a web-search result summary of a page I could not open. Treat as a lead to check, not as a fact.

**Major access limit.** On 31 December 2026 every JRC host answered with a redirect to a "temporary unavailability of services" page, and the Wayback Machine refused connections from this environment (details in the last section). So the EUROMOD website, the country reports, the baseline report PDF, the "What's new" notes, the consumption-tax FAQ and all JRC full-text PDFs were **not read**. The core facts below come from mirrors (University of Essex CeMPA, IDEAS/RePEc, the EUROMOD connector documentation on GitHub Pages, PyPI, the International Journal of Microsimulation, the journal e-pública).

---

## 1. Core: what is simulated, for which countries and years, on which data, with which software

### Takeaway
EUROMOD is a static tax-benefit calculator for the 27 EU Member States, run on EU-SILC-based microdata, maintained by the JRC (Seville) since 2021 with Eurostat and national teams. The software is open source (EUPL-1.2), Windows-only for the interface, with connectors for Stata, Python and R; the latest public model seen in documents is J2.0+, with systems up to 2025.

### Cited Findings

**Definition and scope**
- EUROMOD is "a static microsimulation model" that "applies user-defined tax and benefit policy rules to harmonised microdata on individuals and households, calculates the effects of these rules on household income", for "the population of each country and for the EU as a whole", covering household incomes and work incentives. [opened, documentation dated 23 Oct 2026] — [Euromod Connector 0.5.0 documentation](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/)
- It computes "personal income taxes, property taxes, social insurance contributions and means-tested and non-means-tested benefits (family benefits, housing benefits, unemployment benefits, social assistance benefits, etc.)" and outputs disposable income per individual with simulated taxes and benefits. [opened; article by five JRC authors, publication year not read on the page — it cites 2024 works, so 2024 or later] — [Dreoni, Leventi, Papini, Picos, Serruys, "Exploring EUROMOD: research, policy and teaching", e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Design principle since the start: instruments simulated in all countries are income taxes (national and local), social contributions (employee, self-employed, employer), family benefits, housing benefits, social assistance and other income-related benefits. Instruments not simulated "are taken directly from the data": most contributory benefits and pensions (no contribution history in cross-sectional data) and disability benefits (no data on severity). [opened; 2013 — older than 2020, possibly outdated] — [Sutherland and Figari 2013, IJM 6(1) 4–26](https://microsimulation.pub/articles/00075)

**Countries and policy years**
- Fully harmonised for "all 27 EU countries", with aggregate analysis at EU level. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- The connector documentation uses the model folder `EUROMOD_RELEASES_J2.0+` and runs a system named `AT_2025`; it has helpers for euro-area membership (19 members up to 2022, 20 with Croatia from 2023). [opened, Oct 2026] — [Connector user guide](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/notebooks/userguide.html), [Tools for the EU model](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/eu_euromod/index.html)
- The country-reports page lists "Latest reports - model J2.0+ (2022-2025 systems)". [search summary — not verified] — [EUROMOD country reports page](https://euromod-web.jrc.ec.europa.eu/resources/country-reports)
- Earlier public versions named in papers: I5.0+ (baseline report 2023), I6.0+ (baseline report 2024). [abstract] — [JRC WP 2023-05](https://ideas.repec.org/p/ipt/taxref/202305.html), [JRC WP 2024-03](https://ideas.repec.org/p/ipt/taxref/202403.html)

**Input data**
- Input data are prepared from EU-SILC and hold income components per person (employment, self-employment, private pensions, capital) and socio-demographic characteristics. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- A 2025 paper run on software version I6.2 uses "either the 2020 or the 2021 EU-SILC" depending on the country. [opened; January 2025] — [EUROMOD Working Paper EM 01/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM1-25.pdf)
- Access to the SILC-based microdata is restricted by Eurostat to holders of a valid research project proposal; the model comes with synthetic "training data" for all countries, usable without that permission. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Uprating: baseline simulations run on data of the same income reference period; otherwise "updating factors for each income source (i.e. Consumer Price Index, average earnings increase, legal variations in benefit amounts, or other specific indexes)" bring incomes to the policy year. [opened; 2013 — possibly outdated] — [Sutherland and Figari 2013](https://microsimulation.pub/articles/00075)
- The J2.0+ release notes mention updated uprating factors, including employment income uprated with Eurostat hourly wages by sector of activity. [search summary — not verified] — [EM_Whatsnew_J2.0+ (Feb 2026)](https://euromod-web.jrc.ec.europa.eu/sites/default/files/2026-02/EM_Whatsnew_J2.0%2B.pdf)

**Software and licence**
- The software includes "the user interface, its underlying calculator and some plugins"; it "runs only on Windows systems"; source code is open source under EUPL-1.2 on GitHub; the installer is under a separate end-user licence agreement; the software "does not include any tax-benefit model" (the model is a separate download). [opened; page copyright 2026] — [CeMPA, Download the EUROMOD software](https://www.microsimulation.ac.uk/euromod/access/)
- The software is "programmed mostly in C#". [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Since EUROMOD I3.0+ the coded policy rules are distributed under CC BY 4.0. [search summary — not verified] — [EUROMOD download page](https://euromod-web.jrc.ec.europa.eu/download-euromod)
- Python connector: package `euromod` on PyPI, latest version 0.5.1, Python 3.8 or later, licence text EUPL v1.2. It needs two things the user must obtain separately: the model (coded rules) and input microdata following EUROMOD naming conventions. [opened, PyPI metadata read 31 Dec 2026] — [PyPI euromod](https://pypi.org/project/euromod/)
- What the connector does: load a model, navigate countries / systems / policies / functions / parameters, run a system on a pandas DataFrame, switch policies, overwrite constants, weave in add-ons, switch extensions, request specific output variables, loop across countries. Caveats stated: changes are session-only; "the connector does not validate model edits"; numeric input only; data must contain `idhh` and `idperson`. [opened, Oct 2026] — [Connector user guide](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/notebooks/userguide.html)
- Connectors: Stata supported, with MATLAB, Python, R and Julia announced at the time of writing of the e-pública article. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching). The EUROMOD site describes connectors for Stata, Python and R. [search summary — not verified] — [Extended functionalities](https://euromod-web.jrc.ec.europa.eu/overview/extended-functionalities)

**Governance**
- "Having been originally maintained, developed and managed by the Institute for Social and Economic Research (ISER), since 2021 EUROMOD is maintained, developed and managed by the Joint Research Centre (JRC) of the European Commission, in collaboration with Eurostat and national teams from the EU countries." (standard acknowledgement) [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- "Since 2019, the EUROMOD software is co-developed by the University of Essex and the European Commission." [opened] — [CeMPA, Concept](https://www.microsimulation.ac.uk/euromod/concept/)
- The same software powers "over 40 national models across 5 continents" (families EUROMOD, SOUTHMOD, LATINMOD; UKMOD). [opened; page copyright 2026, the figure itself is undated] — [CeMPA, EUROMOD](https://www.microsimulation.ac.uk/euromod/)

### Inferences
- The split into three separately licensed parts (engine EUPL, rules CC BY, microdata restricted by Eurostat) is what lets EUROMOD be "open" while the real data are not. Synthetic training data fill the gap for teaching and testing.
- Cross-country comparability comes from conventions (common variable names such as `dwt`, `yse`, income lists such as `ils_dispy`, system names such as `PT_2022`), not from the engine: the connector's EU-specific tools state they only work on a model that follows these conventions.

### Gaps
- Exact list of policy years in J2.0+, release date, and the EU-SILC wave behind each country's current input data: the JRC pages could not be opened.
- The EUROMOD language (functions, policy spine) and modelling conventions document were not read; only the connector's view of "policies, functions, parameters" was seen.
- Whether the interface is still Windows-only in J2.0+ rests on the CeMPA page; not confirmed on the JRC site.

---

## 2. Extensions and add-ons: what each does, what data it needs, status

### Takeaway
Around the income calculator, EUROMOD has (a) built-in add-ons for work incentives, labour market transitions and tax compliance, (b) reporting tools, (c) a consumption-tax extension built on HBS expenditures imputed into EU-SILC, on top of which sits Green EUROMOD (emissions from EXIOBASE), and (d) links to separate JRC models for labour supply and macro feedback. The consumption and green layers are static by default: no demand system, and the papers say so.

### Cited Findings

**Add-ons listed by the JRC team**
- "An Add-On is a versatile tool which allows for the modification of the default sequence of tax-benefit calculations." Four are named: (1) effective marginal tax rates, (2) net replacement rates, (3) "now-casting by accounting for labour market adjustments", (4) "adjustments for tax compliance". [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Applications named: Statistics Presenter ("a standardized set of distributional and aggregate statistics"), In-depth Analysis tool (customisable), Policy Effects Tool (PET, separates the effect of policy changes from changes in the underlying data), Hypothetical Household Tool (HHoT). [opened] — same source

**Labour Market Adjustment (LMA) add-on**
- The baseline report describes "the way EUROMOD can be used to simulate economic shocks leading to labour market transition through the LMA (Labour Market Adjustment) add-on", illustrated with the COVID-19 shock and the cushioning effect of Member States' measures. [abstract; 2023] — [EUROMOD baseline report, JRC WP 2023-05](https://ideas.repec.org/p/ipt/taxref/202305.html)
- It lets users change the labour market status of individual observations, to update the structure or build hypothetical scenarios; documentation dated 2021 and 2023. [search summary — not verified] — [LMA Add-On Documentation](https://euromod-web.jrc.ec.europa.eu/sites/default/files/2021-02/LMA%20Add-On%20Documentation.pdf)

**Hypothetical Household Tool (HHoT)**
- Users "create their own hypothetical data"; results from microsimulation and hypothetical households sit "in a single modelling framework"; used for comparative indicators across countries and years. [abstract; 2019 — possibly outdated] — [Hufkens et al., JRC WP 2019-05](https://ideas.repec.org/p/ipt/taxref/201905.html)
- HHoT writes datasets in the standard input format; it can create families identical except for an income range set by the user. Such data "does not offer a realistic representation of the income distribution" but shows effects on specific families. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)

**Statistics Presenter and standard indicators**
- The Python connector exposes a `Statistics` class that calculates statistics from simulation output using a template XML file, for a baseline and optional reforms, by pages and tables; a custom mode takes aggregate and distributional statistics. Required variables include `idperson`, `idhh`, `dwt` (weight) and `dag` (age). [opened, Oct 2026] — [euromod.statistics API](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/autoapi/euromod/statistics/index.html)
- Indicators cover aggregates of all taxes and benefits (revenue and spending) and distributional effects (inequality, progressivity, redistribution, poverty), for the whole population or groups, "without the need to use any specialised statistical software". [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)

**Indirect Tax Tool (ITT), old plugin**
- The ITT "imputes expenditures into the EUROMOD output, and calculates VAT and excises". Inputs: a prediction file from the estimation (which goods bear VAT and excises, uprating index), a file of VAT rates, specific and ad valorem excises and consumer prices, and a household file with disposable income. 15 non-durable commodity groups plus one group of durables. The interface labels the HBS year used "for the estimation of the Engel curves" as "Demand system". [opened; manual undated, contract reference 2015, requires EUROMOD 1.13.4 or later — older than 2020, outdated] — [ITT manual, ISER](https://www.iser.essex.ac.uk/wp-content/uploads/files/projects/Euromod/ITT_manual.pdf)
- Reforms allowed: change VAT rates and which goods get which rate, change excises, import new disposable incomes from a direct-tax reform. Reform results are given under two fixed assumptions only: constant quantities, and constant shares of income per commodity group. [opened; same manual, outdated] — same source
- Output tables: totals of income, expenditure and indirect taxes; means and incidence by income decile and by expenditure decile (equivalised, modified OECD scale, equal numbers of households per decile); indirect taxes by expenditure category; welfare tab with compensating and equivalent variation, split into income and price effects. [opened; outdated] — same source
- A later version (v3) replaced parametric Engel-curve imputation by Mahalanobis distance matching. [search summary — not verified] — [JRC presentation, Maier and Ricci, 2020](https://euromod-web.jrc.ec.europa.eu/sites/default/files/2020-11/1.The%20new%20indirect%20tax%20tool%20%28ITT%29_Sofia%20Maier%20and%20Mattia%20Ricci.pdf)
- No "ITT version 4" was found under that name. [search summary — not verified]

**Consumption-tax extension (current form)**
- "EUROMOD has recently been extended to simulate consumption taxes (CT) across all 27 EU countries." Consumption comes from HBS (donor) imputed into EU-SILC (recipient) by predictive mean matching: a multi-stage procedure with probit and linear regressions, then a distance hot-deck for the final match. Validated in distributional terms, against macro aggregates, and against an administratively matched dataset for Czechia 2019–2021. [abstract; 2025] — [Dreoni, Serruys, Manso, Tudó, Amores, JRC WP 2025-02](https://ideas.repec.org/p/ipt/taxref/202502.html)
- In March 2025 the authors wrote: "The recent extensions to cover consumption taxes and GHG emissions are not yet public, but shall be in the future." [opened; 2025] — [EM 03/25, footnote 6](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf); contradicted by a JRC FAQ of February 2025 said to state that the consumption-tax functionality is available from model J0.1+ beta, for 27 countries and seven system years (2010 and 2019–2024), with about 200 commodity categories, VAT on all goods and services and excises on fuel, alcohol and tobacco [search summary — not verified] — [FAQ Simulating consumption taxes in EUROMOD, Feb 2025](https://euromod-web.jrc.ec.europa.eu/sites/default/files/2025-02/FAQ_Simulating_consumption_taxes_EUROMOD_Feb2025.pdf). A possible reading is that consumption taxes became public while the GHG layer did not; I could not check.
- Reform scenarios use add-ons, one of which (`CT_XCES`) assumes constant shares of expenditure over total consumption. [search summary — not verified] — same FAQ
- Development history: JRC, KU Leuven, University of Essex and Praxis over 2014–2021, then refined and integrated by the JRC over 2022–2024. [search summary — not verified] — same FAQ

**Green EUROMOD (environmental extension)**
- Introduced as "the environmental extension" for "evaluating the distributional, environmental, and fiscal impacts of green policy reforms across the 27 EU Member States". It captures direct GHG emissions (household fuel combustion for heating and private transport) and indirect emissions along value chains, split into domestic production, imports from other Member States and imports from the rest of the world. Two applications: household carbon footprints across the income and emissions distributions, and how far emissions are already implicitly priced by VAT and excises. [abstract; 2026] — [Maier, De Poli, Klenert, Amores, Dreoni, JRC WP 2026-04](https://ideas.repec.org/p/ipt/taxref/202604.html)
- Method, two steps: statistical matching of EU-SILC and HBS, then imputation of GHG emissions per euro spent from EXIOBASE (a multi-regional environmentally extended input-output database) "at a highly disaggregated product level". Data vintage in that paper: EXIOBASE 2019 (v3.8), HBS 2015 (2010 for some countries), EU-SILC 2015, tax-benefit rules of 2019, model I5.180, software 3.7.5. [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- Extended beyond GHG to nine environmental pressures (nitrogen, particulate matter, water and energy footprints among them), by stage of the value chain, consumption group and region. [abstract; 2025] — [Dreoni, Klenert, Amores, JRC WP 2025-06](https://ideas.repec.org/p/ipt/taxref/202506.html)

**Behavioural consumption response**
- EU-wide carbon tax paper: "our micro-simulations do not account for behavioral responses, meaning potential changes in consumption demand or general equilibrium effects... are not considered. Consequently, our results should be interpreted as 'overnight' effects." The authors name applying price elasticities (or tax elasticities) as future work, and say the static budget and redistribution estimates "could be interpreted as upper bounds". Welfare is measured by compensating variation: the income needed to keep the same bundle at the new prices. [opened; 2025] — [EM 03/25, sections 3.3 and 5](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- The Belgian case study does account "for consumer responses under a partial equilibrium microsimulation framework", with budgetary and environmental effects. [abstract; 2025 — the method of the response (elasticities or demand system) was not read] — [Bursens, De Poli, Maier, Verbist, JRC WP 2025-01](https://ideas.repec.org/p/ipt/taxref/202501.html)

**Labour supply: EUROLAB**
- EUROLAB is "a labour supply-demand microsimulation model that relies on EUROMOD", built on "a multidimensional discrete choice model of labour supply" with involuntary unemployment. It estimates changes in hours and participation after a reform ("second-order" effects) and lets labour demand adjust to equilibrium. Covers 27 countries under one specification. [abstract; 2021] — [Narazani, Colombino, Palma Fernandez, JRC WP 2021-15](https://ideas.repec.org/p/ipt/taxref/202115.html)
- It can also take exogenous sectoral demand shocks (illustrated with an Italian wage subsidy during COVID). [abstract; 2021] — [Narazani and Colombino, JRC WP 2021-09](https://ideas.repec.org/p/ipt/taxref/202109.html)

**Macro feedback and links to other models**
- EUROMOD "can be linked to, or used alongside, other types of model (behavioural, macro-economic or environmental) as a tax-benefit policy calculator or to provide a distributional perspective." [opened] — [CeMPA, Concept](https://www.microsimulation.ac.uk/euromod/concept/)
- Named links: labour supply (EUROLAB), macroeconomic variables through DSGE models "like Quest" (Barrios et al. 2019), pensions and demography through the JRC overlapping-generations model EDGE-M3. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- EDGE-M3 takes its income tax and social contribution rate functions from estimates on EUROMOD output. [abstract; 2020] — [d'Andria et al., JRC WP 2020-03](https://ideas.repec.org/p/ipt/taxref/202003.html)
- "Dynamic scoring in real time": EUROMOD combined with VAR estimates of macro responses; finding that second-round revenue effects are "small relative to the first-round microsimulation results". [abstract; 2022] — [Barrios, Reut, Riscado, van der Wielen, JRC WP 2022-14](https://ideas.repec.org/p/ipt/taxref/202214.html)
- New in the 2026 connector: a `calibrate` module that fits a compact tax function (Heathcote, Storesletten and Violante 2017: average net tax rate T(y) = 1 − (1 − λ) y^(−τ), level λ and progressivity τ) on a EUROMOD simulation, for a baseline or a reform, so that "macroeconomic models" can use it; it reports standard errors and R². Sample: households whose head is 25 to 60, no self-employment income. [opened, Oct 2026] — [Calibrating a tax-benefit function](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/eu_euromod/calibrate.html)
- A companion package `euromod-linking` "transforms EUROMOD's input microdata and run parameters so a survey population matches projections coming from an external model, then runs matched baseline and counterfactual simulations". [opened, Oct 2026 — only this one-sentence description; the package's own pages returned 404 at the address I tried] — [Connector documentation home](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/)
- The carbon tax paper thanks a colleague "for providing information from JRC-GEM-E3 on scenarios for the new 2040 targets": a soft link by exchange of scenario values, not a coupled model. [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)

**Nowcasting**
- Listed as an add-on function: "now-casting by accounting for labour market adjustments". [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Example of use: an ex ante assessment of 2023 energy price caps "combines macroforecasting techniques with microsimulation methods". [abstract; 2023] — [Amores et al., JRC WP 2023-11](https://ideas.repec.org/p/ipt/taxref/202311.html)

**Take-up and tax evasion**
- Baseline results "do not comprehensively take into account non take-up of benefits or tax evasion": legal rules are assumed universally respected, which "can result in the over-estimation of taxes and benefits". For countries with high non-take-up (Belgium, France, Greece, Ireland, Romania, UK named) "a simple correction" applies take-up proportions from external caseload statistics, by random selection among those entitled, per benefit at household level. For countries with widespread evasion (Bulgaria, Greece, Italy named) income is split into a reported and an evaded part. [opened; 2013 — possibly outdated, country list may have changed] — [Sutherland and Figari 2013](https://microsimulation.pub/articles/00075)
- "Adjustments for tax compliance" is still listed as an add-on by the JRC team. [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Research on evasion: "true world" versus "perfect world" simulations for Denmark and Estonia, using linked survey and administrative data. [abstract; 2017 — possibly outdated] — [Barrios et al., JRC WP 2017-05](https://ideas.repec.org/p/ipt/taxref/201705.html)

**Wealth taxes**
- EWIGE 2 converts the Eurosystem Household Finance and Consumption Survey (HFCS, second wave) into a EUROMOD database for 17 EU countries, to simulate existing and hypothetical wealth taxes. HFCS holds gross incomes only, hence the need for EUROMOD. [abstract; 2019 — possibly outdated] — [Boone, Derboven, Kuypers, Figari, Verbist, JRC WP 2019-07](https://ideas.repec.org/p/ipt/taxref/201907.html)
- A 2024 paper uses "detailed data on individual consumption, income and wealth" for the cost-of-living crisis. [abstract; 2024 — whether it runs on EUROMOD-HFCS was not read] — [Chafwehé, Ricci, Stoehlker, JRC WP 2024-01](https://ideas.repec.org/p/ipt/taxref/202401.html)

### Inferences
- The layering is a design choice worth noting: income calculator, then expenditures by statistical matching, then emission intensities per euro. Each layer is documented and validated in its own paper before the applied papers use it.
- EUROMOD has no native demand system. The old ITT offered two fixed bounds (constant quantities, constant shares); the current extension seems to keep the constant-share option; behavioural response appears study by study (Belgium 2025), not as a standard feature.
- Macro feedback is handled outside the model, in three ways: feeding EUROMOD outputs into another model (EDGE-M3, QUEST, the HSV tax function), aligning EUROMOD inputs to another model's projections (`euromod-linking`), or adding an econometric second round (VAR).

### Gaps
- Reweighting: no document opened describes a reweighting tool or method in EUROMOD. I found no reliable source on it.
- Uncertainty and confidence intervals: no document opened mentions confidence intervals in the Statistics Presenter or the baseline report. The only standard errors seen are those of the HSV tax-function fit. I do not have a verified source saying whether EUROMOD reports sampling uncertainty.
- ETS2 and Social Climate Fund: no JRC paper found that simulates ETS2 itself with EUROMOD; the carbon tax papers are hypothetical consumption-based taxes that mention ETS2 as context. ETS2 timing and design may have changed since my sources.
- RHOMOLO link: nothing found.
- Current public status of Green EUROMOD (public, or JRC-internal) in late 2026: not verified.
- Full ITT technical report (Akoğuz et al., 2020) and the consumption-tax FAQ and running guide (2024–2025): not opened.

---

## 3. Validation and trust: country reports, baseline report, release cycle, community

### Takeaway
Trust rests on a yearly routine: each country's rules are coded by a national team under common conventions, documented in a public Country Report that compares simulated aggregates with official statistics and explains the gaps, and summarised in an annual baseline report. I could read only abstracts and one old description of this routine; the reports themselves were unreachable.

### Cited Findings
- Validation principle: baseline systems "have been validated and tested at micro level (i.e. case-by-case validation) and macro level"; the EUROMODupdate project "aims at updating policy systems annually and data on an annual or biannual basis"; by 2013 "more than 250 policy-data-country combinations" had been validated. [opened; 2013 — possibly outdated] — [Sutherland and Figari 2013](https://microsimulation.pub/articles/00075)
- Country Reports "document the way in which each country's tax-benefit system is modelled". The modelling conventions require the macrovalidation discussion to explain, where possible, the main reasons why external and EUROMOD estimates diverge. An older Irish report (model I4.0, systems 2018–2021) has a validation chapter with poverty rates, a minimum wage check and a summary of "health warnings", plus an uprating section and an annex of uprating factors. [search summary — not verified; structure of J2.0+ reports not seen] — [Country reports page](https://euromod-web.jrc.ec.europa.eu/resources/country-reports), [Modelling conventions](https://euromod-web.jrc.ec.europa.eu/resources/modelling-conventions), [Y12 CR IE](https://euromod-web.jrc.ec.europa.eu/sites/default/files/2022-01/Y12_CR_IE_Final.pdf)
- Baseline report, 2024 edition (model I6.0+): inequality and at-risk-of-poverty indicators and how the tax-benefit system affects them; decomposition of redistribution by progressivity and size of each component; work incentive indicators (effective marginal tax rates, net replacement rates when moving into unemployment). [abstract; 2024] — [JRC WP 2024-03](https://ideas.repec.org/p/ipt/taxref/202403.html)
- Baseline report, 2023 edition (model I5.0+): same core, plus the LMA illustration on COVID-19 and the evolution of the income distribution over the post-financial-crisis decade. [abstract; 2023] — [JRC WP 2023-05](https://ideas.repec.org/p/ipt/taxref/202305.html)
- Baseline reports appear in the JRC working paper series as 2022-01, 2023-05 and 2024-03. No 2025 or 2026 baseline report appears in the series list I read on 31 Dec 2026, but that list looked incomplete (it stopped at 2026-09 and skipped 2026-06, while a search result mentions a paper 11/2026), so absence there proves little. [opened: series listing] — [JRC Working Papers on Taxation & Structural Reforms, IDEAS](https://ideas.repec.org/s/ipt/taxref.html)
- The JRC team calls it "the annual EUROMOD baseline report". [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- Institutional use: the Commission "routinely uses EUROMOD" for the European Semester; "during the last cycle, semester country reports included EUROMOD-based analysis for 10 Member States" (citing European Commission 2023). [opened; the cycle referred to is 2023] — same source
- Comparability with official statistics is a stated selling point: "by using SILC-based incomes, our results can be directly compared to the EU's official figures on income inequality and poverty published by Eurostat". [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- Training material (slides, exercises) is freely available under a Creative Commons licence; teaching uses training data, HHoT and an online simulator ("EUROMOD Online"). [opened] — [Dreoni et al., e-pública](https://e-publica.unizar.es/en/articulo/exploring-euromod-research-policy-and-teaching)
- A EUROMOD annual workshop exists (the "2023 EUROMOD Annual Workshop in Seville" is thanked). [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- Two paper series carry the work: the EUROMOD Working Paper Series, hosted by CeMPA at Essex, and the JRC Working Papers on Taxation and Structural Reforms. Papers carry a standard acknowledgement naming model and software version and the EU-SILC wave used. [opened] — [EM 01/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM1-25.pdf), [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)

### Inferences
- Practices that seem to carry the trust, from what was read: (1) a public document per country and per year that shows the gap to official figures and explains it; (2) a fixed citation line with model version, software version and data wave in every paper, so results are traceable; (3) stating "intended effects" (full take-up, full compliance) as the default and treating corrections as explicit switches; (4) an annual descriptive report that anyone can reproduce with the public model.
- The baseline report may have moved out of the working paper series after 2024, or stopped: I cannot tell which.

### Gaps
- Content of a current Country Report (sections, macro-validation tables, list of known limitations): not read. This is the largest gap of these notes and should be closed when the JRC site is back, with one J2.0+ report (for France: the FR report on the country reports page).
- Release calendar (month of the yearly public release), list and role of national teams, number of registered users or downloads, dates and format of training courses: no figure found in any document I opened. I do not have a verified source for user numbers.

---

## 4. Research use 2022–2026: questions answered with EUROMOD

### Takeaway
In 2022–2026 JRC and partners used EUROMOD mostly for four families of questions: who lost from the inflation and energy shock and how well government measures compensated; who would pay a carbon price and how to make it less regressive; how well minimum income, minimum wages and benefits protect against poverty; and how much the tax-benefit system stabilises incomes. The green papers all rest on the SILC–HBS match.

### Cited Findings
Papers I actually opened (full text):
- Maier, De Poli, Amores, 2025 (EM 03/25; also JRC WP 2024-09). An EU-wide flat tax of EUR 80 per tCO2e on household consumption footprints is regressive, because carbon-intensive necessities (food, heating) weigh more in low incomes; revenue averages about 1.74% of GDP (0.7% to about 3% by country); a revenue-neutral EU-wide lump sum would be EUR 480 per person per year; allowances or product-differentiated rates partly reverse the regressivity. Static, "overnight" effects. — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- Turrini et al., 2025 (EM 01/25), prepared for the Economic Policy Committee. PIT tax expenditures covered are about 16% of PIT revenue in the EU27 (about 1.2% of GDP); reduced VAT rates about 16% of VAT paid by households (about 1.1% of GDP). — [EM 01/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM1-25.pdf)

Papers of which I opened the abstract only (figures are the authors', approximate, to be verified in the full text):
- Amores et al., 2023, "Inflation, Fiscal Policy and Inequality" (with ECB and national central bank authors). EU-SILC plus HBS; 2022 inflation hit lower-income households harder; fiscal measures offset about a third of the welfare loss and closed about 60% of the inequality gap; most measures were poorly targeted. — [JRC WP 2023-10](https://ideas.repec.org/p/ipt/taxref/202310.html)
- Amores, Christl, De Agostini, De Poli, Maier, 2023, "Limiting prices or transferring money?". Energy price caps of 2023 in Germany, the Netherlands and Austria: caps only partly absorb the distributional shock but offset the rise in energy poverty; targeted lump sums are cheaper per unit of inequality reduction. — [JRC WP 2023-11](https://ideas.repec.org/p/ipt/taxref/202311.html)
- Amores, Maier, Ricci, 2022, "Taxing Households Energy Consumption in the EU". Countries with the highest energy taxes are often not those where the burden on income is highest; level, regressivity and incidence must be read together. — [JRC WP 2022-06](https://ideas.repec.org/p/ipt/taxref/202206.html)
- Maier and Ricci, 2022, "The Redistributive Impact of Consumption Taxation in the EU". Over 2010–2019 consumption taxes became more unequalising in most countries; taxation of housing-related energy drove the largest inequality effect. — [JRC WP 2022-10](https://ideas.repec.org/p/ipt/taxref/202210.html)
- Dreoni and Maier, 2024, "Who is 'energy poor' in the EU?". Four indicators on matched HBS–SILC data barely overlap: 0.3% of the EU population is energy poor on all four, about 40% on at least one. — [JRC WP 2024-05](https://ideas.repec.org/p/ipt/taxref/202405.html)
- Chafwehé, Ricci, Stoehlker, 2024, "The Impact of the Cost-of-Living Crisis on European Households". Effects through revaluation of nominal wealth and income are an order of magnitude larger than those from consumption patterns. — [JRC WP 2024-01](https://ideas.repec.org/p/ipt/taxref/202401.html)
- Leventi, Mazzon, Orlandi, 2024, "Indexing wages to inflation in the EU". In almost half of the countries, fiscal drag and benefit erosion raise enough revenue to finance indexing benefits and pensions that year. — [JRC WP 2024-08](https://ideas.repec.org/p/ipt/taxref/202408.html)
- Bursens, De Poli, Maier, Verbist, 2025, Belgium. Carbon tax on transport and energy with consumer responses, comparing progressive designs on income effects and emissions reductions. — [JRC WP 2025-01](https://ideas.repec.org/p/ipt/taxref/202501.html)
- Bornukova, Leventi, Mazzon, Papini, Picos, 2025, "Minimum Income Schemes indexation in EU-27". Over 2021–2024, countries with automatic indexation had better poverty outcomes. — [JRC WP 2025-03](https://ideas.repec.org/p/ipt/taxref/202503.html)
- Dreoni, Klenert, Amores, 2025. Nine environmental pressures all rise with income, at rates that depend on the consumption category and pressure. — [JRC WP 2025-06](https://ideas.repec.org/p/ipt/taxref/202506.html)
- Maier, De Poli, Klenert, Amores, Dreoni, 2026, "Green EUROMOD". Model description; footprints across the distribution; implicit carbon pricing by existing VAT and excises. — [JRC WP 2026-04](https://ideas.repec.org/p/ipt/taxref/202604.html)
- Maier, Riera Mallol, Bornukova, 2026. Low-income-high-cost indicator for energy and housing deprivation across the EU27. — [JRC WP 2026-01](https://ideas.repec.org/p/ipt/taxref/202601.html)
- Ricci and Lanterna, 2026, "Taxing Fairly or Failing Badly?". Reduced VAT rates redistribute little overall: gains between income groups are largely offset by arbitrary redistribution within groups. — [JRC WP 2026-02](https://ideas.repec.org/p/ipt/taxref/202602.html)
- Bornukova et al., 2026, "Reducing AROPE in the EU" (for the Commission's Anti-Poverty Strategy). Minimum income reform, minimum wage rises and employment growth together would lift 18.5 million people out of poverty or exclusion by 2030; the joint effect is about a quarter smaller than the sum of the three. — [JRC WP 2026-03](https://ideas.repec.org/p/ipt/taxref/202603.html)
- Bornukova and Riera Mallol, 2026, stress test of welfare systems. Tax-benefit systems absorb about 44% of a market-income loss from unemployment in the EU (17% in Bulgaria to 61% in Belgium). — [JRC WP 2026-07](https://ideas.repec.org/p/ipt/taxref/202607.html)

Other titles in the same series, seen in the listing only, not opened: "The Impact of Minimum Wages on Income Inequality in the EU" (2023-04); "Investing in Children" (2024-02); "Pricing GHG emissions in agriculture" (2024-10); "What makes carbon pricing policies acceptable to the public? A systematic review" (2026-09). — [Series listing](https://ideas.repec.org/s/ipt/taxref.html)

### Inferences
- The standard EUROMOD answer to a price shock or a carbon price is: first-round incidence by income decile, effect on Gini and poverty, budget cost or revenue, and comparison of compensation designs (lump sum versus targeted versus rate design). Emission reductions appear only when a study adds its own response.
- Several papers are written for a named policy process (Economic Policy Committee, Anti-Poverty Strategy, Child Guarantee, European Semester). Demand from institutions shapes the question list.

### Gaps
- Academic (non-JRC) use in 2022–2026 was not surveyed here beyond co-authored papers; the EUROMOD Working Paper Series list was not opened.
- No paper found that uses EUROMOD for ETS2 specifically.

---

## 5. What EUROMOD explicitly does not do

### Takeaway
By its own description EUROMOD is static and first-round: no behavioural response, no general equilibrium, no ageing of the population, and nothing on household equipment or investment choices. Where such effects matter, the answer is a separate linked model or a caveat in the paper.

### Cited Findings
- It is "a static microsimulation model". [opened, Oct 2026] — [Connector documentation](https://ec-jrc.github.io/JRC-EUROMOD-software-source-code/)
- Carbon tax simulations "do not account for behavioral responses" in "consumption demand or general equilibrium effects"; budget estimates ignore effects "related with competitiveness and changes in functional income"; no rebound effects; self-reported HBS consumption "may underestimate actual consumption". [opened; 2025] — [EM 03/25](https://www.microsimulation.ac.uk/wp-content/uploads/publications/euromod-working-papers/EM3-25-1.pdf)
- Contributory pensions and benefits and disability benefits are mostly not simulated but taken from the data. Full take-up and full compliance are assumed unless a correction is switched on; take-up is assumed not to react to the size of the entitlement. [opened; 2013 — possibly outdated] — [Sutherland and Figari 2013](https://microsimulation.pub/articles/00075)
- Labour supply response is not in EUROMOD itself: it is the job of EUROLAB. [abstract; 2021] — [JRC WP 2021-15](https://ideas.repec.org/p/ipt/taxref/202115.html)
- Demography and pensions over time are handled by EDGE-M3, an overlapping-generations model, not by ageing the EUROMOD sample. [abstract; 2020] — [JRC WP 2020-03](https://ideas.repec.org/p/ipt/taxref/202003.html)
- The old ITT treats durables as one single group beside 15 non-durable groups. [opened; outdated] — [ITT manual](https://www.iser.essex.ac.uk/wp-content/uploads/files/projects/Euromod/ITT_manual.pdf)

### Inferences
- No document I opened mentions household investment or equipment choice (vehicle purchase, heating system change, renovation) as something EUROMOD or Green EUROMOD simulates. Given the static design and the per-euro emission intensities, emissions follow spending, not the stock of equipment. This is an inference from absence, not a statement by the JRC.
- Emission intensities per euro from an input-output table cannot tell an efficient boiler from an old one within a product category; the 2025 paper's own caveat on mapping EXIOBASE products to HBS categories points the same way.

### Gaps
- I found no JRC statement that lists what Green EUROMOD leaves out; the full text of the 2026 model paper should be read for its limitations section.
- Dynamic ageing: no source opened says in so many words that EUROMOD has none; the claim rests on "static" and on the existence of separate models.

---

## Pages that could not be opened

All tried on 31 December 2026.

| Page | Result |
|---|---|
| `euromod-web.jrc.ec.europa.eu` (home, `/overview/what-is-euromod`, `/overview/extended-functionalities`, `/resources/country-reports`, `/download-euromod`, and PDFs under `/sites/default/files/`: `EM_Whatsnew_J2.0+.pdf`, `FAQ_Simulating_consumption_taxes_EUROMOD_Feb2025.pdf`, `Y16_CR_RO.pdf`) | HTTP 302 to `joint-research-centre.ec.europa.eu/temporary-unavailability-services_en` |
| `publications.jrc.ec.europa.eu/repository/handle/JRC144257`, `JRC141513`, `JRC145946` | Same redirect to the unavailability page |
| `web.jrc.ec.europa.eu/policy-model-inventory/explore/models/model-euromod-print` | Same redirect |
| `web.archive.org` and `wayback.archive.org` (a snapshot of 9 Dec 2026 exists for the extended-functionalities page, per the availability API) | Fetch tool: "unable to fetch from web.archive.org"; curl: connection reset by peer |
| `archive.ph` | Connection reset by peer |
| `github.com/ec-jrc/JRC-EUROMOD-software-source-code` and `api.github.com` | HTTP 403 |
| `raw.githubusercontent.com/ec-jrc/JRC-EUROMOD-software-source-code/main/README.md` | HTTP 404 (path guessed) |
| `ec-jrc.github.io/euromod-linking/` | HTTP 404 (address guessed) |
| `zenodo.org/records/5385585` (HHoT deliverable) | HTTP 403 |
| `r.jina.ai` proxy of the EUROMOD site | HTTP 403 |
