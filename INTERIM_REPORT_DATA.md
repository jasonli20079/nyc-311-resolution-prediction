# Interim Report Data — Predicting NYC 311 Complaint Resolution Times

**Course:** Rutgers CS 210 – Data Management in Data Science (individual project)
**Repository:** https://github.com/jasonli20079/nyc-311-resolution-prediction
**Status date:** 2026-12-06

This document is a factual summary of the project's current state, intended
as source material for the interim report. Every number below was produced by
running the project's code on real NYC 311 records. The source of each number
is given as a file path, or as an "ad-hoc check" (a one-off calculation run
on the cleaned dataset while preparing this summary, not saved by the
pipeline). The last section separates code that was **written**, code that was
**executed**, and results that were **verified on real data**.

---

## 1. Project Overview

### Research question
> At the moment a 311 complaint is submitted, can we predict whether it will
> take **more than 72 hours** to be resolved (closed)?

### Objective
Analyze historical NYC 311 service requests from 2024–2025 and build a
machine-learning classifier that predicts whether a complaint's resolution time
will exceed 72 hours, using only information available at submission time
(complaint type, agency, borough, submission hour, day of week). The model is
compared against a majority-class baseline.

### Changes from the original proposal
The original written proposal is not in the repository, so it can't be
compared directly. Compared with the project specification the code was built
from, these things changed:

| Specification | What was implemented | Why |
|---|---|---|
| "Approximately 20,000–50,000 completed complaints from 2024–2025" | 35,100 downloaded, 34,924 after cleaning, chosen by a **systematic 1-in-200 sample on request ID** | First approach (1,700 rows per month ordered by the API's internal `:id`) was tested and found to be not random (one month's 1,700 rows came from only 8 days) and so slow the API often returned HTTP 503. See Section 8. |
| Bar charts by complaint category and borough | Implemented, **plus** an extra chart by agency and a coefficient chart | Agency turned out to be the strongest driver of resolution time. |
| Baseline vs Logistic Regression with accuracy/precision/recall/F1 | Implemented, **plus** ROC AUC and a separate evaluation on non-NYPD complaints | NYPD complaints (46.5% of data) are almost never slow, which inflates overall accuracy. |
| "Submission hour" and "day of week" features | Used as **categorical** (one-hot), not numeric | Their effect is not linear (e.g., hour 23 is not "more" than hour 1). |

### Main components implemented
1. Data download from the NYC Open Data API (`data_collection/download_data.py`)
2. Data cleaning, target creation, and an automatic cleaning report (`data_collection/clean_data.py`)
3. PostgreSQL schema, bulk load, analysis queries, and an indexing benchmark (`sql/`, `database/`)
4. Exploratory data analysis with Matplotlib (`analysis/eda.py`)
5. Majority baseline and Logistic Regression in a scikit-learn Pipeline, with a chronological split (`modeling/train_model.py`)
6. End-to-end Jupyter notebook (`notebooks/nyc311_end_to_end.ipynb`)
7. Documentation (`README.md`, `docs/methodology.md`, `docs/results.md`)
8. Smoke test on synthetic data (`tests/`)

---

## 2. Dataset Information

### Source
* **Official name:** 311 Service Requests from 2010 to Present (NYC Open Data)
* **Dataset page:** https://data.cityofnewyork.us/d/erm2-nwe9
* **API endpoint used:** https://data.cityofnewyork.us/resource/erm2-nwe9.json (Socrata SODA API)
* **Download date:** 2026-12-06

### Sampling and records downloaded
* Filter: `status = 'Closed'` and `created_date` from 2024-01-01 (inclusive) to 2026-01-01 (exclusive).
* Systematic 1-in-200 sample: requests whose `unique_key` ends in `000`, `200`,
  `400`, `600` or `800`. 311 IDs are assigned in order as complaints arrive, so
  the sample covers every month, day and hour in proportion to the real volume.
* Queried one calendar month at a time (24 queries).
* **Records downloaded: 35,100.** By month: 1,208 (Feb 2024, lowest) to 1,735
  (Jan 2025, highest). By year after cleaning: 2024 = 16,958; 2025 = 17,966.
* **Years covered:** 2024 and 2025 (created dates 2024-01-01 00:14:34 to 2025-12-31 23:54:41).

### Shape before and after cleaning
| | Rows | Columns |
|---|---:|---:|
| Raw (`data/raw/nyc311_raw.csv`) | 35,100 | 10 |
| Clean (`data/processed/nyc311_clean.csv`) | 34,924 | 15 |

The data files are git-ignored (about 5–6 MB each). They can be re-created with `python -m data_collection.download_data`.

### Columns
**Raw columns downloaded (10):**

| Column | Definition |
|---|---|
| `unique_key` | Unique 311 service request ID |
| `created_date` | Date and time the request was submitted |
| `closed_date` | Date and time the request was closed |
| `agency` | Code of the city agency responsible (e.g., NYPD, HPD, DOT) |
| `agency_name` | Full agency name |
| `complaint_type` | Category of the complaint (e.g., "Illegal Parking", "HEAT/HOT WATER") |
| `descriptor` | More detailed sub-category of the complaint |
| `borough` | Borough of the incident |
| `incident_zip` | ZIP code of the incident |
| `status` | Request status (all "Closed" because of the API filter) |

**Columns added during cleaning (6):**

| Column | Definition |
|---|---|
| `resolution_hours` | `(closed_date − created_date)` in hours |
| `over_72_hours` | Target: 1 if `resolution_hours > 72`, else 0 |
| `submission_hour` | Hour of `created_date` (0–23) |
| `day_of_week` | Day of week of `created_date` (0 = Monday … 6 = Sunday) |
| `day_name` | Day of week as text |
| `created_month` | Year-month of `created_date` (e.g., 2025-03) |

(`status` is dropped after filtering, which is why the count is 10 − 1 + 6 = 15.)

### Missing values in the raw download (ad-hoc check)
| Column | Missing |
|---|---:|
| `closed_date` | 176 |
| `descriptor` | 990 |
| `incident_zip` | 301 |
| all other columns | 0 |

17 rows had borough = "Unspecified" (not empty).

### Records removed (`results/cleaning_report.md`, `results/cleaning_steps.csv`)
| Cleaning rule (applied in order) | Rows removed |
|---|---:|
| Missing / non-numeric request ID | 0 |
| Duplicate request ID | 0 |
| Status not "Closed" | 0 |
| Missing / unreadable `created_date` | 0 |
| Missing / unreadable `closed_date` | **176** |
| `created_date` outside 2024–2025 | 0 |
| `closed_date` before `created_date` (negative duration) | 0 |
| `closed_date` in the future | 0 |
| Missing `complaint_type` or `agency` | 0 |
| **Total removed** | **176 (0.50%)** |

Why most rules removed nothing: the API query already restricted status and
dates, and sampling on the ID means an ID can't appear twice. The rules were
still verified to work on deliberately dirty synthetic data (Section 9).

**Values filled instead of dropped:**
* Borough "Unspecified" → `UNSPECIFIED` (17 rows)
* Missing or non-5-digit ZIP → left empty (257 rows after cleaning; ZIP is not a model feature)
* Missing descriptor → `UNKNOWN`

**Data-quality notes (rows kept):**
* 582 requests have a resolution time of exactly 0 hours (closed the same
  second they were created). By agency (ad-hoc check): DOHMH 276, DEP 137,
  DOB 101, DOT 62, HPD 6. The reason was not investigated; these may be
  administrative closures.
* 26 requests have a created time of exactly 00:00:00.
* 124 requests took more than one year to close.

### How resolution time and the target were calculated
```
resolution_hours = (closed_date − created_date).total_seconds() / 3600
over_72_hours    = 1 if resolution_hours > 72 else 0
```

### Target distribution (cleaned data, 34,924 rows)
| Class | Count | Percent |
|---|---:|---:|
| 0 — resolved in 72 hours or less | 25,968 | 74.36% |
| 1 — took more than 72 hours | 8,956 | 25.64% |

### Privacy, selection bias, and limitations
* **Privacy:** the dataset is public and contains no names or contact details.
  Only 10 columns were downloaded. Street addresses and latitude/longitude
  exist in the full dataset but were **not** downloaded. ZIP code is stored
  but not used by the model.
* **Selection bias — closed requests only:** requests still open at download
  time are excluded. These are likely to be the slowest ones, especially for
  late 2025 (the test period), so the test period may look slightly faster
  than it really was.
* **"Closed" ≠ "fixed":** closing means the agency closed the ticket (for
  NYPD, often when officers responded), not necessarily that the problem was solved.
* **Sample:** 0.5% of closed requests. Rare complaint types have few
  examples: 42 of the 148 complaint types seen in training had fewer than 10 rows.
* **Dataset changes over time:** NYC Open Data is updated continuously, so a
  later download may differ slightly.
* **Zero-hour and very long durations** (see above) were kept, because they are
  real records and not provably errors.

---

## 3. Exploratory Data Analysis

Source: `results/eda_summary.json`, `results/eda_by_*.csv`, `results/sql/*.csv`,
and ad-hoc checks where noted. All on the 34,924 cleaned real records.

### Overall resolution time
| Statistic | Value |
|---|---:|
| Mean | 281.26 hours |
| Median | 7.31 hours |
| Standard deviation | 1,090.02 hours |
| Minimum | 0.0 hours (582 requests); smallest non-zero 0.0003 hours (~1 second) |
| 25th / 75th / 90th percentile | 1.01 / 74.66 / 478.0 hours |
| Maximum | 22,678.35 hours (~2.6 years): a DPR "Dead/Dying Tree" request created 2024-03-12, closed 2026-10-13 |
| Closed within 24 hours | 61.2% |
| More than 72 hours | 25.64% |
| Distinct complaint types / agencies | 160 / 15 |

### Median by complaint category (15 most common; `results/eda_by_complaint_type.csv`)
| Complaint type | Requests | Median hours | % > 72 h |
|---|---:|---:|---:|
| Illegal Parking | 5,373 | 1.47 | 0.06 |
| Noise - Residential | 4,272 | 1.01 | 0.02 |
| HEAT/HOT WATER | 2,907 | 38.72 | 13.86 |
| Blocked Driveway | 1,673 | 1.68 | 0.24 |
| Noise - Street/Sidewalk | 1,660 | 0.79 | 0.06 |
| UNSANITARY CONDITION | 1,180 | 244.18 | 84.92 |
| PLUMBING | 713 | 192.21 | 76.16 |
| Water System | 697 | 4.73 | 21.09 |
| Abandoned Vehicle | 689 | 1.92 | 0.15 |
| PAINT/PLASTER | 674 | 164.42 | 74.93 |
| Street Condition | 670 | 27.38 | 26.72 |
| Noise - Commercial | 641 | 0.73 | 0.00 |
| Dirty Condition | 589 | 21.58 | 10.87 |
| Noise | 532 | 67.00 | 46.43 |
| Traffic Signal Condition | 475 | 2.08 | 6.74 |

(Full table: `results/eda_by_complaint_type.csv`. The SQL version, which
includes all 58 types with at least 100 requests, is `results/sql/by_complaint_type.csv`.)

### Median by borough (`results/sql/by_borough.csv`)
| Borough | Requests | Mean hours | Median hours | % > 72 h |
|---|---:|---:|---:|---:|
| Queens | 8,451 | 322.36 | 4.64 | 20.84 |
| Brooklyn | 10,348 | 269.26 | 7.26 | 27.47 |
| Manhattan | 6,988 | 341.61 | 9.01 | 28.61 |
| Staten Island | 1,308 | 343.27 | 9.58 | 26.30 |
| Bronx | 7,812 | 187.48 | 11.09 | 25.63 |
| Unspecified | 17 | 669.61 | 41.03 | 41.18 |

### By agency (`results/sql/by_agency.csv`)
| Agency | Requests | Median hours | Mean hours | % > 72 h |
|---|---:|---:|---:|---:|
| NYPD | 16,250 | 1.17 | 2.79 | 0.06 |
| HPD | 7,485 | 80.91 | 342.04 | 54.91 |
| DSNY | 3,156 | 31.55 | 108.13 | 29.47 |
| DOT | 2,041 | 45.33 | 240.69 | 42.19 |
| DEP | 1,902 | 23.62 | 117.59 | 28.60 |
| DPR | 1,141 | 362.65 | 2,146.36 | 68.36 |
| DOB | 1,002 | 337.43 | 1,563.59 | 68.56 |
| DOHMH | 873 | 26.32 | 920.25 | 43.41 |
| DHS | 361 | 6.12 | 110.94 | 20.78 |
| TLC | 324 | 1,814.44 | 2,074.07 | 87.04 |
| EDC | 181 | 1,171.71 | 2,914.24 | 100.00 |
| DCWP | 181 | 91.96 | 358.23 | 52.49 |
| DOE | 15 | 199.88 | 1,757.28 | 66.67 |
| OOS | 10 | 1,018.88 | 1,018.82 | 100.00 |
| OTI | 2 | 464.93 | 464.93 | 100.00 |

### By day of week (ad-hoc check)
| Day | Requests | Median hours | % > 72 h |
|---|---:|---:|---:|
| Monday | 5,374 | 11.87 | 26.46 |
| Tuesday | 5,184 | 11.84 | 26.77 |
| Wednesday | 5,152 | 12.35 | 27.93 |
| Thursday | 4,966 | 10.88 | 29.38 |
| Friday | 5,003 | 7.50 | 30.26 |
| Saturday | 4,558 | 2.96 | 19.88 |
| Sunday | 4,687 | 3.08 | 17.67 |

Excluding NYPD, Friday has the highest share over 72 h (55.83%), against
42.56% (Sunday) to 50.91% (Thursday) on other days.

### By submission hour (ad-hoc check; selected hours)
| Hour | Requests | Median hours | % > 72 h | NYPD share |
|---|---:|---:|---:|---:|
| 0 (midnight) | 1,228 | 1.66 | 10.59 | 73.9% |
| 4 | 416 | 1.71 | 10.58 | 71.2% |
| 8 | 1,852 | 11.67 | 27.32 | 38.1% |
| 11 (peak) | 1,995 | 27.50 | 38.90 | 29.1% |
| 14 | 1,871 | 25.13 | 36.66 | 32.8% |
| 18 | 1,687 | 8.25 | 24.24 | 46.2% |
| 23 | 1,548 | 2.07 | 9.82 | 73.0% |

The share over 72 h rises from about 10–12% overnight to a peak of 38.9% at
11 a.m., then falls in the evening. This closely follows the share of NYPD
complaints, which is about 70–75% at night and about 29–33% at midday.

### Important patterns and surprising findings
1. **Agency dominates.** Medians range from 1.17 h (NYPD) to 1,814 h (TLC).
   NYPD handles 46.5% of requests, and only 10 of its 16,250 requests
   (0.06%) took more than 72 hours.
2. **The borough ranking is mostly a complaint-mix effect.** Queens has the
   lowest median (4.64 h), but 53.5% of its requests go to NYPD, the highest
   share of any borough. The Bronx has the highest median among the five
   boroughs (11.09 h) and the highest HPD share (33.7%, against 11.4% in
   Queens). **Excluding NYPD**, the medians are Brooklyn 74.5 h, Bronx 68.0 h,
   Manhattan 63.7 h, Queens 54.5 h, Staten Island 51.1 h, a different order.
3. **Hour and weekday effects are mostly composition effects too.**
   Night and weekend complaints are mostly fast NYPD noise and parking
   complaints.
4. **Friday effect.** Among non-NYPD complaints, Friday submissions are most
   likely to exceed 72 hours (55.8%), consistent with a weekend falling inside
   the 72-hour window.
5. **HEAT/HOT WATER is fast for an HPD complaint** (median 38.7 h against
   164–244 h for other common HPD types).
6. **Very skewed distribution.** The mean (281 h) is about 38 times the
   median (7.3 h).
7. **Seasonality** (`results/sql/monthly_trend.csv`): monthly medians are
   higher in winter (Jan 2024: 20.83 h; Dec 2025: 14.69 h) than in summer
   (Jun 2025: 3.36 h). The monthly share over 72 h is steadier (21.06%–30.34%).

### Generated graphs (folder `figures/`)
| File | What it shows (with actual statistics) |
|---|---|
| `figures/01_resolution_time_histogram.png` | Left: linear histogram of the first 30 days (covers 92.1% of requests); most requests sit in the first bar. Right: log-scale histogram of all requests showing **two peaks**, around 1 hour (NYPD-type) and around 1–3 days, plus a long tail beyond 10,000 hours. A red line marks 72 h; 8.4% of requests fall between 48 and 96 hours (the borderline zone). |
| `figures/02_median_by_complaint_type.png` | Median hours for the 15 most common complaint types (log scale, 72 h line). Noise and parking types are about 0.7–1.7 h; HPD housing types UNSANITARY CONDITION (244.2 h), PLUMBING (192.2 h) and PAINT/PLASTER (164.4 h) are the only three above 72 h (shown in red). |
| `figures/03_borough_comparison.png` | Left: median hours by borough (Queens 4.6 h → Bronx 11.1 h; Unspecified 41.0 h with only n=17). Right: % over 72 h (Queens 20.8% lowest, Manhattan 28.6% highest of the five). Sample sizes are printed under each bar. |
| `figures/04_median_by_agency.png` | Median hours for agencies with ≥ 50 requests: NYPD 1.2 h, DHS 6.1 h, … HPD 80.9 h, DCWP 92.0 h, DOB 337.4 h, DPR 362.6 h, EDC 1,171.7 h, TLC 1,814.4 h. |
| `figures/05_confusion_matrices.png` | Test-set confusion matrices for the baseline and Logistic Regression (numbers in Section 6). |
| `figures/06_top_coefficients.png` | The 12 most positive and 12 most negative Logistic Regression coefficients. `agency_NYPD` (−6.02) is by far the largest; `complaint_type_Food Establishment` (+3.38) is the most positive. |

---

## 4. Database Implementation

### Status
* **PostgreSQL was configured and tested successfully.** Version: PostgreSQL
  16.15 on Linux (Ubuntu), running locally in the development environment.
* The full schema, load, analysis queries, and indexing benchmark were
  **executed on the real cleaned data** with `python -m database.setup_database`
  and `python -m database.run_queries` (also through `run_pipeline.py` and the notebook).
* The pure-`psql` script `database/run_with_psql.sh` was executed
  successfully **only on synthetic test data**, not on the real data.
* No database errors occurred in the final runs.

### Tables (`sql/01_create_tables.sql`)
| Table | Primary key | Foreign keys | Rows loaded (real data) |
|---|---|---|---:|
| `complaint_types` | `complaint_type_id` (SERIAL) | — ; `complaint_type` is `UNIQUE NOT NULL` | **160** |
| `service_requests` | `unique_key` (BIGINT) | `complaint_type_id` → `complaint_types.complaint_type_id` | **34,924** |
| `staging_requests` | — (temporary) | — | 34,924 during load, then dropped |

`service_requests` also has `CHECK` constraints: `closed_date >= created_date`,
`resolution_hours >= 0`, `submission_hour BETWEEN 0 AND 23`,
`day_of_week BETWEEN 0 AND 6`.

### Loading (`sql/02_load_data.sql`, `database/setup_database.py`)
1. The cleaned CSV is bulk-copied into `staging_requests` with `COPY ... FROM STDIN (FORMAT csv, HEADER true)`.
2. `INSERT INTO complaint_types SELECT DISTINCT complaint_type FROM staging_requests`.
3. `INSERT INTO service_requests ... SELECT ... FROM staging_requests JOIN complaint_types` (replaces the type name with its id).
4. The staging table is dropped and `ANALYZE` updates the planner statistics.

### Analysis queries (`sql/03_analysis_queries.sql`, outputs in `results/sql/`)
| Query name | SQL features | Purpose | Output rows |
|---|---|---|---:|
| `overall_summary` | `COUNT`, `AVG`, `PERCENTILE_CONT` | Overall count, mean, median, % > 72 h | 1 |
| `by_complaint_type` | `JOIN`, `GROUP BY`, `HAVING COUNT(*) >= 100` | Mean/median/% > 72 h per complaint type | 58 |
| `by_agency` | `GROUP BY`, `COUNT(DISTINCT)` | Mean/median/% > 72 h per agency | 15 |
| `by_borough` | `GROUP BY` | Mean/median/% > 72 h per borough | 6 |
| `slowest_types_per_borough_2025` | CTE, `JOIN`, `WHERE` date filter, `HAVING`, `ROW_NUMBER() OVER (PARTITION BY ...)` | Slowest complaint type in each borough in 2025 | 5 |
| `monthly_trend` | `DATE_TRUNC`, `GROUP BY` | Requests, median, % > 72 h per month | 24 |

Medians are computed with `PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours)`.
SQL results were cross-checked against pandas: borough and agency medians
match (max difference < 0.01 h), and the overall summary matches (7.31 h median, 25.64%).

`slowest_types_per_borough_2025` result: Queens – Building/Use (39 requests,
median 3,587.98 h); Manhattan – For Hire Vehicle Complaint (50, 2,305.76 h);
Brooklyn – Maintenance or Facility (45, 823.40 h); Bronx – GENERAL (54,
604.93 h); Staten Island – Missed Collection (31, 72.82 h).

### Indexing and query performance (`sql/04_indexing_performance.sql`, `results/index_benchmark.csv`)
Indexes created: `idx_requests_complaint_type ON service_requests (complaint_type_id)` and
`idx_requests_borough_created ON service_requests (borough, created_date)`.
Each query was run 7 times with `EXPLAIN (ANALYZE)`; the median execution time is reported.

| Benchmark query | Without index | With index | Speed-up | Plan without → with |
|---|---:|---:|---:|---|
| Bronx requests in one week (2025-03-01 to 03-08) | 2.003 ms | 0.025 ms | 80.1x | Seq Scan → Bitmap Index Scan + Bitmap Heap Scan |
| All "Rodent" requests (JOIN on complaint type) | 3.728 ms | 0.234 ms | 15.9x | Seq Scan → Bitmap Index Scan + Bitmap Heap Scan (the small `complaint_types` table is still sequentially scanned) |

Without the index, the borough-week query scanned all rows and discarded
34,850 of them ("Rows Removed by Filter", `results/sql/explain_benchmark_borough_week_before.txt`).
The timings are sub-millisecond because the table is small, and they vary
slightly between runs.

### Unfinished or untested database functionality
* Nothing in the planned database scope is unfinished.
* Not tested: password authentication through a `.env` file (the test server
  used local trust authentication); PostgreSQL versions other than 16; Windows/macOS installs.

---

## 5. Machine-Learning Methods (`modeling/train_model.py`)

* **Model:** `sklearn.linear_model.LogisticRegression(max_iter=2000)` with
  default settings otherwise (L2 regularization, C = 1.0, lbfgs solver,
  decision threshold 0.5, no class weighting). It converged in 45 iterations.
* **Input features (5):** `complaint_type`, `agency`, `borough`, `submission_hour`, `day_of_week`.
* **Target:** `over_72_hours`.
* **Preprocessing / encoding:** `ColumnTransformer` with
  `OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10)` on all
  5 features (hour and weekday treated as categories).
  * Categories seen fewer than 10 times in training are merged into one
    "infrequent" column: 42 of 148 complaint types and 1 of 14 agencies.
  * Categories that appear only in the test set are mapped to the infrequent
    column (27 test rows had a complaint type never seen in training).
  * Result: **158 one-hot columns**.
* **Pipeline:** `Pipeline([("preprocess", ColumnTransformer), ("classifier", LogisticRegression)])`.
* **Split:** chronological, not random. Rows are sorted by `created_date`; the
  first 80% are training and the last 20% are test.

  | Set | Rows | Share | Created-date range | % > 72 h |
  |---|---:|---:|---|---:|
  | Train | 27,939 | 80% | 2024-01-01 00:14:34 → 2025-08-16 01:26:09 | 26.06% |
  | Test | 6,985 | 20% | 2025-08-16 04:13:12 → 2025-12-31 23:54:41 | 23.99% |

* **Data-leakage prevention:**
  1. `closed_date`, `resolution_hours`, and the target are never used as features.
  2. Only fields known at submission are used.
  3. The chronological split means the model never trains on complaints
     submitted after the ones it is tested on.
  4. The encoder is inside the Pipeline, so it learns its categories from training rows only.
* **Baseline:** `sklearn.dummy.DummyClassifier(strategy="most_frequent")`.
  It always predicts class 0 ("72 h or less"), the majority class in training (73.94%).

---

## 6. Preliminary Model Results (test set: 6,985 requests, Aug 16 – Dec 31 2025)

Source: `results/model_metrics.csv`, `results/model_metrics.json`. Positive class = more than 72 hours.

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Majority-class baseline | 0.7601 | 0.0000* | 0.0000 | 0.0000 | n/a |
| Logistic Regression | **0.8996** | **0.7910** | **0.7906** | **0.7908** | **0.9508** |

\* The baseline never predicts the positive class, so precision is undefined
and reported as 0 (`zero_division=0`).

### Confusion matrices
| | Predicted ≤ 72 h | Predicted > 72 h |
|---|---:|---:|
| **Baseline** — actual ≤ 72 h | 5,309 (TN) | 0 (FP) |
| **Baseline** — actual > 72 h | 1,676 (FN) | 0 (TP) |
| **Logistic Regression** — actual ≤ 72 h | 4,959 (TN) | 350 (FP) |
| **Logistic Regression** — actual > 72 h | 351 (FN) | 1,325 (TP) |

The LR metrics were recomputed by hand from this matrix and match the reported values.

### Did Logistic Regression beat the baseline?
**Yes, on every metric.** Accuracy rose from 76.0% to 90.0% (+14.0 points).
More importantly, recall rose from 0 to 79.1%: the baseline never identifies a
slow complaint, while LR finds 1,325 of 1,676.

**Harder subset: non-NYPD test requests** (`results/model_metrics_non_nypd.csv`; 3,610 rows, 46.4% positive):

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.5360 | 0.0000 | 0.0000 | 0.0000 | n/a |
| Logistic Regression | 0.8061 | 0.7910 | 0.7910 | 0.7910 | 0.8659 |

LR still beats the baseline by 27 accuracy points, but part of the 90% overall
accuracy comes from easy NYPD cases.

### Most influential coefficients (`results/top_coefficients.csv`)
* Agency: NYPD −6.02 (odds × 0.0024), EDC +2.26, TLC +1.96, HPD +1.31, DPR +0.94, DOB +0.76, DEP −1.01, DHS −0.74.
* Complaint type, largest positive: Food Establishment +3.38, Mobile Food Vendor +3.10, New Tree Request +2.95.
* Complaint type, largest negative: Vendor Enforcement −3.77, Violation of Park Rules −3.06, HEAT/HOT WATER −2.92.
* Day of week: Friday +0.49 (highest) to Monday −0.35 (lowest).
* Submission hour: −0.31 to +0.21. Borough: −0.15 to +0.18 (weakest feature group).

### Class imbalance
* Moderate imbalance: 74.4% / 25.6% overall; 76.0% / 24.0% in the test set.
* That's why the baseline gets 76% accuracy with zero recall, and why
  precision, recall and F1 are reported. No resampling or class weighting
  was applied.

### Overfitting check (ad-hoc check, same fitted pipeline)
| | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| LR on training set | 0.8898 | 0.7846 | 0.7956 | 0.7901 | 0.9493 |
| LR on test set | 0.8996 | 0.7910 | 0.7906 | 0.7908 | 0.9508 |

Training and test scores are almost identical, so there is **no sign of
overfitting**. Test accuracy is slightly higher, which is consistent with the
test period having fewer positives (24.0% vs 26.1%) and a slightly higher NYPD
share (48.3% vs 46.1%). Test-period composition also differs: HEAT/HOT WATER
is 10.8% of test rows against 7.7% of training rows.

---

## 7. Project Progress

### Completed and tested on real data
| File | What it does |
|---|---|
| `config.py` | All settings: dates, sampling rule, 72 h threshold, 20% test fraction, features, paths, PostgreSQL connection (from environment variables / `.env`) |
| `data_collection/download_data.py` | Downloads the 1-in-200 systematic sample of closed 2024–2025 requests month by month from the Socrata API, with retries; saves `data/raw/nyc311_raw.csv` |
| `data_collection/clean_data.py` | Applies 9 cleaning rules one at a time, logs rows removed per rule, fills missing values, computes `resolution_hours`, `over_72_hours`, hour/day features; saves `data/processed/nyc311_clean.csv` and `results/cleaning_report.md` |
| `sql/01_create_tables.sql` | Creates `complaint_types`, `service_requests` (PK, FK, CHECK) and a staging table |
| `sql/02_load_data.sql` | Moves data from staging into the two tables using a JOIN; drops staging; ANALYZE |
| `sql/03_analysis_queries.sql` | Six named analysis queries (joins, filters, GROUP BY, HAVING, window function, avg/median) |
| `sql/04_indexing_performance.sql` | Drops indexes, runs two EXPLAIN ANALYZE benchmarks, creates indexes, runs them again |
| `database/db.py` | Connection helper, auto-creates the database, splits SQL files into named queries |
| `database/setup_database.py` | Runs `01`, bulk-loads the CSV with COPY, runs `02` |
| `database/run_queries.py` | Runs `03` and saves each result to `results/sql/`; runs `04` 7× per benchmark and saves `results/index_benchmark.csv` and the query plans |
| `analysis/eda.py` | Summary statistics and figures `01`–`04`; saves `results/eda_*.csv/json` |
| `modeling/train_model.py` | Chronological split, baseline and LR pipeline, metrics (overall and non-NYPD), confusion matrices, coefficients; figures `05`–`06`; saves the model to `models/` (git-ignored) |
| `run_pipeline.py` | Runs all steps in order (`--skip-download`, `--skip-db` options) |
| `notebooks/nyc311_end_to_end.ipynb` | End-to-end walkthrough; executed on real data with 0 errors and saved with outputs |
| `README.md`, `docs/methodology.md`, `docs/results.md` | Setup and run instructions, method explanation, interpretation of the real results |
| `requirements.txt`, `.gitignore`, `.env.example` | Dependencies; ignores data, model files, secrets, caches; password/token template |

### Completed and tested on synthetic data only
| File | What it does |
|---|---|
| `tests/make_synthetic_data.py` | Generates a **fake** dataset in the raw format with planted dirty rows (duplicates, missing/unreadable/negative/future dates, missing type, non-closed, missing ID, out-of-range dates) |
| `tests/smoke_test.sh` | Runs the whole pipeline on that fake data in a temporary folder (with and without the database). Passed. Confirms each cleaning rule removes exactly its planted rows. |
| `database/run_with_psql.sh` | psql-only alternative to the Python database scripts. Executed successfully on fake data, **not yet run on the real data**. |

### Implemented but not tested
* Using a Socrata app token (`SOCRATA_APP_TOKEN`); the download ran without one.
* Reading the PostgreSQL password from a `.env` file (tests used environment variables and a password-less local server).
* Running on Windows or macOS, and on Python/PostgreSQL versions other than Python 3.13 and PostgreSQL 16.

### In progress
* Nothing is currently half-finished in the code.

### Not started
* The interim and final written reports and any presentation.
* Optional extensions mentioned as future work in `docs/results.md`: tree-based
  models to capture interactions, tuning the decision threshold or class weights,
  hyperparameter tuning (e.g., regularization strength C).

---

## 8. Challenges and Remaining Work

### Technical problems encountered, and workarounds
1. **Network restrictions:** the development environment initially blocked
   outbound access to `data.cityofnewyork.us`. Until that domain was allowed,
   all code was built and tested on synthetic data only. Once access was
   allowed, everything was re-run on the real data. No results from the
   synthetic data were kept.
2. **First sampling method failed:** ordering each month's rows by the API's
   internal `:id` (assumed to be random) turned out to be **not random**: a
   1,700-row June 2025 sample covered only 8 days. Those month-wide sorted queries
   took about 90 seconds or failed with HTTP 503 "Service unavailable".
   **Fix:** a systematic 1-in-200 sample filtered on the last three digits of
   `unique_key`. A modulo filter (`unique_key % 200`) was tried first but
   returned HTTP 500 because `unique_key` is stored as text, so the `LIKE`
   pattern version is used. A test month (June 2025) returned 1,529 rows
   covering all 30 days and all 24 hours (302,708 closed requests ÷ 200 ≈ 1,513).
3. **API instability:** during the final download the API returned 11
   transient errors (HTTP 500/503 and one dropped proxy connection).
   **Fix:** the downloader retries up to 5 times with increasing waits (20, 40,
   60 … s). All 24 months downloaded successfully. The download took about
   20–25 minutes.
4. **PostgreSQL setup:** no difficulties beyond starting a local server. Note
   that one benchmark plan still includes a sequential scan, on the 160-row
   `complaint_types` table, which is expected and not an error.
5. **Notebook output paths:** after execution, absolute file paths printed
   in the notebook's saved outputs were shortened to paths relative to the
   project root. No numbers were changed.

### Model and data-quality issues
* NYPD complaints are nearly always fast, so overall accuracy overstates
  performance on harder cases. This is handled by the extra non-NYPD
  evaluation (80.6% accuracy).
* Borough, hour and weekday differences are largely explained by which agency
  handles the complaint (see Section 3).
* Only closed requests are included (possible bias toward faster cases in late 2025).
* 582 zero-hour closures and 124 closures over one year were kept; their causes were not investigated.
* 42 rare complaint types were grouped as "infrequent".

### Remaining tasks
1. Write the interim report (this document is the source material).
2. Optionally run `database/run_with_psql.sh` on the real data.
3. Optionally test setup on your own computer (e.g., macOS/Windows with a password-protected PostgreSQL).
4. Optional improvements: class weighting or threshold tuning, a tree-based
   comparison model, hyperparameter tuning, investigating zero-hour closures.
5. Final report and presentation.

---

## 9. Evidence and Verification

### Links
* Repository: https://github.com/jasonli20079/nyc-311-resolution-prediction
* Pull request with the implementation (merged): https://github.com/jasonli20079/nyc-311-resolution-prediction/pull/1
* Implementation commit: https://github.com/jasonli20079/nyc-311-resolution-prediction/commit/689a629
* Merge commit on `main`: https://github.com/jasonli20079/nyc-311-resolution-prediction/commit/0635e75

### Commands executed successfully (Linux, Python 3.13, pandas 3.0.5, NumPy 2.5.3, scikit-learn 1.9.1, Matplotlib 3.11.2, PostgreSQL 16.15)
On real data:
```bash
python -m data_collection.download_data          # 35,100 rows, 24 months
python run_pipeline.py --skip-download           # clean, database, SQL, EDA, model
python -m modeling.train_model                   # re-run after adding non-NYPD metrics
python -m analysis.eda                           # re-run after adding sample sizes to borough chart
jupyter nbconvert --to notebook --execute --inplace notebooks/nyc311_end_to_end.ipynb   # 0 errors
```
On synthetic data:
```bash
bash tests/smoke_test.sh            # passed (with database)
bash tests/smoke_test.sh --skip-db  # passed (without database)
bash database/run_with_psql.sh      # run on synthetic data only
```

### Which outputs come from real NYC 311 records
**All committed outputs come from real records:**
* `results/` — every file (cleaning report, SQL results, EDA tables, index benchmark, model metrics, coefficients).
* `figures/` — all six figures.
* `notebooks/nyc311_end_to_end.ipynb` — the saved outputs.
* `docs/results.md` and the "Key results" section of `README.md`.
* The ad-hoc checks in this document (min/max, missing values per column,
  day-of-week and hour breakdowns, training-set metrics, encoder category
  counts) were computed on the same real cleaned dataset.

### Which outputs come from synthetic data
* **None of the committed results.** Synthetic data
  (`tests/make_synthetic_data.py`) is only used by `tests/smoke_test.sh` to
  check that the code runs. Its outputs go to a temporary folder outside the
  repository and are not saved. The synthetic data was also used to develop
  the code before network access to NYC Open Data was available.

### Code status summary
| Category | Items |
|---|---|
| Written **and executed on real data** | Download, cleaning, PostgreSQL schema/load/queries/index benchmark (via Python), EDA, baseline + LR training/evaluation, end-to-end notebook |
| Written and executed **on synthetic data only** | Smoke test, synthetic data generator, `database/run_with_psql.sh` |
| Written but **not executed** | App-token download path, `.env` password path, non-Linux setup instructions in README |
| **Verified** (cross-checked) | SQL medians = pandas medians (borough, agency, overall); LR metrics recomputed from the confusion matrix; cleaning rules confirmed on planted dirty rows; train-vs-test metrics checked for overfitting |
