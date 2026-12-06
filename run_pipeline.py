"""
Run the whole project in order with one command (from the project root):

    python run_pipeline.py              # everything, including PostgreSQL
    python run_pipeline.py --skip-db    # skip the database steps (no PostgreSQL needed)
    python run_pipeline.py --skip-download   # reuse data/raw/nyc311_raw.csv
"""

import argparse
import time

from analysis import eda
from data_collection import clean_data, download_data
from modeling import train_model


def step(title, function):
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)
    start = time.time()
    function()
    print(f"[done in {time.time() - start:.1f} s]")


def main():
    parser = argparse.ArgumentParser(description="NYC 311 resolution-time project")
    parser.add_argument("--skip-download", action="store_true", help="use the existing raw CSV")
    parser.add_argument("--skip-db", action="store_true", help="skip the PostgreSQL steps")
    args = parser.parse_args()

    if not args.skip_download:
        step("1a. Download data from NYC Open Data", download_data.main)
    step("1b. Clean data", clean_data.main)

    if not args.skip_db:
        # Imported here so psycopg2 is only needed when the database is used.
        from database import run_queries, setup_database
        step("2a. Create PostgreSQL tables and load data", setup_database.main)
        step("2b. SQL analysis queries and indexing benchmark", run_queries.main)

    step("3. Exploratory data analysis", eda.main)
    step("4-5. Train and evaluate models", train_model.main)


if __name__ == "__main__":
    main()
