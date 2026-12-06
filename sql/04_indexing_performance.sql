-- =====================================================================
-- 04_indexing_performance.sql
-- Shows the effect of indexes on query speed.
--
-- Steps: (1) make sure the indexes do not exist, (2) run two benchmark
-- queries with EXPLAIN ANALYZE, (3) create indexes, (4) run the same
-- queries again and compare the plans and execution times.
--
-- database/run_queries.py runs each benchmark several times and saves the
-- median timings to results/index_benchmark.csv. In psql you can turn on
-- \timing and read the "Execution Time" lines yourself.
--
-- Note: the primary key (unique_key) already has an index automatically.
-- =====================================================================

-- name: drop_indexes
DROP INDEX IF EXISTS idx_requests_complaint_type;
DROP INDEX IF EXISTS idx_requests_borough_created;

-- name: benchmark_complaint_type_before
-- Q1: all requests of one complaint type (JOIN + filter on the foreign key).
EXPLAIN ANALYZE
SELECT COUNT(*), AVG(sr.resolution_hours)
FROM service_requests AS sr
JOIN complaint_types AS ct ON ct.complaint_type_id = sr.complaint_type_id
WHERE ct.complaint_type = 'Rodent';

-- name: benchmark_borough_week_before
-- Q2: one borough during one week (filter on borough + date range).
EXPLAIN ANALYZE
SELECT COUNT(*), AVG(resolution_hours)
FROM service_requests
WHERE borough = 'BRONX'
  AND created_date >= '2025-03-01' AND created_date < '2025-03-08';

-- name: create_indexes
-- B-tree index on the foreign key column used by joins/filters.
CREATE INDEX idx_requests_complaint_type ON service_requests (complaint_type_id);
-- Composite index: equality column first, range column second.
CREATE INDEX idx_requests_borough_created ON service_requests (borough, created_date);
ANALYZE service_requests;

-- name: benchmark_complaint_type_after
EXPLAIN ANALYZE
SELECT COUNT(*), AVG(sr.resolution_hours)
FROM service_requests AS sr
JOIN complaint_types AS ct ON ct.complaint_type_id = sr.complaint_type_id
WHERE ct.complaint_type = 'Rodent';

-- name: benchmark_borough_week_after
EXPLAIN ANALYZE
SELECT COUNT(*), AVG(resolution_hours)
FROM service_requests
WHERE borough = 'BRONX'
  AND created_date >= '2025-03-01' AND created_date < '2025-03-08';
