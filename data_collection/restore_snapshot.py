"""
Step 1a (alternative) - Restore the saved real-data snapshot instead of downloading.

The NYC Open Data portal is updated every day, so a new download can differ
slightly from the one used for the reported results. The exact raw download
used for every number in this project (made on 2026-12-06) is stored in the
repository, compressed:

    data/snapshot/nyc311_raw_2026-12-06.csv.gz   (~0.8 MB, 35,100 rows)

This script unzips it to data/raw/nyc311_raw.csv and checks its SHA-256
checksum, so you can be sure you are using the identical file.

Run from the project root:
    python -m data_collection.restore_snapshot
"""

import gzip
import hashlib
import shutil

import config

SNAPSHOT_FILE = config.DATA_DIR / "snapshot" / "nyc311_raw_2026-12-06.csv.gz"
# SHA-256 of the unzipped CSV (computed when the snapshot was created)
EXPECTED_SHA256 = "23f8f5d716fa6bd793e6be136532032c7d2b1b594796884f6d17abe892b236f0"


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    config.ensure_dirs()
    # The snapshot lives inside the repository, so look for it next to
    # config.py even if NYC311_DATA_DIR points somewhere else.
    snapshot = SNAPSHOT_FILE if SNAPSHOT_FILE.exists() else \
        config.PROJECT_ROOT / "data" / "snapshot" / SNAPSHOT_FILE.name
    if not snapshot.exists():
        raise SystemExit(f"Snapshot not found: {snapshot}")

    with gzip.open(snapshot, "rb") as source, open(config.RAW_FILE, "wb") as target:
        shutil.copyfileobj(source, target)

    checksum = sha256_of(config.RAW_FILE)
    if checksum != EXPECTED_SHA256:
        raise SystemExit(f"Checksum mismatch!\n  expected {EXPECTED_SHA256}\n  got      {checksum}")
    print(f"Restored {snapshot.name} -> {config.RAW_FILE}")
    print(f"SHA-256 verified: {checksum}")


if __name__ == "__main__":
    main()
