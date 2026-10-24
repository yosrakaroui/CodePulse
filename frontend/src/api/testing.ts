import { request } from "./client";
import type { Paginated, TestCapabilities, TestRun, TestRunDetail, TestStatus } from "./types";

export async function getTestingCapabilities(): Promise<TestCapabilities> {
  return request<TestCapabilities>("/testing/capabilities/");
}

export async function listTestRuns(projectId: string, status?: TestStatus): Promise<TestRun[]> {
  const page = await request<Paginated<TestRun>>(`/projects/${projectId}/test-runs/`, {
    query: { page_size: 100, status },
  });
  return page.results;
}

export async function getTestRun(testRunId: string): Promise<TestRunDetail> {
  return request<TestRunDetail>(`/test-runs/${testRunId}/`);
}

export async function createTestRun(projectId: string, framework?: string): Promise<TestRunDetail> {
  return request<TestRunDetail>(`/projects/${projectId}/test-runs/`, {
    method: "POST",
    body: framework ? { framework } : {},
  });
}

export function isTestActive(status: string): boolean {
  return status === "pending" || status === "running";
}
