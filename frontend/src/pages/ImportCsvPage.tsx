import { useState } from "react";
import { CheckCircle2, Upload } from "lucide-react";
import { apiFetch } from "../api/client";

interface ImportResult {
  ok: boolean;
  dry_run: boolean;
  valid_rows: number;
  imported_rows: number;
  updated_rows: number;
  error_count: number;
  errors: string[];
  preview: Array<Record<string, unknown>>;
}

export function ImportCsvPage() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [loading, setLoading] = useState(false);

  async function runImport(dryRun: boolean) {
    if (!file) return;
    setLoading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch<ImportResult>(`/api/import/csv?dry_run=${dryRun}`, {
        method: "POST",
        body: form,
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-bold text-slate-900">Import Historical Records (CSV)</h1>
      <p className="mt-1 text-sm text-slate-500">
        Required columns: <code className="rounded bg-slate-100 px-1">service_date</code>,{" "}
        <code className="rounded bg-slate-100 px-1">meal_type</code>,{" "}
        <code className="rounded bg-slate-100 px-1">actual_headcount</code>,{" "}
        <code className="rounded bg-slate-100 px-1">total_prepared_kg</code>,{" "}
        <code className="rounded bg-slate-100 px-1">unserved_leftover_kg</code>,{" "}
        <code className="rounded bg-slate-100 px-1">plate_waste_kg</code>.
      </p>

      <div className="mt-5 rounded-2xl border-2 border-dashed border-slate-300 bg-white p-8 text-center">
        <Upload className="mx-auto mb-3 h-8 w-8 text-brand-600" />
        <input
          type="file"
          accept=".csv"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setResult(null);
          }}
          className="text-sm text-slate-600 file:mr-4 file:rounded-lg file:border-0 file:bg-brand-50 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-brand-800 hover:file:bg-brand-100"
        />
        <div className="mt-5 flex justify-center gap-3">
          <button
            disabled={!file || loading}
            onClick={() => runImport(true)}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Validate Preview
          </button>
          <button
            disabled={!file || loading || (result != null && !result.ok)}
            onClick={() => runImport(false)}
            className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
          >
            Commit Import
          </button>
        </div>
      </div>

      {result && (
        <div className="mt-6 rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-center gap-3">
            {result.ok && !result.dry_run && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                <CheckCircle2 className="h-3.5 w-3.5" /> Committed
              </span>
            )}
            <p className="text-sm text-slate-700">
              Valid rows: <strong>{result.valid_rows}</strong> · Imported:{" "}
              <strong>{result.imported_rows}</strong> · Updated:{" "}
              <strong>{result.updated_rows}</strong> · Errors:{" "}
              <strong className={result.error_count > 0 ? "text-rose-600" : ""}>
                {result.error_count}
              </strong>
            </p>
          </div>
          {result.errors.length > 0 && (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-rose-700">
              {result.errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          )}
          {result.preview.length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Meal</th>
                    <th className="py-2 pr-3">Headcount</th>
                    <th className="py-2 pr-3">Prepared (kg)</th>
                    <th className="py-2 pr-3">Unserved (kg)</th>
                    <th className="py-2 pr-3">Plate Waste (kg)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.preview.map((row, idx) => (
                    <tr key={idx}>
                      <td className="py-2 pr-3">{String(row.service_date)}</td>
                      <td className="py-2 pr-3 capitalize">{String(row.meal_type)}</td>
                      <td className="py-2 pr-3 tabular-nums">{String(row.actual_headcount)}</td>
                      <td className="py-2 pr-3 tabular-nums">{String(row.total_prepared_kg)}</td>
                      <td className="py-2 pr-3 tabular-nums">{String(row.unserved_leftover_kg)}</td>
                      <td className="py-2 pr-3 tabular-nums">{String(row.plate_waste_kg)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
