const API_BASE = import.meta.env.VITE_API_URL ?? "";
const TOKEN_KEY = "messpulse_token";

export function localTodayISO(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toLocaleDateString("en-CA"); // YYYY-MM-DD in local browser timezone (e.g. IST)
}

export async function downloadAuthorizedFile(path: string, filename: string): Promise<void> {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (!resp.ok) {
    throw new ApiError(resp.status, `Download failed (${resp.status})`);
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 204) return undefined as T;

  const text = await resp.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!resp.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed (${resp.status})`;
    throw new ApiError(resp.status, detail);
  }
  return data as T;
}

export type Role = "admin" | "manager" | "kitchen" | "student";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Dish {
  id: number;
  name: string;
  category: string;
  unit: "kg" | "L" | "pcs";
  is_raw_basis: boolean;
  default_portion_per_person: number;
  default_uptake_share: number;
  is_popular_flag: boolean;
  is_special_flag: boolean;
  is_active: boolean;
}

export interface ForecastItem {
  id: number;
  meal_instance_id: number;
  service_date: string;
  meal_type: string;
  prediction_source: string;
  model_name: string | null;
  predicted_headcount: number;
  range_low: number;
  range_high: number;
  safety_buffer_headcount: number;
  planned_headcount: number;
  effective_planned_headcount: number;
  opt_out_count_snapshot: number;
  weather_temp_mean_c: number | null;
  weather_rainfall_mm: number | null;
  calendar_tags: string[];
  override: {
    id: number;
    original_planned_headcount: number;
    override_headcount: number;
    reason: string;
    manager_name: string | null;
    created_at: string;
  } | null;
  actual_headcount: number | null;
}

export interface CookingSheet {
  meal_instance_id: number;
  service_date: string;
  meal_type: string;
  prediction_source: string;
  predicted_headcount: number;
  range_low: number;
  range_high: number;
  planned_headcount: number;
  effective_planned_headcount: number;
  override_reason: string | null;
  opt_out_count: number;
  items: {
    dish_id: number;
    dish_name: string;
    category: string;
    unit: string;
    is_raw_basis: boolean;
    portion_per_person: number;
    uptake_share: number;
    recommended_quantity: number;
  }[];
}

export interface MealInstance {
  id: number;
  service_date: string;
  meal_type: string;
  scheduled_start_at: string;
  opt_out_cutoff_at: string;
  status: string;
  is_unusual_day: boolean;
  unusual_reason: string | null;
  is_synthetic: boolean;
  dishes: {
    id: number;
    dish_id: number;
    dish_name: string;
    category: string;
    unit: string;
    is_raw_basis: boolean;
    portion_per_person: number;
    uptake_share: number;
  }[];
  opt_out_count: number;
  avg_rating: number | null;
  actual: {
    id: number;
    actual_headcount: number;
    total_prepared_kg: number;
    unserved_leftover_kg: number;
    plate_waste_kg: number;
    ran_short: boolean;
    notes: string | null;
  } | null;
}

export interface StudentMeal {
  id: number;
  service_date: string;
  meal_type: string;
  scheduled_start_at: string;
  opt_out_cutoff_at: string;
  can_opt_out: boolean;
  is_skipped: boolean;
  dishes: string[];
  status: string;
  can_rate: boolean;
  my_rating: number | null;
  my_comment: string | null;
  avg_rating: number | null;
}
