"""Data cleaning, lead-time feature engineering, star-schema export, and DQ reporting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

MONTH_TO_NUM = {
    "January": 1, "February": 2, "March": 3, "April": 4,
    "May": 5, "June": 6, "July": 7, "August": 8,
    "September": 9, "October": 10, "November": 11, "December": 12,
}

LEAD_TIME_ORDER = [
    "0-7 Days",
    "8-30 Days",
    "31-90 Days",
    "91-180 Days",
    "181+ Days",
]

COUNTRY_REGION_MAP = {
    "PRT": "Southern Europe",
    "ESP": "Southern Europe",
    "ITA": "Southern Europe",
    "GBR": "Western & Northern Europe",
    "FRA": "Western & Northern Europe",
    "DEU": "Western & Northern Europe",
    "IRL": "Western & Northern Europe",
    "BEL": "Western & Northern Europe",
    "NLD": "Western & Northern Europe",
    "CHE": "Western & Northern Europe",
    "USA": "Americas",
    "BRA": "Americas",
    "UNK": "Unknown",
}


def assign_lead_time_bucket(lead_time: pd.Series) -> pd.Series:
    """Bucket lead_time (days) into standardized horizon categories."""
    bins = [-1, 7, 30, 90, 180, float("inf")]
    return pd.cut(lead_time, bins=bins, labels=LEAD_TIME_ORDER).astype(str)


def assign_season(month_num: pd.Series) -> pd.Series:
    """Map month number (1-12) to travel season."""
    conditions = [
        month_num.isin([12, 1, 2]),
        month_num.isin([3, 4, 5]),
        month_num.isin([6, 7, 8]),
        month_num.isin([9, 10, 11]),
    ]
    choices = ["Winter", "Spring", "Summer", "Autumn"]
    return pd.Series(np.select(conditions, choices, default="Unknown"), index=month_num.index)


def compute_risk_score_and_tier(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Compute a transparent, interpretable cancellation risk score (0-100) and tier."""
    score = np.full(len(df), 18.0)
    score += np.where(df["lead_time"] > 180, 26.0, np.where(df["lead_time"] > 90, 18.0, np.where(df["lead_time"] > 30, 9.0, 0.0)))
    score += np.where(df["deposit_type"] == "Non Refund", 28.0, 0.0)
    score += np.where(df["market_segment"].isin(["Groups", "Online TA"]), 12.0, 0.0)
    score += np.where(df["previous_cancellations"] > 0, 16.0, 0.0)
    score += np.where(df["total_of_special_requests"] == 0, 8.0, -8.0 * np.minimum(df["total_of_special_requests"], 2))
    score -= np.where(df["room_type_changed"] == 1, 10.0, 0.0)
    score -= np.where(df["is_repeated_guest"] == 1, 10.0, 0.0)
    score -= np.where(df["required_car_parking_spaces"] > 0, 14.0, 0.0)

    clipped = pd.Series(np.clip(np.round(score, 1), 0.0, 100.0), index=df.index)
    tier = pd.Series(
        np.where(clipped >= 60.0, "High", np.where(clipped >= 35.0, "Medium", "Low")),
        index=df.index,
    )
    return clipped, tier


def clean_and_engineer(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Clean raw bookings, quarantine anomalies, and add lead-time & revenue features."""
    df = raw_df.copy()
    raw_row_count = len(df)

    # Normalize string whitespace and pseudo-null country strings
    df["country"] = df["country"].replace(["NULL", "null", "", " "], np.nan)
    missing_country_raw = int(df["country"].isna().sum())
    df["is_missing_country"] = df["country"].isna().astype(int)
    df["country"] = df["country"].fillna("UNK").astype(str).str.strip().str.upper()

    # Fill missing children with 0 (standard Hotel Booking Demand rule)
    missing_children_raw = int(df["children"].isna().sum())
    df["children"] = df["children"].fillna(0).astype(int)
    df["adults"] = df["adults"].fillna(0).astype(int)
    df["babies"] = df["babies"].fillna(0).astype(int)

    # Fill agent / company missing IDs with 0 (no agent / direct)
    df["agent"] = df["agent"].fillna(0).astype(int)
    df["company"] = df["company"].fillna(0).astype(int)

    # Derived stay & guest counts before quarantine checks
    df["total_nights"] = df["stays_in_weekend_nights"] + df["stays_in_week_nights"]
    df["total_guests"] = df["adults"] + df["children"] + df["babies"]

    quarantine_frames: list[pd.DataFrame] = []

    # 1. Exact duplicate rows
    dup_mask = df.duplicated(keep="first")
    duplicate_count = int(dup_mask.sum())
    if duplicate_count > 0:
        q_dup = df.loc[dup_mask].copy()
        q_dup["dq_reason"] = "DUPLICATE_BOOKING"
        quarantine_frames.append(q_dup)
        df = df.loc[~dup_mask].copy()

    # 2. Zero-night stays (quarantine & report separately)
    zero_night_mask = df["total_nights"] <= 0
    zero_night_count = int(zero_night_mask.sum())
    if zero_night_count > 0:
        q_zn = df.loc[zero_night_mask].copy()
        q_zn["dq_reason"] = "ZERO_NIGHT_STAY"
        quarantine_frames.append(q_zn)
        df = df.loc[~zero_night_mask].copy()

    # 3. Zero-guest bookings
    zero_guest_mask = df["total_guests"] <= 0
    zero_guest_count = int(zero_guest_mask.sum())
    if zero_guest_count > 0:
        q_zg = df.loc[zero_guest_mask].copy()
        q_zg["dq_reason"] = "ZERO_GUEST_BOOKING"
        quarantine_frames.append(q_zg)
        df = df.loc[~zero_guest_mask].copy()

    # 4. Invalid ADR (< 0 or > 1500 extreme outlier)
    invalid_adr_mask = (df["adr"] < 0) | (df["adr"] > 1500)
    invalid_adr_count = int(invalid_adr_mask.sum())
    if invalid_adr_count > 0:
        q_adr = df.loc[invalid_adr_mask].copy()
        q_adr["dq_reason"] = np.where(q_adr["adr"] < 0, "NEGATIVE_ADR", "EXTREME_ADR_OUTLIER")
        quarantine_frames.append(q_adr)
        df = df.loc[~invalid_adr_mask].copy()

    # 5. Negative lead time guard
    neg_lt_mask = df["lead_time"] < 0
    neg_lt_count = int(neg_lt_mask.sum())
    if neg_lt_count > 0:
        q_lt = df.loc[neg_lt_mask].copy()
        q_lt["dq_reason"] = "NEGATIVE_LEAD_TIME"
        quarantine_frames.append(q_lt)
        df = df.loc[~neg_lt_mask].copy()

    df = df.reset_index(drop=True)
    df.insert(0, "booking_id", np.arange(1, len(df) + 1))

    # Date & lead-time feature engineering
    df["arrival_month_num"] = df["arrival_date_month"].map(MONTH_TO_NUM).astype(int)
    df["arrival_date"] = pd.to_datetime(
        dict(
            year=df["arrival_date_year"],
            month=df["arrival_month_num"],
            day=df["arrival_date_day_of_month"],
        )
    )
    df["year_month"] = df["arrival_date"].dt.strftime("%Y-%m")
    df["arrival_quarter"] = ((df["arrival_month_num"] - 1) // 3 + 1).astype(int)
    df["season"] = assign_season(df["arrival_month_num"])

    df["lead_time_bucket"] = assign_lead_time_bucket(df["lead_time"])
    df["lead_time_weeks"] = np.round(df["lead_time"] / 7.0, 2)
    df["lead_time_log"] = np.round(np.log1p(df["lead_time"]), 4)
    df["is_last_minute"] = (df["lead_time"] <= 7).astype(int)
    df["is_long_lead"] = (df["lead_time"] > 90).astype(int)

    # Stay & commercial features
    df["weekend_night_ratio"] = np.round(df["stays_in_weekend_nights"] / df["total_nights"], 4)
    df["room_type_changed"] = (df["reserved_room_type"] != df["assigned_room_type"]).astype(int)
    total_prev = df["previous_cancellations"] + df["previous_bookings_not_canceled"]
    df["prior_cancel_ratio"] = np.where(total_prev > 0, np.round(df["previous_cancellations"] / total_prev, 4), 0.0)

    df["expected_revenue"] = np.round(df["adr"] * df["total_nights"], 2)
    df["lost_revenue"] = np.where(df["is_canceled"] == 1, df["expected_revenue"], 0.0)
    df["realized_revenue"] = np.where(df["is_canceled"] == 0, df["expected_revenue"], 0.0)

    risk_score, risk_tier = compute_risk_score_and_tier(df)
    df["risk_score"] = risk_score
    df["risk_tier"] = risk_tier

    quarantine_df = (
        pd.concat(quarantine_frames, ignore_index=True)
        if quarantine_frames
        else pd.DataFrame(columns=list(raw_df.columns) + ["dq_reason"])
    )

    dq_summary = {
        "raw_rows": raw_row_count,
        "clean_rows": int(len(df)),
        "quarantined_rows": int(len(quarantine_df)),
        "retention_rate_pct": round((len(df) / raw_row_count) * 100, 2) if raw_row_count else 0.0,
        "missing_country_standardized_to_UNK": missing_country_raw,
        "missing_children_imputed_zero": missing_children_raw,
        "duplicates_removed": duplicate_count,
        "zero_night_stays_removed": zero_night_count,
        "zero_guest_bookings_removed": zero_guest_count,
        "invalid_adr_removed": invalid_adr_count,
        "negative_lead_time_removed": neg_lt_count,
        "clean_missing_country_unk_count": int((df["country"] == "UNK").sum()),
    }

    return df, quarantine_df, dq_summary


def build_star_schema(clean_df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split cleaned bookings into Star Schema dimension and fact tables."""
    # DIM_DATE
    dim_date = (
        clean_df[
            [
                "arrival_date",
                "arrival_date_year",
                "arrival_month_num",
                "arrival_date_month",
                "year_month",
                "arrival_quarter",
                "arrival_date_week_number",
                "arrival_date_day_of_month",
                "season",
            ]
        ]
        .drop_duplicates()
        .sort_values("arrival_date")
        .reset_index(drop=True)
    )
    dim_date["date_key"] = dim_date["arrival_date"].dt.strftime("%Y%m%d").astype(int)
    dim_date["full_date"] = dim_date["arrival_date"].dt.strftime("%Y-%m-%d")
    dim_date = dim_date.rename(
        columns={
            "arrival_date_year": "arrival_year",
            "arrival_date_month": "arrival_month_name",
            "arrival_date_week_number": "arrival_week_number",
            "arrival_date_day_of_month": "arrival_day_of_month",
        }
    )[
        [
            "date_key",
            "full_date",
            "arrival_year",
            "arrival_month_num",
            "arrival_month_name",
            "year_month",
            "arrival_quarter",
            "arrival_week_number",
            "arrival_day_of_month",
            "season",
        ]
    ]

    # DIM_HOTEL
    dim_hotel = (
        clean_df[["hotel"]]
        .drop_duplicates()
        .sort_values("hotel")
        .reset_index(drop=True)
    )
    dim_hotel.insert(0, "hotel_key", np.arange(1, len(dim_hotel) + 1))
    dim_hotel = dim_hotel.rename(columns={"hotel": "hotel_name"})
    dim_hotel["hotel_category"] = np.where(dim_hotel["hotel_name"] == "City Hotel", "Urban", "Leisure Resort")

    # DIM_CHANNEL
    dim_channel = (
        clean_df[["market_segment", "distribution_channel", "deposit_type"]]
        .drop_duplicates()
        .sort_values(["distribution_channel", "market_segment", "deposit_type"])
        .reset_index(drop=True)
    )
    dim_channel.insert(0, "channel_key", np.arange(1, len(dim_channel) + 1))

    # DIM_COUNTRY
    dim_country = (
        clean_df[["country", "is_missing_country"]]
        .drop_duplicates()
        .sort_values("country")
        .reset_index(drop=True)
    )
    dim_country.insert(0, "country_key", np.arange(1, len(dim_country) + 1))
    dim_country = dim_country.rename(columns={"country": "country_code"})
    dim_country["region_group"] = dim_country["country_code"].map(COUNTRY_REGION_MAP).fillna("Other International")

    # DIM_GUEST_PROFILE
    dim_guest = (
        clean_df[["customer_type", "is_repeated_guest"]]
        .drop_duplicates()
        .sort_values(["customer_type", "is_repeated_guest"])
        .reset_index(drop=True)
    )
    dim_guest.insert(0, "guest_profile_key", np.arange(1, len(dim_guest) + 1))
    dim_guest["guest_loyalty_tier"] = np.where(dim_guest["is_repeated_guest"] == 1, "Repeat Guest", "First-Time Guest")

    # Join keys to build FACT_BOOKINGS
    fact = clean_df.copy()
    fact["date_key"] = fact["arrival_date"].dt.strftime("%Y%m%d").astype(int)
    fact = fact.merge(dim_hotel[["hotel_key", "hotel_name"]], left_on="hotel", right_on="hotel_name", how="left")
    fact = fact.merge(
        dim_channel[["channel_key", "market_segment", "distribution_channel", "deposit_type"]],
        on=["market_segment", "distribution_channel", "deposit_type"],
        how="left",
    )
    fact = fact.merge(dim_country[["country_key", "country_code"]], left_on="country", right_on="country_code", how="left")
    fact = fact.merge(
        dim_guest[["guest_profile_key", "customer_type", "is_repeated_guest"]],
        on=["customer_type", "is_repeated_guest"],
        how="left",
    )

    fact_bookings = fact[
        [
            "booking_id",
            "date_key",
            "hotel_key",
            "channel_key",
            "country_key",
            "guest_profile_key",
            "is_canceled",
            "lead_time",
            "lead_time_bucket",
            "lead_time_weeks",
            "is_last_minute",
            "is_long_lead",
            "stays_in_weekend_nights",
            "stays_in_week_nights",
            "total_nights",
            "adults",
            "children",
            "babies",
            "total_guests",
            "adr",
            "expected_revenue",
            "lost_revenue",
            "realized_revenue",
            "meal",
            "reserved_room_type",
            "assigned_room_type",
            "room_type_changed",
            "previous_cancellations",
            "previous_bookings_not_canceled",
            "booking_changes",
            "days_in_waiting_list",
            "required_car_parking_spaces",
            "total_of_special_requests",
            "reservation_status",
            "reservation_status_date",
            "risk_score",
            "risk_tier",
        ]
    ]

    return {
        "dim_date": dim_date,
        "dim_hotel": dim_hotel,
        "dim_channel": dim_channel,
        "dim_country": dim_country,
        "dim_guest_profile": dim_guest,
        "fact_bookings": fact_bookings,
    }


def compute_metrics_summary(df: pd.DataFrame, dq_summary: dict[str, Any]) -> dict[str, Any]:
    """Compute core KPIs and breakdowns for reporting and SQL reconciliation."""
    total_bookings = int(len(df))
    canceled = int(df["is_canceled"].sum())
    realized = total_bookings - canceled
    cancel_rate = round((canceled / total_bookings) * 100, 2) if total_bookings else 0.0
    potential_rev = round(float(df["expected_revenue"].sum()), 2)
    lost_rev = round(float(df["lost_revenue"].sum()), 2)
    realized_rev = round(float(df["realized_revenue"].sum()), 2)

    by_month = (
        df.groupby(["arrival_month_num", "arrival_date_month"], as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_adr=("adr", "mean"),
            avg_lead_time=("lead_time", "mean"),
            lost_revenue=("lost_revenue", "sum"),
        )
        .sort_values("arrival_month_num")
    )
    by_month["cancellation_rate_pct"] = np.round((by_month["canceled_bookings"] / by_month["total_bookings"]) * 100, 2)
    by_month["avg_adr"] = np.round(by_month["avg_adr"], 2)
    by_month["avg_lead_time"] = np.round(by_month["avg_lead_time"], 1)
    by_month["lost_revenue"] = np.round(by_month["lost_revenue"], 2)

    by_channel = (
        df.groupby("distribution_channel", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_adr=("adr", "mean"),
            avg_lead_time=("lead_time", "mean"),
            lost_revenue=("lost_revenue", "sum"),
        )
        .sort_values("total_bookings", ascending=False)
    )
    by_channel["cancellation_rate_pct"] = np.round((by_channel["canceled_bookings"] / by_channel["total_bookings"]) * 100, 2)
    by_channel["avg_adr"] = np.round(by_channel["avg_adr"], 2)
    by_channel["avg_lead_time"] = np.round(by_channel["avg_lead_time"], 1)
    by_channel["lost_revenue"] = np.round(by_channel["lost_revenue"], 2)

    by_segment = (
        df.groupby("market_segment", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_adr=("adr", "mean"),
            avg_lead_time=("lead_time", "mean"),
            lost_revenue=("lost_revenue", "sum"),
        )
        .sort_values("total_bookings", ascending=False)
    )
    by_segment["cancellation_rate_pct"] = np.round((by_segment["canceled_bookings"] / by_segment["total_bookings"]) * 100, 2)
    by_segment["avg_adr"] = np.round(by_segment["avg_adr"], 2)
    by_segment["avg_lead_time"] = np.round(by_segment["avg_lead_time"], 1)
    by_segment["lost_revenue"] = np.round(by_segment["lost_revenue"], 2)

    by_lead = (
        df.groupby("lead_time_bucket", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_adr=("adr", "mean"),
            lost_revenue=("lost_revenue", "sum"),
        )
    )
    by_lead["lead_time_bucket"] = pd.Categorical(by_lead["lead_time_bucket"], categories=LEAD_TIME_ORDER, ordered=True)
    by_lead = by_lead.sort_values("lead_time_bucket")
    by_lead["cancellation_rate_pct"] = np.round((by_lead["canceled_bookings"] / by_lead["total_bookings"]) * 100, 2)
    by_lead["avg_adr"] = np.round(by_lead["avg_adr"], 2)
    by_lead["lost_revenue"] = np.round(by_lead["lost_revenue"], 2)
    by_lead["lead_time_bucket"] = by_lead["lead_time_bucket"].astype(str)

    by_hotel = (
        df.groupby("hotel", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_adr=("adr", "mean"),
            avg_lead_time=("lead_time", "mean"),
            lost_revenue=("lost_revenue", "sum"),
        )
    )
    by_hotel["cancellation_rate_pct"] = np.round((by_hotel["canceled_bookings"] / by_hotel["total_bookings"]) * 100, 2)
    by_hotel["avg_adr"] = np.round(by_hotel["avg_adr"], 2)
    by_hotel["avg_lead_time"] = np.round(by_hotel["avg_lead_time"], 1)
    by_hotel["lost_revenue"] = np.round(by_hotel["lost_revenue"], 2)

    by_deposit = (
        df.groupby("deposit_type", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            avg_lead_time=("lead_time", "mean"),
        )
    )
    by_deposit["cancellation_rate_pct"] = np.round((by_deposit["canceled_bookings"] / by_deposit["total_bookings"]) * 100, 2)
    by_deposit["avg_lead_time"] = np.round(by_deposit["avg_lead_time"], 1)

    by_risk_tier = (
        df.groupby("risk_tier", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
            lost_revenue=("lost_revenue", "sum"),
        )
    )
    by_risk_tier["cancellation_rate_pct"] = np.round((by_risk_tier["canceled_bookings"] / by_risk_tier["total_bookings"]) * 100, 2)
    by_risk_tier["lost_revenue"] = np.round(by_risk_tier["lost_revenue"], 2)

    by_country = (
        df.groupby("country", as_index=False)
        .agg(
            total_bookings=("booking_id", "count"),
            canceled_bookings=("is_canceled", "sum"),
        )
        .sort_values("total_bookings", ascending=False)
        .head(12)
    )
    by_country["cancellation_rate_pct"] = np.round((by_country["canceled_bookings"] / by_country["total_bookings"]) * 100, 2)

    return {
        "kpis": {
            "total_bookings": total_bookings,
            "canceled_bookings": canceled,
            "realized_bookings": realized,
            "overall_cancellation_rate_pct": cancel_rate,
            "avg_lead_time_days": round(float(df["lead_time"].mean()), 1),
            "avg_lead_time_canceled": round(float(df.loc[df["is_canceled"] == 1, "lead_time"].mean()), 1),
            "avg_lead_time_realized": round(float(df.loc[df["is_canceled"] == 0, "lead_time"].mean()), 1),
            "avg_adr": round(float(df["adr"].mean()), 2),
            "potential_revenue": potential_rev,
            "lost_revenue": lost_rev,
            "realized_revenue": realized_rev,
            "revenue_realization_rate_pct": round((realized_rev / potential_rev) * 100, 2) if potential_rev else 0.0,
            "room_upgrade_rate_pct": round(float(df["room_type_changed"].mean() * 100), 2),
            "repeat_guest_cancel_rate_pct": round(float(df.loc[df["is_repeated_guest"] == 1, "is_canceled"].mean() * 100), 2),
        },
        "data_quality": dq_summary,
        "by_month": by_month.to_dict(orient="records"),
        "by_channel": by_channel.to_dict(orient="records"),
        "by_segment": by_segment.to_dict(orient="records"),
        "by_lead_time": by_lead.to_dict(orient="records"),
        "by_hotel": by_hotel.to_dict(orient="records"),
        "by_deposit": by_deposit.to_dict(orient="records"),
        "by_risk_tier": by_risk_tier.to_dict(orient="records"),
        "top_countries": by_country.to_dict(orient="records"),
    }


def run_pipeline(
    input_path: Path,
    processed_dir: Path,
    warehouse_dir: Path,
    reports_dir: Path,
) -> dict[str, Any]:
    """Execute end-to-end cleaning, star schema generation, and metrics export."""
    raw_df = pd.read_csv(input_path)
    clean_df, quarantine_df, dq_summary = clean_and_engineer(raw_df)

    processed_dir.mkdir(parents=True, exist_ok=True)
    warehouse_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    clean_df.to_csv(processed_dir / "hotel_bookings_clean.csv", index=False)
    quarantine_df.to_csv(processed_dir / "dq_quarantine.csv", index=False)

    star_tables = build_star_schema(clean_df)
    for name, table_df in star_tables.items():
        table_df.to_csv(warehouse_dir / f"{name}.csv", index=False)

    metrics = compute_metrics_summary(clean_df, dq_summary)
    with open(reports_dir / "metrics_summary.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean hotel booking data and build star schema.")
    parser.add_argument("--input", type=Path, default=Path("data/raw/hotel_bookings.csv"))
    parser.add_argument("--processed-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--warehouse-dir", type=Path, default=Path("data/warehouse"))
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()

    metrics = run_pipeline(args.input, args.processed_dir, args.warehouse_dir, args.reports_dir)
    print(f"Clean rows: {metrics['kpis']['total_bookings']:,} | Cancellation Rate: {metrics['kpis']['overall_cancellation_rate_pct']}%")
    print(f"Quarantined rows: {metrics['data_quality']['quarantined_rows']:,}")


if __name__ == "__main__":
    main()
