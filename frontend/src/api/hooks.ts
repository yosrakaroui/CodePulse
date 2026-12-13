import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";

import {
  getAnalysisCapabilities,
  createAnalysis,
  getAnalysis,
  isAnalysisActive,
  listProjectAnalyses,
} from "./analyses";
import { logout, updateProfile } from "./auth";
import { getDashboard, getDashboardHistory, getProjectDashboard } from "./dashboard";
import { getHealth } from "./health";
import {
  getAssistantStatus,
  explainFinding,
  explainSnippet,
  askProject,
  listAssistantMessages,
  proposeFix,
} from "./assistant";
import {
  getGitHubActionsStatus,
  getGitHubWorkflowRun,
  listGitHubDeployments,
  listGitHubWorkflowRuns,
  getGitLabPipeline,
  getGitLabStatus,
  listGitLabDeployments,
  listGitLabEnvironments,
  listGitLabPipelines,
  setProjectGitLabPath,
} from "./integrations";
import { listFindings, setFindingFavorite, type FindingFilters } from "./findings";
import {
  getProjectFile,
  importGit,
  importGitHub,
  reimportGitHub,
  importZip,
  isProjectImporting,
  listProjectFiles,
  listProjects,
} from "./projects";
import { queryKeys } from "./queryKeys";
import { downloadReport, type ReportFormat } from "./reports";
import { saveDownloadedFile } from "./client";
import {
  createTestRun,
  getTestingCapabilities,
  getTestRun,
  isTestActive,
  listTestRuns,
} from "./testing";
import type { AnalysisStatus, AnalysisRun, Finding, Paginated, Project, TestStatus } from "./types";
import { useProjectStore } from "@/store/project";

export function useProjects() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: listProjects,
    refetchInterval: (query) =>
      query.state.data?.some((project) => isProjectImporting(project.import_status)) ? 2500 : false,
  });
}

export function useActiveProject() {
  const query = useProjects();
  const selectedProjectId = useProjectStore((state) => state.selectedProjectId);
  const setSelectedProjectId = useProjectStore((state) => state.setSelectedProjectId);
  const projects = useMemo(() => query.data ?? [], [query.data]);
  const project = projects.find((item) => item.id === selectedProjectId) ?? projects[0] ?? null;

  useEffect(() => {
    if (!projects.length) {
      if (selectedProjectId) setSelectedProjectId(null);
      return;
    }
    if (!selectedProjectId || !projects.some((item) => item.id === selectedProjectId)) {
      setSelectedProjectId(projects[0]?.id ?? null);
    }
  }, [projects, selectedProjectId, setSelectedProjectId]);

  return { ...query, projects, project, selectedProjectId: project?.id ?? null };
}

export function useProjectFiles(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.projectFiles(projectId ?? ""),
    queryFn: () => listProjectFiles(projectId as string),
    enabled: !!projectId,
    staleTime: 30_000,
  });
}

export function useFileContent(projectId: string | undefined, fileId: number | undefined) {
  return useQuery({
    queryKey: queryKeys.projectFile(projectId ?? "", fileId ?? -1),
    queryFn: () => getProjectFile(projectId as string, fileId as number),
    enabled: !!projectId && fileId !== undefined,
    staleTime: 5 * 60_000,
  });
}

export function useDashboardOverview() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => getDashboard({ recent: 8, trend_days: 30 }),
    staleTime: 15_000,
  });
}

export function useProjectDashboard(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.projectDashboard(projectId ?? ""),
    queryFn: () => getProjectDashboard(projectId as string, 20),
    enabled: !!projectId,
    refetchInterval: (query) => (query.state.data?.active_run ? 3000 : false),
  });
}

export function useDashboardHistory(
  filters: {
    project?: string;
    status?: AnalysisStatus;
    date_from?: string;
    date_to?: string;
    page?: number;
  },
  enabled = true,
) {
  const query = useQuery({
    queryKey: queryKeys.history(filters),
    queryFn: () => getDashboardHistory({ ...filters, page_size: 20 }),
    enabled,
    placeholderData: keepPreviousData,
  });
  return query;
}

export function useProjectAnalyses(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.analyses(projectId ?? ""),
    queryFn: () => listProjectAnalyses(projectId as string),
    enabled: !!projectId,
  });
}

export function useAnalysis(analysisId: string | null | undefined) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.analysis(analysisId ?? ""),
    queryFn: () => getAnalysis(analysisId as string),
    enabled: !!analysisId,
    refetchInterval: (current) =>
      current.state.data && isAnalysisActive(current.state.data.status) ? 2000 : false,
  });

  const status = query.data?.status;
  const projectId = query.data?.project_id;

  useEffect(() => {
    if (!analysisId || !status || isAnalysisActive(status)) return;
    if (projectId) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projectDashboard(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.analyses(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.findingsBase(projectId) });
    }
    void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    void queryClient.invalidateQueries({ queryKey: queryKeys.historyBase });
  }, [analysisId, projectId, queryClient, status]);

  return query;
}

export function useCreateAnalysis() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, analyzers }: { projectId: string; analyzers?: string[] }) =>
      createAnalysis(projectId, analyzers),
    onSuccess: (run) => {
      queryClient.setQueryData(queryKeys.analysis(run.id), run);
      void queryClient.invalidateQueries({ queryKey: queryKeys.analyses(run.project_id) });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.projectDashboard(run.project_id),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
  });
}

export function useAnalysisCapabilities() {
  return useQuery({
    queryKey: queryKeys.capabilities,
    queryFn: getAnalysisCapabilities,
    staleTime: 5 * 60_000,
  });
}

export function useFindings(projectId: string | undefined, filters: FindingFilters) {
  return useQuery({
    queryKey: queryKeys.findings(projectId ?? "", filters),
    queryFn: () => listFindings(projectId as string, filters),
    enabled: !!projectId,
    placeholderData: keepPreviousData,
  });
}

export function useFavoriteFinding(projectId: string | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findingId, favorite }: { findingId: string; favorite: boolean }) =>
      setFindingFavorite(findingId, favorite),
    onMutate: async ({ findingId, favorite }) => {
      if (!projectId) return;
      await queryClient.cancelQueries({ queryKey: queryKeys.findingsBase(projectId) });
      const previous = queryClient.getQueriesData<Paginated<Finding>>({
        queryKey: queryKeys.findingsBase(projectId),
      });
      queryClient.setQueriesData<Paginated<Finding>>(
        { queryKey: queryKeys.findingsBase(projectId) },
        (data) =>
          data
            ? {
                ...data,
                results: data.results.map((finding) =>
                  finding.id === findingId ? { ...finding, is_favorite: favorite } : finding,
                ),
              }
            : data,
      );
      return { previous };
    },
    onError: (_error, _variables, context) => {
      for (const [key, data] of context?.previous ?? []) {
        queryClient.setQueryData(key, data);
      }
    },
    onSettled: () => {
      if (projectId) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.findingsBase(projectId) });
      }
    },
  });
}

export function useImportZip() {
  const queryClient = useQueryClient();
  const setSelectedProjectId = useProjectStore((state) => state.setSelectedProjectId);
  return useMutation({
    mutationFn: importZip,
    onSuccess: (project) => {
      setSelectedProjectId(project.id);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useImportGit() {
  const queryClient = useQueryClient();
  const setSelectedProjectId = useProjectStore((state) => state.setSelectedProjectId);
  return useMutation({
    mutationFn: importGit,
    onSuccess: (project) => {
      setSelectedProjectId(project.id);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useImportGitHub() {
  const queryClient = useQueryClient();
  const setSelectedProjectId = useProjectStore((state) => state.setSelectedProjectId);
  return useMutation({
    mutationFn: importGitHub,
    onSuccess: (project) => {
      setSelectedProjectId(project.id);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useReimportGitHub() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, ref }: { projectId: string; ref?: string }) =>
      reimportGitHub(projectId, ref),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projectFiles(project.id) });
    },
  });
}

export function useTestingCapabilities() {
  return useQuery({
    queryKey: queryKeys.testingCapabilities,
    queryFn: getTestingCapabilities,
    staleTime: 5 * 60_000,
  });
}

export function useTestRuns(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.testRuns(projectId ?? ""),
    queryFn: () => listTestRuns(projectId as string),
    enabled: !!projectId,
    refetchInterval: (query) =>
      query.state.data?.some((run) => isTestActive(run.status)) ? 2500 : false,
  });
}

export function useTestRun(testRunId: string | null | undefined) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.testRun(testRunId ?? ""),
    queryFn: () => getTestRun(testRunId as string),
    enabled: !!testRunId,
    refetchInterval: (current) =>
      current.state.data && isTestActive(current.state.data.status) ? 2000 : false,
  });

  const projectId = query.data?.project_id;
  const status = query.data?.status;
  useEffect(() => {
    if (!testRunId || !status || isTestActive(status)) return;
    if (projectId) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.testRuns(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projectDashboard(projectId) });
    }
  }, [projectId, queryClient, status, testRunId]);

  return query;
}

export function useCreateTestRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, framework }: { projectId: string; framework?: string }) =>
      createTestRun(projectId, framework),
    onSuccess: (run) => {
      queryClient.setQueryData(queryKeys.testRun(run.id), run);
      void queryClient.invalidateQueries({ queryKey: queryKeys.testRuns(run.project_id) });
    },
  });
}

export function useDownloadReport() {
  return useMutation({
    mutationFn: ({ analysisId, format }: { analysisId: string; format: ReportFormat }) =>
      downloadReport(analysisId, format),
    onSuccess: (file) => saveDownloadedFile(file),
  });
}

export function useGitLabStatus() {
  return useQuery({
    queryKey: queryKeys.gitlabStatus,
    queryFn: getGitLabStatus,
    staleTime: 60_000,
  });
}

export function useGitHubActionsStatus() {
  return useQuery({
    queryKey: queryKeys.githubActionsStatus,
    queryFn: getGitHubActionsStatus,
    staleTime: 60_000,
  });
}

export function useGitHubWorkflowRuns(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.githubWorkflowRuns(projectId ?? ""),
    queryFn: () => listGitHubWorkflowRuns(projectId as string),
    enabled: Boolean(projectId) && enabled,
    staleTime: 30_000,
  });
}

export function useGitHubDeployments(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.githubDeployments(projectId ?? ""),
    queryFn: () => listGitHubDeployments(projectId as string),
    enabled: Boolean(projectId) && enabled,
    staleTime: 30_000,
  });
}

export function useGitHubWorkflowRun(
  projectId: string | undefined,
  runId: number | null,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.githubWorkflowRun(projectId ?? "", runId ?? -1),
    queryFn: () => getGitHubWorkflowRun(projectId as string, runId as number),
    enabled: Boolean(projectId) && runId !== null && enabled,
    staleTime: 30_000,
  });
}

export function useGitLabPipelines(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.gitlabPipelines(projectId ?? ""),
    queryFn: () => listGitLabPipelines(projectId as string),
    enabled: !!projectId && enabled,
    staleTime: 15_000,
  });
}

export function useGitLabPipeline(
  projectId: string | undefined,
  pipelineId: number | null,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.gitlabPipeline(projectId ?? "", pipelineId ?? -1),
    queryFn: () => getGitLabPipeline(projectId as string, pipelineId as number),
    enabled: !!projectId && pipelineId !== null && enabled,
    staleTime: 15_000,
  });
}

export function useGitLabEnvironments(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.gitlabEnvironments(projectId ?? ""),
    queryFn: () => listGitLabEnvironments(projectId as string),
    enabled: !!projectId && enabled,
    staleTime: 15_000,
  });
}

export function useGitLabDeployments(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.gitlabDeployments(projectId ?? ""),
    queryFn: () => listGitLabDeployments(projectId as string),
    enabled: !!projectId && enabled,
    staleTime: 15_000,
  });
}

export function useSetProjectGitLabPath() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, path }: { projectId: string; path: string }) =>
      setProjectGitLabPath(projectId, path),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.gitlabPipelines(project.id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.gitlabEnvironments(project.id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.gitlabDeployments(project.id) });
    },
  });
}

export function useAssistantStatus() {
  return useQuery({
    queryKey: queryKeys.assistantStatus,
    queryFn: getAssistantStatus,
    staleTime: 60_000,
  });
}

export function useAssistantMessages(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: queryKeys.assistantMessages(projectId ?? ""),
    queryFn: () => listAssistantMessages(projectId as string),
    enabled: !!projectId && enabled,
    staleTime: 10_000,
  });
}

export function useExplainFinding(projectId: string | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findingId, question }: { findingId: string; question?: string }) =>
      explainFinding(projectId as string, findingId, question),
    onSuccess: () => {
      if (projectId) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.assistantMessages(projectId),
        });
      }
    },
  });
}

export function useProposeFix(projectId: string | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ findingId, question }: { findingId: string; question?: string }) =>
      proposeFix(projectId as string, findingId, question),
    onSuccess: () => {
      if (projectId) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.assistantMessages(projectId),
        });
      }
    },
  });
}

export function useExplainSnippet(projectId: string | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      file_path: string;
      line_start?: number;
      line_end?: number;
      question?: string;
    }) => explainSnippet(projectId as string, payload),
    onSuccess: () => {
      if (projectId) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.assistantMessages(projectId),
        });
      }
    },
  });
}

export function useAskProject(projectId: string | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (question: string) => askProject(projectId as string, question),
    onSuccess: () => {
      if (projectId) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.assistantMessages(projectId),
        });
      }
    },
  });
}

export function useApiHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: getHealth,
    refetchInterval: 60_000,
    retry: false,
  });
}

export function useSignOut() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: logout,
    onSettled: () => {
      useProjectStore.getState().setSelectedProjectId(null);
      queryClient.clear();
    },
  });
}

export function useUpdateProfile() {
  return useMutation({
    mutationFn: (payload: { display_name?: string }) => updateProfile(payload),
  });
}

export type { AnalysisStatus, AnalysisRun, Project, TestStatus };
