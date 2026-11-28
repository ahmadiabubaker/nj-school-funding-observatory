-- Core reporting views. Applied after 001_init.sql once base tables carry rows.

-- Canonical aid publication version per fiscal year. A fiscal year's
-- publication_version is set workbook-wide (e.g. "FY25 GBM Rev" applies to
-- every row in that file), so the choice is made once per fiscal_year, not
-- per district. Priority is explicit and deterministic, not an unordered
-- LIMIT 1: rank versions by (is a "rev" label) first, then alphabetically
-- descending as a tiebreak, and take rank 1. If a fiscal year ever carries
-- two distinct "rev" versions at once, this view still picks one
-- deterministically -- but that is an ambiguous case this rule should not
-- resolve silently; validate_recent_slice.py's canonical_aid_version_check
-- fails the build if it happens, rather than trusting whichever one sorts
-- first here.
CREATE OR REPLACE VIEW v_aid_canonical_version AS
SELECT fiscal_year, publication_version
FROM (
    SELECT
        fiscal_year,
        publication_version,
        ROW_NUMBER() OVER (
            PARTITION BY fiscal_year
            ORDER BY (publication_version ILIKE '%rev%') DESC, publication_version DESC
        ) AS priority_rank
    FROM (SELECT DISTINCT fiscal_year, publication_version FROM state_aid) distinct_versions
) ranked
WHERE priority_rank = 1;

-- Aid per enrolled pupil, district-year grain. total_aid and aid_per_pupil
-- are NULL (not zero) when the district has no aid record at all for that
-- fiscal year, distinct from a district with a reported $0 category sum.
-- has_aid_record distinguishes the two cases explicitly for callers that
-- average across districts (zero-filling a missing record would silently
-- pull county/state averages down -- see docs/decisions.md).
CREATE OR REPLACE VIEW v_aid_per_pupil AS
SELECT
    e.district_code,
    e.school_year,
    e.total_enrollment,
    (COUNT(sa.state_aid_id) > 0) AS has_aid_record,
    SUM(sa.amount) AS total_aid,
    CASE WHEN e.total_enrollment > 0 AND COUNT(sa.state_aid_id) > 0
         THEN SUM(sa.amount) / e.total_enrollment
         ELSE NULL
    END AS aid_per_pupil
FROM enrollment e
LEFT JOIN v_aid_canonical_version v
    ON v.fiscal_year = e.school_year
LEFT JOIN state_aid sa
    ON sa.district_code = e.district_code
    AND sa.fiscal_year = e.school_year
    AND sa.publication_version = v.publication_version
GROUP BY e.district_code, e.school_year, e.total_enrollment;

-- One row per district-year combining enrollment, demographics, that year's
-- state aid, and the PRIOR fiscal year's per-pupil spending. Spending is
-- intentionally lagged one year: docs/project_plan.md's model feature list
-- is "prior-year aid/spending per pupil", and FY2024 spending was loaded
-- specifically to pair with school_year 2025 on that basis. A same-year join
-- would leave spending NULL for every row until a same-year spending file is
-- loaded, which is not the plan. Aid stays same-year here (this view is also
-- used for current-year district profile display); a model-feature query
-- needing lagged aid should join state_aid directly at fiscal_year = school_year - 1.
CREATE OR REPLACE VIEW v_district_year AS
SELECT
    d.district_code,
    d.name AS district_name,
    d.district_type,
    e.school_year,
    e.total_enrollment,
    dem.low_income_pct,
    dem.disability_pct,
    dem.english_learner_pct,
    aid.has_aid_record,
    aid.total_aid,
    sp.per_pupil_amount AS spending_per_pupil_prior_year,
    sp.fiscal_year AS spending_fiscal_year_prior_year
FROM district d
JOIN enrollment e
    ON e.district_code = d.district_code
LEFT JOIN district_demographic dem
    ON dem.district_code = d.district_code AND dem.school_year = e.school_year
LEFT JOIN v_aid_per_pupil aid
    ON aid.district_code = d.district_code AND aid.school_year = e.school_year
LEFT JOIN spending sp
    ON sp.district_code = d.district_code AND sp.fiscal_year = e.school_year - 1;

-- Year-over-year change in total aid per pupil, using LAG over district history.
CREATE OR REPLACE VIEW v_aid_year_over_year AS
SELECT
    district_code,
    school_year,
    aid_per_pupil,
    LAG(aid_per_pupil) OVER (PARTITION BY district_code ORDER BY school_year) AS prior_year_aid_per_pupil,
    aid_per_pupil - LAG(aid_per_pupil) OVER (PARTITION BY district_code ORDER BY school_year) AS aid_per_pupil_change,
    -- Postgres defaults to NULLS FIRST for DESC ordering, which would rank
    -- a district with no aid record (NULL aid_per_pupil) as rank 1 --
    -- appearing to have the HIGHEST aid per pupil in the state. NULLS LAST
    -- makes the absence of a record sort last regardless of direction.
    RANK() OVER (PARTITION BY school_year ORDER BY aid_per_pupil DESC NULLS LAST) AS aid_per_pupil_rank_in_year
FROM v_aid_per_pupil;

-- Peer summary: county/year aid-per-pupil distribution, for comparison
-- charts. Excludes districts with no aid record (has_aid_record = FALSE)
-- from the average rather than zero-filling them.
CREATE OR REPLACE VIEW v_peer_summary AS
SELECT
    d.county_code,
    v.school_year,
    COUNT(*) AS district_count,
    AVG(v.aid_per_pupil) AS mean_aid_per_pupil,
    MIN(v.aid_per_pupil) AS min_aid_per_pupil,
    MAX(v.aid_per_pupil) AS max_aid_per_pupil
FROM v_aid_per_pupil v
JOIN district d ON d.district_code = v.district_code
WHERE v.has_aid_record
GROUP BY d.county_code, v.school_year;
