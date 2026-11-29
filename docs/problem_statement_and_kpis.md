# Problem Statement & KPI Definitions

## 1. Business Problem Statement
Hotels face substantial revenue leakage, forecasting inaccuracy, and suboptimal room inventory allocation due to booking cancellations and last-minute no-shows. When rooms are reserved and later cancelled—especially on long lead-time or zero-deposit bookings—properties lose the opportunity to resell that inventory at optimal Average Daily Rates (ADR), or are forced into deep last-minute discounting.

**Objective:**  
Analyze historical hotel booking demand across **City Hotel** and **Resort Hotel** properties to:
1. Measure and reconcile cancellation rates across **arrival months**, **distribution channels**, **market segments**, and **lead-time horizons**.
2. Identify and quantify **data quality anomalies** (zero-night stays, missing country codes, duplicate booking records, invalid guest counts, and ADR outliers) through reproducible Python and SQL validation rules.
3. Build a **high-risk booking profile** to flag reservations most likely to cancel before check-in.
4. Deliver an industry-grade **Star Schema** in Oracle SQL and a **Power BI** analytical layer enabling revenue managers to slice cancellations by hotel type, channel, deposit policy, and lead-time bucket.

---

## 2. Scope & Analytical Dimensions
- **Properties:** City Hotel, Resort Hotel
- **Time Granularity:** Arrival Year, Arrival Month, Arrival Week, Lead-Time Bucket
- **Commercial Dimensions:** Market Segment, Distribution Channel, Deposit Type, Customer Type, Meal Plan, Room Type Match (`reserved_room_type` vs. `assigned_room_type`)
- **Guest Dimensions:** Country, Repeated Guest Flag, Prior Cancellations, Special Requests

---

## 3. Core KPI Definitions

| KPI Name | Formula / Logic | Business Purpose |
|---|---|---|
| **Total Valid Bookings** | `COUNT(booking_id)` after removing exact duplicates & invalid zero-guest/zero-night records (quarantined separately) | Baseline demand volume |
| **Cancelled Bookings** | `SUM(is_canceled)` where `is_canceled = 1` | Total lost reservations |
| **Cancellation Rate (%)** | `(SUM(is_canceled) / COUNT(booking_id)) * 100` | Primary measure of booking attrition |
| **Realized Bookings** | `COUNT(booking_id) - SUM(is_canceled)` | Confirmed check-ins |
| **Average Lead Time (Days)** | `AVG(lead_time)` across valid bookings (and segmented by cancelled vs. realized) | Measures how far in advance guests book |
| **Average Daily Rate (ADR)** | `AVG(adr)` for valid non-negative rates | Pricing power per occupied night |
| **Total Potential Revenue** | `SUM(adr * total_nights)` | Gross revenue if 0% cancelled |
| **Revenue Lost to Cancellations** | `SUM(CASE WHEN is_canceled = 1 THEN adr * total_nights ELSE 0 END)` | Direct financial impact of cancellations |
| **Revenue Realization Rate (%)** | `(Realized Revenue / Total Potential Revenue) * 100` | Share of booked revenue actually retained |
| **Room Upgrade / Reassignment Rate (%)** | `(COUNT(WHERE reserved_room_type != assigned_room_type) / COUNT(*)) * 100` | Operational flexibility; correlates with lower cancellations |
| **Repeat Guest Cancellation Rate (%)** | `Cancellation Rate` filtered to `is_repeated_guest = 1` | Loyalty retention benchmark |

---

## 4. Lead-Time Bucket Definitions
To analyze cancellation behavior across booking horizons consistently in both Python and Oracle SQL:
- `0–7 Days` (Last-Minute)
- `8–30 Days` (Short-Term)
- `31–90 Days` (Medium-Term)
- `91–180 Days` (Long-Term)
- `181+ Days` (Very Long-Term / Early Bird)

---

## 5. Measurable Acceptance Criteria
1. **Monthly Reconciliation:** Cancellation rate by arrival month matches within `0.00%` (exact rounding to 2 decimals) across raw/cleaned Python outputs, SQL analytical queries, and BI dashboard views.
2. **Channel & Lead-Time Accuracy:** Cancellation rates by `distribution_channel`, `market_segment`, and `lead_time_bucket` are verified via automated unit tests and SQL cross-checks.
3. **Edge-Case Handling:** Zero-night stays, missing `country` values, and duplicate bookings are explicitly detected, logged in the data-quality report, and covered by unit tests.
4. **High-Risk Profile:** Quantified profile identifying top risk drivers (lead time, deposit type, channel/segment, previous cancellations, and special requests).
