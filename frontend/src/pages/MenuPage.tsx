import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Save } from "lucide-react";
import { apiFetch, Dish, localTodayISO } from "../api/client";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const MEALS = ["breakfast", "lunch", "snacks", "dinner"] as const;

interface Slot {
  day_of_week: number;
  meal_type: string;
  dishes: { dish_id: number; dish_name: string }[];
}

export function MenuPage() {
  const qc = useQueryClient();
  const [editSlot, setEditSlot] = useState<{ day: number; meal: string; selectedIds: number[] } | null>(null);

  const weekly = useQuery({
    queryKey: ["weekly-menu"],
    queryFn: () => apiFetch<Slot[]>("/api/menus/weekly"),
  });
  const dishes = useQuery({
    queryKey: ["dishes"],
    queryFn: () => apiFetch<Dish[]>("/api/dishes?active_only=true"),
  });

  const saveSlot = useMutation({
    mutationFn: ({ day, meal, dishIds }: { day: number; meal: string; dishIds: number[] }) =>
      apiFetch(`/api/menus/weekly/${day}/${meal}`, {
        method: "PUT",
        body: JSON.stringify({ dishes: dishIds.map((dish_id) => ({ dish_id })) }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["weekly-menu"] });
      setEditSlot(null);
    },
  });

  const generateMeals = useMutation({
    mutationFn: () =>
      apiFetch("/api/meals/generate", {
        method: "POST",
        body: JSON.stringify({ start_date: localTodayISO(0), days: 14 }),
      }),
  });

  function findSlot(day: number, meal: string): Slot | undefined {
    return weekly.data?.find((s) => s.day_of_week === day && s.meal_type === meal);
  }

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Weekly Menu Template</h1>
          <p className="text-sm text-slate-500">Click any cell to edit dishes served for that meal slot.</p>
        </div>
        <button
          onClick={() => generateMeals.mutate()}
          disabled={generateMeals.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
        >
          <CalendarPlus className="h-4 w-4" />
          {generateMeals.isSuccess ? "Generated next 14 days ✓" : "Generate next 14 days"}
        </button>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full min-w-[780px] text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 uppercase tracking-wide text-slate-500">
              <th className="p-3">Day</th>
              {MEALS.map((m) => (
                <th key={m} className="p-3">
                  {m}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {DAYS.map((dayName, dayIdx) => (
              <tr key={dayName}>
                <td className="p-3 font-semibold text-slate-900">{dayName}</td>
                {MEALS.map((meal) => {
                  const slot = findSlot(dayIdx, meal);
                  return (
                    <td key={meal} className="p-2 align-top">
                      <button
                        onClick={() =>
                          setEditSlot({
                            day: dayIdx,
                            meal,
                            selectedIds: (slot?.dishes ?? []).map((d) => d.dish_id),
                          })
                        }
                        className="min-h-[60px] w-full rounded-lg border border-transparent bg-slate-50 p-2 text-left transition hover:border-brand-400 hover:bg-brand-50/60"
                      >
                        {slot?.dishes.length ? (
                          <div className="flex flex-wrap gap-1">
                            {slot.dishes.map((d) => (
                              <span
                                key={d.dish_id}
                                className="rounded bg-white px-1.5 py-0.5 text-[11px] text-slate-700 ring-1 ring-slate-200"
                              >
                                {d.dish_name}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-400">+ Add dishes</span>
                        )}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="flex max-h-[85vh] w-full max-w-lg flex-col rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-lg font-bold capitalize text-slate-900">
              {DAYS[editSlot.day]} — {editSlot.meal}
            </h3>
            <p className="mb-3 text-xs text-slate-500">Select dishes served in this slot:</p>
            <div className="flex-1 overflow-y-auto rounded-lg border border-slate-200 p-2">
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {(dishes.data ?? []).map((d) => {
                  const checked = editSlot.selectedIds.includes(d.id);
                  return (
                    <label
                      key={d.id}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs ${
                        checked ? "bg-brand-50 text-brand-900" : "hover:bg-slate-50"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setEditSlot({
                            ...editSlot,
                            selectedIds: checked
                              ? editSlot.selectedIds.filter((id) => id !== d.id)
                              : [...editSlot.selectedIds, d.id],
                          })
                        }
                      />
                      <span className="font-medium">{d.name}</span>
                      <span className="ml-auto text-[10px] text-slate-400">{d.category}</span>
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setEditSlot(null)}
                className="rounded-lg border border-slate-200 px-4 py-2 text-sm text-slate-700"
              >
                Cancel
              </button>
              <button
                onClick={() =>
                  saveSlot.mutate({
                    day: editSlot.day,
                    meal: editSlot.meal,
                    dishIds: editSlot.selectedIds,
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800"
              >
                <Save className="h-4 w-4" />
                Save Slot
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
