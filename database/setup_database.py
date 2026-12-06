"""
Step 2a - Create the PostgreSQL tables and load the cleaned data.

What it does:
  1. Creates the database (default name `nyc311`) if needed.
  2. Runs sql/01_create_tables.sql   (complaint_types, service_requests, staging table)
  3. Bulk-copies data/processed/nyc311_clean.csv into the staging table
  4. Runs sql/02_load_data.sql        (fills the two real tables using a JOIN)

Connection settings come from environment variables or a .env file:
PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD (see .env.example).

Run from the project root:
    python -m database.setup_database
"""

import config
from database.db import connect, create_database_if_missing


def run_sql_file(conn, filename):
    path = config.SQL_DIR / filename
    print(f"Running {path.name}")
    with conn.cursor() as cur:
        cur.execute(path.read_text())
        # The last statement of 02_load_data.sql returns row counts.
        if cur.description is not None:
            for row in cur.fetchall():
                print(f"   {row[0]:<18} {row[1]:>8,} rows")
    conn.commit()


def copy_csv_to_staging(conn):
    print(f"Copying {config.CLEAN_FILE.name} into staging_requests")
    copy_command = "COPY staging_requests FROM STDIN WITH (FORMAT csv, HEADER true)"
    with conn.cursor() as cur, open(config.CLEAN_FILE, "r", encoding="utf-8") as f:
        cur.copy_expert(copy_command, f)
        cur.execute("SELECT COUNT(*) FROM staging_requests")
        print(f"   staging_requests   {cur.fetchone()[0]:>8,} rows")
    conn.commit()


def main():
    if not config.CLEAN_FILE.exists():
        raise SystemExit(f"{config.CLEAN_FILE} not found - run data_collection.clean_data first.")

    create_database_if_missing()
    conn = connect()
    try:
        run_sql_file(conn, "01_create_tables.sql")
        copy_csv_to_staging(conn)
        run_sql_file(conn, "02_load_data.sql")
    finally:
        conn.close()
    print("Database ready.")


if __name__ == "__main__":
    main()
