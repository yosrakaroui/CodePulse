import { createFileRoute } from "@tanstack/react-router";
import { FileText, Loader2 } from "lucide-react";
import { useState } from "react";

import { useActiveProject, useDashboardHistory, useProjectAnalyses } from "@/api/hooks";
import type { AnalysisStatus } from "@/api/types";
import { EmptyBlock, ErrorBlock, LoadingBlock, StatusPill } from "@/components/common/AsyncState";
import { ReportButtons } from "@/components/dashboard/DashboardBits";
import { meta } from "@/components/layout/SectionPage";
import { formatDate, formatDuration } from "@/lib/format";

export const Route = createFileRoute("/_authenticated/reports")({
  head: () => meta("Reports", "Rapports JSON, HTML et PDF des analyses terminées, et historique."),
  component: ReportsPage,
});

const statusOptions: { value: "" | AnalysisStatus; label: string }[] = [
  { value: "", label: "Tous les statuts" },
  { value: "completed", label: "Terminées" },
  { value: "failed", label: "Échouées" },
  { value: "running", label: "En cours" },
  { value: "pending", label: "En attente" },
];

function ReportsPage() {
  const { project } = useActiveProject();
  const analyses = useProjectAnalyses(project?.id);
  const [status, setStatus] = useState<"" | AnalysisStatus>("");
  const [page, setPage] = useState(1);
  const history = useDashboardHistory({ page, ...(status ? { status } : {}) }, true);

  const completed = (analyses.data ?? []).filter((analysis) => analysis.status === "completed");
  const latestCompleted = completed[0] ?? null;
  const totalPages = Math.max(1, Math.ceil((history.data?.count ?? 0) / 20));

  return (
    <div className="space-y-4 p-5" data-testid="reports-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <FileText className="size-5 text-primary" /> Reports
          </h1>
          <p className="text-muted-foreground">
            Téléchargements authentifiés (Bearer) et historique réel des analyses.
          </p>
        </div>
        <div className="text-right text-[11px] text-muted-foreground">
          <div>{project ? `Projet : ${project.name}` : "Aucun projet sélectionné"}</div>
          <div>
            {completed.length} analyse{completed.length > 1 ? "s" : ""} terminée
            {completed.length > 1 ? "s" : ""}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-cyan/30 bg-cyan/5 px-3 py-2 text-[11.5px] text-muted-foreground">
        Les rapports incluent la section « limites de l'analyse ». Ils ne sont générés que pour les
        analyses terminées ; un rapport demandé trop tôt renvoie HTTP 409.
        {latestCompleted && (
          <span className="text-foreground">
            {" "}
            Dernier rapport disponible : {formatDate(latestCompleted.completed_at)}.
          </span>
        )}
      </div>

      <div className="surface overflow-hidden">
        <div className="border-b px-4 py-3 font-semibold">Analyses du projet</div>
        {!project ? (
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez un projet pour générer des rapports."
          />
        ) : analyses.isLoading ? (
          <LoadingBlock />
        ) : analyses.isError ? (
          <ErrorBlock error={analyses.error} onRetry={() => void analyses.refetch()} />
        ) : (analyses.data ?? []).length === 0 ? (
          <EmptyBlock
            title="Aucune analyse"
            description="Lancez une analyse depuis le dashboard."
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
                {(analyses.data ?? []).map((analysis) => (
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

      <div className="surface overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-3">
          <div className="mr-auto font-semibold">Historique des analyses</div>
          <select
            aria-label="Filtrer par statut"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as "" | AnalysisStatus);
              setPage(1);
            }}
            className="h-8 rounded-lg border bg-card px-2 text-[12px]"
          >
            {statusOptions.map((option) => (
              <option key={option.value || "all"} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        {history.isLoading ? (
          <div className="flex items-center justify-center gap-2 p-8 text-[12px] text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Chargement…
          </div>
        ) : history.isError ? (
          <ErrorBlock error={history.error} onRetry={() => void history.refetch()} />
        ) : (history.data?.results ?? []).length === 0 ? (
          <EmptyBlock
            title="Aucune exécution"
            description="L'historique se remplit après chaque analyse."
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-[11.5px]">
                <thead className="text-muted-foreground">
                  <tr className="border-b text-left">
                    <th className="px-4 py-2 font-normal">Date</th>
                    <th className="font-normal">Projet</th>
                    <th className="font-normal">Statut</th>
                    <th className="font-normal">Findings</th>
                    <th className="font-normal">Fichiers</th>
                    <th className="font-normal">Durée</th>
                    <th className="font-normal">Rapports</th>
                  </tr>
                </thead>
                <tbody>
                  {(history.data?.results ?? []).map((run) => (
                    <tr key={run.id} className="border-b last:border-0">
                      <td className="px-4 py-2">{formatDate(run.created_at)}</td>
                      <td className="max-w-[220px] truncate">{run.project_name}</td>
                      <td>
                        <StatusPill status={run.status} />
                      </td>
                      <td>{run.findings_count}</td>
                      <td>{run.files_scanned}</td>
                      <td>{formatDuration(run.duration_ms)}</td>
                      <td className="py-1">
                        {run.status === "completed" ? (
                          <ReportButtons analysisId={run.id} />
                        ) : run.status === "failed" ? (
                          <span className="text-[10.5px] text-critical">
                            {run.error || "Échec"}
                          </span>
                        ) : (
                          <span className="text-[10.5px] text-muted-foreground">En cours</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t px-4 py-2 text-[11.5px] text-muted-foreground">
              <span>
                {history.data?.count ?? 0} exécution{(history.data?.count ?? 0) > 1 ? "s" : ""}
              </span>
              <div className="flex items-center gap-2">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                  className="rounded border bg-card px-2 py-1 disabled:opacity-40"
                >
                  Précédent
                </button>
                <span>
                  Page {page} / {totalPages}
                </span>
                <button
                  disabled={page >= totalPages}
                  onClick={() => setPage((value) => value + 1)}
                  className="rounded border bg-card px-2 py-1 disabled:opacity-40"
                >
                  Suivant
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
