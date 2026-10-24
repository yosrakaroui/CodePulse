import { request } from "./client";
import type {
  AnalysisStatus,
  DashboardHistoryPage,
  DashboardOverview,
  ProjectDashboard,
} from "./types";

export async function getDashboard(options?: {
  recent?: number;
  trend_days?: number;
}): Promise<DashboardOverview> {
  return request<DashboardOverview>("/dashboard/", {
    query: { recent: options?.recent ?? 10, trend_days: options?.trend_days ?? 30 },
  });
}

export async function getProjectDashboard(
  projectId: string,
  timeline = 20,
): Promise<ProjectDashboard> {
  return request<ProjectDashboard>(`/projects/${projectId}/dashboard/`, {
    query: { timeline },
  });
}

export async function getDashboardHistory(
  filters: {
    project?: string;
    status?: AnalysisStatus;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  } = {},
): Promise<DashboardHistoryPage> {
  return request<DashboardHistoryPage>("/dashboard/history/", {
    query: {
      project: filters.project,
      status: filters.status,
      date_from: filters.date_from,
      date_to: filters.date_to,
      page: filters.page ?? 1,
      page_size: filters.page_size ?? 20,
    },
  });
}
