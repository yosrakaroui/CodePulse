import { createFileRoute } from "@tanstack/react-router";
import { SectionPage, meta } from "@/components/layout/SectionPage";

export const Route = createFileRoute("/_authenticated/analysis/architecture")({
  head: () => meta("Architecture", "Bugs et problèmes de fiabilité signalés par les analyseurs."),
  component: () => (
    <SectionPage
      title="Architecture"
      subtitle="Bugs et problèmes de fiabilité signalés par les analyseurs."
      categories={["reliability"]}
    />
  ),
});
