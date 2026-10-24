import { createFileRoute } from "@tanstack/react-router";
import { SectionPage, meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/analysis/security")({
  head: () => meta("Security", "Vulnerabilités et secrets détectés par les analyseurs."),
  component: () => (
    <SectionPage
      title="Security"
      subtitle="Vulnerabilités et secrets détectés par les analyseurs."
      categories={["security", "secrets"]}
    />
  ),
});
