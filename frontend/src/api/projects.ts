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

export interface GitHubRepository {
  full_name: string;
  html_url: string;
  private: boolean;
  default_branch: string;
  description: string;
}

export async function listGitHubRepositories() {
  return request<{
    connected: boolean;
    private_access: boolean;
    private_access_configured: boolean;
    repositories: GitHubRepository[];
  }>("/projects/github/repositories/");
}

export async function startGitHubPrivateAccess() {
  const result = await request<{ url: string }>("/projects/github/private-access/", {
    method: "POST",
    credentials: "include",
  });
  window.location.assign(result.url);
}

export async function importGitHub(payload: {
  url: string;
  ref?: string;
  name?: string;
  description?: string;
}) {
  return request<Project>("/projects/import/github/", { method: "POST", body: payload });
}

export async function disconnectGitHubPrivateAccess() {
  await request<void>("/projects/github/disconnect/", { method: "DELETE" });
}

export async function reimportGitHub(projectId: string, ref?: string) {
  return request<Project>(`/projects/${projectId}/reimport/github/`, {
    method: "POST",
    body: ref ? { ref } : {},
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
  github: "Dépôt GitHub",
};

export const projectImportLabels: Record<string, string> = {
  pending: "Import en attente",
  running: "Import en cours",
  completed: "Prêt",
  failed: "Import échoué",
};
