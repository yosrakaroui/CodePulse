import { createFileRoute } from "@tanstack/react-router";
import { SectionPage, meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/analysis/smells")({
  head: () => meta("Code Smells", "Problèmes de maintenabilité détectés par analyse statique."),
  component: () => (
    <SectionPage
      title="Code Smells"
      subtitle="Problèmes de maintenabilité détectés par analyse statique."
      categories={["maintainability"]}
    />
  ),
});
