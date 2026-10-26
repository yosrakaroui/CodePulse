import { createFileRoute } from "@tanstack/react-router";
import { GitMerge, Loader2, RefreshCw, Workflow } from "lucide-react";
import { useEffect, useState } from "react";

import {
  useActiveProject,
  useGitLabPipeline,
  useGitLabPipelines,
  useGitLabStatus,
} from "@/api/hooks";
import type { PipelineDetailResponse, PipelineSummary } from "@/api/types";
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
import { formatDate, formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/cicd")({
  head: () => meta("CI/CD", "Pipelines GitLab en lecture seule."),
  component: CicdPage,
});

function duration(value: number | null): string {
  return value === null ? "—" : formatDuration(value * 1000);
}

function PipelinesTable({
  pipelines,
  selectedId,
  onSelect,
}: {
  pipelines: PipelineSummary[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-[11.5px]">
        <thead className="text-muted-foreground">
          <tr className="border-b text-left">
            <th className="px-4 py-2 font-normal">Pipeline</th>
            <th className="font-normal">Statut</th>
            <th className="font-normal">Branche</th>
            <th className="font-normal">Commit</th>
            <th className="font-normal">Durée</th>
            <th className="font-normal">Créé</th>
            <th className="font-normal">GitLab</th>
            <th className="pr-4 font-normal">Détails</th>
          </tr>
        </thead>
        <tbody>
          {pipelines.map((pipeline) => (
            <tr
              key={pipeline.id}
              className={cn("border-b last:border-0", selectedId === pipeline.id && "bg-accent/40")}
            >
              <td className="px-4 py-2 font-mono text-[10.5px]">#{pipeline.iid ?? pipeline.id}</td>
              <td>
                <GitLabStatusPill status={pipeline.status} />
              </td>
              <td className="max-w-[160px] truncate" title={pipeline.branch}>
                {pipeline.branch || "—"}
              </td>
              <td className="font-mono text-[10.5px]" title={pipeline.commit_sha}>
                {pipeline.commit_short_id || pipeline.commit_sha.slice(0, 8) || "—"}
              </td>
              <td>{duration(pipeline.duration_seconds)}</td>
              <td>{formatDate(pipeline.created_at)}</td>
              <td>
                <GitLabExternalLink href={pipeline.link}>Ouvrir</GitLabExternalLink>
              </td>
              <td className="pr-4">
                <button
                  type="button"
                  onClick={() => onSelect(pipeline.id)}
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
  );
}

function PipelineDetailPanel({ data }: { data: PipelineDetailResponse }) {
  return (
    <div className="space-y-3 p-4 text-[11.5px]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[10.5px]">#{data.pipeline.iid ?? data.pipeline.id}</span>
        <GitLabStatusPill status={data.pipeline.status} />
        <span className="text-muted-foreground">{data.pipeline.branch || "branche inconnue"}</span>
        <GitLabExternalLink href={data.pipeline.link}>Ouvrir dans GitLab</GitLabExternalLink>
      </div>
      <div className="grid grid-cols-2 gap-1 text-muted-foreground">
        <span>Commit : {data.pipeline.commit_short_id || "—"}</span>
        <span>Durée : {duration(data.pipeline.duration_seconds)}</span>
        <span>Créé : {formatDate(data.pipeline.created_at)}</span>
        <span>Terminé : {formatDate(data.pipeline.finished_at)}</span>
        <span>Source : {data.pipeline.source || "—"}</span>
      </div>
      {data.jobs.length === 0 ? (
        <div className="rounded border bg-card px-2 py-2 text-muted-foreground">
          Aucun job retourné par GitLab pour ce pipeline.
        </div>
      ) : (
        <div className="space-y-3">
          {data.stages.map((stage) => (
            <div key={stage}>
              <div className="mb-1 text-[10.5px] font-medium uppercase tracking-wide text-muted-foreground">
                {stage}
              </div>
              <ul className="space-y-1">
                {data.jobs
                  .filter((job) => job.stage === stage)
                  .map((job) => (
                    <li
                      key={job.id}
                      className="flex flex-wrap items-center gap-2 rounded border bg-card px-2 py-1"
                    >
                      <GitLabStatusPill status={job.status} />
                      <span className="min-w-0 flex-1 truncate" title={job.name}>
                        {job.name}
                      </span>
                      <span className="text-muted-foreground">
                        {duration(job.duration_seconds)}
                      </span>
                      <GitLabExternalLink href={job.link}>Job</GitLabExternalLink>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      {data.truncated && (
        <p className="text-[10.5px] text-warning">
          Liste des jobs limitée par la pagination GitLab.
        </p>
      )}
    </div>
  );
}

function CicdPage() {
  const { project } = useActiveProject();
  const status = useGitLabStatus();
  const configured = status.data?.configured === true;
  const hasPath = Boolean(project?.gitlab_project_path?.trim());
  const canRead = Boolean(project) && configured && hasPath;
  const pipelines = useGitLabPipelines(project?.id, canRead);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const detail = useGitLabPipeline(project?.id, selectedId, canRead);

  useEffect(() => {
    const results = pipelines.data?.results ?? [];
    if (!results.length) {
      setSelectedId(null);
      return;
    }
    setSelectedId((current) =>
      current && results.some((pipeline) => pipeline.id === current)
        ? current
        : (results[0]?.id ?? null),
    );
  }, [pipelines.data]);

  const refresh = () => {
    void status.refetch();
    if (canRead) {
      void pipelines.refetch();
      void detail.refetch();
    }
  };
  const busy = status.isFetching || pipelines.isFetching;

  return (
    <div className="space-y-4 p-5" data-testid="cicd-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <GitMerge className="size-5 text-primary" /> CI/CD
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Pipelines GitLab de ${project.name}, lus depuis l'API du serveur configuré.`
              : "Sélectionnez un projet pour consulter ses pipelines GitLab."}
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
                title="Aucun pipeline affiché"
                description="L'intégration GitLab n'est pas configurée sur cette instance. Aucune donnée n'est simulée."
              />
            </div>
          ) : !hasPath ? (
            <div className="surface">
              <EmptyBlock
                title="Aucun projet GitLab associé"
                description="Renseignez le chemin groupe/projet ci-dessus, puis actualisez pour lire les pipelines réels."
              />
            </div>
          ) : (
            <div className="grid gap-4 xl:grid-cols-[1fr_40%]">
              <div className="surface overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
                  <div className="flex items-center gap-2 font-semibold">
                    <Workflow className="size-4 text-muted-foreground" /> Pipelines
                  </div>
                  <GitLabReadOnlyNote />
                </div>
                {pipelines.isLoading ? (
                  <LoadingBlock />
                ) : pipelines.isError ? (
                  <ErrorBlock error={pipelines.error} onRetry={() => void pipelines.refetch()} />
                ) : (pipelines.data?.results ?? []).length === 0 ? (
                  <EmptyBlock
                    title="Aucun pipeline GitLab"
                    description="GitLab n'a renvoyé aucun pipeline pour ce projet. Vérifiez le chemin et l'activité CI du dépôt ; aucun historique n'est simulé."
                  />
                ) : (
                  <>
                    <PipelinesTable
                      pipelines={pipelines.data?.results ?? []}
                      selectedId={selectedId}
                      onSelect={setSelectedId}
                    />
                    {pipelines.data?.truncated && (
                      <p className="border-t px-4 py-2 text-[10.5px] text-warning">
                        Liste limitée par la pagination GitLab ; certains pipelines peuvent manquer.
                      </p>
                    )}
                  </>
                )}
              </div>

              <div className="surface flex min-h-[280px] flex-col overflow-hidden">
                <div className="border-b px-4 py-3 font-semibold">Détail du pipeline</div>
                {selectedId === null ? (
                  <EmptyBlock
                    title="Aucun pipeline sélectionné"
                    description="Choisissez un pipeline dans la liste."
                  />
                ) : detail.isLoading ? (
                  <LoadingBlock />
                ) : detail.isError ? (
                  <ErrorBlock error={detail.error} onRetry={() => void detail.refetch()} />
                ) : detail.data ? (
                  <PipelineDetailPanel data={detail.data} />
                ) : null}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
