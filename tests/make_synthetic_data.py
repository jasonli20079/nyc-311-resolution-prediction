"""
FAKE test data generator - for testing the code only.

This creates a small, made-up file in the same format as the real
NYC Open Data download, including some deliberately "dirty" rows
(duplicates, missing dates, negative durations, etc.) so every cleaning
rule gets exercised.

The numbers produced from this file mean NOTHING about New York City.
Never report results computed from it. The smoke test writes it to a
temporary folder (via NYC311_DATA_DIR) so it never mixes with real data.

Usage:
    python -m tests.make_synthetic_data  [number_of_rows]
"""

import sys

import numpy as np
import pandas as pd

import config

COMPLAINTS = {
    # complaint type: (agency, typical hours to close)
    "Noise - Residential": ("NYPD", 3),
    "Illegal Parking": ("NYPD", 4),
    "Blocked Driveway": ("NYPD", 5),
    "HEAT/HOT WATER": ("HPD", 60),
    "PLUMBING": ("HPD", 200),
    "Street Condition": ("DOT", 90),
    "Water System": ("DEP", 40),
    "Dirty Condition": ("DSNY", 120),
    "Damaged Tree": ("DPR", 400),
    "Rodent": ("DOHMH", 300),
}
BOROUGHS = ["BROOKLYN", "QUEENS", "MANHATTAN", "BRONX", "STATEN ISLAND", "Unspecified"]


def make(n_rows=6000, seed=0):
    rng = np.random.default_rng(seed)
    types = rng.choice(list(COMPLAINTS), size=n_rows)
    created = pd.Timestamp("2024-01-01") + pd.to_timedelta(
        rng.uniform(0, 730 * 24 * 3600, size=n_rows), unit="s")
    typical = np.array([COMPLAINTS[t][1] for t in types], dtype=float)
    hours = rng.lognormal(mean=np.log(typical), sigma=1.0)
    closed = created + pd.to_timedelta(hours, unit="h")

    df = pd.DataFrame({
        "unique_key": np.arange(60_000_000, 60_000_000 + n_rows).astype(str),
        "created_date": created.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "closed_date": closed.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "agency": [COMPLAINTS[t][0] for t in types],
        "agency_name": [COMPLAINTS[t][0] + " (fake)" for t in types],
        "complaint_type": types,
        "descriptor": "fake descriptor",
        "borough": rng.choice(BOROUGHS, size=n_rows),
        "incident_zip": rng.choice(["11201", "10001", "1123", None], size=n_rows),
        "status": "Closed",
    })

    # Deliberately dirty rows -------------------------------------------
    df.loc[0:4, "closed_date"] = None                         # missing closed date
    df.loc[5:7, "created_date"] = "not a date"               # unreadable created date
    df.loc[8:11, "closed_date"] = "2020-01-01T00:00:00.000"  # closed before created
    df.loc[12:13, "closed_date"] = "2099-01-01T00:00:00.000" # closed in the future
    df.loc[14:15, "complaint_type"] = None                   # missing complaint type
    df.loc[16, "status"] = "Open"                             # not completed
    df.loc[17, "unique_key"] = None                           # missing id
    df.loc[18:19, "created_date"] = "2023-06-01T10:00:00.000"  # outside window
    duplicates = df.sample(25, random_state=seed)            # duplicate request ids
    return pd.concat([df, duplicates], ignore_index=True)


if __name__ == "__main__":
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 6000
    config.ensure_dirs()
    fake = make(rows)
    fake.to_csv(config.RAW_FILE, index=False)
    print(f"Wrote {len(fake):,} FAKE rows to {config.RAW_FILE}")
