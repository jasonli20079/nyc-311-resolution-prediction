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

## Quick start (about 5 minutes, no database needed)

New to this? Follow these steps exactly. Every command is typed in a terminal
(**Terminal** on macOS, **PowerShell** on Windows), one line at a time.

1. **Check that Python is installed** (version 3.11 or newer). Type
   `python3 --version` (macOS/Linux) or `py --version` (Windows). If you get an
   error or a version older than 3.11, install Python from
   [python.org/downloads](https://www.python.org/downloads/). On Windows, tick
   **"Add python.exe to PATH"** in the installer.
2. **Download the project.** Either:
   * **No git needed:** on the [repository page](https://github.com/jasonli20079/nyc-311-resolution-prediction)
     click the green **Code** button → **Download ZIP**, and unzip it. The folder
     is called `nyc-311-resolution-prediction-main`.
   * **With git:** `git clone https://github.com/jasonli20079/nyc-311-resolution-prediction.git`
     (the folder is called `nyc-311-resolution-prediction`).
3. **Open a terminal in the project folder** with `cd`, e.g.
   `cd Downloads/nyc-311-resolution-prediction-main`. Run every later command
   from this folder.
4. **Create a virtual environment, install the libraries, and run:**

   macOS / Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python run_pipeline.py --use-snapshot --skip-db
   ```

   Windows (PowerShell):
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python run_pipeline.py --use-snapshot --skip-db
   ```

   After activating, your prompt starts with `(.venv)`. The install takes about
   a minute; the run takes about 1.5 minutes.
5. **Look at the results:** the charts are in the `figures/` folder and the
   tables in `results/`. `docs/results.md` explains them.

This uses the saved real-data snapshot and skips the PostgreSQL part. To
include the database, set up PostgreSQL (section 1 below) and run
`python run_pipeline.py --use-snapshot` instead.

**Next time** you open a new terminal, `cd` to the folder and activate the
environment again (`source .venv/bin/activate` or `.venv\Scripts\Activate.ps1`)
before running anything.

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
part, **PostgreSQL** (tested on version 16). Tested on Linux; the commands for
macOS and Windows below are the standard ones but were not run on those systems.

```bash
git clone https://github.com/jasonli20079/nyc-311-resolution-prediction.git   # or Download ZIP (see Quick start)
cd nyc-311-resolution-prediction

python3 -m venv .venv               # Windows: py -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### PostgreSQL (only needed for the database steps)

**1. Install PostgreSQL and start it**

| System | Install | Start / check |
|---|---|---|
| macOS (Homebrew) | `brew install postgresql@16` | `brew services start postgresql@16` |
| Windows | Installer from [postgresql.org/download/windows](https://www.postgresql.org/download/windows/). It asks you to choose a password for the `postgres` user: **write it down**. Keep port 5432. | It starts automatically |
| Ubuntu / Debian | `sudo apt install postgresql` | `sudo service postgresql start` |

**2. Know your user name and password**

* **Windows installer:** user `postgres`, with the password you chose during installation.
* **macOS Homebrew:** user = your Mac login name (run `whoami` to see it), and no password.
* **Ubuntu:** user `postgres`. Give it a password once:
  `sudo -u postgres psql -c "ALTER USER postgres PASSWORD 'choose_a_password';"`

**3. Put them in a `.env` file** in the project folder:

```bash
cp .env.example .env                # Windows: copy .env.example .env
```

Open `.env` in any text editor (e.g. VS Code or Notepad) and change two lines:

```
PGUSER=postgres
PGPASSWORD=the_password_from_step_2
```

On macOS Homebrew use `PGUSER=` your login name and leave `PGPASSWORD=` empty.
`.env` is git-ignored, so your password is never uploaded. You don't need to
create a database: the scripts create `nyc311` automatically.

**4. Run with the database:** `python run_pipeline.py --use-snapshot`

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

### What a successful run looks like

The terminal prints each step as it runs, ending with `[done in … s]` for each:

```
1a. Restore the saved real-data snapshot      (prints "SHA-256 verified")
1b. Clean data                                 (34,924 clean rows)
2a. Create PostgreSQL tables and load data     (only without --skip-db)
2b. SQL analysis queries and indexing benchmark
3.  Exploratory data analysis
4.  Train and compare models
5a. Feature ablation
5b. Error analysis
5c. Sensitivity analysis
```

Afterwards `results/` and `figures/` contain freshly generated files. All
numbers and tables match the committed ones exactly. The PNG charts can look
slightly different (a different font on your computer), and benchmark timings
will differ, because they are measured live.

### Troubleshooting

| You see | What it means / what to do |
|---|---|
| `python3: command not found` / `'py' is not recognized` | Python isn't installed or isn't on your PATH. Install it from python.org (Windows: tick "Add python.exe to PATH"), then open a new terminal. |
| `ModuleNotFoundError: No module named 'matplotlib'` (or `pandas`, `sklearn`, …) | The virtual environment isn't active. Run `source .venv/bin/activate` (Windows: `.venv\Scripts\Activate.ps1`), then try again. If it still fails, run `pip install -r requirements.txt`. |
| `ModuleNotFoundError: No module named 'config'` | You're inside a sub-folder. `cd` back to the main project folder and run commands from there (e.g. `python -m data_collection.clean_data`, not `python clean_data.py`). |
| Windows: `running scripts is disabled on this system` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell, answer `Y`, then activate again. |
| `Raw data not found: …nyc311_raw.csv` | Get the data first: `python -m data_collection.restore_snapshot`. |
| `password authentication failed for user …` | `PGUSER`/`PGPASSWORD` in `.env` are wrong. Check them (section 1, step 2). |
| `Connection refused … Is the server running` | PostgreSQL isn't running. Start it (section 1, step 1), or skip the database with `--skip-db`. |
| `bash: command not found` when running a `.sh` file on Windows | The `.sh` helper scripts need Git Bash or WSL. Everything else is plain Python and doesn't need them. |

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
  every number and table in `results/` exactly (verified from a fresh download
  of the repository on 2026-12-11). The charts in `figures/` show the same
  data, but the PNG files can differ slightly because the font depends on the
  computer. With older scikit-learn versions, model scores can differ in the
  third or fourth decimal place.
* Query timings vary a little from run to run and from computer to computer;
  `--skip-benchmark` keeps the committed timings.
* Credentials are never committed (`.env` is git-ignored).
