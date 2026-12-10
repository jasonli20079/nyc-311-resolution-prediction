"""
Step 5c - Sensitivity analysis: how robust are the results?

The research question and the 72-hour target are NOT changed. Each experiment
changes one thing and re-evaluates on the chronological test set.

A. Zero-hour closures   - requests closed the same second they were opened.
B. Very long closures   - requests that took more than one year (8,760 h).
   For A and B: (i) the original models scored on the test set without those
   rows, and (ii) models retrained without those rows, scored on the same
   reduced test set (so (i) and (ii) are directly comparable).
C. Decision threshold   - the threshold that maximises F1 is chosen on the
   VALIDATION set (last 20% of the training period). The model is then
   refit on all training rows and the chosen threshold is applied to the
   test set once. The test set is never used to pick the threshold.
D. Label availability   - at the moment the test period starts (the cutoff),
   would every training label have been known? A label is known at the cutoff
   if the request was already closed (closed_date <= cutoff), or if 72 hours
   had already passed since submission (then it is certainly "> 72 h", even
   if still open). Models are retrained on:
     D1. only training rows whose label was determinable at the cutoff;
     D2. only training rows already CLOSED by the cutoff (a naive approach
         that throws away slow requests that were still open).

Outputs
  results/sensitivity_results.csv
  results/threshold_validation.csv
  results/label_availability.json
  figures/12_threshold_validation.png

Run from the project root (after modeling.train_model):
    python -m modeling.sensitivity
"""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

import config
from modeling.common import (build_logistic_pipeline, build_random_forest_pipeline,
                             chronological_split, evaluate, load_data, load_rf_params,
                             validation_split)

ONE_YEAR_HOURS = 365 * 24
THRESHOLDS = np.round(np.arange(0.05, 0.951, 0.01), 2)


def make_model(name, rf_params):
    if name == "Logistic Regression":
        return build_logistic_pipeline()
    return build_random_forest_pipeline(**rf_params)


def fit_and_evaluate(scenario, model_name, train, test, rf_params, threshold=0.5, model=None):
    """Fit (unless a fitted model is given) and evaluate on `test`; return one result row."""
    if model is None:
        model = make_model(model_name, rf_params).fit(train[config.FEATURES], train[config.TARGET])
    score = model.predict_proba(test[config.FEATURES])[:, 1]
    pred = (score >= threshold).astype(int)
    row = evaluate(model_name, test[config.TARGET], pred, score)
    row.update({
        "scenario": scenario,
        "threshold": threshold,
        "n_train": len(train),
        "train_pct_over_72h": round(100 * train[config.TARGET].mean(), 2),
        "n_test": len(test),
        "test_pct_over_72h": round(100 * test[config.TARGET].mean(), 2),
    })
    return row, model


# ---------------------------------------------------------------------------
# C. Threshold selection on the validation set
# ---------------------------------------------------------------------------
def threshold_curve(model_name, train, rf_params):
    sub_train, validation = validation_split(train)
    model = make_model(model_name, rf_params).fit(sub_train[config.FEATURES], sub_train[config.TARGET])
    score = model.predict_proba(validation[config.FEATURES])[:, 1]
    y = validation[config.TARGET]
    rows = []
    for t in THRESHOLDS:
        pred = (score >= t).astype(int)
        rows.append({"model": model_name, "threshold": t,
                     "precision": precision_score(y, pred, zero_division=0),
                     "recall": recall_score(y, pred, zero_division=0),
                     "f1": f1_score(y, pred, zero_division=0)})
    table = pd.DataFrame(rows)
    best = table.loc[table["f1"].idxmax()]
    return table, float(best["threshold"])


def plot_thresholds(curves, chosen, path):
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharey=True)
    for ax, model in zip(axes, ["Logistic Regression", "Random Forest"]):
        data = curves[curves["model"] == model]
        ax.plot(data["threshold"], data["precision"], label="Precision", color="#4C72B0")
        ax.plot(data["threshold"], data["recall"], label="Recall", color="#C44E52")
        ax.plot(data["threshold"], data["f1"], label="F1", color="black", linewidth=2)
        ax.axvline(0.5, color="#999999", linestyle="--", linewidth=1, label="Default threshold 0.5")
        ax.axvline(chosen[model], color="#55A868", linestyle="-", linewidth=1.5,
                   label=f"Best validation F1 at {chosen[model]:.2f}")
        ax.set_title(model)
        ax.set_xlabel("Decision threshold (predict > 72 h if probability >= threshold)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8.5, loc="lower center")
    axes[0].set_ylabel("Score on validation set")
    fig.suptitle("Threshold selection on the chronological validation set "
                 "(last 20% of the training period; test set not used)", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# D. Label availability at the start of the test period
# ---------------------------------------------------------------------------
def label_availability(train, test):
    cutoff = test["created_date"].min()
    closed_by_cutoff = train["closed_date"] <= cutoff
    hours_open_at_cutoff = (cutoff - train["created_date"]).dt.total_seconds() / 3600
    known_over_72 = hours_open_at_cutoff >= config.THRESHOLD_HOURS   # 72 h already passed
    determinable = closed_by_cutoff | known_over_72
    still_open = ~closed_by_cutoff
    info = {
        "cutoff_first_test_request": str(cutoff),
        "n_train": int(len(train)),
        "n_closed_by_cutoff": int(closed_by_cutoff.sum()),
        "n_still_open_at_cutoff": int(still_open.sum()),
        "n_still_open_but_label_known_(>72h_elapsed)": int((still_open & known_over_72).sum()),
        "n_label_not_determinable_at_cutoff": int((~determinable).sum()),
        "pct_label_not_determinable": round(100 * (~determinable).mean(), 3),
        "pct_over_72h_all_training_rows": round(100 * train[config.TARGET].mean(), 2),
        "pct_over_72h_determinable_rows": round(100 * train.loc[determinable, config.TARGET].mean(), 2),
        "pct_over_72h_closed_by_cutoff_rows": round(100 * train.loc[closed_by_cutoff, config.TARGET].mean(), 2),
        "label_of_still_open_rows_pct_over_72h": round(100 * train.loc[still_open, config.TARGET].mean(), 2),
    }
    return info, determinable, closed_by_cutoff


# ---------------------------------------------------------------------------
def main():
    config.ensure_dirs()
    df = load_data()
    train, test = chronological_split(df)
    rf_params = load_rf_params()
    models = ["Logistic Regression", "Random Forest"]
    rows = []

    # Original models (reference rows, identical to modeling.train_model)
    original = {}
    for name in models:
        row, original[name] = fit_and_evaluate("Original (all rows)", name, train, test, rf_params)
        rows.append(row)

    # A and B: zero-hour and > 1 year closures
    for label, mask_fn in [
        ("zero-hour closures", lambda d: d["resolution_hours"] == 0),
        ("closures > 1 year", lambda d: d["resolution_hours"] > ONE_YEAR_HOURS),
    ]:
        train_keep, test_keep = train[~mask_fn(train)], test[~mask_fn(test)]
        print(f"{label}: {int(mask_fn(train).sum())} training rows and "
              f"{int(mask_fn(test).sum())} test rows removed "
              f"(their % over 72 h: {100 * df.loc[mask_fn(df), config.TARGET].mean():.1f}%)")
        for name in models:
            row, _ = fit_and_evaluate(f"Original model, test without {label}", name,
                                      train, test_keep, rf_params, model=original[name])
            rows.append(row)
            row, _ = fit_and_evaluate(f"Retrained without {label}", name, train_keep, test_keep, rf_params)
            rows.append(row)

    # C: threshold chosen on the validation set
    curves, chosen = [], {}
    for name in models:
        table, chosen[name] = threshold_curve(name, train, rf_params)
        curves.append(table)
        row, _ = fit_and_evaluate("Threshold chosen on validation set", name, train, test, rf_params,
                                  threshold=chosen[name], model=original[name])
        rows.append(row)
        print(f"{name}: best validation-F1 threshold = {chosen[name]:.2f}")
    curves = pd.concat(curves, ignore_index=True).round(4)
    curves.to_csv(config.RESULTS_DIR / "threshold_validation.csv", index=False)
    plot_thresholds(curves, chosen, config.FIGURES_DIR / "12_threshold_validation.png")

    # D: only labels that were available at the start of the test period
    info, determinable, closed_by_cutoff = label_availability(train, test)
    (config.RESULTS_DIR / "label_availability.json").write_text(json.dumps(info, indent=2))
    print("Label availability at the cutoff:", json.dumps(info, indent=2))
    for name in models:
        row, _ = fit_and_evaluate("Train only on labels determinable at cutoff", name,
                                  train[determinable], test, rf_params)
        rows.append(row)
        row, _ = fit_and_evaluate("Train only on requests closed by cutoff (naive)", name,
                                  train[closed_by_cutoff], test, rf_params)
        rows.append(row)

    columns = ["scenario", "model", "threshold", "n_train", "train_pct_over_72h", "n_test",
               "test_pct_over_72h", "accuracy", "precision", "recall", "f1", "roc_auc"]
    results = pd.DataFrame(rows)[columns]
    results.to_csv(config.RESULTS_DIR / "sensitivity_results.csv", index=False)
    print("\n" + results.to_string(index=False))


if __name__ == "__main__":
    main()
