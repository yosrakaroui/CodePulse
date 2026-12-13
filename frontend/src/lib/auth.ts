import { login, logout, register } from "@/api/auth";

export type SocialProvider = "google" | "github";

export const socialProviders: {
  id: SocialProvider;
  label: string;
  available: boolean;
}[] = [
  { id: "google", label: "Google", available: true },
  { id: "github", label: "GitHub", available: true },
];

export class AuthUnavailableError extends Error {}

export async function signInWithProvider(provider: SocialProvider): Promise<boolean> {
  window.location.assign(
    `${import.meta.env.VITE_API_URL ?? "http://localhost:8001/api"}/auth/${provider}/login/`,
  );
  return false;
}

export async function signInWithEmail(email: string, password: string) {
  await login(email, password);
}

export async function signUpWithEmail(fullName: string, email: string, password: string) {
  await register(fullName, email, password);
  return { needsConfirmation: false };
}

export async function sendPasswordReset(_email: string) {
  throw new AuthUnavailableError(
    "La réinitialisation par e-mail n'est pas disponible avec cette API. Contactez l'administrateur du workspace.",
  );
}

export async function signOut() {
  await logout();
}

export const passwordRules = [
  { label: "At least 10 characters", test: (p: string) => p.length >= 10 },
  { label: "One uppercase letter", test: (p: string) => /[A-Z]/.test(p) },
  { label: "One number", test: (p: string) => /\d/.test(p) },
];
