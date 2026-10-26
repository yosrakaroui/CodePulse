import { createFileRoute } from "@tanstack/react-router";
import { AlertTriangle, Bot, FileArchive, GitBranch, Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  useActiveProject,
  useAssistantStatus,
  useDashboardOverview,
  useProjectDashboard,
  useTestRuns,
} from "@/api/hooks";
import { queryKeys } from "@/api/queryKeys";
import { isProjectImporting } from "@/api/projects";
import { EmptyBlock, ErrorBlock, LoadingBlock, StatusPill } from "@/components/common/AsyncState";
import {
  AnalysisHistory,
  HealthRing,
  IssuesTable,
  MetricCards,
  PipelineCard,
  QualityTrend,
} from "@/components/dashboard/DashboardBits";
import { RunAnalysisDialog } from "@/components/dashboard/RunAnalysisDialog";
import { ProjectExplorer } from "@/components/workspace/ProjectExplorer";
import { CodeEditor } from "@/components/workspace/CodeEditor";
import { AssistantPanel } from "@/components/workspace/AssistantPanel";
import { formatDate } from "@/lib/format";
import { useUiStore } from "@/store/ui";
import { useWorkspace } from "@/store/workspace";

export const Route = createFileRoute("/_authenticated/")({
  head: () => ({
    meta: [
      { title: "Dashboard · CodePulse AI" },
      {
        name: "description",
        content: "Analyse réelle de la qualité, de la sécurité et de la fiabilité de vos projets.",
      },
      { property: "og:title", content: "Dashboard · CodePulse AI" },
      {
        property: "og:description",
        content: "Analyse réelle de la qualité, de la sécurité et de la fiabilité de vos projets.",
      },
    ],
  }),
  component: Dashboard,
});

function Dashboard() {
  const { assistantOpen, setAssistantOpen } = useWorkspace();
  const {
    project,
    isLoading: projectsLoading,
    isError: projectsError,
    error: projectsErrorValue,
    refetch,
  } = useActiveProject();
  const overview = useDashboardOverview();
  const projectDashboard = useProjectDashboard(project?.id);
  const testRuns = useTestRuns(project?.id);
  const assistant = useAssistantStatus();
  const assistantOn = assistant.data?.configured === true;
  const openImport = useUiStore((state) => state.openImport);
  const queryClient = useQueryClient();
  const latestRunId = projectDashboard.data?.latest_completed_run?.id;
  const previousRunId = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (latestRunId && previousRunId.current && latestRunId !== previousRunId.current && project) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.findingsBase(project.id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
      void queryClient.invalidateQueries({ queryKey: queryKeys.historyBase });
    }
    previousRunId.current = latestRunId;
  }, [latestRunId, project, queryClient]);

  if (projectsLoading) {
    return <LoadingBlock label="Chargement de vos projets…" className="min-h-[60vh]" />;
  }

  if (projectsError) {
    return (
      <ErrorBlock
        error={projectsErrorValue}
        onRetry={() => void refetch()}
        className="min-h-[60vh]"
      />
    );
  }

  if (!project) {
    return (
      <div className="space-y-4 p-5">
        <div>
          <h1 className="text-[24px] font-semibold">Dashboard</h1>
          <p className="text-muted-foreground">
            Aucun projet : importez une archive ou un dépôt Git pour démarrer.
          </p>
        </div>
        <div className="surface">
          <EmptyBlock
            title="Votre espace est vide"
            description="Le backend analyse uniquement les fichiers importés. Créez un premier projet via une archive ZIP ou un dépôt Git public."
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
                  className="flex items-center gap-2 rounded-md border bg-card px-3 py-2 text-[12px]"
                >
                  <GitBranch className="size-4" /> Importer un dépôt Git
                </button>
              </div>
            }
          />
        </div>
      </div>
    );
  }

  const latestRun = projectDashboard.data?.latest_completed_run;
  const activeRun = projectDashboard.data?.active_run;
  const latestTestRun = testRuns.data?.find((run) => run.status === "completed");
  const analyzed = overview.data?.projects.analyzed ?? 0;
  const totalProjects = overview.data?.projects.total ?? 0;
  const coverage = totalProjects > 0 ? Math.round((analyzed / totalProjects) * 100) : 0;

  return (
    <div className="space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-4">
        <div className="mr-auto min-w-0">
          <h1 className="text-[24px] font-semibold">Dashboard</h1>
          <p className="truncate text-muted-foreground">
            {project.name}
            {project.description ? ` · ${project.description}` : ""}
          </p>
        </div>
        {overview.isLoading ? (
          <div className="surface flex items-center gap-3 px-3 py-2 text-[12px] text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Synthèse…
          </div>
        ) : overview.isError ? (
          <div className="surface flex items-center gap-3 px-3 py-2 text-[12px] text-critical">
            <AlertTriangle className="size-4" /> Synthèse indisponible
          </div>
        ) : (
          <div
            className="surface flex items-center gap-3 px-3 py-2"
            title="Projets ayant au moins une analyse terminée"
          >
            <HealthRing value={coverage} />
            <div>
              <div className="text-[12px]">Analyse coverage</div>
              <div className="font-medium">
                {analyzed} / {totalProjects} projet{totalProjects > 1 ? "s" : ""}
              </div>
              <div className="text-[10.5px] text-muted-foreground">
                Basé sur les analyses terminées
              </div>
            </div>
          </div>
        )}
        <RunAnalysisDialog />
      </div>

      {isProjectImporting(project.import_status) && (
        <div className="flex items-center gap-2 rounded-lg border border-cyan/40 bg-cyan/10 px-3 py-2 text-[12px] text-cyan">
          <Loader2 className="size-4 animate-spin" /> Import du projet en cours —{" "}
          {project.files_count} fichiers déjà disponibles.
        </div>
      )}
      {project.import_status === "failed" && (
        <div className="flex items-center gap-2 rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-[12px] text-critical">
          <AlertTriangle className="size-4" /> Import échoué :{" "}
          {project.import_error || "raison inconnue"}
          <button
            onClick={() => openImport("zip")}
            className="ml-auto rounded border bg-card px-2 py-1 text-foreground"
          >
            Réessayer
          </button>
        </div>
      )}
      {activeRun && (
        <div
          className="flex flex-wrap items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-[12px]"
          data-testid="active-analysis-banner"
        >
          <Loader2 className="size-4 animate-spin text-cyan" />
          Analyse {activeRun.status === "pending" ? "en attente" : "en cours"} ·{" "}
          {activeRun.project_name}
          <StatusPill status={activeRun.status} />
          <span className="text-[11px] text-muted-foreground">
            La page se rafraîchit automatiquement.
          </span>
        </div>
      )}

      <MetricCards
        dashboard={projectDashboard.data}
        testRun={latestTestRun}
        isLoading={projectDashboard.isLoading}
      />

      {projectDashboard.isError && (
        <div className="surface">
          <ErrorBlock
            error={projectDashboard.error}
            onRetry={() => void projectDashboard.refetch()}
          />
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[1fr_30%]">
        <div className="min-w-0 space-y-4">
          <div className="surface flex h-[620px] overflow-hidden">
            <ProjectExplorer />
            <CodeEditor />
          </div>
          <IssuesTable />
          <AnalysisHistory />
        </div>
        <div className="flex min-w-0 flex-col gap-4">
          {assistantOpen ? (
            <div className="h-[420px] xl:h-auto xl:flex-1">
              <AssistantPanel />
            </div>
          ) : (
            <button
              onClick={() => setAssistantOpen(true)}
              className="surface flex items-center justify-center gap-2 p-4 text-muted-foreground hover:text-foreground"
            >
              <Bot className="size-4" />
              {assistant.isLoading
                ? "AI Assistant — vérification…"
                : assistantOn
                  ? "AI Assistant configuré — ouvrir"
                  : "AI Assistant non configuré — voir l'état"}
            </button>
          )}
          <div className="surface p-4 text-[11.5px] text-muted-foreground">
            <div className="mb-1 font-semibold text-foreground">Dernière analyse</div>
            {latestRun ? (
              <>
                <div>{formatDate(latestRun.completed_at)}</div>
                <div>
                  {latestRun.findings_count} findings · {latestRun.files_scanned} fichiers
                </div>
                {latestRun.truncated && <div className="text-warning">Résultats tronqués</div>}
              </>
            ) : (
              <div>Aucune analyse terminée pour ce projet.</div>
            )}
          </div>
          <PipelineCard />
        </div>
      </div>

      <QualityTrend overview={overview.data} />
      {overview.isError && (
        <div className="surface">
          <ErrorBlock error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      )}
    </div>
  );
}
