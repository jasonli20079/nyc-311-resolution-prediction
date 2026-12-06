-- =====================================================================
-- 03_analysis_queries.sql
-- Analysis queries: JOINs, filtering (WHERE / HAVING), GROUP BY,
-- and aggregation (COUNT, AVG, median via PERCENTILE_CONT).
--
-- Each query starts with a "-- name: xxx" line. database/run_queries.py
-- uses that name to save the result as results/sql/xxx.csv.
-- You can also run the whole file directly in psql.
-- =====================================================================

-- name: overall_summary
-- One-row summary of the whole dataset.
SELECT
    COUNT(*)                                                         AS n_requests,
    ROUND(AVG(resolution_hours)::numeric, 2)                         AS avg_hours,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP
           (ORDER BY resolution_hours))::numeric, 2)                 AS median_hours,
    ROUND(100.0 * AVG(over_72_hours::int), 2)                        AS pct_over_72h
FROM service_requests;

-- name: by_complaint_type
-- Average and median resolution time per complaint type (JOIN + GROUP BY).
-- HAVING keeps only types with at least 100 requests so the numbers are stable.
SELECT
    ct.complaint_type,
    COUNT(*)                                                         AS n_requests,
    ROUND(AVG(sr.resolution_hours)::numeric, 2)                      AS avg_hours,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP
           (ORDER BY sr.resolution_hours))::numeric, 2)              AS median_hours,
    ROUND(100.0 * AVG(sr.over_72_hours::int), 2)                     AS pct_over_72h
FROM service_requests AS sr
JOIN complaint_types AS ct
  ON ct.complaint_type_id = sr.complaint_type_id
GROUP BY ct.complaint_type
HAVING COUNT(*) >= 100
ORDER BY median_hours DESC;

-- name: by_agency
-- Average and median resolution time per agency.
SELECT
    sr.agency,
    COUNT(*)                                                         AS n_requests,
    COUNT(DISTINCT sr.complaint_type_id)                             AS n_complaint_types,
    ROUND(AVG(sr.resolution_hours)::numeric, 2)                      AS avg_hours,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP
           (ORDER BY sr.resolution_hours))::numeric, 2)              AS median_hours,
    ROUND(100.0 * AVG(sr.over_72_hours::int), 2)                     AS pct_over_72h
FROM service_requests AS sr
GROUP BY sr.agency
ORDER BY n_requests DESC;

-- name: by_borough
-- Average and median resolution time per borough.
SELECT
    sr.borough,
    COUNT(*)                                                         AS n_requests,
    ROUND(AVG(sr.resolution_hours)::numeric, 2)                      AS avg_hours,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP
           (ORDER BY sr.resolution_hours))::numeric, 2)              AS median_hours,
    ROUND(100.0 * AVG(sr.over_72_hours::int), 2)                     AS pct_over_72h
FROM service_requests AS sr
GROUP BY sr.borough
ORDER BY median_hours DESC;

-- name: slowest_types_per_borough_2025
-- Filtering example: for 2025 requests only, the complaint type with the
-- highest median resolution time in each borough (at least 30 requests).
WITH type_borough AS (
    SELECT
        sr.borough,
        ct.complaint_type,
        COUNT(*) AS n_requests,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY sr.resolution_hours) AS median_hours
    FROM service_requests AS sr
    JOIN complaint_types AS ct
      ON ct.complaint_type_id = sr.complaint_type_id
    WHERE sr.created_date >= '2025-01-01'
      AND sr.created_date <  '2026-01-01'
      AND sr.borough <> 'UNSPECIFIED'
    GROUP BY sr.borough, ct.complaint_type
    HAVING COUNT(*) >= 30
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY borough ORDER BY median_hours DESC) AS rank_in_borough
    FROM type_borough
)
SELECT borough, complaint_type, n_requests, ROUND(median_hours::numeric, 2) AS median_hours
FROM ranked
WHERE rank_in_borough = 1
ORDER BY median_hours DESC;

-- name: monthly_trend
-- Requests and share over 72 hours by month of submission.
SELECT
    TO_CHAR(DATE_TRUNC('month', created_date), 'YYYY-MM')            AS month,
    COUNT(*)                                                         AS n_requests,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP
           (ORDER BY resolution_hours))::numeric, 2)                 AS median_hours,
    ROUND(100.0 * AVG(over_72_hours::int), 2)                        AS pct_over_72h
FROM service_requests
GROUP BY DATE_TRUNC('month', created_date)
ORDER BY month;
