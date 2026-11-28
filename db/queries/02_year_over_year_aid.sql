-- LAG + RANK: district aid-per-pupil change year over year, and rank within year.
SELECT
    district_code,
    school_year,
    ROUND(aid_per_pupil, 2) AS aid_per_pupil,
    ROUND(prior_year_aid_per_pupil, 2) AS prior_year_aid_per_pupil,
    ROUND(aid_per_pupil_change, 2) AS aid_per_pupil_change,
    aid_per_pupil_rank_in_year
FROM v_aid_year_over_year
WHERE prior_year_aid_per_pupil IS NOT NULL
ORDER BY school_year, aid_per_pupil_rank_in_year
LIMIT 50;
