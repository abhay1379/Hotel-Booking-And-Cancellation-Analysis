# Power BI Dashboard Build Guide (`.pbix`)

Because `.pbix` is a binary Power BI Desktop project format, follow these steps to assemble and save the interactive `.pbix` report on Windows using the pre-built Star Schema tables or Oracle SQL views:

## 1. Connect Data Source
- **Option A (CSV Star Schema — Fastest):**
  1. Open **Power BI Desktop** -> *Get Data* -> *Text/CSV*.
  2. Import all 6 files from `data/warehouse/`:
     - `fact_bookings.csv`
     - `dim_date.csv`
     - `dim_hotel.csv`
     - `dim_channel.csv`
     - `dim_country.csv`
     - `dim_guest_profile.csv`
- **Option B (Oracle Database):**
  1. Execute `sql/oracle/01_ddl_star_schema.sql`, `02_load_and_transform.sql`, and `04_reporting_views.sql`.
  2. In Power BI Desktop -> *Get Data* -> *Oracle Database* and import the `DIM_*` and `FACT_BOOKINGS` tables (or `VW_*` views).

## 2. Configure Star-Schema Relationships (Model View)
Ensure single-direction (`1:*`) relationships from each dimension to `fact_bookings`:
- `dim_date[date_key]` -> `fact_bookings[date_key]`
- `dim_hotel[hotel_key]` -> `fact_bookings[hotel_key]`
- `dim_channel[channel_key]` -> `fact_bookings[channel_key]`
- `dim_country[country_key]` -> `fact_bookings[country_key]`
- `dim_guest_profile[guest_profile_key]` -> `fact_bookings[guest_profile_key]`

Sort `dim_date[arrival_month_name]` by `dim_date[arrival_month_num]`.

## 3. Add DAX Measures
Create a `_Measures` table and paste the measures from `powerbi/dax_measures.dax`. Format `Cancellation Rate %`, `Revenue Realization Rate %`, and `Room Upgrade Rate %` as Percentage (`0.00%`).

## 4. Recommended Report Pages & Slicers
- **Top Slicers (Synced Across Pages):**
  - `dim_hotel[hotel_name]` (Tile slicer: City Hotel / Resort Hotel)
  - `dim_date[arrival_year]` & `dim_date[arrival_month_name]`
  - `dim_channel[distribution_channel]` & `dim_channel[deposit_type]`
  - `fact_bookings[lead_time_bucket]`
- **Page 1 — Executive Cancellation Overview:**
  - KPI Cards: `Total Bookings`, `Cancellation Rate %`, `Revenue Lost to Cancellations`, `Average Lead Time (Days)`, `Average Daily Rate (ADR)`
  - Line & Clustered Column Chart: `Total Bookings` & `Cancellation Rate %` by `arrival_month_name` (with drill-down to `arrival_week_number` & `full_date`)
  - Horizontal Bar Chart: `Cancellation Rate %` by `market_segment`
  - Column Chart: `Cancellation Rate %` by `lead_time_bucket`
- **Page 2 — High-Risk Booking Drill-Down:**
  - Donut Chart: `Total Bookings` by `risk_tier` (`High`, `Medium`, `Low`)
  - Matrix Visual: `hotel_name` -> `market_segment` -> `deposit_type` showing `Total Bookings`, `Cancellation Rate %`, and `Revenue Lost to Cancellations`
  - Detail Table (`VW_HIGH_RISK_BOOKINGS` / `fact_bookings` filtered to `risk_tier = "High"`) with drill-through on `booking_id`.
