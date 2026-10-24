import { FileArchive, GitBranch, Loader2, UploadCloud } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import { useImportGit, useImportZip } from "@/api/hooks";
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
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");

  const open = mode !== null;
  const pending = zip.isPending || git.isPending;

  useEffect(() => {
    if (!open) {
      setName("");
      setDescription("");
      setFile(null);
      setUrl("");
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

        <div className="grid grid-cols-2 gap-2">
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
