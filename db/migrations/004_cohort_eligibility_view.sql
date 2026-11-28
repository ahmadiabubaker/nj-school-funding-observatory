-- Additive migration for Task 2 (cohort definition). Builds on the same
-- logic already proven in db/queries/03_cohort_eligibility_cte.sql (grade
-- coverage, valid-score-weighted rate, candidate eligibility flag), now as
-- a reusable view that also requires an OFFICIALLY VERIFIED regular
-- operating district (type_verified = TRUE), not the draft heuristic.
-- Thresholds (50%, 100) are still candidates here -- analysis/cohort.py
-- assesses them on 2019/2022/2023 and docs/decisions.md records the final
-- frozen rule. This view does not freeze anything by itself.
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
    (d.type_verified AND d.district_type = 'regular_operating') AS is_verified_regular_operating
FROM coverage c
JOIN district d ON d.district_code = c.district_code;
