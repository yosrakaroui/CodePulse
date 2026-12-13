import { refreshSession, request } from "./client";
import {
  forgetSession,
  getRefreshToken,
  rememberTokens,
  setSessionStatus,
  setSessionUser,
  useSessionStore,
} from "./session";
import type { LoginResponse, User } from "./types";

let bootstrapPromise: Promise<User | null> | null = null;

export async function login(email: string, password: string): Promise<User> {
  const response = await request<LoginResponse>("/auth/login/", {
    method: "POST",
    auth: false,
    body: { email, password },
  });
  rememberTokens({ access: response.access, refresh: response.refresh });
  setSessionUser(response.user);
  return response.user;
}

export async function exchangeOAuthCode(code: string): Promise<User> {
  const response = await request<LoginResponse>("/auth/oauth/exchange/", {
    method: "POST",
    auth: false,
    body: { code },
  });
  rememberTokens({ access: response.access, refresh: response.refresh });
  setSessionUser(response.user);
  return response.user;
}

export interface OAuthProviders {
  google: boolean;
  github: boolean;
  github_private_access: boolean;
}

export function getOAuthProviders(): Promise<OAuthProviders> {
  return request<OAuthProviders>("/auth/providers/", { auth: false });
}

export async function register(
  displayName: string,
  email: string,
  password: string,
): Promise<User> {
  await request<User>("/auth/register/", {
    method: "POST",
    auth: false,
    body: { email, password, display_name: displayName },
  });
  return login(email, password);
}

export async function fetchMe(): Promise<User> {
  const user = await request<User>("/auth/me/");
  setSessionUser(user);
  return user;
}

export async function updateProfile(payload: { display_name?: string }): Promise<User> {
  const user = await request<User>("/auth/me/", {
    method: "PATCH",
    body: payload,
  });
  setSessionUser(user);
  return user;
}

export async function logout(): Promise<void> {
  const refresh = getRefreshToken();
  try {
    if (refresh) {
      await request<void>("/auth/logout/", {
        method: "POST",
        body: { refresh },
      });
    }
  } finally {
    forgetSession();
  }
}

export async function bootstrapSession(): Promise<User | null> {
  if (bootstrapPromise) return bootstrapPromise;
  const current = useSessionStore.getState();
  if (current.status === "authenticated" && current.user) return current.user;

  bootstrapPromise = (async () => {
    if (!getRefreshToken()) {
      setSessionStatus("anonymous");
      return null;
    }
    try {
      const access = await refreshSession();
      if (!access) {
        setSessionStatus("anonymous");
        return null;
      }
      const user = await request<User>("/auth/me/");
      setSessionUser(user);
      return user;
    } catch {
      setSessionStatus("anonymous");
      return null;
    }
  })().finally(() => {
    bootstrapPromise = null;
  });

  return bootstrapPromise;
}

export async function ensureSession(): Promise<User | null> {
  const current = useSessionStore.getState();
  if (current.status === "authenticated") return current.user;
  return bootstrapSession();
}
