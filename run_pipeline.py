"""
Run the whole project in order with one command (from the project root):

    python run_pipeline.py --use-snapshot    # RECOMMENDED: exact data behind the reported results
    python run_pipeline.py                   # fresh download from NYC Open Data (15-25 min)
    python run_pipeline.py --skip-download   # reuse data/raw/nyc311_raw.csv

Extra options (can be combined with the ones above):
    --skip-db          skip the PostgreSQL steps (no PostgreSQL needed)
    --skip-benchmark   run the SQL queries but keep the saved index-benchmark timings
"""

import argparse
import time

from analysis import eda
from data_collection import clean_data, download_data, restore_snapshot
from modeling import ablation, error_analysis, sensitivity, train_model


def step(title, function):
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)
    start = time.time()
    function()
    print(f"[done in {time.time() - start:.1f} s]")


def main():
    parser = argparse.ArgumentParser(description="NYC 311 resolution-time project")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--use-snapshot", action="store_true",
                        help="use the saved 2026-12-06 real-data snapshot instead of downloading")
    source.add_argument("--skip-download", action="store_true", help="use the existing raw CSV")
    parser.add_argument("--skip-db", action="store_true", help="skip the PostgreSQL steps")
    parser.add_argument("--skip-benchmark", action="store_true",
                        help="run SQL queries but keep the saved index-benchmark timings")
    args = parser.parse_args()

    if args.use_snapshot:
        step("1a. Restore the saved real-data snapshot", restore_snapshot.main)
    elif not args.skip_download:
        step("1a. Download data from NYC Open Data", download_data.main)
    step("1b. Clean data", clean_data.main)

    if not args.skip_db:
        # Imported here so psycopg2 is only needed when the database is used.
        from database import run_queries, setup_database
        step("2a. Create PostgreSQL tables and load data", setup_database.main)
        step("2b. SQL analysis queries" + ("" if args.skip_benchmark else " and indexing benchmark"),
             lambda: run_queries.main(benchmark=not args.skip_benchmark))

    step("3. Exploratory data analysis", eda.main)
    step("4. Train and compare models (baseline, Logistic Regression, Random Forest)", train_model.main)
    step("5a. Feature ablation", ablation.main)
    step("5b. Error analysis", error_analysis.main)
    step("5c. Sensitivity analysis", sensitivity.main)


if __name__ == "__main__":
    main()
