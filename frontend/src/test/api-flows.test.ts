import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { login, logout } from "@/api/auth";
import { getProjectFile, listProjectFiles } from "@/api/projects";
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
