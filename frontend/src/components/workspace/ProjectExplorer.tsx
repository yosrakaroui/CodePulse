import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronRight, File, Folder, FolderOpen, Loader2 } from "lucide-react";

import { useActiveProject, useFindings, useProjectFiles } from "@/api/hooks";
import type { ProjectFile } from "@/api/types";
import { ErrorBlock } from "@/components/common/AsyncState";
import { useWorkspace } from "@/store/workspace";
import { cn } from "@/lib/utils";

interface FileNode {
  name: string;
  path: string;
  children?: FileNode[];
}

function buildTree(files: ProjectFile[]): FileNode[] {
  const root: FileNode = { name: "", path: "", children: [] };
  for (const file of files) {
    const parts = file.path.split("/");
    let current = root;
    parts.forEach((part, index) => {
      const path = parts.slice(0, index + 1).join("/");
      const isLeaf = index === parts.length - 1;
      const children = current.children as FileNode[];
      let node = children.find((child) => child.path === path);
      if (!node) {
        node = isLeaf ? { name: part, path } : { name: part, path, children: [] };
        children.push(node);
      }
      current = node;
    });
  }
  const sort = (nodes: FileNode[]) => {
    nodes.sort(
      (a, b) =>
        Number(Boolean(b.children)) - Number(Boolean(a.children)) || a.name.localeCompare(b.name),
    );
    nodes.forEach((node) => node.children && sort(node.children));
  };
  sort(root.children ?? []);
  return root.children ?? [];
}

function Node({ node, depth, marked }: { node: FileNode; depth: number; marked: Set<string> }) {
  const [open, setOpen] = useState(depth < 4);
  const activeFile = useWorkspace((state) => state.activeFile);
  const openFile = useWorkspace((state) => state.openFile);

  if (node.children) {
    return (
      <div>
        <button
          onClick={() => setOpen(!open)}
          style={{ paddingLeft: 8 + depth * 14 }}
          className="flex w-full items-center gap-1.5 py-[3px] hover:bg-accent"
        >
          {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
          {open ? (
            <FolderOpen className="size-3.5 text-muted-foreground" />
          ) : (
            <Folder className="size-3.5 text-muted-foreground" />
          )}
          <span className="truncate">{node.name}</span>
        </button>
        {open &&
          node.children.map((child) => (
            <Node key={child.path} node={child} depth={depth + 1} marked={marked} />
          ))}
      </div>
    );
  }
  return (
    <button
      title={node.path}
      onClick={() => openFile(node.path)}
      style={{ paddingLeft: 22 + depth * 14 }}
      className={cn(
        "flex w-full items-center gap-1.5 py-[3px] hover:bg-accent",
        activeFile === node.path && "bg-primary/25",
      )}
    >
      <File className="size-3.5 text-muted-foreground" />
      <span className="flex-1 truncate text-left">{node.name}</span>
      {marked.has(node.path) && (
        <span className="mr-2 size-1.5 rounded-full bg-warning" title="Findings détectés" />
      )}
    </button>
  );
}

export function ProjectExplorer() {
  const { project, isLoading } = useActiveProject();
  const filesQuery = useProjectFiles(project?.id);
  const findings = useFindings(project?.id, { page_size: 100 });
  const reset = useWorkspace((state) => state.reset);
  const openFile = useWorkspace((state) => state.openFile);
  const files = useMemo(() => filesQuery.data ?? [], [filesQuery.data]);
  const tree = useMemo(() => buildTree(files), [files]);
  const marked = useMemo(
    () => new Set((findings.data?.results ?? []).map((finding) => finding.file_path)),
    [findings.data],
  );
  const lastProject = useRef<string | null>(null);

  useEffect(() => {
    if (lastProject.current === (project?.id ?? null)) return;
    lastProject.current = project?.id ?? null;
    reset();
    if (files.length) openFile(files[0]!.path);
  }, [files, openFile, project?.id, reset]);

  useEffect(() => {
    if (!files.length) return;
    const current = useWorkspace.getState().activeFile;
    if (!current || !files.some((item) => item.path === current)) {
      openFile(files[0]!.path);
    }
  }, [files, openFile]);

  return (
    <div className="hidden w-[27%] min-w-[180px] flex-col border-r md:flex">
      <div className="flex h-10 items-center justify-between gap-2 border-b px-3 font-semibold">
        <span className="truncate">Project Explorer</span>
        <span className="shrink-0 text-[10.5px] font-normal text-muted-foreground">
          {files.length} fichiers
        </span>
      </div>
      <div className="flex-1 overflow-y-auto py-1 text-[12px]">
        {!project ? (
          <p className="p-4 text-[11.5px] text-muted-foreground">Aucun projet sélectionné.</p>
        ) : filesQuery.isLoading || isLoading ? (
          <div className="flex items-center gap-2 p-4 text-[11.5px] text-muted-foreground">
            <Loader2 className="size-3.5 animate-spin" /> Chargement…
          </div>
        ) : filesQuery.isError ? (
          <ErrorBlock
            error={filesQuery.error}
            onRetry={() => void filesQuery.refetch()}
            className="p-3"
          />
        ) : tree.length === 0 ? (
          <p className="p-4 text-[11.5px] text-muted-foreground">Aucun fichier importé.</p>
        ) : (
          tree.map((node) => <Node key={node.path} node={node} depth={0} marked={marked} />)
        )}
      </div>
    </div>
  );
}
