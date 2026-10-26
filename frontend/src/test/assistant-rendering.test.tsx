import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { AIMessage } from "@/api/types";
import { AssistantAnswer, AssistantHistoryList } from "@/components/assistant/AssistantBits";

const message: AIMessage = {
  id: "11111111-1111-1111-1111-111111111111",
  project_id: "22222222-2222-2222-2222-222222222222",
  finding_id: null,
  kind: "project_question",
  prompt: "Que faire ?",
  response:
    '<img src=x onerror="alert(1)"> <script>alert("xss")</script>\nLigne suivante <b>test</b>',
  provider: "openai_compatible",
  model: "modele-test",
  truncated: true,
  file_path: "",
  line_start: null,
  line_end: null,
  created_at: "2026-10-25T12:00:00Z",
};

describe("AssistantAnswer", () => {
  it("affiche la réponse du modèle comme texte brut sans injecter de HTML", () => {
    const { container } = render(<AssistantAnswer message={message} />);

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    const response = screen.getByTestId("assistant-answer-response");
    expect(response.textContent).toContain('<img src=x onerror="alert(1)">');
    expect(response.textContent).toContain('<script>alert("xss")</script>');
    expect(screen.getByText("réponse tronquée")).toBeInTheDocument();
    expect(screen.getByText(/Que faire \?/)).toBeInTheDocument();
  });

  it("n'invente aucune réponse quand l'historique est vide", () => {
    render(<AssistantHistoryList messages={[]} emptyTitle="Aucune réponse enregistrée" />);

    expect(screen.getByText("Aucune réponse enregistrée")).toBeInTheDocument();
    expect(screen.queryByTestId("assistant-answer")).toBeNull();
  });
});
