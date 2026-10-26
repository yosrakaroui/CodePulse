import { createFileRoute } from "@tanstack/react-router";
import {
  Bot,
  FileCode2,
  HelpCircle,
  Loader2,
  MessageSquare,
  RefreshCw,
  ScanSearch,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import {
  useActiveProject,
  useAskProject,
  useAssistantMessages,
  useAssistantStatus,
  useExplainFinding,
  useExplainSnippet,
  useFindings,
  useProjectFiles,
  useProposeFix,
} from "@/api/hooks";
import { inputCls } from "@/components/auth/AuthBits";
import {
  AssistantHistoryList,
  AssistantStatusBadge,
  AssistantStatusBanner,
  AssistantUntrustedNote,
} from "@/components/assistant/AssistantBits";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/common/AsyncState";
import { SeverityBadge, categoryLabels } from "@/components/findings/FindingBits";
import { meta } from "@/components/layout/SectionPage";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/assistant")({
  head: () => meta("AI Assistant", "Assistant IA optionnel relié à un fournisseur configuré."),
  component: AssistantPage,
});

type AssistantMode = "question" | "snippet" | "finding";

const modes = [
  { id: "question", label: "Question projet", icon: HelpCircle },
  { id: "snippet", label: "Extrait de code", icon: FileCode2 },
  { id: "finding", label: "Finding", icon: ScanSearch },
] as const;

function parseLine(value: string): number | undefined {
  if (!value.trim()) return undefined;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : Number.NaN;
}

function AssistantPage() {
  const { project } = useActiveProject();
  const status = useAssistantStatus();
  const configured = status.data?.configured === true;
  const history = useAssistantMessages(project?.id);
  const ask = useAskProject(project?.id);
  const explain = useExplainFinding(project?.id);
  const fix = useProposeFix(project?.id);
  const snippet = useExplainSnippet(project?.id);
  const [mode, setMode] = useState<AssistantMode>("question");
  const [error, setError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [snippetQuestion, setSnippetQuestion] = useState("");
  const [snippetPath, setSnippetPath] = useState("");
  const [lineStart, setLineStart] = useState("");
  const [lineEnd, setLineEnd] = useState("");
  const [findingId, setFindingId] = useState("");
  const [findingQuestion, setFindingQuestion] = useState("");

  const files = useProjectFiles(configured && mode === "snippet" ? project?.id : undefined);
  const findings = useFindings(configured && mode === "finding" ? project?.id : undefined, {
    page_size: 100,
  });
  const fileOptions = useMemo(() => files.data ?? [], [files.data]);
  const findingOptions = useMemo(() => findings.data?.results ?? [], [findings.data]);
  const selectedFinding = findingOptions.find((finding) => finding.id === findingId);

  useEffect(() => {
    if (fileOptions.length === 0) {
      setSnippetPath("");
      return;
    }
    setSnippetPath((current) =>
      current && fileOptions.some((file) => file.path === current)
        ? current
        : (fileOptions[0]?.path ?? ""),
    );
  }, [fileOptions]);

  useEffect(() => {
    if (findingOptions.length === 0) {
      setFindingId("");
      return;
    }
    setFindingId((current) =>
      current && findingOptions.some((finding) => finding.id === current)
        ? current
        : (findingOptions[0]?.id ?? ""),
    );
  }, [findingOptions]);

  const pending = ask.isPending || explain.isPending || fix.isPending || snippet.isPending;

  const run = async (action: () => Promise<unknown>, onSuccess?: () => void) => {
    setError(null);
    try {
      await action();
      onSuccess?.();
      toast.success("Réponse du fournisseur reçue et enregistrée.");
    } catch (mutationError) {
      const message = friendlyApiError(mutationError);
      setError(message);
      toast.error(message);
    }
  };

  const submitQuestion = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) {
      setError("Saisissez une question sur le projet.");
      return;
    }
    void run(
      () => ask.mutateAsync(trimmed),
      () => setQuestion(""),
    );
  };

  const submitSnippet = (event: FormEvent) => {
    event.preventDefault();
    if (!snippetPath) {
      setError("Sélectionnez un fichier du projet.");
      return;
    }
    const start = parseLine(lineStart);
    const end = parseLine(lineEnd);
    if (Number.isNaN(start) || Number.isNaN(end)) {
      setError("Les numéros de ligne doivent être des entiers positifs.");
      return;
    }
    if (start !== undefined && end !== undefined && end < start) {
      setError("La ligne de fin précède la ligne de début.");
      return;
    }
    const focus = snippetQuestion.trim();
    void run(
      () =>
        snippet.mutateAsync({
          file_path: snippetPath,
          ...(start !== undefined ? { line_start: start } : {}),
          ...(end !== undefined ? { line_end: end } : {}),
          ...(focus ? { question: focus } : {}),
        }),
      () => setSnippetQuestion(""),
    );
  };

  const submitFinding = (kind: "explain" | "fix") => {
    if (!findingId) {
      setError("Sélectionnez un finding du projet.");
      return;
    }
    const focus = findingQuestion.trim();
    const payload = { findingId, ...(focus ? { question: focus } : {}) };
    void run(
      () => (kind === "fix" ? fix.mutateAsync(payload) : explain.mutateAsync(payload)),
      () => setFindingQuestion(""),
    );
  };

  const refresh = () => {
    void status.refetch();
    if (project) void history.refetch();
  };
  const busy = status.isFetching || history.isFetching;

  const historyBlock = history.isLoading ? (
    <LoadingBlock label="Chargement de l'historique…" />
  ) : history.isError ? (
    <ErrorBlock error={history.error} onRetry={() => void history.refetch()} />
  ) : (
    <AssistantHistoryList
      messages={history.data?.results ?? []}
      emptyTitle="Aucune réponse enregistrée"
      emptyDescription={
        configured
          ? "Posez une question ou sélectionnez un extrait : seules les réponses réelles du fournisseur sont affichées."
          : "Aucune conversation n'a été enregistrée pour ce projet avant la désactivation. Aucun contenu n'est simulé."
      }
    />
  );

  return (
    <div className="space-y-4 p-5" data-testid="assistant-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-2 text-[22px] font-semibold">
            <Bot className="size-5 text-primary" /> AI Assistant
          </h1>
          <p className="text-muted-foreground">
            {project
              ? `Assistant IA de ${project.name}, relié au fournisseur configuré côté serveur.`
              : "Sélectionnez un projet pour interroger l'assistant."}
          </p>
        </div>
        {status.data && <AssistantStatusBadge status={status.data} />}
        <button
          type="button"
          onClick={refresh}
          disabled={busy}
          className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-[12px] disabled:opacity-50"
        >
          {busy ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <RefreshCw className="size-3.5" />
          )}
          Actualiser
        </button>
      </div>

      {!project ? (
        <div className="surface">
          <EmptyBlock
            title="Aucun projet sélectionné"
            description="Importez ou sélectionnez un projet depuis la barre latérale."
          />
        </div>
      ) : status.isLoading ? (
        <LoadingBlock label="Vérification de la configuration de l'assistant…" />
      ) : status.isError ? (
        <div className="surface">
          <ErrorBlock error={status.error} onRetry={() => void status.refetch()} />
        </div>
      ) : (
        <>
          <AssistantStatusBanner status={status.data} />

          {!configured ? (
            <div className="surface overflow-hidden">
              <div className="flex items-center gap-2 border-b px-4 py-3 font-semibold">
                <MessageSquare className="size-4 text-muted-foreground" /> Historique existant
              </div>
              {historyBlock}
            </div>
          ) : (
            <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_46%]">
              <div className="surface overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
                  <div className="flex items-center gap-2 font-semibold">
                    <Sparkles className="size-4 text-primary" /> Nouvelle demande
                  </div>
                  <span className="text-[10.5px] text-muted-foreground">
                    {status.data?.provider} · {status.data?.model}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1 border-b px-3 py-2">
                  {modes.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      data-testid={`assistant-mode-${item.id}`}
                      onClick={() => {
                        setMode(item.id);
                        setError(null);
                      }}
                      className={cn(
                        "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[12px] transition",
                        mode === item.id
                          ? "bg-primary text-primary-foreground"
                          : "text-muted-foreground hover:bg-accent hover:text-foreground",
                      )}
                    >
                      <item.icon className="size-3.5" /> {item.label}
                    </button>
                  ))}
                </div>

                {error && (
                  <p
                    role="alert"
                    className="border-b border-critical/30 bg-critical/10 px-4 py-2 text-[11.5px] text-critical"
                  >
                    {error}
                  </p>
                )}

                {mode === "question" && (
                  <form onSubmit={submitQuestion} className="space-y-3 p-4">
                    <label htmlFor="assistant-question" className="text-[12px] font-medium">
                      Question sur le projet
                    </label>
                    <textarea
                      id="assistant-question"
                      data-testid="assistant-question"
                      value={question}
                      onChange={(event) => setQuestion(event.target.value)}
                      rows={5}
                      maxLength={4000}
                      placeholder="Ex. Quels findings critiques dois-je traiter en priorité ?"
                      className={`${inputCls} h-auto min-h-24 resize-y py-2 text-[12.5px]`}
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="mr-auto text-[10.5px] text-muted-foreground">
                        Le contexte se limite aux métadonnées et findings du projet.
                      </p>
                      <button
                        type="submit"
                        disabled={pending}
                        className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[12px] text-primary-foreground disabled:opacity-50"
                      >
                        {ask.isPending ? (
                          <Loader2 className="size-3.5 animate-spin" />
                        ) : (
                          <Bot className="size-3.5" />
                        )}
                        Envoyer
                      </button>
                    </div>
                    <AssistantUntrustedNote />
                  </form>
                )}

                {mode === "snippet" && (
                  <form onSubmit={submitSnippet} className="space-y-3 p-4">
                    <div className="space-y-1.5">
                      <label htmlFor="assistant-snippet-file" className="text-[12px] font-medium">
                        Fichier du projet
                      </label>
                      {files.isLoading ? (
                        <div className="flex items-center gap-2 text-[11.5px] text-muted-foreground">
                          <Loader2 className="size-3.5 animate-spin" /> Chargement des fichiers…
                        </div>
                      ) : files.isError ? (
                        <ErrorBlock error={files.error} onRetry={() => void files.refetch()} />
                      ) : fileOptions.length === 0 ? (
                        <p className="text-[11.5px] text-muted-foreground">
                          Aucun fichier importé pour ce projet.
                        </p>
                      ) : (
                        <select
                          id="assistant-snippet-file"
                          data-testid="assistant-snippet-file"
                          value={snippetPath}
                          onChange={(event) => setSnippetPath(event.target.value)}
                          className={`${inputCls} font-mono text-[12px]`}
                        >
                          {fileOptions.map((file) => (
                            <option key={file.id} value={file.path}>
                              {file.path}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="space-y-1.5">
                        <label htmlFor="assistant-line-start" className="text-[12px] font-medium">
                          Ligne de début (optionnel)
                        </label>
                        <input
                          id="assistant-line-start"
                          data-testid="assistant-line-start"
                          type="number"
                          min={1}
                          value={lineStart}
                          onChange={(event) => setLineStart(event.target.value)}
                          className={inputCls}
                          placeholder="1"
                        />
                      </div>
                      <div className="space-y-1.5">
                        <label htmlFor="assistant-line-end" className="text-[12px] font-medium">
                          Ligne de fin (optionnel)
                        </label>
                        <input
                          id="assistant-line-end"
                          data-testid="assistant-line-end"
                          type="number"
                          min={1}
                          value={lineEnd}
                          onChange={(event) => setLineEnd(event.target.value)}
                          className={inputCls}
                          placeholder="Fin du fichier"
                        />
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <label
                        htmlFor="assistant-snippet-question"
                        className="text-[12px] font-medium"
                      >
                        Question (optionnel)
                      </label>
                      <textarea
                        id="assistant-snippet-question"
                        data-testid="assistant-snippet-question"
                        value={snippetQuestion}
                        onChange={(event) => setSnippetQuestion(event.target.value)}
                        rows={3}
                        maxLength={4000}
                        placeholder="Ex. Quels risques présente ce bloc ?"
                        className={`${inputCls} h-auto min-h-16 resize-y py-2 text-[12.5px]`}
                      />
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="mr-auto text-[10.5px] text-muted-foreground">
                        Extrait borné côté serveur ; le fichier entier n'est jamais transmis.
                      </p>
                      <button
                        type="submit"
                        disabled={pending || !snippetPath}
                        className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[12px] text-primary-foreground disabled:opacity-50"
                      >
                        {snippet.isPending ? (
                          <Loader2 className="size-3.5 animate-spin" />
                        ) : (
                          <FileCode2 className="size-3.5" />
                        )}
                        Expliquer l'extrait
                      </button>
                    </div>
                    <AssistantUntrustedNote />
                  </form>
                )}

                {mode === "finding" && (
                  <div className="space-y-3 p-4">
                    {findings.isLoading ? (
                      <div className="flex items-center gap-2 text-[11.5px] text-muted-foreground">
                        <Loader2 className="size-3.5 animate-spin" /> Chargement des findings…
                      </div>
                    ) : findings.isError ? (
                      <ErrorBlock error={findings.error} onRetry={() => void findings.refetch()} />
                    ) : findingOptions.length === 0 ? (
                      <EmptyBlock
                        title="Aucun finding disponible"
                        description="Lancez une analyse depuis le dashboard pour obtenir des findings réels."
                      />
                    ) : (
                      <>
                        <div className="space-y-1.5">
                          <label htmlFor="assistant-finding" className="text-[12px] font-medium">
                            Finding du projet
                          </label>
                          <select
                            id="assistant-finding"
                            data-testid="assistant-finding"
                            value={findingId}
                            onChange={(event) => setFindingId(event.target.value)}
                            className={`${inputCls} text-[12px]`}
                          >
                            {findingOptions.map((finding) => (
                              <option key={finding.id} value={finding.id}>
                                [{finding.severity}] {finding.title} — {finding.file_path}
                                {finding.line_start ? `:${finding.line_start}` : ""}
                              </option>
                            ))}
                          </select>
                        </div>
                        {selectedFinding && (
                          <div className="rounded border bg-card/60 px-3 py-2 text-[11.5px]">
                            <div className="flex flex-wrap items-center gap-2">
                              <SeverityBadge severity={selectedFinding.severity} />
                              <span className="rounded bg-muted px-2 py-0.5 text-[10px] uppercase tracking-wide text-muted-foreground">
                                {categoryLabels[selectedFinding.category]}
                              </span>
                              <span className="text-muted-foreground">
                                {selectedFinding.analyzer} · {selectedFinding.rule_id}
                              </span>
                            </div>
                            <p className="mt-1 text-muted-foreground">{selectedFinding.message}</p>
                            <p className="mt-1 max-w-full truncate text-cyan">
                              {selectedFinding.file_path}
                              {selectedFinding.line_start ? `:${selectedFinding.line_start}` : ""}
                            </p>
                          </div>
                        )}
                        <div className="space-y-1.5">
                          <label
                            htmlFor="assistant-finding-question"
                            className="text-[12px] font-medium"
                          >
                            Question (optionnel)
                          </label>
                          <textarea
                            id="assistant-finding-question"
                            data-testid="assistant-finding-question"
                            value={findingQuestion}
                            onChange={(event) => setFindingQuestion(event.target.value)}
                            rows={3}
                            maxLength={4000}
                            placeholder="Ex. Quel est l'impact concret de ce finding ?"
                            className={`${inputCls} h-auto min-h-16 resize-y py-2 text-[12.5px]`}
                          />
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="mr-auto text-[10.5px] text-muted-foreground">
                            L'extrait autour du finding est borné et masqué côté serveur.
                          </p>
                          <button
                            type="button"
                            onClick={() => submitFinding("explain")}
                            disabled={pending || !findingId}
                            className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[12px] text-primary-foreground disabled:opacity-50"
                          >
                            {explain.isPending ? (
                              <Loader2 className="size-3.5 animate-spin" />
                            ) : (
                              <HelpCircle className="size-3.5" />
                            )}
                            Expliquer
                          </button>
                          <button
                            type="button"
                            onClick={() => submitFinding("fix")}
                            disabled={pending || !findingId}
                            className="flex items-center gap-1.5 rounded-md border bg-card px-3 py-1.5 text-[12px] disabled:opacity-50"
                          >
                            {fix.isPending ? (
                              <Loader2 className="size-3.5 animate-spin" />
                            ) : (
                              <Wrench className="size-3.5" />
                            )}
                            Proposer une correction
                          </button>
                        </div>
                        <AssistantUntrustedNote />
                      </>
                    )}
                  </div>
                )}
              </div>

              <div className="surface overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
                  <div className="flex items-center gap-2 font-semibold">
                    <MessageSquare className="size-4 text-muted-foreground" /> Historique
                  </div>
                  <span className="text-[10.5px] text-muted-foreground">
                    {history.data
                      ? `${history.data.count} réponse${history.data.count > 1 ? "s" : ""} · limite ${history.data.limit}`
                      : "—"}
                  </span>
                </div>
                <AssistantUntrustedNote className="border-b px-4 py-2" />
                {historyBlock}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
