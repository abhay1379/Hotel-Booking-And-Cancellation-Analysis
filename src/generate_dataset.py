"""Generate a realistic Hotel Booking Demand dataset with controlled DQ test cases.

The output schema matches the standard 32-column Hotel Booking Demand dataset
(City Hotel & Resort Hotel), allowing seamless substitution with the public
Kaggle/Antonio et al. `hotel_bookings.csv` file.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

MONTH_WEIGHTS = np.array([
    0.055, 0.060, 0.080, 0.090, 0.100, 0.100,
    0.115, 0.120, 0.095, 0.085, 0.050, 0.050,
])
MONTH_WEIGHTS = MONTH_WEIGHTS / MONTH_WEIGHTS.sum()

COUNTRIES = ["PRT", "GBR", "FRA", "ESP", "DEU", "ITA", "IRL", "BEL", "BRA", "USA", "NLD", "CHE"]
COUNTRY_WEIGHTS = [0.36, 0.12, 0.10, 0.08, 0.07, 0.05, 0.04, 0.04, 0.04, 0.04, 0.03, 0.03]

SEGMENTS = ["Online TA", "Offline TA/TO", "Groups", "Direct", "Corporate", "Complementary"]
SEGMENT_WEIGHTS = [0.48, 0.20, 0.15, 0.11, 0.05, 0.01]

SEGMENT_TO_CHANNEL = {
    "Online TA": "TA/TO",
    "Offline TA/TO": "TA/TO",
    "Groups": "TA/TO",
    "Direct": "Direct",
    "Corporate": "Corporate",
    "Complementary": "Direct",
}

MEALS = ["BB", "HB", "SC", "FB"]
MEAL_WEIGHTS = [0.77, 0.12, 0.09, 0.02]

ROOMS = ["A", "D", "E", "F", "G", "C", "B"]
ROOM_WEIGHTS = [0.68, 0.16, 0.06, 0.04, 0.03, 0.02, 0.01]

CUSTOMER_TYPES = ["Transient", "Transient-Party", "Contract", "Group"]
CUSTOMER_WEIGHTS = [0.74, 0.21, 0.04, 0.01]


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def generate_hotel_bookings(n_rows: int = 18000, seed: int = 42) -> pd.DataFrame:
    """Create a synthetic hotel booking dataset plus intentional DQ anomalies."""
    rng = np.random.default_rng(seed)

    hotels = rng.choice(["City Hotel", "Resort Hotel"], size=n_rows, p=[0.66, 0.34])
    years = rng.choice([2023, 2024, 2025], size=n_rows, p=[0.25, 0.45, 0.30])
    month_idx = rng.choice(np.arange(1, 13), size=n_rows, p=MONTH_WEIGHTS)
    month_names = np.array([MONTH_NAMES[m - 1] for m in month_idx])

    arrival_dates = []
    week_numbers = []
    days_of_month = []
    for y, m in zip(years, month_idx):
        # Safe day range 1..28/30/31
        next_m = date(y + (m == 12), (m % 12) + 1, 1)
        max_day = (next_m - timedelta(days=1)).day
        d = int(rng.integers(1, max_day + 1))
        dt = date(int(y), int(m), d)
        arrival_dates.append(dt)
        week_numbers.append(dt.isocalendar().week)
        days_of_month.append(d)

    segments = rng.choice(SEGMENTS, size=n_rows, p=SEGMENT_WEIGHTS)
    channels = np.array([SEGMENT_TO_CHANNEL[s] for s in segments])

    # Lead time strongly depends on segment
    lead_time = np.zeros(n_rows, dtype=int)
    for i, seg in enumerate(segments):
        if seg == "Groups":
            lead_time[i] = int(np.clip(rng.gamma(shape=2.6, scale=65), 0, 520))
        elif seg == "Offline TA/TO":
            lead_time[i] = int(np.clip(rng.gamma(shape=2.0, scale=60), 0, 480))
        elif seg == "Online TA":
            lead_time[i] = int(np.clip(rng.gamma(shape=1.6, scale=50), 0, 420))
        elif seg == "Direct":
            lead_time[i] = int(np.clip(rng.gamma(shape=1.2, scale=32), 0, 300))
        else:
            lead_time[i] = int(np.clip(rng.gamma(shape=1.1, scale=18), 0, 180))

    # Deposit type correlates with Groups & long lead times
    deposit_type = np.full(n_rows, "No Deposit", dtype=object)
    for i in range(n_rows):
        if segments[i] == "Groups" and lead_time[i] > 60 and rng.random() < 0.45:
            deposit_type[i] = "Non Refund"
        elif segments[i] == "Offline TA/TO" and lead_time[i] > 120 and rng.random() < 0.25:
            deposit_type[i] = "Non Refund"
        elif rng.random() < 0.02:
            deposit_type[i] = "Refundable"

    weekend_nights = rng.choice([0, 1, 2, 3, 4], size=n_rows, p=[0.42, 0.28, 0.24, 0.04, 0.02])
    week_nights = rng.choice([0, 1, 2, 3, 4, 5, 7], size=n_rows, p=[0.08, 0.24, 0.28, 0.18, 0.10, 0.08, 0.04])
    # Ensure normal rows have >= 1 night before injecting zero-night test cases
    zero_mask = (weekend_nights + week_nights) == 0
    week_nights[zero_mask] = rng.integers(1, 4, size=int(zero_mask.sum()))

    adults = rng.choice([1, 2, 3, 4], size=n_rows, p=[0.20, 0.72, 0.06, 0.02])
    children = rng.choice([0, 1, 2], size=n_rows, p=[0.90, 0.06, 0.04]).astype(float)
    babies = rng.choice([0, 1], size=n_rows, p=[0.985, 0.015])
    # Introduce realistic sparse nulls in children (~0.5%)
    children[rng.random(n_rows) < 0.005] = np.nan

    meal = rng.choice(MEALS, size=n_rows, p=MEAL_WEIGHTS)
    country = rng.choice(COUNTRIES, size=n_rows, p=COUNTRY_WEIGHTS).astype(object)
    reserved_room = rng.choice(ROOMS, size=n_rows, p=ROOM_WEIGHTS)
    assigned_room = reserved_room.copy()
    upgrade_mask = rng.random(n_rows) < 0.13
    assigned_room[upgrade_mask] = rng.choice(ROOMS, size=int(upgrade_mask.sum()), p=ROOM_WEIGHTS)

    is_repeated = (rng.random(n_rows) < 0.035).astype(int)
    prev_cancel = np.where(
        rng.random(n_rows) < 0.06,
        rng.integers(1, 5, size=n_rows),
        0,
    )
    prev_not_cancel = np.where(is_repeated == 1, rng.integers(1, 8, size=n_rows), 0)
    booking_changes = rng.choice([0, 1, 2, 3], size=n_rows, p=[0.82, 0.12, 0.04, 0.02])
    waiting_days = np.where(rng.random(n_rows) < 0.03, rng.integers(5, 75, size=n_rows), 0)
    customer_type = rng.choice(CUSTOMER_TYPES, size=n_rows, p=CUSTOMER_WEIGHTS)
    parking = np.where((hotels == "Resort Hotel") & (rng.random(n_rows) < 0.14), 1, 0)
    special_req = rng.choice([0, 1, 2, 3], size=n_rows, p=[0.58, 0.27, 0.11, 0.04])

    # Agent & company IDs (nullable like Kaggle dataset)
    agent = np.where(channels == "TA/TO", rng.choice([9, 14, 240, 1, 6, 7], size=n_rows), np.nan)
    company = np.where(segments == "Corporate", rng.choice([40, 153, 219, 45], size=n_rows), np.nan)

    # Seasonal ADR model
    seasonal_mult = np.array([
        0.78, 0.80, 0.88, 0.96, 1.05, 1.15,
        1.32, 1.38, 1.12, 0.96, 0.82, 0.85,
    ])[month_idx - 1]
    base_adr = np.where(hotels == "City Hotel", 108.0, 96.0) * seasonal_mult
    room_premium = np.where(np.isin(reserved_room, ["D", "E", "F", "G"]), 28.0, 0.0)
    seg_discount = np.where(segments == "Corporate", -18.0, np.where(segments == "Groups", -15.0, 0.0))
    adr = np.round(np.clip(base_adr + room_premium + seg_discount + rng.normal(0, 22, size=n_rows), 25, 450), 2)
    adr[segments == "Complementary"] = 0.0

    # Cancellation probability model (creates realistic, strong analytical patterns)
    logit = (
        -1.65
        + 0.0068 * np.minimum(lead_time, 365)
        + np.where(hotels == "City Hotel", 0.28, -0.15)
        + np.where(segments == "Online TA", 0.35, 0.0)
        + np.where(segments == "Groups", 0.65, 0.0)
        + np.where(segments == "Direct", -0.75, 0.0)
        + np.where(segments == "Corporate", -0.65, 0.0)
        + np.where(deposit_type == "Non Refund", 1.85, 0.0)
        + np.where(country == "PRT", 0.42, 0.0)
        + 0.75 * (prev_cancel > 0).astype(float)
        - 0.55 * special_req
        - 0.75 * (reserved_room != assigned_room).astype(float)
        - 1.25 * (parking > 0).astype(float)
        - 0.70 * is_repeated
        + np.where(np.isin(month_idx, [6, 7, 8]), 0.20, 0.0)
    )
    cancel_prob = _sigmoid(logit)
    is_canceled = (rng.random(n_rows) < cancel_prob).astype(int)

    # Reservation status & status date
    res_status = []
    res_status_date = []
    for dt, canceled, nights in zip(arrival_dates, is_canceled, weekend_nights + week_nights):
        if canceled == 1:
            if rng.random() < 0.96:
                res_status.append("Canceled")
                offset = int(rng.integers(1, 45))
                res_status_date.append((dt - timedelta(days=offset)).isoformat())
            else:
                res_status.append("No-Show")
                res_status_date.append(dt.isoformat())
        else:
            res_status.append("Check-Out")
            res_status_date.append((dt + timedelta(days=int(nights))).isoformat())

    df = pd.DataFrame({
        "hotel": hotels,
        "is_canceled": is_canceled,
        "lead_time": lead_time,
        "arrival_date_year": years,
        "arrival_date_month": month_names,
        "arrival_date_week_number": week_numbers,
        "arrival_date_day_of_month": days_of_month,
        "stays_in_weekend_nights": weekend_nights,
        "stays_in_week_nights": week_nights,
        "adults": adults,
        "children": children,
        "babies": babies,
        "meal": meal,
        "country": country,
        "market_segment": segments,
        "distribution_channel": channels,
        "is_repeated_guest": is_repeated,
        "previous_cancellations": prev_cancel,
        "previous_bookings_not_canceled": prev_not_cancel,
        "reserved_room_type": reserved_room,
        "assigned_room_type": assigned_room,
        "booking_changes": booking_changes,
        "deposit_type": deposit_type,
        "agent": agent,
        "company": company,
        "days_in_waiting_list": waiting_days,
        "customer_type": customer_type,
        "adr": adr,
        "required_car_parking_spaces": parking,
        "total_of_special_requests": special_req,
        "reservation_status": res_status,
        "reservation_status_date": res_status_date,
    })

    # Inject Key Test Cases (controlled DQ anomalies)
    # 1. Missing country (120 rows: mix of NaN and 'NULL')
    miss_idx = rng.choice(df.index, size=120, replace=False)
    df.loc[miss_idx[:80], "country"] = np.nan
    df.loc[miss_idx[80:], "country"] = "NULL"

    # 2. Zero-night stays (45 rows: both weekend and week nights = 0)
    zn_idx = rng.choice(df.index, size=45, replace=False)
    df.loc[zn_idx, "stays_in_weekend_nights"] = 0
    df.loc[zn_idx, "stays_in_week_nights"] = 0

    # 3. Zero-guest rows (15 rows: adults=0, children=0, babies=0)
    zg_idx = rng.choice(df.index.difference(zn_idx), size=15, replace=False)
    df.loc[zg_idx, ["adults", "children", "babies"]] = 0

    # 4. Negative / extreme ADR anomalies (8 rows)
    adr_idx = rng.choice(df.index.difference(zn_idx).difference(zg_idx), size=8, replace=False)
    df.loc[adr_idx[:5], "adr"] = -12.50
    df.loc[adr_idx[5:], "adr"] = 5400.00

    # 5. Exact duplicate bookings (150 duplicated rows appended)
    dup_sample = df.sample(n=150, random_state=seed)
    df = pd.concat([df, dup_sample], ignore_index=True)

    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic hotel booking dataset.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/raw/hotel_bookings.csv"),
        help="Destination CSV path",
    )
    parser.add_argument("--rows", type=int, default=18000, help="Base row count before duplicates")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    df = generate_hotel_bookings(n_rows=args.rows, seed=args.seed)
    df.to_csv(args.output, index=False)
    print(f"Generated {len(df):,} rows (including injected test anomalies) -> {args.output}")


if __name__ == "__main__":
    main()
