import { API_BASE_URL } from "./config";
import { ApiError, isErrorEnvelope } from "./errors";
import { forgetSession, getAccessToken, getRefreshToken, rememberTokens } from "./session";

type QueryValue = string | number | boolean | null | undefined;

export interface ApiRequestOptions {
  method?: string;
  query?: Record<string, QueryValue>;
  body?: unknown;
  auth?: boolean;
  retryAuth?: boolean;
  signal?: AbortSignal;
  headers?: HeadersInit;
  credentials?: RequestCredentials;
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = /^https?:\/\//.test(path)
    ? new URL(path)
    : new URL(`${API_BASE_URL}/${path.replace(/^\/+/, "")}`);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    url.searchParams.set(key, String(value));
  }
  return url.toString();
}

function isBodyInit(value: unknown): value is BodyInit {
  return (
    typeof value === "string" ||
    (typeof FormData !== "undefined" && value instanceof FormData) ||
    (typeof Blob !== "undefined" && value instanceof Blob) ||
    (typeof URLSearchParams !== "undefined" && value instanceof URLSearchParams)
  );
}

function buildBody(body: unknown): { payload?: BodyInit; contentType?: string } {
  if (body === undefined) return {};
  if (isBodyInit(body)) {
    return { payload: body };
  }
  return {
    payload: JSON.stringify(body),
    contentType: "application/json",
  };
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let payload: unknown = null;
  try {
    const text = await response.clone().text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch {
        payload = text;
      }
    }
  } catch {
    payload = null;
  }
  if (isErrorEnvelope(payload)) {
    return new ApiError(
      response.status,
      payload.error.code,
      payload.error.message,
      payload.error.details,
      payload.error.request_id,
    );
  }
  return new ApiError(
    response.status,
    "http_error",
    `La requête a échoué (HTTP ${response.status}).`,
    typeof payload === "string" ? payload.slice(0, 500) : payload,
  );
}

const NETWORK_ERROR =
  "Impossible de joindre l'API. Vérifiez votre connexion et la configuration VITE_API_URL.";

let refreshPromise: Promise<string | null> | null = null;

export function refreshSession(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    const refresh = getRefreshToken();
    if (!refresh) return null;

    let response: Response;
    try {
      response = await fetch(buildUrl("/auth/refresh/"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
    } catch {
      throw new ApiError(0, "network_error", NETWORK_ERROR);
    }

    if (response.status === 400 || response.status === 401) {
      forgetSession();
      return null;
    }
    if (!response.ok) {
      throw await parseErrorResponse(response);
    }

    const payload = (await response.json()) as {
      access?: string;
      refresh?: string;
    };
    if (!payload.access) {
      forgetSession();
      return null;
    }
    rememberTokens({ access: payload.access, refresh: payload.refresh ?? null });
    return payload.access;
  })().finally(() => {
    refreshPromise = null;
  });
  return refreshPromise;
}

async function send(
  path: string,
  options: ApiRequestOptions,
  token: string | null,
): Promise<Response> {
  const { payload, contentType } = buildBody(options.body);
  const headers = new Headers(options.headers);
  if (contentType) headers.set("Content-Type", contentType);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");

  try {
    return await fetch(buildUrl(path, options.query), {
      method: options.method ?? "GET",
      headers,
      ...(payload === undefined ? {} : { body: payload }),
      ...(options.signal ? { signal: options.signal } : {}),
      ...(options.credentials ? { credentials: options.credentials } : {}),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", NETWORK_ERROR);
  }
}

async function authorizedFetch(path: string, options: ApiRequestOptions): Promise<Response> {
  const useAuth = options.auth !== false;
  const retryAuth = options.retryAuth !== false;
  let response = await send(path, options, useAuth ? getAccessToken() : null);

  if (useAuth && retryAuth && response.status === 401 && getRefreshToken()) {
    const originalError = await parseErrorResponse(response);
    const access = await refreshSession();
    if (!access) throw originalError;
    response = await send(path, options, access);
    if (response.status === 401) {
      forgetSession();
      throw await parseErrorResponse(response);
    }
  }

  return response;
}

export async function request<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const response = await authorizedFetch(path, options);
  if (!response.ok) throw await parseErrorResponse(response);
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as T;
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (encoded?.[1]) {
    try {
      return decodeURIComponent(encoded[1]);
    } catch {
      return encoded[1];
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain?.[1]?.trim() || fallback;
}

export interface DownloadedFile {
  blob: Blob;
  filename: string;
  contentType: string;
}

export async function download(
  path: string,
  options: ApiRequestOptions = {},
): Promise<DownloadedFile> {
  const response = await authorizedFetch(path, {
    ...options,
    method: "GET",
    headers: { Accept: "*/*" },
  });
  if (!response.ok) throw await parseErrorResponse(response);
  const contentType = response.headers.get("content-type") ?? "application/octet-stream";
  const fallback = path.split("/").filter(Boolean).at(-1) || "telechargement";
  return {
    blob: await response.blob(),
    filename: filenameFromDisposition(response.headers.get("content-disposition"), fallback),
    contentType,
  };
}

export function saveDownloadedFile(file: DownloadedFile): void {
  const url = URL.createObjectURL(file.blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = file.filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
