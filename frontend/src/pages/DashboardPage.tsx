import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, AlertTriangle, CheckCircle2, Download, Printer, Scale, TrendingDown, Users } from "lucide-react";
import { apiFetch, downloadAuthorizedFile } from "../api/client";
import { SyntheticBanner } from "../components/SyntheticBanner";

interface OverviewData {
  period_days: number;
  total_meals_logged: number;
  total_diners_served: number;
  total_unserved_kg: number;
  total_plate_waste_kg: number;
  total_waste_kg: number;
  unserved_per_diner_g: number;
  plate_waste_per_diner_g: number;
  shortage_rate_pct: number;
  has_synthetic_data: boolean;
  active_model: {
    model_name: string;
    mae: number;
    mape: number;
    shortage_rate: number;
    baseline_mae: number | null;
    mae_improvement_vs_baseline_pct: number | null;
  } | null;
}

export function DashboardPage() {
  const [days, setDays] = useState(30);

  const overview = useQuery({
    queryKey: ["overview", days],
    queryFn: () => apiFetch<OverviewData>(`/api/analytics/overview?days=${days}`),
  });
  const wasteTrends = useQuery({
    queryKey: ["waste-trends", days],
    queryFn: () =>
      apiFetch<{
        daily: Array<{ date: string; unserved_kg: number; plate_waste_kg: number; waste_per_diner_g: number }>;
        by_meal_type: Array<{ meal_type: string; avg_unserved_kg: number; avg_plate_waste_kg: number; waste_per_diner_g: number }>;
        by_day_of_week: Array<{ day: string; avg_unserved_kg: number; avg_plate_waste_kg: number; waste_per_diner_g: number }>;
      }>(`/api/analytics/waste-trends?days=${days}`),
  });
  const topDishes = useQuery({
    queryKey: ["top-dishes", days],
    queryFn: () =>
      apiFetch<Array<{ dish_name: string; total_waste_kg: number; is_estimated_allocation: boolean }>>(
        `/api/analytics/top-wasted-dishes?days=${days}&limit=8`
      ),
  });
  const accuracy = useQuery({
    queryKey: ["accuracy", days],
    queryFn: () =>
      apiFetch<
        Array<{
          label: string;
          actual: number | null;
          predicted: number | null;
          baseline_last_week: number | null;
        }>
      >(`/api/analytics/forecast-accuracy?days=${Math.min(days, 28)}`),
  });
  const alertsQuery = useQuery({
    queryKey: ["alerts", days],
    queryFn: () =>
      apiFetch<{
        alerts: Array<{
          type: string;
          severity: "critical" | "warning" | "info";
          service_date: string;
          meal_type: string;
          message: string;
        }>;
        summary: { high_waste: number; high_error: number; shortage: number };
        total_alerts: number;
      }>(`/api/analytics/alerts?days=${days}`),
  });
  const [exportErr, setExportErr] = useState<string | null>(null);

  async function handleExportCsv() {
    setExportErr(null);
    try {
      await downloadAuthorizedFile(`/api/analytics/export/csv?days=${days}`, `messpulse_report_${days}d.csv`);
    } catch (e) {
      setExportErr(e instanceof Error ? e.message : "CSV export failed");
    }
  }

  const ov = overview.data;
  const active = ov?.active_model;

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Mess Analytics Dashboard</h1>
          <p className="text-sm text-slate-500">
            Forecast accuracy, leftover tracking, and waste trends — VIT Chennai
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-slate-200 bg-white p-1 text-xs font-medium">
            {[14, 30, 60, 90].map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={`rounded-md px-3 py-1.5 transition ${
                  days === d ? "bg-brand-700 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {d}d
              </button>
            ))}
          </div>
          <button
            onClick={handleExportCsv}
            className="no-print inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            onClick={() => window.print()}
            className="no-print inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Printer className="h-3.5 w-3.5" />
            PDF / Print
          </button>
        </div>
      </div>

      {exportErr && (
        <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {exportErr}
        </div>
      )}

      <SyntheticBanner show={ov?.has_synthetic_data} />

      {/* KPI Cards */}
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Forecast MAE vs Baseline</span>
            <TrendingDown className="h-4 w-4 text-brand-600" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
            {active ? `${active.mae} diners` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {active?.mae_improvement_vs_baseline_pct != null ? (
              <span className={active.mae_improvement_vs_baseline_pct >= 15 ? "font-semibold text-emerald-700" : "text-amber-700"}>
                {active.mae_improvement_vs_baseline_pct > 0 ? "-" : "+"}
                {Math.abs(active.mae_improvement_vs_baseline_pct)}% vs last-week baseline ({active.baseline_mae})
              </span>
            ) : (
              "Target: ≥15% lower than baseline"
            )}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Model MAPE</span>
            <CheckCircle2 className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
            {active ? `${active.mape}%` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Target: ≤10% · Active: {active?.model_name ?? "none"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Waste per Diner</span>
            <Scale className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
            {ov ? `${Math.round(ov.unserved_per_diner_g + ov.plate_waste_per_diner_g)} g` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500 tabular-nums">
            Unserved {ov?.unserved_per_diner_g ?? 0}g · Plate {ov?.plate_waste_per_diner_g ?? 0}g
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Logged Shortage Rate</span>
            {ov && ov.shortage_rate_pct < 5 ? (
              <Users className="h-4 w-4 text-emerald-600" />
            ) : (
              <AlertCircle className="h-4 w-4 text-rose-600" />
            )}
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
            {ov ? `${ov.shortage_rate_pct}%` : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Target: &lt;5% · {ov?.total_meals_logged ?? 0} meals logged
          </p>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Actual vs Predicted vs Baseline */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2">
          <h2 className="mb-1 text-base font-semibold text-slate-900">
            Actual vs Predicted Headcount &amp; Last-Week Baseline
          </h2>
          <p className="mb-4 text-xs text-slate-500">
            Recent actuals plus upcoming 7-day forecasted demand
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={accuracy.data ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="actual" stroke="#0f766e" strokeWidth={2} dot={false} name="Actual" />
                <Line type="monotone" dataKey="predicted" stroke="#2563eb" strokeWidth={2} strokeDasharray="5 4" dot={false} name="Model Forecast" />
                <Line type="monotone" dataKey="baseline_last_week" stroke="#94a3b8" strokeWidth={1.5} dot={false} name="Last-Week Baseline" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Daily Unserved vs Plate Waste */}
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-1 text-base font-semibold text-slate-900">Daily Waste Breakdown (kg)</h2>
          <p className="mb-4 text-xs text-slate-500">Unserved leftovers kept separate from plate waste</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={wasteTrends.data?.daily ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="unserved_kg" stackId="w" fill="#f59e0b" name="Unserved (kg)" />
                <Bar dataKey="plate_waste_kg" stackId="w" fill="#f43f5e" name="Plate Waste (kg)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Top Wasted Dishes */}
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-1 text-base font-semibold text-slate-900">Highest-Waste Dishes (kg)</h2>
          <p className="mb-4 text-xs text-slate-500">
            {topDishes.data?.[0]?.is_estimated_allocation
              ? "Estimated from meal-level waste until per-dish weighings are logged"
              : "From per-dish leftover weighings"}
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topDishes.data ?? []} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="dish_name" width={115} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="total_waste_kg" fill="#0d9488" name="Waste (kg)" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* By Meal Type */}
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Average Waste by Meal (kg)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={wasteTrends.data?.by_meal_type ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="meal_type" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="avg_unserved_kg" fill="#f59e0b" name="Avg Unserved (kg)" />
                <Bar dataKey="avg_plate_waste_kg" fill="#f43f5e" name="Avg Plate Waste (kg)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* By Day of Week */}
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Waste per Diner by Weekday (g)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={wasteTrends.data?.by_day_of_week ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="waste_per_diner_g" fill="#6366f1" name="Waste / Diner (g)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* FR10 Anomaly Alerts */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              <h2 className="text-base font-semibold text-slate-900">Anomaly Alerts (FR10)</h2>
            </div>
            {alertsQuery.data && (
              <div className="flex gap-2 text-xs">
                <span className="rounded-full bg-rose-50 px-2.5 py-0.5 font-medium text-rose-700">
                  Shortages: {alertsQuery.data.summary.shortage}
                </span>
                <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-medium text-amber-800">
                  High waste: {alertsQuery.data.summary.high_waste}
                </span>
                <span className="rounded-full bg-blue-50 px-2.5 py-0.5 font-medium text-blue-700">
                  High error: {alertsQuery.data.summary.high_error}
                </span>
              </div>
            )}
          </div>
          {alertsQuery.data && alertsQuery.data.alerts.length > 0 ? (
            <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
              {alertsQuery.data.alerts.slice(0, 10).map((al, idx) => (
                <div
                  key={`${al.service_date}-${al.meal_type}-${al.type}-${idx}`}
                  className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
                    al.severity === "critical"
                      ? "border-rose-200 bg-rose-50 text-rose-800"
                      : al.severity === "warning"
                      ? "border-amber-200 bg-amber-50 text-amber-900"
                      : "border-blue-200 bg-blue-50 text-blue-800"
                  }`}
                >
                  <span className="font-semibold capitalize">
                    {al.service_date} · {al.meal_type}
                  </span>
                  <span className="flex-1">{al.message}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">No waste, forecast-error, or shortage anomalies detected in this period.</p>
          )}
        </div>
      </div>
    </div>
  );
}
