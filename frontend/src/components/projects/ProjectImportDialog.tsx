import { FileArchive, GitBranch, Loader2, UploadCloud, Github } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import { useImportGit, useImportGitHub, useImportZip } from "@/api/hooks";
import {
  listGitHubRepositories,
  startGitHubPrivateAccess,
  type GitHubRepository,
} from "@/api/projects";
import { inputCls } from "@/components/auth/AuthBits";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/store/ui";

export function ProjectImportDialog() {
  const mode = useUiStore((state) => state.importMode);
  const closeImport = useUiStore((state) => state.closeImport);
  const openImport = useUiStore((state) => state.openImport);
  const zip = useImportZip();
  const git = useImportGit();
  const github = useImportGitHub();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [ref, setRef] = useState("");
  const [search, setSearch] = useState("");
  const [repositories, setRepositories] = useState<GitHubRepository[]>([]);
  const [privateAccess, setPrivateAccess] = useState(false);
  const [privateAccessConfigured, setPrivateAccessConfigured] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");

  const open = mode !== null;
  const pending = zip.isPending || git.isPending || github.isPending;

  useEffect(() => {
    if (open && mode === "github") {
      void listGitHubRepositories()
        .then((result) => {
          setConnected(result.connected);
          setPrivateAccess(result.private_access);
          setPrivateAccessConfigured(result.private_access_configured);
          setRepositories(result.repositories);
        })
        .catch(() => setRepositories([]));
    }
  }, [mode, open]);

  useEffect(() => {
    if (!open) {
      setName("");
      setDescription("");
      setFile(null);
      setUrl("");
      setRef("");
      setError("");
    }
  }, [open]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      if (mode === "zip") {
        if (!file) {
          setError("Sélectionnez une archive ZIP.");
          return;
        }
        const project = await zip.mutateAsync({
          file,
          ...(name.trim() ? { name: name.trim() } : {}),
          ...(description.trim() ? { description: description.trim() } : {}),
        });
        toast.success(`Projet « ${project.name} » importé (${project.files_count} fichiers).`);
      } else if (mode === "github") {
        if (!url.trim()) {
          setError("Saisissez une URL https://github.com/owner/repo ou choisissez un dépôt.");
          return;
        }
        const project = await github.mutateAsync({
          url: url.trim(),
          ...(ref.trim() ? { ref: ref.trim() } : {}),
          ...(name.trim() ? { name: name.trim() } : {}),
          ...(description.trim() ? { description: description.trim() } : {}),
        });
        toast.success(
          `Dépôt GitHub « ${project.name} » importé (${project.files_count} fichiers).`,
        );
      } else {
        if (!url.trim()) {
          setError("Saisissez une URL Git HTTPS publique.");
          return;
        }
        const project = await git.mutateAsync({
          url: url.trim(),
          ...(name.trim() ? { name: name.trim() } : {}),
          ...(description.trim() ? { description: description.trim() } : {}),
        });
        toast.success(`Import Git de « ${project.name} » démarré.`);
      }
      closeImport();
    } catch (caught) {
      setError(friendlyApiError(caught));
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (!next ? closeImport() : undefined)}>
      <DialogContent data-testid="import-project-dialog" className="sm:max-w-[520px]">
        <DialogHeader>
          <DialogTitle>Importer un projet</DialogTitle>
          <DialogDescription>
            Le code est stocké côté backend et analysé sans être exécuté.
          </DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            data-testid="import-mode-zip"
            onClick={() => openImport("zip")}
            className={cn(
              "flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-[12.5px]",
              mode === "zip" ? "border-primary bg-primary/10" : "bg-card",
            )}
          >
            <FileArchive className="size-4" /> Archive ZIP
          </button>
          <button
            type="button"
            data-testid="import-mode-github"
            onClick={() => openImport("github")}
            className={cn(
              "flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-[12.5px]",
              mode === "github" ? "border-primary bg-primary/10" : "bg-card",
            )}
          >
            <Github className="size-4" /> GitHub
          </button>
          <button
            type="button"
            data-testid="import-mode-git"
            onClick={() => openImport("git")}
            className={cn(
              "flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-[12.5px]",
              mode === "git" ? "border-primary bg-primary/10" : "bg-card",
            )}
          >
            <GitBranch className="size-4" /> Dépôt Git
          </button>
        </div>

        <form onSubmit={submit} className="space-y-3">
          {mode === "zip" ? (
            <label className="flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed p-5 text-center hover:border-primary/60">
              <UploadCloud className="size-6 text-primary" />
              <span className="text-[12.5px] font-medium">
                {file ? file.name : "Choisir une archive .zip"}
              </span>
              <span className="text-[11px] text-muted-foreground">
                10 Mo maximum · fichiers sensibles ignorés
              </span>
              <input
                data-testid="import-zip-file"
                type="file"
                accept=".zip,application/zip"
                className="sr-only"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            </label>
          ) : mode === "github" ? (
            <div className="space-y-3">
              {connected ? (
                <>
                  <label className="text-[12px] font-medium" htmlFor="github-search">
                    Mes dépôts
                  </label>
                  <input
                    id="github-search"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Rechercher un dépôt"
                    className={inputCls}
                  />
                  <div className="max-h-36 space-y-1 overflow-y-auto rounded border p-1">
                    {repositories
                      .filter((repo) => repo.full_name.toLowerCase().includes(search.toLowerCase()))
                      .map((repo) => (
                        <button
                          type="button"
                          key={repo.full_name}
                          onClick={() => {
                            setUrl(repo.html_url);
                            setRef(repo.default_branch);
                          }}
                          className="flex w-full justify-between rounded px-2 py-1 text-left text-xs hover:bg-accent"
                        >
                          <span>{repo.full_name}</span>
                          <span>{repo.private ? "Privé" : "Public"}</span>
                        </button>
                      ))}
                    {!repositories.length && (
                      <p className="p-2 text-xs text-muted-foreground">
                        Aucun dépôt chargé. Vous pouvez coller une URL publique.
                      </p>
                    )}
                  </div>
                  {!privateAccess && privateAccessConfigured && (
                    <button
                      type="button"
                      onClick={() =>
                        void startGitHubPrivateAccess().catch((caught) =>
                          setError(friendlyApiError(caught)),
                        )
                      }
                      className="text-xs text-primary hover:underline"
                    >
                      Autoriser l'accès à mes dépôts privés
                    </button>
                  )}
                  {!privateAccessConfigured && (
                    <p className="text-[11px] text-muted-foreground">
                      L’accès aux dépôts privés n’est pas configuré par l’administrateur.
                    </p>
                  )}
                </>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Connectez-vous avec GitHub pour afficher vos dépôts. Les dépôts publics peuvent
                  aussi être importés par URL.
                </p>
              )}
              <label htmlFor="github-url" className="text-[12px] font-medium">
                URL du dépôt
              </label>
              <input
                id="github-url"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://github.com/owner/repo"
                className={inputCls}
              />
              <label htmlFor="github-ref" className="text-[12px] font-medium">
                Branche (optionnel)
              </label>
              <input
                id="github-ref"
                value={ref}
                onChange={(event) => setRef(event.target.value)}
                placeholder="main"
                className={inputCls}
              />
              <p className="text-[11px] text-muted-foreground">
                Maximum 2 000 fichiers et 20 Mio de sources analysables.
              </p>
            </div>
          ) : (
            <div className="space-y-1.5">
              <label htmlFor="git-url" className="text-[12px] font-medium">
                URL du dépôt
              </label>
              <input
                id="git-url"
                data-testid="import-git-url"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://github.com/organisation/depot.git"
                className={inputCls}
              />
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="project-name" className="text-[12px] font-medium">
              Nom du projet <span className="text-muted-foreground">(optionnel)</span>
            </label>
            <input
              id="project-name"
              data-testid="import-project-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Mon projet"
              className={inputCls}
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="project-description" className="text-[12px] font-medium">
              Description <span className="text-muted-foreground">(optionnel)</span>
            </label>
            <input
              id="project-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Description courte"
              className={inputCls}
            />
          </div>

          {error && (
            <p
              role="alert"
              className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-[12px] text-critical"
            >
              {error}
            </p>
          )}

          <DialogFooter>
            <button
              type="button"
              onClick={closeImport}
              className="rounded-md border bg-card px-4 py-2 text-[12px]"
            >
              Annuler
            </button>
            <button
              type="submit"
              data-testid="import-project-submit"
              disabled={pending}
              className="flex items-center gap-2 rounded-md bg-gradient-primary px-4 py-2 text-[12px] font-medium text-primary-foreground disabled:opacity-50"
            >
              {pending && <Loader2 className="size-3.5 animate-spin" />}
              Importer
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
