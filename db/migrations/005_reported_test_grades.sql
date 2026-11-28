-- Preserve the exact set of reported math grades for grade-mix adjustment.
-- A row exists for a reported grade even when its rate is suppressed.
CREATE OR REPLACE VIEW v_cohort_eligibility AS
WITH grade_rows AS (
    SELECT district_code, school_year, grade, parsed_rate, valid_scores,
        (parsed_rate IS NOT NULL AND valid_scores IS NOT NULL AND valid_scores > 0) AS is_observed
    FROM assessment_math_grade
    WHERE subgroup = 'All Students'
),
coverage AS (
    SELECT
        district_code,
        school_year,
        COUNT(*) FILTER (WHERE is_observed) AS grades_observed,
        COUNT(*) AS grades_reported,
        STRING_AGG(grade::text, ',' ORDER BY grade) AS reported_test_grade_pattern,
        SUM(valid_scores) FILTER (WHERE is_observed) AS total_valid_scores,
        SUM(parsed_rate * valid_scores) FILTER (WHERE is_observed)
            / NULLIF(SUM(valid_scores) FILTER (WHERE is_observed), 0) AS weighted_math_rate
    FROM grade_rows
    GROUP BY district_code, school_year
)
SELECT
    c.district_code,
    c.school_year,
    d.district_type,
    d.type_verified,
    c.grades_observed,
    c.grades_reported,
    (c.grades_observed::numeric / NULLIF(c.grades_reported, 0)) AS observed_grade_share,
    c.total_valid_scores,
    c.weighted_math_rate,
    (c.grades_reported > 0 AND c.grades_observed = c.grades_reported) AS complete_grade_district,
    (d.type_verified AND d.district_type = 'regular_operating') AS is_verified_regular_operating,
    c.reported_test_grade_pattern
FROM coverage c
JOIN district d ON d.district_code = c.district_code;
