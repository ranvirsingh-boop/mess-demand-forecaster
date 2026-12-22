import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { apiFetch, Dish, User } from "../api/client";

interface CalendarEv {
  id: number;
  event_date: string;
  event_type: string;
  name: string;
}

interface SettingRow {
  key: string;
  value: string;
  description: string;
}

export function AdminPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"dishes" | "calendar" | "users" | "settings">("dishes");
  const [evDate, setEvDate] = useState("");
  const [evType, setEvType] = useState("holiday");
  const [evName, setEvName] = useState("");
  const [settingEdits, setSettingEdits] = useState<Record<string, string>>({});

  const dishes = useQuery({ queryKey: ["admin-dishes"], queryFn: () => apiFetch<Dish[]>("/api/dishes") });
  const users = useQuery({ queryKey: ["admin-users"], queryFn: () => apiFetch<User[]>("/api/users") });
  const calendar = useQuery({
    queryKey: ["admin-calendar"],
    queryFn: () => apiFetch<CalendarEv[]>("/api/calendar-events"),
  });
  const settings = useQuery({
    queryKey: ["admin-settings"],
    queryFn: () => apiFetch<SettingRow[]>("/api/settings"),
  });

  const updateDish = useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Partial<Dish> }) =>
      apiFetch(`/api/dishes/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-dishes"] }),
  });

  const addCalendar = useMutation({
    mutationFn: () =>
      apiFetch("/api/calendar-events", {
        method: "POST",
        body: JSON.stringify({ event_date: evDate, event_type: evType, name: evName }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-calendar"] });
      setEvDate("");
      setEvName("");
    },
  });

  const deleteCalendar = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/calendar-events/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-calendar"] }),
  });

  const saveSettings = useMutation({
    mutationFn: () =>
      apiFetch("/api/settings", { method: "PATCH", body: JSON.stringify({ values: settingEdits }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
      setSettingEdits({});
    },
  });

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900">Admin Console</h1>
      <p className="mb-5 text-sm text-slate-500">
        Manage dishes, portions, uptake shares, academic calendar, accounts, and system settings without editing code.
      </p>

      <div className="mb-5 flex flex-wrap gap-2">
        {(["dishes", "calendar", "users", "settings"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-lg px-4 py-2 text-sm font-semibold capitalize transition ${
              tab === t ? "bg-brand-700 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "dishes" && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <table className="w-full min-w-[680px] text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 uppercase text-slate-500">
                <th className="py-2 pr-3">Dish</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Unit</th>
                <th className="py-2 pr-3">Portion / Person</th>
                <th className="py-2 pr-3">Uptake Share</th>
                <th className="py-2">Popular</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(dishes.data ?? []).map((d) => (
                <tr key={d.id}>
                  <td className="py-2 pr-3 font-semibold text-slate-900">{d.name}</td>
                  <td className="py-2 pr-3 capitalize text-slate-600">{d.category}</td>
                  <td className="py-2 pr-3 text-slate-600">{d.unit} ({d.is_raw_basis ? "raw" : "cooked"})</td>
                  <td className="py-2 pr-3">
                    <input
                      type="number"
                      step="0.01"
                      defaultValue={d.default_portion_per_person}
                      onBlur={(e) => {
                        const val = Number(e.target.value);
                        if (val > 0 && val !== d.default_portion_per_person) {
                          updateDish.mutate({ id: d.id, patch: { default_portion_per_person: val } });
                        }
                      }}
                      className="w-20 rounded border border-slate-300 px-2 py-1 tabular-nums"
                    />
                  </td>
                  <td className="py-2 pr-3">
                    <input
                      type="number"
                      step="0.01"
                      min="0.05"
                      max="1"
                      defaultValue={d.default_uptake_share}
                      onBlur={(e) => {
                        const val = Number(e.target.value);
                        if (val > 0 && val <= 1 && val !== d.default_uptake_share) {
                          updateDish.mutate({ id: d.id, patch: { default_uptake_share: val } });
                        }
                      }}
                      className="w-20 rounded border border-slate-300 px-2 py-1 tabular-nums"
                    />
                  </td>
                  <td className="py-2">
                    <input
                      type="checkbox"
                      checked={d.is_popular_flag}
                      onChange={(e) =>
                        updateDish.mutate({ id: d.id, patch: { is_popular_flag: e.target.checked } })
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "calendar" && (
        <div className="space-y-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addCalendar.mutate();
            }}
            className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-4"
          >
            <input
              type="date"
              required
              value={evDate}
              onChange={(e) => setEvDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={evType}
              onChange={(e) => setEvType(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="holiday">Holiday</option>
              <option value="exam">Exam</option>
              <option value="campus_event">Campus Event</option>
              <option value="festival">Festival</option>
              <option value="break">Break</option>
            </select>
            <input
              type="text"
              required
              value={evName}
              onChange={(e) => setEvName(e.target.value)}
              placeholder="Event name (e.g. Riviera 2027)"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800"
            >
              Add Event
            </button>
          </form>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(calendar.data ?? []).map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2 pr-3 tabular-nums">{ev.event_date}</td>
                    <td className="py-2 pr-3 capitalize text-slate-600">{ev.event_type}</td>
                    <td className="py-2 pr-3 font-medium text-slate-900">{ev.name}</td>
                    <td className="py-2 text-right">
                      <button
                        onClick={() => deleteCalendar.mutate(ev.id)}
                        className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "users" && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(users.data ?? []).map((u) => (
                <tr key={u.id}>
                  <td className="py-2.5 pr-3 font-semibold text-slate-900">{u.full_name}</td>
                  <td className="py-2.5 pr-3 text-slate-600">{u.email}</td>
                  <td className="py-2.5 pr-3 capitalize text-slate-700">{u.role}</td>
                  <td className="py-2.5">
                    <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                      {u.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "settings" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="space-y-3">
            {(settings.data ?? []).map((s) => (
              <div key={s.key} className="grid grid-cols-1 gap-2 border-b border-slate-100 pb-3 sm:grid-cols-3 sm:items-center">
                <div>
                  <p className="font-mono text-xs font-semibold text-slate-800">{s.key}</p>
                  <p className="text-[11px] text-slate-500">{s.description}</p>
                </div>
                <div className="sm:col-span-2">
                  <input
                    type="text"
                    value={settingEdits[s.key] ?? s.value}
                    onChange={(e) => setSettingEdits({ ...settingEdits, [s.key]: e.target.value })}
                    className="w-full max-w-md rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                  />
                </div>
              </div>
            ))}
          </div>
          <button
            disabled={Object.keys(settingEdits).length === 0 || saveSettings.isPending}
            onClick={() => saveSettings.mutate()}
            className="mt-4 rounded-lg bg-brand-700 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
          >
            Save Changes
          </button>
        </div>
      )}
    </div>
  );
}
