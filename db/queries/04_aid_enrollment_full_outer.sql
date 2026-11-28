-- FULL OUTER JOIN: district-year keys present in aid but not enrollment, or
-- enrollment but not aid, for the same school/fiscal year. Flags coverage
-- gaps rather than silently dropping either side.
SELECT
    COALESCE(a.district_code, e.district_code) AS district_code,
    COALESCE(a.fiscal_year, e.school_year) AS year,
    (a.district_code IS NOT NULL) AS has_aid,
    (e.district_code IS NOT NULL) AS has_enrollment
FROM (
    SELECT DISTINCT district_code, fiscal_year FROM state_aid
) a
FULL OUTER JOIN (
    SELECT DISTINCT district_code, school_year FROM enrollment
) e
    ON a.district_code = e.district_code AND a.fiscal_year = e.school_year
WHERE a.district_code IS NULL OR e.district_code IS NULL
ORDER BY year, district_code;
