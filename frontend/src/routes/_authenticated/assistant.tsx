import { createFileRoute } from "@tanstack/react-router";
import { UnavailablePage } from "@/components/common/UnavailablePage";
import { meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/assistant")({
  head: () => meta("AI Assistant", "Assistant IA désactivé par défaut."),
  component: () => (
    <UnavailablePage
      testId="assistant-page"
      title="AI Assistant"
      subtitle="Explications et corrections assistées par IA."
      description="L'assistant IA reste désactivé par défaut : aucun fournisseur payant n'est configuré et aucun endpoint d'assistant n'est exposé par le backend."
      bullets={[
        "Aucune conversation, réponse ou correction n'est simulée.",
        "Les findings, recommandations et rapports produits par les analyseurs restent consultables.",
        "L'activation ultérieure nécessitera un module backend dédié et une décision explicite.",
      ]}
    />
  ),
});
