import { describe, expect, it } from "vitest";

import { ApiError, errorStatus, friendlyApiError, isErrorEnvelope } from "@/api/errors";

describe("isErrorEnvelope", () => {
  it("accepte une enveloppe conforme au backend", () => {
    expect(
      isErrorEnvelope({
        error: { code: "not_found", message: "Introuvable.", details: null, request_id: "abc" },
      }),
    ).toBe(true);
  });

  it("refuse les charges utiles incomplètes", () => {
    expect(isErrorEnvelope(null)).toBe(false);
    expect(isErrorEnvelope({ error: null })).toBe(false);
    expect(isErrorEnvelope({ error: { code: 404, message: "Introuvable." } })).toBe(false);
    expect(isErrorEnvelope({ error: { code: "not_found" } })).toBe(false);
    expect(isErrorEnvelope({ detail: "Introuvable." })).toBe(false);
  });
});

describe("friendlyApiError", () => {
  it("affiche le premier message de validation pour un 400", () => {
    const error = new ApiError(400, "validation_error", "Requête invalide.", {
      email: ["Adresse e-mail invalide."],
      password: ["Mot de passe trop court."],
    });
    expect(friendlyApiError(error)).toBe("Adresse e-mail invalide.");
  });

  it("accepte des détails de validation textuels", () => {
    const error = new ApiError(400, "validation_error", "Requête invalide.", "Champ requis.");
    expect(friendlyApiError(error)).toBe("Champ requis.");
  });

  it("distingue un identifiant incorrect d'une session expirée", () => {
    expect(friendlyApiError(new ApiError(401, "authentication_failed", "Unauthorized"))).toBe(
      "Adresse e-mail ou mot de passe incorrect.",
    );
    expect(friendlyApiError(new ApiError(401, "not_authenticated", "Unauthorized"))).toBe(
      "Votre session a expiré. Reconnectez-vous.",
    );
  });

  it("couvre 403 et 404", () => {
    expect(friendlyApiError(new ApiError(403, "forbidden", "Forbidden"))).toBe("Accès refusé.");
    expect(friendlyApiError(new ApiError(404, "not_found", "Not found"))).toBe(
      "Ressource introuvable ou accès refusé.",
    );
  });

  it("traduit les conflits connus", () => {
    expect(friendlyApiError(new ApiError(409, "analysis_in_progress", "Conflict"))).toBe(
      "Une analyse est déjà en cours pour ce projet.",
    );
    expect(friendlyApiError(new ApiError(409, "test_run_in_progress", "Conflict"))).toBe(
      "Une exécution de tests est déjà en cours pour ce projet.",
    );
    expect(friendlyApiError(new ApiError(409, "report_not_ready", "Rapport indisponible."))).toBe(
      "Rapport indisponible.",
    );
  });

  it("traduit les erreurs de disponibilité", () => {
    expect(friendlyApiError(new ApiError(429, "throttled", "Too many requests"))).toBe(
      "Trop de requêtes. Réessayez dans quelques instants.",
    );
    expect(
      friendlyApiError(new ApiError(503, "gitlab_unavailable", "GitLab est injoignable.")),
    ).toBe("GitLab est injoignable.");
    expect(friendlyApiError(new ApiError(503, "sandbox_disabled", ""))).toBe(
      "Service momentanément indisponible. Réessayez dans quelques instants.",
    );
    expect(
      friendlyApiError(
        new ApiError(504, "assistant_timeout", "Le fournisseur d'assistant n'a pas répondu."),
      ),
    ).toBe("Le fournisseur d'assistant n'a pas répondu.");
    expect(
      friendlyApiError(new ApiError(502, "assistant_invalid_response", "Réponse invalide.")),
    ).toBe("Réponse invalide.");
  });

  it("retombe sur le message backend ou un message générique", () => {
    expect(friendlyApiError(new ApiError(500, "server_error", "Erreur interne."))).toBe(
      "Erreur interne.",
    );
    expect(friendlyApiError(new Error("Panne locale"))).toBe("Panne locale");
    expect(friendlyApiError(undefined)).toBe(
      "Impossible de joindre l'API. Vérifiez votre connexion.",
    );
  });
});

describe("errorStatus", () => {
  it("extrait le statut HTTP d'une ApiError uniquement", () => {
    expect(errorStatus(new ApiError(404, "not_found", "Introuvable"))).toBe(404);
    expect(errorStatus(new Error("autre"))).toBeNull();
    expect(errorStatus("texte")).toBeNull();
  });
});
