#!/usr/bin/env bash
# Smoke test: runs the full pipeline on a small FAKE dataset, in a temporary
# folder, to check that all the code works. It never touches data/, figures/
# or results/ in the project, and its numbers mean nothing about NYC.
#
#   bash tests/smoke_test.sh            # includes PostgreSQL steps
#   bash tests/smoke_test.sh --skip-db  # without PostgreSQL
#
# For the database steps, PostgreSQL must be running and reachable with the
# PG* environment variables; a separate database `nyc311_smoke` is used.
set -euo pipefail

TMP="$(mktemp -d)"
export NYC311_DATA_DIR="$TMP/data"
export NYC311_OUTPUT_DIR="$TMP/out"
export PGDATABASE="nyc311_smoke"

echo "Smoke test working folder: $TMP"
python -m tests.make_synthetic_data 6000
python run_pipeline.py --skip-download "$@"

echo
echo "Smoke test passed. Outputs (FAKE data) are in $TMP/out"
