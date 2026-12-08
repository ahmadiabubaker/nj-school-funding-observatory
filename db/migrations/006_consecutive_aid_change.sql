-- Only label a comparison year-over-year when the previous observed row is
-- actually the preceding calendar year. Replaces the original reporting view
-- while preserving its column names and types for callers.
CREATE OR REPLACE VIEW v_aid_year_over_year AS
WITH ranked AS (
    SELECT
        district_code,
        school_year,
        aid_per_pupil,
        LAG(school_year) OVER (PARTITION BY district_code ORDER BY school_year) AS previous_school_year,
        LAG(aid_per_pupil) OVER (PARTITION BY district_code ORDER BY school_year) AS previous_aid_per_pupil,
        RANK() OVER (PARTITION BY school_year ORDER BY aid_per_pupil DESC NULLS LAST) AS aid_per_pupil_rank_in_year
    FROM v_aid_per_pupil
)
SELECT
    district_code,
    school_year,
    aid_per_pupil,
    CASE WHEN previous_school_year = school_year - 1 THEN previous_aid_per_pupil END AS prior_year_aid_per_pupil,
    CASE WHEN previous_school_year = school_year - 1 THEN aid_per_pupil - previous_aid_per_pupil END AS aid_per_pupil_change,
    aid_per_pupil_rank_in_year
FROM ranked;
