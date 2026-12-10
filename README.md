# Predicting NYC 311 Complaint Resolution Times

**Rutgers CS 210 – Data Management in Data Science Project**

**Research question:** can information available when an NYC 311 complaint is
submitted predict whether its **administrative closure will take more than
72 hours**?

This project collects real 311 service requests from NYC Open Data, cleans
them with pandas and NumPy, stores them in a PostgreSQL database, explores
them with SQL and Matplotlib, and compares three scikit-learn classifiers
(majority-class baseline, Logistic Regression, Random Forest). It also
includes a feature ablation, an error analysis, and a sensitivity analysis.

## Key results (real data snapshot downloaded 2026-12-06)

* **34,924** closed requests from 2024–2025 after cleaning (35,100 downloaded, 176 removed).
* Median time to closure is **7.3 hours**, and **25.6%** of complaints took more than 72 hours.
* Chronological test set (Aug 16 – Dec 31, 2025; 6,985 requests; 24.0% over 72 h):

  | Model | Accuracy | Precision | Recall | F1 | ROC AUC |
  |---|---:|---:|---:|---:|---:|
  | Majority-class baseline | 0.760 | 0.000 | 0.000 | 0.000 | n/a |
  | Logistic Regression | **0.900** | 0.791 | **0.791** | **0.791** | 0.951 |
  | Random Forest | 0.896 | **0.795** | 0.764 | 0.779 | **0.952** |

* Both models beat the baseline by a wide margin. **Random Forest is not
  meaningfully better than Logistic Regression**: the ROC curves almost overlap.
* **Complaint type is the most important feature.** On its own it reaches
  ROC AUC 0.947; removing it drops the full model from 0.951 to 0.874, while
  removing agency only drops it to 0.949. Borough + time alone reaches 0.664.
* Most remaining errors come from variation **within** a complaint type: for
  88% of test requests, Logistic Regression gives every request of that
  complaint type the same prediction.
* Results are robust to removing zero-hour closures, removing closures longer
  than one year, and training only on labels that were knowable at the start
  of the test period.

Full interpretation: **[docs/results.md](docs/results.md)** ·
Method details: **[docs/methodology.md](docs/methodology.md)** ·
Report material: **[FINAL_REPORT_DATA.md](FINAL_REPORT_DATA.md)**

---

## Repository structure

```
nyc-311-resolution-prediction/
├── README.md                  <- this file
├── FINAL_REPORT_DATA.md       <- all facts and numbers needed for the final report
├── requirements.txt           <- Python dependencies
├── .env.example               <- template for database password / API token
├── config.py                  <- all settings (dates, sample, threshold, paths)
├── run_pipeline.py            <- runs every step in order
│
├── data_collection/           <- 1. data collection and preprocessing
│   ├── download_data.py       <-    download from the NYC Open Data API
│   ├── restore_snapshot.py    <-    restore the saved real-data snapshot (checksum verified)
│   └── clean_data.py          <-    cleaning, target variable, cleaning report
├── sql/                       <- 2. SQL scripts
│   ├── 01_create_tables.sql   <-    schema: complaint_types, service_requests (PK/FK), staging table
│   ├── 02_load_data.sql       <-    staging table -> real tables (JOIN)
│   ├── 03_analysis_queries.sql<-    JOIN / WHERE / GROUP BY / HAVING / window function / avg & median
│   └── 04_indexing_performance.sql <- EXPLAIN ANALYZE before/after indexes
├── database/                  <- 2. Python code that runs the SQL scripts
│   ├── setup_database.py      <-    create DB, create tables, bulk-load CSV
│   ├── run_queries.py         <-    run analysis queries + timing benchmark
│   ├── run_with_psql.sh       <-    alternative: run everything with psql only
│   └── db.py                  <-    connection helpers
├── analysis/                  <- 3. exploratory data analysis
│   └── eda.py                 <-    Matplotlib figures and summary statistics
├── modeling/                  <- 4-5. machine learning and evaluation
│   ├── common.py              <-    shared split, preprocessing, models, metrics
│   ├── train_model.py         <-    baseline vs Logistic Regression vs Random Forest
│   ├── ablation.py            <-    feature ablation
│   ├── error_analysis.py      <-    false positives/negatives by agency, borough, complaint type
│   └── sensitivity.py         <-    zero-hour, >1 year, threshold, label-availability checks
├── notebooks/
│   └── nyc311_end_to_end.ipynb<- end-to-end walkthrough (saved with real outputs)
├── figures/                   <- 12 generated figures (PNG)
├── results/                   <- generated tables, metrics, reports
├── docs/                      <- methodology and results write-ups
├── tests/                     <- unit tests, smoke test (FAKE data), database check
└── data/
    ├── snapshot/              <- compressed real-data snapshot (committed, 0.8 MB)
    ├── raw/                   <- raw CSV (git-ignored, re-created by download or snapshot)
    └── processed/             <- cleaned CSV (git-ignored, re-created by cleaning)
```

---

## 1. Setup

You need **Python 3.11+** (tested on 3.11 and 3.13) and, for the database
part, **PostgreSQL** (tested on version 16).

```bash
git clone https://github.com/jasonli20079/nyc-311-resolution-prediction.git
cd nyc-311-resolution-prediction

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### PostgreSQL

1. Install PostgreSQL (e.g. `brew install postgresql@16` on macOS, the
   installer from postgresql.org on Windows, or `sudo apt install postgresql`
   on Ubuntu) and make sure the server is running.
2. Copy the settings template and enter your own password:
   ```bash
   cp .env.example .env
   # edit .env: PGUSER, PGPASSWORD, etc.
   ```
   `.env` is git-ignored, so your password is never committed. The scripts
   create the `nyc311` database automatically if it does not exist.

---

## 2. Get the data

The data come from the official NYC Open Data dataset
[311 Service Requests from 2010 to Present](https://data.cityofnewyork.us/d/erm2-nwe9)
(`erm2-nwe9`): a **systematic 1-in-200 sample** of *closed* requests created
between 2024-01-01 and 2025-12-31 (requests whose ID ends in 000, 200, 400,
600 or 800).

**Option 1 (recommended): use the saved snapshot.** The exact raw download
behind every reported number is committed as
`data/snapshot/nyc311_raw_2026-12-06.csv.gz` (35,100 rows):

```bash
python -m data_collection.restore_snapshot   # unzips to data/raw/ and verifies the SHA-256 checksum
```

**Option 2: download fresh data** from the public API (no account needed,
15–25 minutes because the API is slow):

```bash
python -m data_collection.download_data
```

NYC updates the dataset continuously, so a fresh download can differ slightly
from the snapshot. *Optional:* a free
[app token](https://data.cityofnewyork.us/profile/edit/developer_settings) in
`.env` (`SOCRATA_APP_TOKEN=...`) gives higher rate limits.

---

## 3. Run the project

### Option A — everything with one command

```bash
python run_pipeline.py --use-snapshot                    # snapshot -> clean -> database -> EDA -> models -> analyses
python run_pipeline.py --use-snapshot --skip-benchmark   # same, but keep the saved index-benchmark timings
python run_pipeline.py --use-snapshot --skip-db          # no PostgreSQL available
python run_pipeline.py                                   # fresh download instead of the snapshot
```

The modelling steps take about 1.5 minutes in total.

### Option B — step by step (run from the project root)

```bash
python -m data_collection.restore_snapshot   # 1a. real-data snapshot (or: download_data)
python -m data_collection.clean_data         # 1b. clean -> data/processed/nyc311_clean.csv
python -m database.setup_database            # 2a. create tables + load data
python -m database.run_queries               # 2b. SQL analysis + indexing benchmark (--skip-benchmark to keep saved timings)
python -m analysis.eda                       # 3.  figures + summary statistics
python -m modeling.train_model               # 4.  baseline, Logistic Regression, Random Forest
python -m modeling.ablation                  # 5a. feature ablation
python -m modeling.error_analysis            # 5b. error analysis
python -m modeling.sensitivity               # 5c. sensitivity analysis
```

`train_model` must run before the three step-5 scripts (it saves the Random
Forest settings and the test-set predictions they use).

### Option C — SQL only, with psql

After step 1b, if you prefer to run the SQL files yourself:

```bash
createdb nyc311
bash database/run_with_psql.sh
# or open psql and run the files in sql/ in order (instructions in each file)
```

### Option D — Jupyter notebook

```bash
jupyter notebook notebooks/nyc311_end_to_end.ipynb
```

The notebook restores the snapshot, runs every step and displays all tables and
figures. It is committed **with its outputs from the real-data run**, so you can
read the results on GitHub without running anything.

---

## 4. Tests

```bash
python -m pytest -q                                # 9 unit tests (no database or internet needed)
bash tests/smoke_test.sh                           # full pipeline on FAKE data in a temp folder
bash tests/smoke_test.sh --skip-db                 #   ... without PostgreSQL
python -m tests.check_database_reproducibility     # rebuild the database twice, compare to committed results
```

* The **unit tests** check the cleaning rules, the 72-hour boundary, the
  chronological split, that no post-submission column is used as a feature,
  the label-availability logic, and the snapshot checksum.
* The **smoke test** uses made-up data and writes only to a temporary folder;
  it never touches `results/` or `figures/`.
* The **database check** rebuilds the database in a separate database
  (`nyc311_repro_check`) and a temporary folder, then confirms row counts,
  identical query results, and the same query-plan changes. Its summary is
  saved to `results/database_reproducibility_check.md`.

---

## 5. View the results

| What | Where |
|---|---|
| Written interpretation of all results | `docs/results.md` |
| Everything needed for the final report | `FINAL_REPORT_DATA.md` |
| Rows removed during cleaning, and why | `results/cleaning_report.md` |
| SQL query results (by complaint type / agency / borough, monthly trend, ...) | `results/sql/*.csv` |
| Index before/after timings and query plans | `results/index_benchmark.csv`, `results/sql/explain_*.txt` |
| Database reproducibility check | `results/database_reproducibility_check.md` |
| Summary statistics | `results/eda_summary.json`, `results/summary_statistics.csv`, `results/eda_by_*.csv` |
| Model comparison and confusion matrices | `results/model_metrics.csv`, `results/model_metrics.json` |
| Metrics on non-NYPD complaints only | `results/model_metrics_non_nypd.csv` |
| Random Forest settings tried on the validation set | `results/rf_validation.csv`, `results/rf_selected_params.json` |
| Logistic Regression coefficients (odds ratios) | `results/top_coefficients.csv` |
| Per-request test predictions | `results/test_predictions.csv` |
| Feature ablation | `results/ablation_results.csv` |
| Error analysis | `results/error_analysis_*.csv`, `results/error_analysis_summary.json` |
| Sensitivity analysis | `results/sensitivity_results.csv`, `results/threshold_validation.csv`, `results/label_availability.json` |

**Figures** (`figures/`): 01 resolution-time histogram · 02 median by complaint
type · 03 boroughs · 04 agencies · 05 confusion matrices · 06 logistic-regression
coefficients · 07 model comparison · 08 ROC curves · 09 precision-recall curves ·
10 feature ablation · 11 errors by agency · 12 threshold selection on the validation set.

---

## 6. How the models work

1. **Target.** `over_72_hours = 1` if `closed_date - created_date > 72 hours`,
   else `0`. `closed_date` is the time the agency administratively closed the
   request, which is not necessarily when the problem was fixed.
2. **Features**: only information available when the complaint is submitted:
   complaint type, agency, borough, submission hour, day of week.
   Closing dates, resolution times and anything recorded later are **never** used.
3. **Chronological split.** Requests are sorted by submission time. The earliest
   80% (Jan 2024 – mid-Aug 2025) are used for training and the latest 20%
   (mid-Aug – Dec 2025) for testing, so the models are always tested on "future"
   complaints. Any setting that has to be chosen (Random Forest settings,
   decision threshold) is chosen on a **validation set**: the last 20% of the
   training period. The test set is only used for the final scores.
4. **Pipeline.** A scikit-learn `Pipeline` of `OneHotEncoder`, which turns
   each category (e.g. agency = HPD, hour = 14) into a 0/1 column, followed by
   the classifier. The encoder is fitted on the training data only.
5. **Logistic Regression** learns one weight per 0/1 column. For a new
   complaint it adds up the weights of its categories to get a score `z` and
   converts it into a probability `1 / (1 + e^-z)`; 0.5 or more means
   "more than 72 hours". For example, the weight for `agency = NYPD` is −6.0.
6. **Random Forest** trains 300 decision trees, each on a random sample of the
   training rows and features, and averages their votes. Unlike Logistic
   Regression it can learn combinations (e.g. "this complaint type is slow only
   for this agency"). Its minimum leaf size (5) and depth (unlimited) were
   chosen on the validation set.
7. **Baseline.** A `DummyClassifier` that always predicts the most common
   training class ("72 hours or less"). Its 76% accuracy shows why accuracy
   alone is not enough: it never identifies a single slow complaint.

---

## Reproducibility notes

* All settings are in `config.py`; the Random Forest uses a fixed random seed (42).
* Running `python run_pipeline.py --use-snapshot --skip-benchmark` reproduces
  every committed file in `results/` and `figures/` byte-for-byte (verified with
  the library versions listed in `requirements.txt`). With older scikit-learn
  versions, model scores can differ in the third or fourth decimal place.
* Query timings vary a little from run to run and from computer to computer;
  `--skip-benchmark` keeps the committed timings.
* Credentials are never committed (`.env` is git-ignored).
