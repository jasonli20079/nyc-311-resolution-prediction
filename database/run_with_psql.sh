#!/usr/bin/env bash
# Alternative to the Python scripts: run every SQL file with the psql client.
# Run from the project root AFTER the cleaned CSV exists:
#     bash database/run_with_psql.sh
# Uses the usual PostgreSQL environment variables (PGHOST, PGUSER, PGPASSWORD,
# PGDATABASE). The database named in PGDATABASE (default nyc311) must exist:
#     createdb nyc311
set -euo pipefail

DB="${PGDATABASE:-nyc311}"
CSV="${NYC311_DATA_DIR:-data}/processed/nyc311_clean.csv"

psql -v ON_ERROR_STOP=1 -d "$DB" -f sql/01_create_tables.sql
psql -v ON_ERROR_STOP=1 -d "$DB" -c "\copy staging_requests FROM '$CSV' WITH (FORMAT csv, HEADER true)"
psql -v ON_ERROR_STOP=1 -d "$DB" -f sql/02_load_data.sql
psql -v ON_ERROR_STOP=1 -d "$DB" -f sql/03_analysis_queries.sql
psql -v ON_ERROR_STOP=1 -d "$DB" -c "\timing on" -f sql/04_indexing_performance.sql
