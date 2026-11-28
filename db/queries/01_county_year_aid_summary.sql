-- JOIN + GROUP BY + HAVING: county/year aid-per-pupil summary, counties with
-- at least 5 regular operating districts reporting that year.
--
-- district_count must describe the records actually averaged, not every
-- regular_operating district in the county: v.aid_per_pupil is NULL for a
-- district with no aid record (v.has_aid_record = FALSE), and AVG() silently
-- skips NULLs. COUNT(*) without the has_aid_record filter would therefore
-- overcount relative to what AVG/MIN/MAX actually summarize (e.g. county 21
-- has 10 regular_operating districts but only 9 have an aid record -- the
-- mean below is over those 9, and district_count must say 9, not 10).
SELECT
    d.county_code,
    v.school_year,
    COUNT(*) AS district_count,
    ROUND(AVG(v.aid_per_pupil), 2) AS mean_aid_per_pupil,
    ROUND(MIN(v.aid_per_pupil), 2) AS min_aid_per_pupil,
    ROUND(MAX(v.aid_per_pupil), 2) AS max_aid_per_pupil
FROM v_aid_per_pupil v
JOIN district d
    ON d.district_code = v.district_code
WHERE d.district_type = 'regular_operating'
    AND v.has_aid_record
GROUP BY d.county_code, v.school_year
HAVING COUNT(*) >= 5
ORDER BY v.school_year, d.county_code;
