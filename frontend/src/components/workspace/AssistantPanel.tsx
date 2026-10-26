import { Link } from "@tanstack/react-router";
import { Bot, Loader2, Send, ShieldOff, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { friendlyApiError } from "@/api/errors";
import {
  useActiveProject,
  useAskProject,
  useAssistantMessages,
  useAssistantStatus,
} from "@/api/hooks";
import { AssistantHistoryList, AssistantUntrustedNote } from "@/components/assistant/AssistantBits";
import { ErrorBlock, LoadingBlock } from "@/components/common/AsyncState";
import { useWorkspace } from "@/store/workspace";
import { cn } from "@/lib/utils";

export function AssistantPanel() {
  const setOpen = useWorkspace((state) => state.setAssistantOpen);
  const { project } = useActiveProject();
  const status = useAssistantStatus();
  const configured = status.data?.configured === true;
  const history = useAssistantMessages(project?.id, configured);
  const ask = useAskProject(project?.id);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) {
      setError("Saisissez une question sur le projet.");
      return;
    }
    setError(null);
    try {
      await ask.mutateAsync(trimmed);
      setQuestion("");
      toast.success("Réponse du fournisseur reçue et enregistrée.");
    } catch (mutationError) {
      const message = friendlyApiError(mutationError);
      setError(message);
      toast.error(message);
    }
  };

  return (
    <div className="surface flex h-full min-h-0 flex-col">
      <div className="flex h-12 items-center gap-2.5 border-b px-4">
        <span
          className={cn(
            "grid size-7 place-items-center rounded-full",
            configured ? "bg-violet/80" : "bg-muted",
          )}
        >
          <Bot className="size-4" />
        </span>
        <span className="font-semibold">AI Assistant</span>
        {status.data && (
          <span
            title={status.data.message || "État réel de l'assistant"}
            className={cn(
              "rounded-full px-2 py-0.5 text-[10.5px]",
              configured ? "bg-success/15 text-success" : "bg-muted text-muted-foreground",
            )}
          >
            {configured ? "On" : "Off"}
          </span>
        )}
        <button aria-label="Close assistant" className="ml-auto" onClick={() => setOpen(false)}>
          <X className="size-4 text-muted-foreground" />
        </button>
      </div>

      {status.isLoading ? (
        <LoadingBlock label="Vérification de l'assistant…" className="min-h-0 flex-1" />
      ) : status.isError ? (
        <div className="flex-1 overflow-y-auto">
          <ErrorBlock error={status.error} onRetry={() => void status.refetch()} />
        </div>
      ) : !configured ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
          <span className="grid size-11 place-items-center rounded-full bg-muted text-muted-foreground">
            <ShieldOff className="size-5" />
          </span>
          <div className="text-[13px] font-medium">Assistant IA non disponible</div>
          <p className="max-w-[260px] text-[11.5px] leading-relaxed text-muted-foreground">
            {status.data?.message || "L'assistant n'est pas configuré sur cette instance."}
          </p>
          <p className="max-w-[260px] text-[11px] text-muted-foreground">
            Aucune conversation n'est simulée. Les findings et recommandations restent consultables
            dans les sections d'analyse.
          </p>
          <Link to="/assistant" className="text-[11.5px] text-cyan hover:underline">
            Voir l'état et la configuration
          </Link>
        </div>
      ) : !project ? (
        <div className="flex flex-1 items-center justify-center p-6 text-center text-[12px] text-muted-foreground">
          Sélectionnez un projet pour interroger l'assistant.
        </div>
      ) : (
        <>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {history.isLoading ? (
              <LoadingBlock label="Chargement de l'historique…" className="min-h-0" />
            ) : history.isError ? (
              <ErrorBlock error={history.error} onRetry={() => void history.refetch()} />
            ) : (
              <AssistantHistoryList
                messages={(history.data?.results ?? []).slice(0, 5)}
                emptyTitle="Aucune réponse enregistrée"
                emptyDescription="Posez une question limitée au contexte réel du projet."
              />
            )}
          </div>
          <div className="border-t p-3">
            <form onSubmit={submit} className="space-y-2">
              {error && (
                <p role="alert" className="text-[10.5px] text-critical">
                  {error}
                </p>
              )}
              <div className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2">
                <input
                  aria-label="Question sur le projet"
                  data-testid="assistant-panel-question"
                  value={question}
                  onChange={(event) => {
                    setQuestion(event.target.value);
                    setError(null);
                  }}
                  maxLength={4000}
                  disabled={ask.isPending}
                  placeholder="Question sur le projet…"
                  className="flex-1 bg-transparent text-[12px] outline-none placeholder:text-muted-foreground disabled:opacity-60"
                />
                <button
                  type="submit"
                  aria-label="Send"
                  disabled={ask.isPending || !question.trim()}
                  className="disabled:opacity-40"
                >
                  {ask.isPending ? (
                    <Loader2 className="size-4 animate-spin text-muted-foreground" />
                  ) : (
                    <Send className="size-4 text-primary" />
                  )}
                </button>
              </div>
              <AssistantUntrustedNote />
            </form>
          </div>
        </>
      )}
    </div>
  );
}
