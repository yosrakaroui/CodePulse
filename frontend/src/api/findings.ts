import { request } from "./client";
import type { Finding, FindingCategory, Paginated, Severity } from "./types";

export interface FindingFilters {
  severity?: Severity | null;
  category?: FindingCategory | null;
  analyzer?: string | null;
  run?: string | null;
  q?: string | null;
  include_history?: boolean;
  favorites?: boolean;
  page?: number;
  page_size?: number;
}

export interface FavoriteResult {
  finding_id: string;
  is_favorite: boolean;
}

export async function listFindings(
  projectId: string,
  filters: FindingFilters = {},
): Promise<Paginated<Finding>> {
  return request<Paginated<Finding>>(`/projects/${projectId}/findings/`, {
    query: {
      severity: filters.severity,
      category: filters.category,
      analyzer: filters.analyzer,
      run: filters.run,
      q: filters.q,
      include_history: filters.include_history ?? false,
      favorites: filters.favorites ?? false,
      page: filters.page ?? 1,
      page_size: filters.page_size ?? 100,
    },
  });
}

export async function getFinding(findingId: string): Promise<Finding> {
  return request<Finding>(`/findings/${findingId}/`);
}

export async function setFindingFavorite(
  findingId: string,
  favorite: boolean,
): Promise<FavoriteResult> {
  return request<FavoriteResult>(`/findings/${findingId}/favorite/`, {
    method: favorite ? "POST" : "DELETE",
  });
}
