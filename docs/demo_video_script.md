# Demo Video Walkthrough Script (3–5 Minutes)

Use this structured script when recording your project walkthrough video (`demo_video`):

1. **0:00 – 0:30 | Problem Statement & Business Context**
   - Introduce Project #20: *Hotel Booking and Cancellation Analysis*.
   - Explain why cancellations matter (lost ADR revenue, inventory forecasting errors) and show the KPI definitions in `docs/problem_statement_and_kpis.md`.
2. **0:30 – 1:15 | Data Pipeline & Quality Checks (Python)**
   - Show raw dataset ingestion and the automated data-quality checks (`src/clean_and_transform.py`).
   - Highlight how key test cases are caught and quarantined: **zero-night stays**, **missing country codes**, and **duplicate bookings**.
   - Run `python -m unittest discover -s tests -v` live to show all unit tests passing.
3. **1:15 – 2:15 | Star Schema & Oracle SQL Analytics**
   - Show the ER Star Schema diagram (`docs/star_schema_diagram.md`).
   - Walk through `sql/oracle/01_ddl_star_schema.sql`, `03_analytical_queries.sql`, and `04_reporting_views.sql`.
   - Show how SQL cancellation rates by month, channel, and lead-time bucket match Python outputs (`src/verify_analysis.py`).
4. **2:15 – 3:30 | Interactive Dashboard & Slicers**
   - Open the Power BI dashboard (`.pbix`) or the companion interactive HTML dashboard (`dashboard/index.html`).
   - Demonstrate slicing by **Hotel Type**, **Month**, **Distribution Channel**, and **Lead-Time Bucket**.
   - Drill down into high-risk bookings (long lead time + Online TA + Non-Refund / No-Deposit patterns + zero special requests).
5. **3:30 – 4:15 | Key Insights & Recommendations**
   - Summarize the high-risk booking profile and actionable recommendations from `reports/insights_summary.md` (tiered deposit policies for 91+ day lead times, overbooking buffers by channel/month, and targeted confirmation reminders).
