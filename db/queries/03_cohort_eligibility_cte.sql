-- CTE with conditional aggregation: grade coverage, valid-score-weighted math
-- rate, and primary-cohort eligibility per district-year.
--
-- Primary cohort = observed-grade weighted proficiency among grade 3-8
-- All Students cells. The frozen rule requires at least 50% of reported
-- grades observed, at least 100 valid scores, and an officially verified
-- regular-operating district (see docs/decisions.md).
--
-- "Reported" means the district has a row at all for that grade in the
-- source (whether or not the cell was suppressed); a K-5 district, for
-- example, reports fewer than 6 grades and that is not a data problem.
-- observed_grade_share and complete_grade_district are therefore computed
-- against grades_reported, not a hardcoded 6 -- dividing by 6 would
-- understate coverage for any district that legitimately does not serve
-- all of grades 3-8.
--
-- A grade counts as "observed" only when it has both a parsed rate AND a
-- positive valid-score count; a parsed rate with zero or NULL valid scores
-- is not a usable observation.
WITH grade_rows AS (
    SELECT
        district_code,
        school_year,
        grade,
        parsed_rate,
        valid_scores,
        (parsed_rate IS NOT NULL AND valid_scores IS NOT NULL AND valid_scores > 0) AS is_observed
    FROM assessment_math_grade
    WHERE subgroup = 'All Students'
),
district_year_coverage AS (
    SELECT
        district_code,
        school_year,
        COUNT(*) FILTER (WHERE is_observed) AS grades_observed,
        COUNT(*) AS grades_reported,
        SUM(valid_scores) FILTER (WHERE is_observed) AS total_valid_scores,
        SUM(parsed_rate * valid_scores) FILTER (WHERE is_observed)
            / NULLIF(SUM(valid_scores) FILTER (WHERE is_observed), 0) AS weighted_math_rate
    FROM grade_rows
    GROUP BY district_code, school_year
)
SELECT
    c.district_code,
    school_year,
    grades_observed,
    grades_reported,
    ROUND(grades_observed::numeric / NULLIF(grades_reported, 0), 3) AS observed_grade_share,
    total_valid_scores,
    ROUND(weighted_math_rate, 3) AS weighted_math_rate,
    (d.type_verified AND d.district_type = 'regular_operating'
        AND grades_observed::numeric / NULLIF(grades_reported, 0) >= 0.50
        AND COALESCE(total_valid_scores, 0) >= 100) AS primary_cohort_eligible,
    (grades_reported > 0 AND grades_observed = grades_reported) AS complete_grade_district
FROM district_year_coverage c
JOIN district d ON d.district_code = c.district_code
ORDER BY school_year, c.district_code;
