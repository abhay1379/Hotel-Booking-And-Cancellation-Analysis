"""Unit tests covering key data-quality test cases and acceptance criteria."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.clean_and_transform import (
    assign_lead_time_bucket,
    clean_and_engineer,
    compute_metrics_summary,
    run_pipeline,
)
from src.verify_analysis import verify_reconciliation


def _base_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "hotel": "City Hotel",
        "is_canceled": 0,
        "lead_time": 45,
        "arrival_date_year": 2024,
        "arrival_date_month": "July",
        "arrival_date_week_number": 28,
        "arrival_date_day_of_month": 15,
        "stays_in_weekend_nights": 1,
        "stays_in_week_nights": 2,
        "adults": 2,
        "children": 0.0,
        "babies": 0,
        "meal": "BB",
        "country": "PRT",
        "market_segment": "Online TA",
        "distribution_channel": "TA/TO",
        "is_repeated_guest": 0,
        "previous_cancellations": 0,
        "previous_bookings_not_canceled": 0,
        "reserved_room_type": "A",
        "assigned_room_type": "A",
        "booking_changes": 0,
        "deposit_type": "No Deposit",
        "agent": 9.0,
        "company": np.nan,
        "days_in_waiting_list": 0,
        "customer_type": "Transient",
        "adr": 120.0,
        "required_car_parking_spaces": 0,
        "total_of_special_requests": 0,
        "reservation_status": "Check-Out",
        "reservation_status_date": "2024-07-18",
    }
    row.update(overrides)
    return row


class TestHotelBookingPipeline(unittest.TestCase):
    def test_zero_night_stays_are_quarantined(self) -> None:
        raw = pd.DataFrame([
            _base_row(stays_in_weekend_nights=0, stays_in_week_nights=0),
            _base_row(stays_in_weekend_nights=1, stays_in_week_nights=2),
        ])
        clean_df, quarantine_df, dq = clean_and_engineer(raw)
        self.assertEqual(len(clean_df), 1)
        self.assertEqual(dq["zero_night_stays_removed"], 1)
        self.assertIn("ZERO_NIGHT_STAY", quarantine_df["dq_reason"].tolist())

    def test_missing_country_standardized_to_unk(self) -> None:
        raw = pd.DataFrame([
            _base_row(country=np.nan, adr=110.0),
            _base_row(country="NULL", adr=115.0),
            _base_row(country="esp", adr=125.0),
        ])
        clean_df, _, dq = clean_and_engineer(raw)
        self.assertEqual(len(clean_df), 3)
        self.assertEqual(dq["missing_country_standardized_to_UNK"], 2)
        self.assertEqual(clean_df["country"].tolist(), ["UNK", "UNK", "ESP"])
        self.assertEqual(clean_df["is_missing_country"].tolist(), [1, 1, 0])

    def test_duplicate_bookings_are_deduplicated_and_logged(self) -> None:
        r1 = _base_row(adr=130.0)
        r2 = _base_row(adr=130.0)  # Exact duplicate
        r3 = _base_row(adr=150.0, is_canceled=1, reservation_status="Canceled")
        raw = pd.DataFrame([r1, r2, r3])
        clean_df, quarantine_df, dq = clean_and_engineer(raw)
        self.assertEqual(len(clean_df), 2)
        self.assertEqual(dq["duplicates_removed"], 1)
        self.assertIn("DUPLICATE_BOOKING", quarantine_df["dq_reason"].tolist())

    def test_zero_guest_and_negative_adr_quarantined(self) -> None:
        raw = pd.DataFrame([
            _base_row(adults=0, children=0.0, babies=0),
            _base_row(adr=-25.0),
            _base_row(adr=140.0),
        ])
        clean_df, quarantine_df, dq = clean_and_engineer(raw)
        self.assertEqual(len(clean_df), 1)
        self.assertEqual(dq["zero_guest_bookings_removed"], 1)
        self.assertEqual(dq["invalid_adr_removed"], 1)
        self.assertEqual(set(quarantine_df["dq_reason"]), {"ZERO_GUEST_BOOKING", "NEGATIVE_ADR"})

    def test_lead_time_buckets_and_cancellation_rates(self) -> None:
        raw = pd.DataFrame([
            _base_row(lead_time=0, is_canceled=0, arrival_date_month="January"),
            _base_row(lead_time=7, is_canceled=1, arrival_date_month="January"),
            _base_row(lead_time=15, is_canceled=0, arrival_date_month="February"),
            _base_row(lead_time=60, is_canceled=1, arrival_date_month="February"),
            _base_row(lead_time=120, is_canceled=1, arrival_date_month="March"),
            _base_row(lead_time=240, is_canceled=1, arrival_date_month="March"),
        ])
        clean_df, _, dq = clean_and_engineer(raw)
        buckets = assign_lead_time_bucket(clean_df["lead_time"]).tolist()
        self.assertEqual(
            buckets,
            ["0-7 Days", "0-7 Days", "8-30 Days", "31-90 Days", "91-180 Days", "181+ Days"],
        )
        summary = compute_metrics_summary(clean_df, dq)
        jan = next(m for m in summary["by_month"] if m["arrival_date_month"] == "January")
        self.assertEqual(jan["total_bookings"], 2)
        self.assertEqual(jan["canceled_bookings"], 1)
        self.assertEqual(jan["cancellation_rate_pct"], 50.0)

    def test_end_to_end_pipeline_and_sql_reconciliation(self) -> None:
        raw = pd.DataFrame([
            _base_row(lead_time=5, is_canceled=0, arrival_date_month="April", distribution_channel="Direct"),
            _base_row(lead_time=100, is_canceled=1, arrival_date_month="April", distribution_channel="TA/TO"),
            _base_row(lead_time=200, is_canceled=1, arrival_date_month="May", distribution_channel="TA/TO"),
            _base_row(lead_time=200, is_canceled=1, arrival_date_month="May", distribution_channel="TA/TO"),  # dup
            _base_row(stays_in_weekend_nights=0, stays_in_week_nights=0),  # zero-night
        ])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_path = root / "raw.csv"
            raw.to_csv(raw_path, index=False)
            run_pipeline(
                input_path=raw_path,
                processed_dir=root / "processed",
                warehouse_dir=root / "warehouse",
                reports_dir=root / "reports",
            )
            results = verify_reconciliation(root / "warehouse", root / "reports" / "metrics_summary.json")
            self.assertTrue(all(results.values()))


if __name__ == "__main__":
    unittest.main()
