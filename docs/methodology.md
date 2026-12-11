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

* **Research question:** can information available when a complaint is
  submitted predict whether its *administrative closure* (`closed_date`) will
  take more than 72 hours?
* **Features (all known at submission time):** `complaint_type`, `agency`,
  `borough`, `submission_hour`, `day_of_week`.
* **Not used:** `closed_date`, `resolution_hours`, or anything else recorded after
  the complaint was submitted (that would be data leakage). A unit test checks this.
* **Split:** requests are sorted by `created_date`; the earliest 80% are the
  training set and the latest 20% the test set. This imitates real use: the model
  is trained on the past and judged on the future.
* **Validation set:** whenever a setting has to be chosen (Random Forest
  settings, decision threshold), the training period is split again in time:
  the first 80% of training rows fit the candidates and the last 20%
  (2025-04-24 → 2025-08-16) score them. The chosen setting is then refit on all
  training rows. The test set is used only once, for the final scores.
* **Pipeline:** `ColumnTransformer(OneHotEncoder)` -> classifier. Because the
  encoder is inside the pipeline, it learns its categories from the training
  data only. Categories seen fewer than 10 times in training, and categories
  that appear only in the test set, are put in one "infrequent" group. Hour and
  weekday are one-hot encoded too, since their effect is not linear. The shared
  code is in `modeling/common.py`.
* **Models:**
  * **Baseline:** `DummyClassifier(strategy="most_frequent")` always predicts the
    class that was most common in training.
  * **Logistic Regression:** `LogisticRegression(max_iter=2000)`, otherwise default
    settings (L2 regularisation, C = 1).
  * **Random Forest:** `RandomForestClassifier(n_estimators=300, max_features="sqrt",
    random_state=42)`. `min_samples_leaf` ∈ {1, 5, 20} and `max_depth` ∈ {None, 20}
    were compared on the validation set by ROC AUC; the best was
    `min_samples_leaf=5`, `max_depth=None`.

### How Logistic Regression makes a prediction

Each one-hot feature has a learned weight (coefficient). For a new complaint the
model adds up the weights of the features that are "on" (its complaint type, its
agency, its borough, its hour, its weekday) plus an intercept, giving a score
`z`. The probability of taking more than 72 hours is `1 / (1 + e^(-z))`. If the
probability is at least 0.5 the model predicts "more than 72 hours".
A positive coefficient raises the odds of a long resolution; `exp(coefficient)`
is the factor by which the odds are multiplied (`results/top_coefficients.csv`).

### How the Random Forest makes a prediction

The forest is 300 decision trees. Each tree is trained on a bootstrap sample of
the training rows and, at every split, looks at a random subset of the one-hot
columns (`sqrt` of their number). A tree asks yes/no questions such as
"agency = NYPD?" and "complaint type = PLUMBING?" until it reaches a leaf with
at least 5 training requests. The forest's probability is the average of the
trees' leaf proportions. Unlike Logistic Regression, a tree can represent
combinations of features.

### Metrics (positive class = more than 72 hours)

* **Accuracy** – share of all test complaints predicted correctly.
* **Precision** – of the complaints predicted to take > 72 h, how many really did.
* **Recall** – of the complaints that really took > 72 h, how many were caught.
* **F1** – harmonic mean of precision and recall.
* **ROC AUC** – how well the predicted probabilities rank slow complaints
  above fast ones (0.5 = random guessing). It doesn't depend on the threshold.
* **Average precision** – area under the precision-recall curve (shown in figure 09).

## 5. Additional analyses

* **Feature ablation** (`modeling/ablation.py`): both models retrained on six
  feature sets (agency only; complaint type only; borough + time; all except
  agency; all except complaint type; all features) and scored on the same test set.
* **Error analysis** (`modeling/error_analysis.py`): using the saved test-set
  predictions, false positives and false negatives are counted per agency, per
  borough and for the 15 most common complaint types, with sample sizes and
  FP/FN/error rates. Groups with fewer than 30 test requests are flagged as
  small samples. It also measures how often a model gives every request of a
  complaint type the same prediction.
* **Sensitivity analysis** (`modeling/sensitivity.py`), with the 72-hour target unchanged:
  * removing zero-hour closures, and removing closures longer than one year
    (original model on the reduced test set, and retrained model on the same set);
  * choosing the decision threshold that maximises F1 on the validation set and
    applying it once to the test set;
  * label availability: at the first test submission time (the cutoff), a
    training label is *determinable* if the request was already closed or if
    72 hours had already passed. Models are retrained on determinable rows
    only, and (naively) on rows already closed by the cutoff.

## 6. Reproducibility

* All settings (dates, sample, threshold, split fractions, Random Forest grid,
  random seed) are in `config.py` and `modeling/common.py`.
* The raw download used for all reported results is committed as
  `data/snapshot/nyc311_raw_2026-12-06.csv.gz`; `restore_snapshot.py` verifies
  its SHA-256 checksum.
* `python run_pipeline.py --use-snapshot --skip-benchmark` re-runs everything in
  order and reproduces every committed number and table exactly (index-benchmark
  timings are kept, because timings vary by run and computer). Chart images can
  differ slightly in font between computers; the plotted values are the same.
* The NYC dataset is updated continuously, so a *fresh* download can differ
  slightly (for example, records corrected by the city).
* Tests: `python -m pytest -q` (unit tests), `bash tests/smoke_test.sh` (whole
  pipeline on a small *fake* dataset in a temporary folder; its numbers are
  meaningless), and `python -m tests.check_database_reproducibility` (database
  rebuilt twice and compared with the committed results).
