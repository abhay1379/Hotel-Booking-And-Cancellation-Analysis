# Hotel Booking and Cancellation Analysis

**Domain:** Travel, Transport & Food  
**Core Stack:** Python (`pandas`, `numpy`, `scikit-learn`, `matplotlib`, `seaborn`) · Oracle SQL (Star Schema DDL, ETL, Window Functions, Views) · Power BI (Star Schema + DAX) · Interactive HTML Dashboard  
**Live Interactive Dashboard:** https://abhay1379.github.io/Hotel-Booking-And-Cancellation-Analysis/dashboard/

---

## 1. Project Overview
This end-to-end analytics project investigates hotel booking demand and cancellation behavior across **City Hotel** and **Resort Hotel** properties. It implements a reproducible data pipeline that:
- Audits and quarantines data-quality anomalies (**zero-night stays**, **duplicate bookings**, **zero-guest rows**, **ADR outliers**) while standardizing **missing country** codes to `'UNK'`.
- Engineers **lead-time features** (`lead_time_bucket`, `lead_time_weeks`, `lead_time_log`, `is_last_minute`, `is_long_lead`) and scores reservation cancellation risk (`risk_score`, `risk_tier`).
- Exports a normalized **Star Schema** (`DIM_DATE`, `DIM_HOTEL`, `DIM_CHANNEL`, `DIM_COUNTRY`, `DIM_GUEST_PROFILE`, `FACT_BOOKINGS`) for **Oracle Database** and **Power BI**.
- Reconciles monthly, channel, and lead-time cancellation rates 100% between Python and SQL.

---

## 2. Repository Structure

```text
hotel-booking-cancellation-analysis/
├── dashboard/
│   └── index.html                     # Interactive companion dashboard with live slicers
├── data/
│   ├── raw/hotel_bookings.csv         # Raw booking demand dataset (or drop Kaggle CSV here)
│   ├── processed/
│   │   ├── hotel_bookings_clean.csv   # Cleaned & feature-engineered dataset
│   │   └── dq_quarantine.csv          # Quarantined anomaly records + dq_reason
│   └── warehouse/                     # Star Schema CSVs for Oracle SQL*Loader & Power BI
│       ├── dim_date.csv
│       ├── dim_hotel.csv
│       ├── dim_channel.csv
│       ├── dim_country.csv
│       ├── dim_guest_profile.csv
│       └── fact_bookings.csv
├── docs/
│   ├── problem_statement_and_kpis.md  # Business problem, KPI formulas, acceptance criteria
│   ├── star_schema_diagram.md         # Mermaid ER diagram & table dictionary
│   └── demo_video_script.md           # 3–5 min walkthrough script
├── notebooks/
│   └── 01_hotel_booking_eda.ipynb     # Executed EDA + Random Forest driver analysis
├── powerbi/
│   ├── dax_measures.dax               # All Power BI DAX measures
│   └── power_bi_build_guide.md        # Step-by-step .pbix assembly & slicer guide
├── reports/
│   ├── figures/                       # Exported PNG charts from EDA
│   ├── data_quality_report.md         # Auto-generated DQ audit summary
│   ├── insights_summary.md            # Executive findings & high-risk booking profile
│   └── metrics_summary.json           # Reconciled KPI benchmark JSON
├── sql/oracle/
│   ├── 01_ddl_star_schema.sql         # Oracle 19c+ Staging, DQ Quarantine & Star Schema DDL
│   ├── 02_load_and_transform.sql      # DQ quarantine + MERGE dimensions + FACT_BOOKINGS ETL
│   ├── 03_analytical_queries.sql      # Monthly, rolling 3M, channel, lead-time & risk queries
│   ├── 04_reporting_views.sql         # Power BI reporting views (VW_*)
│   └── hotel_bookings.ctl             # SQL*Loader control file for STG_HOTEL_BOOKINGS
├── src/
│   ├── generate_dataset.py            # Synthetic 32-col dataset generator with DQ test cases
│   ├── clean_and_transform.py         # Cleaning, feature engineering, Star Schema export
│   ├── verify_analysis.py             # Python vs. Star-Schema SQL reconciliation check
│   └── generate_reports.py            # Generates DQ report, insights & HTML dashboard
├── tests/
│   └── test_booking_pipeline.py       # Unit tests for zero-night stays, missing country, duplicates
└── requirements.txt
```

---

## 3. Quick Start

```powershell
# 1. (Optional) Regenerate synthetic dataset or place your Kaggle hotel_bookings.csv in data/raw/
python src/generate_dataset.py

# 2. Clean data, engineer lead-time features, and export Star Schema tables
python src/clean_and_transform.py

# 3. Reconcile Python vs. SQL cancellation rates (month, channel, lead time)
python src/verify_analysis.py

# 4. Run unit tests (zero-night stays, missing country, duplicates, reconciliation)
python -m unittest discover -s tests -v

# 5. Regenerate reports and interactive HTML dashboard
python src/generate_reports.py
```

To preview the interactive dashboard immediately without Power BI Desktop, open `dashboard/index.html` in any browser. To build the `.pbix` file in Power BI Desktop, follow [powerbi/power_bi_build_guide.md](powerbi/power_bi_build_guide.md).

---

## 4. Acceptance Criteria Verification

| Criterion | Status | Evidence |
|---|---|---|
| Monthly, channel & lead-time cancellation rates reconciled | Pass | `src/verify_analysis.py` (`PASS` across all 3 dimensions) |
| Key test cases (zero-night stays, missing country, duplicates) | Pass | `tests/test_booking_pipeline.py` (6/6 tests passing) & `reports/data_quality_report.md` |
| High-risk booking profile documented | Pass | `reports/insights_summary.md` & `VW_HIGH_RISK_BOOKINGS` |
| Oracle SQL scripts (DDL, load, queries, views) | Ready | `sql/oracle/01_ddl_star_schema.sql` through `04_reporting_views.sql` |
| Power BI model & interactive dashboard | Ready | `powerbi/dax_measures.dax`, `powerbi/power_bi_build_guide.md`, `dashboard/index.html` |
