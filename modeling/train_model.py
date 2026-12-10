"""
Step 4 - Train and compare the models on the chronological test set.

Question: using only information available when a 311 complaint is submitted,
can we predict whether its administrative closure will take MORE THAN 72 HOURS?

Features (all known at submission):
    complaint_type, agency, borough, submission_hour, day_of_week
Target:
    over_72_hours (1 = closed after more than 72 hours, 0 = otherwise)

Models (all trained on the same training rows, tested on the same test rows)
  1. Majority-class baseline  (always predicts the most common training class)
  2. Logistic Regression       (unchanged from the first version of the project)
  3. Random Forest             (settings chosen on a validation set, NOT the test set)

How the Random Forest settings are chosen
  The training period is split again in time: the first 80% of training rows
  ("sub-train") fit each candidate forest and the last 20% ("validation")
  score it by ROC AUC. The best setting is then refit on ALL training rows.
  The test set is not touched until the final evaluation.

Outputs
  results/model_metrics.csv, results/model_metrics.json
  results/model_metrics_non_nypd.csv
  results/rf_validation.csv, results/rf_selected_params.json
  results/test_predictions.csv        (per-request test predictions, used by
                                       the error and sensitivity analyses)
  results/top_coefficients.csv
  figures/05_confusion_matrices.png
  figures/06_top_coefficients.png
  figures/07_model_comparison.png
  figures/08_roc_curves.png
  figures/09_precision_recall_curves.png
  models/*.joblib                     (git-ignored)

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
from sklearn.metrics import (ConfusionMatrixDisplay, average_precision_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score, roc_curve)

import config
from modeling.common import (RF_GRID, RF_PARAMS_FILE, build_baseline, build_logistic_pipeline,
                             build_random_forest_pipeline, chronological_split, evaluate,
                             load_data, validation_split)

MODEL_COLORS = {"Majority-class baseline": "#999999",
                "Logistic Regression": "#4C72B0",
                "Random Forest": "#55A868"}


# ---------------------------------------------------------------------------
# Random Forest settings: chosen on the validation set only
# ---------------------------------------------------------------------------
def choose_random_forest_params(train):
    sub_train, validation = validation_split(train)
    rows = []
    for params in RF_GRID:
        model = build_random_forest_pipeline(**params)
        model.fit(sub_train[config.FEATURES], sub_train[config.TARGET])
        score = model.predict_proba(validation[config.FEATURES])[:, 1]
        rows.append({**params, "validation_roc_auc": round(roc_auc_score(validation[config.TARGET], score), 4)})
        print(f"  RF {params}: validation ROC AUC = {rows[-1]['validation_roc_auc']}")
    table = pd.DataFrame(rows)
    best = table.loc[table["validation_roc_auc"].idxmax()]
    chosen = {"min_samples_leaf": int(best["min_samples_leaf"]),
              "max_depth": None if pd.isna(best["max_depth"]) else int(best["max_depth"])}
    info = {**chosen, "validation_roc_auc": float(best["validation_roc_auc"]),
            "n_sub_train": len(sub_train), "n_validation": len(validation),
            "validation_period": [str(validation["created_date"].min()),
                                  str(validation["created_date"].max())]}
    return table, info


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def plot_confusion_matrices(predictions, y_test, path):
    fig, axes = plt.subplots(1, len(predictions), figsize=(5.5 * len(predictions), 4.8))
    for ax, (name, y_pred) in zip(axes, predictions.items()):
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
        ConfusionMatrixDisplay(cm, display_labels=["<= 72 h", "> 72 h"]).plot(
            ax=ax, colorbar=False, values_format=",")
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


def plot_model_comparison(metrics_table, path):
    metric_names = ["accuracy", "precision", "recall", "f1", "roc_auc"]
    labels = ["Accuracy", "Precision", "Recall", "F1", "ROC AUC"]
    x = np.arange(len(metric_names))
    width = 0.26
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, row in enumerate(metrics_table.itertuples()):
        values = [getattr(row, m) if pd.notna(getattr(row, m)) else 0 for m in metric_names]
        bars = ax.bar(x + (i - 1) * width, values, width, label=row.model,
                      color=MODEL_COLORS.get(row.model))
        for bar, value, metric in zip(bars, values, metric_names):
            text = "n/a" if metric == "roc_auc" and pd.isna(getattr(row, metric)) else f"{value:.3f}"
            ax.text(bar.get_x() + bar.get_width() / 2, value + 0.01, text,
                    ha="center", va="bottom", fontsize=7.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.17)
    ax.set_ylabel("Score on chronological test set")
    ax.set_title("Model comparison (test set: Aug 16 - Dec 31, 2025; positive class = more than 72 h)")
    ax.legend(loc="upper center", ncol=3, fontsize=9, frameon=False)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_roc_curves(y_test, scores, path):
    fig, ax = plt.subplots(figsize=(6.5, 6))
    for name, score in scores.items():
        fpr, tpr, _ = roc_curve(y_test, score)
        ax.plot(fpr, tpr, color=MODEL_COLORS[name], linewidth=2,
                label=f"{name} (AUC = {roc_auc_score(y_test, score):.3f})")
    ax.plot([0, 1], [0, 1], color="#999999", linestyle="--", label="Baseline / random (AUC = 0.500)")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate (recall)")
    ax.set_title("ROC curves on the test set")
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_precision_recall_curves(y_test, scores, predictions, path):
    fig, ax = plt.subplots(figsize=(6.5, 6))
    for name, score in scores.items():
        precision, recall, _ = precision_recall_curve(y_test, score)
        ap = average_precision_score(y_test, score)
        ax.plot(recall, precision, color=MODEL_COLORS[name], linewidth=2,
                label=f"{name} (average precision = {ap:.3f})")
        # mark the operating point used in the metrics table (threshold 0.5)
        pred = predictions[name]
        tp = int(((pred == 1) & (y_test == 1)).sum())
        ax.plot(tp / max(int(y_test.sum()), 1), tp / max(int(pred.sum()), 1), "o",
                color=MODEL_COLORS[name], markersize=8, markeredgecolor="black")
    prevalence = float(np.mean(y_test))
    ax.axhline(prevalence, color="#999999", linestyle="--",
               label=f"Random classifier (precision = {prevalence:.3f})")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_ylim(0, 1.02)
    ax.set_title("Precision-recall curves on the test set\n(dots = default threshold 0.5)")
    ax.legend(loc="lower left", fontsize=9)
    ax.grid(alpha=0.3)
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
    logreg_score = logreg.predict_proba(X_test)[:, 1]
    logreg_pred = logreg.predict(X_test)

    # 3. Random forest: pick settings on the validation set, then refit on all training rows
    print("\nChoosing Random Forest settings on the validation set (last 20% of training period):")
    rf_table, rf_info = choose_random_forest_params(train)
    rf_table.to_csv(config.RESULTS_DIR / "rf_validation.csv", index=False)
    (config.RESULTS_DIR / RF_PARAMS_FILE).write_text(json.dumps(rf_info, indent=2))
    print(f"  chosen: min_samples_leaf={rf_info['min_samples_leaf']}, max_depth={rf_info['max_depth']}")
    forest = build_random_forest_pipeline(min_samples_leaf=rf_info["min_samples_leaf"],
                                          max_depth=rf_info["max_depth"]).fit(X_train, y_train)
    forest_score = forest.predict_proba(X_test)[:, 1]
    forest_pred = forest.predict(X_test)

    predictions = {"Majority-class baseline": baseline_pred,
                   "Logistic Regression": logreg_pred,
                   "Random Forest": forest_pred}
    scores = {"Logistic Regression": logreg_score, "Random Forest": forest_score}

    metrics = [evaluate(name, y_test, pred, scores.get(name)) for name, pred in predictions.items()]
    metrics_table = pd.DataFrame(metrics)
    metrics_table.to_csv(config.RESULTS_DIR / "model_metrics.csv", index=False)

    # NYPD complaints (about half the data) are almost never slow, so they are
    # "easy". Score every model again on the non-NYPD part of the test set.
    hard = (X_test["agency"] != "NYPD").to_numpy()
    y_hard = y_test[hard]
    hard_metrics = [evaluate(f"{name} (non-NYPD test rows)", y_hard, pred[hard],
                             scores[name][hard] if name in scores else None)
                    for name, pred in predictions.items()]
    hard_table = pd.DataFrame(hard_metrics)
    hard_table.insert(1, "n_test_rows", int(hard.sum()))
    hard_table.insert(2, "pct_over_72h", round(100 * y_hard.mean(), 2))
    hard_table.to_csv(config.RESULTS_DIR / "model_metrics_non_nypd.csv", index=False)

    cms = {name: confusion_matrix(y_test, pred, labels=[0, 1]).tolist()
           for name, pred in predictions.items()}
    (config.RESULTS_DIR / "model_metrics.json").write_text(json.dumps(
        {"split": split_info, "metrics": metrics, "metrics_non_nypd": hard_metrics,
         "baseline_predicts_class": int(baseline.classes_[baseline.class_prior_.argmax()]),
         "random_forest_settings": rf_info,
         "confusion_matrices_[[TN,FP],[FN,TP]]": cms}, indent=2))

    # Per-request test predictions (used by error_analysis.py and sensitivity.py)
    out = test[["unique_key", "created_date", "agency", "borough", "complaint_type",
                "resolution_hours", config.TARGET]].copy()
    out["prob_logistic"] = logreg_score.round(5)
    out["pred_logistic"] = logreg_pred
    out["prob_forest"] = forest_score.round(5)
    out["pred_forest"] = forest_pred
    out.to_csv(config.RESULTS_DIR / "test_predictions.csv", index=False)

    # Figures
    plot_confusion_matrices(predictions, y_test, config.FIGURES_DIR / "05_confusion_matrices.png")
    coefs = coefficient_table(logreg)
    coefs.to_csv(config.RESULTS_DIR / "top_coefficients.csv", index=False)
    plot_coefficients(coefs, config.FIGURES_DIR / "06_top_coefficients.png")
    plot_model_comparison(metrics_table, config.FIGURES_DIR / "07_model_comparison.png")
    plot_roc_curves(y_test, scores, config.FIGURES_DIR / "08_roc_curves.png")
    plot_precision_recall_curves(y_test, scores, predictions,
                                 config.FIGURES_DIR / "09_precision_recall_curves.png")

    models_dir = config.OUTPUT_DIR / "models"
    models_dir.mkdir(exist_ok=True)
    joblib.dump(logreg, models_dir / "logistic_regression.joblib")
    joblib.dump(forest, models_dir / "random_forest.joblib")

    print("\nTest-set results (positive class = more than 72 hours):")
    print(metrics_table.to_string(index=False))
    print("\nSame metrics on the non-NYPD part of the test set (harder cases):")
    print(hard_table.to_string(index=False))
    print("\nConfusion matrices [[TN, FP], [FN, TP]]:")
    for name, cm in cms.items():
        print(f"  {name:<25} {cm}")


if __name__ == "__main__":
    main()
