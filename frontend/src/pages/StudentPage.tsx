import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Star } from "lucide-react";
import { apiFetch, StudentMeal } from "../api/client";

export function StudentPage() {
  const qc = useQueryClient();
  const [ratingMeal, setRatingMeal] = useState<StudentMeal | null>(null);
  const [stars, setStars] = useState(4);
  const [comment, setComment] = useState("");

  const { data: meals, isLoading } = useQuery({
    queryKey: ["student-meals"],
    queryFn: () => apiFetch<StudentMeal[]>("/api/student/meals"),
  });

  const optOut = useMutation({
    mutationFn: ({ mealId, skip }: { mealId: number; skip: boolean }) =>
      apiFetch(`/api/opt-outs/${mealId}`, {
        method: "PUT",
        body: JSON.stringify({ is_skipped: skip }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["student-meals"] }),
  });

  const submitRating = useMutation({
    mutationFn: ({ mealId, rating, text }: { mealId: number; rating: number; text: string }) =>
      apiFetch(`/api/ratings/${mealId}`, {
        method: "PUT",
        body: JSON.stringify({ rating, comment: text || null }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["student-meals"] });
      setRatingMeal(null);
      setComment("");
    },
  });

  return (
    <div className="max-w-4xl">
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-slate-900">My Mess Meals</h1>
        <p className="text-sm text-slate-500">
          Skip meals before cut-off to help reduce food waste. Your choices are private and only aggregated counts are shared with forecasting.
        </p>
      </div>

      {isLoading && <p className="text-sm text-slate-500">Loading menu...</p>}

      <div className="grid gap-4 sm:grid-cols-2">
        {(meals ?? []).map((m) => (
          <div
            key={m.id}
            className={`rounded-xl border bg-white p-4 shadow-sm ${
              m.is_skipped ? "border-amber-300 bg-amber-50/30" : "border-slate-200"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs text-slate-500">{m.service_date}</p>
                <h2 className="text-base font-bold capitalize text-slate-900">{m.meal_type}</h2>
              </div>
              {m.avg_rating && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                  {m.avg_rating}
                </span>
              )}
            </div>

            <div className="mt-2 flex flex-wrap gap-1">
              {m.dishes.map((d) => (
                <span key={d} className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                  {d}
                </span>
              ))}
            </div>

            <p className="mt-3 inline-flex items-center gap-1 text-[11px] text-slate-500">
              <Clock className="h-3 w-3" />
              Cut-off:{" "}
              {new Date(m.opt_out_cutoff_at).toLocaleString("en-IN", {
                day: "numeric",
                month: "short",
                hour: "2-digit",
                minute: "2-digit",
              })}
            </p>

            <div className="mt-3 flex gap-2">
              {m.can_opt_out ? (
                <button
                  onClick={() => optOut.mutate({ mealId: m.id, skip: !m.is_skipped })}
                  className={`flex-1 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                    m.is_skipped
                      ? "bg-amber-100 text-amber-900 hover:bg-amber-200"
                      : "bg-brand-700 text-white hover:bg-brand-800"
                  }`}
                >
                  {m.is_skipped ? "Skipped — Tap to Eat" : "Skip This Meal"}
                </button>
              ) : (
                <span className="flex-1 rounded-lg bg-slate-100 px-3 py-2 text-center text-xs text-slate-500">
                  Cut-off closed {m.is_skipped ? "(Skipped)" : ""}
                </span>
              )}

              {m.can_rate && (
                <button
                  onClick={() => {
                    setRatingMeal(m);
                    setStars(m.my_rating ?? 4);
                    setComment(m.my_comment ?? "");
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Star className={`h-3.5 w-3.5 ${m.my_rating ? "fill-amber-400 text-amber-400" : ""}`} />
                  {m.my_rating ? `Rated ${m.my_rating}` : "Rate"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {ratingMeal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold capitalize text-slate-900">
              Rate {ratingMeal.service_date} {ratingMeal.meal_type}
            </h3>
            <div className="my-4 flex justify-center gap-2">
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} onClick={() => setStars(n)} className="p-1">
                  <Star
                    className={`h-8 w-8 ${
                      n <= stars ? "fill-amber-400 text-amber-400" : "text-slate-300"
                    }`}
                  />
                </button>
              ))}
            </div>
            <textarea
              rows={2}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Optional feedback..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setRatingMeal(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
              >
                Cancel
              </button>
              <button
                onClick={() => submitRating.mutate({ mealId: ratingMeal.id, rating: stars, text: comment })}
                className="rounded-lg bg-brand-700 px-4 py-1.5 text-sm font-semibold text-white"
              >
                Submit
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
