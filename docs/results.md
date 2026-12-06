# Results and Interpretation

Every number in this document was copied from files produced by running
`python run_pipeline.py` on the real NYC Open Data download made on
**2026-12-06** (files in `results/` and `figures/`). Because the city keeps
updating the dataset, a new download may give slightly different numbers.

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

## 4–5. Machine learning results

**Chronological split** (`results/model_metrics.json`)

| | Requests | Period | % over 72 h |
|---|---:|---|---:|
| Training (earliest 80%) | 27,939 | 2024-01-01 → 2025-08-16 | 26.06% |
| Test (latest 20%) | 6,985 | 2025-08-16 → 2025-12-31 | 23.99% |

**Test-set metrics** (positive class = more than 72 hours)

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Majority-class baseline | 0.7601 | 0.0000 | 0.0000 | 0.0000 | — |
| **Logistic Regression** | **0.8996** | **0.7910** | **0.7906** | **0.7908** | **0.9508** |

**Confusion matrices** (`figures/05_confusion_matrices.png`)

| | Predicted ≤ 72 h | Predicted > 72 h |
|---|---:|---:|
| Baseline – actual ≤ 72 h | 5,309 | 0 |
| Baseline – actual > 72 h | 1,676 | 0 |
| Logistic Regression – actual ≤ 72 h | 4,959 | 350 |
| Logistic Regression – actual > 72 h | 351 | 1,325 |

### Which model is better, and why

**Logistic Regression is clearly better.**

* The baseline always predicts "72 hours or less" because 74% of training
  requests were. That gives 76.0% accuracy, but it never finds a single slow
  complaint (recall 0, precision 0 by convention, F1 0). This is why accuracy
  alone is misleading for this problem.
* Logistic Regression raises accuracy to 90.0% and finds 1,325 of the 1,676
  slow complaints (recall 79.1%). When it predicts "more than 72 hours" it is
  right 79.1% of the time (precision). Its two kinds of mistakes are almost
  equal (350 false alarms, 351 missed slow complaints).
* ROC AUC 0.95: if you pick one slow and one fast complaint at random, the
  model gives the slow one the higher probability 95% of the time.

**Harder cases (non-NYPD only)** (`results/model_metrics_non_nypd.csv`).
Because NYPD complaints are almost never slow, they are easy to predict. On
the 3,610 non-NYPD test requests (46.4% over 72 h):

| Model | Accuracy | Precision | Recall | F1 | ROC AUC |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.5360 | 0.0000 | 0.0000 | 0.0000 | — |
| Logistic Regression | 0.8061 | 0.7910 | 0.7910 | 0.7910 | 0.8659 |

So the model still beats the baseline by 27 percentage points of accuracy
on the hard cases. Part of the 90% overall accuracy comes from the easy
NYPD cases.

### What the model learned (`results/top_coefficients.csv`, `figures/06_top_coefficients.png`)

* **Agency and complaint type carry most of the signal.** The largest
  coefficient by far is `agency_NYPD` = −6.02: being an NYPD complaint
  multiplies the odds of taking more than 72 hours by 0.0024. Agencies with
  positive coefficients include EDC (+2.26), TLC (+1.96), HPD (+1.31),
  DPR (+0.94) and DOB (+0.76).
* Complaint-type coefficients adjust *within* an agency. For example
  `HEAT/HOT WATER` = −2.92: heat complaints are much faster than other HPD
  complaints. This matches the EDA (38.7 h median vs. 164–244 h for other
  housing complaints).
* **Time features matter a little.** Day of week ranges from −0.35 (Monday)
  to +0.49 (Friday). A Friday complaint has the weekend inside its 72-hour
  window, so it is more likely to go over. Submission-hour coefficients stay
  between −0.31 and +0.21.
* **Borough matters least** (coefficients −0.15 to +0.18). This agrees with
  the EDA: borough differences are mostly explained by which agency handles
  the complaint.

## 6. Limitations

* **Only closed requests are included.** Requests from late 2025 that were
  still open when the data were downloaded are missing, and those are
  probably slow ones. This can make the test period look a little faster
  than it really was.
* **"Closed" does not always mean "fixed".** For example, NYPD closes a
  request when officers respond, even if the problem continues.
* **The test period differs from training.** It has fewer requests over
  72 hours (24.0% vs 26.1%) and more heating complaints (10.8% vs 7.7%
  HEAT/HOT WATER), because it covers autumn and winter. The model was still
  evaluated on it unchanged, which is the honest test.
* 27 test requests had a complaint type never seen in training; the encoder
  put them in the "infrequent" group.
* Logistic Regression only adds up independent effects. It cannot learn
  combinations such as "this complaint type is slow only in this borough".
  A tree-based model could try that in future work.
* The sample is 0.5% of all closed requests. It is large enough for stable
  group statistics on common categories, but rare complaint types have few
  examples.
