"""
Unit tests (run with:  python -m pytest -q  from the project root).

These tests use small, made-up data, so they check the LOGIC of the code,
not the real results. They do not need PostgreSQL or internet access.
"""

import hashlib
import gzip

import numpy as np
import pandas as pd
import pytest

import config
from data_collection.clean_data import clean
from data_collection.restore_snapshot import EXPECTED_SHA256
from modeling.common import (build_logistic_pipeline, build_random_forest_pipeline,
                             chronological_split, evaluate, validation_split)
from modeling.sensitivity import label_availability
from tests.make_synthetic_data import make

NOW = pd.Timestamp("2026-12-06")


@pytest.fixture(scope="module")
def cleaned():
    raw = make(3000, seed=1).astype(str).replace({"None": None, "nan": None})
    df, log, notes = clean(raw, now=NOW)
    return raw, df, log.to_frame(), notes


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def test_cleaning_removes_every_kind_of_bad_row(cleaned):
    _, df, _, _ = cleaned
    assert df["unique_key"].is_unique
    assert (df["closed_date"] >= df["created_date"]).all()
    assert (df["closed_date"] <= NOW).all()
    assert df["created_date"].between(config.START_DATE, config.END_DATE, inclusive="left").all()
    assert df[["complaint_type", "agency", "borough"]].notna().all().all()


def test_cleaning_log_counts_each_planted_problem(cleaned):
    _, _, log, _ = cleaned
    removed = dict(zip(log["step"], log["rows_removed"]))
    # make_synthetic_data plants at least this many rows of each problem
    assert removed["Missing/invalid closed_date"] >= 5
    assert removed["Missing/invalid created_date"] >= 3
    assert removed["closed_date before created_date"] >= 4
    assert removed["closed_date in the future"] >= 2
    assert removed["Status not Closed"] >= 1
    assert removed["Duplicate request ID"] >= 20
    # the log must add up: rows after the last step == rows in the clean data
    assert log["rows_after"].iloc[-1] == len(cleaned[1])


def test_target_uses_strictly_more_than_72_hours():
    created = pd.Timestamp("2025-01-01 00:00:00")
    raw = pd.DataFrame({
        "unique_key": ["1", "2", "3"],
        "created_date": [created.isoformat()] * 3,
        "closed_date": [(created + pd.Timedelta(hours=h)).isoformat() for h in (71.99, 72, 72.01)],
        "agency": "HPD", "agency_name": "x", "complaint_type": "PLUMBING", "descriptor": "x",
        "borough": "BRONX", "incident_zip": "10451", "status": "Closed",
    })
    df, _, _ = clean(raw, now=NOW)
    assert df["over_72_hours"].tolist() == [0, 0, 1]   # exactly 72 h is NOT over 72 h
    assert df["resolution_hours"].tolist() == [71.99, 72.0, 72.01]


# ---------------------------------------------------------------------------
# Splits and leakage
# ---------------------------------------------------------------------------
def test_chronological_split_puts_all_training_rows_before_test(cleaned):
    df = cleaned[1].sort_values("created_date").reset_index(drop=True)
    train, test = chronological_split(df)
    assert train["created_date"].max() <= test["created_date"].min()
    assert len(test) == len(df) - int(len(df) * (1 - config.TEST_FRACTION))
    sub_train, validation = validation_split(train)
    assert sub_train["created_date"].max() <= validation["created_date"].min()
    assert len(sub_train) + len(validation) == len(train)


def test_features_contain_no_post_submission_information():
    forbidden = {"closed_date", "resolution_hours", "over_72_hours", "status"}
    assert forbidden.isdisjoint(config.FEATURES)
    pipeline = build_logistic_pipeline()
    encoded_columns = pipeline.named_steps["preprocess"].transformers[0][2]
    assert list(encoded_columns) == config.FEATURES


def test_models_train_and_predict_probabilities(cleaned):
    df = cleaned[1].sort_values("created_date").reset_index(drop=True)
    train, test = chronological_split(df)
    for model in (build_logistic_pipeline(), build_random_forest_pipeline(min_samples_leaf=5)):
        model.fit(train[config.FEATURES], train[config.TARGET])
        prob = model.predict_proba(test[config.FEATURES])[:, 1]
        assert len(prob) == len(test)
        assert ((prob >= 0) & (prob <= 1)).all()


def test_evaluate_handles_a_model_that_never_predicts_positive():
    y = pd.Series([0, 0, 1, 1])
    result = evaluate("always 0", y, np.zeros(4, dtype=int))
    assert result["accuracy"] == 0.5
    assert result["precision"] == 0 and result["recall"] == 0 and result["f1"] == 0
    assert result["roc_auc"] is None


# ---------------------------------------------------------------------------
# Sensitivity: label availability at the start of the test period
# ---------------------------------------------------------------------------
def test_label_availability_logic():
    cutoff = pd.Timestamp("2025-08-16 00:00")
    train = pd.DataFrame({
        "created_date": [cutoff - pd.Timedelta(hours=h) for h in (200, 100, 10, 10)],
        "closed_date": [cutoff - pd.Timedelta(hours=150),    # closed before cutoff -> known
                        cutoff + pd.Timedelta(hours=5),      # open, but 100 h > 72 h passed -> known (=1)
                        cutoff + pd.Timedelta(hours=5),      # open, only 10 h passed -> NOT known
                        cutoff - pd.Timedelta(hours=2)],     # closed before cutoff -> known
        "over_72_hours": [0, 1, 0, 0],
    })
    test = pd.DataFrame({"created_date": [cutoff, cutoff + pd.Timedelta(days=1)]})
    info, determinable, closed_by_cutoff = label_availability(train, test)
    assert determinable.tolist() == [True, True, False, True]
    assert closed_by_cutoff.tolist() == [True, False, False, True]
    assert info["n_label_not_determinable_at_cutoff"] == 1


# ---------------------------------------------------------------------------
# Real-data snapshot
# ---------------------------------------------------------------------------
def test_snapshot_checksum_matches():
    snapshot = config.PROJECT_ROOT / "data" / "snapshot" / "nyc311_raw_2026-12-06.csv.gz"
    if not snapshot.exists():
        pytest.skip("snapshot not present")
    with gzip.open(snapshot, "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == EXPECTED_SHA256
