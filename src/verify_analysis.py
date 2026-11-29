"""Reconcile Python KPI metrics against Star Schema SQL query outputs."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd


def load_warehouse_into_sqlite(warehouse_dir: Path) -> sqlite3.Connection:
    """Load Star Schema CSV files into an in-memory SQLite DB to verify SQL logic."""
    conn = sqlite3.connect(":memory:")
    for table in [
        "dim_date",
        "dim_hotel",
        "dim_channel",
        "dim_country",
        "dim_guest_profile",
        "fact_bookings",
    ]:
        df = pd.read_csv(warehouse_dir / f"{table}.csv")
        df.to_sql(table, conn, index=False, if_exists="replace")
    return conn


def verify_reconciliation(warehouse_dir: Path, metrics_path: Path) -> dict[str, bool]:
    """Compare monthly, channel, and lead-time cancellation rates between SQL and Python."""
    with open(metrics_path, encoding="utf-8") as f:
        py_metrics = json.load(f)

    conn = load_warehouse_into_sqlite(warehouse_dir)

    sql_month = pd.read_sql_query(
        """
        SELECT
            d.arrival_month_num,
            d.arrival_month_name AS arrival_date_month,
            COUNT(f.booking_id) AS total_bookings,
            SUM(f.is_canceled) AS canceled_bookings,
            ROUND(SUM(f.is_canceled) * 100.0 / COUNT(f.booking_id), 2) AS cancellation_rate_pct
        FROM fact_bookings f
        JOIN dim_date d ON f.date_key = d.date_key
        GROUP BY d.arrival_month_num, d.arrival_month_name
        ORDER BY d.arrival_month_num
        """,
        conn,
    )

    sql_channel = pd.read_sql_query(
        """
        SELECT
            c.distribution_channel,
            COUNT(f.booking_id) AS total_bookings,
            SUM(f.is_canceled) AS canceled_bookings,
            ROUND(SUM(f.is_canceled) * 100.0 / COUNT(f.booking_id), 2) AS cancellation_rate_pct
        FROM fact_bookings f
        JOIN dim_channel c ON f.channel_key = c.channel_key
        GROUP BY c.distribution_channel
        ORDER BY total_bookings DESC
        """,
        conn,
    )

    sql_lead = pd.read_sql_query(
        """
        SELECT
            f.lead_time_bucket,
            COUNT(f.booking_id) AS total_bookings,
            SUM(f.is_canceled) AS canceled_bookings,
            ROUND(SUM(f.is_canceled) * 100.0 / COUNT(f.booking_id), 2) AS cancellation_rate_pct
        FROM fact_bookings f
        GROUP BY f.lead_time_bucket
        """,
        conn,
    )
    conn.close()

    py_month = pd.DataFrame(py_metrics["by_month"])
    month_merged = py_month.merge(sql_month, on=["arrival_month_num", "arrival_date_month"], suffixes=("_py", "_sql"))
    month_ok = (
        len(month_merged) == len(py_month)
        and (month_merged["total_bookings_py"] == month_merged["total_bookings_sql"]).all()
        and (month_merged["canceled_bookings_py"] == month_merged["canceled_bookings_sql"]).all()
        and (month_merged["cancellation_rate_pct_py"] == month_merged["cancellation_rate_pct_sql"]).all()
    )

    py_channel = pd.DataFrame(py_metrics["by_channel"])
    ch_merged = py_channel.merge(sql_channel, on="distribution_channel", suffixes=("_py", "_sql"))
    channel_ok = (
        len(ch_merged) == len(py_channel)
        and (ch_merged["total_bookings_py"] == ch_merged["total_bookings_sql"]).all()
        and (ch_merged["cancellation_rate_pct_py"] == ch_merged["cancellation_rate_pct_sql"]).all()
    )

    py_lead = pd.DataFrame(py_metrics["by_lead_time"])
    lt_merged = py_lead.merge(sql_lead, on="lead_time_bucket", suffixes=("_py", "_sql"))
    lead_ok = (
        len(lt_merged) == len(py_lead)
        and (lt_merged["total_bookings_py"] == lt_merged["total_bookings_sql"]).all()
        and (lt_merged["cancellation_rate_pct_py"] == lt_merged["cancellation_rate_pct_sql"]).all()
    )

    results = {
        "monthly_reconciled": bool(month_ok),
        "channel_reconciled": bool(channel_ok),
        "lead_time_reconciled": bool(lead_ok),
    }

    print("=== Python vs Star-Schema SQL Reconciliation ===")
    for k, v in results.items():
        print(f"  {k}: {'PASS' if v else 'FAIL'}")

    print("\nMonthly Cancellation Rate (SQL Verified):")
    print(sql_month.to_string(index=False))

    if not all(results.values()):
        raise SystemExit("Reconciliation failed!")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Python vs SQL reconciliation.")
    parser.add_argument("--warehouse-dir", type=Path, default=Path("data/warehouse"))
    parser.add_argument("--metrics-path", type=Path, default=Path("reports/metrics_summary.json"))
    args = parser.parse_args()
    verify_reconciliation(args.warehouse_dir, args.metrics_path)


if __name__ == "__main__":
    main()
