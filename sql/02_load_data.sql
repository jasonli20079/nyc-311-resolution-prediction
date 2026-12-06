-- =====================================================================
-- 02_load_data.sql
-- Moves the cleaned data from staging_requests into the real tables.
--
-- Before running this file the CSV must be copied into staging_requests.
-- From psql (run from the project root):
--   \copy staging_requests FROM 'data/processed/nyc311_clean.csv' WITH (FORMAT csv, HEADER true)
-- database/setup_database.py does that copy step for you automatically.
-- =====================================================================

-- 1. Every distinct complaint type gets one row (and an auto-generated id).
INSERT INTO complaint_types (complaint_type)
SELECT DISTINCT complaint_type
FROM staging_requests
ORDER BY complaint_type;

-- 2. Insert the requests, swapping the complaint type text for its id
--    with a JOIN. This is what makes the foreign key relationship work.
INSERT INTO service_requests (
    unique_key, complaint_type_id, agency, agency_name, descriptor, borough,
    incident_zip, created_date, closed_date, resolution_hours, over_72_hours,
    submission_hour, day_of_week
)
SELECT
    s.unique_key,
    ct.complaint_type_id,
    s.agency,
    s.agency_name,
    s.descriptor,
    s.borough,
    NULLIF(s.incident_zip, ''),
    s.created_date,
    s.closed_date,
    s.resolution_hours,
    s.over_72_hours = 1,
    s.submission_hour,
    s.day_of_week
FROM staging_requests AS s
JOIN complaint_types AS ct
  ON ct.complaint_type = s.complaint_type;

-- 3. The staging table is no longer needed.
DROP TABLE staging_requests;

-- 4. Update table statistics so the query planner makes good choices.
ANALYZE complaint_types;
ANALYZE service_requests;

-- 5. Quick check: row counts in each table.
SELECT 'complaint_types' AS table_name, COUNT(*) AS row_count FROM complaint_types
UNION ALL
SELECT 'service_requests', COUNT(*) FROM service_requests;
