import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CloudRain, Cpu, RefreshCw } from "lucide-react";
import { apiFetch } from "../api/client";

interface ModelRun {
  id: number;
  model_name: string;
  version_tag: string;
  test_start_date: string;
  test_end_date: string;
  mae: number;
  rmse: number;
  mape: number;
  shortage_rate: number;
  buffer_p85_error: number;
  is_active: boolean;
  feature_summary: { mae_improvement_vs_baseline_pct?: number; quantile?: number } | null;
  trained_at: string;
}

interface WeatherRow {
  weather_date: string;
  temp_mean_c: number;
  rainfall_mm: number;
  source: string;
}

export function ModelsPage() {
  const qc = useQueryClient();

  const models = useQuery({
    queryKey: ["models"],
    queryFn: () => apiFetch<ModelRun[]>("/api/forecasts/models"),
  });
  const weather = useQuery({
    queryKey: ["weather"],
    queryFn: () => apiFetch<WeatherRow[]>("/api/weather"),
  });

  const retrain = useMutation({
    mutationFn: () => apiFetch("/api/forecasts/retrain", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["models"] }),
  });

  const syncWeather = useMutation({
    mutationFn: () => apiFetch<{ ok: boolean; message: string }>("/api/weather/sync", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["weather"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Models &amp; Weather Sync</h1>
          <p className="text-sm text-slate-500">
            Chronological evaluation history and daily Open-Meteo weather sync (VIT Chennai)
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => syncWeather.mutate()}
            disabled={syncWeather.isPending}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <CloudRain className="h-4 w-4 text-blue-600" />
            {syncWeather.isPending ? "Syncing..." : "Sync Weather Now"}
          </button>
          <button
            onClick={() => retrain.mutate()}
            disabled={retrain.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800"
          >
            <RefreshCw className={`h-4 w-4 ${retrain.isPending ? "animate-spin" : ""}`} />
            Retrain &amp; Compare
          </button>
        </div>
      </div>

      {syncWeather.data && (
        <div
          className={`rounded-lg border px-4 py-2.5 text-sm ${
            syncWeather.data.ok
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-amber-200 bg-amber-50 text-amber-800"
          }`}
        >
          {syncWeather.data.message}
        </div>
      )}

      {/* Model comparison table */}
      <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex items-center gap-2">
          <Cpu className="h-5 w-5 text-brand-700" />
          <h2 className="text-base font-bold text-slate-900">Model Registry (Time-Split Validation)</h2>
        </div>
        <table className="w-full min-w-[700px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
              <th className="py-2 pr-3">Model</th>
              <th className="py-2 pr-3">Version</th>
              <th className="py-2 pr-3">Test Window</th>
              <th className="py-2 pr-3 text-right">MAE</th>
              <th className="py-2 pr-3 text-right">MAPE</th>
              <th className="py-2 pr-3 text-right">Safety Buffer</th>
              <th className="py-2 pr-3 text-right">Shortage %</th>
              <th className="py-2 pr-3 text-right">vs Baseline</th>
              <th className="py-2 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(models.data ?? []).map((m) => (
              <tr key={m.id} className={m.is_active ? "bg-brand-50/40" : ""}>
                <td className="py-2.5 pr-3 font-semibold text-slate-900">{m.model_name}</td>
                <td className="py-2.5 pr-3 font-mono text-xs text-slate-500">{m.version_tag}</td>
                <td className="py-2.5 pr-3 text-xs text-slate-600">
                  {m.test_start_date} → {m.test_end_date}
                </td>
                <td className="py-2.5 pr-3 text-right tabular-nums font-medium">{m.mae}</td>
                <td className="py-2.5 pr-3 text-right tabular-nums">{m.mape}%</td>
                <td className="py-2.5 pr-3 text-right tabular-nums">+{m.buffer_p85_error}</td>
                <td className="py-2.5 pr-3 text-right tabular-nums">{m.shortage_rate}%</td>
                <td className="py-2.5 pr-3 text-right tabular-nums">
                  {m.feature_summary?.mae_improvement_vs_baseline_pct != null ? (
                    <span className="font-semibold text-emerald-700">
                      -{m.feature_summary.mae_improvement_vs_baseline_pct}%
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="py-2.5 text-right">
                  {m.is_active ? (
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                      Active
                    </span>
                  ) : (
                    <span className="text-xs text-slate-400">Archived</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Weather log */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Recent &amp; Forecasted Weather</h2>
        <div className="grid gap-2 sm:grid-cols-3 md:grid-cols-5">
          {(weather.data ?? []).map((w) => (
            <div key={w.weather_date} className="rounded-lg border border-slate-200 p-3 text-xs">
              <p className="font-semibold text-slate-800">{w.weather_date}</p>
              <p className="mt-1 text-base font-bold tabular-nums text-slate-900">{w.temp_mean_c}°C</p>
              <p className="text-slate-500">Rain: {w.rainfall_mm} mm</p>
              <p className="mt-1 text-[10px] uppercase tracking-wide text-slate-400">{w.source}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
