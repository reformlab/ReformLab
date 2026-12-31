# Behavioural responses of households in microsimulation of energy and carbon taxes: methods, values for France and Europe, and what reviewers expect (state at end 2026)

Reading rules for these notes:
- "Read in source" means I opened the document and read the number in its text. Everything else is marked **not verified**.
- Every value estimated on data older than 2015 is tagged **[pre-2015 data]**: possibly outdated.
- Documents that I could not open (IMF working paper WP/23/128, Labandeira et al. 2017 journal version, Berry 2019, the main CPO 2019 report, the EUROMOD ITT final report, Douenne 2020 in The Energy Journal, Banque de France WP 1063) are listed under Gaps, not cited for numbers.

## 1. Methods: the menu from static accounting to equipment choice

### Takeaway
The French and international practice is a ladder: (1) static accounting, which is the default everywhere; (2) own-price elasticities by energy, applied as an optional block; (3) the same elasticities differentiated by income tenth and type of area; (4) a demand system (QUAIDS) that is used to *estimate* those elasticities rather than run inside the tool; (5) long-run responses through equipment (vehicles, heating), which only hybrid micro-macro or structural models handle. No French administrative model goes beyond step 3 inside the microsimulation itself.

### Cited Findings
- **Static is the reference category.** The CGDD's documentation of Prometheus (working paper no. 70, March 2025) describes Prometheus as "un modèle statique avec de la pseudo-dynamique": price or tax rises "n'induisent pas de changements de comportement des ménages" (renovation, number of cars, equipment), but "il est possible d'utiliser des élasticités-prix pour modéliser une variation des consommations induite par une variation de prix". The only dynamic part is reweighting for the main heating energy and conversion of the car fleet between fuels. — [CGDD, Le modèle Prometheus, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Elasticities as an optional block.** Prometheus has two complementary blocks "utilisés selon le problème étudié": an "élasticité" block that models the reaction of housing and transport energy consumption to a price shock, and a "compensation" block (energy voucher, other transfers, energy poverty rate). The document describes these elasticities as modelling "une adaptation de court terme des agents". — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Two ways to model behaviour.** Same source: in microsimulation with behaviour, modelling "peut se faire soit avec un modèle structurel de demande (par exemple avec une fonction d'utilité), ou plus simplement avec des élasticités-prix". — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Historical French reference for step 2.** Ruiz and Trannoy (2008), as described by the CGDD: a model of indirect taxes with a pass-through rate for 71 goods and "huit élasticités-prix non différenciées entre les ménages", estimated with QUAIDS and "prix personnalisés" on Budget de famille 2001 **[pre-2015 data]**. — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Step 3 and 4 in TAXIPP (IPP).** Douenne's CAE Focus (2019): TAXIPP's indirect tax module is fed by Budget de famille; fuel spending is corrected by statistical matching with the national transport survey (ENTD 2008); behaviour is "des élasticités prix à partir desquelles on calcule la réduction de consommation d'un bien induite par l'augmentation de son prix". The elasticities come from a QUAIDS with three goods (transport fuels, housing energy, other non-durable goods), and are then computed "pour des sous-groupes de ménages, selon leur revenu et la densité de leur zone de résidence" (10 tenths × 5 types of commune = 50 cells). — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- **What the QUAIDS needs.** Douenne's working paper: estimation uses "the last three surveys for more price variations in the sample" (the CGDD names them: BdF 2001, 2006, 2011), household-specific price indexes, and instruments for total expenditure; the result is uncompensated price elasticities and budget (income) elasticities. Durable goods cannot be handled because expenditures are recorded over very short periods. — [Douenne, FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf); [Douenne, IPP/PSE master report 2016](https://www.ipp.eu/wp-content/uploads/2016/07/ipp-t-douenne-APE2016-rapport-m2.pdf); [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Cross-section data give little price variation.** INSEE (Clerc and Marcus 2009): "La faible variabilité des prix entre ménages, principale limite des données en coupe, est contournée en construisant des indices de prix personnalisés". The same paper warns that micro elasticities are very short-run adjustments and that average elasticities hide strong individual disparities. — [Clerc and Marcus, INSEE G2009/08](https://www.insee.fr/en/statistiques/fichier/1380838/G2009-08.pdf)
- **Short run versus long run needs pseudo-panels or time series.** Calvet and Marical (2011) estimate the short run on one cross-section (BdF 2006) and the long run on pseudo-panels built from BdF 1985, 1989, 1995, 2001, 2006. — [Calvet and Marical, Économie et Statistique 446](https://www.insee.fr/fr/statistiques/fichier/1377454/ES446B.pdf)
- **Step 5: long-run elasticities plus explicit technology.** Ravigné, Ghersi and Nadaud (2022, Ecological Economics) join microsimulation with a macro model at 2025, 2030, 2035: long-term price and income elasticities for 14 goods (4 energy goods) and 40 classes of households (10 tenths × 4 classes of economic vulnerability), estimated by Nadaud (2021) on 7 surveys from 1979 to 2010 **[pre-2015 data]**, plus explicit adoption of electric vehicles and thermal renovation. The authors take care "to avoid double counting of rebound effects on residential consumptions following thermal renovations". — [Ravigné, Ghersi, Nadaud 2022](https://emilienravigne.netlify.app/files/Ravigne,%20Ghersi,%20Nadaud,%202022,%20Is%20a%20fair%20energy%20transition%20possible.pdf)
- **Structural general-equilibrium alternative.** Labrousse and Perdereau (INSEE working paper 2025-21) use a heterogeneous-agent model, not elasticities by good: non-homothetic CES preferences, with benchmark elasticity of substitution between energy and other consumption σ = 0.2 and between fossil fuels and electricity for households ε_h = 1.5; they state they calibrated "relatively low elasticities" and report sensitivity to each. — [Labrousse and Perdereau, INSEE DT 2025-21](https://www.insee.fr/fr/statistiques/fichier/version-html/8656581/DT2025-21.pdf)
- **International tools: static by default.** IMF–World Bank CPAT distribution module: by default "households are assumed not to adjust their behavior in response to the carbon price"; an option "allows the user to model short-term adjustments on the demand side alone" with decile-specific elasticities (I read this through an automated summary of the page; wording to be checked). — [CPAT documentation, chapter 5](https://cpmodel.github.io/cpat_public/05_Distribution.html)
- **EUROMOD Indirect Tax Tool: accounting closures, not estimated behaviour.** The ITT manual: the tool "simulates new expenditures and indirect taxes, both under the assumption of households consuming constant quantities, and under the assumption of households consuming the same shares of their income on each of the different commodity groups"; output tabs are base, refcq (constant quantities), refcs (constant expenditure shares) and welfare. — [EUROMOD ITT manual](https://www.iser.essex.ac.uk/files/projects/Euromod/ITT_manual.pdf)
- **Rebound.** UKERC's evidence review (Sorrell 2007) concludes that for household energy services in developed countries "the direct rebound effect is likely to be less than 30%"; its summary table gives a range of 5–87 % and a best guess of 10–30 % for personal automotive transport (17 studies) and 1.4–60 % with best guess 10–30 % for space heating (9 studies) **[pre-2015 data]**. — [UKERC, The Rebound Effect, 2007](https://ukerc.ac.uk/publications/the-rebound-effect-an-assessment-of-the-evidence-for-economy-wide-energy-savings-from-improved-energy-efficiency/download)
- **Rebound inside CPAT.** CPAT defines rebound as the product of the efficiency elasticity and the usage elasticity; with both at −0.3 "the rebound effect represents 15.5 %", against 26–29 % in a meta-analysis of 74 studies it cites (Dimitropoulos and others 2018). A footnote notes that empirical studies "generally include rebound effects when estimating the total price elasticity of demand". — [CPAT documentation, chapter 3](https://cpmodel.github.io/cpat_public/03_Mitigation.html)

### Inferences
- What each step needs and adds, as it follows from the sources above:

| Step | Data needed | What it adds | Who does it |
|---|---|---|---|
| 1. Static accounting | Quantities or spending by energy per household | Upper bound of the burden; transparent; valid first-order welfare measure | Everyone, as default (Prometheus, CPAT, EUROMOD ITT constant quantities) |
| 2. Constant own-price elasticity by energy | One number per energy, from literature | Revenue after base erosion; emissions reduction | Prometheus "bloc élasticité", Ruiz–Trannoy, CPAT option |
| 3. Elasticities by tenth and area | Table of 50 cells (Douenne) or 40 classes (Nadaud) | Heterogeneous response; changes who reduces, hence horizontal effects | TAXIPP, Ravigné et al. |
| 4. Demand system (AIDS/QUAIDS/EASI) | Several budget surveys with price variation, total expenditure, household price indexes | Cross-price and income effects, consistent budget constraint, exact welfare measures | Used to estimate step 3; rarely run live |
| 5. Equipment choice plus use | Fleet and dwelling data, costs of options, adoption model | Long run; separates "use less" from "switch"; rebound explicit | Ravigné et al. (hybrid); Prometheus only by reweighting |

- For ReformLab the existing "investment decisions" module is a step-5 feature, while step 2 and 3 (the ones reviewers ask about first) are the ones documented by CGDD and IPP. Having step 5 without step 2 would be unusual relative to the French reference tools.
- A tool that applies long-run elasticities *and* an explicit equipment model must avoid double counting, as Ravigné et al. state; the natural pairing is short-run elasticities for use, and the equipment model for the long run.

### Gaps
- I found no source opened in this session that describes EASI applied to French energy taxes; the method is listed in the question but not documented here.
- No discrete-continuous (Dubin–McFadden type) model for French households was opened; I have no verified source for one.
- The 2025 meta-regression of household rebound effects (Schütt and co-authors, The Energy Journal 2025, 43 studies and 1,118 estimates according to a search snippet) was not opened: **not verified**.

## 2. Values: published price elasticities an analyst will be asked about

### Takeaway
For France the numbers cluster as follows: motor fuels about −0.2 to −0.4 in the short run and −0.6 to −0.7 in the long run; housing energy about −0.1 to −0.2, often not significant. The only estimate on recent data that I opened is INSEE's on 2022 bank card data (−0.21 to −0.40 for fuel, short run). Estimates by tenth exist (Douenne; Calvet–Marical; Nadaud) but disagree on the sign of the rural–urban difference, and all rest on surveys from 2011 or earlier. I found no French elasticity specific to natural gas or electricity taken separately; the European meta-analysis is the fallback.

### Cited Findings

**France, motor fuels**

| Value | Horizon | Data and period | Publication | Tag |
|---|---|---|---|---|
| −0.21 to −0.40 (preferred range); −0.21 (s.e. 0.07) main constrained estimate; −0.24 "favorite" with 7-day window; naive estimate without anticipation control −0.73 | Short run (days to weeks) | Daily bank card transactions, France, 2022 fuel excise rebates | Adam, Bonnet, Fize, Loisel, Rault, Wilner, INSEE DT 2023-17, 2023 | Recent data |
| −0.25 to −0.35 overall; table 1: −0.26 (s.e. 0.27) all fuels with seasonal correction, −0.35 petrol, −0.11 diesel | Short run | BdF 2006 cross-section | Calvet and Marical, Économie et Statistique 446, 2011 | [pre-2015 data] |
| −0.6 to −0.7 overall; table 4: −0.39 to −0.62 by specification (s.e. 0.08–0.10) | Long run | Pseudo-panel of BdF 1985–2006 | Calvet and Marical 2011 | [pre-2015 data] |
| −0.19 short run, −0.40 long run | Both | Quarterly national accounts 1978Q1–2008Q3 | Clerc and Marcus, INSEE G2009/08, 2009 | [pre-2015 data] |
| −0.70 (general model, s.e. 1.24) and −0.98 (reduced model, s.e. 0.12), compensated; −0.85 in a volume model; −0.75 per vehicle | Very short run, cross-section | BdF 2006 | Clerc and Marcus 2009 | [pre-2015 data] |
| −0.45 (uncompensated, average) | Short run | QUAIDS on BdF 2001, 2006, 2011 | Douenne, FAERE WP 2018.10 and CAE Focus 030-2019 | [pre-2015 data] |
| around −0.7 | Short run | QUAIDS, earlier version of the same work | Douenne, master report IPP/PSE 2016 | [pre-2015 data]; superseded by −0.45 |
| −0.66 long run (95 % interval −0.60 to −0.71); −0.55 short run (quarterly error-correction model) | Both | Aggregate time series, France; period not stated in the passage I read | Timbeau, OFCE blog, 31 March 2026 | Blog note, not peer reviewed |

- Sources for the table: [INSEE DT 2023-17](https://insee.fr/fr/statistiques/fichier/version-html/7644834/DT2023-17.pdf); [Calvet and Marical 2011](https://www.insee.fr/fr/statistiques/fichier/1377454/ES446B.pdf); [Clerc and Marcus 2009](https://www.insee.fr/en/statistiques/fichier/1380838/G2009-08.pdf); [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf); [Douenne CAE Focus 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf); [Douenne 2016 report](https://www.ipp.eu/wp-content/uploads/2016/07/ipp-t-douenne-APE2016-rapport-m2.pdf); [Timbeau, OFCE 2026](https://ofce.sciences-po.fr/blog2024/fr/2026/20260331_XT/20260331_XT.fr.pdf)
- Other French values quoted second-hand by Douenne (I did not open the originals, so **not verified at source**): Combet et al. (2009) −0.5 for transport and −0.11 for housing energy on time series; Bureau (2011) short-term −0.22 for transport fuels on panel data; Ruiz and Trannoy (2008) −0.55 and −0.38 for transport and housing expenditures on BdF 2001; Berry (2017) −0.19 for transport and −0.36 for housing energy on BdF 2011. — [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf)
- A search snippet reports an average of −0.31 for Bonnet, Fize, Loisel and Wilner, "Compensating against fuel price inflation: Price subsidies or transfers?" (Journal of Environmental Economics and Management 129, 103079), varying little with income and location but decreasing in absolute value with fuel spending: **not verified** (paper not opened). The OFCE note cites it with the range −0.21 to −0.4. — [Timbeau, OFCE 2026](https://ofce.sciences-po.fr/blog2024/fr/2026/20260331_XT/20260331_XT.fr.pdf)

**France, housing energy (gas, heating oil, electricity)**

| Value | Horizon | Data and period | Publication | Tag |
|---|---|---|---|---|
| Housing energy as a whole: −0.06 short run (not significant), −0.17 long run (significant at 15 % only) | Both | Quarterly national accounts 1978Q1–2008Q3 | Clerc and Marcus 2009 | [pre-2015 data] |
| Heating oil: −0.14 short run, −0.20 long run (substitution inside housing energy) | Both | Same | Clerc and Marcus 2009 | [pre-2015 data] |
| Butane: −0.34 short run, −0.01 long run (not significant) | Both | Same | Clerc and Marcus 2009 | [pre-2015 data] |
| Housing energy: −0.2 (uncompensated, average) | Short run | QUAIDS on BdF 2001, 2006, 2011 | Douenne 2018, 2019 | [pre-2015 data] |
| Housing energy: −0.1 to −0.15 | Short run | Earlier version | Douenne 2016 | [pre-2015 data] |

- Sources: [Clerc and Marcus 2009](https://www.insee.fr/en/statistiques/fichier/1380838/G2009-08.pdf); [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf); [Douenne 2016 report](https://www.ipp.eu/wp-content/uploads/2016/07/ipp-t-douenne-APE2016-rapport-m2.pdf)
- Clerc and Marcus warn against over-interpreting the heating oil elasticity: consumption of heating oil "est principalement gouvernée par des substitutions technologiques (adoption du chauffage au gaz ou du chauffage électrique), qui sont largement irréversibles". — [Clerc and Marcus 2009](https://www.insee.fr/en/statistiques/fichier/1380838/G2009-08.pdf)

**France, by income tenth and type of area**

- Douenne's table for motor fuels (10 tenths × 5 types of commune; QUAIDS on BdF 2001/2006/2011 **[pre-2015 data]**), read in CAE Focus 030-2019, table 1:

| Tenth | Rural | Small towns | Medium towns | Large cities | Paris |
|---|---|---|---|---|---|
| 1 | −0.54 | −0.55 | −0.58 | −0.55 | −0.49 |
| 2 | −0.54 | −0.54 | −0.56 | −0.54 | −0.45 |
| 3 | −0.52 | −0.53 | −0.56 | −0.51 | −0.47 |
| 4 | −0.52 | −0.51 | −0.53 | −0.50 | −0.44 |
| 5 | −0.51 | −0.50 | −0.54 | −0.47 | −0.42 |
| 6 | −0.49 | −0.50 | −0.51 | −0.47 | −0.36 |
| 7 | −0.48 | −0.46 | −0.48 | −0.44 | −0.41 |
| 8 | −0.45 | −0.44 | −0.46 | −0.42 | −0.34 |
| 9 | −0.45 | −0.42 | −0.44 | −0.36 | −0.29 |
| 10 | −0.38 | −0.37 | −0.37 | −0.30 | −0.17 |

  — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- Housing energy in the same grid (FAERE working paper, pairs transport/housing; I read tenths 5 to 10 and the reading note): tenth 1 rural −0.43; tenth 5: −0.35, −0.33, −0.28, −0.10, +0.06 (rural to Paris); tenth 10: −0.28, −0.20, −0.19, +0.08, +0.38. The author states that positive values for Paris are "likely due to the imprecision of the estimation for small categories". — [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf)
- Calvet and Marical, long run, motor fuels: modest households −0.7 to −0.8, well-off households −0.6 to −0.7; rural −0.7 to −0.8, urban −0.8 to −0.9 **[pre-2015 data]**. — [Calvet and Marical 2011](https://www.insee.fr/fr/statistiques/fichier/1377454/ES446B.pdf)
- Clerc and Marcus, cross-section BdF 2006, motor fuels: households that use the car to commute −0.80 (s.e. 0.21) against −1.51 (0.12) for those that do not; below-median living standard −1.04 (0.20) against −0.93 (0.14) above, difference not significant; commuters rural −0.68 (0.21) against urban −0.85 (0.15), not significant **[pre-2015 data]**. — [Clerc and Marcus 2009](https://www.insee.fr/en/statistiques/fichier/1380838/G2009-08.pdf)
- Ravigné et al. (using Nadaud 2021, long run): "D1-D3 households have lower price elasticities for domestic fuels than richer households"; for car fuel, "price elasticities are U-shaped across income"; low-income households have higher fuel price elasticities than richer ones but rural households "have lower price elasticities". Example read in the note of table A.1: tenth 1, class 1, electricity −0.70. **[pre-2015 data]** — [Ravigné, Ghersi, Nadaud 2022](https://emilienravigne.netlify.app/files/Ravigne,%20Ghersi,%20Nadaud,%202022,%20Is%20a%20fair%20energy%20transition%20possible.pdf)
- INSEE 2023 (bank data 2022): the abstract states the average elasticity lies in [−0.4, −0.21] "exhibiting sizeable dispersion"; a search summary of the INSEE Analyses note says sensitivity is higher for occasional drivers (**not verified** in the paper). — [INSEE DT 2023-17](https://insee.fr/fr/statistiques/fichier/version-html/7644834/DT2023-17.pdf)

**Europe (fallback when France is missing)**

- Labandeira, Labeaga and López-Otero, meta-analysis for the EU and Spain (Papeles de Energía no. 2, December 2016): 102 articles published 1990–2016, 598 elasticities (305 short run, 293 long run) for the EU. Average elasticities after meta-regression, EU (their table 4):

| Product | Short run | Long run |
|---|---|---|
| Energy (all) | −0.262 | −0.754 |
| Electricity | −0.215 | −0.600 |
| Natural gas | −0.255 | −0.777 |
| Petrol | −0.265 | −0.789 |
| Diesel | −0.212 | −0.639 |
| Heating oil | −0.156 | −0.606 |

  Raw sample statistics (table 3, EU): short run mean −0.182, median −0.138, range −0.783 to +0.109 (290 observations); long run mean −0.466, median −0.370, range −1.621 to +0.218 (277 observations). The underlying studies cover all sectors, not households only, and mostly data before 2015 **[pre-2015 data]**. — [Labandeira, Labeaga, López, Funcas 2016](https://www.funcas.es/wp-content/uploads/Migracion/Articulos/FUNCAS_PE/002art04.pdf)
- The same authors' global meta-analysis (Energy Policy 102, 2017, pp. 549–568) is the source CPAT starts from: CPAT's documentation says it "includes about 2,000 empirically estimated elasticities from 430 studies". I could not open the paper itself; its headline values are **not verified** here. — [CPAT documentation, chapter 3](https://cpmodel.github.io/cpat_public/03_Mitigation.html); [EconPapers record](https://econpapers.repec.org/RePEc:eee:enepol:v:102:y:2017:i:c:p:549-568)
- CPAT's own validation text compares the values it uses with its staff estimates: −0.4 used for residential electricity against −0.1 estimated; −0.61 used for petrol in transport against −0.19 estimated; and it quotes a survey (Galindo et al. 2015) with −0.10 and −0.30 for short- and long-term petrol elasticities. These are global, not French. — [CPAT documentation, chapter 3](https://cpmodel.github.io/cpat_public/03_Mitigation.html)

### Inferences
- The safest defaults an analyst can defend for France, each with its range: motor fuels short run −0.3 (range −0.2 to −0.45), long run −0.65 (range −0.4 to −0.8); housing energy short run −0.2 (range 0 to −0.35), long run about −0.6 from the European meta-analysis only. These are my reading of the tables above, not a published recommendation.
- Micro cross-section estimates (−0.7 to −1.0, Clerc and Marcus) are outliers that later authors did not retain; INSEE 2023 shows why a naive estimate can be too large (−0.73 naive against −0.21 to −0.40 once anticipation is controlled).
- The direction of heterogeneity is not settled: Douenne finds poorer and less urban households *more* elastic in the short run; Calvet–Marical and Nadaud find rural households *less* elastic in the long run; Clerc–Marcus find no significant difference by income. A tool should therefore offer heterogeneity as an option with its source, not as a silent default.
- Every French estimate by tenth rests on surveys of 2011 or earlier. Budget de famille 2017 exists but I found no elasticity by tenth estimated on it in the documents opened (the CGDD mentions that Berry estimated elasticities "à partir de BDF 2016", which conflicts with Douenne's citation of Berry on BdF 2011: see Gaps).

### Gaps
- No French household elasticity for natural gas alone or electricity alone was found in an opened source; only "énergie domestique" as a bundle, heating oil and butane.
- Labandeira et al. 2017 (global, Energy Policy) not opened: the EUI server returned 403. Values **not verified**.
- Berry (2019, Energy Policy 124, pp. 81–94) not opened: HAL returned HTML only. Its elasticities by tenth and energy are **not verified**; the CGDD says they come from "BDF 2016", Douenne says BdF 2011. Unresolved conflict.
- Nadaud (2021) table A.1 was not transcribed (layout unreadable in text extraction): only the example in the table note was read.
- No French estimate on data after 2022 was found. The 2022–2023 energy price shock and the 2026 oil price rise (mentioned by OFCE) may have produced newer estimates that I did not find: this should be checked again.

## 3. Which elasticities official French evaluations of the carbon tax use

### Takeaway
The numbers that circulate in French official work come from two families: Calvet and Marical 2011 (CGDD authors; −0.25/−0.35 short run, −0.6/−0.7 long run for fuel), quoted by the CPO's 2019 rapporteurs, and Douenne's QUAIDS (−0.45 fuel, −0.2 housing energy, by tenth and area), used in TAXIPP and available as an option in the Trésor/INSEE-type models according to the CGDD. Prometheus's own documentation does not publish the numeric values of its elasticity block.

### Cited Findings
- **CPO 2019, rapport particulier no. 4** (Callonnec, ADEME, and Combaud, DG Trésor; June 2019): "l'élasticité-prix de la consommation de carburant des ménages en France est estimée entre −0,25 et −0,35 à court terme et entre −0,6 et −0,7 à long terme", the long-run figure footnoted to Calvet and Marical (2011) **[pre-2015 data]**. — [CPO, rapport particulier no. 4, 2019](https://www.ccomptes.fr/system/files/2019-09/20190918-rapport-particulier4-CPO-fiscalite-environnementale.pdf)
- Same report, on revenue: carbon component revenue grows by about 4.8 billion euros between 2019 and 2030 in its central scenario "car la hausse des taux fait plus que compenser la baisse de l'assiette (ce qui est normal puisque l'élasticité prix de la demande en combustibles est inférieure à 1)", while total energy excise revenue on fossil fuels falls by about 1.5 billion euros by 2030. These come from macro models (ThreeME, Mésange type), not from microsimulation. — [CPO, rapport particulier no. 4, 2019](https://www.ccomptes.fr/system/files/2019-09/20190918-rapport-particulier4-CPO-fiscalite-environnementale.pdf)
- Same report: a tax may reduce consumption more than an equal price change, so the effect "pourrait être plus important qu'anticipé par une modélisation basée sur des élasticités-prix classiques" (tax salience). — [CPO, rapport particulier no. 4, 2019](https://www.ccomptes.fr/system/files/2019-09/20190918-rapport-particulier4-CPO-fiscalite-environnementale.pdf)
- **IPP / CAE (TAXIPP).** Simulation of the rise of the carbon price from 44.6 to 86.2 euros per tCO2 and the diesel catch-up: elasticities −0.45 (fuels) and −0.2 (housing energy) from Douenne (2018), by tenth and type of commune; 80 % incidence on households; revenue "calculé en prenant en compte les élasticités-prix", including the additional VAT. — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- **CGDD on other French models.** The Prometheus documentation says of a tax-benefit model with an indirect tax module (described next to Ines, using BdF) that it "peut prendre en compte des élasticités, notamment sur la consommation énergétique, provenant de papier de Douenne (2020)". — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **CGDD Prometheus.** The 2025 documentation presents the elasticity block and a "cahier de variantes" of price and tax rises, but I found no numeric elasticity in the text (a search of the whole document for elasticity values returned none). — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Academic work after the 2018 protests.** Douenne's working paper finds the 2018 reform regressive, that flat recycling can make it progressive, and that horizontal effects within income groups are larger and harder to compensate; it estimates the policy would cut emissions by "more than 3 millions of tons of CO2 equivalent", slightly less than 0.7 % of French annual emissions, with only 29 % of the saving from housing energy. — [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf)
- **INSEE 2025.** Labrousse and Perdereau model the carbon tax with a calibrated elasticity of substitution (σ = 0.2 between energy and other consumption), not with elasticities by tenth; a search summary says they find the burden heavier for rural households (summary **not verified** beyond the calibration values I read). — [INSEE DT 2025-21](https://www.insee.fr/fr/statistiques/fichier/version-html/8656581/DT2025-21.pdf)

### Inferences
- An administration reader will recognise two sets of numbers on sight: "−0.25/−0.35 and −0.6/−0.7" (Calvet–Marical, the CPO's reference) and "−0.45 and −0.2" (Douenne, the IPP/CAE reference). Offering both as named presets, with INSEE 2023 as the recent short-run check, would cover what French reviewers have seen.
- Since Prometheus does not publish its values, a tool that shows each elasticity with its source and range would be more transparent than the administrative reference on this point.

### Gaps
- The main CPO 2019 report ("La fiscalité environnementale au défi de l'urgence climatique") could not be opened (the two mirrors returned HTML). I do not know which elasticities its distributional chapter uses: **not verified**.
- No DG Trésor document (Trésor-Éco) stating the elasticities used for household carbon tax evaluation was opened. I do not have a verified source for the Trésor's values.
- The carbon component has been frozen at 44.6 euros per tCO2 since 2019 according to the 2019 documents; the status of French carbon pricing and of the EU's second emissions trading system for buildings and road transport (ETS2) may have changed since my sources: to be verified against current law.

## 4. How tools report welfare, and how much ignoring behaviour overstates burden and revenue

### Takeaway
The standard measure is the change in the cost of the initial basket (static, "effet mécanique"), which welfare theory treats as a valid first-order money measure; this is why the CAE recommends keeping static distributional results separate from behavioural budget results. Behaviour matters mainly for revenue and emissions. Sources agree the static figure is an upper bound of the burden, but they also warn that the saving households make by consuming less is not a welfare gain.

### Cited Findings
- **First-order argument (CAE Note 74, Bourguignon and Landais, 2022).** Ignoring behavioural reactions "est évidemment un problème pour l'évaluation de l'impact d'une réforme sur le budget de l'État" but "n'est pas problématique en revanche, et c'est un point capital, pour l'évaluation des effets distributifs d'une réforme", except for non-take-up and avoidance. "En première approximation, la diminution du bien-être du consommateur due à une hausse d'un impôt indirect est le montant supplémentaire qui serait prélevé sur sa consommation initiale, soit l'effet mécanique." The argument must be adapted "lorsque les réactions comportementales attendues sont de grande ampleur, ce qui est néanmoins peu fréquent, ou discontinues (choix de non-consommation)". — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **CAE recommendation 3:** "Maintenir une stricte séparation entre, d'une part, la micro-simulation mécanique, sans modification de comportement (en dehors le cas échéant du non-recours ou de l'évitement fiscal) et, d'autre part la micro-simulation avec réponse comportementale." — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **The CGDD repeats it:** "ne pas utiliser des réponses comportementales (i.e. les élasticités) ne fausse pas l'analyse en matière d'impacts redistributifs. En revanche, il est préférable de les utiliser concernant les estimations de coût budgétaire." — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **US convention.** Per the CAE, the Tax Policy Center and apparently the US Treasury keep only "static" impacts in distributional tables while all US models include behaviour for the budget estimate. — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **CPAT.** Welfare is "compensating variation, assuming fixed consumption patterns" (a Laspeyres variation), measured "in a narrow monetary sense, proxied by relative changes in consumption"; unadjusted effects are "upper-bound estimates" and "our estimates overstate the negative taxation effects, while understating the positive effects" (read through an automated summary of the page). — [CPAT documentation, chapter 5](https://cpmodel.github.io/cpat_public/05_Distribution.html)
- **EUROMOD ITT** has a separate "welfare" output tab beside the constant-quantity and constant-share results. — [EUROMOD ITT manual](https://www.iser.essex.ac.uk/files/projects/Euromod/ITT_manual.pdf)
- **IPP practice: effort rate after behaviour.** Douenne includes elasticities "afin de ne pas surestimer l'effet de la fiscalité indirecte sur le pouvoir d'achat des ménages", and reports the "taux d'effort" (average cost of the new taxes as a share of resources). — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- **The caveat on spending-based measures.** Douenne: households that react more "will soften the monetary impact of the policy", but "the welfare cost of the policy for these households will also come from a higher privation in energy consumption"; "restricting attention to monetary effects will lead to understate the impact on those who reacted more strongly to prices". — [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf)
- **Size of the revenue effect: a worked French example (OFCE 2026).** With a fuel price elasticity of −0.66, "l'élasticité des recettes fiscales sur les carburants (incluant la TVA) est de −0,41"; extra VAT from a price rise is cancelled by lost excise as soon as the volume elasticity exceeds about 0.25 in absolute value; a permanent 10 % rise in the pump price costs less than 1 billion euros a year of fuel tax revenue in the short run (about zero with the short-run elasticities of Bonnet et al. and Calvet–Marical) and a little over 1 billion in the long run. This concerns an oil price shock, not a tax rise, but it shows the base erosion on the existing excise. — [Timbeau, OFCE 2026](https://ofce.sciences-po.fr/blog2024/fr/2026/20260331_XT/20260331_XT.fr.pdf)

### Inferences
- Orders of magnitude (my arithmetic, not from a source): for a price rise of x % and own-price elasticity ε, quantity falls by about ε·x %. The static calculation overstates the *new* tax collected by that percentage, and overstates the true welfare loss by about half of it (the usual triangle). With ε = −0.45 and a 10 % price rise: quantity −4.5 %, new-tax revenue overstated by about 4.5 %, welfare loss overstated by about 2 %. With long-run ε = −0.7 and a 20 % rise: −14 %, and about 7 %. The larger budget effect is on the *existing* excise and VAT base, which shrinks by the same percentage: this is the OFCE point.
- Three numbers should therefore be shown side by side, as the CAE separation implies: static burden (upper bound, distribution tables), spending after response (what the household pays), and a welfare measure between the two. Showing only "spending after response" understates the loss of the most reactive (often poorest) households.
- Exact compensating or equivalent variation needs a demand system (step 4); with only own-price elasticities, the second-order approximation is what can be honestly computed.

### Gaps
- I found no French source that publishes, for the same reform, the burden by tenth with and without behaviour side by side. The size of the overstatement above is an inference.
- I could not open Douenne (2020, The Energy Journal 41(3), pp. 231–254) to check whether the published version reports a welfare measure other than the effort rate.

## 5. Other basic needs usually requested with consumption responses

### Takeaway
Besides elasticities, the items French and international tools treat as standard are: a stated pass-through assumption (80 % in TAXIPP, 100 % by default in CPAT), revenue after base erosion including VAT on excise, emissions reductions derived from the same quantities, indirect effects through input-output tables (standard internationally, absent from the French household tools I read), and sensitivity to the elasticities.

### Cited Findings
- **Pass-through, France.** TAXIPP assumes "une incidence de 80 % sur les ménages" for both housing energy and fuels, preferred to full incidence "qui pourrait conduire à surestimer l'impact redistributif des réformes"; the justification cites Marion and Muehlegger (2011, US, full pass-through of fuel taxes in general) and Carbonnier (2007, France, part of VAT rises borne by producers). — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- **Pass-through, CPAT.** Default: "all price increases resulting from the user-defined carbon fiscal reform are expected to be fully passed forward"; option of imperfect pass-through for 14 sectors "with coefficients ranging from 0.7 to 0.9, and averaging 0.8" (via automated summary of the page). — [CPAT documentation, chapter 5](https://cpmodel.github.io/cpat_public/05_Distribution.html)
- **Pass-through as an explicit parameter since 2008.** Ruiz and Trannoy's model had "un taux de répercussion, c'est-à-dire l'effet d'une taxe sur le prix TTC, (pour 71 biens)". — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Revenue feedback.** IPP counts the extra carbon component, the diesel catch-up and "les nouvelles recettes de TVA puisque celle-ci s'applique après les accises", net of the response. The CPO rapporteurs show the base shrinking while rates rise. — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf); [CPO, rapport particulier no. 4, 2019](https://www.ccomptes.fr/system/files/2019-09/20190918-rapport-particulier4-CPO-fiscalite-environnementale.pdf)
- **Emissions.** Douenne: "Elasticities are then translated into changes in quantities and greenhouse gas emissions", "holding technology constant", by energy. The CGDD states that behavioural mechanisms become "essentielle dès lors qu'il s'agit d'étudier l'impact, sur la consommation ou l'environnement, d'une politique publique". — [Douenne FAERE WP 2018.10](http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf); [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- **Indirect effects through input-output tables.** CPAT: direct effects from residential fuel price changes; indirect effects by "a standard input-output (IO) approach" with GTAP-10 and a Leontief inverse, aggregated into 14 consumption categories; imported embedded fuel is not counted (via automated summary). The IMF describes this as "the standard approach in the literature, combining household budget survey (HBS) information with input-output (IO) data" (search snippet of WP/23/128, **not verified** in the paper). — [CPAT documentation, chapter 5](https://cpmodel.github.io/cpat_public/05_Distribution.html)
- **Indirect effects in France.** Ravigné et al. state that modelling more goods "allows pinpointing direct and indirect carbon tax payments". TAXIPP's CAE simulation and Prometheus cover direct energy use only (housing energy and fuels). The CAE Focus notes that the microsimulation "ignore" macro effects. — [Ravigné, Ghersi, Nadaud 2022](https://emilienravigne.netlify.app/files/Ravigne,%20Ghersi,%20Nadaud,%202022,%20Is%20a%20fair%20energy%20transition%20possible.pdf); [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)
- **Uncertainty on elasticities.** The CAE: behavioural models "sont imprécis et cette imprécision devrait être prise en compte lorsqu'elle affecte un résultat important", and the assumptions behind behavioural responses must be "clairement exposées"; it notes that four French modelling teams simulating the same tobacco tax rise "ont retenu des élasticités différentes". Labrousse and Perdereau re-run their main experiments "using alternative values for key elasticities". — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf); [INSEE DT 2025-21](https://www.insee.fr/fr/statistiques/fichier/version-html/8656581/DT2025-21.pdf)
- **Wholesale cost pass-through (context).** Search snippets report that Gautier, Marx and Vertier (Banque de France WP 861; Journal of Political Economy Macroeconomics 2023) find complete pass-through of Rotterdam prices to French pump prices on daily data 2007–2018: **not verified** (paper not opened), and it concerns cost shocks, not taxes. — [Banque de France WP 861 page](https://www.banque-france.fr/index.php/en/publications-and-statistics/publications/how-do-gasoline-prices-respond-cost-shock)

### Inferences
- A minimum credible package, by what the reference tools do: (a) pass-through as a visible parameter with 80 % and 100 % as the two documented conventions; (b) revenue net of base erosion, including existing excise and VAT; (c) emissions from the same quantity change; (d) low/central/high elasticity runs. ReformLab's existing "range of sensitivity" fits (d) if elasticities are among the varied assumptions.
- Indirect carbon content through input-output tables is standard for international tools (CPAT) and for academic referees, but the two French administrative-style tools do without it. It is a second-tier need for a French household tool, a first-tier one for cross-country comparison.

### Gaps
- No French empirical estimate of the pass-through of *energy tax changes* to consumer prices was opened. The 80 % in TAXIPP is an assumption argued from US and VAT evidence. INSEE DT 2023-17 studies the 2022 excise rebates and may contain a pass-through estimate, but I did not read that part.
- I did not open a source giving the share of indirect emissions in French households' carbon tax burden.

## 6. Other behavioural margins asked of tax-benefit microsimulation in general

### Takeaway
In France the reference models are static on labour supply; the CAE says so in plain words and treats it as a gap relative to Germany, the UK, the Netherlands and the US. Benefit take-up is the one behavioural margin the CAE regards as indispensable even for a "mechanical" simulation. Labour supply and taxable income responses belong to the advanced tier, used for budget costing.

### Cited Findings
- **Labour supply: ignored in France.** "Les réactions comportementales liées à l'offre travail sont souvent mises en avant dans la littérature économique traitant de l'impact des politiques publiques. Elles sont ignorées par les micro-simulateurs français." — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **Abroad.** The CAE reports that German research institutes include labour supply reactions and their aggregate effects on employment and wages; the IFS has a detailed econometric model of household labour supply linked to TAXBEN; the Dutch CPB has a structural labour supply model inside its microsimulation model; US models all include behavioural reactions for the budget estimate. "Il semblerait donc que la principale différence provienne d'une propension plus marquée dans les pays avancés à inclure des réactions comportementales dans la micro-simulation, notamment en ce qui concerne l'offre de travail." — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf); detail in [CAE Focus 087-2022](https://cae-eco.fr/static/pdf/cae_Focus087_Microsimulation.pdf)
- **Take-up: basic.** Non-take-up (and avoidance) "dont la prise en compte est indispensable pour simuler l'incidence mécanique d'une réforme, à l'inverse des réactions comportementales qui modifient l'assiette d'un impôt ou d'une prestation. Ils sont malheureusement mal connus quoique manifestement importants." The CAE gives the example of the prime d'activité, whose number of recipients rose strongly in 2019 after its increase, while "en 2020, les modélisateurs n'avaient pas tous modifié leurs hypothèses de taux de recours". — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **Tax base responses: used for costing.** The CAE cites the Trésor's simulation of the flat tax on capital income (PFU) as "un bon exemple de l'intérêt de cette distinction" between mechanical and behavioural exercises. — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **Consumption margin in general tax-benefit models: crude when present.** The CAE describes the usual modelling as possibly "très frustre, par exemple une élasticité commune et un coefficient budgétaire individuel imputé pour la fiscalité indirecte". — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- **EUROMOD.** Search results describe EUROMOD as static, with labour supply added by a separate discrete-choice model (EUROLAB, JRC); I could not open the JRC report, so this is **not verified** at source. — [JRC EUROLAB page](https://euromod-web.jrc.ec.europa.eu/research/publications/eurolab-multidimensional-labour-supply-demand-model-eu-countries)

### Inferences
- Tiering that follows from the CAE note. Basic: static mechanical effects; take-up rates as stated assumptions; for indirect and energy taxes, a price elasticity for the budget estimate. Advanced: labour supply (discrete choice), elasticity of taxable income, macro closure. A French tool is not expected to have the advanced tier, since the administrations' own models do not.
- For ReformLab this matches the existing rule on the energy voucher ("households entitled" with vouchers really sent next to it): take-up is the margin French reviewers consider non-negotiable.

### Gaps
- No source opened gives the labour supply or taxable income elasticities used by a French administration; I do not have a verified source for such values.
- I found no source in this session on the phrase "morning-after effect" or on the elasticity of taxable income as a standard option in EUROMOD-type tools.
- The CAE note dates from 2022; French models (Ines, Saphir, TAXIPP, OpenFisca-based tools) may have added behavioural modules since. To be verified.

## Summary of what reviewers appear to regard as the minimum (inference across sections)

### Takeaway
The minimum is not a sophisticated demand system: it is a static result kept separate, plus an optional, sourced own-price elasticity by energy with short-run and long-run presets, a stated pass-through, revenue and emissions computed from the same response, and a range.

### Cited Findings
- Static and behavioural results must be kept apart and the behavioural assumptions exposed. — [CAE Note 74, 2022](https://cae-eco.fr/static/pdf/cae_note074_Microsimulation.pdf)
- Elasticities are preferable for budget cost, not required for distribution. — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- The administrative reference tool offers elasticities as an optional block and a compensation block. — [CGDD, DT 70, 2025](https://www.ecologie.gouv.fr/sites/default/files/publications/document_travail_70_prometheus_microsimulation_facture_energetique_menage_mars2025.pdf)
- The academic reference adds heterogeneity by tenth and area, pass-through at 80 %, and emissions. — [Douenne, Focus du CAE 030-2019](https://www.cae-eco.fr/staticfiles/pdf/cae-focus030.pdf)

### Inferences
- Checklist, in order of how often the sources treat the item as expected: (1) static burden by tenth; (2) switchable own-price elasticity by energy, default off for distribution tables and on for revenue and emissions; (3) named presets with source and period (Calvet–Marical 2011; Douenne 2018; INSEE 2023; Labandeira et al. 2016 for gas, electricity and heating oil in the long run); (4) pass-through parameter; (5) revenue net of base erosion including VAT; (6) emissions from the same quantities; (7) low/central/high range; (8) optional heterogeneity by tenth and area; (9) later: indirect effects via input-output tables, cross-price effects, labour supply.
- The existing investment module should be presented as the long-run complement to a short-run elasticity, with a clear statement of how double counting is avoided.

### Gaps
- No written referee standard or administrative guideline stating a "minimum" was found; the checklist is inferred from what the CAE recommends and what CGDD, IPP, IMF–World Bank and EUROMOD tools do.
- OECD methodology documents were not opened in this session; I have no verified statement of the elasticities the OECD uses for household carbon pricing incidence.
