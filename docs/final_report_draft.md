# New Jersey School Funding Observatory
Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64)  
CS 210: Data Management for Data Science, Fall 2026  
Final project report - December 2026

## Project Definition and Course Relevance

New Jersey publishes state aid, enrollment, audited spending, and school performance in separate files. We built the New Jersey School Funding Observatory to connect these sources and answer three questions: How do aid and spending per pupil vary across districts and years? How do reported grade 3-8 math outcomes compare after accounting for measured student need and district context? How much would an illustrative funding component change when a recommended parameter changes? These are descriptive questions. We do not use our results to rank school quality or estimate a causal effect of funding.

The project directly applies CS 210 methods. PostgreSQL stores versioned source records and normalized district facts; SELECT, JOIN, GROUP BY, aggregation, CTEs, and window functions produce district-year measures. Our SQLite classroom practice carried over to PostgreSQL, with additional care for types, keys, and publication versions. Regular expressions distinguish numeric rates from suppression symbols and clean source codes. Pandas and NumPy reshape source-specific sheets, derive per-pupil fields, and group observations. Figures make coverage and associations visible. K-means creates descriptive peer groups. Ridge regression, a decision tree, and a random forest describe reported math outcomes, with baselines and held-out evaluation.

## Novelty, Importance, and Related Work

NJDOE already offers School Performance Reports, annual State Aid files, enrollment reports, and the Taxpayers' Guide to Education Spending (NJDOE, n.d.-a through n.d.-d). The Taxpayers' Guide itself compares district spending and groups some districts by operating type and enrollment. Education Law Center has published district funding-gap tables for individual years (Education Law Center, 2023). Our contribution is a reproducible, linked multi-year dataset that retains source provenance, states its cohort exclusions, evaluates context models on a later year, and exposes the assumptions of a limited scenario tool in one local application. It is a course project, not a replacement for NJDOE's official reports or formula calculations.

The question matters because raw spending-versus-score comparisons ignore both student need and the different grades districts serve. Even a more elaborate model can leave important differences unexplained. We therefore show actual values, source years, baseline comparisons, missing-data rules, and limitations alongside any model estimate. We treat residuals as cases to investigate, not as judgments about schools.

## Data Sources and Database Design

We collected NJDOE Fall Enrollment and State Aid files for school/fiscal years ending 2016-2025, audited Taxpayers' Guide spending for fiscal years 2016-2024, and district School Performance Report workbooks for 2018-19 and 2021-22 through 2024-25. Spring 2020 and 2021 math outcomes are absent. We inventoried the raw files with sizes and SHA-256 hashes in data/manifest.csv and preserved ZIP member paths and checksums in data/extracted_manifest.csv. The raw workbooks are never overwritten. Across the loaded sources the database has 709 distinct district codes; 670 have NJDOE group-file evidence for operating type and 39 remain unverified. The model population uses only officially verified regular operating districts.

Our PostgreSQL schema has 15 tables and explicit primary keys, foreign keys, unique constraints, and checks. The district table uses a zero-padded text key (county-district code). Source_file and load_run record provenance and ingestion history. Enrollment and district_demographic are district-school-year facts. State_aid has one row per district, fiscal year, publication version, and category, preserving 56,783 category cells across ten fiscal years. Spending records district, fiscal year, source edition, amount per pupil, and the published denominator definition. Assessment_math_grade keeps one row per district, school year, and grade with raw rate, numeric rate or NULL, valid-score count, and suppression reason. District_type_history stores official classification evidence; district_crosswalk is reserved for documented code changes. Model tables exist in the schema, while this version saves fitted results as reproducible CSV snapshots for the local app.

[SCHEMA_TABLE]

The schema prevents a missing aid-file record from becoming a false $0. It also keeps different aid publication versions separate and selects one canonical version for analysis. Fiscal years and school years are joined by a documented rule: the context model uses aid and audited spending labeled with the fiscal year before the outcome school year. This label does not prove the spending figure was published before testing. SQL views compute aid per pupil, district-year joins, consecutive-year aid change, and the inspectable math cohort. Our four saved queries demonstrate JOIN with GROUP BY/HAVING; LAG and RANK; a cohort CTE with conditional aggregation; and a FULL OUTER JOIN that exposes aid/enrollment key gaps. For example, the window query reports $31,317.52 aid per pupil for code 07-0680 in FY2017 versus $30,110.57 in FY2016; FY2016 values came from a projected source edition, so that comparison is descriptive.

We rebuilt PostgreSQL from an empty Docker volume and ran the full loader and validator. The saved validator reports zero duplicate fact keys, zero duplicate district-year view rows, and zero aid-total mismatches across ten fiscal years. Spending totals reconcile in all nine loaded fiscal years. Independently reread District-sheet enrollment totals reconcile for 2019-20 through 2023-24; the four older enrollment years use the audited parser but have not received the same second re-sum. The validators exit nonzero on a failed contract. Source-to-database checks and selected raw-cell traces are in the project files.

## Cleaning, Transformation, and Exploratory Analysis

We normalized district codes as text so leading zeros survive, mapped school years to ending calendar years, handled changes in workbook sheet names and header rows, and reconciled source totals after ingestion. Suppression tokens such as *, <10%, and Fewer than 10 testers become missing values with recorded reasons, never zero. A charter-specific identity issue required a source-code redirect: some Taxpayers' Guide files listed a charter under its geographic host county while enrollment and SPR used county code 80. We resolved that using a code-keyed reference built from all enrollment years rather than fuzzy district-name matching.

Our primary math target is the valid-score-weighted mean of observed grade 3-8 all-student NJSLA math cells. It is an average of published, rounded grade rates, not a direct student-level proficiency calculation. A grade must have a numeric rate and positive numeric valid-score count to be observed. On 2019, 2022, and 2023 development data only, we fixed eligibility at no fewer than half of reported grade rows observed, at least 100 observed valid scores, and verified regular-operating type. The resulting analysis export contains 2,976 unique district-years across five outcome years; 2,264 are eligible, including 452 in 2025. A parser audit also caught numeric 10% cells being mistaken for the <10% suppression token; we corrected the parser and rebuilt all results from the original files.

The inclusive cohort matters because complete-grade selection removes districts with censored low rates. In 2023 our primary cohort had 449 districts, mean low-income share 26.39%, and mean observed math rate 42.96%. The subset with every reported grade observed had 313 districts, 19.80% mean low-income share, and 47.22% mean rate. This difference appeared in each loaded outcome year. The chart below shows inclusion status rather than hiding excluded districts. Other figures show source coverage, nominal aid-per-pupil trends, and outcome distributions by district type. We label dollar trends nominal because we did not validate a CPI series for this phase.

![2023 cohort inclusion and low-income share](output/figures/outcome_vs_low_income_2023.png)

We also compared funding measures for the same 539 officially verified regular districts with aid and audited spending in every fiscal year from 2017 through 2024. Mean published aid per pupil rose from $4,644 to $5,791, while mean audited spending per pupil rose from $21,522 to $30,810. The median *within-district* changes were $807 and $8,824, respectively. Aid rose in 385 districts and spending in 536. The aid mean and cross-district median followed different paths, showing that a single statewide average hides variation.

[FUNDING_TABLE]

![Nominal aid and spending trends for a fixed district panel](output/figures/funding_matched_panel_nominal.png)

These are nominal dollars, not inflation-adjusted gains. Aid uses fall enrollment and spending uses NJDOE's published Daily Enrollment Plus Sent Pupils denominator, so their levels should not be directly compared. The available aid editions also differ (FY2017 original and FY2024 Governor's Budget Message). We report descriptive changes, not the effect of aid on spending or outcomes.

## Machine Learning Methodology

The unit of analysis is a district-year. Predictors are low-income, English-learner, and disability percentages; fall enrollment; prior-fiscal-year aid and audited spending per pupil; and the pattern of grades reported. The SPR need percentages and reported-grade pattern are published with the outcome, making this a retrospective, associational analysis. We do not present it as a prospective forecast. Numeric missing predictors are median-imputed within each fit; numeric fields are standardized and grade patterns one-hot encoded within scikit-learn pipelines. No imputation or scaling parameter is learned from a held-out fold.

We used 2019, 2022, and 2023 (n=1,358) to select modest hyperparameter grids by four-fold GroupKFold, grouping every district's years together. We used 2024 (n=454) for one confirmation check, without retuning, then refit the selected settings on 2019/2022/2023/2024 and scored 2025 (n=452) as the held-out year. The two planned baselines are training-mean and student-need-only Ridge. Full models are Ridge, decision tree, and random forest. We also report a prior-district-outcome reference and a grade-pattern reference with their different information requirements; neither selects a model. This split tests transfer to a later year, not generalization to districts never observed during training.

K-means uses need shares, log enrollment, and reported-grade pattern, excluding math outcomes. We impute and standardize using development years, clip extreme numeric values using development-year 1st and 99th percentiles, and compare k=2 through 6. We choose the highest silhouette among solutions whose smallest development group contains at least 5% of observations. Four random starts check seed stability. This preprocessing was necessary: an initial missing-indicator design created a two-row outlier cluster and was rejected before use. The selected k=2 has silhouette 0.401 and seed-stability adjusted Rand index 0.993; the 2025 groups contain 346 and 106 districts.

## Results and Evaluation

[MODEL_TABLE]

The random forest was selected by development-year grouped CV (mean RMSE 8.83). Its 2024 confirmation RMSE was 7.38; 2025 RMSE was 9.60, MAE 7.63, and R-squared 0.699. It improved 2025 RMSE by 1.22 points relative to the student-need-only baseline (10.82). A paired district-resampled bootstrap interval for the forest-minus-need-only RMSE difference was -1.85 to -0.62 points. The tree (10.46) and Ridge (10.25) also outperformed the training mean (17.64), but the prior-outcome reference was far stronger (4.22 on 450 districts). That reference uses a previous math result and serves a different purpose; our context models intentionally omit prior outcomes. We do not claim the forest is the best possible forecast.

![Held-out 2025 model comparison](output/modeling/model_comparison_2025.png)

The forest's mean error was -6.14 percentage points in 2025: it systematically underestimated that year's reported outcomes. Error was not uniform. Its mean absolute error was 9.36 in the development-defined middle poverty quintile and 5.97 in the highest quintile; the quintile sample sizes were 103 and 143. The 2025 outcome shift, different grade coverage, and changed suppression notation make a simple performance summary insufficient. The complete-observed-grade subset had only 340 test districts, with a higher mean outcome and lower mean low-income share than the primary cohort. We also reran the fixed forest settings without 2019 and on the all-six-reported-grades subset. Their RMSE values were 10.17 and 9.45, respectively, but these involve different training or test populations and are sensitivity checks rather than direct model rankings.

For 96 test districts, 122 grade cells were labeled <10% but retained valid-score counts. We rescored the fixed test cohort with those rates set to 0%, 5%, and 9.9%, holding forest estimates unchanged. RMSE was 9.54, 9.45, and 9.40, compared with 9.60 when the censored cells were omitted. This bounds one 2025 measurement choice; it cannot resolve cells marked "Fewer than 10 testers" or the ambiguous * in earlier years.

[ERROR_TABLE]

![Observed versus model-estimated 2025 math rates](output/modeling/observed_vs_estimated_2025.png)

Random-forest impurity importance ranked low-income share highly, followed by aid per pupil. These importances reflect predictive associations and can favor variables with more possible split points; they are not estimated effects of poverty or funding. The two K-means groups differ most visibly in student need and enrollment: across assigned district-years one group had mean low-income share 19.7% and median enrollment 1,179; the other had 61.4% and 3,526. These are broad descriptive peers, not matched counterfactuals. The app ranks members within a group by distance on the same standardized need, enrollment, and grade-pattern features used by K-means.

[CLUSTER_TABLE]

We fixed poverty-quintile cutpoints on development years before applying them to 2025. More 2025 districts fall in the highest development-defined quintile, explaining the unequal group sizes. The paired RMSE interval resamples district identities while keeping each model and baseline error together. It does not describe uncertainty about new funding policies or future years.

## Implementation

We built a FastAPI service and a small responsive HTML/CSS/JavaScript dashboard. It reads saved, validated analysis snapshots, while the graded PostgreSQL database remains reproducible from raw NJDOE files and SQL migrations. Search, district profiles, trends, peers, model metrics, and a weight sensitivity panel work locally. The same dashboard is live at https://ahmadiabubaker.github.io/nj-school-funding-observatory/. Its static GitHub Pages build does not require managed cloud PostgreSQL or a paid API server.

District search uses code-keyed 2024-25 enrollment names. Profiles show reported values, the 2025 forest estimate, and a descriptive peer group. The model panel displays all seven comparisons with sample sizes and metrics. The local API reads precomputed CSV snapshots; the hosted build reads an exported JSON snapshot. Neither trains models on a request, and no credentials are placed in client JavaScript. The manifest documents the workbooks required for a full Docker/PostgreSQL rebuild.

## Changes After Proposal

We used plain JavaScript instead of the proposed React build to keep the submitted app simple to run. We changed the hosting plan from a managed database and API to a read-only static build, while retaining PostgreSQL as the reproducible source database. We narrowed the proposed funding simulator after finding that the available sources lack the local-share inputs needed to reproduce official aid.

The sensitivity panel uses the FY2026 Educational Adequacy Report recommendation of $14,972 as the elementary base and its recommended at-risk weight range 0.47-0.57 (NJDOE, 2025, Tables 1 and 3C). It multiplies the 2024-25 enrollment by the SPR low-income share as a proxy count, then changes the at-risk weight. It displays only the *incremental at-risk component*. SPR low-income share is not the formula's official at-risk count, other adequacy components are omitted, and local fair share is absent. The panel therefore cannot reproduce an official adequacy budget, equalization aid, or aid forecast.

## Limitations

Further limitations are substantive. Suppression removes some low grade rates, especially in earlier files where * combines several reasons. Grades served differ, and older students taking Algebra I may not appear in the grade-8 assessment cell. Published percentages are rounded. Districts repeat across years, so the held-out year is not an unseen-district test. Aid and spending denominators differ; accounting-year labels do not establish publication timing. The model uses same-year SPR context and cannot support causal claims about funding. K-means makes broad groups and the dashboard does not have a validated district boundary map. We excluded 39 unverified entity codes rather than infer their type from names. A new 2026 Taxpayers' Guide appeared after our source freeze; we did not silently mix its edition with the audited years used here.

## References and Tools

Education Law Center. (2023). *Adequacy, state and local funding gaps under the School Funding Reform Act, 2022-23.* https://edlawcenter.org/assets/NJ-School-Funding/Adequacy-and-Funding-Gaps-FY23-by-District.pdf

New Jersey Department of Education. (2025). *Educational adequacy report FY2026.* https://www.nj.gov/education/stateaid/docs/ear/EAR2026.pdf

New Jersey Department of Education. (n.d.-a). *Fall enrollment reports.* https://www.nj.gov/education/doedata/enr/

New Jersey Department of Education. (n.d.-b). *School Performance Reports downloadable data.* https://www.nj.gov/education/spr/download/

New Jersey Department of Education. (n.d.-c). *State aid.* https://www.nj.gov/education/stateaid/

New Jersey Department of Education. (n.d.-d). *Taxpayers' Guide to Education Spending.* https://www.nj.gov/education/guide/

Anthropic. (n.d.). *Claude* [AI assistant]. https://claude.ai/

OpenAI. (n.d.). *Codex* [AI coding assistant]. https://openai.com/codex/

Development and writing tools: PostgreSQL 16, Docker, Python 3.13, Pandas, NumPy, Matplotlib, scikit-learn, FastAPI, Git, GitHub Pages, ReportLab, Anthropic Claude, and OpenAI Codex. We completed the project work; Claude and Codex assisted us in formulating the project questions and writing some of the code. We are responsible for the final content and results.
