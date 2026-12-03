import { CheckCircle2, AlertTriangle, XCircle, Clock } from "lucide-react";

export function StatusText({ status }: { status: string }) {
  const normalized = (status || "").toUpperCase();
  if (
    normalized === "PASSED" ||
    normalized === "SUCCESS" ||
    normalized === "TESTS_PASSED" ||
    normalized === "PACKAGED_LINT_PASSED" ||
    normalized === "EXECUTED_PASSED"
  ) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400 whitespace-nowrap">
        <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
        <span>{status}</span>
      </span>
    );
  }
  if (
    normalized === "FAILED" ||
    normalized === "TESTS_FAILED" ||
    normalized === "EXECUTED_FAILED"
  ) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-rose-400 whitespace-nowrap">
        <XCircle className="w-3.5 h-3.5 shrink-0" />
        <span>{status}</span>
      </span>
    );
  }
  if (
    normalized === "NEEDS_REVIEW" ||
    normalized === "UNVERIFIED_NO_DOCKER" ||
    normalized === "PACKAGED_LINT_WARNINGS"
  ) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-400 whitespace-nowrap">
        <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
        <span>{status}</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 whitespace-nowrap">
      <Clock className="w-3.5 h-3.5 shrink-0" />
      <span>{status}</span>
    </span>
  );
}
