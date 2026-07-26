-- 1. Count all AACT candidate trials
SELECT COUNT(*) AS candidate_trials
FROM trials;

-- 2. Count candidate trials with posted results
SELECT COUNT(*) AS trials_with_results
FROM trials
WHERE results_posted = 1;

-- 3. Count downloaded ClinicalTrials.gov records
SELECT COUNT(*) AS ctgov_records
FROM ctgov_records;

-- 4. Count API records with posted results
SELECT COUNT(*) AS ctgov_records_with_results
FROM ctgov_records
WHERE has_results = 1;

-- 5. Check for duplicate ClinicalTrials.gov records
-- Expected result: no rows
SELECT
    nct_id,
    COUNT(*) AS record_count
FROM ctgov_records
GROUP BY nct_id
HAVING COUNT(*) > 1;

-- 6. Find trials with posted results that have not been downloaded
-- Expected result: no rows
SELECT
    t.nct_id,
    t.brief_title
FROM trials AS t
LEFT JOIN ctgov_records AS c
    ON t.nct_id = c.nct_id
WHERE t.results_posted = 1
  AND c.nct_id IS NULL
ORDER BY t.nct_id;

-- 7. Find inconsistent result-status values between AACT and the API
-- Expected result: no rows
SELECT
    t.nct_id,
    t.results_posted,
    c.has_results
FROM trials AS t
JOIN ctgov_records AS c
    ON t.nct_id = c.nct_id
WHERE t.results_posted != c.has_results
ORDER BY t.nct_id;


-- 8. Count studies by reported sex/gender measure type
WITH measure_flags AS (
    SELECT
        c.nct_id,
        MAX(
            CASE
                WHEN json_extract(m.value, '$.title') = 'Sex: Female, Male'
                THEN 1 ELSE 0
            END
        ) AS has_standard_sex,
        MAX(
            CASE
                WHEN json_extract(m.value, '$.title') = 'Sex/Gender, Customized'
                THEN 1 ELSE 0
            END
        ) AS has_customized_sex
    FROM ctgov_records AS c
    LEFT JOIN json_each(
        c.raw_json,
        '$.resultsSection.baselineCharacteristicsModule.measures'
    ) AS m
    WHERE c.has_results = 1
    GROUP BY c.nct_id
)
SELECT
    CASE
        WHEN has_standard_sex = 1 AND has_customized_sex = 1
            THEN 'both'
        WHEN has_standard_sex = 1
            THEN 'standard_only'
        WHEN has_customized_sex = 1
            THEN 'customized_only'
        ELSE 'neither'
    END AS measure_type,
    COUNT(*) AS study_count
FROM measure_flags
GROUP BY measure_type
ORDER BY measure_type;


-- 9. Find studies with multiple standard sex measures
SELECT
    c.nct_id,
    t.brief_title,
    COUNT(*) AS standard_sex_measure_count
FROM ctgov_records AS c
JOIN trials AS t
    ON t.nct_id = c.nct_id
JOIN json_each(
    c.raw_json,
    '$.resultsSection.baselineCharacteristicsModule.measures'
) AS m
WHERE c.has_results = 1
  AND json_extract(m.value, '$.title') = 'Sex: Female, Male'
GROUP BY c.nct_id, t.brief_title
HAVING COUNT(*) > 1
ORDER BY c.nct_id;


-- 10. Count demographic records by extraction status
SELECT
    extraction_status,
    COUNT(*) AS study_count
FROM trial_demographics
GROUP BY extraction_status
ORDER BY extraction_status;


-- 11. Check extracted demographic values
-- Expected result: no rows
SELECT
    nct_id,
    female_count,
    male_count,
    sex_total,
    female_proportion
FROM trial_demographics
WHERE extraction_status = 'extracted'
  AND (
      female_count < 0
      OR male_count < 0
      OR sex_total != female_count + male_count
      OR sex_total <= 0
      OR female_proportion < 0
      OR female_proportion > 1
  );


-- 12. Check the female proportion calculation
-- Expected result: no rows
SELECT
    nct_id,
    female_proportion,
    CAST(female_count AS REAL) / sex_total AS expected_proportion
FROM trial_demographics
WHERE extraction_status = 'extracted'
  AND ABS(
      female_proportion
      - CAST(female_count AS REAL) / sex_total
  ) > 0.000001;


-- 13. Check that review records have no calculated proportions
-- Expected result: no rows
SELECT
    nct_id,
    extraction_status,
    female_proportion
FROM trial_demographics
WHERE extraction_status LIKE 'needs_review%'
  AND female_proportion IS NOT NULL;


-- 14. Summarize extracted female representation
SELECT
    COUNT(*) AS extracted_studies,
    ROUND(AVG(female_proportion), 3) AS mean_female_proportion,
    ROUND(MIN(female_proportion), 3) AS minimum_female_proportion,
    ROUND(MAX(female_proportion), 3) AS maximum_female_proportion
FROM trial_demographics
WHERE extraction_status = 'extracted';


-- 15. Count extracted trial context records
SELECT COUNT(*) AS trial_context_records
FROM trial_context;


-- 16. Check missing context fields
SELECT
    COUNT(*) AS total_trials,
    SUM(start_year IS NULL) AS missing_start_year,
    SUM(eligibility_sex IS NULL) AS missing_eligibility_sex,
    SUM(minimum_age IS NULL) AS missing_minimum_age,
    SUM(maximum_age IS NULL) AS missing_maximum_age,
    SUM(healthy_volunteers IS NULL) AS missing_healthy_volunteers
FROM trial_context;


-- 17. Count trials by number of countries
WITH country_counts AS (
    SELECT
        tc.nct_id,
        COUNT(c.country) AS country_count
    FROM trial_context AS tc
    LEFT JOIN trial_countries AS c
        ON c.nct_id = tc.nct_id
    GROUP BY tc.nct_id
)
SELECT
    CASE
        WHEN country_count = 0 THEN 'no_country'
        WHEN country_count = 1 THEN 'single_country'
        ELSE 'multiple_countries'
    END AS country_scope,
    COUNT(*) AS study_count
FROM country_counts
GROUP BY country_scope
ORDER BY country_scope;


-- 18. Show the most common study countries
SELECT
    country,
    COUNT(DISTINCT nct_id) AS study_count
FROM trial_countries
GROUP BY country
ORDER BY study_count DESC, country
LIMIT 20;

-- 19. Count trials by eligible sex
SELECT
    COALESCE(eligibility_sex, 'MISSING') AS eligibility_sex,
    COUNT(*) AS study_count
FROM trial_context
GROUP BY eligibility_sex
ORDER BY study_count DESC;


-- 20. Count trials by country scope and eligible sex
WITH country_counts AS (
    SELECT
        tc.nct_id,
        tc.eligibility_sex,
        COUNT(c.country) AS country_count
    FROM trial_context AS tc
    LEFT JOIN trial_countries AS c
        ON c.nct_id = tc.nct_id
    GROUP BY tc.nct_id, tc.eligibility_sex
)
SELECT
    CASE
        WHEN country_count = 0 THEN 'no_country'
        WHEN country_count = 1 THEN 'single_country'
        ELSE 'multiple_countries'
    END AS country_scope,
    COALESCE(eligibility_sex, 'MISSING') AS eligibility_sex,
    COUNT(*) AS study_count
FROM country_counts
GROUP BY country_scope, eligibility_sex
ORDER BY country_scope, study_count DESC;


-- 21. Count single-country trials by country
SELECT
    c.country,
    COUNT(*) AS study_count
FROM trial_context AS tc
JOIN trial_countries AS c
    ON c.nct_id = tc.nct_id
WHERE (
    SELECT COUNT(*)
    FROM trial_countries AS c2
    WHERE c2.nct_id = tc.nct_id
) = 1
GROUP BY c.country
ORDER BY study_count DESC, c.country;

-- 22. Summarize the initial PPR candidate cohort
WITH single_country_trials AS (
    SELECT
        tc.nct_id,
        tc.start_year,
        MAX(c.country) AS country
    FROM trial_context AS tc
    JOIN trial_countries AS c
        ON c.nct_id = tc.nct_id
    WHERE tc.eligibility_sex = 'ALL'
    GROUP BY tc.nct_id, tc.start_year
    HAVING COUNT(*) = 1
)
SELECT
    COUNT(*) AS candidate_trials,
    SUM(start_year IS NULL) AS missing_start_year,
    MIN(start_year) AS earliest_start_year,
    MAX(start_year) AS latest_start_year
FROM single_country_trials;


-- 23. Summarize PPR candidates by country
WITH single_country_trials AS (
    SELECT
        tc.nct_id,
        tc.start_year,
        MAX(c.country) AS country
    FROM trial_context AS tc
    JOIN trial_countries AS c
        ON c.nct_id = tc.nct_id
    WHERE tc.eligibility_sex = 'ALL'
    GROUP BY tc.nct_id, tc.start_year
    HAVING COUNT(*) = 1
)
SELECT
    country,
    COUNT(*) AS study_count,
    MIN(start_year) AS earliest_start_year,
    MAX(start_year) AS latest_start_year
FROM single_country_trials
GROUP BY country
ORDER BY study_count DESC, country;