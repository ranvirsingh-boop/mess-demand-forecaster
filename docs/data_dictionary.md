# Data Dictionary — `mess_synthetic_4months.csv`

> **Important disclosure:** This dataset is **100% synthetic** (`is_synthetic = True`) and generated deterministically by `ml/generate_synthetic_data.py` (`seed=42`). It models a 500-resident college hostel mess at **VIT Chennai** over 120 days (480 meal records) to build and test the forecasting software and dashboard. It **must not** be used to claim real-world food waste reductions.

| Column | Type | Unit / Values | Description | Source (Real World) |
|---|---|---|---|---|
| `service_date` | date (ISO) | `YYYY-MM-DD` | Calendar date the meal was served | Mess register |
| `meal_type` | enum string | `breakfast`, `lunch`, `snacks`, `dinner` | Meal slot within the day | Mess schedule |
| `day_of_week` | integer | `0` (Mon) – `6` (Sun) | Day index for weekly seasonality | Derived from date |
| `is_weekend` | binary int | `0` / `1` | `1` for Saturday or Sunday | Derived from date |
| `dish_names` | string | `;`-delimited list | Dishes served in that meal | Mess weekly menu |
| `dish_count` | integer | count | Number of dishes served in the meal | Derived from menu |
| `has_popular_dish` | binary int | `0` / `1` | `1` if menu includes a high-demand dish (e.g., Paneer, Biryani, Masala Dosa) | Dish catalog flag |
| `has_special_dish` | binary int | `0` / `1` | `1` if menu includes a special/treat dish (e.g., Gulab Jamun, Ice Cream, Special Biryani) | Dish catalog flag |
| `is_holiday` | binary int | `0` / `1` | `1` on academic holidays or long-weekend breaks | Academic calendar |
| `is_exam` | binary int | `0` / `1` | `1` during CAT-1, CAT-2, or FAT exam periods | Academic calendar |
| `is_festival` | binary int | `0` / `1` | `1` on campus festival days | Academic calendar |
| `is_campus_event` | binary int | `0` / `1` | `1` during major campus events (e.g., TechnoVIT, Sports Day) | Academic calendar |
| `is_day_before_holiday` | binary int | `0` / `1` | `1` on the day immediately preceding a holiday | Derived from calendar |
| `is_day_after_holiday` | binary int | `0` / `1` | `1` on the day immediately following a holiday | Derived from calendar |
| `temp_max_c` | float | °C | Daily maximum ambient temperature at VIT Chennai | Open-Meteo API |
| `temp_min_c` | float | °C | Daily minimum ambient temperature at VIT Chennai | Open-Meteo API |
| `temp_mean_c` | float | °C | Daily mean ambient temperature at VIT Chennai | Open-Meteo API |
| `rainfall_mm` | float | mm | Daily total precipitation at VIT Chennai | Open-Meteo API |
| `opt_out_count` | integer | students | Aggregate count of students who marked the meal as skipped before cut-off (contains realistic noise from students who opt out then still eat) | Application (aggregated) |
| `actual_headcount` | integer | diners | **Target variable:** actual number of diners served | Mess entry register / card swipe |
| `total_prepared_kg` | float | kg | Total food weight prepared (simulated old fixed-quantity kitchen method) | Kitchen log |
| `unserved_leftover_kg` | float | kg | Weight of edible unserved food remaining after meal service | Daily weighing (separate from plate waste) |
| `plate_waste_kg` | float | kg | Weight of food discarded from diner plates | Daily weighing (separate from unserved) |
| `ran_short` | binary int | `0` / `1` | `1` if the kitchen ran short of food during service | Kitchen log |
| `is_unusual_day` | binary int | `0` / `1` | `1` for flagged anomaly days (e.g., cyclone warning, maintenance) | Mess manager flag |
| `unusual_reason` | string | free text | Reason explaining an unusual day flag | Mess manager note |
| `avg_rating` | float | `1.0` – `5.0` | Anonymized mean student meal rating | Application (aggregated) |
| `is_synthetic` | boolean | `True` / `False` | Explicit flag distinguishing generated test data from real records | System metadata |

## CSV Import Template (`FR4`)

When uploading historical records via **Import CSV** (`POST /api/import/csv`), use the following columns:

- **Required:** `service_date`, `meal_type`, `actual_headcount`, `total_prepared_kg`, `unserved_leftover_kg`, `plate_waste_kg`
- **Optional:** `ran_short`, `is_unusual_day`, `notes`, `temp_mean_c`, `rainfall_mm`, `dish_names`, `opt_out_count`

See `ml/data/mess_import_sample_14days.csv` for a ready-to-upload example.
