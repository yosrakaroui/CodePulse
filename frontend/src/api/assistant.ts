import { request } from "./client";
import type { AIMessage, AIMessageKind, AssistantHistory, AssistantStatus } from "./types";

export async function getAssistantStatus(): Promise<AssistantStatus> {
  return request<AssistantStatus>("/assistant/status/");
}

export async function listAssistantMessages(
  projectId: string,
  limit = 20,
): Promise<AssistantHistory> {
  return request<AssistantHistory>(`/projects/${projectId}/assistant/messages/`, {
    query: { limit },
  });
}

export async function explainFinding(
  projectId: string,
  findingId: string,
  question?: string,
): Promise<AIMessage> {
  return request<AIMessage>(`/projects/${projectId}/assistant/findings/${findingId}/explain/`, {
    method: "POST",
    body: question?.trim() ? { question: question.trim() } : {},
  });
}

export async function proposeFix(
  projectId: string,
  findingId: string,
  question?: string,
): Promise<AIMessage> {
  return request<AIMessage>(`/projects/${projectId}/assistant/findings/${findingId}/fix/`, {
    method: "POST",
    body: question?.trim() ? { question: question.trim() } : {},
  });
}

export async function explainSnippet(
  projectId: string,
  payload: {
    file_path: string;
    line_start?: number;
    line_end?: number;
    question?: string;
  },
): Promise<AIMessage> {
  return request<AIMessage>(`/projects/${projectId}/assistant/snippet/`, {
    method: "POST",
    body: {
      file_path: payload.file_path,
      line_start: payload.line_start,
      line_end: payload.line_end,
      question: payload.question?.trim() || undefined,
    },
  });
}

export async function askProject(projectId: string, question: string): Promise<AIMessage> {
  return request<AIMessage>(`/projects/${projectId}/assistant/ask/`, {
    method: "POST",
    body: { question },
  });
}

export const assistantKindLabels: Record<AIMessageKind, string> = {
  explain_finding: "Explication de finding",
  propose_fix: "Proposition de correction",
  explain_snippet: "Explication d'extrait",
  project_question: "Question projet",
};
