import { request } from "./client";
import type {
  Paginated,
  Project,
  ProjectFile,
  ProjectFileContent,
  ProjectImportStatus,
} from "./types";

export async function listProjects(): Promise<Project[]> {
  const page = await request<Paginated<Project>>("/projects/", {
    query: { page_size: 100 },
  });
  return page.results;
}

export async function getProject(projectId: string): Promise<Project> {
  return request<Project>(`/projects/${projectId}/`);
}

export async function updateProject(
  projectId: string,
  payload: { name?: string; description?: string },
): Promise<Project> {
  return request<Project>(`/projects/${projectId}/`, {
    method: "PATCH",
    body: payload,
  });
}

export async function deleteProject(projectId: string): Promise<void> {
  await request<void>(`/projects/${projectId}/`, { method: "DELETE" });
}

export async function importZip(payload: {
  file: File;
  name?: string;
  description?: string;
}): Promise<Project> {
  const form = new FormData();
  form.append("file", payload.file);
  if (payload.name) form.append("name", payload.name);
  if (payload.description) form.append("description", payload.description);
  return request<Project>("/projects/import/zip/", {
    method: "POST",
    body: form,
  });
}

export async function importGit(payload: {
  url: string;
  name?: string;
  description?: string;
}): Promise<Project> {
  return request<Project>("/projects/import/git/", {
    method: "POST",
    body: payload,
  });
}

export async function listProjectFiles(projectId: string): Promise<ProjectFile[]> {
  const results: ProjectFile[] = [];
  for (let page = 1; page <= 25; page += 1) {
    const data = await request<Paginated<ProjectFile>>(`/projects/${projectId}/files/`, {
      query: { page, page_size: 100 },
    });
    results.push(...data.results);
    if (!data.next) break;
  }
  return results;
}

export async function getProjectFile(
  projectId: string,
  fileId: number,
): Promise<ProjectFileContent> {
  return request<ProjectFileContent>(`/projects/${projectId}/files/${fileId}/`);
}

export function isProjectImporting(status: ProjectImportStatus): boolean {
  return status === "pending" || status === "running";
}

export const projectSourceLabels: Record<string, string> = {
  manual: "Projet manuel",
  zip: "Archive ZIP",
  git: "Dépôt Git",
};

export const projectImportLabels: Record<string, string> = {
  pending: "Import en attente",
  running: "Import en cours",
  completed: "Prêt",
  failed: "Import échoué",
};
