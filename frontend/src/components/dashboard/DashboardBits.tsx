import { Link } from "@tanstack/react-router";
import {
  ArrowRight,
  ArrowUp,
  ArrowDown,
  Bug,
  Check,
  Download,
  FlaskConical,
  Infinity as InfinityIcon,
  Lightbulb,
  Loader2,
  Shield,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip as ChartTooltip,
  CartesianGrid,
} from "recharts";

import { friendlyApiError } from "@/api/errors";
import { useActiveProject, useDownloadReport, useFindings, useProjectAnalyses } from "@/api/hooks";
import type { DashboardOverview, Finding, ProjectDashboard, TestRun } from "@/api/types";
import type { ReportFormat } from "@/api/reports";
import { EmptyBlock, ErrorBlock, LoadingBlock, StatusPill } from "@/components/common/AsyncState";
import {
  FindingFavoriteButton,
  SeverityBadge,
  categoryLabels,
} from "@/components/findings/FindingBits";
import { formatDate, formatDuration } from "@/lib/format";
import { useWorkspace } from "@/store/workspace";
import { cn } from "@/lib/utils";

export function HealthRing({ value }: { value: number }) {
  const radius = 22;
  const circumference = 2 * Math.PI * radius;
  return (
    <svg viewBox="0 0 52 52" className="size-[52px] -rotate-90">
      <circle cx="26" cy="26" r={radius} className="fill-none stroke-border" strokeWidth="5" />
      <circle
        cx="26"
        cy="26"
        r={radius}
        className="fill-none stroke-success"
        strokeWidth="5"
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - value / 100)}
      />
      <text
        x="26"
        y="30"
        className="rotate-90 fill-foreground text-[12px] font-semibold"
        style={{ transformOrigin: "26px 26px" }}
        textAnchor="middle"
      >
        {value}%
      </text>
    </svg>
  );
}

function Delta({
  value,
  badWhenPositive = true,
}: {
  value: number | null;
  badWhenPositive?: boolean;
}) {
  if (value === null)
    return <span className="text-[11.5px] text-muted-foreground">Pas de comparaison</span>;
  const up = value > 0;
  const good = badWhenPositive ? value < 0 : value > 0;
  return (
    <span
      className={cn(
        "flex items-center gap-0.5 text-[11.5px]",
        good ? "text-success" : value === 0 ? "text-muted-foreground" : "text-critical",
      )}
    >
      {up ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />}
      {value > 0 ? "+" : ""}
      {value}
      <span className="ml-1 font-normal text-muted-foreground">vs analyse précédente</span>
    </span>
  );
}

export function MetricCards({
  dashboard,
  testRun,
  isLoading,
}: {
  dashboard?: ProjectDashboard | undefined;
  testRun?: TestRun | undefined;
  isLoading?: boolean | undefined;
}) {
  const run = dashboard?.latest_completed_run;
  const severity = run?.severity_counts;
  const criticalHigh = (severity?.critical ?? 0) + (severity?.high ?? 0);
  const delta = dashboard?.delta;
  const coverage = testRun?.coverage_percent;

  const cards = [
    {
      label: "Total Findings",
      value: isLoading ? "…" : String(run?.findings_count ?? 0),
      delta: delta?.comparable ? delta.findings : null,
      icon: Bug,
      tone: "text-critical bg-critical/15",
      cta: "View all",
      to: "/analysis/smells",
    },
    {
      label: "Critical + High",
      value: isLoading ? "…" : String(criticalHigh),
      delta: delta?.comparable ? delta.severity.critical + delta.severity.high : null,
      icon: Shield,
      tone: "text-warning bg-warning/15",
      cta: "View security",
      to: "/analysis/security",
    },
    {
      label: "Files Scanned",
      value: isLoading ? "…" : String(run?.files_scanned ?? 0),
      note: run ? `Dernière analyse : ${formatDate(run.completed_at)}` : "Aucune analyse terminée",
      icon: Lightbulb,
      tone: "text-violet bg-violet/20",
      cta: "History",
      to: "/reports",
    },
    {
      label: "Test Coverage",
      value: isLoading ? "…" : coverage === null || coverage === undefined ? "—" : `${coverage}%`,
      note: testRun
        ? `${testRun.passed}/${testRun.total} tests réussis`
        : "Aucune exécution de tests",
      icon: FlaskConical,
      tone: "text-success bg-success/15",
      cta: "View testing",
      to: "/testing",
    },
  ] as const;

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
      {cards.map((card) => (
        <div
          key={card.label}
          className="surface p-3.5"
          data-testid={`metric-${card.label.toLowerCase().replace(/\W+/g, "-")}`}
        >
          <div className="flex gap-3">
            <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg", card.tone)}>
              <card.icon className="size-[18px]" />
            </span>
            <div className="min-w-0">
              <div className="text-[12px] text-foreground/85">{card.label}</div>
              <div className="text-[20px] font-semibold leading-tight">{card.value}</div>
              {"delta" in card ? (
                <Delta value={card.delta ?? null} />
              ) : (
                <div className="truncate text-[11.5px] text-muted-foreground" title={card.note}>
                  {card.note}
                </div>
              )}
            </div>
          </div>
          <Link
            to={card.to}
            className="mt-1 flex items-center justify-end gap-1 text-[11px] text-cyan hover:underline"
          >
            {card.cta} <ArrowRight className="size-3" />
          </Link>
        </div>
      ))}
      <div className="surface p-3.5">
        <div className="flex gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/20 text-primary">
            <InfinityIcon className="size-[18px]" />
          </span>
          <div>
            <div className="text-[12px] text-foreground/85">CI/CD Status</div>
            <div className="text-[18px] font-semibold leading-tight">Disabled</div>
            <div className="text-[11.5px] text-muted-foreground">Module non configuré</div>
          </div>
        </div>
        <Link
          to="/cicd"
          className="mt-1 flex items-center justify-end gap-1 text-[11px] text-cyan hover:underline"
        >
          Details <ArrowRight className="size-3" />
        </Link>
      </div>
    </div>
  );
}

const tableTabs = [
  { key: "", label: "All" },
  { key: "security", label: "Security" },
  { key: "maintainability", label: "Smells" },
  { key: "reliability", label: "Reliability" },
] as const;

export function IssuesTable() {
  const { project } = useActiveProject();
  const [tab, setTab] = useState<string>("");
  const findings = useFindings(project?.id, {
    category: tab ? (tab as Finding["category"]) : null,
    page_size: 7,
  });
  const openFile = useWorkspace((state) => state.openFile);
  const rows = findings.data?.results ?? [];

  return (
    <div className="surface overflow-hidden">
      <div className="flex items-center gap-1 overflow-x-auto border-b px-2">
        {tableTabs.map((item) => (
          <button
            key={item.key || "all"}
            onClick={() => setTab(item.key)}
            className={cn(
              "flex shrink-0 items-center gap-2 px-3 py-3 text-[12px]",
              tab === item.key ? "border-b-2 border-primary font-medium" : "text-muted-foreground",
            )}
          >
            {item.label}
          </button>
        ))}
        <Link
          to="/analysis/security"
          className="ml-auto flex shrink-0 items-center gap-1 px-3 text-[11px] text-cyan"
        >
          View all issues <ArrowRight className="size-3" />
        </Link>
      </div>
      {!project ? (
        <EmptyBlock
          title="Aucun projet sélectionné"
          description="Importez un projet pour afficher ses findings."
        />
      ) : findings.isLoading ? (
        <LoadingBlock />
      ) : findings.isError ? (
        <ErrorBlock error={findings.error} onRetry={() => void findings.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyBlock
          title="Aucun finding"
          description={
            findings.data?.count === 0
              ? "Lancez une analyse ou importez un autre projet."
              : "Aucun résultat pour ce filtre."
          }
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-[11.5px]">
            <thead className="text-muted-foreground">
              <tr className="border-b text-left">
                <th className="px-4 py-2 font-normal">Description</th>
                <th className="font-normal">File</th>
                <th className="font-normal">Line</th>
                <th className="font-normal">Severity</th>
                <th className="font-normal">Favorite</th>
                <th className="font-normal">Action</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((finding) => (
                <tr key={finding.id} className="border-b last:border-0 hover:bg-accent/40">
                  <td className="max-w-[320px] px-4 py-2">
                    <div className="truncate font-medium" title={finding.title}>
                      {finding.title}
                    </div>
                    <div className="truncate text-muted-foreground" title={finding.message}>
                      {categoryLabels[finding.category]} · {finding.analyzer}
                    </div>
                  </td>
                  <td className="max-w-[180px] truncate text-cyan" title={finding.file_path}>
                    {finding.file_path.split("/").pop()}
                  </td>
                  <td>{finding.line_start ?? "—"}</td>
                  <td>
                    <SeverityBadge severity={finding.severity} />
                  </td>
                  <td>
                    <FindingFavoriteButton finding={finding} projectId={project.id} compact />
                  </td>
                  <td>
                    <button
                      onClick={() => openFile(finding.file_path)}
                      className="rounded-md border bg-card px-3 py-1 hover:border-primary"
                    >
                      View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function ReportButtons({ analysisId }: { analysisId: string }) {
  const mutation = useDownloadReport();
  const [active, setActive] = useState<ReportFormat | null>(null);

  const fetchReport = (format: ReportFormat) => {
    setActive(format);
    mutation.mutate(
      { analysisId, format },
      {
        onSuccess: () => toast.success(`Rapport ${format.toUpperCase()} téléchargé.`),
        onError: (error) => toast.error(friendlyApiError(error)),
        onSettled: () => setActive(null),
      },
    );
  };

  return (
    <div className="flex items-center gap-1">
      {(["json", "html", "pdf"] as const).map((format) => (
        <button
          key={format}
          type="button"
          data-testid={`report-${format}-${analysisId}`}
          onClick={() => fetchReport(format)}
          disabled={mutation.isPending}
          className="flex items-center gap-1 rounded border bg-card px-1.5 py-0.5 text-[10px] uppercase hover:border-primary disabled:opacity-50"
          title={`Télécharger le rapport ${format.toUpperCase()}`}
        >
          {active === format ? (
            <Loader2 className="size-2.5 animate-spin" />
          ) : (
            <Download className="size-2.5" />
          )}
          {format}
        </button>
      ))}
    </div>
  );
}

export function AnalysisHistory({ limit = 8 }: { limit?: number }) {
  const { project } = useActiveProject();
  const analyses = useProjectAnalyses(project?.id);
  const rows = (analyses.data ?? []).slice(0, limit);

  return (
    <div className="surface overflow-hidden" data-testid="analysis-history">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <div className="font-semibold">Historique des analyses</div>
        <Link to="/reports" className="text-[11px] text-cyan">
          Rapports <ArrowRight className="inline size-3" />
        </Link>
      </div>
      {!project ? (
        <EmptyBlock title="Aucun projet sélectionné" />
      ) : analyses.isLoading ? (
        <LoadingBlock />
      ) : analyses.isError ? (
        <ErrorBlock error={analyses.error} onRetry={() => void analyses.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyBlock
          title="Aucune analyse"
          description="Lancez une analyse pour alimenter l'historique."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-[11.5px]">
            <thead className="text-muted-foreground">
              <tr className="border-b text-left">
                <th className="px-4 py-2 font-normal">Créée</th>
                <th className="font-normal">Statut</th>
                <th className="font-normal">Findings</th>
                <th className="font-normal">Fichiers</th>
                <th className="font-normal">Durée</th>
                <th className="font-normal">Rapports</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((analysis) => (
                <tr key={analysis.id} className="border-b last:border-0">
                  <td className="px-4 py-2">{formatDate(analysis.created_at)}</td>
                  <td>
                    <StatusPill status={analysis.status} />
                  </td>
                  <td>{analysis.findings_count}</td>
                  <td>{analysis.files_scanned}</td>
                  <td>{formatDuration(analysis.duration_ms)}</td>
                  <td className="py-1">
                    {analysis.status === "completed" ? (
                      <ReportButtons analysisId={analysis.id} />
                    ) : analysis.status === "failed" ? (
                      <span className="text-[10.5px] text-critical" title={analysis.error}>
                        {analysis.error || "Échec"}
                      </span>
                    ) : (
                      <span className="text-[10.5px] text-muted-foreground">
                        Disponible après la fin
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function PipelineCard() {
  return (
    <div className="surface p-4">
      <div className="mb-4 flex justify-between font-semibold">
        CI/CD Pipeline{" "}
        <Link to="/cicd" className="text-[11px] font-normal text-cyan">
          Details →
        </Link>
      </div>
      <div className="flex items-start justify-between opacity-50">
        {["Build", "Test", "Scan", "Deploy"].map((stage, index) => (
          <div key={stage} className="relative flex flex-1 flex-col items-center text-center">
            {index > 0 && (
              <span className="absolute right-1/2 top-2.5 h-px w-full border-t border-dashed border-border" />
            )}
            <span className="relative z-10 grid size-5 place-items-center rounded-full border bg-card text-muted-foreground">
              <Check className="size-3" />
            </span>
            <div className="mt-1.5 text-[11px]">{stage}</div>
            <div className="text-[10px] text-muted-foreground">Non exécuté</div>
          </div>
        ))}
      </div>
      <div className="mt-4 flex items-center gap-2 rounded-lg bg-muted px-3 py-2 text-[11.5px] text-muted-foreground">
        <InfinityIcon className="size-4" /> CI/CD désactivé par défaut : aucun pipeline n'est
        configuré.
        <Link to="/cicd" className="ml-auto rounded-md bg-card px-2.5 py-1 text-foreground">
          En savoir plus
        </Link>
      </div>
    </div>
  );
}

export function QualityTrend({ overview }: { overview?: DashboardOverview | undefined }) {
  const points = overview?.trend.points ?? [];
  return (
    <div className="surface h-72 p-4">
      <div className="mb-2 flex items-center justify-between">
        <div className="font-semibold">Findings observés · {overview?.trend.days ?? 30} jours</div>
        <span className="text-[11px] text-muted-foreground">
          Données réelles, toutes analyses terminées
        </span>
      </div>
      {points.length === 0 ? (
        <EmptyBlock
          title="Pas encore de tendance"
          description="Les points apparaissent après des analyses terminées."
        />
      ) : (
        <ResponsiveContainer width="100%" height="88%">
          <AreaChart data={points}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis dataKey="date" stroke="var(--muted-foreground)" fontSize={11} />
            <YAxis stroke="var(--muted-foreground)" fontSize={11} allowDecimals={false} />
            <ChartTooltip
              contentStyle={{ background: "var(--popover)", border: "1px solid var(--border)" }}
            />
            <Area
              dataKey="findings_observed"
              name="Findings"
              stroke="var(--warning)"
              fill="var(--warning)"
              fillOpacity={0.15}
            />
            <Area
              dataKey="completed_runs"
              name="Analyses"
              stroke="var(--success)"
              fill="var(--success)"
              fillOpacity={0.1}
            />
          </AreaChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
