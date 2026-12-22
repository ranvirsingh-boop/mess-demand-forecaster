"""Deterministic generator for a clearly labeled 4-month synthetic college mess dataset.

Tailored to a ~500-resident hostel mess at VIT Chennai (tropical climate with Oct-Dec monsoon).
ALL generated rows carry is_synthetic=True and MUST NOT be used to claim real waste reduction.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

MESS_CAPACITY = 500
MEAL_TYPES = ["breakfast", "lunch", "snacks", "dinner"]

WEEKLY_MENUS: dict[int, dict[str, dict]] = {
    0: {  # Monday
        "breakfast": {"dishes": ["Idli", "Sambar", "Coconut Chutney", "Filter Coffee"], "popular": False, "special": False},
        "lunch": {"dishes": ["Steamed Rice", "Dal Tadka", "Aloo Gobi", "Chapati", "Curd"], "popular": False, "special": False},
        "snacks": {"dishes": ["Veg Puff", "Masala Tea"], "popular": False, "special": False},
        "dinner": {"dishes": ["Chapati", "Steamed Rice", "Rajma Masala", "Cabbage Poriyal"], "popular": True, "special": False},
    },
    1: {  # Tuesday
        "breakfast": {"dishes": ["Pongal", "Medu Vada", "Sambar", "Filter Coffee"], "popular": True, "special": False},
        "lunch": {"dishes": ["Steamed Rice", "Sambar", "Bhindi Fry", "Chapati", "Curd"], "popular": False, "special": False},
        "snacks": {"dishes": ["Samosa", "Masala Tea"], "popular": True, "special": False},
        "dinner": {"dishes": ["Chapati", "Jeera Rice", "Chana Masala", "Mixed Veg Sabzi"], "popular": False, "special": False},
    },
    2: {  # Wednesday
        "breakfast": {"dishes": ["Poha", "Boiled Egg", "Banana", "Milk"], "popular": False, "special": False},
        "lunch": {"dishes": ["Steamed Rice", "Dal Fry", "Paneer Butter Masala", "Chapati", "Curd"], "popular": True, "special": True},
        "snacks": {"dishes": ["Bread Pakoda", "Masala Tea"], "popular": False, "special": False},
        "dinner": {"dishes": ["Veg Pulao", "Chapati", "Kadai Veg", "Raita"], "popular": False, "special": False},
    },
    3: {  # Thursday
        "breakfast": {"dishes": ["Masala Dosa", "Sambar", "Tomato Chutney", "Filter Coffee"], "popular": True, "special": False},
        "lunch": {"dishes": ["Steamed Rice", "Rasam", "Aloo Matar", "Chapati", "Buttermilk"], "popular": False, "special": False},
        "snacks": {"dishes": ["Onion Pakoda", "Masala Tea"], "popular": True, "special": False},
        "dinner": {"dishes": ["Chapati", "Steamed Rice", "Dal Makhani", "Lauki Sabzi", "Gulab Jamun"], "popular": True, "special": True},
    },
    4: {  # Friday
        "breakfast": {"dishes": ["Upma", "Kesari", "Coconut Chutney", "Filter Coffee"], "popular": False, "special": False},
        "lunch": {"dishes": ["Veg Biryani", "Raita", "Mirchi Salan", "Papad"], "popular": True, "special": True},
        "snacks": {"dishes": ["Masala Maggi", "Lemon Tea"], "popular": True, "special": False},
        "dinner": {"dishes": ["Chapati", "Steamed Rice", "Mixed Dal", "Baingan Bharta"], "popular": False, "special": False},
    },
    5: {  # Saturday
        "breakfast": {"dishes": ["Aloo Paratha", "Curd", "Pickle", "Masala Tea"], "popular": True, "special": False},
        "lunch": {"dishes": ["Steamed Rice", "Dal Tadka", "Gobi Manchurian", "Chapati", "Curd"], "popular": False, "special": False},
        "snacks": {"dishes": ["Grilled Sandwich", "Cold Coffee"], "popular": True, "special": False},
        "dinner": {"dishes": ["Chapati", "Fried Rice", "Veg Manchurian", "Ice Cream"], "popular": True, "special": True},
    },
    6: {  # Sunday
        "breakfast": {"dishes": ["Poori", "Aloo Bhaji", "Halwa", "Filter Coffee"], "popular": True, "special": True},
        "lunch": {"dishes": ["Special Biryani", "Paneer Tikka Masala", "Raita", "Payasam"], "popular": True, "special": True},
        "snacks": {"dishes": ["Biscuits", "Masala Tea"], "popular": False, "special": False},
        "dinner": {"dishes": ["Chapati", "Steamed Rice", "Sambar", "Poriyal"], "popular": False, "special": False},
    },
}

BASE_ATTENDANCE = {
    "breakfast": 310,
    "lunch": 405,
    "snacks": 285,
    "dinner": 378,
}

# Average total raw/cooked weight equivalent per served diner (kg) for synthetic total_prepared_kg
AVG_KG_PER_DINER = {
    "breakfast": 0.36,
    "lunch": 0.56,
    "snacks": 0.20,
    "dinner": 0.52,
}

DAY_OFFSETS = {
    0: 10,   # Mon
    1: 6,    # Tue
    2: 4,    # Wed
    3: 0,    # Thu
    4: -18,  # Fri (students start leaving)
    5: -62,  # Sat
    6: -48,  # Sun
}

# Traditional kitchen fixed-guess baseline (over-cooks most meals to avoid complaints, still runs short ~6-9% on spikes)
NAIVE_FIXED_HEADCOUNT = {
    "breakfast": 368,
    "lunch": 458,
    "snacks": 342,
    "dinner": 438,
}


def build_calendar(start_date: date, end_date: date) -> dict[date, list[tuple[str, str]]]:
    """Generate realistic academic calendar events relative to end_date (120-day window)."""
    events: dict[date, list[tuple[str, str]]] = {}

    def add_range(offset_start: int, length: int, event_type: str, name: str) -> None:
        for i in range(length):
            d = start_date + timedelta(days=offset_start + i)
            if d <= end_date:
                events.setdefault(d, []).append((event_type, name))

    # Approximate VIT-style odd semester timeline (Aug-Dec 2026)
    add_range(6, 1, "holiday", "Independence Day Break")
    add_range(24, 5, "exam", "CAT-1 Examinations")
    add_range(40, 2, "campus_event", "TechnoVIT Campus Fest")
    add_range(58, 5, "exam", "CAT-2 Examinations")
    add_range(76, 4, "holiday", "Diwali Long Weekend")
    add_range(88, 1, "campus_event", "Hostel Sports Day")
    add_range(101, 10, "exam", "FAT Final Examinations")
    add_range(115, 2, "holiday", "Post-Exam Break")
    return events


def generate_dataset(end_date: date | None = None, num_days: int = 120, seed: int = 42) -> tuple[pd.DataFrame, dict[date, list[tuple[str, str]]]]:
    rng = np.random.default_rng(seed)
    if end_date is None:
        end_date = date(2026, 12, 21)
    start_date = end_date - timedelta(days=num_days - 1)
    calendar = build_calendar(start_date, end_date)

    # Unusual days (explicit anomalies for realistic data cleaning & flags)
    unusual_days: dict[date, tuple[str, int]] = {
        start_date + timedelta(days=49): ("Heavy cyclone rainfall warning", -58),
        start_date + timedelta(days=88): ("Inter-hostel sports day visitors", 48),
        start_date + timedelta(days=112): ("Kitchen boiler maintenance - limited menu", -42),
    }

    rows: list[dict] = []
    # Keep track of a realistic seasonal Chennai weather series (Aug hot -> Nov/Dec NE monsoon)
    prev_rain = 0.0
    for day_idx in range(num_days):
        d = start_date + timedelta(days=day_idx)
        dow = d.weekday()
        day_events = calendar.get(d, [])
        event_types = {e[0] for e in day_events}
        is_holiday = int("holiday" in event_types)
        is_exam = int("exam" in event_types)
        is_campus_event = int("campus_event" in event_types)
        is_festival = int("festival" in event_types)

        next_events = {e[0] for e in calendar.get(d + timedelta(days=1), [])}
        prev_events = {e[0] for e in calendar.get(d - timedelta(days=1), [])}
        is_day_before_holiday = int("holiday" in next_events and not is_holiday)
        is_day_after_holiday = int("holiday" in prev_events and not is_holiday)

        # Chennai climate: Aug/Sep warm (~31-33C), Oct-Dec cooler (~25-29C) with monsoon spells
        month = d.month
        seasonal_mean = {8: 31.8, 9: 30.8, 10: 29.0, 11: 26.8, 12: 25.5}.get(month, 29.0)
        rain_prob = {8: 0.14, 9: 0.22, 10: 0.36, 11: 0.44, 12: 0.28}.get(month, 0.20)
        if prev_rain > 5:
            rain_prob = min(0.70, rain_prob + 0.25)

        if rng.random() < rain_prob:
            rainfall_mm = float(np.round(rng.gamma(shape=1.8, scale=7.5), 1))
        else:
            rainfall_mm = 0.0

        if d in unusual_days and "cyclone" in unusual_days[d][0].lower():
            rainfall_mm = 72.4

        temp_mean_c = float(np.round(seasonal_mean + rng.normal(0, 1.3) - (1.8 if rainfall_mm > 10 else 0.0), 1))
        temp_max_c = float(np.round(temp_mean_c + rng.uniform(2.5, 4.5), 1))
        temp_min_c = float(np.round(temp_mean_c - rng.uniform(2.8, 4.4), 1))
        prev_rain = rainfall_mm

        # Persistent hostel occupancy wave (fewer people during breaks / post-holidays)
        occupancy_factor = 1.0
        if is_holiday:
            occupancy_factor = 0.60
        elif is_day_before_holiday:
            occupancy_factor = 0.85
        elif is_day_after_holiday:
            occupancy_factor = 0.90
        elif is_exam:
            occupancy_factor = 1.08

        is_unusual_day = int(d in unusual_days)
        unusual_reason = unusual_days[d][0] if d in unusual_days else ""
        unusual_delta = unusual_days[d][1] if d in unusual_days else 0

        for meal_type in MEAL_TYPES:
            menu_info = WEEKLY_MENUS[dow][meal_type]
            base = BASE_ATTENDANCE[meal_type]
            day_adj = DAY_OFFSETS[dow] * (0.55 if meal_type == "breakfast" else 1.0)
            if dow in (5, 6) and is_exam:
                day_adj *= 0.25  # Students stay back on exam weekends

            pop_bonus = (28 if menu_info["popular"] else 0) + (18 if menu_info["special"] else 0)
            if meal_type == "snacks" and menu_info["popular"]:
                pop_bonus += 12

            event_bonus = 0
            if is_campus_event:
                event_bonus = 28 if meal_type in ("lunch", "snacks", "dinner") else 10

            weather_adj = 0
            if rainfall_mm >= 5.0:
                if meal_type == "snacks":
                    weather_adj = 26  # Hot tea & pakoda effect
                elif meal_type == "dinner":
                    weather_adj = 18  # Fewer students go outside in rain
                elif meal_type == "breakfast":
                    weather_adj = -14
            if temp_mean_c >= 33.0 and meal_type == "snacks":
                weather_adj -= 10

            expected = (
                base * occupancy_factor
                + day_adj
                + pop_bonus
                + event_bonus
                + weather_adj
                + unusual_delta * (0.7 if meal_type == "snacks" else 1.0)
            )
            noise = rng.normal(0, 11.5)
            actual_headcount = int(np.clip(round(expected + noise), 70, MESS_CAPACITY))

            # Opt-out counts: correlated with absentees (not exact: ~12-18% opt out then still eat)
            absentees = MESS_CAPACITY - actual_headcount
            if meal_type == "snacks":
                raw_opt_out_rate = 0.28 + rng.uniform(-0.04, 0.05)
            else:
                raw_opt_out_rate = 0.42 + rng.uniform(-0.05, 0.07)
            no_show_then_ate = int(rng.integers(3, 16))
            opt_out_count = int(np.clip(round(absentees * raw_opt_out_rate) + no_show_then_ate, 0, int(MESS_CAPACITY * 0.72)))

            # Simulate kitchen's current naive method (fixed guess + minor weekend adjustment)
            naive_hc = NAIVE_FIXED_HEADCOUNT[meal_type]
            if dow in (5, 6):
                naive_hc -= 38
            if is_holiday:
                naive_hc = int(naive_hc * 0.72)
            naive_hc += int(rng.normal(0, 8))
            kg_per_diner = AVG_KG_PER_DINER[meal_type]
            total_prepared_kg = round(max(20.0, naive_hc * kg_per_diner), 2)

            demand_kg = actual_headcount * kg_per_diner * rng.uniform(0.96, 1.04)
            diff_kg = total_prepared_kg - demand_kg
            ran_short = bool(diff_kg < -1.5)
            if ran_short:
                unserved_leftover_kg = round(float(rng.uniform(0.0, 1.2)), 2)
            else:
                unserved_leftover_kg = round(max(0.5, diff_kg), 2)

            # Plate waste scales with diners & slightly drops on popular dishes
            plate_factor = 0.036 if menu_info["popular"] else 0.051
            plate_waste_kg = round(max(0.8, actual_headcount * plate_factor * rng.uniform(0.82, 1.18)), 2)

            # Ratings correlate gently with menu popularity & no shortage
            base_rating = 3.9 if menu_info["popular"] else 3.35
            if ran_short:
                base_rating -= 0.7
            avg_rating = round(float(np.clip(base_rating + rng.normal(0, 0.25), 1.8, 4.9)), 2)

            rows.append(
                {
                    "service_date": d.isoformat(),
                    "meal_type": meal_type,
                    "day_of_week": dow,
                    "is_weekend": int(dow >= 5),
                    "dish_names": "; ".join(menu_info["dishes"]),
                    "dish_count": len(menu_info["dishes"]),
                    "has_popular_dish": int(menu_info["popular"]),
                    "has_special_dish": int(menu_info["special"]),
                    "is_holiday": is_holiday,
                    "is_exam": is_exam,
                    "is_festival": is_festival,
                    "is_campus_event": is_campus_event,
                    "is_day_before_holiday": is_day_before_holiday,
                    "is_day_after_holiday": is_day_after_holiday,
                    "temp_max_c": temp_max_c,
                    "temp_min_c": temp_min_c,
                    "temp_mean_c": temp_mean_c,
                    "rainfall_mm": rainfall_mm,
                    "opt_out_count": opt_out_count,
                    "actual_headcount": actual_headcount,
                    "total_prepared_kg": total_prepared_kg,
                    "unserved_leftover_kg": unserved_leftover_kg,
                    "plate_waste_kg": plate_waste_kg,
                    "ran_short": int(ran_short),
                    "is_unusual_day": is_unusual_day,
                    "unusual_reason": unusual_reason,
                    "avg_rating": avg_rating,
                    "is_synthetic": True,
                }
            )

    return pd.DataFrame(rows), calendar


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic VIT Chennai college mess dataset")
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--end-date", type=str, default="2026-12-21")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out_dir = Path(__file__).resolve().parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    df, _ = generate_dataset(end_date=date.fromisoformat(args.end_date), num_days=args.days, seed=args.seed)
    main_path = out_dir / "mess_synthetic_4months.csv"
    df.to_csv(main_path, index=False)

    # Save a compact 14-day CSV matching the FR4 import contract
    import_cols = [
        "service_date",
        "meal_type",
        "actual_headcount",
        "total_prepared_kg",
        "unserved_leftover_kg",
        "plate_waste_kg",
        "ran_short",
        "is_unusual_day",
        "unusual_reason",
        "temp_mean_c",
        "rainfall_mm",
        "dish_names",
    ]
    sample_import = df.tail(56)[import_cols].rename(columns={"unusual_reason": "notes"})
    sample_path = out_dir / "mess_import_sample_14days.csv"
    sample_import.to_csv(sample_path, index=False)

    print(f"Generated {len(df)} rows -> {main_path}")
    print(f"Generated {len(sample_import)} sample import rows -> {sample_path}")
    print(
        f"Summary: mean headcount={df['actual_headcount'].mean():.1f}, "
        f"shortage rate={df['ran_short'].mean()*100:.1f}%, "
        f"mean unserved={df['unserved_leftover_kg'].mean():.2f} kg, "
        f"mean plate waste={df['plate_waste_kg'].mean():.2f} kg"
    )


if __name__ == "__main__":
    main()
