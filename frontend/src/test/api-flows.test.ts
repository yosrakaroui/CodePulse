import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createAnalysis, defaultAnalyzerSelection, selectableAnalyzers } from "@/api/analyses";
import {
  askProject,
  explainFinding,
  explainSnippet,
  getAssistantStatus,
  listAssistantMessages,
  proposeFix,
} from "@/api/assistant";
import { login, logout } from "@/api/auth";
import {
  getGitHubActionsStatus,
  getGitHubWorkflowRun,
  getGitLabPipeline,
  getGitLabStatus,
  listGitHubDeployments,
  listGitHubWorkflowRuns,
  listGitLabDeployments,
  listGitLabEnvironments,
  listGitLabPipelines,
  setProjectGitLabPath,
} from "@/api/integrations";
import { getProjectFile, listProjectFiles } from "@/api/projects";
import type { AnalysisCapabilities, AnalyzerCapability } from "@/api/types";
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

describe("login", () => {
  it("mémorise l'access, persiste le refresh et publie l'utilisateur", async () => {
    fetchMock.mockResolvedValue(
      json({
        access: "access-1",
        refresh: "refresh-1",
        user: {
          id: "11111111-1111-1111-1111-111111111111",
          email: "user@example.com",
          display_name: "Utilisateur Test",
        },
      }),
    );

    const user = await login("user@example.com", "mot-de-passe-solide");

    expect(user.email).toBe("user@example.com");
    expect(getAccessToken()).toBe("access-1");
    expect(getRefreshToken()).toBe("refresh-1");
    expect(sessionStorage.getItem("codepulse.refresh_token")).toBe("refresh-1");
    expect(useSessionStore.getState().status).toBe("authenticated");
    expect(useSessionStore.getState().user?.display_name).toBe("Utilisateur Test");
    expect(JSON.parse(String(call(0).init.body))).toEqual({
      email: "user@example.com",
      password: "mot-de-passe-solide",
    });
  });
});

describe("logout", () => {
  it("révoque le refresh puis efface la session locale", async () => {
    rememberTokens({ access: "access-1", refresh: "refresh-1" });
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await logout();

    expect(call(0).url).toBe("http://localhost:8000/api/auth/logout/");
    expect(new Headers(call(0).init.headers).get("authorization")).toBe("Bearer access-1");
    expect(JSON.parse(String(call(0).init.body))).toEqual({ refresh: "refresh-1" });
    expect(getAccessToken()).toBeNull();
    expect(getRefreshToken()).toBeNull();
  });

  it("efface quand même la session locale si la révocation échoue", async () => {
    rememberTokens({ access: "access-1", refresh: "refresh-1" });
    fetchMock.mockResolvedValue(json({ error: { code: "server_error", message: "Erreur." } }, 500));

    await expect(logout()).rejects.toMatchObject({ status: 500 });
    expect(getAccessToken()).toBeNull();
    expect(sessionStorage.getItem("codepulse.refresh_token")).toBeNull();
  });
});

function capability(name: string, enabled: boolean, available: boolean): AnalyzerCapability {
  return {
    name,
    label: name,
    description: "",
    kind: "builtin",
    enabled,
    available,
    languages: [],
    applies_to_all_files: true,
    requires_network: false,
    executes_project_code: false,
    sandboxed: false,
    version: null,
    limitations: [],
    reason: "",
  };
}

function capabilities(analyzers: AnalyzerCapability[]): AnalysisCapabilities {
  return {
    analyzers,
    enabled_analyzers: analyzers.filter((item) => item.enabled).map((item) => item.name),
    limits: {},
    execution: {},
    disclaimer: "",
  };
}

describe("analysis selection", () => {
  it("envoie uniquement les analyseurs choisis", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(json({ id: "run-1", project_id: "p1", status: "pending" }));

    await createAnalysis("p1", ["python_ast", "detect_secrets"]);

    expect(call(0).url).toBe("http://localhost:8000/api/projects/p1/analyses/");
    expect(call(0).init.method).toBe("POST");
    expect(JSON.parse(String(call(0).init.body))).toEqual({
      analyzers: ["python_ast", "detect_secrets"],
    });
  });

  it("ne propose que les analyseurs activés et disponibles", () => {
    const payload = capabilities([
      capability("python_ast", true, true),
      capability("semgrep", true, false),
      capability("eslint", false, false),
    ]);

    expect(selectableAnalyzers(payload).map((item) => item.name)).toEqual(["python_ast"]);
    expect(defaultAnalyzerSelection(payload)).toEqual(["python_ast"]);
  });
});

describe("GitLab integration", () => {
  it("lit le statut réel et les endpoints en lecture seule", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/integrations/gitlab/status/")) {
        return json({
          enabled: true,
          configured: true,
          reason: "",
          message: "",
          base_url: "https://gitlab.com",
          token_configured: true,
        });
      }
      return json({
        configured: true,
        read_only: true,
        reason: "",
        message: "",
        project_path: "group/project",
        base_url: "https://gitlab.com",
        truncated: false,
        results: [],
      });
    });

    const status = await getGitLabStatus();
    await listGitLabPipelines("p1");
    await getGitLabPipeline("p1", 101);
    await listGitLabEnvironments("p1");
    await listGitLabDeployments("p1");

    expect(status.configured).toBe(true);
    expect(call(0).url).toBe("http://localhost:8000/api/integrations/gitlab/status/");
    expect(call(1).url).toBe("http://localhost:8000/api/projects/p1/gitlab/pipelines/");
    expect(call(2).url).toBe("http://localhost:8000/api/projects/p1/gitlab/pipelines/101/");
    expect(call(3).url).toBe("http://localhost:8000/api/projects/p1/gitlab/environments/");
    expect(call(4).url).toBe("http://localhost:8000/api/projects/p1/gitlab/deployments/");
    expect(new Headers(call(1).init.headers).get("authorization")).toBe("Bearer access-1");
    expect(call(1).init.method).toBe("GET");
  });

  it("enregistre le chemin GitLab par PATCH sur le projet", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(json({ id: "p1", gitlab_project_path: "group/project" }));

    const project = await setProjectGitLabPath("p1", "group/project");

    expect(call(0).url).toBe("http://localhost:8000/api/projects/p1/");
    expect(call(0).init.method).toBe("PATCH");
    expect(JSON.parse(String(call(0).init.body))).toEqual({
      gitlab_project_path: "group/project",
    });
    expect(project.gitlab_project_path).toBe("group/project");
  });
});

describe("GitHub Actions integration", () => {
  it("lit le statut, l'historique et les déploiements uniquement en GET", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(() =>
      Promise.resolve(json({ enabled: true, configured: true, read_only: true, results: [] })),
    );

    const status = await getGitHubActionsStatus();
    await listGitHubWorkflowRuns("p1");
    await getGitHubWorkflowRun("p1", 123);
    await listGitHubDeployments("p1");

    expect(status.configured).toBe(true);
    expect(call(0).url).toBe("http://localhost:8000/api/integrations/github-actions/status/");
    expect(call(1).url).toBe("http://localhost:8000/api/projects/p1/github-actions/workflows/");
    expect(call(2).url).toBe("http://localhost:8000/api/projects/p1/github-actions/workflows/123/");
    expect(call(3).url).toBe("http://localhost:8000/api/projects/p1/github-actions/deployments/");
    for (const index of [0, 1, 2, 3]) {
      const request = call(index);
      expect(request.init.method).toBe("GET");
      expect(new Headers(request.init.headers).get("authorization")).toBe("Bearer access-1");
    }
  });
});

describe("Assistant API", () => {
  it("lit le statut réel et un historique borné", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/assistant/status/")) {
        return json({
          enabled: true,
          configured: true,
          reason: "",
          message: "",
          provider: "openai_compatible",
          base_url: "http://localhost:11434/v1",
          model: "local-model",
          token_configured: false,
          timeout_seconds: 30,
        });
      }
      return json({ count: 0, limit: 20, results: [] });
    });

    const status = await getAssistantStatus();
    const history = await listAssistantMessages("p1", 5);

    expect(status.configured).toBe(true);
    expect(status.token_configured).toBe(false);
    expect(history.limit).toBe(20);
    expect(call(0).url).toBe("http://localhost:8000/api/assistant/status/");
    expect(call(1).url).toBe("http://localhost:8000/api/projects/p1/assistant/messages/?limit=5");
    expect(new Headers(call(1).init.headers).get("authorization")).toBe("Bearer access-1");
  });

  it("envoie les quatre actions vers les endpoints réels", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(async () => json({ id: "m1", kind: "project_question" }, 201));

    await explainFinding("p1", "f1", "  Pourquoi ce finding ?  ");
    await proposeFix("p1", "f1");
    await explainSnippet("p1", {
      file_path: "src/a.py",
      line_start: 2,
      line_end: 4,
      question: " Risque ? ",
    });
    await askProject("p1", "Quels findings traiter ?");

    expect(call(0).url).toBe(
      "http://localhost:8000/api/projects/p1/assistant/findings/f1/explain/",
    );
    expect(call(0).init.method).toBe("POST");
    expect(JSON.parse(String(call(0).init.body))).toEqual({ question: "Pourquoi ce finding ?" });
    expect(call(1).url).toBe("http://localhost:8000/api/projects/p1/assistant/findings/f1/fix/");
    expect(JSON.parse(String(call(1).init.body))).toEqual({});
    expect(call(2).url).toBe("http://localhost:8000/api/projects/p1/assistant/snippet/");
    expect(JSON.parse(String(call(2).init.body))).toEqual({
      file_path: "src/a.py",
      line_start: 2,
      line_end: 4,
      question: "Risque ?",
    });
    expect(call(3).url).toBe("http://localhost:8000/api/projects/p1/assistant/ask/");
    expect(JSON.parse(String(call(3).init.body))).toEqual({
      question: "Quels findings traiter ?",
    });
  });
});

describe("project files", () => {
  it("parcourt toutes les pages de fichiers", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("page=2")) {
        return json({
          count: 2,
          next: null,
          previous: "http://localhost:8000/api/projects/p1/files/?page=1",
          results: [{ id: 2, path: "src/b.py" }],
        });
      }
      return json({
        count: 2,
        next: "http://localhost:8000/api/projects/p1/files/?page=2",
        previous: null,
        results: [{ id: 1, path: "src/a.py" }],
      });
    });

    const files = await listProjectFiles("p1");

    expect(files.map((file) => file.path)).toEqual(["src/a.py", "src/b.py"]);
    expect(call(0).url).toBe("http://localhost:8000/api/projects/p1/files/?page=1&page_size=100");
    expect(call(1).url).toBe("http://localhost:8000/api/projects/p1/files/?page=2&page_size=100");
  });

  it("demande le contenu d'un fichier par son identifiant numérique", async () => {
    rememberTokens({ access: "access-1" });
    fetchMock.mockResolvedValue(json({ id: 7, path: "src/a.py", content: "print('ok')" }));

    const file = await getProjectFile("p1", 7);

    expect(call(0).url).toBe("http://localhost:8000/api/projects/p1/files/7/");
    expect(file.content).toBe("print('ok')");
  });
});
