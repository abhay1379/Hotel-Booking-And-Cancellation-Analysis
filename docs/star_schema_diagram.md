# Star Schema & Data Model Diagram

This project models hotel booking demand using a **Star Schema** optimized for Oracle SQL analytics and Power BI DirectQuery/Import slicing.

## 1. Star Schema Diagram (Mermaid ER)

```mermaid
erDiagram
    FACT_BOOKINGS ||--o{ DIM_DATE : "arrival_date_key"
    FACT_BOOKINGS ||--o{ DIM_HOTEL : "hotel_key"
    FACT_BOOKINGS ||--o{ DIM_CHANNEL : "channel_key"
    FACT_BOOKINGS ||--o{ DIM_COUNTRY : "country_key"
    FACT_BOOKINGS ||--o{ DIM_GUEST_PROFILE : "guest_profile_key"

    FACT_BOOKINGS {
        NUMBER booking_id PK
        NUMBER date_key FK
        NUMBER hotel_key FK
        NUMBER channel_key FK
        NUMBER country_key FK
        NUMBER guest_profile_key FK
        NUMBER is_canceled
        NUMBER lead_time
        VARCHAR2 lead_time_bucket
        NUMBER stays_in_weekend_nights
        NUMBER stays_in_week_nights
        NUMBER total_nights
        NUMBER adults
        NUMBER children
        NUMBER babies
        NUMBER total_guests
        NUMBER adr
        NUMBER expected_revenue
        NUMBER lost_revenue
        VARCHAR2 meal
        VARCHAR2 reserved_room_type
        VARCHAR2 assigned_room_type
        NUMBER room_type_changed
        NUMBER booking_changes
        NUMBER days_in_waiting_list
        NUMBER required_car_parking_spaces
        NUMBER total_of_special_requests
        VARCHAR2 reservation_status
        DATE reservation_status_date
        VARCHAR2 risk_tier
    }

    DIM_DATE {
        NUMBER date_key PK
        DATE full_date
        NUMBER arrival_year
        NUMBER arrival_month_num
        VARCHAR2 arrival_month_name
        VARCHAR2 year_month
        NUMBER arrival_quarter
        NUMBER arrival_week_number
        NUMBER arrival_day_of_month
        VARCHAR2 season
    }

    DIM_HOTEL {
        NUMBER hotel_key PK
        VARCHAR2 hotel_name
        VARCHAR2 hotel_category
    }

    DIM_CHANNEL {
        NUMBER channel_key PK
        VARCHAR2 market_segment
        VARCHAR2 distribution_channel
        VARCHAR2 deposit_type
    }

    DIM_COUNTRY {
        NUMBER country_key PK
        VARCHAR2 country_code
        VARCHAR2 region_group
        NUMBER is_missing_country
    }

    DIM_GUEST_PROFILE {
        NUMBER guest_profile_key PK
        VARCHAR2 customer_type
        NUMBER is_repeated_guest
        VARCHAR2 guest_loyalty_tier
    }
```

---

## 2. Table Role Summary

| Table | Type | Grain / Purpose |
|---|---|---|
| `STG_HOTEL_BOOKINGS` | Staging | Raw landed CSV records prior to deduplication and anomaly quarantine |
| `DQ_BOOKING_QUARANTINE` | Audit / DQ | Rejected records (zero-night stays, zero-guest rows, negative ADR, exact duplicates) with `dq_reason` |
| `DIM_DATE` | Dimension | Calendar hierarchy (`arrival_year`, `arrival_month_num`, `year_month`, `season`) |
| `DIM_HOTEL` | Dimension | Property classification (`City Hotel`, `Resort Hotel`) |
| `DIM_CHANNEL` | Dimension | Commercial booking source & deposit policy (`market_segment`, `distribution_channel`, `deposit_type`) |
| `DIM_COUNTRY` | Dimension | ISO-3 country code with standardized `'UNK'` handling for missing country values |
| `DIM_GUEST_PROFILE` | Dimension | Customer type (`Transient`, `Contract`, `Group`, `Transient-Party`) and repeat-guest flag |
| `FACT_BOOKINGS` | Fact | One row per valid, deduplicated reservation with lead-time features, stay metrics, ADR, and cancellation flags |
