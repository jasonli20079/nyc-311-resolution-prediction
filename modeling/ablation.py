"""
Step 5a - Feature ablation: which features matter most?

Each model is retrained using only a subset of the features and evaluated on
the same chronological test set. Comparing the scores shows how much each
group of features contributes.

Feature sets
  1. Agency only
  2. Complaint type only
  3. Borough + time (borough, submission_hour, day_of_week)
  4. All features except agency
  5. All features except complaint type   (extra drop-one check)
  6. All features                         (the full model)

Both Logistic Regression and the Random Forest (with the settings chosen on
the validation set by modeling.train_model) are trained for each set.

Outputs
  results/ablation_results.csv
  figures/10_feature_ablation.png

Run from the project root (after modeling.train_model):
    python -m modeling.ablation
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from modeling.common import (build_logistic_pipeline, build_random_forest_pipeline,
                             chronological_split, evaluate, load_data, load_rf_params)

FEATURE_SETS = {
    "Agency only": ["agency"],
    "Complaint type only": ["complaint_type"],
    "Borough + time": ["borough", "submission_hour", "day_of_week"],
    "All except agency": ["complaint_type", "borough", "submission_hour", "day_of_week"],
    "All except complaint type": ["agency", "borough", "submission_hour", "day_of_week"],
    "All features": config.FEATURES,
}


# Shorter two-line labels for the x-axis of the figure
TICK_LABELS = {
    "Agency only": "Agency\nonly",
    "Complaint type only": "Complaint\ntype only",
    "Borough + time": "Borough\n+ time",
    "All except agency": "All except\nagency",
    "All except complaint type": "All except\ncomplaint type",
    "All features": "All\nfeatures",
}


def run_ablation():
    df = load_data()
    train, test = chronological_split(df)
    y_train, y_test = train[config.TARGET], test[config.TARGET]
    rf_params = load_rf_params()

    rows = []
    for set_name, features in FEATURE_SETS.items():
        for model_name, builder in [("Logistic Regression", build_logistic_pipeline),
                                    ("Random Forest", build_random_forest_pipeline)]:
            kwargs = rf_params if model_name == "Random Forest" else {}
            model = builder(features, **kwargs).fit(train[features], y_train)
            score = model.predict_proba(test[features])[:, 1]
            pred = model.predict(test[features])
            result = evaluate(model_name, y_test, pred, score)
            result["feature_set"] = set_name
            result["features"] = ", ".join(features)
            result["n_one_hot_columns"] = len(model.named_steps["preprocess"].get_feature_names_out())
            result["pct_predicted_over_72h"] = round(100 * pred.mean(), 2)
            rows.append(result)
            print(f"  {set_name:<27} {model_name:<20} F1={result['f1']:.4f}  ROC AUC={result['roc_auc']:.4f}")

    columns = ["feature_set", "model", "features", "n_one_hot_columns", "accuracy", "precision",
               "recall", "f1", "roc_auc", "pct_predicted_over_72h"]
    return pd.DataFrame(rows)[columns]


def plot_ablation(table, path):
    sets = list(FEATURE_SETS)
    x = np.arange(len(sets))
    width = 0.38
    colors = {"Logistic Regression": "#4C72B0", "Random Forest": "#55A868"}
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2), sharey=False)
    for ax, metric, title in [(axes[0], "roc_auc", "ROC AUC (ranking quality)"),
                              (axes[1], "f1", "F1 score at threshold 0.5")]:
        for i, model in enumerate(["Logistic Regression", "Random Forest"]):
            values = [table[(table.feature_set == s) & (table.model == model)][metric].iloc[0] for s in sets]
            bars = ax.bar(x + (i - 0.5) * width, values, width, label=model, color=colors[model])
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, value + 0.01, f"{value:.3f}",
                        ha="center", va="bottom", fontsize=7.5)
        if metric == "roc_auc":
            ax.axhline(0.5, color="#999999", linestyle="--", linewidth=1, label="Random guessing")
        ax.set_xticks(x)
        ax.set_xticklabels([TICK_LABELS[s] for s in sets], fontsize=8.5)
        ax.set_ylim(0, 1.1)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(loc="upper left", fontsize=8.5, frameon=False, ncol=3)
    fig.suptitle("Feature ablation on the chronological test set", fontsize=13)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    config.ensure_dirs()
    print("Feature ablation (same chronological train/test split for every run):")
    table = run_ablation()
    table.to_csv(config.RESULTS_DIR / "ablation_results.csv", index=False)
    plot_ablation(table, config.FIGURES_DIR / "10_feature_ablation.png")
    print("\n" + table.drop(columns=["features"]).to_string(index=False))


if __name__ == "__main__":
    main()
