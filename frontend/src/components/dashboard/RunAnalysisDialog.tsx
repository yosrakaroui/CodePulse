import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, Play, ShieldAlert, XCircle } from "lucide-react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import {
  useActiveProject,
  useAnalysis,
  useAnalysisCapabilities,
  useCreateAnalysis,
  useProjectDashboard,
} from "@/api/hooks";
import { isAnalysisActive } from "@/api/analyses";
import { ErrorBlock, LoadingBlock, StatusPill } from "@/components/common/AsyncState";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

const statusLabels: Record<string, string> = {
  pending: "En attente",
  running: "Analyse en cours",
  completed: "Analyse terminée",
  failed: "Analyse échouée",
};

export function RunAnalysisDialog() {
  const [open, setOpen] = useState(false);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const { project } = useActiveProject();
  const projectDashboard = useProjectDashboard(project?.id);
  const capabilities = useAnalysisCapabilities();
  const create = useCreateAnalysis();
  const activeRun = projectDashboard.data?.active_run;
  const pollingId = analysisId ?? activeRun?.id ?? null;
  const analysis = useAnalysis(pollingId);

  const importPending =
    project?.import_status === "pending" || project?.import_status === "running";
  const analysisRunning =
    Boolean(activeRun) || Boolean(analysis.data && isAnalysisActive(analysis.data.status));
  const disabled =
    !project || importPending || analysisRunning || capabilities.isLoading || capabilities.isError;

  useEffect(() => {
    if (!analysis.data) return;
    if (analysis.data.status === "completed") {
      toast.success(`Analyse terminée : ${analysis.data.findings_count} findings.`);
      setAnalysisId(null);
    } else if (analysis.data.status === "failed") {
      toast.error(analysis.data.error || "L'analyse a échoué.");
      setAnalysisId(null);
    }
  }, [analysis.data]);

  const start = async () => {
    if (!project) return;
    try {
      const run = await create.mutateAsync(project.id);
      setAnalysisId(run.id);
      toast.success("Analyse lancée (202). Suivi en cours…");
    } catch (error) {
      toast.error(friendlyApiError(error));
    }
  };

  const status = analysis.data?.status ?? activeRun?.status;
  const progress = analysis.data ?? null;

  return (
    <>
      <div className="flex flex-col items-end gap-1">
        <button
          data-testid="run-analysis-open"
          onClick={() => setOpen(true)}
          disabled={!project}
          className="flex items-center gap-2.5 rounded-lg bg-gradient-primary px-4 py-2.5 text-[12.5px] font-medium text-primary-foreground shadow-glow disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Play className="size-4 fill-current" /> Run New Analysis
        </button>
        {!project && (
          <span className="text-[10.5px] text-muted-foreground">
            Importez un projet pour lancer une analyse.
          </span>
        )}
        {project && analysisRunning && (
          <span className="text-[10.5px] text-cyan">Une analyse est déjà en cours.</span>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent data-testid="run-analysis-dialog" className="sm:max-w-[560px]">
          <DialogHeader>
            <DialogTitle>Lancer une analyse</DialogTitle>
            <DialogDescription>
              Le backend analyse les fichiers importés sans exécuter le code du projet.
            </DialogDescription>
          </DialogHeader>

          <div className="rounded-lg border bg-card px-3 py-2 text-[12px]">
            <div className="font-medium">{project?.name ?? "Aucun projet"}</div>
            <div className="text-[11px] text-muted-foreground">
              {project
                ? `${project.files_count} fichiers · source ${project.source_type}`
                : "Importez un projet depuis la barre latérale."}
            </div>
          </div>

          {capabilities.isLoading ? (
            <LoadingBlock label="Chargement des analyseurs…" />
          ) : capabilities.isError ? (
            <ErrorBlock error={capabilities.error} onRetry={() => void capabilities.refetch()} />
          ) : (
            <div className="space-y-2">
              <div className="text-[11.5px] font-medium text-muted-foreground">
                Analyseurs activés côté backend (la sélection n'est pas modifiable)
              </div>
              <div className="max-h-[220px] space-y-1.5 overflow-y-auto">
                {(capabilities.data?.analyzers ?? []).map((analyzer) => (
                  <div
                    key={analyzer.name}
                    className={cn(
                      "flex items-start gap-2 rounded-lg border px-3 py-2",
                      !analyzer.enabled && "opacity-60",
                    )}
                  >
                    {analyzer.enabled && analyzer.available ? (
                      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
                    ) : (
                      <XCircle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2 text-[12px]">
                        <span className="font-medium">{analyzer.label}</span>
                        <StatusPill
                          status={analyzer.enabled && analyzer.available ? "completed" : "failed"}
                          label={
                            analyzer.enabled
                              ? analyzer.available
                                ? "Actif"
                                : "Indisponible"
                              : "Désactivé"
                          }
                        />
                        {analyzer.executes_project_code && (
                          <span className="flex items-center gap-1 text-[10px] text-warning">
                            <ShieldAlert className="size-3" /> exécute du code
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-muted-foreground">
                        {analyzer.description}
                      </div>
                      {!analyzer.available && analyzer.reason && (
                        <div className="text-[10.5px] text-warning">{analyzer.reason}</div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
              <p className="text-[10.5px] text-muted-foreground">{capabilities.data?.disclaimer}</p>
            </div>
          )}

          {(analysisId || analysisRunning) && (
            <div
              className="rounded-lg border border-primary/30 bg-primary/5 p-3 text-[12px]"
              data-testid="analysis-progress"
            >
              <div className="flex items-center gap-2 font-medium">
                {status && isAnalysisActive(status) ? (
                  <Loader2 className="size-4 animate-spin text-cyan" />
                ) : (
                  <CheckCircle2 className="size-4 text-success" />
                )}
                {status ? (statusLabels[status] ?? status) : "Suivi de l'analyse"}
                {status && <StatusPill status={status} label={statusLabels[status] ?? status} />}
              </div>
              <div className="mt-1 grid grid-cols-2 gap-2 text-[11px] text-muted-foreground">
                <span>
                  Fichiers analysés : {progress?.files_scanned ?? activeRun?.files_scanned ?? 0}
                </span>
                <span>Findings : {progress?.findings_count ?? activeRun?.findings_count ?? 0}</span>
                <span>Durée : {formatDuration(progress?.duration_ms)}</span>
                <span>État : {status ? (statusLabels[status] ?? status) : "chargement…"}</span>
              </div>
              {progress?.error && (
                <div className="mt-1 text-[11px] text-critical">{progress.error}</div>
              )}
              {progress?.truncated && (
                <div className="mt-1 text-[11px] text-warning">
                  Résultats tronqués par les limites du backend.
                </div>
              )}
            </div>
          )}

          <DialogFooter>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-md border bg-card px-4 py-2 text-[12px]"
            >
              Fermer
            </button>
            <button
              type="button"
              data-testid="run-analysis-submit"
              onClick={() => void start()}
              disabled={disabled || create.isPending}
              className="flex items-center gap-2 rounded-md bg-gradient-primary px-4 py-2 text-[12px] font-medium text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
            >
              {(create.isPending || analysisRunning) && (
                <Loader2 className="size-3.5 animate-spin" />
              )}
              {analysisRunning ? "Analyse en cours" : "Start analysis"}
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
