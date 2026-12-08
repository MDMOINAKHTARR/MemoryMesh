import type { MetaResponse } from "@/lib/schemas";

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

export function formatAbsDate(iso: string | null | undefined): string {
  if (!iso) return "now";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  const day = String(d.getUTCDate()).padStart(2, "0");
  const month = MONTHS[d.getUTCMonth()] ?? "Jan";
  const year = d.getUTCFullYear();
  return `${day} ${month} ${year}`;
}

export function formatAbsDateTime(iso: string | null | undefined): string {
  if (!iso) return "now";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mm = String(d.getUTCMinutes()).padStart(2, "0");
  return `${formatAbsDate(iso)} ${hh}:${mm}Z`;
}

export function formatRelativeAge(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const diffMs = Date.now() - d.getTime();
  const absDays = Math.round(Math.abs(diffMs) / 86_400_000);
  if (absDays === 0) return "today";
  if (diffMs >= 0) return `${absDays}d ago`;
  return `in ${absDays}d`;
}

export function formatDateWithRelative(iso: string | null | undefined): string {
  if (!iso) return "now";
  const abs = formatAbsDate(iso);
  const rel = formatRelativeAge(iso);
  return rel ? `${abs} (${rel})` : abs;
}

export function getStatusLabel(meta: MetaResponse, status: string): string {
  return meta.status_labels[status] ?? status;
}

export function getActionLabel(meta: MetaResponse, action: string): string {
  return meta.action_labels[action] ?? action;
}

export function getConflictLabel(meta: MetaResponse, conflictType: string): string {
  return meta.conflict_labels[conflictType] ?? conflictType;
}

export function getStatusStyle(status: string): {
  textClass: string;
  borderClass: string;
  bgClass: string;
  strike?: boolean;
} {
  switch (status) {
    case "CURRENT":
      return {
        textClass: "text-status-current",
        borderClass: "border-status-current",
        bgClass: "bg-surface",
      };
    case "HISTORICAL":
      return {
        textClass: "text-status-historical-ink",
        borderClass: "border-status-historical",
        bgClass: "bg-surface",
        strike: true,
      };
    case "QUARANTINED":
      return {
        textClass: "text-ink",
        borderClass: "border-ink/40",
        bgClass: "bg-status-quarantined",
      };
    case "REJECTED":
    case "REPLACED":
      return {
        textClass: "text-status-rejected",
        borderClass: "border-status-rejected",
        bgClass: "bg-surface",
      };
    case "SCOPED":
      return {
        textClass: "text-status-scoped-ink",
        borderClass: "border-status-scoped",
        bgClass: "bg-surface",
      };
    case "NEEDS_RECHECK":
      return {
        textClass: "text-ink",
        borderClass: "border-status-current",
        bgClass: "bg-surface",
      };
    default:
      return {
        textClass: "text-ink-2",
        borderClass: "border-rule",
        bgClass: "bg-surface",
      };
  }
}
