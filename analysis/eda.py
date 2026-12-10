"""
Step 3 - Exploratory data analysis with Matplotlib.

Reads the cleaned CSV and produces:
  figures/01_resolution_time_histogram.png
  figures/02_median_by_complaint_type.png
  figures/03_borough_comparison.png
  figures/04_median_by_agency.png
  results/summary_statistics.csv
  results/eda_summary.json
  results/eda_by_complaint_type.csv, eda_by_borough.csv, eda_by_agency.csv
  results/eda_by_day_of_week.csv, eda_by_submission_hour.csv

The EDA works directly from the cleaned CSV, so it runs even if PostgreSQL
is not installed. The SQL queries in sql/03_analysis_queries.sql compute
the same group statistics inside the database.

Run from the project root:
    python -m analysis.eda
"""

import json

import matplotlib

matplotlib.use("Agg")  # save figures to files without needing a screen
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config

TOP_N_TYPES = 15  # how many complaint types to show in the bar chart


def load_clean_data():
    df = pd.read_csv(config.CLEAN_FILE, parse_dates=["created_date", "closed_date"])
    return df


def group_stats(df, column):
    """Count, mean, median and % over 72 hours for each value of `column`."""
    stats = df.groupby(column).agg(
        n_requests=("resolution_hours", "size"),
        mean_hours=("resolution_hours", "mean"),
        median_hours=("resolution_hours", "median"),
        pct_over_72h=(config.TARGET, "mean"),
    )
    stats["pct_over_72h"] *= 100
    return stats.round(2)


def summary_statistics(df):
    hours = df["resolution_hours"]
    summary = {
        "n_requests": int(len(df)),
        "date_range": [str(df["created_date"].min()), str(df["created_date"].max())],
        "mean_hours": round(float(hours.mean()), 2),
        "median_hours": round(float(hours.median()), 2),
        "std_hours": round(float(hours.std()), 2),
        "p25_hours": round(float(hours.quantile(0.25)), 2),
        "p75_hours": round(float(hours.quantile(0.75)), 2),
        "p90_hours": round(float(hours.quantile(0.90)), 2),
        "max_hours": round(float(hours.max()), 2),
        "n_over_72h": int(df[config.TARGET].sum()),
        "pct_over_72h": round(100 * float(df[config.TARGET].mean()), 2),
        "pct_closed_within_24h": round(100 * float((hours <= 24).mean()), 2),
        "n_complaint_types": int(df["complaint_type"].nunique()),
        "n_agencies": int(df["agency"].nunique()),
    }
    return summary


def plot_histogram(df, path):
    hours = df["resolution_hours"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))

    # Left: first 30 days on a normal (linear) axis.
    shown = hours[hours <= 720]
    axes[0].hist(shown, bins=60, color="#4C72B0", edgecolor="white")
    axes[0].axvline(config.THRESHOLD_HOURS, color="#C44E52", linestyle="--", label="72 hours")
    axes[0].set_title(f"Resolution time, first 30 days ({len(shown) / len(hours):.1%} of requests)")
    axes[0].set_xlabel("Hours from submission to closing")
    axes[0].set_ylabel("Number of requests")
    axes[0].legend()

    # Right: all requests on a log scale, because the distribution is very skewed.
    positive = hours[hours > 0]
    bins = np.logspace(np.log10(max(positive.min(), 0.01)), np.log10(positive.max()), 60)
    axes[1].hist(positive, bins=bins, color="#55A868", edgecolor="white")
    axes[1].axvline(config.THRESHOLD_HOURS, color="#C44E52", linestyle="--", label="72 hours")
    axes[1].set_xscale("log")
    axes[1].set_title("Resolution time, all requests (log scale)")
    axes[1].set_xlabel("Hours (log scale)")
    axes[1].set_ylabel("Number of requests")
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_complaint_types(type_stats, path):
    # The most common complaint types, sorted by median resolution time.
    top = type_stats.nlargest(TOP_N_TYPES, "n_requests").sort_values("median_hours")
    fig, ax = plt.subplots(figsize=(10, 7))
    colors = ["#C44E52" if m > config.THRESHOLD_HOURS else "#4C72B0" for m in top["median_hours"]]
    ax.barh(top.index, top["median_hours"], color=colors)
    ax.axvline(config.THRESHOLD_HOURS, color="black", linestyle="--", linewidth=1, label="72 hours")
    ax.set_xscale("symlog", linthresh=10)  # keeps both short and long medians readable
    ax.set_xlabel("Median resolution time (hours, symmetric log scale)")
    ax.set_title(f"Median resolution time for the {TOP_N_TYPES} most common complaint types")
    for y, (value, n) in enumerate(zip(top["median_hours"], top["n_requests"])):
        ax.text(value, y, f"  {value:,.1f} h  (n={n:,})", va="center", fontsize=8)
    ax.set_xlim(0, top["median_hours"].max() * 4)  # leave room for the labels
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_boroughs(borough_stats, path):
    stats = borough_stats.sort_values("median_hours")
    # Show the sample size under each name (UNSPECIFIED is usually very small).
    stats.index = [f"{name}\n(n={n:,})" for name, n in zip(stats.index, stats["n_requests"])]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].bar(stats.index, stats["median_hours"], color="#4C72B0")
    axes[0].set_title("Median resolution time by borough")
    axes[0].set_ylabel("Hours")
    axes[1].bar(stats.index, stats["pct_over_72h"], color="#DD8452")
    axes[1].set_title("Share of requests taking more than 72 hours")
    axes[1].set_ylabel("Percent of requests")
    for ax, col, fmt in [(axes[0], "median_hours", "{:.1f} h"), (axes[1], "pct_over_72h", "{:.1f}%")]:
        for x, value in enumerate(stats[col]):
            ax.text(x, value, fmt.format(value), ha="center", va="bottom", fontsize=9)
        ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_agencies(agency_stats, path, min_requests=50):
    stats = agency_stats[agency_stats["n_requests"] >= min_requests].sort_values("median_hours")
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(stats.index, stats["median_hours"], color="#8172B2")
    ax.axvline(config.THRESHOLD_HOURS, color="black", linestyle="--", linewidth=1, label="72 hours")
    ax.set_xscale("symlog", linthresh=10)
    ax.set_xlabel("Median resolution time (hours, symmetric log scale)")
    ax.set_title(f"Median resolution time by agency (agencies with at least {min_requests} requests)")
    for y, value in enumerate(stats["median_hours"]):
        ax.text(value, y, f"  {value:,.1f} h", va="center", fontsize=8)
    ax.set_xlim(0, stats["median_hours"].max() * 3)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    config.ensure_dirs()
    df = load_clean_data()
    print(f"Loaded {len(df):,} cleaned requests")

    summary = summary_statistics(df)
    type_stats = group_stats(df, "complaint_type")
    borough_stats = group_stats(df, "borough")
    agency_stats = group_stats(df, "agency")

    # Day of week and submission hour, with the share of NYPD requests,
    # because NYPD's share explains much of the variation (see docs/results.md).
    df["is_nypd"] = (df["agency"] == "NYPD").astype(int)
    day_stats = group_stats(df, "day_of_week")
    day_stats.insert(0, "day_name", ["Monday", "Tuesday", "Wednesday", "Thursday",
                                     "Friday", "Saturday", "Sunday"])
    day_stats["pct_nypd"] = (100 * df.groupby("day_of_week")["is_nypd"].mean()).round(2)
    day_stats["pct_over_72h_non_nypd"] = (
        100 * df[df["agency"] != "NYPD"].groupby("day_of_week")[config.TARGET].mean()).round(2)
    hour_stats = group_stats(df, "submission_hour")
    hour_stats["pct_nypd"] = (100 * df.groupby("submission_hour")["is_nypd"].mean()).round(2)

    # Save tables
    df["resolution_hours"].describe().round(2).to_csv(config.RESULTS_DIR / "summary_statistics.csv")
    type_stats.sort_values("n_requests", ascending=False).to_csv(config.RESULTS_DIR / "eda_by_complaint_type.csv")
    borough_stats.to_csv(config.RESULTS_DIR / "eda_by_borough.csv")
    agency_stats.sort_values("n_requests", ascending=False).to_csv(config.RESULTS_DIR / "eda_by_agency.csv")
    day_stats.to_csv(config.RESULTS_DIR / "eda_by_day_of_week.csv")
    hour_stats.to_csv(config.RESULTS_DIR / "eda_by_submission_hour.csv")
    (config.RESULTS_DIR / "eda_summary.json").write_text(json.dumps(summary, indent=2))

    # Save figures
    plot_histogram(df, config.FIGURES_DIR / "01_resolution_time_histogram.png")
    plot_complaint_types(type_stats, config.FIGURES_DIR / "02_median_by_complaint_type.png")
    plot_boroughs(borough_stats, config.FIGURES_DIR / "03_borough_comparison.png")
    plot_agencies(agency_stats, config.FIGURES_DIR / "04_median_by_agency.png")

    print("\nSummary statistics:")
    for key, value in summary.items():
        print(f"  {key:<24} {value}")
    print("\nBy borough:\n" + borough_stats.sort_values("median_hours").to_string())
    print(f"\nFigures saved in {config.FIGURES_DIR}")


if __name__ == "__main__":
    main()
