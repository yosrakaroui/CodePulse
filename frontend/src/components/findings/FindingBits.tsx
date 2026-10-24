import { Search, Star, X } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import { useFavoriteFinding } from "@/api/hooks";
import type { Finding, FindingCategory, Severity } from "@/api/types";
import { Checkbox } from "@/components/ui/checkbox";
import { inputCls } from "@/components/auth/AuthBits";
import { cn } from "@/lib/utils";

export const severityLabels: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export const categoryLabels: Record<FindingCategory, string> = {
  security: "Security",
  secrets: "Secrets",
  quality: "Quality",
  maintainability: "Maintainability",
  reliability: "Reliability",
};

const severityTones: Record<Severity, string> = {
  critical: "bg-critical/20 text-critical",
  high: "bg-critical/15 text-critical",
  medium: "bg-warning/20 text-warning",
  low: "bg-cyan/20 text-cyan",
  info: "bg-success/20 text-success",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={cn("rounded px-2 py-0.5", severityTones[severity])}>
      {severityLabels[severity]}
    </span>
  );
}

export function FindingFavoriteButton({
  finding,
  projectId,
  compact = false,
}: {
  finding: Finding;
  projectId: string | undefined;
  compact?: boolean;
}) {
  const mutation = useFavoriteFinding(projectId);
  const toggle = () => {
    mutation.mutate(
      { findingId: finding.id, favorite: !finding.is_favorite },
      {
        onError: (error) => toast.error(friendlyApiError(error)),
      },
    );
  };
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={mutation.isPending}
      aria-label={finding.is_favorite ? "Remove from favorites" : "Add to favorites"}
      aria-pressed={finding.is_favorite}
      className={cn(
        "rounded p-1 transition hover:bg-accent disabled:opacity-50",
        finding.is_favorite ? "text-warning" : "text-muted-foreground",
        compact && "p-0.5",
      )}
    >
      <Star className={cn("size-4", finding.is_favorite && "fill-current")} />
    </button>
  );
}

export interface FindingFilterState {
  severity: Severity | "";
  category: FindingCategory | "";
  q: string;
  favorites: boolean;
  includeHistory: boolean;
}

export const emptyFindingFilters: FindingFilterState = {
  severity: "",
  category: "",
  q: "",
  favorites: false,
  includeHistory: false,
};

export function FindingFiltersBar({
  value,
  onChange,
  categories,
}: {
  value: FindingFilterState;
  onChange: (next: FindingFilterState) => void;
  categories?: FindingCategory[];
}) {
  const [search, setSearch] = useState(value.q);

  useEffect(() => {
    setSearch(value.q);
  }, [value.q]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (search !== value.q) onChange({ ...value, q: search });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [onChange, search, value]);

  const set = <K extends keyof FindingFilterState>(key: K, next: FindingFilterState[K]) =>
    onChange({ ...value, [key]: next });

  const active =
    value.severity || value.category || value.q || value.favorites || value.includeHistory;

  return (
    <div className="flex flex-wrap items-center gap-2 border-b p-3">
      <div className="relative min-w-[180px] flex-1">
        <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <input
          aria-label="Search findings"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search findings…"
          className={cn(inputCls, "h-8 pl-8 text-[12px]")}
        />
      </div>
      <select
        aria-label="Severity"
        value={value.severity}
        onChange={(event) => set("severity", event.target.value as Severity | "")}
        className="h-8 rounded-lg border bg-card px-2 text-[12px]"
      >
        <option value="">All severities</option>
        {Object.entries(severityLabels).map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <select
        aria-label="Category"
        value={value.category}
        onChange={(event) => set("category", event.target.value as FindingCategory | "")}
        className="h-8 rounded-lg border bg-card px-2 text-[12px]"
      >
        <option value="">All categories</option>
        {(categories ?? (Object.keys(categoryLabels) as FindingCategory[])).map((key) => (
          <option key={key} value={key}>
            {categoryLabels[key]}
          </option>
        ))}
      </select>
      <button
        type="button"
        onClick={() => set("favorites", !value.favorites)}
        aria-pressed={value.favorites}
        className={cn(
          "flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-[12px]",
          value.favorites
            ? "border-warning/60 bg-warning/10 text-warning"
            : "bg-card text-muted-foreground",
        )}
      >
        <Star className={cn("size-3.5", value.favorites && "fill-current")} /> Favorites
      </button>
      <label className="flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
        <Checkbox
          checked={value.includeHistory}
          onCheckedChange={(checked) => set("includeHistory", checked === true)}
        />
        History
      </label>
      {active && (
        <button
          type="button"
          onClick={() => onChange(emptyFindingFilters)}
          className="flex h-8 items-center gap-1 rounded-lg px-2 text-[11.5px] text-primary hover:bg-accent"
        >
          <X className="size-3.5" /> Reset
        </button>
      )}
    </div>
  );
}
