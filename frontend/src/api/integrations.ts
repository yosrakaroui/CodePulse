import { request } from "./client";
import type {
  DeploymentListResponse,
  EnvironmentListResponse,
  GitLabStatus,
  PipelineDetailResponse,
  PipelineListResponse,
  Project,
} from "./types";

export interface GitHubActionsStatus {
  enabled: boolean;
  configured: boolean;
  reason: string;
  message: string;
  token_configured: boolean;
  read_only: boolean;
}

export interface GitHubWorkflowRun {
  id: number;
  name: string;
  status: string;
  conclusion: string;
  branch: string;
  commit_sha: string;
  run_number: number;
  created_at: string | null;
  updated_at: string | null;
  link: string;
}

export interface GitHubWorkflowList {
  read_only: boolean;
  repository: string;
  results: GitHubWorkflowRun[];
}

export interface GitHubWorkflowDetail {
  read_only: boolean;
  workflow: Record<string, unknown>;
  jobs: Array<{
    id: number;
    name: string;
    status: string;
    conclusion: string;
    started_at: string | null;
    completed_at: string | null;
    link: string;
  }>;
}

export interface GitHubDeploymentList {
  read_only: boolean;
  repository: string;
  results: Array<{
    id: number;
    environment: string;
    status: string;
    ref: string;
    commit_sha: string;
    created_at: string | null;
    updated_at: string | null;
    description: string;
    link: string;
  }>;
}

export async function getGitHubActionsStatus(): Promise<GitHubActionsStatus> {
  return request<GitHubActionsStatus>("/integrations/github-actions/status/");
}

export async function listGitHubWorkflowRuns(projectId: string): Promise<GitHubWorkflowList> {
  return request<GitHubWorkflowList>(`/projects/${projectId}/github-actions/workflows/`);
}

export async function getGitHubWorkflowRun(
  projectId: string,
  runId: number,
): Promise<GitHubWorkflowDetail> {
  return request<GitHubWorkflowDetail>(`/projects/${projectId}/github-actions/workflows/${runId}/`);
}

export async function listGitHubDeployments(projectId: string): Promise<GitHubDeploymentList> {
  return request<GitHubDeploymentList>(`/projects/${projectId}/github-actions/deployments/`);
}

export async function getGitLabStatus(): Promise<GitLabStatus> {
  return request<GitLabStatus>("/integrations/gitlab/status/");
}

export async function listGitLabPipelines(projectId: string): Promise<PipelineListResponse> {
  return request<PipelineListResponse>(`/projects/${projectId}/gitlab/pipelines/`);
}

export async function getGitLabPipeline(
  projectId: string,
  pipelineId: number,
): Promise<PipelineDetailResponse> {
  return request<PipelineDetailResponse>(`/projects/${projectId}/gitlab/pipelines/${pipelineId}/`);
}

export async function listGitLabEnvironments(projectId: string): Promise<EnvironmentListResponse> {
  return request<EnvironmentListResponse>(`/projects/${projectId}/gitlab/environments/`);
}

export async function listGitLabDeployments(projectId: string): Promise<DeploymentListResponse> {
  return request<DeploymentListResponse>(`/projects/${projectId}/gitlab/deployments/`);
}

export async function setProjectGitLabPath(projectId: string, path: string): Promise<Project> {
  return request<Project>(`/projects/${projectId}/`, {
    method: "PATCH",
    body: { gitlab_project_path: path },
  });
}

const gitlabStatusTones: Record<string, string> = {
  success: "bg-success/15 text-success",
  failed: "bg-critical/15 text-critical",
  canceled: "bg-muted text-muted-foreground",
  running: "bg-cyan/15 text-cyan",
  pending: "bg-warning/15 text-warning",
  created: "bg-muted text-muted-foreground",
  scheduled: "bg-warning/15 text-warning",
  manual: "bg-warning/15 text-warning",
  skipped: "bg-muted text-muted-foreground",
};

export function gitlabStatusTone(status: string): string {
  return gitlabStatusTones[status] ?? "bg-muted text-muted-foreground";
}

export const gitlabStatusLabels: Record<string, string> = {
  success: "succès",
  failed: "échec",
  canceled: "annulé",
  running: "en cours",
  pending: "en attente",
  created: "créé",
  scheduled: "planifié",
  manual: "manuel",
  skipped: "ignoré",
  available: "disponible",
  stopped: "arrêté",
};
