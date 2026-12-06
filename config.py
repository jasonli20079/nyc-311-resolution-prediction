"""
Shared settings for every script in the project.

All paths are built from the project root so the scripts work no matter
which folder you run them from (as long as you use `python -m ...` from the
project root, as described in README.md).

Two optional environment variables let you redirect data and outputs
somewhere else (used by the smoke test so fake test data never lands in
the real project folders):
    NYC311_DATA_DIR    -> where raw/processed data live   (default: ./data)
    NYC311_OUTPUT_DIR  -> where figures/results are saved (default: project root)
"""

import os
from pathlib import Path

# Load variables from a local .env file if python-dotenv is installed.
# (.env is git-ignored, so passwords and API tokens never get committed.)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = Path(os.environ.get("NYC311_DATA_DIR", PROJECT_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

OUTPUT_DIR = Path(os.environ.get("NYC311_OUTPUT_DIR", PROJECT_ROOT))
FIGURES_DIR = OUTPUT_DIR / "figures"
RESULTS_DIR = OUTPUT_DIR / "results"

SQL_DIR = PROJECT_ROOT / "sql"

RAW_FILE = RAW_DIR / "nyc311_raw.csv"
CLEAN_FILE = PROCESSED_DIR / "nyc311_clean.csv"

# ---------------------------------------------------------------------------
# Data download settings (NYC Open Data / Socrata API)
# ---------------------------------------------------------------------------
DATASET_ID = "erm2-nwe9"  # 311 Service Requests from 2010 to Present
API_URL = f"https://data.cityofnewyork.us/resource/{DATASET_ID}.json"

# Optional free app token (raises API rate limits). Put it in .env as
# SOCRATA_APP_TOKEN=xxxx  -- never hard-code it here.
SOCRATA_APP_TOKEN = os.environ.get("SOCRATA_APP_TOKEN")

START_DATE = "2024-01-01"  # inclusive
END_DATE = "2026-01-01"    # exclusive -> covers all of 2024 and 2025

# Systematic 1-in-200 sample: keep requests whose ID (unique_key) ends in
# one of these 3-digit endings. 5 endings out of 1,000 possible = 0.5%.
# Request IDs are handed out in order as complaints arrive, so this spreads
# the sample evenly over every month, day and hour. For 2024-2025 this gives
# roughly 30,000-35,000 closed requests (inside the required 20k-50k range).
SAMPLE_ID_ENDINGS = ["000", "200", "400", "600", "800"]

# Columns we download. Only columns that are needed for cleaning,
# the database, EDA, or modelling are requested.
COLUMNS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "borough",
    "incident_zip",
    "status",
]

# ---------------------------------------------------------------------------
# Target and modelling settings
# ---------------------------------------------------------------------------
THRESHOLD_HOURS = 72          # target = 1 if resolution time > 72 hours
TEST_FRACTION = 0.20          # last 20% of requests (by created_date) = test set
RANDOM_STATE = 42

CATEGORICAL_FEATURES = ["complaint_type", "agency", "borough"]
TIME_FEATURES = ["submission_hour", "day_of_week"]
FEATURES = CATEGORICAL_FEATURES + TIME_FEATURES
TARGET = "over_72_hours"

# ---------------------------------------------------------------------------
# PostgreSQL connection (values come from environment variables / .env)
# ---------------------------------------------------------------------------
PG_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", 5432)),
    "dbname": os.environ.get("PGDATABASE", "nyc311"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", ""),
}


def ensure_dirs():
    """Create every output folder if it does not exist yet."""
    for folder in (RAW_DIR, PROCESSED_DIR, FIGURES_DIR, RESULTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
