import { createFileRoute } from "@tanstack/react-router";
import { UnavailablePage } from "@/components/common/UnavailablePage";
import { meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/deployments")({
  head: () => meta("Deployments", "Module de déploiement indisponible."),
  component: () => (
    <UnavailablePage
      testId="deployments-page"
      title="Deployments"
      subtitle="Historique des déploiements."
      description="Aucun module de déploiement n'est exposé par l'API CodePulseAI. Cette page ne présente pas d'historique fictif."
      bullets={[
        "Aucun endpoint de déploiement dans le schéma OpenAPI.",
        "Aucune cible cloud, aucun secret de déploiement et aucun service payant ne sont configurés.",
        "Les analyses et les tests restent disponibles depuis leurs sections dédiées.",
      ]}
    />
  ),
});
