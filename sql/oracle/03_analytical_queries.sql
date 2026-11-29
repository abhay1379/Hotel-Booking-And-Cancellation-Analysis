-- =============================================================================
-- 03_analytical_queries.sql
-- Project 20: Hotel Booking and Cancellation Analysis
-- Purpose: Core Oracle SQL analytical queries for cancellation rates,
--          channel & lead-time trends, rolling window metrics, and high-risk profiling.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Query 1: Overall Portfolio KPI Summary
-- -----------------------------------------------------------------------------
SELECT
    COUNT(*) AS total_bookings,
    SUM(is_canceled) AS canceled_bookings,
    COUNT(*) - SUM(is_canceled) AS realized_bookings,
    ROUND(SUM(is_canceled) * 100.0 / NULLIF(COUNT(*), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(lead_time), 1) AS avg_lead_time_days,
    ROUND(AVG(adr), 2) AS avg_adr,
    ROUND(SUM(expected_revenue), 2) AS potential_revenue,
    ROUND(SUM(lost_revenue), 2) AS lost_revenue,
    ROUND(SUM(realized_revenue), 2) AS realized_revenue,
    ROUND(SUM(realized_revenue) * 100.0 / NULLIF(SUM(expected_revenue), 0), 2) AS revenue_realization_pct
FROM FACT_BOOKINGS;

-- -----------------------------------------------------------------------------
-- Query 2: Cancellation Rate by Arrival Month (Reconciliation Benchmark)
-- -----------------------------------------------------------------------------
SELECT
    d.arrival_month_num,
    d.arrival_month_name,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(f.adr), 2) AS avg_adr,
    ROUND(AVG(f.lead_time), 1) AS avg_lead_time_days,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
JOIN DIM_DATE d ON f.date_key = d.date_key
GROUP BY d.arrival_month_num, d.arrival_month_name
ORDER BY d.arrival_month_num;

-- -----------------------------------------------------------------------------
-- Query 3: Year-Month Trend with 3-Month Rolling Cancellation Rate (Window Function)
-- -----------------------------------------------------------------------------
WITH monthly_stats AS (
    SELECT
        d.year_month,
        COUNT(f.booking_id) AS total_bookings,
        SUM(f.is_canceled) AS canceled_bookings,
        ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS monthly_cancel_rate_pct,
        ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
    FROM FACT_BOOKINGS f
    JOIN DIM_DATE d ON f.date_key = d.date_key
    GROUP BY d.year_month
)
SELECT
    year_month,
    total_bookings,
    canceled_bookings,
    monthly_cancel_rate_pct,
    ROUND(
        AVG(monthly_cancel_rate_pct) OVER (
            ORDER BY year_month
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_3m_cancel_rate_pct,
    lost_revenue
FROM monthly_stats
ORDER BY year_month;

-- -----------------------------------------------------------------------------
-- Query 4: Cancellation Rate by Distribution Channel & Market Segment
-- -----------------------------------------------------------------------------
SELECT
    c.distribution_channel,
    c.market_segment,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(AVG(f.lead_time), 1) AS avg_lead_time_days,
    ROUND(AVG(f.adr), 2) AS avg_adr,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue,
    RANK() OVER (ORDER BY SUM(f.is_canceled) * 1.0 / NULLIF(COUNT(f.booking_id), 0) DESC) AS cancel_risk_rank
FROM FACT_BOOKINGS f
JOIN DIM_CHANNEL c ON f.channel_key = c.channel_key
GROUP BY c.distribution_channel, c.market_segment
ORDER BY cancellation_rate_pct DESC;

-- -----------------------------------------------------------------------------
-- Query 5: Cancellation Rate by Lead-Time Bucket & Hotel Type
-- -----------------------------------------------------------------------------
SELECT
    h.hotel_name,
    f.lead_time_bucket,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
GROUP BY h.hotel_name, f.lead_time_bucket
ORDER BY
    h.hotel_name,
    CASE f.lead_time_bucket
        WHEN '0-7 Days' THEN 1
        WHEN '8-30 Days' THEN 2
        WHEN '31-90 Days' THEN 3
        WHEN '91-180 Days' THEN 4
        ELSE 5
    END;

-- -----------------------------------------------------------------------------
-- Query 6: High-Risk Booking Profile Analysis (Risk Tier & Feature Drivers)
-- -----------------------------------------------------------------------------
SELECT
    f.risk_tier,
    COUNT(f.booking_id) AS total_bookings,
    ROUND(COUNT(f.booking_id) * 100.0 / SUM(COUNT(f.booking_id)) OVER (), 2) AS share_of_bookings_pct,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS actual_cancel_rate_pct,
    ROUND(AVG(f.lead_time), 1) AS avg_lead_time,
    ROUND(AVG(f.total_of_special_requests), 2) AS avg_special_requests,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
GROUP BY f.risk_tier
ORDER BY actual_cancel_rate_pct DESC;

-- Top High-Risk Segment Combinations (min 50 bookings)
SELECT
    h.hotel_name,
    c.market_segment,
    c.deposit_type,
    f.lead_time_bucket,
    CASE WHEN f.total_of_special_requests = 0 THEN 'No Requests' ELSE 'Has Requests' END AS request_flag,
    COUNT(f.booking_id) AS bookings,
    SUM(f.is_canceled) AS cancellations,
    ROUND(SUM(f.is_canceled) * 100.0 / COUNT(f.booking_id), 2) AS cancel_rate_pct,
    ROUND(SUM(f.lost_revenue), 2) AS lost_revenue
FROM FACT_BOOKINGS f
JOIN DIM_HOTEL h ON f.hotel_key = h.hotel_key
JOIN DIM_CHANNEL c ON f.channel_key = c.channel_key
GROUP BY
    h.hotel_name,
    c.market_segment,
    c.deposit_type,
    f.lead_time_bucket,
    CASE WHEN f.total_of_special_requests = 0 THEN 'No Requests' ELSE 'Has Requests' END
HAVING COUNT(f.booking_id) >= 50
ORDER BY cancel_rate_pct DESC
FETCH FIRST 15 ROWS ONLY;

-- -----------------------------------------------------------------------------
-- Query 7: Country & Missing-Country ('UNK') Cancellation Breakdown
-- -----------------------------------------------------------------------------
SELECT
    co.country_code,
    co.region_group,
    co.is_missing_country,
    COUNT(f.booking_id) AS total_bookings,
    SUM(f.is_canceled) AS canceled_bookings,
    ROUND(SUM(f.is_canceled) * 100.0 / NULLIF(COUNT(f.booking_id), 0), 2) AS cancellation_rate_pct
FROM FACT_BOOKINGS f
JOIN DIM_COUNTRY co ON f.country_key = co.country_key
GROUP BY co.country_code, co.region_group, co.is_missing_country
ORDER BY total_bookings DESC;
