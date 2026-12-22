import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ClipboardList, CloudRain, Edit3, RefreshCw, Sun, UserMinus } from "lucide-react";
import { apiFetch, ForecastItem } from "../api/client";

export function ForecastsPage() {
  const qc = useQueryClient();
  const [overrideTarget, setOverrideTarget] = useState<ForecastItem | null>(null);
  const [overrideVal, setOverrideVal] = useState("");
  const [overrideReason, setOverrideReason] = useState("");

  const { data: forecasts, isLoading } = useQuery({
    queryKey: ["forecasts-upcoming"],
    queryFn: () => apiFetch<ForecastItem[]>("/api/forecasts"),
  });

  const regen = useMutation({
    mutationFn: () => apiFetch("/api/forecasts/generate?days=7", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["forecasts-upcoming"] }),
  });

  const submitOverride = useMutation({
    mutationFn: ({ mealId, headcount, reason }: { mealId: number; headcount: number; reason: string }) =>
      apiFetch(`/api/forecasts/${mealId}/override`, {
        method: "POST",
        body: JSON.stringify({ override_headcount: headcount, reason }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["forecasts-upcoming"] });
      setOverrideTarget(null);
      setOverrideReason("");
    },
  });

  const grouped = (forecasts ?? []).reduce<Record<string, ForecastItem[]>>((acc, item) => {
    (acc[item.service_date] ||= []).push(item);
    return acc;
  }, {});

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Upcoming Meal Forecasts</h1>
          <p className="text-sm text-slate-500">
            Predicted attendance, likely range (p10–p90), safety buffer, and manager overrides
          </p>
        </div>
        <button
          onClick={() => regen.mutate()}
          disabled={regen.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-800 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${regen.isPending ? "animate-spin" : ""}`} />
          Refresh 7-day forecast
        </button>
      </div>

      {isLoading && <p className="text-sm text-slate-500">Loading forecasts...</p>}

      <div className="space-y-6">
        {Object.entries(grouped).map(([dateStr, items]) => {
          const w = items[0];
          const rainy = (w.weather_rainfall_mm ?? 0) >= 2;
          return (
            <section key={dateStr}>
              <div className="mb-3 flex flex-wrap items-center gap-3">
                <h2 className="text-base font-bold text-slate-900">
                  {new Date(dateStr + "T00:00:00").toLocaleDateString("en-IN", {
                    weekday: "long",
                    day: "numeric",
                    month: "short",
                  })}
                </h2>
                {w.weather_temp_mean_c != null && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700">
                    {rainy ? <CloudRain className="h-3.5 w-3.5 text-blue-600" /> : <Sun className="h-3.5 w-3.5 text-amber-500" />}
                    {w.weather_temp_mean_c}°C · {w.weather_rainfall_mm ?? 0} mm
                  </span>
                )}
                {w.calendar_tags.map((tag) => (
                  <span key={tag} className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                    {tag}
                  </span>
                ))}
              </div>

              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {items.map((f) => (
                  <div
                    key={f.id}
                    className={`rounded-xl border bg-white p-4 shadow-sm ${
                      f.override ? "border-amber-300" : "border-slate-200"
                    }`}
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-sm font-semibold capitalize text-slate-900">{f.meal_type}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          f.prediction_source === "model"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        {f.prediction_source === "model" ? f.model_name : "fallback avg"}
                      </span>
                    </div>

                    <div className="mb-3">
                      <p className="text-2xl font-bold tabular-nums text-slate-900">
                        {Math.round(f.predicted_headcount)}
                        <span className="ml-1 text-xs font-normal text-slate-500">predicted</span>
                      </p>
                      <p className="text-xs tabular-nums text-slate-500">
                        Likely range: {Math.round(f.range_low)} – {Math.round(f.range_high)}
                      </p>
                    </div>

                    <div className="mb-3 space-y-1 rounded-lg bg-slate-50 p-2.5 text-xs">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Planned headcount</span>
                        <span className="font-bold tabular-nums text-brand-800">
                          {f.effective_planned_headcount}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Safety buffer</span>
                        <span className="tabular-nums text-slate-700">+{Math.round(f.safety_buffer_headcount)}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="inline-flex items-center gap-1 text-slate-500">
                          <UserMinus className="h-3 w-3" /> Opt-outs
                        </span>
                        <span className="tabular-nums text-slate-700">{f.opt_out_count_snapshot}</span>
                      </div>
                    </div>

                    {f.override && (
                      <p className="mb-3 rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800">
                        <strong>Override:</strong> {f.override.reason}
                      </p>
                    )}

                    <div className="flex gap-2">
                      <Link
                        to={`/cooking-sheet/${f.meal_instance_id}`}
                        className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-brand-50 px-2.5 py-1.5 text-xs font-semibold text-brand-800 transition hover:bg-brand-100"
                      >
                        <ClipboardList className="h-3.5 w-3.5" />
                        Cooking Sheet
                      </Link>
                      <button
                        onClick={() => {
                          setOverrideTarget(f);
                          setOverrideVal(String(f.effective_planned_headcount));
                          setOverrideReason(f.override?.reason ?? "");
                        }}
                        className="inline-flex items-center justify-center rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        title="Override planned headcount"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>

      {/* Override Modal (FR7) */}
      {overrideTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold text-slate-900">Override Planned Headcount</h3>
            <p className="mt-1 text-xs text-slate-500 capitalize">
              {overrideTarget.service_date} · {overrideTarget.meal_type} (model planned:{" "}
              {overrideTarget.planned_headcount})
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">New planned headcount</label>
                <input
                  type="number"
                  min={0}
                  max={2000}
                  value={overrideVal}
                  onChange={(e) => setOverrideVal(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Reason (required)</label>
                <textarea
                  rows={3}
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  placeholder="e.g. Visiting parents for hostel day / sudden exam reschedule"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                onClick={() => setOverrideTarget(null)}
                className="rounded-lg border border-slate-200 px-4 py-2 text-sm text-slate-700 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                disabled={submitOverride.isPending || overrideReason.trim().length < 3}
                onClick={() =>
                  submitOverride.mutate({
                    mealId: overrideTarget.meal_instance_id,
                    headcount: Number(overrideVal),
                    reason: overrideReason.trim(),
                  })
                }
                className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
              >
                Save Override
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
