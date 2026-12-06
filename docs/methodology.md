# Methodology

This document explains *how* the project works and *why* each decision was made.
The actual numbers are in [`results.md`](results.md).

## 1. Data collection

* **Source:** NYC Open Data, "311 Service Requests from 2010 to Present"
  (dataset id `erm2-nwe9`), accessed through the public Socrata API
  (`https://data.cityofnewyork.us/resource/erm2-nwe9.json`).
* **Filter:** `status = 'Closed'` and `created_date` in 2024-01-01 to 2025-12-31.
* **Sampling: systematic 1-in-200 sample by request ID.** A request is kept if
  its `unique_key` ends in `000`, `200`, `400`, `600` or `800` (5 of the 1,000
  possible endings = 0.5%). 311 IDs are assigned one after another as
  complaints arrive, so this takes every 200th complaint. The sample covers
  every month, day and hour in proportion to the real complaint volume. It
  is reproducible because the same query always selects the same requests.
  The 2024–2025 download gave 35,100 requests (1,208–1,735 per month), inside
  the required 20,000–50,000 range.
* The API is queried **one month at a time** so that each query is small
  enough for the public API to answer, and failed requests are retried.
* **Why not a "random" sort?** An earlier version sorted each month by the
  API's internal row id (`:id`), assuming it was random. Testing showed it is
  not: a 1,700-row sample for June 2025 came from only 8 different days, and
  these queries were so slow that the API often rejected them (HTTP 503).
  Socrata has no built-in random sampling, so the systematic ID sample is
  used instead.
* The raw download is saved unchanged (`data/raw/nyc311_raw.csv`) so cleaning is
  reproducible and every removed row can be counted.

## 2. Cleaning rules

Applied in this order by `data_collection/clean_data.py`; the number of rows
each rule removes is written to `results/cleaning_report.md`.

| Rule | Why |
|---|---|
| Drop rows with a missing/non-numeric `unique_key` | Every request needs an ID (primary key) |
| Drop duplicate `unique_key` (keep first) | Primary key must be unique |
| Keep only `status = Closed` | Only completed complaints have a resolution time |
| Drop missing/unreadable `created_date` or `closed_date` | Resolution time cannot be computed |
| Drop `created_date` outside 2024–2025 | Outside the study period |
| Drop `closed_date < created_date` | Negative durations are impossible |
| Drop `closed_date` later than the cleaning date | Timestamp in the future is invalid |
| Drop missing `complaint_type` or `agency` | Needed for the database and the model |

Missing values that are **filled** instead of dropped: borough (`UNSPECIFIED`),
descriptor (`UNKNOWN`), invalid ZIP codes (left empty; ZIP is not a model feature).

**Derived columns:** `resolution_hours = (closed_date - created_date)` in hours,
`over_72_hours` (1 if `resolution_hours > 72`), `submission_hour`,
`day_of_week` (0 = Monday).

## 3. Database design

```
complaint_types                     service_requests
-----------------                   --------------------------------
complaint_type_id  PK  <----+       unique_key          PK
complaint_type     UNIQUE   +------ complaint_type_id   FK
                                    agency, borough, created_date,
                                    closed_date, resolution_hours,
                                    over_72_hours, submission_hour, ...
```

* `complaint_types` removes repetition: each complaint-type name is stored once.
* `CHECK` constraints enforce `closed_date >= created_date`, hours 0-23 and days 0-6.
* Loading uses a staging table: the CSV is bulk-copied with `COPY`, then
  `INSERT ... SELECT ... JOIN complaint_types` replaces the type name with its id.
* Medians use `PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_hours)`.

**Indexing demo:** two queries are timed (median of 7 runs with
`EXPLAIN ANALYZE`) before and after creating
`idx_requests_complaint_type (complaint_type_id)` and
`idx_requests_borough_created (borough, created_date)`. The composite index puts
the equality column (`borough`) first and the range column (`created_date`)
second, which lets PostgreSQL jump straight to the matching rows.

## 4. Machine learning

* **Features (all known at submission time):** `complaint_type`, `agency`,
  `borough`, `submission_hour`, `day_of_week`.
* **Not used:** `closed_date`, `resolution_hours`, or anything else recorded after
  the complaint was submitted (that would be data leakage).
* **Split:** requests are sorted by `created_date`; the earliest 80% are the
  training set and the latest 20% the test set. This imitates real use: the model
  is trained on the past and judged on the future.
* **Pipeline:** `ColumnTransformer(OneHotEncoder)` -> `LogisticRegression`.
  Because the encoder is inside the pipeline, it learns its categories from the
  training data only. Categories seen fewer than 10 times in training, and
  categories that appear only in the test set, are put in one "infrequent" group.
  Hour and weekday are one-hot encoded too, since their effect is not linear.
* **Baseline:** `DummyClassifier(strategy="most_frequent")` always predicts the
  class that was most common in training.

### How Logistic Regression makes a prediction

Each one-hot feature has a learned weight (coefficient). For a new complaint the
model adds up the weights of the features that are "on" (its complaint type, its
agency, its borough, its hour, its weekday) plus an intercept, giving a score
`z`. The probability of taking more than 72 hours is `1 / (1 + e^(-z))`. If the
probability is at least 0.5 the model predicts "more than 72 hours".
A positive coefficient raises the odds of a long resolution; `exp(coefficient)`
is the factor by which the odds are multiplied (`results/top_coefficients.csv`).

### Metrics (positive class = more than 72 hours)

* **Accuracy** – share of all test complaints predicted correctly.
* **Precision** – of the complaints predicted to take > 72 h, how many really did.
* **Recall** – of the complaints that really took > 72 h, how many were caught.
* **F1** – harmonic mean of precision and recall.
* **ROC AUC** (extra) – how well the predicted probabilities rank slow complaints
  above fast ones (0.5 = random guessing).

## 5. Reproducibility

* All settings (dates, sample size, threshold, split fraction) are in `config.py`.
* `python run_pipeline.py` re-runs everything in order.
* The NYC dataset is updated continuously, so a download on a different day can
  differ slightly (for example, records corrected by the city). The exact numbers
  reported in `results.md` come from the download made for this submission.
* `tests/smoke_test.sh` runs the whole pipeline on a small *fake* dataset in a
  temporary folder to check that the code works; its numbers are meaningless.
