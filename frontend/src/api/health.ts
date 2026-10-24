import { API_BASE_URL } from "./config";

export interface HealthReady {
  status: "ok" | "error";
  checks: Record<string, { status: string }>;
  version: string;
}

export async function getHealth(): Promise<HealthReady> {
  const response = await fetch(`${API_BASE_URL}/health/ready/`, {
    headers: { Accept: "application/json" },
  });
  const payload = (await response.json()) as HealthReady;
  return payload;
}
