import { createFileRoute } from "@tanstack/react-router";
import { SectionPage, meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/analysis/redundancy")({
  head: () => meta("Redundancy", "Findings de catégorie qualité : duplication et règles connexes."),
  component: () => (
    <SectionPage
      title="Redundancy"
      subtitle="Findings de catégorie « qualité » : duplication et règles connexes."
      categories={["quality"]}
    />
  ),
});
