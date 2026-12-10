"""
Step 5b - Error analysis: where does the model make mistakes?

Uses the per-request test-set predictions saved by modeling.train_model
(results/test_predictions.csv), so it analyses exactly the models that were
evaluated, at the default threshold of 0.5.

For each group (agency, borough, and the 15 most common complaint types in
the test set) it reports:
  n                 number of test requests in the group (sample size)
  actual_over_72h   how many really took more than 72 hours
  false_positives   predicted > 72 h but actually closed within 72 h
  false_negatives   predicted <= 72 h but actually took more than 72 h
  fp_rate           false positives / actual negatives   (false alarm rate)
  fn_rate           false negatives / actual positives   (miss rate)
  error_rate        (false positives + false negatives) / n
Groups with fewer than 30 test requests are flagged as "small sample".

Outputs
  results/error_analysis_by_agency.csv
  results/error_analysis_by_borough.csv
  results/error_analysis_by_complaint_type.csv
  results/error_analysis_summary.json  (totals, and how often every request of
                                        a complaint type gets the same prediction)
  figures/11_error_analysis_by_agency.png   (Logistic Regression)

Run from the project root (after modeling.train_model):
    python -m modeling.error_analysis
"""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config

MODELS = {"Logistic Regression": "pred_logistic", "Random Forest": "pred_forest"}
SMALL_SAMPLE = 30
TOP_COMPLAINT_TYPES = 15


def group_errors(df, group_column, pred_column):
    """False positives / negatives and rates for every value of group_column."""
    y = df[config.TARGET]
    pred = df[pred_column]
    work = pd.DataFrame({
        "group": df[group_column],
        "actual_pos": y == 1,
        "actual_neg": y == 0,
        "pred_pos": pred == 1,
        "fp": (pred == 1) & (y == 0),
        "fn": (pred == 0) & (y == 1),
        "tp": (pred == 1) & (y == 1),
    })
    table = work.groupby("group").agg(
        n=("fp", "size"),
        actual_over_72h=("actual_pos", "sum"),
        predicted_over_72h=("pred_pos", "sum"),
        true_positives=("tp", "sum"),
        false_positives=("fp", "sum"),
        false_negatives=("fn", "sum"),
        actual_negatives=("actual_neg", "sum"),
    )
    table["pct_actual_over_72h"] = 100 * table["actual_over_72h"] / table["n"]
    table["fp_rate"] = table["false_positives"] / table["actual_negatives"].replace(0, np.nan)
    table["fn_rate"] = table["false_negatives"] / table["actual_over_72h"].replace(0, np.nan)
    table["error_rate"] = (table["false_positives"] + table["false_negatives"]) / table["n"]
    table["accuracy"] = 1 - table["error_rate"]
    table["small_sample"] = table["n"] < SMALL_SAMPLE
    table = table.drop(columns=["actual_negatives"]).round(4)
    table.index.name = group_column
    return table.sort_values("n", ascending=False).reset_index()


def analyse(df, group_column):
    """Run group_errors for both models and stack the results."""
    frames = []
    for model, pred_column in MODELS.items():
        table = group_errors(df, group_column, pred_column)
        table.insert(0, "model", model)
        frames.append(table)
    return pd.concat(frames, ignore_index=True)


def plot_agency_errors(table, path, min_n=20):
    data = table[(table["model"] == "Logistic Regression") & (table["n"] >= min_n)]
    data = data.sort_values("error_rate")
    labels = [f"{a} (n={n:,})" for a, n in zip(data["agency"], data["n"])]
    y = np.arange(len(data))

    fig, axes = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw={"width_ratios": [1.2, 1]})
    # Left: counts of each error type
    axes[0].barh(y, data["false_negatives"], color="#C44E52", label="False negatives (missed slow complaints)")
    axes[0].barh(y, data["false_positives"], left=data["false_negatives"], color="#DD8452",
                 label="False positives (false alarms)")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(labels, fontsize=9)
    axes[0].set_xlabel("Number of test-set errors")
    axes[0].set_title("Errors by agency (count)")
    axes[0].legend(loc="lower right", fontsize=8.5)
    for yi, (fn, fp) in enumerate(zip(data["false_negatives"], data["false_positives"])):
        axes[0].text(fn + fp, yi, f"  {fn} FN / {fp} FP", va="center", fontsize=8)
    axes[0].set_xlim(0, (data["false_negatives"] + data["false_positives"]).max() * 1.35)

    # Right: error rate and actual share of slow complaints
    axes[1].barh(y, 100 * data["error_rate"], color="#8172B2", label="Error rate")
    axes[1].scatter(data["pct_actual_over_72h"], y, color="black", marker="|", s=200, zorder=3,
                    label="% actually > 72 h")
    axes[1].set_yticks(y)
    axes[1].set_yticklabels([])
    axes[1].set_xlabel("Percent of the agency's test requests")
    axes[1].set_title("Error rate by agency")
    axes[1].set_xlim(0, 105)
    for yi, rate in enumerate(data["error_rate"]):
        if rate >= 0.08:   # label inside the bar so it never overlaps the black tick
            axes[1].text(100 * rate - 0.8, yi, f"{100 * rate:.1f}%", va="center", ha="right",
                         fontsize=8, color="white")
        else:
            axes[1].text(100 * rate + 0.8, yi, f"{100 * rate:.1f}%", va="center", fontsize=8)
    axes[1].legend(loc="lower right", fontsize=8.5)

    fig.suptitle(f"Logistic Regression errors on the test set, agencies with at least {min_n} test requests",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def summary(df):
    """Overall error counts, and how much the prediction varies WITHIN a complaint type."""
    result = {}
    for model, pred_column in MODELS.items():
        y, pred = df[config.TARGET], df[pred_column]
        # For each complaint type: does the model give every test request the same prediction?
        per_type = df.groupby("complaint_type")[pred_column].agg(["nunique", "size"])
        uniform_types = per_type[per_type["nunique"] == 1]
        result[model] = {
            "n_test": int(len(df)),
            "false_positives": int(((pred == 1) & (y == 0)).sum()),
            "false_negatives": int(((pred == 0) & (y == 1)).sum()),
            "n_complaint_types_in_test": int(len(per_type)),
            "n_types_with_one_prediction_for_all_requests": int(len(uniform_types)),
            "pct_test_requests_in_such_types": round(100 * uniform_types["size"].sum() / len(df), 2),
            "pct_of_errors_in_such_types": round(100 * (
                (pred != y) & df["complaint_type"].isin(uniform_types.index)).sum()
                / max(int((pred != y).sum()), 1), 2),
        }
    return result


def main():
    config.ensure_dirs()
    path = config.RESULTS_DIR / "test_predictions.csv"
    if not path.exists():
        raise SystemExit(f"{path} not found - run `python -m modeling.train_model` first.")
    df = pd.read_csv(path)

    by_agency = analyse(df, "agency")
    by_borough = analyse(df, "borough")
    common_types = df["complaint_type"].value_counts().head(TOP_COMPLAINT_TYPES).index
    by_type = analyse(df[df["complaint_type"].isin(common_types)], "complaint_type")

    by_agency.to_csv(config.RESULTS_DIR / "error_analysis_by_agency.csv", index=False)
    by_borough.to_csv(config.RESULTS_DIR / "error_analysis_by_borough.csv", index=False)
    by_type.to_csv(config.RESULTS_DIR / "error_analysis_by_complaint_type.csv", index=False)
    plot_agency_errors(by_agency, config.FIGURES_DIR / "11_error_analysis_by_agency.png")
    totals = summary(df)
    (config.RESULTS_DIR / "error_analysis_summary.json").write_text(json.dumps(totals, indent=2))
    print("Summary:", json.dumps(totals, indent=2))

    show = ["n", "actual_over_72h", "false_positives", "false_negatives", "fp_rate", "fn_rate", "error_rate"]
    for title, table, column in [("agency", by_agency, "agency"), ("borough", by_borough, "borough"),
                                 ("complaint type (15 most common)", by_type, "complaint_type")]:
        lr = table[table["model"] == "Logistic Regression"]
        print(f"\nLogistic Regression errors by {title}:")
        print(lr[[column] + show].to_string(index=False))

    lr_types = by_type[(by_type["model"] == "Logistic Regression") & (by_type["n"] >= 50)]
    print("\nHighest error rates among common complaint types (n >= 50, Logistic Regression):")
    print(lr_types.nlargest(5, "error_rate")[["complaint_type"] + show].to_string(index=False))


if __name__ == "__main__":
    main()
