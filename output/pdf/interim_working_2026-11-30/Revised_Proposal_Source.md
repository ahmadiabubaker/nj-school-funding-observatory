# New Jersey School Funding Observatory
Abubaker Ahmadi (aa4095) and Sohaila Elkhateeb (sse64)  
CS 210: Data Management for Data Science, Fall 2026  
Revised proposal, November 30, 2026

## Project Definition

New Jersey publishes aid, enrollment, spending, and achievement separately. Our observatory asks how a district's aid and spending per student compare with peers, how its reported math results compare after accounting for student need, and how selected funding parameters change an illustrative adequacy budget. These comparisons do not measure funding effects or school quality.

This matters because New Jersey's FY2027 budget provides $12.4 billion for K-12 schools, while funding rules continue to change (Education Law Center, 2026). Under the School Funding Reform Act, equalization aid depends on a district's adequacy budget and local fair share. The 2026-27 base per-pupil amount is $15,508 (New Jersey Office of Legislative Services, 2026). District-level data and assumptions should be inspectable.

This draws directly on CS 210. SQL `SELECT`, `JOIN`, `GROUP BY`, aggregation, and window functions link sources and show year-over-year change, carrying our SQLite practice into PostgreSQL. Regex helps clean codes and suppression symbols; Pandas and NumPy reshape sheets, derive per-student values, and group districts by year and student need. K-means forms peer groups; decision trees and other regression models describe reported math outcomes; charts show trends and comparisons.

## Novelty and Importance

We chose school funding because it affects every New Jersey district and its public data are scattered. Raw spending-versus-score comparisons mislead because aid partly follows student need and districts serve different grades. NJDOE publishes aid, performance, and spending separately (NJDOE, n.d.-c, n.d.-d, n.d.-e), while Education Law Center publishes district funding-gap tables for individual years (Education Law Center, n.d.). We add a linked multi-year dataset, peer comparison, and transparent, limited formula scenarios in one place.

Challenges include changing layouts, district identity, fiscal versus school years, suppression, and grade-span differences. Suppressed math rates remain missing, and our results will show cohort exclusions.

## Data and Methodology

We use NJDOE State Aid Summaries, Fall Enrollment Reports (NJDOE, n.d.-b), district School Performance Reports and layouts (NJDOE, n.d.-c), and Taxpayers' Guide spending files (NJDOE, n.d.-e). Aid and enrollment cover 2016-2025, audited spending ends in 2023-24, and math outcomes cover 2019 and 2022-2025. Spring 2020 and 2021 outcomes are absent; we will test sensitivity to 2019. FY2026 Educational Adequacy Report parameters support an illustrative adequacy-budget scenario, not actual equalization aid without local-fair-share inputs (NJDOE, n.d.-a).

PostgreSQL stores source-file provenance, district and district-type history, enrollment, demographics, aid by category and publication version, audited spending, grade-level assessments, and a documented district crosswalk. The historical load contains 709 distinct district codes; NJDOE group files verify type for 670, while 39 remain unverified. SQL keys constrain relationships, views produce aid per pupil and year-over-year `LAG` results, and Python normalizes codes and years, records suppression, and reconciles source totals. Inflation-adjusted comparisons require a cited CPI series; until then, dollar charts are labeled nominal.

The primary math target is a valid-score-weighted mean over observed grade 3-8 all-student NJSLA proficiency cells. The analysis includes officially verified regular operating districts with at least half their reported grades observed and at least 100 observed valid scores; the all-reported-grades-observed group is a sensitivity check. The context features include low-income, English-learner, and disability percentages; enrollment; prior-fiscal-year aid and spending per pupil; and the reported test-grade pattern. This is a **retrospective** analysis because SPR demographics and grade patterns are published with the outcome, and audited spending can be released after testing.

We will compare training-mean and student-need-only baselines with Ridge regression, a decision tree, and a random forest; tree importances are descriptive, not causal effects. K-means will group districts by enrollment, student need, and grade pattern without math outcomes. The training years are 2019, 2022, and 2023; 2024 is a confirmation year; 2025 is scored once after model choices are fixed. Prediction gaps flag cases for investigation, not school-quality rankings.

## Implementation and Evaluation Plan

The schema, historical loaders, source reconciliation, SQL queries, and initial charts are implemented. Next we will fit and evaluate models, add peer and model visualizations, and build a local dashboard with searchable district profiles and trends. A map is optional after district boundaries can be matched correctly. The scenario panel will show FY2026 recommended adequacy-budget sensitivity, clearly labeled as illustrative. Abubaker Ahmadi leads database design and ingestion; Sohaila Elkhateeb leads analysis, visualization, and modeling; both share validation, testing, and writing.

Database checks compare keys, district matches, category totals, and selected source cells with loaded values. On the final 2025 outcomes, we will report RMSE, MAE, R-squared, eligible counts, and errors by district groups against the baselines. Development checks will group by district; a six-reported-grades analysis and a run without 2019 will probe sensitivity. K-means will be judged by silhouette scores and interpretable profiles. Success means reliable source reconciliation and clearly explained model comparisons, including an honest report if no model beats the baselines.

## References and tools

Education Law Center. (n.d.). Adequacy, state and local funding gaps under the School Funding Reform Act, 2022-23. https://edlawcenter.org/assets/NJ-School-Funding/Adequacy-and-Funding-Gaps-FY23-by-District.pdf

Education Law Center. (2026, July 14). School funding in the final FY27 state budget and where NJ goes from here. https://edlawcenter.org/school-funding-in-the-final-fy27-state-budget-and-where-nj-goes-from-here/

New Jersey Department of Education. (n.d.-a). Educational adequacy report 2026. https://www.nj.gov/education/stateaid/docs/ear/EAR2026.pdf

New Jersey Department of Education. (n.d.-b). Fall enrollment reports. https://www.nj.gov/education/doedata/enr/

New Jersey Department of Education. (n.d.-c). School Performance Reports downloadable data. https://www.nj.gov/education/spr/download/

New Jersey Department of Education. (n.d.-d). State aid. https://www.nj.gov/education/stateaid/

New Jersey Department of Education. (n.d.-e). Taxpayers' Guide to Education Spending. https://www.nj.gov/education/guide/

New Jersey Office of Legislative Services. (2026). Analysis of the New Jersey budget: Department of Education, fiscal year 2026-2027. https://pub.njleg.state.nj.us/publications/budget/governors-budget/2027/doe_analysis_2027.pdf

Writing and development tools: OpenAI Codex and Anthropic Claude (2026).
