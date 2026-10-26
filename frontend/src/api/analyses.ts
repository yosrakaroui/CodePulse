import { request } from "./client";
import type {
  AnalysisCapabilities,
  AnalysisRun,
  AnalysisStatus,
  AnalyzerCapability,
  AnalyzerRunStatus,
  Paginated,
} from "./types";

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

export async function createAnalysis(
  projectId: string,
  analyzers?: string[],
): Promise<AnalysisRun> {
  return request<AnalysisRun>(`/projects/${projectId}/analyses/`, {
    method: "POST",
    ...(analyzers === undefined ? {} : { body: { analyzers } }),
  });
}

export async function getAnalysisCapabilities(): Promise<AnalysisCapabilities> {
  return request<AnalysisCapabilities>("/analysis/capabilities/");
}

export function selectableAnalyzers(
  capabilities: AnalysisCapabilities | undefined,
): AnalyzerCapability[] {
  return (capabilities?.analyzers ?? []).filter(
    (analyzer) => analyzer.enabled && analyzer.available,
  );
}

export function defaultAnalyzerSelection(capabilities: AnalysisCapabilities | undefined): string[] {
  return selectableAnalyzers(capabilities).map((analyzer) => analyzer.name);
}

export function isAnalysisActive(status: string): boolean {
  return status === "pending" || status === "running";
}

export function analyzerStatusEntries(
  raw: unknown,
): Array<{ name: string; status: AnalyzerRunStatus }> {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
  return Object.entries(raw as Record<string, unknown>)
    .filter(([, value]) => Boolean(value) && typeof value === "object" && !Array.isArray(value))
    .map(([name, value]) => ({
      name,
      status: value as AnalyzerRunStatus,
    }));
}
