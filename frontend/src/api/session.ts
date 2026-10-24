import { create } from "zustand";

import type { User } from "./types";

const REFRESH_KEY = "codepulse.refresh_token";

let accessToken: string | null = null;
let refreshToken: string | null = null;
let storageLoaded = false;

function storage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

function loadStoredRefresh(): string | null {
  if (storageLoaded) return refreshToken;
  storageLoaded = true;
  const stored = storage()?.getItem(REFRESH_KEY) ?? null;
  refreshToken = stored;
  return refreshToken;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getRefreshToken(): string | null {
  return loadStoredRefresh();
}

export function rememberTokens(tokens: { access: string; refresh?: string | null }): void {
  accessToken = tokens.access;
  if (tokens.refresh) {
    refreshToken = tokens.refresh;
    storageLoaded = true;
    try {
      storage()?.setItem(REFRESH_KEY, tokens.refresh);
    } catch {
      // Session storage can be disabled; the in-memory token still works for this tab.
    }
  }
}

export function forgetSession(): void {
  accessToken = null;
  refreshToken = null;
  storageLoaded = true;
  try {
    storage()?.removeItem(REFRESH_KEY);
  } catch {
    // Nothing else to clear.
  }
  useSessionStore.getState().clear();
}

type SessionStatus = "loading" | "authenticated" | "anonymous";

interface SessionState {
  user: User | null;
  status: SessionStatus;
  setUser: (user: User) => void;
  setStatus: (status: SessionStatus) => void;
  clear: () => void;
}

export const useSessionStore = create<SessionState>((set) => ({
  user: null,
  status: "loading",
  setUser: (user) => set({ user, status: "authenticated" }),
  setStatus: (status) => set({ status }),
  clear: () => set({ user: null, status: "anonymous" }),
}));

export function setSessionUser(user: User): void {
  useSessionStore.getState().setUser(user);
}

export function setSessionStatus(status: SessionStatus): void {
  useSessionStore.getState().setStatus(status);
}
