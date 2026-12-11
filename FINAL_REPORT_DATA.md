# Final Report Data — Predicting NYC 311 Complaint Resolution Times

**Course:** Rutgers CS 210 – Data Management in Data Science (individual project)
**Repository:** https://github.com/jasonli20079/nyc-311-resolution-prediction
**Data snapshot:** NYC Open Data download of 2026-12-06 (committed as `data/snapshot/nyc311_raw_2026-12-06.csv.gz`)

This document collects everything needed to write the 6–8 page final report.
**Every number comes from executing the project code on the real data
snapshot**, and each section names the file it comes from. Running
`python run_pipeline.py --use-snapshot --skip-benchmark` reproduces every
number and table exactly (chart images can differ slightly in font on other
computers). Section 18 separates completed experiments from
unsuccessful and proposed ones.

---

## 1. Research question and motivation

**Research question.** Can information available when an NYC 311 complaint is
submitted predict whether its **administrative closure will take more than 72 hours**?

**Motivation.**
* NYC 311 is the city's non-emergency service-request system. Requests are
  routed to agencies such as NYPD (noise, parking), HPD (housing conditions),
  DSNY (sanitation) and DOT (streets). Volume is large: an API count query
  returned **302,708 closed requests created in June 2025 alone**.
* If a request's likely closure time can be estimated at submission, the
  city could set expectations for residents, flag likely-slow requests for
  follow-up, and plan staffing. A 72-hour cut-off (three days) separates
  requests handled almost immediately from those needing inspections or repairs.
* The question is restricted to submission-time information (complaint type,
  agency, borough, hour, weekday), so any prediction could actually be made in
  practice, with no leakage from the future.
* "Closure" means the agency **administratively closed** the ticket
  (`closed_date`). That isn't necessarily when the problem was fixed.

---

## 2. Dataset source and collection methodology

* **Dataset:** *311 Service Requests from 2010 to Present*, NYC Open Data,
  https://data.cityofnewyork.us/d/erm2-nwe9 (dataset id `erm2-nwe9`).
* **Access:** Socrata SODA API, `https://data.cityofnewyork.us/resource/erm2-nwe9.json`
  (`data_collection/download_data.py`). Download date: **2026-12-06**.
* **Filter:** `status = 'Closed'` and `created_date` in [2024-01-01, 2026-01-01).
* **Sampling:** systematic 1-in-200 sample. A request is kept if its
  `unique_key` ends in `000`, `200`, `400`, `600` or `800` (5 of 1,000 endings
  = 0.5%). IDs are assigned in arrival order, so this covers every month, day
  and hour in proportion to real volume, and returns the same rows on every
  query. A test on June 2025 returned 1,529 rows covering all 30 days and all
  24 hours (302,708 ÷ 200 ≈ 1,513).
* **Queries:** one per calendar month (24 in total), with automatic retries
  (up to 5, waiting 20 s, 40 s, …) because the public API sometimes returned
  HTTP 500/503.
* **Records downloaded: 35,100** (between 1,208 rows in Feb 2024 and 1,735 in Jan 2025).
* **Columns downloaded (10):** `unique_key`, `created_date`, `closed_date`,
  `agency`, `agency_name`, `complaint_type`, `descriptor`, `borough`,
  `incident_zip`, `status`. Street addresses and coordinates were **not** downloaded.
* **Snapshot:** the exact raw file is committed (0.8 MB, gzip) with a SHA-256
  checksum (`23f8f5d7…b236f0`) that `data_collection/restore_snapshot.py` verifies.

---

## 3. Cleaning statistics (`results/cleaning_report.md`, `results/cleaning_steps.csv`)

| | Rows | Columns |
|---|---:|---:|
| Raw | 35,100 | 10 |
| Clean (`data/processed/nyc311_clean.csv`) | 34,924 | 15 |

Missing values in the raw data: `closed_date` 176, `descriptor` 990,
`incident_zip` 301; all other columns 0. 17 rows had borough "Unspecified".

| Rule (applied in order) | Rows removed |
|---|---:|
| Missing / non-numeric request ID | 0 |
| Duplicate request ID (first copy kept) | 0 |
| Status not "Closed" | 0 |
| Missing / unreadable `created_date` | 0 |
| **Missing / unreadable `closed_date`** | **176** |
| `created_date` outside 2024–2025 | 0 |
| `closed_date` before `created_date` | 0 |
| `closed_date` in the future | 0 |
| Missing `complaint_type` or `agency` | 0 |
| **Total** | **176 (0.50%)** |

Most rules removed nothing because the API query already filtered status and
dates, and ID-based sampling can't produce duplicates. Each rule is verified
on deliberately dirty synthetic data by the unit tests and the smoke test.

**Values filled (rows kept):** borough "Unspecified" → `UNSPECIFIED` (17);
non-5-digit or missing ZIP → empty (257 after cleaning; ZIP not a feature);
missing descriptor → `UNKNOWN`.

**Data-quality notes (rows kept):** 582 zero-hour closures (closed the same
second they were created; by agency DOHMH 276, DEP 137, DOB 101, DOT 62, HPD 6);
124 closures longer than one year; 26 requests created at exactly 00:00:00.
Their effect is tested in Section 12.

---

## 4. Feature engineering

| Column | Definition | Used as feature? |
|---|---|---|
| `resolution_hours` | `(closed_date − created_date)` in hours | No (target source) |
| `over_72_hours` | **Target**: 1 if `resolution_hours > 72`, else 0 (exactly 72 h → 0; unit-tested) | Target |
| `submission_hour` | Hour of `created_date` (0–23) | Yes (categorical) |
| `day_of_week` | Weekday of `created_date` (0 = Monday) | Yes (categorical) |
| `complaint_type` | As reported (160 distinct values) | Yes |
| `agency` | Agency code (15 distinct) | Yes |
| `borough` | Normalised to upper case; missing → `UNSPECIFIED` | Yes |
| `day_name`, `created_month` | For EDA / SQL only | No |

**Target distribution:** 25,968 (74.36%) ≤ 72 h; **8,956 (25.64%) > 72 h**.

**Encoding:** all five features are one-hot encoded (hour and weekday are
treated as categories because their effect isn't linear) with
`OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10)`.
Categories seen fewer than 10 times in training share one "infrequent"
column. This gives **158 one-hot columns** for the full feature set
(`results/ablation_results.csv`).

**Leakage prevention:** no post-submission column is a feature (a unit test
checks this); the split is chronological; the encoder is inside the scikit-learn
`Pipeline`, so it is fitted on training rows only; settings and thresholds are
chosen on a validation set, never the test set.

---

## 5. Database schema and SQL queries

**PostgreSQL 16** (tested); scripts in `sql/`, Python runners in `database/`.

```
complaint_types                       service_requests
---------------------------           -------------------------------------
complaint_type_id SERIAL  PK  <----+  unique_key        BIGINT   PK
complaint_type VARCHAR(100)        +- complaint_type_id INTEGER  FK NOT NULL
               UNIQUE NOT NULL        agency, agency_name, descriptor, borough,
                                      incident_zip, created_date, closed_date,
                                      resolution_hours, over_72_hours (BOOLEAN),
                                      submission_hour, day_of_week
                                      CHECK (closed_date >= created_date)
                                      CHECK (resolution_hours >= 0)
                                      CHECK (submission_hour BETWEEN 0 AND 23)
                                      CHECK (day_of_week BETWEEN 0 AND 6)
```

**Loading (`sql/02_load_data.sql`, `database/setup_database.py`):**
1. `COPY` the cleaned CSV into `staging_requests` (columns match the CSV).
2. `INSERT INTO complaint_types SELECT DISTINCT complaint_type FROM staging_requests`.
3. `INSERT INTO service_requests … SELECT … FROM staging_requests JOIN complaint_types`
   (the JOIN replaces the type name with its id, which creates the FK link).
4. `DROP TABLE staging_requests; ANALYZE`.

**Rows loaded:** `complaint_types` **160**, `service_requests` **34,924**.

**Analysis queries (`sql/03_analysis_queries.sql` → `results/sql/*.csv`):**

| Query | SQL features | Purpose | Rows |
|---|---|---|---:|
| `overall_summary` | COUNT, AVG, `PERCENTILE_CONT(0.5)` | Overall count, mean, median, % > 72 h | 1 |
| `by_complaint_type` | JOIN, GROUP BY, HAVING ≥ 100 | Statistics per complaint type | 58 |
| `by_agency` | GROUP BY, COUNT(DISTINCT) | Statistics per agency | 15 |
| `by_borough` | GROUP BY | Statistics per borough | 6 |
| `slowest_types_per_borough_2025` | CTE, JOIN, WHERE (2025), HAVING ≥ 30, `ROW_NUMBER() OVER (PARTITION BY borough …)` | Slowest complaint type in each borough in 2025 | 5 |
| `monthly_trend` | `DATE_TRUNC`, GROUP BY | Volume, median, % > 72 h per month | 24 |

Medians use `PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours)`.
SQL results match the pandas EDA (borough and agency medians within 0.01 h;
overall median 7.31 h and 25.64%).

Slowest complaint type per borough in 2025: Queens – Building/Use (39 requests,
median 3,587.98 h); Manhattan – For Hire Vehicle Complaint (50, 2,305.76 h);
Brooklyn – Maintenance or Facility (45, 823.40 h); Bronx – GENERAL (54, 604.93 h);
Staten Island – Missed Collection (31, 72.82 h).

---

## 6. Indexing benchmark (`sql/04_indexing_performance.sql`, `results/index_benchmark.csv`)

Indexes: `idx_requests_complaint_type ON service_requests (complaint_type_id)`
and composite `idx_requests_borough_created ON service_requests (borough, created_date)`.
Each query ran 7 times with `EXPLAIN (ANALYZE)`; median execution time reported.

| Query | Without index | With index | Speed-up | Plan |
|---|---:|---:|---:|---|
| Bronx requests in one week (2025-03-01 – 03-08) | 2.003 ms | 0.025 ms | 80.1× | Seq Scan → Bitmap Index Scan + Bitmap Heap Scan |
| All "Rodent" requests (JOIN on complaint type) | 3.728 ms | 0.234 ms | 15.9× | Seq Scan → Bitmap Index Scan + Bitmap Heap Scan |

Without the index the borough-week query scans the whole table and discards
34,850 rows ("Rows Removed by Filter"). The 160-row `complaint_types` table is
still scanned sequentially, which is cheaper than an index at that size.

**Reproducibility check** (`results/database_reproducibility_check.md`,
`tests/check_database_reproducibility.py`, run 2026-12-10): the database was
rebuilt from scratch twice in a separate database. Both builds loaded 160 / 34,924
rows, all 6 query results were identical to the committed files, and both
benchmarks showed the same plan change. Re-measured timings: borough-week
1.789 → 0.027 ms and 1.815 → 0.026 ms; complaint type 3.771 → 0.217 ms and
4.536 → 0.214 ms. These are the same order of speed-up, with normal timing variation.

---

## 7. EDA findings (`results/eda_*.csv`, `results/eda_summary.json`, `results/sql/*.csv`)

**Overall:** mean 281.26 h; median 7.31 h; std 1,090.02 h; min 0 h (582
requests); 25th/75th/90th percentiles 1.01 / 74.66 / 478.0 h; max 22,678.35 h
(≈ 2.6 years, a DPR "Dead/Dying Tree" request); 61.2% closed within 24 h;
25.64% over 72 h. The mean is about 38 times the median, so the distribution
is very right-skewed.

**15 most common complaint types:**

| Complaint type | Requests | Median h | % > 72 h |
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

**Boroughs:**

| Borough | Requests | Mean h | Median h | % > 72 h |
|---|---:|---:|---:|---:|
| Queens | 8,451 | 322.36 | 4.64 | 20.84 |
| Brooklyn | 10,348 | 269.26 | 7.26 | 27.47 |
| Manhattan | 6,988 | 341.61 | 9.01 | 28.61 |
| Staten Island | 1,308 | 343.27 | 9.58 | 26.30 |
| Bronx | 7,812 | 187.48 | 11.09 | 25.63 |
| Unspecified | 17 | 669.61 | 41.03 | 41.18 |

**Agencies:**

| Agency | Requests | Median h | Mean h | % > 72 h |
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
| DOE / OOS / OTI | 15 / 10 / 2 | 199.88 / 1,018.88 / 464.93 | | 66.67 / 100 / 100 |

**Day of week** (`results/eda_by_day_of_week.csv`):

| Day | Requests | Median h | % > 72 h | % NYPD | % > 72 h (non-NYPD) |
|---|---:|---:|---:|---:|---:|
| Monday | 5,374 | 11.87 | 26.46 | 41.79 | 45.43 |
| Tuesday | 5,184 | 11.84 | 26.77 | 41.15 | 45.46 |
| Wednesday | 5,152 | 12.35 | 27.93 | 40.57 | 46.90 |
| Thursday | 4,966 | 10.88 | 29.38 | 42.37 | 50.91 |
| Friday | 5,003 | 7.50 | 30.26 | 45.79 | 55.83 |
| Saturday | 4,558 | 2.96 | 19.88 | 57.92 | 47.18 |
| Sunday | 4,687 | 3.08 | 17.67 | 58.59 | 42.56 |

**Submission hour** (`results/eda_by_submission_hour.csv`, selected): hour 0 —
10.59% over 72 h, 73.86% NYPD; 4 — 10.58%, 71.15%; 8 — 27.32%, 38.07%;
**11 — 38.90% (peak), 29.12%**; 14 — 36.66%, 32.76%; 18 — 24.24%, 46.18%;
23 — 9.82%, 73.00%.

**Key findings**
1. **Agency and complaint type dominate:** medians range from 1.17 h (NYPD)
   to 1,814 h (TLC). NYPD handles 46.5% of requests, and 10 of its 16,250 took > 72 h.
2. **The borough ranking reflects complaint mix:** 53.5% of Queens requests
   go to NYPD (the highest share of any borough), and 33.7% of Bronx requests
   to HPD (vs 11.4% in Queens). Excluding NYPD the median order becomes
   Brooklyn 74.5 h, Bronx 68.0 h, Manhattan 63.7 h, Queens 54.5 h, Staten Island 51.1 h.
3. **Hour and weekday effects largely follow the NYPD share** (night and
   weekend requests are mostly fast NYPD complaints).
4. **Friday effect:** among non-NYPD requests, Friday submissions are the most
   likely to exceed 72 h (55.83%), consistent with a weekend inside the window.
5. **Seasonality** (`results/sql/monthly_trend.csv`): monthly medians are higher
   in winter (Jan 2024 20.83 h; Dec 2025 14.69 h) than summer (Jun 2025
   3.36 h); the monthly share over 72 h stays between 21.06% and 30.34%.
6. HEAT/HOT WATER is fast for an HPD type (38.7 h vs 164–244 h for other common HPD types).

---

## 8. Model methodology (`modeling/common.py`, `modeling/train_model.py`)

**Chronological split** (`results/model_metrics.json`, `results/rf_selected_params.json`):

| Set | Rows | Created-date range | % > 72 h |
|---|---:|---|---:|
| Training (earliest 80%) | 27,939 | 2024-01-01 00:14 → 2025-08-16 01:26 | 26.06 |
| ↳ sub-train (first 80% of training) | 22,351 | 2024-01-01 → 2025-04-24 09:35 | — |
| ↳ validation (last 20% of training) | 5,588 | 2025-04-24 09:47 → 2025-08-16 01:26 | — |
| Test (latest 20%) | 6,985 | 2025-08-16 04:13 → 2025-12-31 23:54 | 23.99 |

**Models** (all share the same one-hot `Pipeline`, trained on the same rows, tested on the same rows):
1. **Majority-class baseline:** `DummyClassifier(strategy="most_frequent")`; predicts "≤ 72 h" (73.94% of training).
2. **Logistic Regression:** `LogisticRegression(max_iter=2000)` (L2, C = 1, lbfgs), threshold 0.5.
3. **Random Forest:** `RandomForestClassifier(n_estimators=300, max_features="sqrt", random_state=42)`.
   Settings compared on the **validation set** by ROC AUC (`results/rf_validation.csv`):

   | min_samples_leaf | max_depth | Validation ROC AUC |
   |---:|---|---:|
   | 1 | None | 0.9432 |
   | 1 | 20 | 0.9500 |
   | **5** | **None** | **0.9531 (chosen)** |
   | 5 | 20 | 0.9498 |
   | 20 | None | 0.9501 |
   | 20 | 20 | 0.9478 |

   The chosen setting was refit on all 27,939 training rows. **No
   hyperparameter or threshold was tuned on the test set.**

**Metrics** (positive class = > 72 h): accuracy, precision, recall, F1, ROC AUC;
average precision (area under the PR curve) is shown in figure 09.

---

## 9. Model comparison results (`results/model_metrics.csv`, `results/model_metrics_non_nypd.csv`)

**Test set (6,985 requests, threshold 0.5):**

| Model | Accuracy | Precision | Recall | F1 | ROC AUC | Avg. precision |
|---|---:|---:|---:|---:|---:|---:|
| Majority-class baseline | 0.7601 | 0.0000 | 0.0000 | 0.0000 | n/a | n/a |
| Logistic Regression | **0.8996** | 0.7910 | **0.7906** | **0.7908** | 0.9508 | 0.834 |
| Random Forest | 0.8961 | **0.7947** | 0.7643 | 0.7792 | **0.9519** | **0.843** |

The baseline's precision is undefined (it never predicts the positive class)
and is reported as 0.

**Confusion matrices:**

| Model | TN | FP | FN | TP |
|---|---:|---:|---:|---:|
| Baseline | 5,309 | 0 | 1,676 | 0 |
| Logistic Regression | 4,959 | 350 | 351 | 1,325 |
| Random Forest | 4,978 | 331 | 395 | 1,281 |

**Non-NYPD test requests (3,610; 46.4% > 72 h):**

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.5360 | 0.0000 | 0.0000 | 0.0000 | n/a |
| Logistic Regression | 0.8061 | 0.7910 | 0.7910 | 0.7910 | 0.8659 |
| Random Forest | 0.7992 | 0.7947 | 0.7648 | 0.7794 | 0.8695 |

**Interpretation**
* Both models clearly beat the baseline. The baseline's 76% accuracy comes
  only from the class imbalance; it finds no slow complaints.
* Random Forest ranks slightly better (ROC AUC +0.0011, average precision +0.009),
  but at threshold 0.5 it misses more slow complaints (395 vs 351), giving a
  lower F1 (0.779 vs 0.791). The ROC curves almost overlap. **Neither model
  is meaningfully better.** Logistic Regression is the practical choice: it is
  simpler and interpretable, with equal or better accuracy and F1.
* Part of the overall accuracy comes from easy NYPD cases (non-NYPD accuracy 80.6%).

**Logistic Regression coefficients** (`results/top_coefficients.csv`):
`agency_NYPD` −6.02 (odds × 0.0024); agency EDC +2.26, TLC +1.96, HPD +1.31,
DPR +0.94, DOB +0.76, DEP −1.01, DHS −0.74. Complaint types: Food Establishment
+3.38, Mobile Food Vendor +3.10, New Tree Request +2.95; Vendor Enforcement
−3.77, Violation of Park Rules −3.06, HEAT/HOT WATER −2.92. Weekday −0.35
(Monday) to +0.49 (Friday); hour −0.31 to +0.21; borough −0.15 to +0.18.
Agency and complaint-type coefficients overlap, because 156 of the 160
complaint types are handled by a single agency.

---

## 10. Feature ablation (`results/ablation_results.csv`, `figures/10_feature_ablation.png`)

| Feature set | One-hot columns | LR ROC AUC | LR F1 | RF ROC AUC | RF F1 |
|---|---:|---:|---:|---:|---:|
| Agency only | 14 | 0.8617 | 0.5984 | 0.8615 | 0.5984 |
| Complaint type only | 107 | 0.9467 | 0.7757 | 0.9469 | 0.7763 |
| Borough + time (hour, weekday) | 37 | 0.6645 | 0.0000 | 0.6500 | 0.0704 |
| All except agency | 144 | 0.9486 | 0.7897 | 0.9490 | 0.7688 |
| All except complaint type (extra) | 51 | 0.8736 | 0.5904 | 0.8750 | 0.5779 |
| All features | 158 | 0.9508 | 0.7908 | 0.9519 | 0.7792 |

Full accuracy/precision/recall for each row are in the CSV.

**Conclusions:** complaint type contributes by far the most (alone: AUC 0.947
of the full 0.951; removing it: 0.874). Agency is mostly redundant given
complaint type (removing it: 0.951 → 0.949). Borough + time alone is weak
(AUC 0.66), and Logistic Regression then never predicts "> 72 h" (F1 0);
added to complaint type, they raise AUC by only about 0.002 (LR 0.9467 → 0.9486,
RF 0.9469 → 0.9490 for "all except agency").
Ranking: **complaint type ≫ agency > borough + time.**

---

## 11. Error analysis (`modeling/error_analysis.py`; `results/error_analysis_*.csv`, `results/error_analysis_summary.json`; `figures/11_error_analysis_by_agency.png`)

Logistic Regression, threshold 0.5. FP rate = FP / actual ≤ 72 h; FN rate = FN /
actual > 72 h. Groups with n < 30 are flagged as small samples.

**By agency:**

| Agency | n | Actual > 72 h | FP | FN | FP rate | FN rate | Error rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| NYPD | 3,375 | 1 | 0 | 1 | 0.000 | 1.000 | 0.03% |
| HPD | 1,639 | 829 | 141 | 86 | 0.174 | 0.104 | 13.9% |
| DSNY | 583 | 176 | 47 | 109 | 0.116 | 0.619 | 26.8% |
| DOT | 339 | 163 | 34 | 38 | 0.193 | 0.233 | 21.2% |
| DEP | 328 | 101 | 11 | 59 | 0.049 | 0.584 | 21.3% |
| DOB | 199 | 129 | 58 | 7 | 0.829 | 0.054 | 32.7% |
| DPR | 176 | 107 | 47 | 2 | 0.681 | 0.019 | 27.8% |
| DOHMH | 149 | 67 | 6 | 10 | 0.073 | 0.149 | 10.7% |
| DHS | 104 | 25 | 1 | 21 | 0.013 | 0.840 | 21.1% |
| TLC | 46 | 44 | 0 | 8 | — | 0.182 | 17.4% |
| DCWP | 30 | 17 | 5 | 5 | 0.385 | 0.294 | 33.3% |
| OOS / DOE / EDC / OTI | 10 / 5 / 1 / 1 | small samples | | | | | |

Random Forest by agency (FP / FN): HPD 141/86, DSNY 31/129, DOT 33/36, DEP 3/80,
DOB 54/2, DPR 56/0, DOHMH 4/13, DHS 0/24.

**By borough:**

| Borough | n | % actual > 72 h | FP | FN | FN rate | FP rate | Error rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Brooklyn | 2,023 | 25.95 | 128 | 108 | 0.206 | 0.085 | 11.7% |
| Bronx | 1,670 | 22.52 | 56 | 53 | 0.141 | 0.043 | 6.5% |
| Queens | 1,653 | 19.66 | 70 | 92 | 0.283 | 0.053 | 9.8% |
| Manhattan | 1,356 | 27.95 | 72 | 76 | 0.201 | 0.074 | 10.9% |
| Staten Island | 282 | 25.18 | 23 | 22 | 0.310 | 0.109 | 16.0% |
| Unspecified | 1 | 0 | 1 | 0 | — | — | small sample |

**By complaint type (15 most common in test):**

| Complaint type | n | Actual > 72 h | FP | FN | Error rate |
|---|---:|---:|---:|---:|---:|
| Illegal Parking | 1,090 | 1 | 0 | 1 | 0.1% |
| Noise - Residential | 1,044 | 0 | 0 | 0 | 0.0% |
| HEAT/HOT WATER | 755 | 86 | 0 | 86 | 11.4% |
| Blocked Driveway | 343 | 0 | 0 | 0 | 0.0% |
| Noise - Street/Sidewalk | 301 | 0 | 0 | 0 | 0.0% |
| UNSANITARY CONDITION | 236 | 207 | 29 | 0 | 12.3% |
| PLUMBING | 159 | 126 | 33 | 0 | 20.8% |
| Noise - Commercial | 133 | 0 | 0 | 0 | 0.0% |
| PAINT/PLASTER | 120 | 90 | 30 | 0 | 25.0% |
| Noise | 117 | 58 | 10 | 24 | 29.1% |
| Abandoned Vehicle | 113 | 0 | 0 | 0 | 0.0% |
| Dirty Condition | 110 | 13 | 0 | 13 | 11.8% |
| Noise - Vehicle | 94 | 0 | 0 | 0 | 0.0% |
| Street Condition | 93 | 24 | 0 | 24 | 25.8% |
| Encampment | 85 | 19 | 1 | 15 | 18.8% |

**Where the model performs poorly**
1. **Variation within a complaint type.** For 100 of the 126 complaint types
   in the test set, Logistic Regression predicts the same class for every
   request of that type. These types hold **88.43% of test requests and 62.05%
   of all errors** (Random Forest: 108 types, 90.28%, 66.25%). Examples: all 86
   slow HEAT/HOT WATER requests are missed; every fast UNSANITARY CONDITION,
   PLUMBING and PAINT/PLASTER request is a false alarm.
2. **Agencies with mixed outcomes:** DCWP 33.3% (n = 30), DOB 32.7%, DPR 27.8%,
   DSNY 26.8%, DEP 21.3%, DOT 21.2%, DHS 21.1%. DSNY, DEP and DHS mainly **miss**
   slow requests (FN rates 0.62, 0.58, 0.84); DOB and DPR mainly raise **false
   alarms** (FP rates 0.83, 0.68).
3. NYPD is nearly perfect (1 error in 3,375).
4. Boroughs differ less (error 6.5%–16.0%); Staten Island (smallest) is worst,
   and Queens and Staten Island have the highest miss rates.
5. Hardest common type: `Noise` (DEP; 117 requests, 49.6% slow, 29.1% error, errors both ways).

---

## 12. Sensitivity analysis (`modeling/sensitivity.py`; `results/sensitivity_results.csv`, `results/threshold_validation.csv`, `results/label_availability.json`; `figures/12_threshold_validation.png`)

The 72-hour research question and the test period are unchanged throughout.

**A–B. Zero-hour closures (582: 500 train / 82 test, all ≤ 72 h) and closures > 1 year (124: 118 train / 6 test, all > 72 h)**

| Scenario | Model | n train | n test | Acc. | Prec. | Recall | F1 | AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Original | LR | 27,939 | 6,985 | 0.8996 | 0.7910 | 0.7906 | 0.7908 | 0.9508 |
| Original model, test w/o zero-hour | LR | 27,939 | 6,903 | 0.9013 | 0.8006 | 0.7906 | 0.7956 | 0.9523 |
| Retrained w/o zero-hour | LR | 27,439 | 6,903 | 0.9015 | 0.7968 | 0.7977 | 0.7973 | 0.9523 |
| Original model, test w/o > 1 year | LR | 27,939 | 6,979 | 0.8996 | 0.7903 | 0.7898 | 0.7901 | 0.9507 |
| Retrained w/o > 1 year | LR | 27,821 | 6,979 | 0.8998 | 0.7916 | 0.7892 | 0.7904 | 0.9508 |
| Original | RF | 27,939 | 6,985 | 0.8961 | 0.7947 | 0.7643 | 0.7792 | 0.9519 |
| Original model, test w/o zero-hour | RF | 27,939 | 6,903 | 0.8973 | 0.8031 | 0.7643 | 0.7832 | 0.9533 |
| Retrained w/o zero-hour | RF | 27,439 | 6,903 | 0.8974 | 0.7948 | 0.7786 | 0.7866 | 0.9532 |
| Original model, test w/o > 1 year | RF | 27,939 | 6,979 | 0.8960 | 0.7939 | 0.7635 | 0.7784 | 0.9518 |
| Retrained w/o > 1 year | RF | 27,821 | 6,979 | 0.8964 | 0.7958 | 0.7629 | 0.7790 | 0.9522 |

F1 changes by less than 0.008 and ROC AUC by at most 0.0015. 20 of the 82
zero-hour test requests were LR false alarms (17 for RF), so removing them
raises precision slightly. Conclusions are unchanged.

**C. Threshold chosen on the validation set.** The F1-maximising threshold on
validation was **0.30** for LR (validation F1 0.8048 vs 0.7823 at 0.5) and
**0.41** for RF (0.8029 vs 0.7809). Applied once to the test set:

| Model | Threshold | Accuracy | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| LR | 0.50 | 0.8996 | 0.7910 | 0.7906 | 0.7908 |
| LR | 0.30 | 0.8880 | 0.7166 | 0.8825 | 0.7909 |
| RF | 0.50 | 0.8961 | 0.7947 | 0.7643 | 0.7792 |
| RF | 0.41 | 0.8995 | 0.7658 | 0.8371 | 0.7999 |

A lower threshold trades precision for recall. For LR, F1 stays the same while
recall rises from 79% to 88%. RF at 0.41 has the highest test F1 (0.800); the
gain comes from the threshold, not better ranking.

**D. Label availability at the start of the test period** (cutoff 2025-08-16 04:13:12).
A label is determinable if the request was closed by the cutoff, or if 72 h had
already passed (then it is certainly > 72 h).

| | Rows |
|---|---:|
| Training rows | 27,939 |
| Closed by cutoff | 27,399 |
| Still open at cutoff | 540 (97.41% of them > 72 h) |
| ↳ open but 72 h already elapsed (label known) | 471 |
| **Not determinable at cutoff** | **69 (0.247%)** |

| Training data | Model | n train | % > 72 h | Acc. | Prec. | Recall | F1 | AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| All (original) | LR | 27,939 | 26.06 | 0.8996 | 0.7910 | 0.7906 | 0.7908 | 0.9508 |
| Determinable at cutoff | LR | 27,870 | 25.92 | 0.8998 | 0.7919 | 0.7900 | 0.7909 | 0.9508 |
| Closed by cutoff (naive) | LR | 27,399 | 24.65 | 0.8986 | 0.7969 | 0.7751 | 0.7858 | 0.9506 |
| All (original) | RF | 27,939 | 26.06 | 0.8961 | 0.7947 | 0.7643 | 0.7792 | 0.9519 |
| Determinable at cutoff | RF | 27,870 | 25.92 | 0.8961 | 0.7954 | 0.7631 | 0.7789 | 0.9519 |
| Closed by cutoff (naive) | RF | 27,399 | 24.65 | 0.8948 | 0.7954 | 0.7560 | 0.7752 | 0.9520 |

Only 0.25% of training labels depend on post-cutoff information, and removing
them changes nothing, so the evaluation is not inflated by future labels. The
naive "closed only" approach drops 471 known-slow requests and lowers recall
slightly. Still-open requests past 72 h should be labelled positive, not dropped.

---

## 13. Limitations and potential bias

1. **Selection bias: closed requests only.** Requests still open at download
   (2026-12-06) are absent, and these are the slowest. Experiment 12D covers
   label timing *within* the data, but can't recover missing requests.
2. **Administrative closure ≠ problem resolved** (e.g., NYPD closes when officers respond).
3. **Distribution shift:** the test period (autumn–winter 2025) has fewer slow
   requests (24.0% vs 26.1%) and more heating complaints (10.8% vs 7.7%).
4. **Coarse features:** most errors come from variation within a complaint
   type that the five features can't explain.
5. **Sampling:** 0.5% systematic sample; rare complaint types (42 of 148 seen in
   training had fewer than 10 rows) and small agencies have unreliable estimates.
   27 test requests had a complaint type unseen in training.
6. **Agency/complaint-type collinearity** makes individual coefficients hard to
   interpret separately (156 of 160 types belong to one agency).
7. **Limited model search:** a 6-setting Random Forest grid; no gradient boosting
   or probability calibration.
8. **Data quality:** 582 zero-hour and 124 over-one-year closures were kept (12A–B show little effect).
9. **Privacy:** the data are public and no personal identifiers were downloaded;
   addresses and coordinates were deliberately excluded.

---

## 14. Conclusions

1. Submission-time information predicts > 72-hour administrative closure well:
   Logistic Regression reaches accuracy 0.900, F1 0.791 and ROC AUC 0.951, against
   0.760 accuracy and zero recall for the majority baseline.
2. **Complaint type is the dominant predictor.** Agency adds almost nothing
   beyond it, and borough, hour and weekday add very little.
3. Random Forest (AUC 0.952, F1 0.779) does not meaningfully beat Logistic
   Regression, which fits the signal being mostly a per-complaint-type rate.
4. Errors are concentrated in complaint types and agencies with mixed outcomes
   (HPD housing types, DSNY, DEP, DOB, DPR). Better predictions would need
   information beyond the complaint category.
5. The findings hold up with zero-hour and > 1-year closures removed and with
   training restricted to labels known at the test cutoff. A validation-chosen
   threshold can raise recall to 88% at the same F1.

---

## 15. Reproducibility instructions

```bash
git clone https://github.com/jasonli20079/nyc-311-resolution-prediction.git
cd nyc-311-resolution-prediction
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add PostgreSQL user/password (never committed)

python run_pipeline.py --use-snapshot --skip-benchmark   # reproduces all committed results exactly
python run_pipeline.py --use-snapshot --skip-db          # without PostgreSQL
python run_pipeline.py                                   # fresh download (15–25 min; may differ slightly)

python -m pytest -q                                      # 9 unit tests
bash tests/smoke_test.sh                                 # whole pipeline on FAKE data (temp folder)
python -m tests.check_database_reproducibility           # database rebuilt twice and compared
```

Software used for the reported results: Python 3.13, pandas 3.0.5, NumPy 2.5.3,
scikit-learn 1.9.1, Matplotlib 3.11.2, PostgreSQL 16.15 (Linux). Also tested
with Python 3.11, pandas 2.1, NumPy 1.26, scikit-learn 1.3 and Matplotlib 3.8:
everything runs. Logistic Regression scores differ slightly under scikit-learn
1.3 (accuracy 0.9002 vs 0.8996); Random Forest scores were identical.

---

## 16. References

1. City of New York. *311 Service Requests from 2010 to Present* [dataset]. NYC Open Data. https://data.cityofnewyork.us/d/erm2-nwe9 (accessed 2026-12-06).
2. Tyler Technologies. *Socrata Open Data API (SODA) documentation.* https://dev.socrata.com/
3. Pedregosa, F. et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.
4. Breiman, L. (2001). Random Forests. *Machine Learning*, 45(1), 5–32.
5. McKinney, W. (2010). Data Structures for Statistical Computing in Python. *Proceedings of the 9th Python in Science Conference*, 56–61.
6. Harris, C. R. et al. (2020). Array programming with NumPy. *Nature*, 585, 357–362.
7. Hunter, J. D. (2007). Matplotlib: A 2D Graphics Environment. *Computing in Science & Engineering*, 9(3), 90–95.
8. The PostgreSQL Global Development Group. *PostgreSQL 16 Documentation* (indexes, `EXPLAIN`, `PERCENTILE_CONT`). https://www.postgresql.org/docs/16/
9. Saito, T., & Rehmsmeier, M. (2015). The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets. *PLoS ONE*, 10(3), e0118432.

---

## 17. Generated figures

| # | File | Shows |
|---|---|---|
| 1 | `figures/01_resolution_time_histogram.png` | Resolution time: linear (first 30 days) and log scale; 72 h line |
| 2 | `figures/02_median_by_complaint_type.png` | Median hours, 15 most common complaint types |
| 3 | `figures/03_borough_comparison.png` | Median hours and % > 72 h by borough (with n) |
| 4 | `figures/04_median_by_agency.png` | Median hours by agency (≥ 50 requests) |
| 5 | `figures/05_confusion_matrices.png` | Confusion matrices: baseline, LR, RF |
| 6 | `figures/06_top_coefficients.png` | 12 most positive / negative LR coefficients |
| 7 | `figures/07_model_comparison.png` | Accuracy, precision, recall, F1, ROC AUC for all three models |
| 8 | `figures/08_roc_curves.png` | ROC curves, LR vs RF |
| 9 | `figures/09_precision_recall_curves.png` | Precision-recall curves with 0.5-threshold points |
| 10 | `figures/10_feature_ablation.png` | ROC AUC and F1 for six feature sets |
| 11 | `figures/11_error_analysis_by_agency.png` | LR false negatives/positives and error rate by agency |
| 12 | `figures/12_threshold_validation.png` | Precision/recall/F1 vs threshold on the validation set |

---

## 18. Experiment status and evidence

**Completed and run on the real data snapshot**

| Experiment | Code | Main outputs |
|---|---|---|
| Download (2026-12-06) + snapshot | `data_collection/download_data.py`, `restore_snapshot.py` | `data/snapshot/…csv.gz` |
| Cleaning | `data_collection/clean_data.py` | `results/cleaning_report.md` |
| PostgreSQL schema, load, 6 queries | `sql/01–03`, `database/` | `results/sql/*.csv` |
| Index benchmark (2026-12-06) | `sql/04`, `database/run_queries.py` | `results/index_benchmark.csv` |
| Database reproducibility (2026-12-10) | `tests/check_database_reproducibility.py` | `results/database_reproducibility_check.md` |
| EDA | `analysis/eda.py` | figures 01–04, `results/eda_*` |
| Baseline / LR / RF comparison | `modeling/train_model.py` | figures 05–09, `results/model_metrics*` |
| Feature ablation | `modeling/ablation.py` | figure 10, `results/ablation_results.csv` |
| Error analysis | `modeling/error_analysis.py` | figure 11, `results/error_analysis_*` |
| Sensitivity (A–D) | `modeling/sensitivity.py` | figure 12, `results/sensitivity_results.csv` etc. |
| End-to-end notebook | `notebooks/nyc311_end_to_end.ipynb` | executed with 0 errors; saved outputs |

**Tests run**

* `python -m pytest -q`: 9 passed (Python 3.13 and 3.11).
* `bash tests/smoke_test.sh` and `--skip-db`: passed. Uses **synthetic** data in a
  temporary folder; no synthetic output is in `results/` or `figures/`.
* Database reproducibility check: PASSED.
* Full pipeline from the snapshot: every committed result file reproduced byte-for-byte
  in the original environment (2026-12-10). From a fresh download of the repository
  with a new virtual environment (2026-12-11), all numbers and tables matched exactly;
  only the PNG charts differed (font) and the live benchmark timings.

**Unsuccessful experiments (replaced, documented)**

* Sampling by sorting on the API's internal `:id`: not random (a 1,700-row June
  2025 sample covered only 8 days) and slow (about 90 s, often HTTP 503).
  Replaced by ID-suffix systematic sampling.
* Modulo filter `unique_key % 200` in SoQL: returned HTTP 500 (`unique_key` is
  stored as text). Replaced by `LIKE '%000'`-style patterns.

**Proposed, not done**

* Extra submission-time features (descriptor, ZIP / location, recent agency workload).
* Gradient boosting and probability calibration.
* Larger sample, or including still-open requests to reduce selection bias.
* `database/run_with_psql.sh` was run on synthetic data only, not on the real data.

**Synthetic data** (`tests/make_synthetic_data.py`) is used only by the unit
tests and smoke test. **All reported numbers come from the real snapshot.**
