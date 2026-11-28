# NJ School Funding Observatory: End-to-End Build Guide

Updated Nov 18, 2026 · @Abubaker

## Problem and solution

### Problem statement

New Jersey distributes roughly $12 billion a year in K–12 formula aid ([FY2027 legislative analysis](https://pub.njleg.state.nj.us/publications/budget/governors-budget/2027/doe_analysis_2027.pdf)). NJDOE [publishes district allocations](https://www.nj.gov/education/stateaid/), but its separate releases do not provide a user-defined formula scenario tool connected to spending, student need, and outcomes. That makes it hard to see how a proposed formula change would redistribute aid among districts serving different students.

- **The formula is being patched year by year.** For the second year in a row, the final FY2027 budget changed aid calculations through [one-year budget language](https://edlawcenter.org/school-funding-in-the-final-fy27-state-budget-and-where-nj-goes-from-here/). It retained 6% caps on aid increases and 3% limits on reductions, averaged three years of property value and income for local fair share, and used district-specific projected special education enrollment.
- **The data needed to judge these changes is fragmented.** Aid, spending, enrollment, and student outcomes are published separately by NJDOE, each with its own format, district codes, and year conventions.
- **Simple comparisons mislead.** Aid is partly directed toward districts with greater student need, which is also associated with outcomes. A raw spending-versus-score chart cannot isolate the effect of funding.

As a result, legislators, school boards, and parents cannot easily answer three linked questions about a district:

1. How do its aid and spending per student compare with districts serving similar students?
2. How do its measured outcomes compare with those of similar districts, after accounting for observable student need?
3. Under stated formula assumptions, how would a proposed change alter its *modeled* aid?

### Solution

We will build a validated district-level database from NJDOE aid, spending, enrollment, and performance files. The core analysis covers regular operating districts: aid, enrollment, and outcomes through 2025, with audited spending through 2024. Three tools will use the database:

1. **Peer groups.** Districts clustered by student need, size, and available wealth measures to support comparisons among broadly similar districts.
2. **Expected-outcome model.** A model that estimates district math proficiency from measured student context and prior funding, then highlights unusually large prediction gaps for follow-up.
3. **Formula simulator.** An engine that changes selected formula parameters and maps the estimated change in equalization aid.

All three are delivered through an interactive map, district profiles, and the simulator page.

### Real-world use

The project will inform a policy memo on the School Funding Reform Act for a separate education policy course. The simulator will show the district-level distributional trade-offs of proposed changes. NJDOE is itself [developing transparency dashboards](https://www.nj.gov/education/schoolfinance/schoolfunding/docs/NJ_School_Funding_Modernization_Project.pdf). This project adds a linked historical dataset, peer analysis, and user-defined scenarios.

### What success means

- Loaded district totals reconcile with NJDOE's published totals within a documented tolerance, and hand-checked district values match their source files.
- The outcome model improves on the training-mean and student-need baselines on a held-out, comparable year.
- The simulator reproduces verified worked examples and reports its error against published equalization aid, in dollars per student, before users try new scenarios.
- In a small usability check, three people can each complete the three tasks above for a district with complete data and identify one displayed limitation. Record task correctness and time; missing coverage and model limits remain visible on screen.

## 1. Overview

The finished project is a web application backed by a PostgreSQL warehouse of New Jersey district data. It compares aid, spending, and outcomes across similar districts and maps estimated aid changes under explicit formula assumptions. The first release targets aid and enrollment for 2016–2025, audited spending through 2024, and math outcomes for 2019 and 2022–2025, with 2019 subject to the comparability check in section 9.

It has five layers, built in this order:

1. **Ingestion pipeline.** Python code that downloads NJDOE files, parses each year's layout, and loads clean rows into the database.
2. **Database.** A normalized PostgreSQL schema plus analytical views. This is the SQL component.
3. **Analysis and ML.** Feature engineering, an outcome model, peer clustering, and saved predictions. Residual analysis follows from the outcome model; anomaly detection is an extension.
4. **API.** A FastAPI service that reads from the database and runs the simulator.
5. **Dashboard.** A React app with a district map, district profiles, peer comparison, and the formula simulator.

### How it maps to the CS 210 requirements

| Requirement | Where it lives | Evidence to show the grader |
| --- | --- | --- |
| Database (SQL) | Normalized core tables, analytical views, window-function queries | ER diagram, named SQL queries with results |
| Data science | Collection, cleaning, transformation, analysis, visualization | Pipeline code, validation report, dashboard |
| Machine learning | Outcome prediction and peer clustering | Held-out-year metrics, cluster diagnostics, model explanations |

### What done looks like

- Every table loads from raw files with one command, and the validation suite passes.
- Statewide totals in the database match NJDOE's published totals within a stated tolerance.
- The outcome model beats a naive baseline on a year it never saw during training.
- The dashboard loads a statewide map in under two seconds and every page works from a fresh clone.
- You can explain any number on screen by tracing it back to a source file.

### Limits to state up front

- The models show association between funding and outcomes. They do not show that funding causes outcomes. Say this in the proposal and the report.
- Model residuals are gaps relative to measured inputs, not measures of school quality. Policy recommendations also require legal, fiscal, and educational evidence.
- Aid actually paid to a district differs from what the formula alone produces, because the state applies caps and other adjustments. Section 10 specifies the simulator's validation and labeling rules.
- The project compares observed funding with peer districts; it cannot determine whether a district has all the resources required for an adequate education. An adequacy-budget comparison is conditional on obtaining and validating the appropriate district-level benchmark.

## 2. Tech stack

Use one language for everything behind the API (Python) and one for the dashboard (TypeScript). Every choice below is mainstream, so Claude Code and any teammate will know it well.

| Layer | Tool | Why this one |
| --- | --- | --- |
| Language (backend, data, ML) | Python 3.12 | Best library support for data and ML |
| Package manager | uv | Fast, one lockfile, replaces pip and venv |
| Database | PostgreSQL 16 | Window functions, materialized views, strong typing |
| Geospatial (optional) | PostGIS | Only needed if you run spatial queries in SQL |
| Local services | Docker Compose | One command starts the database for everyone |
| Schema migrations | Alembic | Versioned schema changes you can replay |
| DB access | SQLAlchemy 2 (Core) and psycopg 3 | Typed queries, bulk COPY loads |
| File parsing | pandas, openpyxl | NJDOE publishes Excel and CSV |
| Data validation | pandera, plus SQL checks in pytest | Schema checks on DataFrames before loading |
| ML | scikit-learn, LightGBM, SHAP | Baselines, boosting, explanations |
| Notebooks | Jupyter | Exploration only, never the pipeline itself |
| API | FastAPI, Pydantic, uvicorn | Typed endpoints, automatic docs page |
| Frontend | React, TypeScript, Vite | Standard, fast dev server |
| Map | MapLibre GL JS | Free, smooth with a few hundred polygons |
| Charts | Observable Plot or Recharts | Plot for analytical charts, Recharts for simple ones |
| Data fetching | TanStack Query | Caching and loading states handled for you |
| Styling | Tailwind CSS | Consistent spacing and type without custom CSS files |
| Backend tests | pytest | Unit, data, and API tests in one runner |
| Frontend tests | Vitest, Playwright | Component tests and end-to-end browser tests |
| Code quality | ruff, mypy, ESLint, Prettier | Catch errors before running |
| Automation | Makefile, GitHub Actions | Same commands locally and in CI |

### Choices to avoid

- **SQLite.** It works, but it lacks materialized views and has weaker types. PostgreSQL makes the SQL component more convincing.
- **Streamlit for the dashboard.** Quick to build, but the map and simulator will feel limited and the visual quality ceiling is low.
- **The Access versions of NJDOE files.** Reading .accdb on Linux or Mac is painful. Use the Excel versions.
- **Deep learning.** With a few thousand district-year rows, boosted trees will outperform a neural network and are easier to explain.

## 3. Project setup

Set up the repository, the database container, and the commands on day one, before writing any parser.

### Repository layout

```text
nj-school-funding/
  README.md
  Makefile
  docker-compose.yml
  pyproject.toml
  .env.example
  data/
    raw/            # downloaded files, never edited, not in git
    interim/        # parsed parquet, one file per source and year
    geo/            # district boundary GeoJSON
    manifest.csv    # every raw file: source, year, URL, date, checksum
  db/
    migrations/     # Alembic versions
    views/          # one .sql file per view
    queries/        # named analysis queries for the report
  src/observatory/
    config.py
    ingest/
      download.py
      registry.py   # maps (source, year) to a parser
      spr/          # School Performance Reports parsers
      tges/         # Taxpayers' Guide parsers
      stateaid/     # State aid summary parsers
      enrollment/   # Fall enrollment parsers
      census/       # Census poverty and income
      crosswalk.py  # district code changes and mergers
      load.py       # staging and core loaders
    validate/       # data quality checks
    features/       # feature building
    models/         # training, evaluation, prediction
    simulator/      # formula engine
    api/            # FastAPI app
  web/              # React dashboard
  notebooks/
  tests/
    unit/ data/ api/ e2e/
  docs/
    data_dictionary.md
    decisions.md    # every judgment call, with date and reason
```

### First-day steps

1. Create the repository and add a `.gitignore` that excludes `data/raw`, `data/interim`, `.env`, and `node_modules`.
2. Run `uv init`, then add the Python dependencies from section 2.
3. Write `docker-compose.yml` with one PostgreSQL 16 service, a named volume, and a port mapped to 5432.
4. Put the connection string in `.env` and read it in `config.py`. Never hard-code credentials.
5. Run `alembic init db/migrations` and point it at the connection string.
6. Create the Makefile targets below and confirm each one runs, even if it does nothing yet.
7. Scaffold the frontend with `npm create vite@latest web -- --template react-ts`.
8. Add a GitHub Actions workflow that runs lint and tests on every push.

### Makefile targets

| Target | What it does |
| --- | --- |
| `make up` | Start PostgreSQL |
| `make migrate` | Apply schema migrations |
| `make download` | Fetch raw files listed in the manifest |
| `make ingest` | Parse raw files into interim parquet |
| `make load` | Load parquet into staging, then core tables |
| `make validate` | Run all data quality checks |
| `make features` | Build the model feature table |
| `make train` | Train and evaluate all models |
| `make api` | Start the API server |
| `make web` | Start the dashboard dev server |
| `make test` | Run every test suite |
| `make all` | Run everything from download to train |

### Rules that save time later

- Raw files are read-only. If a file is wrong, fix the parser, not the file.
- Every step can be re-run safely. Loading the same year twice must not duplicate rows.
- Write each judgment call in `docs/decisions.md`. You will need these for the final report.

## 4. Data sources

The first release needs district-level aid, enrollment, spending, and one comparable outcome measure. Start with one recent year of each core source, inspect the files by hand, and confirm district codes and year definitions before building parsers. Formula parameters are needed for the simulator. Census data and older history extend the analysis only if they join cleanly.

| Source | What you get | First-release role |
| --- | --- | --- |
| [School Performance Reports](https://www.nj.gov/education/spr/download/) | District outcomes and student characteristics | Core; choose one comparable assessment measure |
| [State Aid Summaries](https://nj.gov/education/stateaid) | District aid by category | Core; the NJDOE page lists current and archived releases |
| [Taxpayers' Guide to Education Spending](https://www.nj.gov/education/guide/) | Per-pupil spending by category | Core; align the underlying audited year, not the edition year |
| [Fall Enrollment Reports](https://www.nj.gov/education/doedata/enr) | District enrollment | Core; denominator for aid and spending per student |
| [Educational Adequacy Reports](https://www.nj.gov/education/stateaid/) | Formula parameters: base amount and weights | Simulator; verify year and source page for each parameter |
| Census Bureau (SAIPE, ACS) | Child poverty and household income by district | Extension; use only if codes, geography, and years align |

Boundaries for the map come from the [NJGIN open data portal](https://njogis-newjersey.opendata.arcgis.com/) or from Census TIGER/Line school district shapefiles.

### What each source looks like

- **School Performance Reports.** Separate workbooks for school-level and district-level data, with a layout file that documents each sheet. Start with the district workbook. Read the Reference Guide for how each measure is calculated.
- **State Aid Summaries.** One row per district with columns for each aid category. The fiscal 2024 file lists equalization, educational adequacy, school choice, transportation, special education, security, adjustment, vocational expansion, stabilization, and military impact aid. The set of categories changes between years.
- **Taxpayers' Guide.** File names follow the indicator number, for example `CSG1.csv` for budgetary cost per pupil. Districts are ranked within groups of similar size and grade span.
- **Fall Enrollment.** One Excel file per year with state, district, and school sheets.
- **Adequacy Reports.** The base per-pupil amount and the weights. Enter these by hand into a parameters table, one row per fiscal year, with the source page noted.

### Known quirks to plan for

- **Two enrollment numbers.** Performance Reports use an end-of-year snapshot. Fall Enrollment uses an October count. They differ. Pick Fall Enrollment as the official count and record which one each table uses.
- **Three year labels.** School year 2023-24, fiscal year 2024, and calendar year 2023 can describe the same period. Store one integer, the year the school year ends, and convert on load.
- **Lagged data.** The [2025 Taxpayers' Guide](https://www.nj.gov/education/news/2025/MurphyAdministrationAnnounces2025TaxpayersGuideToEducationSpending.pdf) reports audited 2023-24 total spending per pupil; its 2024-25 budgetary figure is a projection and must not be treated as audited spending. For a 2025 outcome prediction, use spending information available from 2024 or earlier.
- **Suppressed values.** Small student groups are hidden with symbols such as `*` or `N`. Load them as NULL and keep a flag column saying why.
- **Test interruptions and changes.** Spring NJSLA testing was canceled in [2020](https://www.nj.gov/education/spr/resources/understanding_msgp.shtml) and [2021](https://www.nj.gov/education/broadcasts/2021/april/USEDsDeterminationRegardingNJsRequirementstoAdminister2020-2021StatewideAssessments.pdf). The [2026 adaptive assessment](https://www.nj.gov/education/sboe/meetings/agenda/2026/november/public/4_Spring_2026_Statewide_Assessment_Overview_presentation.pdf) creates a new baseline, so keep it out of a model trained on 2019–2025 NJSLA results.
- **Pre-2011 Performance Report data** is available only on request, so do not plan around it.
- **Charter schools, vocational districts, and non-operating districts** appear in some files and not others. Decide early whether to include them. Regular operating districts only is the simplest scope.

### Items to verify before committing

- [ ] Which years of State Aid Summaries have Excel files, not only PDF
- [ ] Whether district-level adequacy budget and local fair share are published anywhere, or only total aid
- [ ] Whether all local-share inputs, adjustments, and prior-year aid needed for a district-level simulator can be reproduced; record any approximation visibly
- [ ] Which boundary file matches NJDOE district codes most directly
- [ ] Where to get district property wealth (equalized valuation), likely the NJ Division of Taxation

## 5. Database design

Use three schemas: `staging` for rows exactly as parsed, `core` for clean normalized tables, and `analytics` for views and model outputs. Nothing reads from staging except the core loader. The table catalog below is the extended design; the first release needs the district/source dimensions, enrollment, aid, spending, one outcome fact, formula inputs, and the district-year analytical view. Add school-level and secondary-outcome tables only when the core data checks pass.

### Keys and conventions

- **District key.** NJDOE identifies a district by a 2-digit county code plus a 4-digit district code. Store both as text, because leading zeros matter, and use a surrogate integer `district_id` as the primary key.
- **School key.** County code, district code, and a 3-digit school code.
- **Year.** One integer `school_year`, the calendar year in which the school year ends. 2023-24 is stored as 2024.
- **Money.** `NUMERIC(14,2)`, nominal dollars. Inflation adjustment happens in views, never in stored data.
- **Rates.** Store as a number from 0 to 100, with a separate `suppressed` boolean.
- **Provenance.** Every fact table has `source_file_id` pointing to the file it came from.

### Core tables

| Table | Grain (one row per) | Main columns |
| --- | --- | --- |
| `county` | County | code, name |
| `district` | District | codes, name, type, grade span, county, active years |
| `district_crosswalk` | Old code and year | old code, current district\_id, valid from, valid to, reason |
| `school` | School | codes, name, district, grade span, type |
| `source_file` | Raw file | source, year, URL, checksum, loaded at |
| `student_group` | Group | name, category (overall, income, race, language, disability) |
| `subject` | Tested subject | ELA, math, science |
| `aid_category` | Aid type | name, formula or categorical, first and last year used |
| `spending_category` | Taxpayers' Guide indicator | indicator number, name |
| `enrollment` | District, year, grade, group | student count |
| `school_enrollment` | School, year, grade | student count |
| `state_aid` | District, year, aid category | amount |
| `spending` | District, year, spending category | per-pupil amount, rank in group |
| `total_spending` | District, year | total spending per pupil |
| `assessment` | District, year, subject, grade, group | tested count, percent proficient, suppressed |
| `graduation` | District, year, group | 4-year rate, 5-year rate |
| `absenteeism` | District, year, group | chronic absenteeism rate |
| `staffing` | District, year | student-teacher ratio, median salary, experience |
| `district_wealth` | District, year | equalized property valuation, aggregate income |
| `census_poverty` | District, year | children 5 to 17, children in poverty |
| `formula_parameter` | Fiscal year, parameter | base amount, each weight, source page |
| `cpi` | Year | index value for inflation adjustment |
| `district_geometry` | District | boundary as GeoJSON or PostGIS geometry |

### Analytics tables and views

| Object | Type | Purpose |
| --- | --- | --- |
| `v_district_year` | Materialized view | One wide row per district and year, used by models and the API |
| `v_real_dollars` | View | Spending and aid converted to constant dollars |
| `v_yoy_change` | View | Year-over-year change using `LAG` |
| `v_peer_rank` | View | Rank within county and within peer cluster using `RANK` |
| `model_run` | Table | Model name, parameters, training years, metrics, timestamp |
| `prediction` | Table | District, year, model run, predicted and actual value |
| `district_cluster` | Table | District, model run, cluster label |
| `anomaly_score` (extension) | Table | District, year, residual, score |
| `simulation_result` | Table | Scenario, district, simulated aid by component |

### Example definitions

```sql
CREATE TABLE core.state_aid (
  district_id     INT  NOT NULL REFERENCES core.district,
  school_year     INT  NOT NULL CHECK (school_year BETWEEN 2009 AND 2030),
  aid_category_id INT  NOT NULL REFERENCES core.aid_category,
  amount          NUMERIC(14,2) NOT NULL,
  source_file_id  INT  NOT NULL REFERENCES core.source_file,
  PRIMARY KEY (district_id, school_year, aid_category_id)
);

-- Aid per pupil with year-over-year change
SELECT d.name, a.school_year,
       SUM(a.amount) / e.total AS aid_per_pupil,
       SUM(a.amount) / e.total
         - LAG(SUM(a.amount) / e.total)
           OVER (PARTITION BY d.district_id ORDER BY a.school_year) AS change
FROM core.state_aid a
JOIN core.district d USING (district_id)
JOIN analytics.v_total_enrollment e USING (district_id, school_year)
GROUP BY d.district_id, d.name, a.school_year, e.total;
```

### Design rules

1. Composite primary keys on fact tables enforce one row per grain and make reloads safe with `INSERT ... ON CONFLICT DO UPDATE`.
2. Add `CHECK` constraints for ranges: rates between 0 and 100, counts not negative, years in range.
3. Index foreign keys used in joins, and `(school_year)` on every fact table.
4. Every schema change is an Alembic migration. Never edit tables by hand.
5. Keep each view in its own `.sql` file under `db/views` and recreate them all in one migration step.
6. Refresh `v_district_year` at the end of `make load`.

### Queries to feature in the report

Write these as named files in `db/queries`. They demonstrate joins, aggregation, window functions, CTEs, and subqueries.

- Top and bottom 20 districts by real per-pupil spending growth across the years actually loaded
- Aid per pupil by district poverty quintile, per year
- Districts whose aid fell while enrollment rose
- Proficiency gap between low-income and other students, by district and year
- Rolling three-year average of chronic absenteeism
- Share of each district's aid by category, as a pivot
- Districts ranked within county on spending and on outcomes, with the rank difference

## 6. Ingestion and cleaning pipeline

Data moves through four stages: raw file, interim parquet, staging table, core table. Each stage is a separate step you can run and inspect alone.

### Stage by stage

1. **Download.** `download.py` reads `data/manifest.csv`, fetches each URL into `data/raw/<source>/<year>/`, and records a SHA-256 checksum. If a file already exists with the same checksum, skip it. Some NJDOE pages need manual download, so the script must accept files placed by hand.
2. **Parse.** One parser function per source and layout era. Each takes a file path and returns a tidy DataFrame with fixed column names. Save the result to `data/interim/<source>_<year>.parquet`.
3. **Validate the frame.** A pandera schema per source checks column names, types, ranges, and uniqueness of the key before anything touches the database.
4. **Load to staging.** Truncate the staging table for that source and year, then bulk load with `COPY`.
5. **Load to core.** SQL statements resolve district codes through the crosswalk, look up dimension ids, and upsert into core tables.
6. **Refresh views** and run the validation suite from section 7.

### The parser registry

Layouts change every few years, so do not write one parser full of `if year` branches. Register a parser per era:

```python
PARSERS = {
    ("spr_district", range(2012, 2016)): spr.parse_district_v1,
    ("spr_district", range(2016, 2020)): spr.parse_district_v2,
    ("spr_district", range(2020, 2027)): spr.parse_district_v3,
    ("tges",         range(2011, 2027)): tges.parse_indicator,
    ("stateaid",     range(2010, 2018)): stateaid.parse_v1,
    ("stateaid",     range(2018, 2028)): stateaid.parse_v2,
}
```

The year ranges above are placeholders. Find the real break points by opening the files.

### How to write one parser

1. Open the newest file by hand. Write down the sheet names, the header row number, and each column you need.
2. Write the parser for that one year. Map source column names to your fixed names in a dictionary at the top of the file.
3. Write a test using a small fixture file (the first 20 rows of the real one) with expected output values you typed by hand.
4. Run the parser on the previous year. If it fails or columns shift, either extend the column map or start a new era parser.
5. Repeat backward through the years.

### Cleaning rules to apply everywhere

- Strip whitespace and normalize case in district names. Never join on names. Join on codes.
- Read code columns as text so `01` does not become `1`. Left-pad to the correct width.
- Convert suppression symbols (`*`, `N`, `**`, `<10`, blank) to NULL and set the `suppressed` flag.
- Remove `$`, `,`, and `%` from numeric columns before converting.
- Drop subtotal and state-total rows, but save the state total separately. Section 7 uses it as a check.
- Reshape wide files to long. A sheet with one column per grade becomes one row per grade.
- Convert every year label to the single `school_year` integer.

### District codes over time

This is the hardest cleaning problem and the easiest one to get silently wrong.

- Districts merge, regionalize, close, and rename. A code present in 2014 may not exist in 2024.
- Build `district_crosswalk` by listing every distinct code per year across all sources, then finding codes that appear or disappear. Research each change and record it by hand.
- Decide one policy for merged districts and write it in `decisions.md`. The simplest is to map old districts to the current one and sum their counts and dollars for earlier years.
- After loading, every staging row must match exactly one current district. Rows that match zero or two are errors, not warnings.

### Other sources

- **Census.** Use the Census API with a free key. Census uses its own district ids (state code 34 plus a 5-digit code), so build a second crosswalk from Census ids to NJDOE codes, matched by name and then checked by hand.
- **Boundaries.** Download once, simplify the polygons with mapshaper to keep the file under about 2 MB, attach your `district_id`, and save as GeoJSON. New Jersey has elementary, secondary, and unified districts whose areas overlap, so choose which layer the map shows.
- **Inflation.** Load a yearly CPI series into `core.cpi` and pick one base year for all real-dollar figures.
- **Formula parameters.** Type them in from each Adequacy Report with the page number. There are only a few dozen values.

## 7. Validation

Validation is what catches a parser that runs without error and loads wrong numbers. Build it alongside ingestion, not after, and make `make validate` fail loudly.

### Four kinds of checks

| Check | What it catches | Example |
| --- | --- | --- |
| Structural | Broken keys, duplicates, orphans | Every `state_aid` row has a district, and no key repeats |
| Range | Shifted columns, unit mistakes | Rates between 0 and 100, per-pupil spending between $8,000 and $80,000 |
| Reconciliation | Dropped or double-counted rows | Sum matches the source's published total only when the included district types and years match; otherwise reconcile the included source rows and report exclusions |
| Continuity | A single bad year | No district's enrollment changes more than 25% in a year unless listed in the crosswalk |

### Published figures to reconcile against

Keep a file `tests/data/published_totals.csv` with figures copied from NJDOE pages and releases, each with its URL, definition, year, and included district types. These verified figures are useful starting points, but they are not all directly comparable with a regular-operating-district subset:

| Figure | Published value | How to use it |
| --- | --- | --- |
| Statewide fall enrollment, 2023-24 | 1,379,988 ([NJDOE](https://www.nj.gov/education/doedata/enr/)) | Reconcile only after including the same district types as the state total; otherwise compare to the sum of eligible source rows |
| Statewide average total spending per pupil, 2023-24 | $29,978 ([NJDOE](https://www.nj.gov/education/news/2025/MurphyAdministrationAnnounces2025TaxpayersGuideToEducationSpending.pdf)) | Descriptive reference, not a total to obtain by summing district per-pupil values |

For each loaded year, reconcile enrollment and aid to the same-year source rows for the included district types; compare with statewide published totals only when their scope matches. Set a tolerance per figure (for example 0.5%) and document differences caused by excluded district types, suppression, or timing.

### Spot checks by hand

- Pick eight districts that differ in size and type, for example Newark, New Brunswick, Trenton, Princeton, Millburn, a small shore district, a regional high school district, and a rural district.
- For three different years each, look up enrollment, total aid, spending per pupil, and math proficiency on the NJDOE site by hand.
- Store those values in `tests/data/spot_checks.csv` and assert the database matches them exactly.
- That is about 100 hand-verified values. It takes two hours and is the strongest evidence of correctness you will have.

### Coverage report

Generate a table of sources by year showing row counts and the share of districts present. A gap or a sudden drop in the grid points straight at a broken parser. Put this grid in the final report.

### When a check fails

1. Do not loosen the check first. Open the raw file and find the row.
2. Decide whether the data is truly unusual or the parser is wrong.
3. If the data is unusual, add a documented exception with the district, year, and reason.
4. If the parser is wrong, fix it, add a fixture test for that case, and reload.

## 8. Analysis and feature engineering

All analysis and model features come from one wide table, `analytics.v_district_year`, with one row per district and year. Build it in SQL so the database does the joining and aggregation.

### Features to build

| Group | Features |
| --- | --- |
| Size | Total enrollment, log enrollment, 3-year enrollment change |
| Student need | Percent low-income, percent English learners, percent with disabilities; Census child poverty rate only in the extension |
| Funding | State aid per pupil, equalization aid per pupil, aid as a share of spending, all in constant dollars |
| Spending | Total per pupil, classroom instruction per pupil, administration per pupil, support services per pupil |
| Funding history | 1-year and 3-year change in aid per pupil, 3-year average spending |
| Staffing | Student-teacher ratio, median teacher salary, average experience |
| Wealth | Equalized valuation per pupil, income per pupil |
| Structure | District type, grade span, county |
| Outcomes (targets) | ELA and math proficiency, graduation rate, chronic absenteeism |

### Rules for building them

- Convert dollars to constant dollars with the CPI table before computing any change over time.
- Divide total aid by same-year Fall Enrollment for the project's aid-per-student metric, after checking fiscal-year alignment. Keep the Taxpayers' Guide's published per-pupil spending as published; it uses its own denominator and must not be divided again. Label differing denominators in charts and the data dictionary.
- Lag funding features. Spending in one year plausibly affects outcomes in the same or later years, so include values from one, two, and three years back.
- Never compute a feature from the target year's outcome. Section 9 explains why.
- Choose a primary proficiency measure with a consistent definition across the development and test years. Do not standardize the target using the held-out year's statewide outcomes: its mean and variance are unknown at forecast time and would leak test information. Mark test-era breaks in descriptive charts and avoid claiming trends across incompatible exams.
- Leave missing values as NULL in the view. Handle them in the model code, where the choice is visible.

### Exploratory analysis

Do this in notebooks and save each chart, because most of them go straight into the report.

1. Distributions of every feature, by year, to spot outliers and breaks.
2. Spending per pupil against percent low-income, one point per district.
3. Proficiency against percent low-income. Expect a strong negative relationship. This is the main confound for any funding claim.
4. Proficiency against spending, before and after controlling for student need.
5. Statewide trends in aid, spending, and enrollment in constant dollars.
6. A correlation matrix of all features, to find redundant ones.
7. Maps of each main variable for the latest year.

### The central analytical question

Raw spending and raw outcomes are often negatively related, because the state sends more aid to districts with more student need. A fair comparison asks how a district performs relative to others with similar students. Sections 9 and 12 are built around that comparison, and it is the most interesting result you will present.

## 9. Machine learning

Build two core ML methods: supervised outcome prediction and unsupervised peer clustering. Expected-versus-actual analysis uses predictions from the supervised model; anomaly detection is an optional extension. Save outputs to the database so the API and dashboard never run training code.

| Model | Question | Algorithms | Main metric |
| --- | --- | --- | --- |
| Outcome prediction | Given measured context and prior funding, what outcome is predicted? | Ridge regression baseline, then LightGBM if it improves on Ridge | RMSE and R² on a held-out comparable year |
| Expected-versus-actual | Which residuals merit closer investigation? | Out-of-sample residuals from the model above | Size and stability of residuals across years |
| Peer clustering | Which districts have similar measured circumstances? | K-Means, checked against hierarchical clustering | Silhouette score, cluster sizes, face validity |
| Optional anomaly detection | Which district-years are unusual in spending or results? | Isolation Forest | Manual review of top flags |

### Train and test splits

This is where most student projects go wrong, so follow it exactly.

- **Use the available NJSLA years.** NJDOE [released the 2024-25 School Performance Reports](https://www.nj.gov/education/sleds/sledsnews/spr-public-release-may-2026.shtml). The planned split is training on 2019, 2022, and 2023; tuning on 2024; and one final test on 2025. Spring NJSLA results are absent for 2020 and 2021. Check the source files and reference guides for matching grades, tested-count definitions, suppression, and proficiency rules before including 2019. Run a sensitivity check without 2019; if it is not comparable, train on 2022–2023, tune on 2024, and test on 2025, reporting the short training history. A random district-year split inflates accuracy because the same districts recur.
- **Check unseen districts within development data.** Use `GroupKFold` grouped by district on training and validation years only, so the locked final year remains untouched during model selection.
- **Report both.** The final time split estimates next-year predictive performance; the grouped check tests whether the method transfers to districts absent from its training folds. Neither estimates a causal funding effect.

### Leakage traps

- Using last year's proficiency as a feature makes accuracy look excellent and tells you nothing about funding. Train one model with it and one without, and be clear which is which.
- Fitting a scaler or imputer on all rows before splitting leaks test information. Put preprocessing inside a scikit-learn `Pipeline`.
- Computing a test-year z-score target from all districts' observed scores leaks the outcome distribution into evaluation. Train and score on the original rate within a consistent assessment era, or use a transformation fitted solely on training years.
- Graduation rate, absenteeism, and proficiency are all outcomes. Do not use one to predict another in the main model.
- Features computed with future data, such as a 3-year average centered on the current year, leak. Use trailing windows only.

### Outcome prediction, step by step

1. Pick one primary target: the district percentage of tested grades 3–8 students meeting or exceeding NJSLA mathematics expectations, in its original 0–100 scale. Aggregate grades with tested-count weights where needed. Keep this distinct from the federally adjusted proficiency rate described in the [2024–25 reference guide](https://www.nj.gov/education/spr/resources/doc/SPR_ReferenceGuide.pdf). Districts without grades 3–8 remain in the funding database but are not eligible for this outcome model. Add other targets only after this one is evaluated.
2. Baseline 0: predict the training-set mean. Baseline 1: linear regression on percent low-income alone. The full model should beat both on the final year.
3. Fit Ridge regression on all features. Record metrics.
4. If Ridge improves on the baselines, fit LightGBM with early stopping on the validation year. Keep tuning modest and record all trials.
5. Evaluate once on the locked final year. Do not tune after looking at this number.
6. Explain the selected model: report standardized Ridge coefficients for Ridge, or SHAP values for LightGBM. Produce a global summary and a district-level explanation where the method supports it.
7. Write predictions for eligible district-years to `analytics.prediction`, with the model run and whether each value was out of sample.

### Expected-versus-actual

- The residual, actual minus predicted, measures a gap relative to this model's measured inputs. It does not measure school quality or the effect of funding.
- Use predictions made out of fold, so each district's residual comes from a model that did not train on that row.
- Check that residuals persist. If a district is above expectation three years running, that is a signal. If it flips every year, it is noise.
- Present these as districts worth a closer look, with uncertainty and missing-context caveats, not as a ranking of good and bad districts.

### Peer clustering

1. Use only context features: size, student need, wealth, grade span. Leave out outcomes and spending, so that peers are defined by circumstances.
2. Standardize features, then run K-Means for k from 4 to 12.
3. Choose k using silhouette score and whether the clusters make sense when you read the district names.
4. Name each cluster in plain words, for example "large high-need urban" or "small affluent suburban".
5. Compare against NJDOE's older District Factor Groups as a sanity check.

### Anomaly detection

- Run Isolation Forest on spending composition and year-over-year changes.
- Review the top flags by hand. Many will be data errors, which makes this a second validation tool.
- Keep the ones that survive review and show them on the dashboard with the reason.

### Experiment tracking

Every training run inserts a row into `analytics.model_run` with the git commit, features used, parameters, training years, and metrics. Save model files under `models/<run_id>/`. This gives you the results table for the report without extra work.

## 10. Funding formula simulator

The simulator estimates equalization aid under selected parameters and compares each scenario with the same engine's current-law baseline. Its district-level maps show who gains or loses under the modeled change and inform the SFRA policy memo.

### How the formula works

The core of the School Funding Reform Act is one subtraction, described in NJDOE's [State Aid 101](https://www.nj.gov/education/schoolfinance/schoolfunding/docs/State-Aid-101-Part-I_Adequacy.pdf) series:

```latex
\text{Equalization Aid} = \max\left(0,\ \text{Adequacy Budget} - \text{Local Fair Share}\right)
```

- **Adequacy budget.** What it should cost to educate the district's students. It starts from a base per-pupil amount and adds weights for grade level, low-income students, English learners, and special education. The weights stack.
- **Local fair share.** What the community is expected to raise, based on the district's property value and income.
- **Categorical aid.** Special education, security, and transportation aid, which districts receive regardless of wealth.

### Parameters for the baseline fiscal year

The [FY2027 legislative budget analysis](https://pub.njleg.state.nj.us/publications/budget/governors-budget/2027/doe_analysis_2027.pdf) gives a **$15,508 unweighted K–12 base per pupil** for 2026–27. The $12,451 figure in the older [FY2026 Educational Adequacy Report](https://www.nj.gov/education/stateaid/docs/ear/EAR2026.pdf) is its *FY2023 recommendation*, not the FY2027 base. Grade, student-need, and vocational weights must be transcribed from the applicable fiscal-year source, each with a page reference; do not combine an old weight table with the FY2027 base without confirming it was retained.

### A simplified adequacy calculation

This is my working outline of the calculation. Confirm each term against the statute (N.J.S.A. 18A:7F-43 onward) and the Adequacy Report before coding it.

1. Multiply enrollment in each grade band by its grade weight to get grade-weighted enrollment.
2. Base cost = base amount × grade-weighted enrollment.
3. At-risk cost = base amount × at-risk weight × grade-weighted count of low-income students.
4. English learner cost and combination cost follow the same pattern with their weights.
5. Add the special education and speech portions that the formula places inside the adequacy budget.
6. Multiply by the district's geographic cost adjustment.
7. Local fair share combines property value and income, each times a statewide multiplier.
8. Equalization aid is the adequacy budget minus local fair share, floored at zero.

### Why simulated aid will not equal actual aid

Three things separate the core formula from the checks districts receive:

- **Caps.** For fiscal 2027 the state [capped aid increases at 6% and decreases at 3%](https://www.njsba.org/wp-content/uploads/2026/03/NJSBA-FY2027-Budget-Testimony.pdf) of the prior year's aid.
- **Non-formula aid.** Categories such as adjustment aid and stabilization aid sit outside the core calculation.
- **Inputs you may not have.** The exact wealth figures and multipliers the state uses are not all in the public summary files.

**Input gate:** Obtain local-share inputs, prior-year aid, and applicable adjustments for one fiscal year, then check the current-law baseline against published district equalization aid. If key inputs are unavailable, show adequacy-budget sensitivity only and label it accordingly; do not publish district aid forecasts.

### How to validate it anyway

- **Unit tests on worked examples.** NJSBA's [School Finance 101](https://www.njsba.org/news-information/parent-connections/school-finance-101/) walks through sample calculations. Reproduce them exactly.
- **District error.** Compare simulated current-law equalization aid with published aid in dollars per student. Report median absolute error, the share of districts with large errors, and a scatter plot; correlation alone can hide major dollar errors.
- **Known zero-aid districts.** Wealthy districts that receive no equalization aid should come out at or near zero.
- **Statewide total.** Report the percent difference between the simulated and published equalization-aid totals for the same fiscal year and district scope.

### Design

- Write the engine as pure functions: parameters and a district table in, a table of aid components out. No database calls inside it.
- Vectorize with pandas or NumPy so all districts compute in well under a second. The dashboard needs this to feel instant.
- A `Scenario` object holds the base amount, every weight, optional caps, and a name.
- Always compute two scenarios, the documented baseline and the user's version, and return the difference per district. Label outputs as modeled equalization aid; do not substitute them for total state aid.
- A fixed-budget toggle is an optional hypothetical allocation rule. If offered, label proportional scaling as a modeling choice rather than part of the statutory formula.

### What the user can change

- Base per-pupil amount
- At-risk, English learner, and combination weights
- Grade-level weights
- Cap percentages only after a separate total-aid calculation, including prior-year aid and non-equalization components, has been validated; caps do not apply to equalization aid alone
- Fixed total budget, on or off, as a clearly labeled hypothetical extension

### What the simulator shows

- A map of the estimated change in equalization aid per pupil
- Winners and losers by poverty quintile and by county
- Modeled change in the statewide equalization-aid total
- A sortable table of districts with complete inputs, with baseline, scenario, difference, and a warning where baseline error is large

## 11. Backend API

The API is a thin read layer over the database plus one compute endpoint for the simulator. It never trains models and never parses files.

### Structure

```text
src/observatory/api/
  main.py          # app creation, CORS, router registration
  deps.py          # database session dependency
  schemas.py       # Pydantic response and request models
  routers/
    districts.py
    metrics.py
    map.py
    peers.py
    models.py
    simulate.py
  queries/         # SQL text, one function per query
```

### Endpoints

| Method and path | Returns |
| --- | --- |
| `GET /api/meta` | Available years, metrics with labels and units, data freshness |
| `GET /api/districts` | All districts with id, name, county, type, cluster |
| `GET /api/districts/{id}` | Profile: latest values for every headline metric |
| `GET /api/districts/{id}/timeseries?metrics=` | Yearly values for the requested metrics |
| `GET /api/districts/{id}/peers` | Districts in the same cluster with key metrics |
| `GET /api/districts/{id}/explain` | Predicted and actual outcome, with Ridge coefficients or SHAP contributions for the selected model |
| `GET /api/map?metric=&year=` | District id and value pairs for coloring the map |
| `GET /api/geo/districts` | Boundary GeoJSON, served once and cached |
| `GET /api/rankings?metric=&year=&group=` | Sorted list within the state, a county, or a cluster |
| `GET /api/scatter?x=&y=&year=` | Two metrics per district for scatter plots |
| `GET /api/anomalies?year=` (extension) | Flagged district-years with reasons if anomaly detection is built |
| `GET /api/models` | Model runs with metrics |
| `POST /api/simulate` | Per-district aid under a submitted scenario, with summary totals |

### Rules

- Define a Pydantic model for every response. FastAPI then generates a documentation page at `/docs`, which you can show in the demo.
- Use parameterized SQL only. Never build a query by joining strings with user input.
- Whitelist metric names against the `meta` list. A metric name maps to a column through a dictionary, never directly.
- Read from `v_district_year` and the analytics tables. If an endpoint needs a five-table join, make a view for it.
- Return NULL for missing or suppressed values, with a `suppressed` flag, and let the frontend decide how to show them.
- Cache responses that only change on reload (`meta`, `geo`, `map`) in memory with an expiry.
- Load district inputs for the simulator once at startup so each simulation is pure computation.
- Return clear 404 and 422 errors with a message the frontend can display.
- Allow the dashboard's origin through CORS during development.

## 12. Frontend and visualization

The first release has a statewide map, district profile, and simulator page, plus a short Methods page. Compare and Explore are extensions. Build the map first because it proves the chain from raw file to pixel.

### Pages

| Page | What the user sees | Main components |
| --- | --- | --- |
| Statewide map | New Jersey colored by a chosen metric, with a year slider | Map, metric picker, year slider, legend, hover card |
| District profile | One district's numbers, trends, and how it compares | Headline tiles, trend lines, aid breakdown, expected-versus-actual panel |
| Compare (extension) | A district against its peer cluster or hand-picked districts | Peer table, small-multiple trend charts, scatter with the district highlighted |
| Explore (extension) | Any two metrics against each other across all districts | Scatter plot with filters, rankings table |
| Simulator | Formula sliders with live results | Sliders, before-and-after maps, winners and losers chart, results table |

Add a short Methods page that states the data sources, the years covered, and the limits from section 1.

### Frontend structure

```text
web/src/
  api/          # typed fetch functions and TanStack Query hooks
  components/   # Map, Legend, YearSlider, MetricPicker, charts
  pages/        # one folder per page
  lib/          # formatters, color scales, metric definitions
  styles/
```

### Building the map

1. Load the boundary GeoJSON once and add it to MapLibre as a source.
2. Fetch values for the chosen metric and year, then attach them to features with `setFeatureState`. Changing the year then updates colors without reloading shapes.
3. Color with a quantile or fixed-break scale, five to seven classes.
4. On hover, show the district name, value, and rank. On click, go to the profile page.
5. Draw districts with no data in a neutral gray with a hatch pattern, and say so in the legend.

### Visualization rules

- **Color.** Use a single-hue sequential scale for amounts such as spending. Use a diverging scale with a neutral midpoint for changes and for expected-versus-actual. Check every palette with a colorblindness simulator.
- **Per-pupil by default.** Raw totals mostly show which districts are big.
- **Label units everywhere.** State whether dollars are nominal or constant, and the base year.
- **Show uncertainty and gaps.** Break trend lines at 2020 where no test data exists, and mark changes of test.
- **One message per chart.** Give each chart a title that states the finding, not the variable names.
- **Consistent formatting.** One function each for dollars, percents, and counts, used across the app.
- **Accessible.** Keyboard navigation for controls, text alternatives for charts, and sufficient contrast. A data table view beside each chart covers most of this.

### Charts to build

- Trend lines with the state average and peer average as reference lines
- A stacked bar of aid by category over time
- A scatter of outcomes against student need, with the fitted expectation line and the selected district highlighted
- A model explanation: Ridge coefficients or SHAP contributions, depending on the selected model
- A dot plot of the district within its peer cluster for each metric
- A bar chart of simulated aid change by poverty quintile

### Order of work

1. App shell with routing and a working call to `/api/meta`
2. Map page with one metric and one year
3. Year slider and metric picker
4. District profile with trends
5. Simulator page with validated baseline and visible assumptions
6. Compare and Explore pages if time remains
7. Loading states, empty states, error messages, and responsive layout

## 13. Testing strategy

Tests answer the assignment's question "How will you test your implementation?" and they are how you keep AI-written code honest. Aim for the six layers below.

| Layer | Tool | What it covers | Rough count |
| --- | --- | --- | --- |
| Parser unit tests | pytest | Each parser against a small fixture file with hand-typed expected values | 3 to 5 per parser |
| Cleaning unit tests | pytest | Suppression symbols, code padding, year conversion, money parsing | 20 to 30 |
| Data tests | pytest against the loaded database | Everything in section 7 | 40 to 60 |
| Simulator tests | pytest | Worked examples, zero-aid cases, baseline identity, parameter changes, and comparison with published aid | Core cases first; add cap and fixed-budget tests only if those extensions are built |
| API tests | pytest with FastAPI's test client | Status codes, response shapes, bad input handling | 2 to 3 per endpoint |
| End-to-end tests | Playwright | Map loads, slider changes colors, profile opens, simulator updates | 6 to 10 |

### Practices

- **Fixtures are real.** Cut the first 20 rows from an actual NJDOE file. Do not invent test data, because invented data has none of the quirks.
- **Expected values are typed by a person.** If Claude Code writes both the parser and the expected output, the test only proves the code agrees with itself.
- **Property checks for the simulator.** In an uncapped, non-fixed-budget calculation with other inputs held constant, raising the at-risk weight must not lower the affected district's computed adequacy budget. Setting all parameters to the baseline must give a zero scenario difference.
- **ML tests check behavior; the evaluation reports accuracy.** Confirm no final-year rows or target-year outcome aggregates reach preprocessing or training, and that predictions exist for every eligible test district. Compare RMSE with the baselines in the locked-year evaluation report.
- **A test database.** Run data and API tests against a separate database loaded with two years of data, so the suite finishes in under a minute.
- **CI on every push.** Lint, type check, unit tests, and API tests run in GitHub Actions. Data tests on the full database run locally before each milestone.
- **Every bug gets a test.** When you find a wrong number, write the test that would have caught it before fixing it.

## 14. Building with Claude Code

Claude Code can write and debug nearly all of this if you give it small tasks, a way to check each one, and written context. You stay responsible for deciding what correct means.

### Set up the context once

Create a `CLAUDE.md` file at the repository root. Claude Code reads it at the start of every session. Put in it:

- A three-sentence description of the project
- The repository layout from section 3
- The commands: how to run tests, lint, migrations, and each pipeline step
- Conventions: the `school_year` rule, codes as text, money as NUMERIC, never join on names
- Hard rules: never edit files in `data/raw`, never loosen a validation check without asking, never invent expected values in tests
- A pointer to `docs/decisions.md` and `docs/data_dictionary.md`

### The working loop

1. **You** state one task with its acceptance check. Example: "Write the parser for the 2024 district Performance Report enrollment sheet. It passes when `tests/unit/test_spr_enrollment.py` passes and row count equals the number of districts in the file."
2. **Claude Code** plans, writes the code, runs the tests, and fixes failures.
3. **You** read the diff, run it yourself, and check a few output values against the source.
4. Commit. One task, one commit.

### Task sizes that work

- One parser for one source and era
- One group of related tables with their migration
- One view with its query tests
- One API router
- One page or one chart component

Tasks that fail: "build the ingestion pipeline", "make the dashboard", or anything without a check.

### Prompts that help

- Ask for a plan before code on anything touching more than two files, and correct the plan first.
- Paste the real column headers and five sample rows when asking for a parser. Do not let it guess the layout.
- Ask it to list its assumptions at the end of each task. Wrong assumptions are easier to spot in a list than in code.
- When a number looks wrong, ask it to trace that one value from the raw file through each stage and print it at every step.
- Ask for a review pass in a fresh session: "Review this module for silent data errors: joins that could drop or duplicate rows, type coercions, off-by-one years."

### What you must do yourself

- Open every source file and understand its layout before delegating its parser
- Type the spot-check values in section 7
- Research and record district mergers in the crosswalk
- Enter formula parameters from the Adequacy Reports
- Decide scope questions and write them in `decisions.md`
- Read every chart and ask whether the result is plausible

### Course rules

- Check the CS 210 syllabus for its policy on AI tools before you start, and follow whatever disclosure it requires.
- Keep your commit history. It shows the project was built step by step.
- Be able to explain every part. A good test: for any file, can you say what it does and why it is written that way, without opening it?

## 15. Build order and milestones

Build a thin version of the whole system first, using one source and one year, then widen it. A working map with one metric in the first week beats a perfect schema with nothing on screen.

The phase estimates total about 35 focused working days. Treat phases 0–6 plus a basic map, profile, and simulator as the core deliverable. Data before 2016, extra dashboard pages, and anomaly detection are extensions. Scale the plan to the actual deadline and use the cut list in section 17 if time is short.

| Phase | Work | Days | Exit criteria |
| --- | --- | --- | --- |
| 0. Setup | Repository, Docker, Makefile, CI, `CLAUDE.md` | 1 | `make up`, `make migrate`, and `make test` all run |
| 1. Thin slice | Fall Enrollment for one year: parse, load, one API endpoint, map colored by enrollment | 3 | A real number from a raw file appears on the map |
| 2. Core schema | District, source, enrollment, aid, spending, outcome tables; crosswalk and migrations | 2 | Core schema supports one district-year view and an ER diagram |
| 3. Recent-year ingestion | Aid, enrollment, and outcomes through 2025, plus audited spending available through 2024 | 5 | Coverage and hand checks pass for the model years |
| 4. History | Extend core sources toward 2016, documenting code changes and test-era breaks | 5 | Coverage grid and published totals reconcile for loaded years |
| 5. Analysis | District-year view, feature set, exploratory charts, report queries | 3 | Core charts and named SQL queries are reproducible |
| 6. Models | One outcome target, out-of-sample residuals, peer clusters | 4 | Locked-year result beats both baselines, or the failure is reported honestly |
| 7. Simulator | Verify inputs first, then build the formula engine and scenario endpoint | 3 | Worked examples and district-level baseline error are reported; use sensitivity-only scope if inputs are incomplete |
| 8. API and dashboard | Map, profile, and scenario pages first; compare and explore pages if time remains | 6 | Core questions work from a fresh clone |
| 9. Polish and write-up | End-to-end tests, README, report, demo rehearsal | 3 | Someone else can run it from the README alone |

### Dependencies

- The outcome model needs enough years with a comparable target and matched context data, but does not need every historical source loaded.
- The simulator depends on verified local-share and formula inputs. Run its input audit during phase 3; decide between district-level aid scenarios and adequacy-budget sensitivity before building the engine.
- Dashboard pages can be built against the recent-year core dataset while older history is still loading.

### Weekly habit

- Start each week by running `make all` from a clean database. If it breaks, fix that before adding anything.
- End each week by updating `decisions.md` and the coverage grid.

## 16. Course deliverables

The supplied assignment requires a two-page, typed, single-spaced **PDF proposal** with the project title and the full names of all group members. One group member submits it. This build guide is background material, not the submission document. Check Canvas for the final project's separate report and demo requirements.

### Proposal, section by section

| Proposal section | What to write |
| --- | --- |
| Project definition | NJDOE publishes district aid, spending, and outcome figures separately. The project asks how aid and outcomes compare among broadly similar districts and how selected formula changes would redistribute modeled aid. |
| Importance | Roughly $12 billion in K–12 formula aid is distributed each year, while one-year rule changes make district-level trade-offs hard to understand. |
| Relation to CS 210 | Relational schema and SQL, a full cleaning pipeline, analysis and visualization, and supervised and unsupervised ML. |
| Novelty | Integrates NJDOE's existing district releases with measured peer comparisons and user-defined formula scenarios; it does not claim the district aid figures are otherwise unavailable. |
| Related work | NJDOE's State Aid Summaries and planned transparency dashboard, plus Education Law Center and NJPP analyses; explain specifically what this project's interactive comparisons add. |
| Data | Four core NJDOE sources, the Educational Adequacy Reports for formula parameters, and optional Census enrichment, with URLs and the intended year range. |
| SQL storage | The three-schema design in section 5, with table count and example queries. |
| Data science techniques | Parsing multi-era files, crosswalks, suppression handling, inflation adjustment, feature engineering, choropleth maps. |
| ML algorithms | Ridge regression, optionally LightGBM if it improves validation results, and K-Means; residuals and SHAP explanations are analyses of the fitted model. Isolation Forest is an extension. |
| Implementation steps | The phases in section 15. |
| Testing | The six layers in section 13. |
| Evaluation | The metrics below. |

### Evaluation metrics to commit to

- **Data quality.** Source-row totals within a documented tolerance for every loaded year and included district type, plus 100% of hand spot checks matching. Compare statewide totals only where scopes agree.
- **Model.** Lower RMSE than both baselines on the locked comparable year, with R² and the eligible district count reported. Report poor performance rather than changing the test split afterward.
- **Clustering.** Silhouette score, plus a plain-language description of each cluster.
- **Simulator.** Worked examples reproduced, median absolute error in aid per student, and statewide percent difference against published equalization aid for the baseline year. If required inputs are unavailable, report adequacy-budget sensitivity only.
- **System and usability.** Pipeline runs end to end from one command, core dashboard pages load in under two seconds, and three test users complete the three district tasks with correctness and time recorded.

### Final report outline

1. Problem and motivation
2. Data sources and coverage grid
3. Schema, with the ER diagram
4. Cleaning decisions, drawn from `decisions.md`
5. Validation results
6. Analysis findings, with five or six charts
7. Models: setup, metrics, what drives predictions
8. Simulator: method, validation, two example scenarios
9. Limits: correlation not causation, formula versus actual aid, test changes
10. What you would do next

### Demo script, about five minutes

1. Open the map and drag the year slider across the loaded aid years.
2. Click a district, for example New Brunswick, and show its trends against peers.
3. Show the expected-versus-actual panel and explain the chosen model's coefficients or SHAP chart in a sentence.
4. Open the simulator, raise the at-risk weight, and watch the map change.
5. Show one SQL query and its result, then the validation report passing.
6. Close with the limits slide.

## 17. Risks and cut list

The biggest risk is running out of time in ingestion, because every later phase waits on it. Decide now what you will drop, so you cut on purpose.

### Risks

| Risk | Likelihood | What to do |
| --- | --- | --- |
| Older files have layouts that take days to parse | High | Start from the newest year and work back. Stop at the year where cost exceeds value. |
| District code changes cause silent bad joins | High | Build the crosswalk early and enforce the one-match rule from section 6. |
| State aid history exists only as PDF for some years | Medium | Check in the first week. Extract tables with `pdfplumber` or shorten the aid history. |
| Wealth or local-share inputs for the simulator are unavailable | Medium | Present adequacy-budget sensitivity only; do not convert an estimated or fixed local share into a claimed aid forecast. |
| Model shows little effect of funding | Medium | That is a valid finding. Report it with the confounding explanation. |
| Proficiency is not comparable across test changes | Certain | Restrict the predictive target to comparable years and mark breaks on descriptive charts. Never standardize the held-out target using its actual statewide outcomes. |
| Dashboard work expands to fill all remaining time | High | Finish the map, profile, and scenario pages before adding compare and explore pages. |
| Course policy limits AI assistance | Unknown | Read the syllabus and ask the instructor before starting. |

### Cut list, in the order to cut

1. Anomaly detection; peer clustering and the outcome model already satisfy the ML requirement.
2. Explore and extra comparison pages; the map and district profile carry the core analysis.
3. Caps and fixed-budget options in the simulator; they need additional, separately validated assumptions.
4. Census enrichment if NJDOE's own student-need measures are sufficient.
5. Older years before 2016 and any incompatible test era.
6. School-level data; keep the core at district level.
7. Broad end-to-end browser tests, keeping the data, model-split, simulator, and API checks.

### Do not cut

- The validation suite and hand spot checks
- The time-based train and test split
- The limits section of the report

## Sources

- [NJ School Performance Reports: downloadable data](https://www.nj.gov/education/spr/download/) and [FAQ](https://www.nj.gov/education/spr/resources/doc/SPR_FAQs.pdf)
- [NJ School Performance Reports: archived data, 2011-12 to 2014-15](https://www.nj.gov/education/spr/download/archive/)
- [NJDOE State Aid Summaries](https://nj.gov/education/stateaid)
- [FY2024 K-12 State School Aid, District Details](https://www.nj.gov/education/stateaid/2324/FY24%20GBM%20District%20Details.pdf)
- [Taxpayers' Guide to Education Spending](https://www.nj.gov/education/guide/) and the [2025 release](https://www.nj.gov/education/news/2025/MurphyAdministrationAnnounces2025TaxpayersGuideToEducationSpending.pdf)
- [NJDOE Fall Enrollment Reports](https://www.nj.gov/education/doedata/enr)
- [NJDOE State Aid 101: Adequacy](https://www.nj.gov/education/schoolfinance/schoolfunding/docs/State-Aid-101-Part-I_Adequacy.pdf)
- [NJDOE school funding modernization project](https://www.nj.gov/education/schoolfinance/schoolfunding/docs/NJ_School_Funding_Modernization_Project.pdf)
- [FY2027 legislative budget analysis, including the $15,508 K–12 base](https://pub.njleg.state.nj.us/publications/budget/governors-budget/2027/doe_analysis_2027.pdf)
- [FY2026 Educational Adequacy Report, including historical base amounts](https://www.nj.gov/education/stateaid/docs/ear/EAR2026.pdf)
- [NJDOE release of the 2024–25 School Performance Reports](https://www.nj.gov/education/sleds/sledsnews/spr-public-release-may-2026.shtml)
- [NJDOE 2024–25 School Performance Reports reference guide](https://www.nj.gov/education/spr/resources/doc/SPR_ReferenceGuide.pdf)
- [Education Law Center analysis of the final FY2027 budget](https://edlawcenter.org/school-funding-in-the-final-fy27-state-budget-and-where-nj-goes-from-here/)
- [NJPP, Unlocking Academic Success (Sept 2023)](https://www.njpp.org/wp-content/uploads/2023/09/NJPP-Report-Sept-2023-Unlocking-Academic-Success-Revitalizing-New-Jerseys-School-Funding-Formula-for-Student-Achievement.pdf)
- [NJSBA, School Finance 101](https://www.njsba.org/news-information/parent-connections/school-finance-101/)
- [NJPSA, Understanding the Mechanics of School Funding](https://njpsa.org/understanding-the-mechanics-of-school-funding/)
- [NJSBA FY2027 budget testimony](https://www.njsba.org/wp-content/uploads/2026/03/NJSBA-FY2027-Budget-Testimony.pdf)
- [NJGIN open data portal](https://njogis-newjersey.opendata.arcgis.com/)

The 2023–24 statewide enrollment and spending references, FY2027 base amount, 2024–25 report release, and the two school-funding PDFs above were checked against their linked pages on Nov 18, 2026. File layouts, district-level formula inputs, and assessment comparability still require verification from downloaded source files before implementation.
