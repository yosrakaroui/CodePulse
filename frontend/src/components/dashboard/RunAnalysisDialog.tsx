import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, Play, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import {
  useActiveProject,
  useAnalysis,
  useAnalysisCapabilities,
  useCreateAnalysis,
  useProjectDashboard,
} from "@/api/hooks";
import {
  analyzerStatusEntries,
  defaultAnalyzerSelection,
  isAnalysisActive,
  selectableAnalyzers,
} from "@/api/analyses";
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

const analyzerStateLabels: Record<string, string> = {
  completed: "Terminé",
  failed: "Échec",
  skipped: "Ignoré",
  unavailable: "Indisponible",
};

export function RunAnalysisDialog() {
  const [open, setOpen] = useState(false);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const [selectedAnalyzers, setSelectedAnalyzers] = useState<string[]>([]);
  const { project } = useActiveProject();
  const projectDashboard = useProjectDashboard(project?.id);
  const capabilities = useAnalysisCapabilities();
  const create = useCreateAnalysis();
  const activeRun = projectDashboard.data?.active_run;
  const pollingId = analysisId ?? activeRun?.id ?? null;
  const analysis = useAnalysis(pollingId);
  const availableAnalyzers = selectableAnalyzers(capabilities.data);

  const importPending =
    project?.import_status === "pending" || project?.import_status === "running";
  const analysisRunning =
    Boolean(activeRun) || Boolean(analysis.data && isAnalysisActive(analysis.data.status));
  const disabled =
    !project ||
    importPending ||
    analysisRunning ||
    capabilities.isLoading ||
    capabilities.isError ||
    availableAnalyzers.length === 0 ||
    selectedAnalyzers.length === 0;

  useEffect(() => {
    if (!analysis.data) return;
    if (analysis.data.status === "completed") {
      toast.success(`Analyse terminée : ${analysis.data.findings_count} findings.`);
    } else if (analysis.data.status === "failed") {
      toast.error(analysis.data.error || "L'analyse a échoué.");
    }
  }, [analysis.data]);

  useEffect(() => {
    setAnalysisId(null);
  }, [project?.id]);

  useEffect(() => {
    if (!open || !capabilities.data) return;
    setSelectedAnalyzers(defaultAnalyzerSelection(capabilities.data));
  }, [capabilities.data, open]);

  const toggleAnalyzer = (name: string) => {
    setSelectedAnalyzers((current) =>
      current.includes(name) ? current.filter((item) => item !== name) : [...current, name],
    );
  };

  const start = async () => {
    if (!project) return;
    try {
      const run = await create.mutateAsync({
        projectId: project.id,
        analyzers: selectedAnalyzers,
      });
      setAnalysisId(run.id);
      toast.success("Analyse lancée (202). Suivi en cours…");
    } catch (error) {
      toast.error(friendlyApiError(error));
    }
  };

  const status = analysis.data?.status ?? activeRun?.status;
  const progress = analysis.data ?? null;
  const analyzerLabels = new Map(
    (capabilities.data?.analyzers ?? []).map((analyzer) => [analyzer.name, analyzer.label]),
  );
  const executionNote =
    typeof capabilities.data?.execution?.["note"] === "string"
      ? capabilities.data.execution["note"]
      : null;
  const sourceEgress = capabilities.data?.execution?.["source_egress"] === true;
  const runAnalyzerStatuses = analyzerStatusEntries(progress?.analyzer_status);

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
              Le backend analyse les fichiers importés sans exécuter le code du projet. Les
              analyseurs sandbox s'exécutent dans un conteneur Docker isolé.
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
              <div className="flex flex-wrap items-center gap-2 text-[11.5px] font-medium text-muted-foreground">
                <span>Sélectionnez les analyseurs à exécuter</span>
                <span className="rounded-full bg-muted px-2 py-0.5 text-[10px]">
                  {selectedAnalyzers.length}/{availableAnalyzers.length} disponibles
                </span>
              </div>
              {availableAnalyzers.length === 0 && (
                <div className="text-[11px] text-warning">
                  Aucun analyseur disponible sur cette instance.
                </div>
              )}
              <div className="max-h-[220px] space-y-1.5 overflow-y-auto">
                {(capabilities.data?.analyzers ?? []).map((analyzer) => (
                  <div
                    key={analyzer.name}
                    className={cn(
                      "flex items-start gap-2 rounded-lg border px-3 py-2",
                      (!analyzer.enabled || !analyzer.available) && "opacity-60",
                    )}
                  >
                    {analyzer.enabled && analyzer.available ? (
                      <input
                        type="checkbox"
                        data-testid={`analyzer-checkbox-${analyzer.name}`}
                        aria-label={`Exécuter ${analyzer.label}`}
                        checked={selectedAnalyzers.includes(analyzer.name)}
                        onChange={() => toggleAnalyzer(analyzer.name)}
                        className="mt-0.5 size-4 shrink-0 accent-[var(--primary)]"
                      />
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
                        {analyzer.sandboxed && (
                          <span className="flex items-center gap-1 text-[10px] text-cyan">
                            <ShieldCheck className="size-3" /> sandbox Docker
                          </span>
                        )}
                        {analyzer.executes_project_code && (
                          <span className="flex items-center gap-1 text-[10px] text-warning">
                            <ShieldAlert className="size-3" />
                            {analyzer.sandboxed ? "exécute du code en sandbox" : "exécute du code"}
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
              {executionNote && (
                <p className="flex items-start gap-1.5 text-[10.5px] text-muted-foreground">
                  <ShieldCheck className="mt-0.5 size-3 shrink-0 text-cyan" />
                  <span>{executionNote}</span>
                </p>
              )}
              {sourceEgress && (
                <p className="flex items-start gap-1.5 text-[10.5px] text-warning">
                  <ShieldAlert className="mt-0.5 size-3 shrink-0" />
                  <span>Les sources filtrées sont envoyées au serveur SonarQube configuré.</span>
                </p>
              )}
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
              {runAnalyzerStatuses.length > 0 && (
                <div
                  className="mt-2 space-y-1.5 border-t border-primary/20 pt-2"
                  data-testid="analysis-analyzer-statuses"
                >
                  <div className="text-[10.5px] font-medium text-muted-foreground">
                    Statut par analyseur
                  </div>
                  {runAnalyzerStatuses.map(({ name, status: analyzerStatus }) => (
                    <div key={name} className="text-[11px]">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="font-medium">{analyzerLabels.get(name) ?? name}</span>
                        <StatusPill
                          status={analyzerStatus.status}
                          label={
                            analyzerStateLabels[analyzerStatus.status] ?? analyzerStatus.status
                          }
                        />
                        {analyzerStatus.sandboxed && (
                          <span className="flex items-center gap-1 text-[10px] text-cyan">
                            <ShieldCheck className="size-3" /> sandbox
                          </span>
                        )}
                        {typeof analyzerStatus.findings === "number" && (
                          <span className="text-muted-foreground">
                            {analyzerStatus.findings} findings
                          </span>
                        )}
                        {typeof analyzerStatus.duration_ms === "number" &&
                          analyzerStatus.duration_ms > 0 && (
                            <span className="text-muted-foreground">
                              {formatDuration(analyzerStatus.duration_ms)}
                            </span>
                          )}
                        {analyzerStatus.reason && (
                          <span className="text-warning">{analyzerStatus.reason}</span>
                        )}
                      </div>
                      {analyzerStatus.scanner && (
                        <div className="mt-0.5 text-[10px] text-muted-foreground">
                          Scanner :{" "}
                          {analyzerStateLabels[analyzerStatus.scanner.status] ??
                            analyzerStatus.scanner.status}
                          {analyzerStatus.scanner.source_egress
                            ? " · sources envoyées au serveur SonarQube"
                            : ""}
                          {analyzerStatus.scanner.reason
                            ? ` · ${analyzerStatus.scanner.reason}`
                            : ""}
                        </div>
                      )}
                      {analyzerStatus.truncated && (
                        <div className="text-[10px] text-warning">
                          Sortie tronquée pour cet analyseur.
                        </div>
                      )}
                    </div>
                  ))}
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
