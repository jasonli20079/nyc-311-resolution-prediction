"""
Shared building blocks for every modelling script.

Keeping the data split, the preprocessing, the models and the metrics in one
place guarantees that the main comparison, the feature ablation, the error
analysis and the sensitivity analysis all use exactly the same setup.

Leakage rules (apply to every script that imports this module)
  * Features are only things known when the complaint is submitted.
    closed_date / resolution_hours are never used as features.
  * The test set is the latest 20% of requests by created_date.
  * Every choice (Random Forest settings, decision threshold) is made on a
    VALIDATION set = the latest 20% of the TRAINING period. The test set is
    used only once, for the final numbers.
  * Preprocessing is inside a scikit-learn Pipeline, so it is fitted on the
    training rows only.
"""

import json

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

import config

VALIDATION_FRACTION = 0.20  # last 20% of the training period -> validation set

# Random Forest settings tried on the validation set (never on the test set).
RF_N_ESTIMATORS = 300
RF_GRID = [
    {"min_samples_leaf": leaf, "max_depth": depth}
    for leaf in (1, 5, 20)
    for depth in (None, 20)
]
RF_PARAMS_FILE = "rf_selected_params.json"


# ---------------------------------------------------------------------------
# Data and splits
# ---------------------------------------------------------------------------
def load_data():
    """Cleaned data sorted by submission time (oldest first)."""
    df = pd.read_csv(config.CLEAN_FILE, parse_dates=["created_date", "closed_date"])
    return df.sort_values("created_date").reset_index(drop=True)


def chronological_split(df, test_fraction=config.TEST_FRACTION):
    """Earliest (1 - test_fraction) of rows -> first part, latest test_fraction -> second part."""
    cutoff_index = int(len(df) * (1 - test_fraction))
    return df.iloc[:cutoff_index], df.iloc[cutoff_index:]


def validation_split(train):
    """Split the TRAINING rows again in time: sub-train (first 80%) and validation (last 20%)."""
    return chronological_split(train, VALIDATION_FRACTION)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
def build_preprocessor(features=None):
    """One-hot encode the given features (all categorical, including hour and weekday).

    min_frequency=10: categories seen fewer than 10 times in training share one
    "infrequent" column; categories that only appear later are mapped to it.
    """
    features = features or config.FEATURES
    encoder = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10)
    return ColumnTransformer([("one_hot", encoder, list(features))])


def build_logistic_pipeline(features=None):
    return Pipeline([
        ("preprocess", build_preprocessor(features)),
        ("classifier", LogisticRegression(max_iter=2000)),
    ])


def build_random_forest_pipeline(features=None, min_samples_leaf=1, max_depth=None):
    """Random Forest on the same one-hot features.

    A forest of decision trees can learn combinations of features (for example
    "this complaint type is slow only for this agency"), which Logistic
    Regression cannot, because it only adds up one weight per category.
    """
    forest = RandomForestClassifier(
        n_estimators=RF_N_ESTIMATORS,
        min_samples_leaf=min_samples_leaf,
        max_depth=max_depth,
        max_features="sqrt",
        n_jobs=-1,
        random_state=config.RANDOM_STATE,
    )
    return Pipeline([("preprocess", build_preprocessor(features)), ("classifier", forest)])


def build_baseline():
    """Always predicts the most common class of the training data."""
    return DummyClassifier(strategy="most_frequent")


def load_rf_params():
    """Random Forest settings chosen on the validation set by modeling.train_model."""
    path = config.RESULTS_DIR / RF_PARAMS_FILE
    if not path.exists():
        raise SystemExit(f"{path} not found - run `python -m modeling.train_model` first.")
    params = json.loads(path.read_text())
    return {"min_samples_leaf": params["min_samples_leaf"], "max_depth": params["max_depth"]}


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def evaluate(name, y_true, y_pred, y_score=None):
    """Accuracy, precision, recall, F1 (positive class = over 72 hours) and ROC AUC."""
    metrics = {
        "model": name,
        "accuracy": accuracy_score(y_true, y_pred),
        # zero_division=0: if a model never predicts class 1, precision is reported as 0
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        # ROC AUC needs both classes present and a probability score
        "roc_auc": (roc_auc_score(y_true, y_score)
                    if y_score is not None and len(set(y_true)) == 2 else None),
    }
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items()}
