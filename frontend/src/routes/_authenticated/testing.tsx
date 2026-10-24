import { createFileRoute } from "@tanstack/react-router";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FlaskConical,
  Loader2,
  Play,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import {
  useActiveProject,
  useCreateTestRun,
  useTestRun,
  useTestRuns,
  useTestingCapabilities,
} from "@/api/hooks";
import { isTestActive } from "@/api/testing";
import type { TestFrameworkCapability } from "@/api/types";
import { EmptyBlock, ErrorBlock, LoadingBlock, StatusPill } from "@/components/common/AsyncState";
import { formatDate, formatDuration } from "@/lib/format";
import { meta } from "@/components/layout/SectionPage";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/testing")({
  head: () => meta("Testing", "Exécution isolée des tests du projet et couverture réelle."),
  component: TestingPage,
});

const reasonLabels: Record<string, string> = {
  sandbox_disabled: "Sandbox désactivée sur cette instance",
  docker_unavailable: "Moteur Docker inaccessible",
  image_missing: "Image de sandbox non construite",
  configuration_error: "Erreur de configuration",
  framework_unavailable: "Framework indisponible",
  project_not_ready: "Import du projet non terminé",
  project_empty: "Le projet ne contient aucun fichier",
};

function FrameworkCard({
  framework,
  selected,
  onSelect,
}: {
  framework: TestFrameworkCapability;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={!framework.available}
      className={cn(
        "rounded-lg border p-3 text-left text-[12px] transition",
        selected ? "border-primary bg-primary/10" : "bg-card",
        !framework.available && "cursor-not-allowed opacity-60",
      )}
    >
      <div className="flex items-center gap-2 font-medium">
        {framework.available ? (
          <CheckCircle2 className="size-4 text-success" />
        ) : (
          <XCircle className="size-4 text-muted-foreground" />
        )}
        {framework.label}
        <span className="ml-auto rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
          {framework.language}
        </span>
      </div>
      <div className="mt-1 font-mono text-[10.5px] text-muted-foreground">{framework.command}</div>
      {!framework.available && (
        <div className="mt-1 text-[10.5px] text-warning">
          {reasonLabels[framework.reason] ?? framework.reason ?? "Indisponible"}
        </div>
      )}
    </button>
  );
}

function TestingPage() {
  const { project } = useActiveProject();
  const capabilities = useTestingCapabilities();
  const runs = useTestRuns(project?.id);
  const create = useCreateTestRun();
  const [framework, setFramework] = useState("auto");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const activeRun = runs.data?.find((run) => isTestActive(run.status)) ?? null;
  const detail = useTestRun(selectedRunId ?? activeRun?.id ?? null);
  const notified = useRef<string | null>(null);

  useEffect(() => {
    const run = detail.data;
    if (!run || isTestActive(run.status) || notified.current === run.id) return;
    notified.current = run.id;
    if (run.status === "failed") {
      toast.error(run.error || "L'exécution des tests a échoué.");
    } else {
      toast.success(
        `Tests terminés : ${run.passed}/${run.total} réussis${run.coverage_percent !== null ? ` · ${run.coverage_percent}% de couverture` : ""}.`,
      );
    }
  }, [detail.data]);

  const availableFrameworks = (capabilities.data?.frameworks ?? []).filter(
    (item) => item.available,
  );
  const selectedFramework = availableFrameworks.find((item) => item.name === framework);
  const canRun =
    Boolean(project) &&
    project?.import_status === "completed" &&
    Boolean(capabilities.data?.enabled) &&
    Boolean(capabilities.data?.available) &&
    !activeRun &&
    !create.isPending;

  const start = async () => {
    if (!project) return;
    try {
      const run = await create.mutateAsync({
        projectId: project.id,
        ...(selectedFramework ? { framework: selectedFramework.name } : {}),
      });
      setSelectedRunId(run.id);
      toast.success("Exécution des tests lancée (202). Suivi en cours…");
    } catch (error) {
      toast.error(friendlyApiError(error));
    }
  };

  return (
    <div className="space-y-4 p-5" data-testid="testing-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <FlaskConical className="size-5 text-primary" /> Testing
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Exécution isolée pour ${project.name}`
              : "Sélectionnez ou importez un projet pour exécuter ses tests."}
          </p>
        </div>
        <button
          type="button"
          data-testid="test-run-submit"
          onClick={() => void start()}
          disabled={!canRun}
          className="flex items-center gap-2 rounded-lg bg-gradient-primary px-4 py-2.5 text-[12.5px] font-medium text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
        >
          {create.isPending || activeRun ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <Play className="size-4 fill-current" />
          )}
          {activeRun ? "Tests en cours" : "Lancer les tests"}
        </button>
      </div>

      {!project ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez un projet depuis la barre latérale."
          />
        </div>
      ) : capabilities.isLoading ? (
        <LoadingBlock label="Chargement des capacités de test…" />
      ) : capabilities.isError ? (
        <div className="surface">
          <ErrorBlock error={capabilities.error} onRetry={() => void capabilities.refetch()} />
        </div>
      ) : (
        <>
          <div className={cn("surface p-4", !capabilities.data?.available && "border-warning/40")}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">Sandbox</span>
              <StatusPill
                status={
                  capabilities.data?.enabled
                    ? capabilities.data.available
                      ? "completed"
                      : "failed"
                    : "failed"
                }
                label={
                  capabilities.data?.enabled
                    ? capabilities.data.available
                      ? "Activée"
                      : "Indisponible"
                    : "Désactivée"
                }
              />
              <span className="text-[11.5px] text-muted-foreground">
                {capabilities.data?.enabled
                  ? capabilities.data.available
                    ? "Exécution dans un conteneur jetable, sans réseau."
                    : "La sandbox est activée mais aucun framework n'est disponible."
                  : "SANDBOX_ENABLED=false : aucune exécution ne peut être lancée (le backend répondrait 503)."}
              </span>
            </div>
            <p className="mt-2 text-[11.5px] leading-relaxed text-muted-foreground">
              {capabilities.data?.disclaimer}
            </p>
            <div className="mt-3 grid gap-3 text-[11px] md:grid-cols-2">
              <div className="rounded-lg border bg-card p-2.5">
                <div className="mb-1 font-medium">Isolation réelle</div>
                <ul className="space-y-0.5 text-muted-foreground">
                  {Object.entries(capabilities.data?.isolation ?? {}).map(([key, value]) => (
                    <li key={key}>
                      <span className="text-foreground">{key}</span> : {String(value)}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="rounded-lg border bg-card p-2.5">
                <div className="mb-1 font-medium">Limites</div>
                <ul className="space-y-0.5 text-muted-foreground">
                  {Object.entries(capabilities.data?.limits ?? {}).map(([key, value]) => (
                    <li key={key}>
                      <span className="text-foreground">{key}</span> : {String(value)}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="surface p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold">Frameworks</div>
              <div className="flex items-center gap-2 text-[11.5px] text-muted-foreground">
                <ShieldCheck className="size-3.5" /> Détection automatique si aucun choix explicite
              </div>
            </div>
            <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-4">
              <button
                type="button"
                onClick={() => setFramework("auto")}
                className={cn(
                  "rounded-lg border p-3 text-left text-[12px]",
                  framework === "auto" ? "border-primary bg-primary/10" : "bg-card",
                )}
              >
                <div className="font-medium">Auto (détection)</div>
                <div className="text-[10.5px] text-muted-foreground">
                  Le backend choisit selon les fichiers du projet.
                </div>
              </button>
              {(capabilities.data?.frameworks ?? []).map((item) => (
                <FrameworkCard
                  key={item.name}
                  framework={item}
                  selected={framework === item.name}
                  onSelect={() => setFramework(item.name)}
                />
              ))}
            </div>
            {project.import_status !== "completed" && (
              <div className="mt-2 flex items-center gap-1 text-[11.5px] text-warning">
                <AlertTriangle className="size-3.5" /> L'import du projet doit être terminé.
              </div>
            )}
          </div>

          {activeRun && (
            <div
              className="flex flex-wrap items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-[12px]"
              data-testid="test-run-progress"
            >
              <Loader2 className="size-4 animate-spin text-cyan" /> Test{" "}
              {activeRun.status === "pending" ? "en attente" : "en cours"} · {activeRun.framework}
              <StatusPill status={activeRun.status} />
              <button
                onClick={() => setSelectedRunId(activeRun.id)}
                className="ml-auto rounded border bg-card px-2 py-1 text-[11px]"
              >
                Détails
              </button>
            </div>
          )}

          <div className="grid gap-4 xl:grid-cols-[1fr_42%]">
            <div className="surface overflow-hidden">
              <div className="border-b px-4 py-3 font-semibold">Exécutions</div>
              {runs.isLoading ? (
                <LoadingBlock />
              ) : runs.isError ? (
                <ErrorBlock error={runs.error} onRetry={() => void runs.refetch()} />
              ) : (runs.data ?? []).length === 0 ? (
                <EmptyBlock
                  title="Aucune exécution"
                  description="Lancez les tests pour obtenir des résultats réels."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[620px] text-[11.5px]">
                    <thead className="text-muted-foreground">
                      <tr className="border-b text-left">
                        <th className="px-4 py-2 font-normal">Créée</th>
                        <th className="font-normal">Framework</th>
                        <th className="font-normal">Statut</th>
                        <th className="font-normal">Tests</th>
                        <th className="font-normal">Couverture</th>
                        <th className="font-normal">Durée</th>
                        <th className="font-normal">Détails</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(runs.data ?? []).map((run) => (
                        <tr
                          key={run.id}
                          className={cn(
                            "border-b last:border-0",
                            selectedRunId === run.id && "bg-accent/40",
                          )}
                        >
                          <td className="px-4 py-2">{formatDate(run.created_at)}</td>
                          <td>{run.framework}</td>
                          <td>
                            <StatusPill status={run.status} />
                          </td>
                          <td>
                            {run.passed}/{run.total} · {run.failed} échec{run.failed > 1 ? "s" : ""}
                          </td>
                          <td>
                            {run.coverage_percent === null ? "—" : `${run.coverage_percent}%`}
                          </td>
                          <td>{formatDuration(run.duration_ms)}</td>
                          <td>
                            <button
                              onClick={() => setSelectedRunId(run.id)}
                              className="rounded border bg-card px-2 py-0.5 hover:border-primary"
                            >
                              Voir
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="surface flex min-h-[280px] flex-col overflow-hidden">
              <div className="flex items-center gap-2 border-b px-4 py-3 font-semibold">
                <Clock className="size-4 text-muted-foreground" /> Détail de l'exécution
              </div>
              {!detail.data ? (
                <EmptyBlock
                  title="Aucune exécution sélectionnée"
                  description="Choisissez une exécution dans la liste."
                />
              ) : (
                <div className="space-y-2 p-4 text-[11.5px]">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusPill status={detail.data.status} />
                    <span>{detail.data.framework}</span>
                    <span className="text-muted-foreground">{detail.data.command}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1 text-muted-foreground">
                    <span>Total : {detail.data.total}</span>
                    <span>Réussis : {detail.data.passed}</span>
                    <span>Échecs : {detail.data.failed}</span>
                    <span>Erreurs : {detail.data.errors}</span>
                    <span>Ignorés : {detail.data.skipped}</span>
                    <span>
                      Couverture :{" "}
                      {detail.data.coverage_percent === null
                        ? "—"
                        : `${detail.data.coverage_percent}%`}
                    </span>
                    <span>Durée : {formatDuration(detail.data.duration_ms)}</span>
                    <span>Exit code : {detail.data.exit_code ?? "—"}</span>
                  </div>
                  {detail.data.error && (
                    <div className="rounded border border-critical/40 bg-critical/10 px-2 py-1 text-critical">
                      {detail.data.error}
                    </div>
                  )}
                  {detail.data.timed_out && (
                    <div className="text-warning">Délai maximal dépassé.</div>
                  )}
                  <pre className="max-h-[360px] overflow-auto whitespace-pre-wrap rounded border bg-editor p-2 font-mono text-[10.5px] text-muted-foreground">
                    {detail.data.output || "Aucune sortie disponible."}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
