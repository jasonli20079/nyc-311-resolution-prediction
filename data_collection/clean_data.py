"""
Step 1b - Clean the raw 311 data and build the target variable.

Every cleaning rule that removes rows is applied one at a time, and the
number of rows it removes is recorded. The log is saved to
    results/cleaning_report.md   (human-readable)
    results/cleaning_steps.csv   (machine-readable)

Output: data/processed/nyc311_clean.csv

Run from the project root:
    python -m data_collection.clean_data
"""

import numpy as np
import pandas as pd

import config


class CleaningLog:
    """Keeps track of how many rows each cleaning step removes."""

    def __init__(self, start_rows):
        self.start_rows = start_rows
        self.steps = []

    def record(self, step, reason, before, after):
        removed = before - after
        self.steps.append(
            {"step": step, "reason": reason, "rows_before": before,
             "rows_removed": removed, "rows_after": after}
        )
        print(f"  {step:<40} removed {removed:>6,}  ->  {after:,} rows left")

    def to_frame(self):
        return pd.DataFrame(self.steps)


def normalize_text(series):
    """Strip spaces and convert to upper case so 'Queens ' and 'QUEENS' match."""
    return series.astype("string").str.strip().str.upper()


def clean(raw, now=None):
    """Apply all cleaning rules to the raw DataFrame.

    Returns (clean DataFrame, CleaningLog, dict of extra notes).
    `now` is the moment used to detect closed dates in the future
    (defaults to the current time; passed in only to make testing easy).
    """
    now = now or pd.Timestamp.now()
    df = raw.copy()
    log = CleaningLog(len(df))
    notes = {}

    # 1. Missing or duplicate request IDs ---------------------------------
    before = len(df)
    df["unique_key"] = pd.to_numeric(df["unique_key"], errors="coerce")
    df = df.dropna(subset=["unique_key"])
    df["unique_key"] = df["unique_key"].astype("int64")
    log.record("Missing request ID", "unique_key empty or not a number", before, len(df))

    before = len(df)
    df = df.drop_duplicates(subset="unique_key", keep="first")
    log.record("Duplicate request ID", "same unique_key appeared more than once (first copy kept)",
               before, len(df))

    # 2. Only completed (closed) complaints --------------------------------
    before = len(df)
    df["status"] = normalize_text(df["status"])
    df = df[df["status"] == "CLOSED"]
    log.record("Status not Closed", "only completed complaints are studied", before, len(df))

    # 3. Timestamps --------------------------------------------------------
    # errors="coerce" turns anything that cannot be read as a date into NaT.
    df["created_date"] = pd.to_datetime(df["created_date"], errors="coerce", format="ISO8601")
    df["closed_date"] = pd.to_datetime(df["closed_date"], errors="coerce", format="ISO8601")

    before = len(df)
    df = df.dropna(subset=["created_date"])
    log.record("Missing/invalid created_date", "submission time missing or unreadable", before, len(df))

    before = len(df)
    df = df.dropna(subset=["closed_date"])
    log.record("Missing/invalid closed_date", "closing time missing or unreadable, so no resolution time",
               before, len(df))

    before = len(df)
    in_window = (df["created_date"] >= config.START_DATE) & (df["created_date"] < config.END_DATE)
    df = df[in_window]
    log.record("created_date outside 2024-2025", "outside the study period", before, len(df))

    before = len(df)
    df = df[df["closed_date"] >= df["created_date"]]
    log.record("closed_date before created_date", "impossible negative resolution time", before, len(df))

    before = len(df)
    df = df[df["closed_date"] <= now]
    log.record("closed_date in the future", "closing time later than the cleaning date", before, len(df))

    # 4. Required categorical fields ----------------------------------------
    df["complaint_type"] = df["complaint_type"].astype("string").str.strip()
    df["agency"] = normalize_text(df["agency"])
    before = len(df)
    df = df[df["complaint_type"].notna() & (df["complaint_type"] != "")]
    df = df[df["agency"].notna() & (df["agency"] != "")]
    log.record("Missing complaint_type or agency", "needed for the database and the model", before, len(df))

    # 5. Missing values we can FILL instead of dropping --------------------
    df["borough"] = normalize_text(df["borough"]).fillna("UNSPECIFIED")
    df.loc[df["borough"] == "", "borough"] = "UNSPECIFIED"
    notes["borough_unspecified"] = int((df["borough"] == "UNSPECIFIED").sum())

    df["descriptor"] = df["descriptor"].astype("string").str.strip().fillna("UNKNOWN")
    df["agency_name"] = df["agency_name"].astype("string").str.strip().fillna(df["agency"])

    # Keep only valid 5-digit ZIP codes; anything else becomes missing.
    zip_codes = df["incident_zip"].astype("string").str.strip().str[:5]
    df["incident_zip"] = zip_codes.where(zip_codes.str.fullmatch(r"\d{5}", na=False))
    notes["zip_missing_or_invalid"] = int(df["incident_zip"].isna().sum())

    # 6. Derived columns -----------------------------------------------------
    seconds = (df["closed_date"] - df["created_date"]).dt.total_seconds()
    df["resolution_hours"] = np.round(seconds / 3600.0, 4)
    df[config.TARGET] = (df["resolution_hours"] > config.THRESHOLD_HOURS).astype(int)

    # Features known at the moment the complaint is submitted.
    df["submission_hour"] = df["created_date"].dt.hour
    df["day_of_week"] = df["created_date"].dt.day_of_week        # 0 = Monday ... 6 = Sunday
    df["day_name"] = df["created_date"].dt.day_name()
    df["created_month"] = df["created_date"].dt.to_period("M").astype(str)

    # Data-quality facts worth reporting (rows are kept).
    notes["zero_hour_resolutions"] = int((df["resolution_hours"] == 0).sum())
    midnight = (df["created_date"].dt.hour == 0) & (df["created_date"].dt.minute == 0) \
        & (df["created_date"].dt.second == 0)
    notes["created_exactly_midnight"] = int(midnight.sum())

    columns = [
        "unique_key", "created_date", "closed_date", "agency", "agency_name",
        "complaint_type", "descriptor", "borough", "incident_zip",
        "resolution_hours", config.TARGET, "submission_hour", "day_of_week",
        "day_name", "created_month",
    ]
    df = df[columns].sort_values("created_date").reset_index(drop=True)
    return df, log, notes


def write_report(log, notes, clean_df):
    """Save the cleaning log as CSV and as a readable Markdown report."""
    steps = log.to_frame()
    steps.to_csv(config.RESULTS_DIR / "cleaning_steps.csv", index=False)

    total_removed = log.start_rows - len(clean_df)
    lines = [
        "# Data Cleaning Report",
        "",
        "_Generated automatically by `data_collection/clean_data.py`._",
        "",
        f"- Raw rows downloaded: **{log.start_rows:,}**",
        f"- Rows after cleaning: **{len(clean_df):,}**",
        f"- Rows removed in total: **{total_removed:,}** "
        f"({total_removed / max(log.start_rows, 1):.2%})",
        "",
        "## Rows removed by each rule",
        "",
        "| Step | Reason | Rows before | Removed | Rows after |",
        "|---|---|---:|---:|---:|",
    ]
    for row in steps.itertuples():
        lines.append(f"| {row.step} | {row.reason} | {row.rows_before:,} | "
                     f"{row.rows_removed:,} | {row.rows_after:,} |")

    lines += [
        "",
        "## Missing values that were filled (rows kept)",
        "",
        f"- Borough missing or 'Unspecified' -> labelled `UNSPECIFIED`: "
        f"{notes['borough_unspecified']:,} rows",
        f"- ZIP code missing or not 5 digits -> left empty (not used by the model): "
        f"{notes['zip_missing_or_invalid']:,} rows",
        "- Missing descriptor -> `UNKNOWN`; missing agency name -> agency code",
        "",
        "## Data-quality notes (rows kept)",
        "",
        f"- Requests closed at exactly the same second they were created (0 hours): "
        f"{notes['zero_hour_resolutions']:,}",
        f"- Requests whose created time is exactly 00:00:00: {notes['created_exactly_midnight']:,}. "
        "Some agencies appear to record only the date, which makes `submission_hour = 0` "
        "over-represented.",
        "",
        "## Result",
        "",
        f"- Date range: {clean_df['created_date'].min()} to {clean_df['created_date'].max()}",
        f"- Complaints taking more than {config.THRESHOLD_HOURS} hours: "
        f"{clean_df[config.TARGET].sum():,} ({clean_df[config.TARGET].mean():.2%})",
    ]
    report_path = config.RESULTS_DIR / "cleaning_report.md"
    report_path.write_text("\n".join(lines) + "\n")
    return report_path


def main():
    config.ensure_dirs()
    if not config.RAW_FILE.exists():
        raise SystemExit(
            f"Raw data not found: {config.RAW_FILE}\n"
            "Get the data first:  python -m data_collection.restore_snapshot   (recommended)\n"
            "                 or: python -m data_collection.download_data")
    print(f"Reading {config.RAW_FILE}")
    raw = pd.read_csv(config.RAW_FILE, dtype=str)
    print(f"Raw rows: {len(raw):,}\nCleaning steps:")

    clean_df, log, notes = clean(raw)
    clean_df.to_csv(config.CLEAN_FILE, index=False)
    report = write_report(log, notes, clean_df)

    print(f"\nSaved {len(clean_df):,} clean rows to {config.CLEAN_FILE}")
    print(f"Cleaning report: {report}")


if __name__ == "__main__":
    main()
