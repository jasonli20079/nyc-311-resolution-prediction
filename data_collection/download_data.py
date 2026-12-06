"""
Step 1a - Download NYC 311 service requests from NYC Open Data.

Dataset: 311 Service Requests from 2010 to Present
         https://data.cityofnewyork.us/d/erm2-nwe9

How the sample is drawn
-----------------------
* Only requests whose status is "Closed" (completed complaints).
* Only requests created between 2024-01-01 and 2025-12-31.
* Systematic 1-in-200 sample: we keep requests whose ID (unique_key) ends in
  000, 200, 400, 600 or 800 (see config.SAMPLE_ID_ENDINGS). 311 request IDs
  are assigned in order as complaints come in, so this picks requests evenly
  from every month, day and hour, in proportion to how many complaints were
  actually filed. It is reproducible: the same query returns the same rows.
* The API is queried one calendar month at a time, which keeps each request
  small enough for the public API to answer reliably.

(An earlier version ordered rows by the API's internal ":id". We tested that
and found it is NOT random - one month's sample came from only 8 days - and
those queries were slow enough to be rejected by the API, so it was replaced.)

The raw data are saved unchanged to data/raw/nyc311_raw.csv. All cleaning
happens in clean_data.py so every removed row can be documented.

Run from the project root:
    python -m data_collection.download_data
"""

import sys
import time

import pandas as pd
import requests

import config

MAX_ROWS_PER_QUERY = 50_000  # Socrata's maximum page size; one month is far below this


def month_starts(start, end):
    """Return a list of month-start dates between start (inclusive) and end (exclusive)."""
    return list(pd.date_range(start=start, end=end, freq="MS", inclusive="left"))


def build_where_clause(month_start):
    """SoQL filter: one month, closed requests, IDs with the sampling endings."""
    month_end = month_start + pd.offsets.MonthBegin(1)
    id_filter = " OR ".join(f"unique_key like '%{ending}'" for ending in config.SAMPLE_ID_ENDINGS)
    return (
        f"created_date >= '{month_start:%Y-%m-%dT00:00:00}' "
        f"AND created_date < '{month_end:%Y-%m-%dT00:00:00}' "
        "AND status = 'Closed' "
        f"AND ({id_filter})"
    )


def fetch_month(month_start, session):
    """Download the sampled closed requests created in one calendar month."""
    params = {
        "$select": ", ".join(config.COLUMNS),
        "$where": build_where_clause(month_start),
        "$order": "unique_key",
        "$limit": MAX_ROWS_PER_QUERY,
    }
    headers = {}
    if config.SOCRATA_APP_TOKEN:
        headers["X-App-Token"] = config.SOCRATA_APP_TOKEN

    # The public API sometimes answers "503 Service unavailable" when it is
    # busy, so wait and try again a few times before giving up.
    for attempt in range(1, 6):
        try:
            response = session.get(config.API_URL, params=params, headers=headers, timeout=300)
            response.raise_for_status()
            rows = response.json()
            if len(rows) >= MAX_ROWS_PER_QUERY:
                print("    warning: hit the page-size limit; some rows may be missing")
            return pd.DataFrame(rows)
        except requests.RequestException as error:
            wait = 20 * attempt
            print(f"    attempt {attempt} failed ({error}); retrying in {wait} s", flush=True)
            time.sleep(wait)
    raise RuntimeError(f"Could not download data for {month_start:%Y-%m}")


def main():
    config.ensure_dirs()
    months = month_starts(config.START_DATE, config.END_DATE)
    print(f"Downloading a 1-in-200 sample of closed requests for {len(months)} months")
    print(f"Source: {config.API_URL}", flush=True)

    frames = []
    with requests.Session() as session:
        for month in months:
            df_month = fetch_month(month, session)
            print(f"  {month:%Y-%m}: {len(df_month):,} rows", flush=True)
            frames.append(df_month)
            time.sleep(1)  # be polite to the public API

    raw = pd.concat(frames, ignore_index=True)

    # Make sure every requested column exists, even if the API left it out
    # because it was empty for every row in the sample.
    for column in config.COLUMNS:
        if column not in raw.columns:
            raw[column] = pd.NA
    raw = raw[config.COLUMNS]

    if raw.empty:
        print("No rows were downloaded - check your internet connection and the API URL.")
        sys.exit(1)

    raw.to_csv(config.RAW_FILE, index=False)
    print(f"\nSaved {len(raw):,} raw rows to {config.RAW_FILE}")


if __name__ == "__main__":
    main()
