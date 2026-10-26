import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink as ExternalLinkIcon,
  Loader2,
  Save,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import { useSetProjectGitLabPath } from "@/api/hooks";
import { gitlabStatusLabels, gitlabStatusTone } from "@/api/integrations";
import type { GitLabStatus, Project } from "@/api/types";
import { StatusPill } from "@/components/common/AsyncState";
import { inputCls } from "@/components/auth/AuthBits";
import { cn } from "@/lib/utils";

export function GitLabStatusBadge({ status }: { status: GitLabStatus | undefined }) {
  if (!status) return null;
  if (status.configured) {
    return <StatusPill status="completed" label="GitLab configuré" />;
  }
  return <StatusPill status="failed" label="GitLab non configuré" />;
}

export function GitLabStatusBanner({ status }: { status: GitLabStatus | undefined }) {
  if (!status) return null;
  if (status.configured) {
    return (
      <div className="surface flex flex-wrap items-center gap-2 p-3 text-[11.5px]">
        <CheckCircle2 className="size-4 text-success" />
        <span className="font-medium">Intégration GitLab active</span>
        <span className="text-muted-foreground">
          {status.base_url || "serveur configuré"} · lecture seule via API REST
        </span>
        <span className="ml-auto text-muted-foreground">
          Le jeton reste côté serveur et n'est jamais exposé.
        </span>
      </div>
    );
  }
  return (
    <div className="surface border-warning/40 p-4 text-[11.5px]">
      <div className="flex items-start gap-2">
        {status.enabled ? (
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
        ) : (
          <XCircle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
        )}
        <div className="min-w-0">
          <div className="font-medium">
            {status.enabled ? "GitLab activé mais non configuré" : "Intégration GitLab désactivée"}
          </div>
          <p className="mt-0.5 text-muted-foreground">{status.message}</p>
          <p className="mt-2 text-muted-foreground">
            Renseignez <code className="font-mono">GITLAB_ENABLED=true</code>,{" "}
            <code className="font-mono">GITLAB_URL</code>,{" "}
            <code className="font-mono">GITLAB_ALLOWED_HOSTS</code> et{" "}
            <code className="font-mono">GITLAB_TOKEN</code> (Project Access Token{" "}
            <code className="font-mono">read_api</code>) côté serveur. Aucun appel réseau n'est
            effectué sans configuration complète.
          </p>
        </div>
      </div>
    </div>
  );
}

export function GitLabProjectPathCard({
  project,
  disabled = false,
}: {
  project: Project;
  disabled?: boolean;
}) {
  const [value, setValue] = useState(project.gitlab_project_path ?? "");
  const mutation = useSetProjectGitLabPath();

  useEffect(() => {
    setValue(project.gitlab_project_path ?? "");
  }, [project.id, project.gitlab_project_path]);

  const current = project.gitlab_project_path ?? "";
  const save = async () => {
    try {
      await mutation.mutateAsync({ projectId: project.id, path: value.trim() });
      toast.success("Chemin de projet GitLab enregistré.");
    } catch (error) {
      toast.error(friendlyApiError(error));
    }
  };

  return (
    <div className="surface p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="font-semibold">Projet GitLab associé</span>
        <span className="text-[11px] text-muted-foreground">
          format <code className="font-mono">groupe/projet</code>, sous-groupes autorisés
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        <input
          aria-label="Chemin du projet GitLab"
          data-testid="gitlab-project-path"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="groupe/projet"
          disabled={disabled}
          className={`${inputCls} max-w-md flex-1 font-mono text-[12px]`}
        />
        <button
          type="button"
          data-testid="gitlab-project-path-save"
          onClick={() => void save()}
          disabled={disabled || mutation.isPending || value.trim() === current}
          className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[12px] text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
        >
          {mutation.isPending ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <Save className="size-3.5" />
          )}
          Enregistrer
        </button>
      </div>
      <p className="mt-2 text-[10.5px] text-muted-foreground">
        Le chemin est enregistré sur le projet CodePulseAI et validé par le backend (aucune URL,
        aucun jeton). Laissez vide pour dissocier le projet.
      </p>
    </div>
  );
}

export function GitLabStatusPill({ status }: { status: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] capitalize",
        gitlabStatusTone(status),
      )}
    >
      {gitlabStatusLabels[status] ?? status}
    </span>
  );
}

export function GitLabExternalLink({
  href,
  children,
}: {
  href: string | null | undefined;
  children: React.ReactNode;
}) {
  if (!href || !/^https?:\/\//i.test(href)) {
    return <span className="text-muted-foreground">—</span>;
  }
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-cyan hover:underline"
    >
      {children}
      <ExternalLinkIcon className="size-3" />
    </a>
  );
}

export function GitLabReadOnlyNote() {
  return (
    <p className="text-[10.5px] text-muted-foreground">
      Lecture seule : CodePulseAI ne déclenche, ne relance et n'annule aucun pipeline ni
      déploiement.
    </p>
  );
}
