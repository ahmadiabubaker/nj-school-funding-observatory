# New Jersey School Funding Observatory
Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64)  
CS 210: Data Management for Data Science, Fall 2026  
Interim progress report - November 30, 2026

## 1. Project progress

New Jersey publishes district aid, enrollment, audited spending, and School Performance Reports in separate files. We are linking these sources so users can compare district resources and reported grade 3-8 math outcomes with relevant peers. We will use differences between a district's outcome and a statistical expectation as prompts for investigation, not as measures of school quality or causal effects of funding.

Since the proposal, we have collected and inventoried the source files, built a PostgreSQL schema and repeatable loaders, loaded the available historical years, and validated totals against the NJDOE files. We have also verified district operating types, defined the math-analysis cohort, created an analysis dataset, and produced four exploratory figures. The scripts, migrations, SQL examples, validation records, and figures are in the supporting ZIP.

**Source coverage loaded:** fall enrollment and state aid for FY2016-FY2025; audited spending for FY2016-FY2024; and district School Performance Reports for 2018-19 and 2021-22 through 2024-25. Spring 2020 and 2021 math outcomes are absent. The database contains 709 distinct district codes across these sources. NJDOE Taxpayers' Guide group files verify the operating type for 670 codes; 39 remain unverified and are not admitted to the primary regular-operating cohort.

We have implemented the database and initial analysis. We still need to fit the models, form K-means peer groups, build the interactive dashboard and labeled formula-sensitivity tool, and write the final 6-8-page report. We have no ML performance result to report yet.

## 2. Database (SQL) implementation

PostgreSQL runs locally in Docker. `db/migrations/001_init.sql` defines the core tables with primary keys, foreign keys, unique constraints, and checks; later migrations add the official district-type history and analytical views. District codes remain zero-padded text (`CC-DDDD`). Each fact row points to `source_file`, which records a path, SHA-256 checksum, year, and publication label; `load_run` records the script, status, and row counts. The raw workbooks are read-only inputs and are not altered by the loaders.

**Table grains and relationships:** `district` has one row per code. `enrollment` and `district_demographic` have one row per district-school-year. `state_aid` has one row per district-fiscal-year-publication-version-category, linked to `aid_category`. `spending` stores a district-fiscal-year-source-edition value and its published denominator definition. `assessment_math_grade` retains grade-level rates, valid-score counts, raw values, and suppression reasons. `district_crosswalk` is reserved for documented code changes, while `district_type_history` records type evidence by NJDOE guide edition. This structure preserves missing aid separately from a reported zero and prevents different aid publication versions from being summed together.

We ran four SQL examples to demonstrate course skills. Query 1 joins districts to aid-per-pupil values and uses `GROUP BY`/`HAVING` for county-year summaries. Query 2 uses `LAG` and `RANK` for year-over-year aid changes; for code `07-0680`, FY2017 aid per pupil is $31,317.52 versus $30,110.57 in FY2016. Query 3 uses CTEs and conditional aggregation to compute observed-grade coverage and the valid-score-weighted math rate. Query 4 uses a `FULL OUTER JOIN` to show aid/enrollment keys appearing on only one side. We included the SQL files and saved output in the ZIP.

**Validation evidence:** we rebuilt the database on a fresh volume with `scripts/run_full_load.py`; `validate_full_load.py` reported `validation_passed: true` with no failures. We found zero duplicate keys in the five checked fact tables and zero duplicate rows in the district-year view. Source-to-database aid totals reconcile with zero mismatches for all ten fiscal years; audited spending reconciles for all nine years; and independently reread District-sheet enrollment totals reconcile for 2019-20 through 2023-24. We used the established audit parser for the earlier four enrollment years but have not independently re-summed them. We found no unresolved multiple-revision aid year.

## 3. Data science and machine-learning progress

We wrote Python loaders to normalize district codes and year labels, handle source-specific sheet/header changes, and retain source-file provenance. We keep suppression tokens such as `*`, `<10%`, and `Fewer than 10 testers` missing with a reason instead of converting them to zero. We matched NJDOE's Taxpayers' Guide group files by county and district number, correcting the charter host-county convention with an explicit code redirect rather than fuzzy district-name matching.

For the primary outcome, a district-year's reported math rate is the valid-score-weighted mean across observed grade 3-8, all-student NJSLA math cells. A grade counts as observed only when both its rate and valid-score count are numeric and the count is positive. Using 2019, 2022, and 2023 only, we compared cohort thresholds and froze a minimum of 50% of reported grades observed and 100 observed valid scores, limited to officially verified regular operating districts. The exported dataset has 2,976 unique district-years; 2,253 meet this rule. It retains the exact pattern of grades reported so the later model can account for different grade spans.

Our exclusion audit shows why the inclusive rule matters. In 2023, the inclusive cohort contains 446 districts with mean low-income share 26.12% and mean observed math rate 43.28%. Its all-reported-grades-observed subset contains 304 districts with mean low-income share 19.58% and mean rate 47.47%. Requiring every grade would disproportionately remove higher-need, lower-scoring districts. We saw this pattern in the other four outcome years as well. We created four figures showing source coverage, nominal aid-per-pupil trends, the 2023 math/low-income relationship, and outcomes by verified district type.

![2023 math outcome and low-income share, with inclusion status shown](output/figures/outcome_vs_low_income_2023.png)

**ML plan:** we will compare a training-mean baseline and student-need-only baseline with Ridge regression, a decision tree, and a random forest. We will use K-means to form descriptive peer groups from student need, enrollment, and grade-pattern information without using math outcomes. We will select modest model settings using district-grouped development checks on 2019/2022/2023, use 2024 as confirmation, and score 2025 once. We will report RMSE, MAE, R-squared, eligible counts, error by low-income and enrollment groups, and a six-reported-grades sensitivity. We have not fit a model yet.

## 4. Changes, challenges, and remaining work

In our proposal, we described a prospective prediction using information available before the outcome year. We now treat the analysis as **retrospective**: same-year SPR demographics and reported grade patterns arrive with the math outcomes, and an earlier fiscal-year spending label does not guarantee the audited figure was published before testing. We also proposed reproducing equalization aid. Our files lack the local-fair-share inputs needed for that calculation, so we plan to show FY2026 Educational Adequacy Report *recommended* adequacy-budget sensitivity, clearly labeled as illustrative rather than an aid forecast. We may add a district choropleth if we can validate a geometry join; district boundary jurisdictions overlap.

We encountered changing workbook headers and aid categories, charter codes reported under geographic host counties in spending files, source editions with different year labels, suppressed low math rates, and differing grade spans. We updated the loaders to handle the checked formats and preserve unresolved values. We still need to test sensitivity to the 2019 NJSLA transition and differing suppression rules. We labeled aid-per-pupil trend figures **nominal** and did not substitute an unverified inflation series.

**Next steps before December 8:** (1) freeze the remaining model settings and run the baselines, Ridge, tree, forest, K-means, and sensitivity analyses; (2) add the model and peer figures; (3) build the local district dashboard and the limited, labeled funding scenario if time allows; (4) reproduce the final results from the README commands; and (5) write the final report, prepare the runnable ZIP, and document our actual contributions. This Nov 30 submission is our progress snapshot; we have not finished the model or app yet.

We will divide the remaining work as follows: Abubaker will lead database and ingestion tasks, and Sohaila will lead modeling and visualization. We will check results and write the final report together. In our individual submissions, we will each describe the work we actually completed.

## References and tools

New Jersey Department of Education. (n.d.). Fall enrollment reports. https://www.nj.gov/education/doedata/enr/

New Jersey Department of Education. (n.d.). School Performance Reports downloadable data. https://www.nj.gov/education/spr/download/

New Jersey Department of Education. (n.d.). State aid. https://www.nj.gov/education/stateaid/

New Jersey Department of Education. (n.d.). Taxpayers' Guide to Education Spending. https://www.nj.gov/education/guide/

New Jersey Department of Education. (2025, December 9). 2025 Taxpayers' Guide to Education Spending [News release]. https://www.nj.gov/education/news/2025/MurphyAdministrationAnnounces2025TaxpayersGuideToEducationSpending.pdf

Development tools: PostgreSQL, Python, Pandas, NumPy, Matplotlib, scikit-learn, and Git.

