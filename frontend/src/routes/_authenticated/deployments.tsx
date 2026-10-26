import { createFileRoute } from "@tanstack/react-router";
import { Loader2, RefreshCw, Rocket } from "lucide-react";

import {
  useActiveProject,
  useGitLabDeployments,
  useGitLabEnvironments,
  useGitLabStatus,
} from "@/api/hooks";
import type { DeploymentSummary, EnvironmentSummary } from "@/api/types";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/common/AsyncState";
import {
  GitLabExternalLink,
  GitLabProjectPathCard,
  GitLabReadOnlyNote,
  GitLabStatusBanner,
  GitLabStatusBadge,
  GitLabStatusPill,
} from "@/components/integrations/GitlabBits";
import { meta } from "@/components/layout/SectionPage";
import { formatDate } from "@/lib/format";

export const Route = createFileRoute("/_authenticated/deployments")({
  head: () => meta("Deployments", "Environnements et déploiements GitLab en lecture seule."),
  component: DeploymentsPage,
});

function EnvironmentsTable({ environments }: { environments: EnvironmentSummary[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-[11.5px]">
        <thead className="text-muted-foreground">
          <tr className="border-b text-left">
            <th className="px-4 py-2 font-normal">Environnement</th>
            <th className="font-normal">État</th>
            <th className="font-normal">Dernier déploiement</th>
            <th className="pr-4 font-normal">GitLab</th>
          </tr>
        </thead>
        <tbody>
          {environments.map((environment) => (
            <tr key={environment.id} className="border-b last:border-0">
              <td className="px-4 py-2 font-medium">{environment.name || "—"}</td>
              <td>
                <GitLabStatusPill status={environment.state} />
              </td>
              <td>
                {environment.last_deployment ? (
                  <span className="flex flex-wrap items-center gap-1.5">
                    <GitLabStatusPill status={environment.last_deployment.status} />
                    <span className="text-muted-foreground">
                      {formatDate(environment.last_deployment.created_at)}
                    </span>
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </td>
              <td className="pr-4">
                <GitLabExternalLink href={environment.link}>Ouvrir</GitLabExternalLink>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DeploymentsTable({ deployments }: { deployments: DeploymentSummary[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-[11.5px]">
        <thead className="text-muted-foreground">
          <tr className="border-b text-left">
            <th className="px-4 py-2 font-normal">Environnement</th>
            <th className="font-normal">Statut</th>
            <th className="font-normal">Référence</th>
            <th className="font-normal">Commit</th>
            <th className="font-normal">Créé</th>
            <th className="font-normal">Job</th>
            <th className="pr-4 font-normal">GitLab</th>
          </tr>
        </thead>
        <tbody>
          {deployments.map((deployment) => (
            <tr key={deployment.id} className="border-b last:border-0">
              <td className="px-4 py-2 font-medium">{deployment.environment || "—"}</td>
              <td>
                <GitLabStatusPill status={deployment.status} />
              </td>
              <td className="max-w-[160px] truncate" title={deployment.ref}>
                {deployment.ref || "—"}
              </td>
              <td className="font-mono text-[10.5px]" title={deployment.commit_sha}>
                {deployment.commit_sha.slice(0, 8) || "—"}
              </td>
              <td>{formatDate(deployment.created_at)}</td>
              <td>
                {deployment.job ? (
                  <GitLabExternalLink href={deployment.job.link}>
                    {deployment.job.name}
                  </GitLabExternalLink>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </td>
              <td className="pr-4">
                <GitLabExternalLink href={deployment.link}>Ouvrir</GitLabExternalLink>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DeploymentsPage() {
  const { project } = useActiveProject();
  const status = useGitLabStatus();
  const configured = status.data?.configured === true;
  const hasPath = Boolean(project?.gitlab_project_path?.trim());
  const canRead = Boolean(project) && configured && hasPath;
  const environments = useGitLabEnvironments(project?.id, canRead);
  const deployments = useGitLabDeployments(project?.id, canRead);

  const refresh = () => {
    void status.refetch();
    if (canRead) {
      void environments.refetch();
      void deployments.refetch();
    }
  };
  const busy = status.isFetching || environments.isFetching || deployments.isFetching;

  return (
    <div className="space-y-4 p-5" data-testid="deployments-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <Rocket className="size-5 text-primary" /> Deployments
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Environnements et déploiements GitLab de ${project.name}.`
              : "Sélectionnez un projet pour consulter ses déploiements GitLab."}
          </p>
        </div>
        {status.data && <GitLabStatusBadge status={status.data} />}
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

      {!project ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez ou sélectionnez un projet depuis la barre latérale."
          />
        </div>
      ) : status.isLoading ? (
        <LoadingBlock label="Vérification de l'intégration GitLab…" />
      ) : status.isError ? (
        <div className="surface">
          <ErrorBlock error={status.error} onRetry={() => void status.refetch()} />
        </div>
      ) : (
        <>
          <GitLabStatusBanner status={status.data} />
          <GitLabProjectPathCard project={project} disabled={status.isFetching} />

          {!configured ? (
            <div className="surface">
              <EmptyBlock
                title="Aucun déploiement affiché"
                description="L'intégration GitLab n'est pas configurée sur cette instance. Aucun historique fictif n'est présenté."
              />
            </div>
          ) : !hasPath ? (
            <div className="surface">
              <EmptyBlock
                title="Aucun projet GitLab associé"
                description="Renseignez le chemin groupe/projet ci-dessus, puis actualisez pour lire les environnements et déploiements réels."
              />
            </div>
          ) : (
            <div className="grid gap-4 xl:grid-cols-[38%_1fr]">
              <div className="surface overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
                  <span className="font-semibold">Environnements</span>
                  <GitLabReadOnlyNote />
                </div>
                {environments.isLoading ? (
                  <LoadingBlock />
                ) : environments.isError ? (
                  <ErrorBlock
                    error={environments.error}
                    onRetry={() => void environments.refetch()}
                  />
                ) : (environments.data?.results ?? []).length === 0 ? (
                  <EmptyBlock
                    title="Aucun environnement GitLab"
                    description="GitLab n'a déclaré aucun environnement pour ce projet."
                  />
                ) : (
                  <>
                    <EnvironmentsTable environments={environments.data?.results ?? []} />
                    {environments.data?.truncated && (
                      <p className="border-t px-4 py-2 text-[10.5px] text-warning">
                        Liste limitée par la pagination GitLab.
                      </p>
                    )}
                  </>
                )}
              </div>

              <div className="surface overflow-hidden">
                <div className="border-b px-4 py-3 font-semibold">Déploiements</div>
                {deployments.isLoading ? (
                  <LoadingBlock />
                ) : deployments.isError ? (
                  <ErrorBlock
                    error={deployments.error}
                    onRetry={() => void deployments.refetch()}
                  />
                ) : (deployments.data?.results ?? []).length === 0 ? (
                  <EmptyBlock
                    title="Aucun déploiement enregistré"
                    description="GitLab n'a enregistré aucun déploiement pour ce projet. Déclarez un job avec environment: (par exemple production) dans .gitlab-ci.yml ; cette page ne présente aucun historique fictif."
                  />
                ) : (
                  <>
                    <DeploymentsTable deployments={deployments.data?.results ?? []} />
                    {deployments.data?.truncated && (
                      <p className="border-t px-4 py-2 text-[10.5px] text-warning">
                        Liste limitée par la pagination GitLab.
                      </p>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
