-- =====================================================================
-- 01_create_tables.sql
-- Creates the relational schema for the NYC 311 project.
--
--   complaint_types (1) ----< (many) service_requests
--
-- Re-running this file drops and recreates everything (safe for a
-- class project; do NOT do this on a database with data you need).
-- =====================================================================

DROP TABLE IF EXISTS service_requests;
DROP TABLE IF EXISTS complaint_types;
DROP TABLE IF EXISTS staging_requests;

-- One row per distinct complaint type (e.g. 'Noise - Residential').
CREATE TABLE complaint_types (
    complaint_type_id   SERIAL       PRIMARY KEY,
    complaint_type      VARCHAR(100) NOT NULL UNIQUE
);

-- One row per 311 service request.
CREATE TABLE service_requests (
    unique_key          BIGINT           PRIMARY KEY,           -- 311 request ID
    complaint_type_id   INTEGER          NOT NULL
                        REFERENCES complaint_types (complaint_type_id),
    agency              VARCHAR(20)      NOT NULL,              -- e.g. NYPD, HPD
    agency_name         TEXT,
    descriptor          TEXT,
    borough             VARCHAR(20)      NOT NULL,
    incident_zip        CHAR(5),
    created_date        TIMESTAMP        NOT NULL,
    closed_date         TIMESTAMP        NOT NULL,
    resolution_hours    DOUBLE PRECISION NOT NULL,
    over_72_hours       BOOLEAN          NOT NULL,
    submission_hour     SMALLINT         NOT NULL CHECK (submission_hour BETWEEN 0 AND 23),
    day_of_week         SMALLINT         NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),  -- 0 = Monday
    CHECK (closed_date >= created_date),
    CHECK (resolution_hours >= 0)
);

-- Temporary landing table whose columns match the cleaned CSV exactly.
-- The CSV is bulk-loaded here first, then split into the two real tables
-- by 02_load_data.sql.
CREATE TABLE staging_requests (
    unique_key          BIGINT,
    created_date        TIMESTAMP,
    closed_date         TIMESTAMP,
    agency              TEXT,
    agency_name         TEXT,
    complaint_type      TEXT,
    descriptor          TEXT,
    borough             TEXT,
    incident_zip        TEXT,
    resolution_hours    DOUBLE PRECISION,
    over_72_hours       INTEGER,
    submission_hour     INTEGER,
    day_of_week         INTEGER,
    day_name            TEXT,
    created_month       TEXT
);
