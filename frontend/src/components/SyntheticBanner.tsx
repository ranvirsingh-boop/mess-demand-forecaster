import { AlertTriangle } from "lucide-react";

export function SyntheticBanner({ show }: { show?: boolean }) {
  if (!show) return null;
  return (
    <div className="mb-5 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <p>
        <span className="font-semibold">Synthetic demo dataset active.</span> Numbers shown include
        generated records for testing and demonstration (<code className="rounded bg-amber-100 px-1">is_synthetic=true</code>) and
        must not be used to claim real-world food waste reduction.
      </p>
    </div>
  );
}
