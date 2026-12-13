import { createFileRoute } from "@tanstack/react-router";
import { ExternalLink, Loader2, RefreshCw, Rocket } from "lucide-react";
import { useMemo, useState } from "react";

import { useActiveProject, useGitHubActionsStatus, useGitHubDeployments } from "@/api/hooks";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/common/AsyncState";
import { meta } from "@/components/layout/SectionPage";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/deployments")({
  head: () => meta("Deployments", "Historique en lecture seule des déploiements GitHub."),
  component: DeploymentsPage,
});

function safeGithubUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname === "github.com" ? url.toString() : null;
  } catch {
    return null;
  }
}

function DeploymentsPage() {
  const { project } = useActiveProject();
  const status = useGitHubActionsStatus();
  const hasGitHubRepository = Boolean(project?.source_url && safeGithubUrl(project.source_url));
  const canRead = status.data?.configured === true && hasGitHubRepository;
  const deployments = useGitHubDeployments(project?.id, canRead);
  const [environment, setEnvironment] = useState("all");
  const environments = useMemo(
    () => [
      ...new Set((deployments.data?.results ?? []).map((item) => item.environment).filter(Boolean)),
    ],
    [deployments.data?.results],
  );
  const filtered = (deployments.data?.results ?? []).filter(
    (item) => environment === "all" || item.environment === environment,
  );

  return (
    <div className="space-y-4 p-5" data-testid="deployments-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <Rocket className="size-5 text-primary" /> Deployments
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Historique réel des environnements GitHub de ${project.name}.`
              : "Sélectionnez un projet importé depuis GitHub pour consulter ses déploiements."}
          </p>
        </div>
        {deployments.data && environments.length > 0 && (
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            Environnement
            <select
              aria-label="Filtrer par environnement"
              value={environment}
              onChange={(event) => setEnvironment(event.target.value)}
              className="rounded-lg border bg-card px-3 py-2 text-foreground"
            >
              <option value="all">Tous</option>
              {environments.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button
          type="button"
          onClick={() => void deployments.refetch()}
          disabled={!canRead || deployments.isFetching}
          className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-[12px] disabled:opacity-50"
        >
          {deployments.isFetching ? (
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
            description="Importez ce projet depuis GitHub pour consulter ses environnements. Les archives ZIP et les autres hébergeurs n'ont pas d'historique GitHub."
          />
        </div>
      ) : deployments.isLoading ? (
        <LoadingBlock label="Chargement de l'historique des déploiements…" />
      ) : deployments.isError ? (
        <div className="surface">
          <ErrorBlock error={deployments.error} onRetry={() => void deployments.refetch()} />
        </div>
      ) : filtered.length === 0 ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun déploiement GitHub"
            description="GitHub ne renvoie aucun déploiement pour cet environnement. CodePulse consulte l'historique sans lancer ni modifier de déploiement."
          />
        </div>
      ) : (
        <div className="surface overflow-hidden">
          <div className="border-b px-4 py-3 text-sm font-medium">
            Historique · {deployments.data?.repository} · {filtered.length} résultat(s)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr className="border-b">
                  <th className="px-4 py-3 font-normal">Environnement</th>
                  <th className="font-normal">Statut</th>
                  <th className="font-normal">Référence</th>
                  <th className="font-normal">Commit</th>
                  <th className="font-normal">Date</th>
                  <th className="pr-4 font-normal">GitHub</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((deployment) => (
                  <tr key={deployment.id} className="border-b last:border-0">
                    <td className="px-4 py-3 font-medium">{deployment.environment || "—"}</td>
                    <td>
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-xs capitalize",
                          deployment.status === "success"
                            ? "bg-success/15 text-success"
                            : deployment.status === "failure" || deployment.status === "error"
                              ? "bg-critical/15 text-critical"
                              : "bg-warning/15 text-warning",
                        )}
                      >
                        {deployment.status.replaceAll("_", " ")}
                      </span>
                      {deployment.description && (
                        <span className="ml-2 text-xs text-muted-foreground">
                          {deployment.description}
                        </span>
                      )}
                    </td>
                    <td>{deployment.ref || "—"}</td>
                    <td className="font-mono text-xs">
                      {deployment.commit_sha.slice(0, 8) || "—"}
                    </td>
                    <td>{formatDate(deployment.created_at)}</td>
                    <td className="pr-4">
                      {safeGithubUrl(deployment.link) ? (
                        <a
                          href={safeGithubUrl(deployment.link) ?? undefined}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-primary"
                        >
                          Ouvrir <ExternalLink className="size-3" />
                        </a>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="border-t px-4 py-3 text-xs text-muted-foreground">
            Lecture seule : aucune cible n'est déployée ni modifiée depuis CodePulse.
          </p>
        </div>
      )}
    </div>
  );
}
