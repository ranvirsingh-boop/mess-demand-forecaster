import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CheckCircle2, ClipboardList } from "lucide-react";
import { apiFetch, localTodayISO, ForecastItem, MealInstance } from "../api/client";

function todayISO() {
  return localTodayISO(0);
}

export function KitchenLogPage() {
  const qc = useQueryClient();
  const [selectedMealId, setSelectedMealId] = useState<number | null>(null);
  const [headcount, setHeadcount] = useState("");
  const [prepared, setPrepared] = useState("");
  const [unserved, setUnserved] = useState("");
  const [plateWaste, setPlateWaste] = useState("");
  const [ranShort, setRanShort] = useState(false);
  const [unusual, setUnusual] = useState(false);
  const [notes, setNotes] = useState("");
  const [savedBanner, setSavedBanner] = useState(false);

  const start = localTodayISO(-2);
  const end = todayISO();

  const meals = useQuery({
    queryKey: ["kitchen-meals", start, end],
    queryFn: () => apiFetch<MealInstance[]>(`/api/meals?start_date=${start}&end_date=${end}`),
  });

  const todayForecasts = useQuery({
    queryKey: ["kitchen-forecasts-today"],
    queryFn: () => apiFetch<ForecastItem[]>(`/api/forecasts?start_date=${todayISO()}&end_date=${todayISO()}`),
  });

  useEffect(() => {
    if (!selectedMealId && meals.data && meals.data.length > 0) {
      const pick = meals.data[meals.data.length - 1];
      setSelectedMealId(pick.id);
    }
  }, [meals.data, selectedMealId]);

  const selectedMeal = meals.data?.find((m) => m.id === selectedMealId);

  useEffect(() => {
    if (!selectedMeal) return;
    setSavedBanner(false);
    if (selectedMeal.actual) {
      setHeadcount(String(selectedMeal.actual.actual_headcount));
      setPrepared(String(selectedMeal.actual.total_prepared_kg));
      setUnserved(String(selectedMeal.actual.unserved_leftover_kg));
      setPlateWaste(String(selectedMeal.actual.plate_waste_kg));
      setRanShort(selectedMeal.actual.ran_short);
      setUnusual(selectedMeal.is_unusual_day);
      setNotes(selectedMeal.actual.notes ?? "");
    } else {
      setHeadcount("");
      setPrepared("");
      setUnserved("");
      setPlateWaste("");
      setRanShort(false);
      setUnusual(false);
      setNotes("");
    }
  }, [selectedMealId, selectedMeal?.actual?.id]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/actuals", {
        method: "POST",
        body: JSON.stringify({
          meal_instance_id: selectedMealId,
          actual_headcount: Number(headcount),
          total_prepared_kg: Number(prepared),
          unserved_leftover_kg: Number(unserved),
          plate_waste_kg: Number(plateWaste),
          ran_short: ranShort,
          is_unusual_day: unusual,
          unusual_reason: unusual ? notes || "Unusual day flagged by kitchen" : null,
          notes: notes || null,
        }),
      }),
    onSuccess: () => {
      setSavedBanner(true);
      qc.invalidateQueries({ queryKey: ["kitchen-meals"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-slate-900">Kitchen Daily Log</h1>
        <p className="text-sm text-slate-500">
          Fast mobile entry (&lt;2 minutes). Keep unserved food and plate waste separate.
        </p>
      </div>

      {/* Today's cooking sheets quick strip */}
      {todayForecasts.data && todayForecasts.data.length > 0 && (
        <div className="mb-5 rounded-xl border border-slate-200 bg-white p-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Today&apos;s Planned Quantities
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {todayForecasts.data.map((f) => (
              <Link
                key={f.id}
                to={`/cooking-sheet/${f.meal_instance_id}`}
                className="rounded-lg border border-slate-200 p-2.5 text-center transition hover:border-brand-500 hover:bg-brand-50"
              >
                <p className="text-xs font-medium capitalize text-slate-600">{f.meal_type}</p>
                <p className="text-lg font-bold tabular-nums text-brand-800">
                  {f.effective_planned_headcount}
                </p>
                <p className="inline-flex items-center gap-1 text-[10px] text-slate-500">
                  <ClipboardList className="h-3 w-3" /> View sheet
                </p>
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Entry form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (selectedMealId) saveMutation.mutate();
        }}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Select Meal</label>
          <select
            value={selectedMealId ?? ""}
            onChange={(e) => setSelectedMealId(Number(e.target.value))}
            className="w-full rounded-xl border border-slate-300 px-3 py-3 text-base font-medium capitalize outline-none focus:border-brand-600"
          >
            {(meals.data ?? []).map((m) => (
              <option key={m.id} value={m.id}>
                {m.service_date} — {m.meal_type} {m.actual ? "✓ logged" : ""}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Actual Headcount (diners)
            </label>
            <input
              type="number"
              inputMode="numeric"
              min={0}
              required
              value={headcount}
              onChange={(e) => setHeadcount(e.target.value)}
              placeholder="e.g. 385"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-lg font-semibold tabular-nums outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Total Prepared (kg)
            </label>
            <input
              type="number"
              inputMode="decimal"
              step="0.1"
              min={0}
              required
              value={prepared}
              onChange={(e) => setPrepared(e.target.value)}
              placeholder="e.g. 210.5"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-3 text-lg font-semibold tabular-nums outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-amber-800">
              Unserved Leftover (kg)
            </label>
            <input
              type="number"
              inputMode="decimal"
              step="0.1"
              min={0}
              required
              value={unserved}
              onChange={(e) => setUnserved(e.target.value)}
              placeholder="e.g. 12.0"
              className="w-full rounded-xl border border-amber-300 bg-amber-50/40 px-3.5 py-3 text-lg font-semibold tabular-nums outline-none focus:border-amber-600"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-rose-800">
              Plate Waste (kg)
            </label>
            <input
              type="number"
              inputMode="decimal"
              step="0.1"
              min={0}
              required
              value={plateWaste}
              onChange={(e) => setPlateWaste(e.target.value)}
              placeholder="e.g. 14.5"
              className="w-full rounded-xl border border-rose-300 bg-rose-50/40 px-3.5 py-3 text-lg font-semibold tabular-nums outline-none focus:border-rose-600"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-3.5 py-3 text-sm">
            <input
              type="checkbox"
              checked={ranShort}
              onChange={(e) => setRanShort(e.target.checked)}
              className="h-4 w-4 rounded text-rose-600"
            />
            <span className="font-medium text-slate-800">Meal ran short of food</span>
          </label>
          <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-3.5 py-3 text-sm">
            <input
              type="checkbox"
              checked={unusual}
              onChange={(e) => setUnusual(e.target.checked)}
              className="h-4 w-4 rounded text-amber-600"
            />
            <span className="font-medium text-slate-800">Flag as unusual day</span>
          </label>
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Notes (optional)</label>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Heavy rain during dinner or extra visitors"
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-brand-600"
          />
        </div>

        {savedBanner && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-800">
            <CheckCircle2 className="h-4 w-4" />
            Meal record saved!
          </div>
        )}

        <button
          type="submit"
          disabled={saveMutation.isPending || !selectedMealId}
          className="sticky bottom-3 w-full rounded-xl bg-brand-700 px-4 py-3.5 text-base font-bold text-white shadow-md transition hover:bg-brand-800 disabled:opacity-60"
        >
          {saveMutation.isPending ? "Saving..." : "Save Meal Log"}
        </button>
      </form>
    </div>
  );
}
