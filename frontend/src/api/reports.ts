import { download, saveDownloadedFile, type DownloadedFile } from "./client";

export type ReportFormat = "json" | "html" | "pdf";

const suffixes: Record<ReportFormat, string> = {
  json: "report/",
  html: "report.html",
  pdf: "report.pdf",
};

export async function downloadReport(
  analysisId: string,
  format: ReportFormat,
): Promise<DownloadedFile> {
  return download(`/analyses/${analysisId}/${suffixes[format]}`);
}

export async function saveReport(
  analysisId: string,
  format: ReportFormat,
): Promise<DownloadedFile> {
  const file = await downloadReport(analysisId, format);
  saveDownloadedFile(file);
  return file;
}
