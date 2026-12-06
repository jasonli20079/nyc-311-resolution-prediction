# Data Cleaning Report

_Generated automatically by `data_collection/clean_data.py`._

- Raw rows downloaded: **35,100**
- Rows after cleaning: **34,924**
- Rows removed in total: **176** (0.50%)

## Rows removed by each rule

| Step | Reason | Rows before | Removed | Rows after |
|---|---|---:|---:|---:|
| Missing request ID | unique_key empty or not a number | 35,100 | 0 | 35,100 |
| Duplicate request ID | same unique_key appeared more than once (first copy kept) | 35,100 | 0 | 35,100 |
| Status not Closed | only completed complaints are studied | 35,100 | 0 | 35,100 |
| Missing/invalid created_date | submission time missing or unreadable | 35,100 | 0 | 35,100 |
| Missing/invalid closed_date | closing time missing or unreadable, so no resolution time | 35,100 | 176 | 34,924 |
| created_date outside 2024-2025 | outside the study period | 34,924 | 0 | 34,924 |
| closed_date before created_date | impossible negative resolution time | 34,924 | 0 | 34,924 |
| closed_date in the future | closing time later than the cleaning date | 34,924 | 0 | 34,924 |
| Missing complaint_type or agency | needed for the database and the model | 34,924 | 0 | 34,924 |

## Missing values that were filled (rows kept)

- Borough missing or 'Unspecified' -> labelled `UNSPECIFIED`: 17 rows
- ZIP code missing or not 5 digits -> left empty (not used by the model): 257 rows
- Missing descriptor -> `UNKNOWN`; missing agency name -> agency code

## Data-quality notes (rows kept)

- Requests closed at exactly the same second they were created (0 hours): 582
- Requests whose created time is exactly 00:00:00: 26. Some agencies appear to record only the date, which makes `submission_hour = 0` over-represented.

## Result

- Date range: 2024-01-01 00:14:34 to 2025-12-31 23:54:41
- Complaints taking more than 72 hours: 8,956 (25.64%)
