# Data Quality Report

## 1. Pipeline Audit Summary

| Metric | Count / Value |
|---|---:|
| Raw Input Records | 18,150 |
| Clean Valid Records | 17,932 |
| Quarantined Records | 218 |
| Data Retention Rate | 98.8% |
| Missing Country Standardized to `UNK` | 120 |
| Missing Children Imputed to `0` | 93 |

## 2. Key Test Case & Quarantine Breakdown

| DQ Rule / Test Case | Quarantined Rows | Handling Policy |
|---|---:|---|
| Exact Duplicate Bookings (`DUPLICATE_BOOKING`) | 150 | First occurrence retained; duplicates moved to quarantine |
| Zero-Night Stays (`ZERO_NIGHT_STAY`) | 45 | Quarantined where `stays_in_weekend_nights + stays_in_week_nights == 0` |
| Zero-Guest Bookings (`ZERO_GUEST_BOOKING`) | 15 | Quarantined where `adults + children + babies == 0` |
| Negative ADR (`NEGATIVE_ADR`) | 5 | Quarantined where `adr < 0` |
| Extreme ADR Outlier (`EXTREME_ADR_OUTLIER`) | 3 | Quarantined where `adr > 1500` |

## 3. Missing Country Treatment

- Raw records with `NULL`, empty, or `NaN` country codes (**120** rows) were **preserved** rather than dropped, standardized to `'UNK'` (`is_missing_country = 1` in `DIM_COUNTRY`), so revenue and monthly cancellation totals remain unbiased.
- All quarantined rows are persisted in `data/processed/dq_quarantine.csv` and Oracle table `DQ_BOOKING_QUARANTINE` for auditability.
