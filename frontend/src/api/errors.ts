export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: unknown;
    request_id: string;
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string;

  constructor(
    status: number,
    code: string,
    message: string,
    details: unknown = null,
    requestId = "-",
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (!value || typeof value !== "object" || !("error" in value)) return false;
  const error = (value as { error?: unknown }).error;
  return (
    !!error &&
    typeof error === "object" &&
    "code" in error &&
    "message" in error &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

function firstValidationMessage(details: unknown): string | null {
  if (typeof details === "string") return details;
  if (Array.isArray(details)) {
    for (const item of details) {
      const message = firstValidationMessage(item);
      if (message) return message;
    }
    return null;
  }
  if (details && typeof details === "object") {
    for (const value of Object.values(details)) {
      const message = firstValidationMessage(value);
      if (message) return message;
    }
  }
  return null;
}

export function friendlyApiError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 400) {
      return firstValidationMessage(error.details) || error.message;
    }
    if (error.status === 401) {
      if (error.code === "authentication_failed") {
        return "Adresse e-mail ou mot de passe incorrect.";
      }
      return "Votre session a expiré. Reconnectez-vous.";
    }
    if (error.status === 403) return "Accès refusé.";
    if (error.status === 404) return "Ressource introuvable ou accès refusé.";
    if (error.status === 409) {
      if (error.code === "analysis_in_progress") {
        return "Une analyse est déjà en cours pour ce projet.";
      }
      if (error.code === "test_run_in_progress") {
        return "Une exécution de tests est déjà en cours pour ce projet.";
      }
      return error.message || "Cette opération est impossible dans l'état actuel.";
    }
    if (error.status === 429) {
      return "Trop de requêtes. Réessayez dans quelques instants.";
    }
    if (error.status === 502 || error.status === 504) {
      return error.message || "Le service amont n'a pas répondu correctement.";
    }
    if (error.status === 503) {
      return (
        error.message || "Service momentanément indisponible. Réessayez dans quelques instants."
      );
    }
    return error.message || "La requête a échoué.";
  }
  if (error instanceof Error && error.message) return error.message;
  return "Impossible de joindre l'API. Vérifiez votre connexion.";
}

export function errorStatus(error: unknown): number | null {
  return error instanceof ApiError ? error.status : null;
}
