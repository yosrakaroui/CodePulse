import { ChevronDown, FileArchive, GitBranch, Plus, RefreshCw } from "lucide-react";

import { useActiveProject, useReimportGitHub } from "@/api/hooks";
import { projectImportLabels, projectSourceLabels } from "@/api/projects";
import { StatusPill } from "@/components/common/AsyncState";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useProjectStore } from "@/store/project";
import { useUiStore } from "@/store/ui";
import { toast } from "sonner";

export function ProjectSwitcher() {
  const { project, projects, isLoading } = useActiveProject();
  const setSelectedProjectId = useProjectStore((state) => state.setSelectedProjectId);
  const openImport = useUiStore((state) => state.openImport);
  const reimport = useReimportGitHub();

  if (!project) {
    return (
      <div className="mx-3 mb-4 rounded-lg border bg-card p-3">
        <div className="text-[12.5px] font-medium">Aucun projet</div>
        <p className="mt-1 text-[11px] text-muted-foreground">
          Importez une archive ou un dépôt Git pour lancer une analyse.
        </p>
        <div className="mt-2 flex gap-2">
          <button
            onClick={() => openImport("zip")}
            data-testid="sidebar-import-zip"
            disabled={isLoading}
            className="flex flex-1 items-center justify-center gap-1 rounded-md bg-primary px-2 py-1.5 text-[11.5px] text-primary-foreground disabled:opacity-50"
          >
            <Plus className="size-3.5" /> ZIP
          </button>
          <button
            onClick={() => openImport("git")}
            className="flex flex-1 items-center justify-center gap-1 rounded-md border bg-card px-2 py-1.5 text-[11.5px]"
          >
            <GitBranch className="size-3.5" /> Git
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-3 mb-4 rounded-lg border bg-card p-3">
      <DropdownMenu>
        <DropdownMenuTrigger className="flex w-full items-start gap-2.5 text-left">
          <GitBranch className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
          <span className="min-w-0 flex-1">
            <span className="flex items-center gap-1.5 font-medium">
              <span className="truncate">{project.name}</span>
              <ChevronDown className="size-3.5 shrink-0 text-muted-foreground" />
            </span>
            <span className="block truncate text-[11px] text-muted-foreground">
              {project.source_type === "github"
                ? `GitHub · ${project.source_repository || project.source_url.replace("https://github.com/", "")}${project.source_ref ? ` @ ${project.source_ref}` : ""}`
                : (projectSourceLabels[project.source_type] ?? project.source_type)}
            </span>
            <span className="mt-1 flex items-center justify-between gap-2 text-[10.5px] text-muted-foreground">
              <span>
                {project.files_count} fichier{project.files_count > 1 ? "s" : ""}
              </span>
              <StatusPill
                status={project.import_status}
                label={projectImportLabels[project.import_status] ?? project.import_status}
              />
            </span>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-[230px]">
          <DropdownMenuLabel className="text-[11px] text-muted-foreground">
            Projets ({projects.length})
          </DropdownMenuLabel>
          {projects.map((item) => (
            <DropdownMenuItem
              key={item.id}
              onClick={() => setSelectedProjectId(item.id)}
              className={cn(
                "flex items-center justify-between gap-2",
                item.id === project.id && "bg-accent",
              )}
            >
              <span className="truncate">{item.name}</span>
              <StatusPill status={item.import_status} />
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => openImport("zip")}>
            <FileArchive className="size-4" /> Importer un ZIP
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => openImport("git")}>
            <GitBranch className="size-4" /> Importer un dépôt Git
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => openImport("github")}>
            <GitBranch className="size-4" /> Importer un dépôt GitHub
          </DropdownMenuItem>
          <DropdownMenuItem disabled>
            <RefreshCw className="size-4" /> La liste se rafraîchit automatiquement
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {project.source_type === "github" && (
        <button
          type="button"
          disabled={reimport.isPending}
          onClick={() =>
            reimport.mutate(
              { projectId: project.id, ...(project.source_ref ? { ref: project.source_ref } : {}) },
              {
                onSuccess: (updated) =>
                  toast.success(`Dépôt GitHub mis à jour (${updated.files_count} fichiers).`),
                onError: () => toast.error("La mise à jour GitHub a échoué."),
              },
            )
          }
          className="mt-2 flex w-full items-center justify-center gap-1 rounded border px-2 py-1.5 text-[11px] text-primary disabled:opacity-50"
        >
          <RefreshCw className={cn("size-3", reimport.isPending && "animate-spin")} /> Réimporter /
          mettre à jour
        </button>
      )}
    </div>
  );
}
