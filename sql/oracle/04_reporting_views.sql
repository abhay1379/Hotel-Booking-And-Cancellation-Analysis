-- =============================================================================
-- 04_reporting_views.sql
-- Project 20: Hotel Booking and Cancellation Analysis
-- Purpose: Power BI-ready reporting views built on the Star Schema
-- =============================================================================

CREATE OR REPLACE VIEW VW_MONTHLY_CANCELLATION_KPI AS
SELECT
    d.arrival_year,
    d.arrival_month_num,
    d.arrival_month_name,
    d.year_month,
    d.season,
    h.hotel_name,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    COUNT(f.booking_id) - SUM(f.is_canceled) AS realized_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(f.adr), 2) AS avg_adr,
    ROUND(AVG(f.lead_time), 1) AS avg_lead_time_days,
    ROUND(SUM(f.expected_revenue), 2) AS potential_revenue,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue,
    ROUND(SUM(f.realized_revenue), 2) AS realized_revenue
FROM FACT_BOOKINGS f
JOIN DIM_DATE d ON f.date_key = d.date_key
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
GROUP BY
    d.arrival_year, d.arrival_month_num, d.arrival_month_name,
    d.year_month, d.season, h.hotel_name;

CREATE OR REPLACE VIEW VW_CHANNEL_PERFORMANCE AS
SELECT
    h.hotel_name,
    c.distribution_channel,
    c.market_segment,
    c.deposit_type,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(f.lead_time), 1) AS avg_lead_time_days,
    ROUND(AVG(f.adr), 2) AS avg_adr,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
JOIN DIM_CHANNEL c ON f.channel_key = c.channel_key
GROUP BY h.hotel_name, c.distribution_channel, c.market_segment, c.deposit_type;

CREATE OR REPLACE VIEW VW_LEAD_TIME_RISK AS
SELECT
    h.hotel_name,
    f.lead_time_bucket,
    CASE f.lead_time_bucket
        WHEN '0-7 Days' THEN 1
        WHEN '8-30 Days' THEN 2
        WHEN '31-90 Days' THEN 3
        WHEN '91-180 Days' THEN 4
        ELSE 5
    END AS lead_bucket_sort_order,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(f.adr), 2) AS avg_adr,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
GROUP BY h.hotel_name, f.lead_time_bucket;

CREATE OR REPLACE VIEW VW_HIGH_RISK_BOOKINGS AS
SELECT
    f.booking_id,
    d.full_date AS arrival_date,
    d.year_month,
    h.hotel_name,
    c.distribution_channel,
    c.market_segment,
    c.deposit_type,
    co.country_code,
    gp.customer_type,
    gp.guest_loyalty_tier,
    f.lead_time,
    f.lead_time_bucket,
    f.total_nights,
    f.adr,
    f.expected_revenue,
    f.total_of_special_requests,
    f.previous_cancellations,
    f.room_type_changed,
    f.risk_score,
    f.risk_tier,
    f.is_canceled
FROM FACT_BOOKINGS f
JOIN DIM_DATE d ON f.date_key = d.date_key
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
JOIN DIM_CHANNEL c ON f.channel_key = c.channel_key
JOIN DIM_COUNTRY co ON f.country_key = co.country_key
JOIN DIM_GUEST_PROFILE gp ON f.guest_profile_key = gp.guest_profile_key
WHERE f.risk_tier = 'High';
