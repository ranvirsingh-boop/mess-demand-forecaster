import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Printer } from "lucide-react";
import { apiFetch, CookingSheet } from "../api/client";

export function CookingSheetPage() {
  const { mealId } = useParams();
  const { data: sheet, isLoading, error } = useQuery({
    queryKey: ["cooking-sheet", mealId],
    queryFn: () => apiFetch<CookingSheet>(`/api/forecasts/${mealId}/cooking-sheet`),
    enabled: !!mealId,
  });

  if (isLoading) return <p className="text-sm text-slate-500">Loading cooking sheet...</p>;
  if (error || !sheet) return <p className="text-sm text-rose-600">Failed to load cooking sheet.</p>;

  return (
    <div>
      <div className="no-print mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/forecasts"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to forecasts
        </Link>
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <Printer className="h-4 w-4" />
          Print Cooking Sheet
        </button>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
              VIT Chennai · Kitchen Prep Sheet
            </p>
            <h1 className="mt-1 text-2xl font-bold capitalize text-slate-900">
              {sheet.service_date} — {sheet.meal_type}
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Formula: planned headcount × uptake share × portion per person
            </p>
          </div>
          <div className="flex gap-4 text-right">
            <div>
              <p className="text-xs text-slate-500">Predicted (range)</p>
              <p className="text-base font-semibold tabular-nums text-slate-800">
                {Math.round(sheet.predicted_headcount)}{" "}
                <span className="text-xs font-normal text-slate-500">
                  ({Math.round(sheet.range_low)}–{Math.round(sheet.range_high)})
                </span>
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Planned Headcount</p>
              <p className="text-2xl font-bold tabular-nums text-brand-800">
                {sheet.effective_planned_headcount}
              </p>
            </div>
          </div>
        </div>

        {sheet.override_reason && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
            <strong>Manager override applied</strong> (model planned {sheet.planned_headcount}):{" "}
            {sheet.override_reason}
          </div>
        )}

        <div className="mt-5 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2.5 pr-4">Dish</th>
                <th className="py-2.5 pr-4">Category</th>
                <th className="py-2.5 pr-4">Basis</th>
                <th className="py-2.5 pr-4 text-right">Uptake</th>
                <th className="py-2.5 pr-4 text-right">Portion / Diner</th>
                <th className="py-2.5 text-right">Recommended Qty</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sheet.items.map((item) => (
                <tr key={item.dish_id}>
                  <td className="py-3 pr-4 font-semibold text-slate-900">{item.dish_name}</td>
                  <td className="py-3 pr-4 capitalize text-slate-600">{item.category}</td>
                  <td className="py-3 pr-4 text-slate-600">{item.is_raw_basis ? "Raw" : "Cooked"}</td>
                  <td className="py-3 pr-4 text-right tabular-nums text-slate-700">
                    {Math.round(item.uptake_share * 100)}%
                  </td>
                  <td className="py-3 pr-4 text-right tabular-nums text-slate-700">
                    {item.portion_per_person} {item.unit}
                  </td>
                  <td className="py-3 text-right text-base font-bold tabular-nums text-brand-800">
                    {item.recommended_quantity} {item.unit}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
