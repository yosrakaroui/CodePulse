import type { components } from "./generated/schema";

type Schemas = components["schemas"];

export type User = Schemas["User"];
export type LoginResponse = Schemas["LoginResponse"];
export type TokenRefresh = Schemas["TokenRefresh"];
export type Project = Schemas["Project"];
export type ProjectFile = Schemas["ProjectFile"];
export type ProjectFileContent = Schemas["ProjectFileContent"];
export type AnalysisRun = Schemas["AnalysisRun"];
export type AnalysisCapabilities = Schemas["AnalysisCapabilities"];
export type AnalyzerCapability = Schemas["AnalyzerCapability"];
export type Finding = Schemas["Finding"];
export type Severity = Finding["severity"];
export type FindingCategory = Finding["category"];
export type Confidence = Finding["confidence"];
export type SeverityCounts = Schemas["SeverityCounts"];
export type DashboardOverview = Schemas["DashboardOverview"];
export type ProjectDashboard = Schemas["ProjectDashboard"];
export type RunSummary = Schemas["RunSummary"];
export type RunDetail = Schemas["RunDetail"];
export type ProjectHistory = Schemas["ProjectHistory"];
export type DashboardHistoryPage = Schemas["DashboardHistoryPage"];
export type DashboardHistoryRun = Schemas["DashboardHistoryRun"];
export type TestRun = Schemas["TestRunList"];
export type TestRunDetail = Schemas["TestRunDetail"];
export type TestCapabilities = Schemas["TestCapabilities"];
export type TestFrameworkCapability = Schemas["TestFrameworkCapability"];
export type Report = Schemas["Report"];

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type ProjectSource = Project["source_type"];
export type ProjectImportStatus = Project["import_status"];
export type AnalysisStatus = AnalysisRun["status"];
export type TestStatus = TestRun["status"];

export const ALL_SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
export const ALL_CATEGORIES: FindingCategory[] = [
  "security",
  "secrets",
  "quality",
  "maintainability",
  "reliability",
];
