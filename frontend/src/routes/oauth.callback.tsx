import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { ensureSession, exchangeOAuthCode } from "@/api/auth";
import { AuthLayout } from "@/components/auth/AuthBits";

export const Route = createFileRoute("/oauth/callback")({ component: OAuthCallbackPage });

function OAuthCallbackPage() {
  const navigate = useNavigate();
  const handled = useRef(false);
  const [message, setMessage] = useState("Finalisation de la connexion…");

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;

    const params = new URLSearchParams(window.location.hash.slice(1));
    const code = params.get("code");
    const privateAccess = params.get("github_private");
    window.history.replaceState(null, "", window.location.pathname);
    if (privateAccess) {
      setMessage("Accès GitHub autorisé. Revenez à votre projet pour importer le dépôt privé.");
      window.setTimeout(() => void navigate({ to: "/", replace: true }), 1200);
      return;
    }
    if (!code) {
      void ensureSession()
        .then((user) => {
          if (user) {
            return navigate({ to: "/", replace: true });
          }
          setMessage(
            "Code de connexion absent ou expiré. Recommencez depuis la page de connexion.",
          );
        })
        .catch(() =>
          setMessage(
            "Code de connexion absent ou expiré. Recommencez depuis la page de connexion.",
          ),
        );
      return;
    }
    void exchangeOAuthCode(code)
      .then(() => navigate({ to: "/", replace: true }))
      .catch(() => setMessage("La connexion a échoué. Recommencez depuis la page de connexion."));
  }, [navigate]);

  return (
    <AuthLayout title="Connexion sécurisée" subtitle={message}>
      <a href="/login" className="text-primary hover:underline">
        Retour à la connexion
      </a>
    </AuthLayout>
  );
}
