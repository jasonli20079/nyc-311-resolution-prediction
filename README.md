# Predicting NYC 311 Complaint Resolution Times

**Rutgers CS 210 – Data Management in Data Science · Individual Project**

When someone files a 311 complaint in New York City, can we predict **at the
moment it is submitted** whether it will take **more than 72 hours** to be
resolved?

This project downloads real 311 service requests from NYC Open Data, cleans
them with pandas and NumPy, stores them in a PostgreSQL database, explores
them with SQL and Matplotlib, and trains a scikit-learn Logistic Regression
classifier that is compared with a majority-class baseline.

## Key results (real data, downloaded 2026-12-06)

* **34,924** closed requests from 2024–2025 after cleaning (35,100 downloaded, 176 removed).
* Median resolution time is **7.3 hours**, and **25.6%** of complaints took more than 72 hours.
* Resolution time depends mostly on the **agency** and **complaint type**.
  NYPD complaints (46.5% of all requests) have a median of 1.2 hours.
  Housing complaints such as UNSANITARY CONDITION have a median of 244 hours.
* **Logistic Regression vs. baseline** on the chronological test set (Aug–Dec 2025):

  | Model | Accuracy | Precision | Recall | F1 |
  |---|---:|---:|---:|---:|
  | Majority-class baseline | 0.760 | 0.000 | 0.000 | 0.000 |
  | Logistic Regression | **0.900** | **0.791** | **0.791** | **0.791** |

Full interpretation: **[docs/results.md](docs/results.md)** ·
Method details: **[docs/methodology.md](docs/methodology.md)**

---

## Repository structure

```
nyc-311-resolution-prediction/
├── README.md                  <- this file
├── requirements.txt           <- Python dependencies
├── .env.example               <- template for database password / API token
├── config.py                  <- all settings (dates, sample, threshold, paths)
├── run_pipeline.py            <- runs every step in order
│
├── data_collection/           <- 1. data collection and preprocessing
│   ├── download_data.py       <-    download from the NYC Open Data API
│   └── clean_data.py          <-    cleaning, target variable, cleaning report
├── sql/                       <- 2. SQL scripts
│   ├── 01_create_tables.sql   <-    schema: complaint_types, service_requests (PK/FK)
│   ├── 02_load_data.sql       <-    staging table -> real tables (JOIN)
│   ├── 03_analysis_queries.sql<-    JOIN / WHERE / GROUP BY / HAVING / avg & median
│   └── 04_indexing_performance.sql <- EXPLAIN ANALYZE before/after indexes
├── database/                  <- 2. Python code that runs the SQL scripts
│   ├── setup_database.py      <-    create DB, create tables, bulk-load CSV
│   ├── run_queries.py         <-    run analysis queries + timing benchmark
│   ├── run_with_psql.sh       <-    alternative: run everything with psql only
│   └── db.py                  <-    connection helpers
├── analysis/                  <- 3. exploratory data analysis
│   └── eda.py                 <-    Matplotlib figures and summary statistics
├── modeling/                  <- 4-5. machine learning and evaluation
│   └── train_model.py         <-    baseline + Logistic Regression pipeline
├── notebooks/
│   └── nyc311_end_to_end.ipynb<- end-to-end walkthrough (saved with real outputs)
├── figures/                   <- generated figures (PNG)
├── results/                   <- generated tables, metrics, cleaning report
├── docs/                      <- documentation (methodology, results)
├── tests/                     <- smoke test on FAKE data (checks the code runs)
└── data/                      <- raw and cleaned CSVs (git-ignored, re-downloadable)
```

---

## 1. Setup

You need **Python 3.10+** and, for the database part, **PostgreSQL** (version 14+).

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

## 2. Download the dataset

The data come from the official NYC Open Data dataset
[311 Service Requests from 2010 to Present](https://data.cityofnewyork.us/d/erm2-nwe9)
(`erm2-nwe9`), through its public API. No account is needed.

```bash
python -m data_collection.download_data
```

This downloads a **systematic 1-in-200 sample** of *closed* requests created
between 2024-01-01 and 2025-12-31 (requests whose ID ends in 000, 200, 400,
600 or 800). The result is about 35,000 rows saved to
`data/raw/nyc311_raw.csv` (~5 MB). The API is queried one month at a time
and retries when it is busy. The public API is slow, so expect **15–25 minutes**.

*Optional:* a free [app token](https://data.cityofnewyork.us/profile/edit/developer_settings)
in `.env` (`SOCRATA_APP_TOKEN=...`) gives higher rate limits.

The data files are not committed to git (see `.gitignore`); this command re-creates them.

---

## 3. Run the project

### Option A — everything with one command

```bash
python run_pipeline.py                  # download, clean, database, EDA, model
python run_pipeline.py --skip-download  # reuse data/raw/nyc311_raw.csv
python run_pipeline.py --skip-db        # no PostgreSQL available
```

### Option B — step by step (run from the project root)

```bash
python -m data_collection.download_data   # 1a. download raw data
python -m data_collection.clean_data      # 1b. clean -> data/processed/nyc311_clean.csv
python -m database.setup_database         # 2a. create tables + load data
python -m database.run_queries            # 2b. SQL analysis + indexing benchmark
python -m analysis.eda                    # 3.  figures + summary statistics
python -m modeling.train_model            # 4-5. train + evaluate models
```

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

The notebook runs the same modules in order and displays every table and
figure. It is committed **with its outputs from the real-data run**, so you can
read the results on GitHub without running anything.

---

## 4. View the results

| What | Where |
|---|---|
| Written interpretation of all results | `docs/results.md` |
| Rows removed during cleaning, and why | `results/cleaning_report.md` |
| Figures (histogram, complaint types, boroughs, agencies, confusion matrices, coefficients) | `figures/*.png` |
| SQL query results (by complaint type / agency / borough, monthly trend, ...) | `results/sql/*.csv` |
| Index before/after timings and query plans | `results/index_benchmark.csv`, `results/sql/explain_*.txt` |
| Summary statistics | `results/eda_summary.json`, `results/summary_statistics.csv` |
| Model metrics and confusion matrices | `results/model_metrics.csv`, `results/model_metrics.json` |
| Metrics on non-NYPD complaints only | `results/model_metrics_non_nypd.csv` |
| Model coefficients (odds ratios) | `results/top_coefficients.csv` |

---

## 5. How the machine-learning model works

1. **Target.** `over_72_hours = 1` if `closed_date - created_date > 72 hours`, else `0`.
2. **Features** — only information available when the complaint is submitted:
   complaint type, agency, borough, submission hour, day of week.
   Closing dates, resolution times and anything recorded later are **never** used.
3. **Chronological split.** Requests are sorted by submission time. The earliest
   80% (Jan 2024 – mid-Aug 2025) are used for training and the latest 20%
   (mid-Aug – Dec 2025) for testing, so the model is always tested on "future"
   complaints.
4. **Pipeline.** A scikit-learn `Pipeline` of `OneHotEncoder`, which turns
   each category (e.g. agency = HPD, hour = 14) into a 0/1 column, followed by
   `LogisticRegression`. The encoder is fitted on the training data only, so
   nothing about the test set leaks into training.
5. **Prediction.** Logistic Regression learns one weight per 0/1 column. For a
   new complaint it adds up the weights of its categories to get a score `z` and
   converts it into a probability `1 / (1 + e^-z)`. If the probability is
   0.5 or more, it predicts "more than 72 hours". For example, the weight for
   `agency = NYPD` is −6.0, which makes NYPD complaints very unlikely to be
   predicted as slow.
6. **Baseline.** A `DummyClassifier` that always predicts the most common
   training class ("72 hours or less"). Its 76% accuracy shows why accuracy
   alone is not enough: it never identifies a single slow complaint.

---

## What was tested

* The full pipeline (download → cleaning → PostgreSQL 16 → SQL queries →
  indexing benchmark → EDA → model) and the notebook were run end to end on the
  **real** data. All committed results and figures come from that run.
* SQL group statistics were checked against the same statistics computed in
  pandas (they match), and the model metrics were recomputed by hand from the
  confusion matrix.
* `bash tests/smoke_test.sh` runs the whole pipeline on a small **fake**
  dataset in a temporary folder. It checks that every cleaning rule catches
  the dirty rows planted in that data. Its numbers are meaningless and are
  never saved in `results/`.

## Reproducibility notes

* All settings are in `config.py`.
* NYC Open Data is updated continuously (records can be corrected or closed
  later), so a download on another day may differ slightly from the numbers above.
* Query timings vary a little from run to run and from computer to computer.
