"""
Step 4 - Train and evaluate the models.

Question: when a 311 complaint is submitted, can we predict whether it will
take MORE THAN 72 HOURS to be closed?

Features (all known at the moment of submission):
    complaint_type, agency, borough, submission_hour, day_of_week
Target:
    over_72_hours (1 = closed after more than 72 hours, 0 = otherwise)

Leakage rules followed here
  * closed_date and resolution_hours are NEVER used as features.
  * The train/test split is chronological: the earliest 80% of requests
    (by created_date) are used for training and the latest 20% for testing,
    so the model is always tested on "future" complaints.
  * All preprocessing (one-hot encoding) lives inside a scikit-learn
    Pipeline, so it is fitted on the training data only.

Models
  1. Majority-class baseline (always predicts the most common class in training)
  2. Logistic Regression

Outputs
  results/model_metrics.csv, results/model_metrics.json
  results/top_coefficients.csv
  figures/05_confusion_matrices.png
  figures/06_top_coefficients.png
  models/logistic_regression.joblib

Run from the project root:
    python -m modeling.train_model
"""

import json

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

import config


# ---------------------------------------------------------------------------
# Data and split
# ---------------------------------------------------------------------------
def load_data():
    df = pd.read_csv(config.CLEAN_FILE, parse_dates=["created_date"])
    return df.sort_values("created_date").reset_index(drop=True)


def chronological_split(df, test_fraction=config.TEST_FRACTION):
    """Earliest (1 - test_fraction) of rows -> train, latest test_fraction -> test."""
    cutoff_index = int(len(df) * (1 - test_fraction))
    train = df.iloc[:cutoff_index]
    test = df.iloc[cutoff_index:]
    return train, test


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
def build_logistic_pipeline():
    """One-hot encode every feature, then fit a logistic regression.

    submission_hour and day_of_week are also one-hot encoded (treated as
    categories) because their effect is not a straight line: 3 a.m. is not
    "three times" 1 a.m.

    min_frequency=10: categories seen fewer than 10 times in TRAINING are
    grouped together as "infrequent". handle_unknown: categories that only
    appear in the test set are mapped to that infrequent group instead of
    causing an error.
    """
    encoder = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10)
    preprocessor = ColumnTransformer([("one_hot", encoder, config.FEATURES)])
    model = LogisticRegression(max_iter=2000)
    return Pipeline([("preprocess", preprocessor), ("classifier", model)])


def build_baseline():
    return DummyClassifier(strategy="most_frequent")


def evaluate(name, y_true, y_pred, y_score=None):
    """Compute the four required metrics (positive class = over 72 hours)."""
    metrics = {
        "model": name,
        "accuracy": accuracy_score(y_true, y_pred),
        # zero_division=0: if a model never predicts class 1, precision is reported as 0
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "roc_auc": roc_auc_score(y_true, y_score) if y_score is not None else None,
    }
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics.items()}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def plot_confusion_matrices(results, y_test, path):
    fig, axes = plt.subplots(1, len(results), figsize=(6 * len(results), 5))
    labels = ["<= 72 h", "> 72 h"]
    for ax, (name, y_pred) in zip(axes, results.items()):
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
        ConfusionMatrixDisplay(cm, display_labels=labels).plot(ax=ax, colorbar=False, values_format=",")
        ax.set_title(name)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def coefficient_table(pipeline):
    """Pair each one-hot feature name with its logistic-regression coefficient."""
    names = pipeline.named_steps["preprocess"].get_feature_names_out()
    names = [n.replace("one_hot__", "") for n in names]
    coefs = pipeline.named_steps["classifier"].coef_[0]
    table = pd.DataFrame({"feature": names, "coefficient": coefs})
    # exp(coefficient) = how much the odds of ">72 hours" are multiplied by this feature
    table["odds_ratio"] = np.exp(table["coefficient"]).round(4)
    table["coefficient"] = table["coefficient"].round(4)
    return table.sort_values("coefficient", ascending=False).reset_index(drop=True)


def plot_coefficients(table, path, n=12):
    top = pd.concat([table.head(n), table.tail(n)]).sort_values("coefficient")
    fig, ax = plt.subplots(figsize=(10, 8))
    colors = ["#C44E52" if c > 0 else "#4C72B0" for c in top["coefficient"]]
    ax.barh(top["feature"], top["coefficient"], color=colors)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Coefficient (log-odds of taking more than 72 hours)")
    ax.set_title(f"Logistic regression: {n} strongest positive and negative features")
    ax.tick_params(axis="y", labelsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
def main():
    config.ensure_dirs()
    df = load_data()
    train, test = chronological_split(df)

    X_train, y_train = train[config.FEATURES], train[config.TARGET]
    X_test, y_test = test[config.FEATURES], test[config.TARGET]

    split_info = {
        "n_train": len(train),
        "n_test": len(test),
        "train_period": [str(train["created_date"].min()), str(train["created_date"].max())],
        "test_period": [str(test["created_date"].min()), str(test["created_date"].max())],
        "train_pct_over_72h": round(100 * y_train.mean(), 2),
        "test_pct_over_72h": round(100 * y_test.mean(), 2),
    }
    print("Chronological split:")
    for key, value in split_info.items():
        print(f"  {key:<20} {value}")

    # 1. Majority-class baseline
    baseline = build_baseline().fit(X_train, y_train)
    baseline_pred = baseline.predict(X_test)

    # 2. Logistic regression (preprocessing fitted on training data only)
    logreg = build_logistic_pipeline().fit(X_train, y_train)
    logreg_pred = logreg.predict(X_test)
    logreg_score = logreg.predict_proba(X_test)[:, 1]

    metrics = [
        evaluate("Majority-class baseline", y_test, baseline_pred),
        evaluate("Logistic Regression", y_test, logreg_pred, logreg_score),
    ]
    metrics_table = pd.DataFrame(metrics)
    metrics_table.to_csv(config.RESULTS_DIR / "model_metrics.csv", index=False)

    # Extra check: NYPD complaints (about half the data) are almost never
    # slow, so they are "easy". Score both models again on the non-NYPD part
    # of the test set to see how well the model does on the harder cases.
    hard = (X_test["agency"] != "NYPD").to_numpy()
    y_hard = y_test[hard]
    hard_metrics = [
        evaluate("Majority-class baseline (non-NYPD test rows)", y_hard, baseline_pred[hard]),
        evaluate("Logistic Regression (non-NYPD test rows)", y_hard, logreg_pred[hard], logreg_score[hard]),
    ]
    hard_table = pd.DataFrame(hard_metrics)
    hard_table.insert(1, "n_test_rows", int(hard.sum()))
    hard_table.insert(2, "pct_over_72h", round(100 * y_hard.mean(), 2))
    hard_table.to_csv(config.RESULTS_DIR / "model_metrics_non_nypd.csv", index=False)

    cms = {
        "Majority-class baseline": confusion_matrix(y_test, baseline_pred, labels=[0, 1]).tolist(),
        "Logistic Regression": confusion_matrix(y_test, logreg_pred, labels=[0, 1]).tolist(),
    }
    (config.RESULTS_DIR / "model_metrics.json").write_text(json.dumps(
        {"split": split_info, "metrics": metrics, "metrics_non_nypd": hard_metrics,
         "baseline_predicts_class": int(baseline.classes_[baseline.class_prior_.argmax()]),
         "confusion_matrices_[[TN,FP],[FN,TP]]": cms}, indent=2))

    plot_confusion_matrices({"Majority-class baseline": baseline_pred,
                             "Logistic Regression": logreg_pred},
                            y_test, config.FIGURES_DIR / "05_confusion_matrices.png")

    coefs = coefficient_table(logreg)
    coefs.to_csv(config.RESULTS_DIR / "top_coefficients.csv", index=False)
    plot_coefficients(coefs, config.FIGURES_DIR / "06_top_coefficients.png")

    models_dir = config.OUTPUT_DIR / "models"
    models_dir.mkdir(exist_ok=True)
    joblib.dump(logreg, models_dir / "logistic_regression.joblib")

    print("\nTest-set results (positive class = more than 72 hours):")
    print(metrics_table.to_string(index=False))
    print("\nSame metrics on the non-NYPD part of the test set (harder cases):")
    print(hard_table.to_string(index=False))
    print("\nConfusion matrices [[TN, FP], [FN, TP]]:")
    for name, cm in cms.items():
        print(f"  {name:<25} {cm}")


if __name__ == "__main__":
    main()
