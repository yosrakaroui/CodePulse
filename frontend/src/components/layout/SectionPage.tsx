import { keepPreviousData, useQueries } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertTriangle, FileArchive, Loader2, Star } from "lucide-react";
import { useMemo, useState } from "react";

import { listFindings } from "@/api/findings";
import { useActiveProject, useProjectDashboard } from "@/api/hooks";
import { queryKeys } from "@/api/queryKeys";
import type { Finding, FindingCategory } from "@/api/types";
import { EmptyBlock, ErrorBlock } from "@/components/common/AsyncState";
import {
  FindingFavoriteButton,
  FindingFiltersBar,
  SeverityBadge,
  categoryLabels,
  emptyFindingFilters,
  type FindingFilterState,
} from "@/components/findings/FindingBits";
import { useUiStore } from "@/store/ui";
import { useWorkspace } from "@/store/workspace";
import { formatDate } from "@/lib/format";

const severityRank: Record<Finding["severity"], number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};

const confidenceLabels: Record<Finding["confidence"], string> = {
  high: "confiance élevée",
  medium: "confiance moyenne",
  low: "confiance faible",
};

export function SectionPage({
  title,
  subtitle,
  categories,
}: {
  title: string;
  subtitle: string;
  categories: FindingCategory[];
}) {
  const { project } = useActiveProject();
  const projectDashboard = useProjectDashboard(project?.id);
  const [filters, setFilters] = useState<FindingFilterState>(emptyFindingFilters);
  const openFile = useWorkspace((state) => state.openFile);
  const openImport = useUiStore((state) => state.openImport);

  const activeCategories = filters.category ? [filters.category] : categories;
  const queries = useQueries({
    queries: activeCategories.map((category) => ({
      queryKey: queryKeys.findings(project?.id ?? "", {
        ...filters,
        category,
        page_size: 100,
      }),
      queryFn: () =>
        listFindings(project?.id as string, {
          severity: filters.severity || null,
          category,
          q: filters.q || null,
          favorites: filters.favorites,
          include_history: filters.includeHistory,
          page_size: 100,
        }),
      enabled: Boolean(project?.id),
      placeholderData: keepPreviousData,
    })),
  });

  const isLoading = queries.some((query) => query.isLoading);
  const failed = queries.find((query) => query.isError);
  const total = queries.reduce((sum, query) => sum + (query.data?.count ?? 0), 0);
  const truncated = queries.some((query) => Boolean(query.data?.next));
  const findings = useMemo(() => {
    const rows = queries.flatMap((query) => query.data?.results ?? []);
    return rows.sort(
      (a, b) =>
        severityRank[a.severity] - severityRank[b.severity] ||
        a.file_path.localeCompare(b.file_path) ||
        (a.line_start ?? 0) - (b.line_start ?? 0),
    );
  }, [queries]);

  const latestRun = projectDashboard.data?.latest_completed_run;
  const importedCategories = categories.map((category) => categoryLabels[category]).join(", ");

  return (
    <div
      className="space-y-4 p-5"
      data-testid={`section-${title.toLowerCase().replace(/\W+/g, "-")}`}
    >
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="text-[22px] font-semibold">{title}</h1>
          <p className="text-muted-foreground">{subtitle}</p>
        </div>
        <div className="text-right text-[11px] text-muted-foreground">
          <div>Catégories backend : {importedCategories}</div>
          <div>
            {latestRun
              ? `Dernière analyse : ${formatDate(latestRun.completed_at)}`
              : "Aucune analyse terminée"}
          </div>
        </div>
      </div>

      {!project ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez un projet puis lancez une analyse pour afficher les findings."
            action={
              <div className="mt-2 flex gap-2">
                <button
                  onClick={() => openImport("zip")}
                  className="flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-[12px] text-primary-foreground"
                >
                  <FileArchive className="size-4" /> Importer un ZIP
                </button>
                <button
                  onClick={() => openImport("git")}
                  className="rounded-md border bg-card px-3 py-2 text-[12px]"
                >
                  Dépôt Git
                </button>
              </div>
            }
          />
        </div>
      ) : (
        <div className="surface overflow-hidden">
          <FindingFiltersBar value={filters} onChange={setFilters} categories={categories} />
          <div className="flex flex-wrap items-center gap-3 border-b px-4 py-2 text-[11.5px] text-muted-foreground">
            <span>{isLoading ? "Chargement…" : `${total} finding${total > 1 ? "s" : ""}`}</span>
            {filters.includeHistory && <span>inclut l'historique des analyses</span>}
            {filters.favorites && (
              <span className="flex items-center gap-1 text-warning">
                <Star className="size-3 fill-current" /> favoris uniquement
              </span>
            )}
            {truncated && (
              <span className="text-warning">
                affichage limité aux 100 premiers résultats par catégorie
              </span>
            )}
          </div>

          {isLoading ? (
            <div className="flex items-center justify-center gap-2 p-8 text-[12.5px] text-muted-foreground">
              <Loader2 className="size-4 animate-spin" /> Chargement des findings…
            </div>
          ) : failed ? (
            <ErrorBlock error={failed.error} onRetry={() => void failed.refetch()} />
          ) : findings.length === 0 ? (
            <EmptyBlock
              title="Aucun finding pour ces critères"
              description={
                latestRun
                  ? "Cette analyse n'a produit aucun finding correspondant aux filtres."
                  : "Lancez une analyse depuis le dashboard pour obtenir des résultats."
              }
            />
          ) : (
            <div className="divide-y">
              {findings.map((finding) => (
                <div
                  key={finding.id}
                  className="flex flex-col gap-2 p-4 md:flex-row md:items-start"
                  data-testid="finding-row"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={finding.severity} />
                      <span className="rounded bg-muted px-2 py-0.5 text-[10px] uppercase tracking-wide text-muted-foreground">
                        {categoryLabels[finding.category]}
                      </span>
                      <span className="text-[11px] text-muted-foreground">
                        {finding.analyzer} · {finding.rule_id} ·{" "}
                        {confidenceLabels[finding.confidence]}
                      </span>
                    </div>
                    <div className="mt-1 font-medium">{finding.title}</div>
                    <p className="text-[12px] text-muted-foreground">{finding.message}</p>
                    {finding.remediation && (
                      <p className="mt-1 flex items-start gap-1 text-[11.5px] text-cyan">
                        <AlertTriangle className="mt-0.5 size-3 shrink-0" /> {finding.remediation}
                      </p>
                    )}
                    {finding.evidence && (
                      <pre className="mt-2 overflow-x-auto rounded border bg-editor px-2 py-1 text-[10.5px] text-muted-foreground">
                        {finding.evidence}
                      </pre>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-3 text-[11.5px]">
                    <span className="max-w-[240px] truncate text-cyan" title={finding.file_path}>
                      {finding.file_path}
                      {finding.line_start ? `:${finding.line_start}` : ""}
                    </span>
                    <FindingFavoriteButton finding={finding} projectId={project.id} />
                    <Link
                      to="/"
                      onClick={() => openFile(finding.file_path)}
                      className="rounded-md border bg-card px-3 py-1 hover:border-primary"
                    >
                      Open
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export const meta = (titleText: string, description: string) => ({
  meta: [
    { title: `${titleText} · CodePulse AI` },
    { name: "description", content: description },
    { property: "og:title", content: `${titleText} · CodePulse AI` },
    { property: "og:description", content: description },
  ],
});
