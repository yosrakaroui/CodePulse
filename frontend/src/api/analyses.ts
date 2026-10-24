import { request } from "./client";
import type { AnalysisCapabilities, AnalysisRun, AnalysisStatus, Paginated } from "./types";

export async function listProjectAnalyses(
  projectId: string,
  status?: AnalysisStatus,
): Promise<AnalysisRun[]> {
  const page = await request<Paginated<AnalysisRun>>(`/projects/${projectId}/analyses/`, {
    query: { page_size: 100, status },
  });
  return page.results;
}

export async function getAnalysis(analysisId: string): Promise<AnalysisRun> {
  return request<AnalysisRun>(`/analyses/${analysisId}/`);
}

export async function createAnalysis(projectId: string): Promise<AnalysisRun> {
  return request<AnalysisRun>(`/projects/${projectId}/analyses/`, {
    method: "POST",
  });
}

export async function getAnalysisCapabilities(): Promise<AnalysisCapabilities> {
  return request<AnalysisCapabilities>("/analysis/capabilities/");
}

export function isAnalysisActive(status: string): boolean {
  return status === "pending" || status === "running";
}
