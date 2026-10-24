import { createFileRoute } from "@tanstack/react-router";
import { UnavailablePage } from "@/components/common/UnavailablePage";
import { meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/cicd")({
  head: () => meta("CI/CD", "Module CI/CD désactivé par défaut."),
  component: () => (
    <UnavailablePage
      testId="cicd-page"
      title="CI/CD"
      subtitle="Pipelines, exécutions et déploiements."
      description="Le module CI/CD n'est pas exposé par le backend et reste désactivé par défaut. Aucun pipeline n'a été exécuté pour ce projet."
      bullets={[
        "Aucun endpoint de pipelines, builds ou artefacts dans le schéma OpenAPI.",
        "Aucune connexion à un fournisseur CI externe n'est configurée.",
        "Le module restera désactivé tant qu'un backend dédié et une autorisation explicite ne sont pas fournis.",
      ]}
    />
  ),
});
