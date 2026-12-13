import { createFileRoute } from "@tanstack/react-router";
import {
  CheckCircle2,
  Loader2,
  Lock,
  Settings as SettingsIcon,
  ShieldAlert,
  UserRound,
  XCircle,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { API_BASE_URL } from "@/api/config";
import { friendlyApiError } from "@/api/errors";
import { useActiveProject, useApiHealth, useUpdateProfile } from "@/api/hooks";
import { useSessionStore } from "@/api/session";
import { projectImportLabels, projectSourceLabels } from "@/api/projects";
import { StatusPill } from "@/components/common/AsyncState";
import { inputCls } from "@/components/auth/AuthBits";
import { meta } from "@/components/layout/SectionPage";
import { formatDate } from "@/lib/format";
import type { User } from "@/api/types";

export const Route = createFileRoute("/_authenticated/settings")({
  head: () => meta("Settings", "Compte, projet sélectionné et état réel de l'API."),
  component: SettingsPage,
});

function ProfileCard({ user }: { user: User | null }) {
  const mutation = useUpdateProfile();
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await mutation.mutateAsync({ display_name: displayName.trim() });
      toast.success("Profil mis à jour.");
    } catch (error) {
      toast.error(friendlyApiError(error));
    }
  };

  return (
    <div className="surface p-4">
      <div className="mb-3 flex items-center gap-2 font-semibold">
        <UserRound className="size-4 text-primary" /> Compte
      </div>
      {!user ? (
        <p className="text-[12px] text-muted-foreground">Session non chargée.</p>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="display-name" className="text-[12px] font-medium">
                Nom affiché
              </label>
              <input
                id="display-name"
                data-testid="settings-display-name"
                value={displayName}
                onChange={(event) => setDisplayName(event.target.value)}
                className={inputCls}
                placeholder="Votre nom"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-[12px] font-medium">Adresse e-mail</label>
              <input value={user.email} readOnly className={`${inputCls} opacity-70`} />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11.5px] text-muted-foreground">
            <span>Compte créé le {formatDate(user.date_joined)}</span>
            <span className="font-mono text-[10.5px]">{user.id}</span>
            <button
              type="submit"
              data-testid="settings-save"
              disabled={mutation.isPending || displayName.trim() === (user.display_name ?? "")}
              className="ml-auto flex items-center gap-2 rounded-md bg-primary px-3 py-1.5 text-[12px] text-primary-foreground disabled:opacity-50"
            >
              {mutation.isPending && <Loader2 className="size-3.5 animate-spin" />} Enregistrer
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function SettingsPage() {
  const user = useSessionStore((state) => state.user);
  const { project } = useActiveProject();
  const health = useApiHealth();

  return (
    <div className="space-y-4 p-5" data-testid="settings-page">
      <div>
        <h1 className="flex items-center gap-2 text-[22px] font-semibold">
          <SettingsIcon className="size-5 text-primary" /> Settings
        </h1>
        <p className="text-muted-foreground">
          Paramètres réels du compte et du projet sélectionné.
        </p>
      </div>

      <ProfileCard key={user?.id ?? "anonymous"} user={user} />

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="surface p-4">
          <div className="mb-3 flex items-center gap-2 font-semibold">
            <ShieldAlert className="size-4 text-primary" /> Projet sélectionné
          </div>
          {!project ? (
            <p className="text-[12px] text-muted-foreground">Aucun projet sélectionné.</p>
          ) : (
            <dl className="space-y-2 text-[12px]">
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Nom</dt>
                <dd className="text-right font-medium">{project.name}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Description</dt>
                <dd className="max-w-[60%] text-right">{project.description || "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Source</dt>
                <dd>
                  {project.source_type === "github"
                    ? `GitHub · ${project.source_repository || project.source_url.replace("https://github.com/", "")}${project.source_ref ? ` @ ${project.source_ref}` : ""}`
                    : (projectSourceLabels[project.source_type] ?? project.source_type)}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Import</dt>
                <dd>
                  <StatusPill
                    status={project.import_status}
                    label={projectImportLabels[project.import_status] ?? project.import_status}
                  />
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Fichiers</dt>
                <dd>
                  {project.files_count} · {project.skipped_files_count} ignorés
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Clé SonarQube</dt>
                <dd className="font-mono text-[10.5px]">{project.sonarqube_project_key || "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Projet GitLab</dt>
                <dd className="font-mono text-[10.5px]">{project.gitlab_project_path || "—"}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">Identifiant</dt>
                <dd className="font-mono text-[10.5px]">{project.id}</dd>
              </div>
              {project.import_error && (
                <div className="rounded border border-critical/40 bg-critical/10 px-2 py-1 text-critical">
                  {project.import_error}
                </div>
              )}
            </dl>
          )}
        </div>

        <div className="surface p-4">
          <div className="mb-3 flex items-center gap-2 font-semibold">
            <Lock className="size-4 text-primary" /> API
          </div>
          <dl className="space-y-2 text-[12px]">
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground">Base URL</dt>
              <dd className="max-w-[70%] truncate font-mono text-[10.5px]" title={API_BASE_URL}>
                {API_BASE_URL}
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground">Health ready</dt>
              <dd className="flex items-center gap-1">
                {health.isLoading ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : health.data?.status === "ok" ? (
                  <>
                    <CheckCircle2 className="size-3.5 text-success" /> {health.data.status}
                  </>
                ) : (
                  <>
                    <XCircle className="size-3.5 text-critical" /> indisponible
                  </>
                )}
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground">Version</dt>
              <dd>{health.data?.version ?? "—"}</dd>
            </div>
          </dl>
          <div className="mt-3 space-y-1 text-[11px] text-muted-foreground">
            {Object.entries(health.data?.checks ?? {}).map(([name, check]) => (
              <div key={name} className="flex items-center gap-1.5">
                {check.status === "ok" ? (
                  <CheckCircle2 className="size-3 text-success" />
                ) : (
                  <XCircle className="size-3 text-critical" />
                )}
                {name} : {check.status}
              </div>
            ))}
          </div>
          <p className="mt-3 text-[10.5px] text-muted-foreground">
            URL configurée via VITE_API_URL. Les jetons ne sont jamais persistés dans localStorage ;
            l'access token reste en mémoire et le refresh token dans sessionStorage.
          </p>
        </div>
      </div>

      <div className="surface p-4">
        <div className="mb-3 flex items-center gap-2 font-semibold">
          <ShieldAlert className="size-4 text-warning" /> Limites et fonctionnalités indisponibles
        </div>
        <ul className="space-y-1.5 text-[11.5px] text-muted-foreground">
          <li>• Réinitialisation de mot de passe par e-mail : aucun endpoint backend.</li>
          <li>
            • Connexion sociale disponible via Google et GitHub selon la configuration OAuth
            serveur.
          </li>
          <li>
            • Assistant IA : désactivé par défaut ; aucun appel réseau tant que ASSISTANT_ENABLED,
            ASSISTANT_BASE_URL et ASSISTANT_MODEL ne sont pas configurés côté serveur. Les réponses
            sont enregistrées par projet et ne sont jamais simulées.
          </li>
          <li>
            • CI/CD : historique GitHub Actions en lecture seule, sans déclenchement de workflows.
            Les dépôts publics sont accessibles sans jeton ; pour un dépôt privé, configurez
            GITHUB_TOKEN côté serveur avec les droits de lecture Actions.
          </li>
          <li>
            • Déploiements : historique GitHub en lecture seule, filtrable par environnement. Aucun
            déploiement n'est déclenché ni modifié depuis l'application.
          </li>
          <li>
            • Le code importé n'est jamais exécuté par Django ; seuls les tests utilisent une
            sandbox Docker isolée si elle est activée.
          </li>
        </ul>
      </div>
    </div>
  );
}
