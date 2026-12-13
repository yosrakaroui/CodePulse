import { createFileRoute } from "@tanstack/react-router";
import { ExternalLink, GitMerge, Loader2, RefreshCw } from "lucide-react";
import { useState } from "react";

import {
  useActiveProject,
  useGitHubActionsStatus,
  useGitHubWorkflowRun,
  useGitHubWorkflowRuns,
} from "@/api/hooks";
import type { GitHubWorkflowRun } from "@/api/integrations";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/common/AsyncState";
import { meta } from "@/components/layout/SectionPage";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/cicd")({
  head: () => meta("CI/CD", "Historique en lecture seule des workflows GitHub Actions."),
  component: CicdPage,
});

function githubUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname === "github.com" ? url.toString() : null;
  } catch {
    return null;
  }
}

function statusLabel(run: GitHubWorkflowRun): string {
  if (run.status !== "completed") return run.status.replaceAll("_", " ");
  return run.conclusion || "terminé";
}

function statusTone(run: GitHubWorkflowRun): string {
  if (run.status !== "completed") return "bg-warning/15 text-warning";
  return run.conclusion === "success"
    ? "bg-success/15 text-success"
    : "bg-critical/15 text-critical";
}

function CicdPage() {
  const { project } = useActiveProject();
  const status = useGitHubActionsStatus();
  const hasGitHubRepository = Boolean(project?.source_url && githubUrl(project.source_url));
  const canRead = status.data?.configured === true && hasGitHubRepository;
  const runs = useGitHubWorkflowRuns(project?.id, canRead);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const effectiveId = selectedId ?? runs.data?.results[0]?.id ?? null;
  const detail = useGitHubWorkflowRun(project?.id, effectiveId, canRead);

  const refresh = () => {
    void status.refetch();
    if (canRead) {
      void runs.refetch();
      void detail.refetch();
    }
  };
  const busy = status.isFetching || runs.isFetching || detail.isFetching;

  return (
    <div className="space-y-4 p-5" data-testid="cicd-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <GitMerge className="size-5 text-primary" /> CI/CD
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Exécutions GitHub Actions de ${project.name}, consultées en lecture seule.`
              : "Sélectionnez un projet importé depuis GitHub pour consulter ses workflows."}
          </p>
        </div>
        {status.data && (
          <span
            className={cn(
              "rounded-full px-2.5 py-1 text-xs",
              status.data.configured
                ? "bg-success/15 text-success"
                : "bg-muted text-muted-foreground",
            )}
          >
            {status.data.configured ? "GitHub Actions connecté" : "GitHub Actions désactivé"}
          </span>
        )}
        <button
          type="button"
          onClick={refresh}
          disabled={busy}
          className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-[12px] disabled:opacity-50"
        >
          {busy ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <RefreshCw className="size-3.5" />
          )}
          Actualiser
        </button>
      </div>

      {status.isLoading ? (
        <LoadingBlock label="Vérification de GitHub Actions…" />
      ) : status.isError ? (
        <div className="surface">
          <ErrorBlock error={status.error} onRetry={() => void status.refetch()} />
        </div>
      ) : !status.data?.configured ? (
        <div className="surface p-4 text-sm text-muted-foreground">
          {status.data?.message || "L'intégration GitHub Actions est désactivée."}
        </div>
      ) : !project ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez ou sélectionnez un projet depuis la barre latérale."
          />
        </div>
      ) : !hasGitHubRepository ? (
        <div className="surface">
          <EmptyBlock
            title="Dépôt GitHub requis"
            description="Importez ce projet depuis son URL GitHub pour voir les exécutions réelles. Les archives ZIP et les autres hébergeurs n'ont pas d'historique GitHub Actions."
          />
        </div>
      ) : runs.isLoading ? (
        <LoadingBlock label="Chargement des workflows GitHub Actions…" />
      ) : runs.isError ? (
        <div className="surface">
          <ErrorBlock error={runs.error} onRetry={() => void runs.refetch()} />
        </div>
      ) : (runs.data?.results.length ?? 0) === 0 ? (
        <div className="surface">
          <EmptyBlock
            title="Aucune exécution GitHub Actions"
            description="GitHub ne renvoie aucun workflow pour ce dépôt. Vérifiez qu'un fichier de workflow est présent dans .github/workflows/."
          />
        </div>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(300px,40%)]">
          <div className="surface overflow-hidden">
            <div className="border-b px-4 py-3 text-sm font-medium">
              Exécutions récentes · {runs.data?.repository}
            </div>
            <div className="divide-y">
              {runs.data?.results.map((run) => (
                <div
                  key={run.id}
                  className={cn(
                    "flex flex-wrap items-center gap-3 px-4 py-3 hover:bg-accent/40",
                    effectiveId === run.id && "bg-accent/40",
                  )}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedId(run.id)}
                    className="min-w-0 flex-1 text-left"
                    aria-label={`Voir les jobs de ${run.name} numéro ${run.run_number}`}
                  >
                    <span className="block truncate font-medium">
                      {run.name} · #{run.run_number}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {run.branch || "branche inconnue"} · {run.commit_sha.slice(0, 8) || "—"}
                    </span>
                  </button>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10.5px] capitalize",
                      statusTone(run),
                    )}
                  >
                    {statusLabel(run)}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {formatDate(run.created_at)}
                  </span>
                  {githubUrl(run.link) && (
                    <a
                      href={githubUrl(run.link) ?? undefined}
                      target="_blank"
                      rel="noreferrer"
                      aria-label="Ouvrir l'exécution GitHub"
                    >
                      <ExternalLink className="size-3.5 text-muted-foreground" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="surface overflow-hidden">
            <div className="border-b px-4 py-3 text-sm font-medium">Jobs du workflow</div>
            {detail.isLoading ? (
              <LoadingBlock />
            ) : detail.isError ? (
              <div className="p-4">
                <ErrorBlock error={detail.error} onRetry={() => void detail.refetch()} />
              </div>
            ) : detail.data?.jobs.length ? (
              <ul className="divide-y">
                {detail.data.jobs.map((job) => (
                  <li
                    key={job.id}
                    className="flex items-center justify-between gap-3 px-4 py-3 text-sm"
                  >
                    <span className="min-w-0 truncate">{job.name}</span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10.5px] capitalize",
                        job.status === "completed" && job.conclusion === "success"
                          ? "bg-success/15 text-success"
                          : job.status === "completed"
                            ? "bg-critical/15 text-critical"
                            : "bg-warning/15 text-warning",
                      )}
                    >
                      {job.status === "completed"
                        ? job.conclusion || "terminé"
                        : job.status.replaceAll("_", " ")}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="p-4 text-sm text-muted-foreground">
                Aucun job retourné pour cette exécution.
              </p>
            )}
            <p className="border-t px-4 py-3 text-xs text-muted-foreground">
              Consultation uniquement : CodePulse ne déclenche ni ne modifie de workflow.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
