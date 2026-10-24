import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { download, request } from "@/api/client";
import { ApiError } from "@/api/errors";
import { downloadReport } from "@/api/reports";
import {
  forgetSession,
  getAccessToken,
  getRefreshToken,
  rememberTokens,
  useSessionStore,
} from "@/api/session";

const fetchMock = vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>();

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function errorEnvelope(status: number, code: string, message: string, details: unknown = null) {
  return json({ error: { code, message, details, request_id: "req-test" } }, status);
}

function call(index: number): { url: string; init: RequestInit } {
  const entry = fetchMock.mock.calls[index];
  if (!entry) throw new Error(`appel fetch ${index} absent`);
  const [input, init] = entry;
  return { url: String(input), init: init ?? {} };
}

beforeEach(() => {
  forgetSession();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("request", () => {
  it("ajoute le jeton Bearer et filtre les paramètres vides", async () => {
    rememberTokens({ access: "access-1", refresh: "refresh-1" });
    fetchMock.mockResolvedValue(json({ results: [] }));

    await request("/projects/", {
      query: {
        page: 1,
        page_size: 100,
        search: "",
        status: null,
        active: false,
        missing: undefined,
      },
    });

    const { url, init } = call(0);
    expect(url).toBe("http://localhost:8000/api/projects/?page=1&page_size=100&active=false");
    expect(new Headers(init.headers).get("authorization")).toBe("Bearer access-1");
    expect(new Headers(init.headers).get("accept")).toBe("application/json");
    expect(init.method).toBe("GET");
  });

  it("n'envoie pas de jeton quand auth vaut false et sérialise le JSON", async () => {
    rememberTokens({ access: "access-1", refresh: "refresh-1" });
    fetchMock.mockResolvedValue(json({ id: "u1" }));

    await request("/auth/login/", {
      method: "POST",
      auth: false,
      body: { email: "user@example.com", password: "secret-password" },
    });

    const { init } = call(0);
    expect(new Headers(init.headers).get("authorization")).toBeNull();
    expect(new Headers(init.headers).get("content-type")).toBe("application/json");
    expect(init.body).toBe(
      JSON.stringify({ email: "user@example.com", password: "secret-password" }),
    );
  });

  it("convertit l'enveloppe d'erreur en ApiError typée", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(
      errorEnvelope(404, "not_found", "Projet introuvable.", { resource: "project" }),
    );

    const failure = await request("/projects/inconnu/").catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ApiError);
    const error = failure as ApiError;
    expect(error.status).toBe(404);
    expect(error.code).toBe("not_found");
    expect(error.message).toBe("Projet introuvable.");
    expect(error.details).toEqual({ resource: "project" });
    expect(error.requestId).toBe("req-test");
  });

  it("rafraîchit une seule fois pour des 401 concurrents et persiste la rotation", async () => {
    rememberTokens({ access: "access-old", refresh: "refresh-old" });
    let refreshCalls = 0;
    let projectCalls = 0;

    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/auth/refresh/")) {
        refreshCalls += 1;
        return json({ access: "access-new", refresh: "refresh-new" });
      }
      projectCalls += 1;
      const authorization = new Headers(init?.headers).get("authorization");
      if (authorization === "Bearer access-old") {
        return errorEnvelope(401, "token_not_valid", "Jeton expiré.");
      }
      return json({ id: "p1", authorization });
    });

    const [first, second] = await Promise.all([
      request<{ authorization: string }>("/projects/p1/"),
      request<{ authorization: string }>("/projects/p2/"),
    ]);

    expect(refreshCalls).toBe(1);
    expect(projectCalls).toBe(4);
    expect(first.authorization).toBe("Bearer access-new");
    expect(second.authorization).toBe("Bearer access-new");
    expect(getAccessToken()).toBe("access-new");
    expect(getRefreshToken()).toBe("refresh-new");
    expect(sessionStorage.getItem("codepulse.refresh_token")).toBe("refresh-new");
    const refreshCall = fetchMock.mock.calls.find(([input]) =>
      String(input).includes("/auth/refresh/"),
    );
    expect(JSON.parse(String(refreshCall?.[1]?.body))).toEqual({ refresh: "refresh-old" });
  });

  it("efface la session si le refresh est rejeté et renvoie l'erreur initiale", async () => {
    rememberTokens({ access: "access-old", refresh: "refresh-old" });
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/auth/refresh/")) {
        return errorEnvelope(401, "token_not_valid", "Refresh invalide.");
      }
      return errorEnvelope(401, "token_not_valid", "Access expiré.");
    });

    const failure = await request("/projects/").catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).message).toBe("Access expiré.");
    expect(getAccessToken()).toBeNull();
    expect(getRefreshToken()).toBeNull();
    expect(sessionStorage.getItem("codepulse.refresh_token")).toBeNull();
    expect(useSessionStore.getState().status).toBe("anonymous");
  });

  it("ne tente pas de refresh sans jeton de rafraîchissement", async () => {
    rememberTokens({ access: "access-only" });
    fetchMock.mockResolvedValue(errorEnvelope(401, "not_authenticated", "Non authentifié."));

    const failure = await request("/projects/").catch((error: unknown) => error);

    expect((failure as ApiError).status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("convertit une panne réseau en ApiError 0", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));

    const failure = await request("/projects/").catch((error: unknown) => error);

    expect((failure as ApiError).status).toBe(0);
    expect((failure as ApiError).code).toBe("network_error");
  });

  it("renvoie undefined pour un 204", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(request("/projects/p1/", { method: "DELETE" })).resolves.toBeUndefined();
  });
});

describe("download", () => {
  it("télécharge un PDF avec le jeton Bearer et lit le nom de fichier encodé", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(
      new Response(new Uint8Array([0x25, 0x50, 0x44, 0x46]), {
        status: 200,
        headers: {
          "Content-Type": "application/pdf",
          "Content-Disposition": "attachment; filename*=UTF-8''rapport%20analyse.pdf",
        },
      }),
    );

    const file = await downloadReport("run-1", "pdf");

    const { url, init } = call(0);
    expect(url).toBe("http://localhost:8000/api/analyses/run-1/report.pdf");
    expect(new Headers(init.headers).get("authorization")).toBe("Bearer access-1");
    expect(new Headers(init.headers).get("accept")).toBe("*/*");
    expect(file.filename).toBe("rapport analyse.pdf");
    expect(file.contentType).toBe("application/pdf");
    expect(file.blob.size).toBe(4);
  });

  it("utilise les chemins JSON et HTML du contrat", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(
      async () =>
        new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } }),
    );

    await downloadReport("run-2", "json");
    await download("analyses/run-2/report.html");

    expect(call(0).url).toBe("http://localhost:8000/api/analyses/run-2/report/");
    expect(call(1).url).toBe("http://localhost:8000/api/analyses/run-2/report.html");
  });

  it("propage une erreur 409 de rapport non prêt", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(
      errorEnvelope(409, "report_not_ready", "Le rapport n'est pas prêt.", {
        status: "running",
      }),
    );

    const failure = await downloadReport("run-3", "pdf").catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).status).toBe(409);
    expect((failure as ApiError).code).toBe("report_not_ready");
    expect((failure as ApiError).details).toEqual({ status: "running" });
  });
});
