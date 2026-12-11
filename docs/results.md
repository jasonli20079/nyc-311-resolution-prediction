# Results and Interpretation

Every number in this document was copied from files produced by running the
pipeline on the real NYC Open Data download made on **2026-12-06** (files in
`results/` and `figures/`). That download is saved in the repository as
`data/snapshot/nyc311_raw_2026-12-06.csv.gz`, and
`python run_pipeline.py --use-snapshot --skip-benchmark` reproduces every
number and table exactly (chart images can differ slightly in font on other
computers). A fresh download may differ slightly because the city
keeps updating the dataset.

The query-timing numbers in Section 3 change a little on every run; the ones
below are from the run saved in `results/index_benchmark.csv`.

---

## 1. Data collected and cleaned

| | Rows |
|---|---:|
| Raw closed requests downloaded (1-in-200 systematic sample, Jan 2024 – Dec 2025) | 35,100 |
| Removed: missing/unreadable `closed_date` | 176 |
| Removed by every other rule (duplicate IDs, missing IDs, invalid or out-of-range dates, negative durations, future dates, missing type/agency) | 0 |
| **Clean rows used in the analysis** | **34,924** |

Only 0.50% of rows were removed. Most rules removed nothing because the API
query already asked only for closed requests in 2024–2025, and sampling on the
request ID means each ID can appear only once. The checks are still run (and
were tested on deliberately dirty fake data in `tests/`) so the pipeline would
catch these problems if a future download contained them.
Full table: [`results/cleaning_report.md`](../results/cleaning_report.md).

Data-quality notes (rows kept):

* 17 requests have no borough → labelled `UNSPECIFIED`.
* 582 requests were closed in the same second they were created (0 hours).
* 26 requests have a created time of exactly 00:00:00.
* 124 requests took more than one year to close.

## 2. Exploratory data analysis

### Summary statistics (`results/eda_summary.json`)

| Statistic | Value |
|---|---:|
| Requests | 34,924 |
| Median resolution time | 7.31 hours |
| Mean resolution time | 281.26 hours |
| 25th / 75th / 90th percentile | 1.01 / 74.66 / 478.0 hours |
| Closed within 24 hours | 61.2% |
| **Took more than 72 hours** | **8,956 (25.64%)** |
| Complaint types / agencies | 160 / 15 |

The mean (281 h) is almost 40 times the median (7.3 h): a small number of very
slow requests pull the average up. That is why medians are used for the
group comparisons below.

### Histogram — `figures/01_resolution_time_histogram.png`

* On a normal axis almost everything is squeezed into the first bar: 92.1% of
  requests close within 30 days, and most within a few hours.
* On the log-scale panel the distribution has **two peaks**: one around
  1 hour (police-handled complaints such as noise and parking) and a second
  around 1–3 days (inspections and repairs by other agencies), followed by a
  long tail out to more than 10,000 hours.
* The 72-hour line sits on the right shoulder of the second peak, so a fair
  number of requests are close to the cut-off: 8.4% took between 48 and 96 hours.
  Those borderline cases are the hardest to classify.

### Median resolution time by complaint type — `figures/02_median_by_complaint_type.png`

Of the 15 most common complaint types:

* Police-handled types are fastest: Noise – Commercial 0.7 h,
  Noise – Street/Sidewalk 0.8 h, Noise – Residential 1.0 h,
  Illegal Parking 1.5 h, Blocked Driveway 1.7 h.
* Housing-condition types handled by HPD are far above 72 hours:
  UNSANITARY CONDITION 244.2 h, PLUMBING 192.2 h, PAINT/PLASTER 164.4 h
  (about 75–85% of each type take more than 72 hours).
* HEAT/HOT WATER is the exception among HPD types: median 38.7 h,
  only 13.9% over 72 hours.

### Median resolution time by agency — `figures/04_median_by_agency.png`, `results/sql/by_agency.csv`

* **NYPD** handles 16,250 requests (46.5% of the sample), with a median of
  1.17 h. Only 0.06% of NYPD requests took more than 72 hours.
* The slowest agencies are TLC (median 1,814 h, 87% over 72 h),
  EDC (1,172 h), DPR (Parks, 363 h) and DOB (Buildings, 337 h).
* HPD (housing, 7,485 requests) has a median of 80.9 h, with 54.9% over 72 h.

### Borough comparison — `figures/03_borough_comparison.png`

| Borough | Requests | Median hours | % over 72 h |
|---|---:|---:|---:|
| Queens | 8,451 | 4.64 | 20.84 |
| Brooklyn | 10,348 | 7.26 | 27.47 |
| Manhattan | 6,988 | 9.01 | 28.61 |
| Staten Island | 1,308 | 9.58 | 26.30 |
| Bronx | 7,812 | 11.09 | 25.63 |
| Unspecified | 17 | 41.03 | 41.18 (too few requests to interpret) |

Queens looks fastest and the Bronx slowest, but this mostly reflects **which
complaints** each borough files, not how fast each borough is served:

* 53.5% of Queens requests go to NYPD (fast), the highest share of any borough.
* 33.7% of Bronx requests go to HPD (slow housing complaints), compared with
  11.4% in Queens.
* With NYPD requests removed, the median order changes: Brooklyn 74.5 h,
  Bronx 68.0 h, Manhattan 63.7 h, Queens 54.5 h, Staten Island 51.1 h.

The share of requests over 72 hours varies much less between boroughs
(20.8%–28.6%) than between agencies (0.06%–100%). This already suggests that
borough will be a weak predictor compared with complaint type and agency.

### Other SQL findings

* **Seasonality** (`results/sql/monthly_trend.csv`): median resolution time is
  higher in winter (January 2024: 20.8 h; December 2025: 14.7 h) than in
  summer (June 2025: 3.4 h). This fits a larger share of heating complaints
  in winter and more quick noise complaints in summer. The share over 72
  hours is steadier, between 21.1% and 30.3% each month.
* **Slowest complaint type per borough in 2025** (at least 30 requests,
  `results/sql/slowest_types_per_borough_2025.csv`): Queens – Building/Use
  (3,588 h); Manhattan – For Hire Vehicle Complaint (2,306 h);
  Brooklyn – Maintenance or Facility (823 h); Bronx – GENERAL (605 h);
  Staten Island – Missed Collection (72.8 h).

## 3. Database indexing

`results/index_benchmark.csv` (median of 7 runs, `EXPLAIN ANALYZE`, PostgreSQL 16):

| Query | Before index | After index | Speed-up | Plan before → after |
|---|---:|---:|---:|---|
| One borough, one week (`borough = 'BRONX'` + date range) | 2.003 ms | 0.025 ms | 80x | Seq Scan → Bitmap Index Scan on `(borough, created_date)` |
| One complaint type (JOIN + `complaint_type = 'Rodent'`) | 3.728 ms | 0.234 ms | 16x | Seq Scan → Bitmap Index Scan on `complaint_type_id` |

Without an index, PostgreSQL reads all 34,924 rows (sequential scan) and then
throws most of them away. With the index it reads only the matching rows. The
composite index helps most because the borough-plus-week filter matches very
few rows. (The remaining Seq Scan in the second "after" plan is on
`complaint_types`, which has only 160 rows, so scanning it is cheaper than
using an index.) The absolute times are tiny because the table is small; the
same plan change matters much more on the full dataset, which has tens of
millions of rows.

**Reproducibility** (`results/database_reproducibility_check.md`): the database
was rebuilt from scratch twice in a separate database. Both builds loaded 160
complaint types and 34,924 requests, all six analysis-query results were
identical to the committed ones, and both benchmark queries showed the same
plan change (Seq Scan → Bitmap Index Scan). The re-measured timings were
1.789 → 0.027 ms and 1.815 → 0.026 ms (borough-week), and 3.771 → 0.217 ms and
4.536 → 0.214 ms (complaint type): similar speed-ups, with normal run-to-run variation.

## 4. Model comparison

**Chronological split** (`results/model_metrics.json`)

| | Requests | Period | % over 72 h |
|---|---:|---|---:|
| Training (earliest 80%) | 27,939 | 2024-01-01 → 2025-08-16 | 26.06% |
| ↳ sub-train (first 80% of training, for choosing settings) | 22,351 | 2024-01-01 → 2025-04-24 | |
| ↳ validation (last 20% of training, for choosing settings) | 5,588 | 2025-04-24 → 2025-08-16 | |
| Test (latest 20%) | 6,985 | 2025-08-16 → 2025-12-31 | 23.99% |

**Random Forest settings** were chosen on the validation set by ROC AUC
(`results/rf_validation.csv`); the test set was not used. All candidates use
300 trees and `max_features="sqrt"`:

| min_samples_leaf | max_depth | Validation ROC AUC |
|---:|---|---:|
| 1 | None | 0.9432 |
| 1 | 20 | 0.9500 |
| **5** | **None** | **0.9531** (chosen) |
| 5 | 20 | 0.9498 |
| 20 | None | 0.9501 |
| 20 | 20 | 0.9478 |

**Test-set metrics** (positive class = more than 72 hours, threshold 0.5;
`results/model_metrics.csv`, `figures/07_model_comparison.png`)

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Majority-class baseline | 0.7601 | 0.0000 | 0.0000 | 0.0000 | — |
| Logistic Regression | **0.8996** | 0.7910 | **0.7906** | **0.7908** | 0.9508 |
| Random Forest | 0.8961 | **0.7947** | 0.7643 | 0.7792 | **0.9519** |

Average precision (area under the precision-recall curve,
`figures/09_precision_recall_curves.png`): Logistic Regression 0.834,
Random Forest 0.843.

**Confusion matrices** (`figures/05_confusion_matrices.png`)

| Model | TN | FP | FN | TP |
|---|---:|---:|---:|---:|
| Majority-class baseline | 5,309 | 0 | 1,676 | 0 |
| Logistic Regression | 4,959 | 350 | 351 | 1,325 |
| Random Forest | 4,978 | 331 | 395 | 1,281 |

**Non-NYPD test requests only** (3,610 requests, 46.4% over 72 h;
`results/model_metrics_non_nypd.csv`)

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.5360 | 0.0000 | 0.0000 | 0.0000 | — |
| Logistic Regression | 0.8061 | 0.7910 | 0.7910 | 0.7910 | 0.8659 |
| Random Forest | 0.7992 | 0.7947 | 0.7648 | 0.7794 | 0.8695 |

### Which model is better, and why

* **Both models are far better than the baseline.** The baseline always
  predicts "72 hours or less" (74% of training requests were), which gives
  76.0% accuracy but finds none of the 1,676 slow complaints. Accuracy alone is
  misleading here; recall, precision and F1 show the real difference.
* **Random Forest is not meaningfully better than Logistic Regression.** It has
  a slightly higher ROC AUC (0.9519 vs 0.9508) and average precision (0.843 vs
  0.834), so it ranks complaints very slightly better, and the ROC curves
  (`figures/08_roc_curves.png`) almost overlap. At the default 0.5 threshold it
  is a little more conservative: fewer false alarms (331 vs 350) but more
  missed slow complaints (395 vs 351), hence a lower F1 (0.779 vs 0.791).
  The same pattern holds on the non-NYPD subset.
* **Why so similar?** Random Forest's advantage is learning feature
  combinations. The ablation and error analysis below show that almost all the
  signal is in complaint type alone, so there are few useful combinations left
  to learn from these five features.
* **Logistic Regression is the better practical choice:** same accuracy, slightly
  higher F1 at the default threshold, faster, and its coefficients can be read
  directly.
* ROC AUC 0.95 means: for a randomly chosen slow and fast complaint, the model
  gives the slow one the higher probability 95% of the time.

### What Logistic Regression learned (`results/top_coefficients.csv`, `figures/06_top_coefficients.png`)

* The largest coefficient is `agency_NYPD` = −6.02 (odds × 0.0024). Because
  156 of the 160 complaint types are handled by a single agency, agency and
  complaint-type coefficients overlap. The ablation shows that complaint type alone already
  captures almost all of this information.
* Complaint-type coefficients adjust *within* an agency. For example
  `HEAT/HOT WATER` = −2.92: heat complaints are much faster than other HPD
  complaints (EDA: 38.7 h median vs. 164–244 h for other housing complaints).
* **Time features matter a little.** Day of week ranges from −0.35 (Monday)
  to +0.49 (Friday). A Friday complaint has the weekend inside its 72-hour
  window. Submission-hour coefficients stay between −0.31 and +0.21.
* **Borough matters least** (coefficients −0.15 to +0.18).

## 5. Feature ablation (`results/ablation_results.csv`, `figures/10_feature_ablation.png`)

Each model was retrained with only some features and scored on the same test set.

| Feature set | One-hot columns | LR ROC AUC | LR F1 | RF ROC AUC | RF F1 |
|---|---:|---:|---:|---:|---:|
| Agency only | 14 | 0.8617 | 0.5984 | 0.8615 | 0.5984 |
| Complaint type only | 107 | 0.9467 | 0.7757 | 0.9469 | 0.7763 |
| Borough + time (hour, weekday) | 37 | 0.6645 | 0.0000 | 0.6500 | 0.0704 |
| All except agency | 144 | 0.9486 | 0.7897 | 0.9490 | 0.7688 |
| All except complaint type | 51 | 0.8736 | 0.5904 | 0.8750 | 0.5779 |
| All features | 158 | 0.9508 | 0.7908 | 0.9519 | 0.7792 |

* **Complaint type contributes most.** Alone it reaches ROC AUC 0.947, almost
  the full model's 0.951. Removing it costs the most (0.951 → 0.874 for LR;
  F1 0.791 → 0.590).
* **Agency is mostly redundant once complaint type is known.** Alone it
  reaches 0.862, but removing it from the full model barely matters
  (0.951 → 0.949). Agency is a coarser version of complaint type: 156 of the
  160 complaint types are handled by exactly one agency.
* **Borough and time carry a little signal on their own** (AUC 0.66 vs 0.50 for
  random guessing), but not enough to predict the minority class: Logistic
  Regression with only these features never predicts "> 72 h" (F1 = 0). Added
  to complaint type, they raise AUC only from 0.947 to 0.949.
* Ranking of contribution: complaint type ≫ agency > borough + time.

## 6. Error analysis

Logistic Regression at threshold 0.5 (Random Forest numbers are in the same
CSV files). Files: `results/error_analysis_by_agency.csv`,
`results/error_analysis_by_borough.csv`,
`results/error_analysis_by_complaint_type.csv`,
`results/error_analysis_summary.json`, `figures/11_error_analysis_by_agency.png`.
FP = predicted > 72 h but closed within 72 h; FN = missed slow complaint.
FP rate = FP / actual ≤ 72 h; FN rate = FN / actual > 72 h.

**By agency** (agencies with ≥ 30 test requests)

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

OOS (10), DOE (5), EDC (1) and OTI (1) have too few test requests to judge.

**By borough**

| Borough | n | % actual > 72 h | Error rate | FN rate | FP rate |
|---|---:|---:|---:|---:|---:|
| Brooklyn | 2,023 | 26.0 | 11.7% | 0.206 | 0.085 |
| Bronx | 1,670 | 22.5 | 6.5% | 0.141 | 0.043 |
| Queens | 1,653 | 19.7 | 9.8% | 0.283 | 0.053 |
| Manhattan | 1,356 | 28.0 | 10.9% | 0.201 | 0.074 |
| Staten Island | 282 | 25.2 | 16.0% | 0.310 | 0.109 |
| Unspecified | 1 | 0.0 | (1 request) | | |

**By complaint type** (15 most common in the test set; full table in the CSV)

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

1. **Within-type variation.** For 100 of the 126 complaint types in the test
   set, Logistic Regression gives *every* request of that type the same
   prediction. These types cover 88.4% of test requests and 62.1% of all
   errors (`error_analysis_summary.json`; Random Forest: 108 types, 90.3% of
   requests, 66.3% of errors). For example, all 86 slow HEAT/HOT WATER
   complaints are missed, and every fast UNSANITARY CONDITION, PLUMBING and
   PAINT/PLASTER complaint is a false alarm. The five features can't tell two
   requests of the same type apart.
2. **Agencies with mixed outcomes.** Error rates are highest for DCWP (33.3%,
   small n), DOB (32.7%), DPR (27.8%), DSNY (26.8%), DEP (21.3%), DOT (21.2%)
   and DHS (21.1%). The error *type* differs by agency:
   * DSNY (FN rate 0.62), DEP (0.58) and DHS (0.84) mostly **miss** slow complaints;
   * DOB (FP rate 0.83) and DPR (0.68) mostly raise **false alarms**.
3. **NYPD is almost perfect** (1 error in 3,375). This is why overall accuracy
   (90.0%) is higher than accuracy on non-NYPD requests (80.6%).
4. **Boroughs** differ less: error rates range from 6.5% (Bronx) to 16.0%
   (Staten Island, the smallest borough). Queens and Staten Island have the
   highest miss rates (0.28 and 0.31).
5. The `Noise` complaint type (handled by DEP; 117 requests, 49.6% slow) is the
   hardest common type, with errors in both directions (10 FP, 24 FN, 29.1% error rate).

## 7. Sensitivity analysis (`results/sensitivity_results.csv`)

The 72-hour target and the test period are unchanged in every experiment.

### A–B. Zero-hour closures and closures longer than one year

582 requests closed in 0 hours (500 in training, 82 in test; all ≤ 72 h) and
124 took more than one year (118 in training, 6 in test; all > 72 h).

| Scenario | Model | n train | n test | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Original | LR | 27,939 | 6,985 | 0.8996 | 0.7910 | 0.7906 | 0.7908 | 0.9508 |
| Original model, test without zero-hour | LR | 27,939 | 6,903 | 0.9013 | 0.8006 | 0.7906 | 0.7956 | 0.9523 |
| Retrained without zero-hour | LR | 27,439 | 6,903 | 0.9015 | 0.7968 | 0.7977 | 0.7973 | 0.9523 |
| Original model, test without > 1 year | LR | 27,939 | 6,979 | 0.8996 | 0.7903 | 0.7898 | 0.7901 | 0.9507 |
| Retrained without > 1 year | LR | 27,821 | 6,979 | 0.8998 | 0.7916 | 0.7892 | 0.7904 | 0.9508 |
| Original | RF | 27,939 | 6,985 | 0.8961 | 0.7947 | 0.7643 | 0.7792 | 0.9519 |
| Original model, test without zero-hour | RF | 27,939 | 6,903 | 0.8973 | 0.8031 | 0.7643 | 0.7832 | 0.9533 |
| Retrained without zero-hour | RF | 27,439 | 6,903 | 0.8974 | 0.7948 | 0.7786 | 0.7866 | 0.9532 |
| Original model, test without > 1 year | RF | 27,939 | 6,979 | 0.8960 | 0.7939 | 0.7635 | 0.7784 | 0.9518 |
| Retrained without > 1 year | RF | 27,821 | 6,979 | 0.8964 | 0.7958 | 0.7629 | 0.7790 | 0.9522 |

Both groups barely matter: F1 changes by less than 0.008 and ROC AUC by at
most 0.0015. 20 of the 82 zero-hour test requests were false alarms for the
original Logistic Regression model (17 for Random Forest), so removing them
from the test set raises precision slightly. Neither group distorts the
conclusions.

### C. Decision threshold chosen on the validation set (`results/threshold_validation.csv`, `figures/12_threshold_validation.png`)

The threshold maximising F1 on the validation set (the test set is not used)
was **0.30** for Logistic Regression (validation F1 0.805 vs 0.782 at 0.5) and
**0.41** for Random Forest (0.803 vs 0.781). Applied once to the test set:

| Model | Threshold | Accuracy | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Logistic Regression | 0.50 | 0.8996 | 0.7910 | 0.7906 | 0.7908 |
| Logistic Regression | 0.30 | 0.8880 | 0.7166 | 0.8825 | 0.7909 |
| Random Forest | 0.50 | 0.8961 | 0.7947 | 0.7643 | 0.7792 |
| Random Forest | 0.41 | 0.8995 | 0.7658 | 0.8371 | **0.7999** |

Lowering the threshold trades precision for recall. For Logistic Regression
the test F1 stays the same (0.791) but recall rises from 79% to 88%, which
fits a city that would rather not miss slow complaints. Random Forest with
its validation-chosen threshold has the highest test F1 of all runs (0.800),
but the gain over Logistic Regression is about one point and comes from the
threshold, not a better ranking (ROC AUC is unchanged).

### D. Were the training labels available at the start of the test period? (`results/label_availability.json`)

The test period starts at 2025-08-16 04:13:12 (the cutoff). A training label
was knowable at that moment if the request was already closed, or if 72 hours
had already passed (then it is certainly "> 72 h").

| | Rows |
|---|---:|
| Training rows | 27,939 |
| Closed by the cutoff | 27,399 |
| Still open at the cutoff | 540 (97.4% of them are > 72 h) |
| ↳ still open, but 72 h had already passed (label known = 1) | 471 |
| **Label not determinable at the cutoff** | **69 (0.25%)** |

| Training data | Model | n train | % > 72 h | Accuracy | F1 | ROC AUC |
|---|---|---:|---:|---:|---:|---:|
| All training rows (original) | LR | 27,939 | 26.06 | 0.8996 | 0.7908 | 0.9508 |
| Only labels determinable at cutoff | LR | 27,870 | 25.92 | 0.8998 | 0.7909 | 0.9508 |
| Only requests closed by cutoff (naive) | LR | 27,399 | 24.65 | 0.8986 | 0.7858 | 0.9506 |
| All training rows (original) | RF | 27,939 | 26.06 | 0.8961 | 0.7792 | 0.9519 |
| Only labels determinable at cutoff | RF | 27,870 | 25.92 | 0.8961 | 0.7789 | 0.9519 |
| Only requests closed by cutoff (naive) | RF | 27,399 | 24.65 | 0.8948 | 0.7752 | 0.9520 |

* Only 69 training labels (0.25%) depend on information from after the
  cutoff. Removing them changes nothing, so the original evaluation does not
  benefit from "future" labels.
* The naive approach (only requests already closed) throws away 471 known slow
  requests, lowers the training share of slow requests from 26.1% to 24.7%,
  and lowers recall and F1 slightly. Requests still open after 72 hours should
  be labelled "> 72 h", not dropped.

## 8. Limitations

* **Only requests closed by the download date are included.** Requests still
  open on 2026-12-06 are missing from the data entirely, and these are slow
  ones. Section 7D handles what was known *at the cutoff*, but it can't recover
  requests that are absent from the download.
* **"Closed" means administrative closure, not that the problem was fixed.**
  For example, NYPD closes a request when officers respond.
* **The test period differs from training**: 24.0% vs 26.1% slow, more heating
  complaints (10.8% vs 7.7% HEAT/HOT WATER) because it covers autumn and winter.
* **The features are coarse.** Most errors come from variation within a
  complaint type that these five features can't capture. Descriptor, location
  or agency workload might help, but were not tested.
* 27 test requests had a complaint type never seen in training (mapped to the
  "infrequent" group).
* The sample is 0.5% of all closed requests. Rare complaint types and small
  agencies (OOS, DOE, EDC, OTI) have too few examples for reliable per-group
  error rates.
* Only a small Random Forest grid (6 settings) was tried. Other models
  (e.g. gradient boosting) were not tested.

## 9. Conclusions

1. Information available at submission predicts whether administrative closure
   takes more than 72 hours well: ROC AUC 0.95, accuracy 90% vs 76% for the
   baseline, and recall 79% vs 0%.
2. **Complaint type is the dominant predictor.** Agency adds almost nothing
   beyond it, and borough, hour and weekday add very little.
3. A Random Forest does not beat Logistic Regression in a meaningful way, which
   is consistent with the signal being mostly a per-complaint-type rate.
4. The remaining errors are concentrated in complaint types and agencies with
   mixed outcomes (HPD housing types, DSNY, DEP, DOB, DPR). Improving them
   would need information beyond complaint category.
5. The results are robust to zero-hour closures, very long closures, and to
   using only labels that were available at the start of the test period. A
   threshold chosen on validation data can raise recall to 88% without losing F1.
