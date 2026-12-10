import { AlertTriangle, Inbox, Loader2, RefreshCw } from "lucide-react";

import { ApiError, friendlyApiError } from "@/api/errors";
import { cn } from "@/lib/utils";

export function LoadingBlock({
  label = "Chargement…",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-32 items-center justify-center gap-2 p-6 text-[12.5px] text-muted-foreground",
        className,
      )}
    >
      <Loader2 className="size-4 animate-spin" /> {label}
    </div>
  );
}

export function ErrorBlock({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const requestId = error instanceof ApiError ? error.requestId : null;
  return (
    <div
      role="alert"
      aria-live="polite"
      className={cn("flex flex-col items-center gap-3 p-6 text-center text-[12.5px]", className)}
    >
      <AlertTriangle className="size-6 text-critical" />
      <div>
        <div className="font-medium text-foreground">Impossible de charger les données</div>
        <div className="mt-1 text-muted-foreground">{friendlyApiError(error)}</div>
        {requestId && requestId !== "-" && (
          <div className="mt-1 font-mono text-[10.5px] text-muted-foreground/70">
            request_id: {requestId}
          </div>
        )}
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="flex items-center gap-1.5 rounded-md border bg-card px-3 py-1.5 text-[12px] hover:border-primary"
        >
          <RefreshCw className="size-3.5" /> Réessayer
        </button>
      )}
    </div>
  );
}

export function EmptyBlock({
  title,
  description,
  action,
  className,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-32 flex-col items-center justify-center gap-2 p-6 text-center",
        className,
      )}
    >
      <Inbox className="size-6 text-muted-foreground" />
      <div className="text-[13px] font-medium">{title}</div>
      {description && <p className="max-w-md text-[12px] text-muted-foreground">{description}</p>}
      {action}
    </div>
  );
}

const tones: Record<string, string> = {
  pending: "bg-warning/15 text-warning",
  running: "bg-cyan/15 text-cyan",
  importing: "bg-cyan/15 text-cyan",
  completed: "bg-success/15 text-success",
  failed: "bg-critical/15 text-critical",
  anonymous: "bg-muted text-muted-foreground",
  ok: "bg-success/15 text-success",
  error: "bg-critical/15 text-critical",
};

export function StatusPill({ status, label }: { status: string; label?: string | undefined }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] capitalize",
        tones[status] ?? "bg-muted text-muted-foreground",
      )}
    >
      {label ?? status}
    </span>
  );
}
