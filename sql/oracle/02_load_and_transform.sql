-- =============================================================================
-- 02_load_and_transform.sql
-- Project 20: Hotel Booking and Cancellation Analysis
-- Purpose: Quarantine anomalies from STG_HOTEL_BOOKINGS and populate Star Schema
-- Note: Load data/raw/hotel_bookings.csv into STG_HOTEL_BOOKINGS via SQL*Loader
--       (see hotel_bookings.ctl) or Oracle SQL Developer Import Wizard first.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Step 1: Quarantine Data Quality Anomalies
-- -----------------------------------------------------------------------------
INSERT INTO DQ_BOOKING_QUARANTINE (
    dq_reason, hotel, arrival_date_year, arrival_date_month, arrival_date_day_of_month,
    stays_in_weekend_nights, stays_in_week_nights, adults, children, babies,
    country, adr, lead_time
)
SELECT
    CASE
        WHEN (NVL(stays_in_weekend_nights, 0) + NVL(stays_in_week_nights, 0)) <= 0 THEN 'ZERO_NIGHT_STAY'
        WHEN (NVL(adults, 0) + NVL(children, 0) + NVL(babies, 0)) <= 0 THEN 'ZERO_GUEST_BOOKING'
        WHEN adr < 0 THEN 'NEGATIVE_ADR'
        WHEN adr > 1500 THEN 'EXTREME_ADR_OUTLIER'
        WHEN lead_time < 0 THEN 'NEGATIVE_LEAD_TIME'
    END AS dq_reason,
    hotel, arrival_date_year, arrival_date_month, arrival_date_day_of_month,
    stays_in_weekend_nights, stays_in_week_nights, adults, children, babies,
    country, adr, lead_time
FROM STG_HOTEL_BOOKINGS
WHERE (NVL(stays_in_weekend_nights, 0) + NVL(stays_in_week_nights, 0)) <= 0
   OR (NVL(adults, 0) + NVL(children, 0) + NVL(babies, 0)) <= 0
   OR adr < 0
   OR adr > 1500
   OR lead_time < 0;

-- Quarantine exact duplicate bookings (keeping row_num = 1)
INSERT INTO DQ_BOOKING_QUARANTINE (
    dq_reason, hotel, arrival_date_year, arrival_date_month, arrival_date_day_of_month,
    stays_in_weekend_nights, stays_in_week_nights, adults, children, babies,
    country, adr, lead_time
)
SELECT
    'DUPLICATE_BOOKING' AS dq_reason,
    hotel, arrival_date_year, arrival_date_month, arrival_date_day_of_month,
    stays_in_weekend_nights, stays_in_week_nights, adults, children, babies,
    country, adr, lead_time
FROM (
    SELECT
        s.*,
        ROW_NUMBER() OVER (
            PARTITION BY
                hotel, is_canceled, lead_time, arrival_date_year, arrival_date_month,
                arrival_date_day_of_month, stays_in_weekend_nights, stays_in_week_nights,
                adults, NVL(children, 0), babies, meal, NVL(NULLIF(UPPER(TRIM(country)), 'NULL'), 'UNK'),
                market_segment, distribution_channel, reserved_room_type, assigned_room_type,
                deposit_type, customer_type, adr, reservation_status, reservation_status_date
            ORDER BY ROWID
        ) AS rn
    FROM STG_HOTEL_BOOKINGS s
    WHERE (NVL(stays_in_weekend_nights, 0) + NVL(stays_in_week_nights, 0)) > 0
      AND (NVL(adults, 0) + NVL(children, 0) + NVL(babies, 0)) > 0
      AND adr BETWEEN 0 AND 1500
      AND lead_time >= 0
)
WHERE rn > 1;

-- -----------------------------------------------------------------------------
-- Step 2: Populate Dimensions (Idempotent MERGE statements)
-- -----------------------------------------------------------------------------
MERGE INTO DIM_HOTEL tgt
USING (
    SELECT DISTINCT hotel AS hotel_name,
           CASE WHEN hotel = 'City Hotel' THEN 'Urban' ELSE 'Leisure Resort' END AS hotel_category
    FROM STG_HOTEL_BOOKINGS
    WHERE hotel IS NOT NULL
) src
ON (tgt.hotel_name = src.hotel_name)
WHEN NOT MATCHED THEN
    INSERT (hotel_name, hotel_category)
    VALUES (src.hotel_name, src.hotel_category);

MERGE INTO DIM_CHANNEL tgt
USING (
    SELECT DISTINCT market_segment, distribution_channel, deposit_type
    FROM STG_HOTEL_BOOKINGS
) src
ON (
    tgt.market_segment = src.market_segment
    AND tgt.distribution_channel = src.distribution_channel
    AND tgt.deposit_type = src.deposit_type
)
WHEN NOT MATCHED THEN
    INSERT (market_segment, distribution_channel, deposit_type)
    VALUES (src.market_segment, src.distribution_channel, src.deposit_type);

MERGE INTO DIM_COUNTRY tgt
USING (
    SELECT DISTINCT
        CASE
            WHEN country IS NULL OR UPPER(TRIM(country)) IN ('NULL', '') THEN 'UNK'
            ELSE UPPER(TRIM(country))
        END AS country_code,
        CASE
            WHEN country IS NULL OR UPPER(TRIM(country)) IN ('NULL', '') THEN 1
            ELSE 0
        END AS is_missing_country
    FROM STG_HOTEL_BOOKINGS
) src
ON (tgt.country_code = src.country_code)
WHEN NOT MATCHED THEN
    INSERT (country_code, region_group, is_missing_country)
    VALUES (
        src.country_code,
        CASE
            WHEN src.country_code IN ('PRT', 'ESP', 'ITA') THEN 'Southern Europe'
            WHEN src.country_code IN ('GBR', 'FRA', 'DEU', 'IRL', 'BEL', 'NLD', 'CHE') THEN 'Western & Northern Europe'
            WHEN src.country_code IN ('USA', 'BRA') THEN 'Americas'
            WHEN src.country_code = 'UNK' THEN 'Unknown'
            ELSE 'Other International'
        END,
        src.is_missing_country
    );

MERGE INTO DIM_GUEST_PROFILE tgt
USING (
    SELECT DISTINCT
        customer_type,
        is_repeated_guest,
        CASE WHEN is_repeated_guest = 1 THEN 'Repeat Guest' ELSE 'First-Time Guest' END AS guest_loyalty_tier
    FROM STG_HOTEL_BOOKINGS
) src
ON (tgt.customer_type = src.customer_type AND tgt.is_repeated_guest = src.is_repeated_guest)
WHEN NOT MATCHED THEN
    INSERT (customer_type, is_repeated_guest, guest_loyalty_tier)
    VALUES (src.customer_type, src.is_repeated_guest, src.guest_loyalty_tier);

MERGE INTO DIM_DATE tgt
USING (
    SELECT DISTINCT
        TO_NUMBER(TO_CHAR(full_dt, 'YYYYMMDD')) AS date_key,
        full_dt AS full_date,
        arrival_date_year AS arrival_year,
        EXTRACT(MONTH FROM full_dt) AS arrival_month_num,
        arrival_date_month AS arrival_month_name,
        TO_CHAR(full_dt, 'YYYY-MM') AS year_month,
        TO_NUMBER(TO_CHAR(full_dt, 'Q')) AS arrival_quarter,
        arrival_date_week_number AS arrival_week_number,
        arrival_date_day_of_month AS arrival_day_of_month,
        CASE
            WHEN EXTRACT(MONTH FROM full_dt) IN (12, 1, 2) THEN 'Winter'
            WHEN EXTRACT(MONTH FROM full_dt) IN (3, 4, 5) THEN 'Spring'
            WHEN EXTRACT(MONTH FROM full_dt) IN (6, 7, 8) THEN 'Summer'
            ELSE 'Autumn'
        END AS season
    FROM (
        SELECT DISTINCT
            arrival_date_year,
            arrival_date_month,
            arrival_date_week_number,
            arrival_date_day_of_month,
            TO_DATE(
                arrival_date_year || '-' || arrival_date_month || '-' || LPAD(arrival_date_day_of_month, 2, '0'),
                'YYYY-Month-DD',
                'NLS_DATE_LANGUAGE=ENGLISH'
            ) AS full_dt
        FROM STG_HOTEL_BOOKINGS
    )
) src
ON (tgt.date_key = src.date_key)
WHEN NOT MATCHED THEN
    INSERT (
        date_key, full_date, arrival_year, arrival_month_num, arrival_month_name,
        year_month, arrival_quarter, arrival_week_number, arrival_day_of_month, season
    )
    VALUES (
        src.date_key, src.full_date, src.arrival_year, src.arrival_month_num, src.arrival_month_name,
        src.year_month, src.arrival_quarter, src.arrival_week_number, src.arrival_day_of_month, src.season
    );

-- -----------------------------------------------------------------------------
-- Step 3: Populate FACT_BOOKINGS (deduplicated, valid rows with risk scoring)
-- -----------------------------------------------------------------------------
INSERT INTO FACT_BOOKINGS (
    booking_id, date_key, hotel_key, channel_key, country_key, guest_profile_key,
    is_canceled, lead_time, lead_time_bucket, lead_time_weeks, is_last_minute, is_long_lead,
    stays_in_weekend_nights, stays_in_week_nights, total_nights,
    adults, children, babies, total_guests,
    adr, expected_revenue, lost_revenue, realized_revenue,
    meal, reserved_room_type, assigned_room_type, room_type_changed,
    previous_cancellations, previous_bookings_not_canceled, booking_changes,
    days_in_waiting_list, required_car_parking_spaces, total_of_special_requests,
    reservation_status, reservation_status_date, risk_score, risk_tier
)
WITH cleaned_stg AS (
    SELECT
        s.*,
        NVL(s.children, 0) AS clean_children,
        CASE
            WHEN s.country IS NULL OR UPPER(TRIM(s.country)) IN ('NULL', '') THEN 'UNK'
            ELSE UPPER(TRIM(s.country))
        END AS clean_country,
        (NVL(s.stays_in_weekend_nights, 0) + NVL(s.stays_in_week_nights, 0)) AS total_nights,
        (NVL(s.adults, 0) + NVL(s.children, 0) + NVL(s.babies, 0)) AS total_guests,
        TO_DATE(
            s.arrival_date_year || '-' || s.arrival_date_month || '-' || LPAD(s.arrival_date_day_of_month, 2, '0'),
            'YYYY-Month-DD',
            'NLS_DATE_LANGUAGE=ENGLISH'
        ) AS arrival_dt,
        ROW_NUMBER() OVER (
            PARTITION BY
                s.hotel, s.is_canceled, s.lead_time, s.arrival_date_year, s.arrival_date_month,
                s.arrival_date_day_of_month, s.stays_in_weekend_nights, s.stays_in_week_nights,
                s.adults, NVL(s.children, 0), s.babies, s.meal,
                NVL(NULLIF(UPPER(TRIM(s.country)), 'NULL'), 'UNK'),
                s.market_segment, s.distribution_channel, s.reserved_room_type, s.assigned_room_type,
                s.deposit_type, s.customer_type, s.adr, s.reservation_status, s.reservation_status_date
            ORDER BY ROWID
        ) AS rn
    FROM STG_HOTEL_BOOKINGS s
    WHERE (NVL(s.stays_in_weekend_nights, 0) + NVL(s.stays_in_week_nights, 0)) > 0
      AND (NVL(s.adults, 0) + NVL(s.children, 0) + NVL(s.babies, 0)) > 0
      AND s.adr BETWEEN 0 AND 1500
      AND s.lead_time >= 0
),
scored AS (
    SELECT
        ROW_NUMBER() OVER (ORDER BY c.arrival_dt, c.hotel, c.lead_time) AS booking_id,
        TO_NUMBER(TO_CHAR(c.arrival_dt, 'YYYYMMDD')) AS date_key,
        h.hotel_key,
        ch.channel_key,
        co.country_key,
        gp.guest_profile_key,
        c.is_canceled,
        c.lead_time,
        CASE
            WHEN c.lead_time <= 7 THEN '0-7 Days'
            WHEN c.lead_time <= 30 THEN '8-30 Days'
            WHEN c.lead_time <= 90 THEN '31-90 Days'
            WHEN c.lead_time <= 180 THEN '91-180 Days'
            ELSE '181+ Days'
        END AS lead_time_bucket,
        ROUND(c.lead_time / 7.0, 2) AS lead_time_weeks,
        CASE WHEN c.lead_time <= 7 THEN 1 ELSE 0 END AS is_last_minute,
        CASE WHEN c.lead_time > 90 THEN 1 ELSE 0 END AS is_long_lead,
        c.stays_in_weekend_nights,
        c.stays_in_week_nights,
        c.total_nights,
        c.adults,
        c.clean_children AS children,
        c.babies,
        c.total_guests,
        c.adr,
        ROUND(c.adr * c.total_nights, 2) AS expected_revenue,
        CASE WHEN c.is_canceled = 1 THEN ROUND(c.adr * c.total_nights, 2) ELSE 0 END AS lost_revenue,
        CASE WHEN c.is_canceled = 0 THEN ROUND(c.adr * c.total_nights, 2) ELSE 0 END AS realized_revenue,
        c.meal,
        c.reserved_room_type,
        c.assigned_room_type,
        CASE WHEN c.reserved_room_type != c.assigned_room_type THEN 1 ELSE 0 END AS room_type_changed,
        c.previous_cancellations,
        c.previous_bookings_not_canceled,
        c.booking_changes,
        c.days_in_waiting_list,
        c.required_car_parking_spaces,
        c.total_of_special_requests,
        c.reservation_status,
        TO_DATE(c.reservation_status_date, 'YYYY-MM-DD') AS reservation_status_date,
        LEAST(100, GREATEST(0, ROUND(
            18
            + CASE WHEN c.lead_time > 180 THEN 26 WHEN c.lead_time > 90 THEN 18 WHEN c.lead_time > 30 THEN 9 ELSE 0 END
            + CASE WHEN c.deposit_type = 'Non Refund' THEN 28 ELSE 0 END
            + CASE WHEN c.market_segment IN ('Groups', 'Online TA') THEN 12 ELSE 0 END
            + CASE WHEN c.previous_cancellations > 0 THEN 16 ELSE 0 END
            + CASE WHEN c.total_of_special_requests = 0 THEN 8 ELSE -8 * LEAST(c.total_of_special_requests, 2) END
            - CASE WHEN c.reserved_room_type != c.assigned_room_type THEN 10 ELSE 0 END
            - CASE WHEN c.is_repeated_guest = 1 THEN 10 ELSE 0 END
            - CASE WHEN c.required_car_parking_spaces > 0 THEN 14 ELSE 0 END
        , 1))) AS risk_score
    FROM cleaned_stg c
    JOIN DIM_HOTEL h ON c.hotel = h.hotel_name
    JOIN DIM_CHANNEL ch ON c.market_segment = ch.market_segment
                       AND c.distribution_channel = ch.distribution_channel
                       AND c.deposit_type = ch.deposit_type
    JOIN DIM_COUNTRY co ON c.clean_country = co.country_code
    JOIN DIM_GUEST_PROFILE gp ON c.customer_type = gp.customer_type
                             AND c.is_repeated_guest = gp.is_repeated_guest
    WHERE c.rn = 1
)
SELECT
    s.*,
    CASE
        WHEN s.risk_score >= 60 THEN 'High'
        WHEN s.risk_score >= 35 THEN 'Medium'
        ELSE 'Low'
    END AS risk_tier
FROM scored s;

COMMIT;
