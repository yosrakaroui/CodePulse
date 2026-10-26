import { AlertTriangle, CheckCircle2, Clock, ShieldAlert, XCircle } from "lucide-react";

import { assistantKindLabels } from "@/api/assistant";
import type { AIMessage, AssistantStatus } from "@/api/types";
import { EmptyBlock, StatusPill } from "@/components/common/AsyncState";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

export function AssistantStatusBadge({ status }: { status: AssistantStatus | undefined }) {
  if (!status) return null;
  if (status.configured) {
    return <StatusPill status="completed" label="Assistant configuré" />;
  }
  return (
    <StatusPill
      status={status.enabled ? "failed" : "anonymous"}
      label={status.enabled ? "Configuration incomplète" : "Assistant désactivé"}
    />
  );
}

export function AssistantStatusBanner({ status }: { status: AssistantStatus | undefined }) {
  if (!status) return null;
  if (status.configured) {
    return (
      <div className="surface flex flex-wrap items-center gap-2 p-3 text-[11.5px]">
        <CheckCircle2 className="size-4 shrink-0 text-success" />
        <span className="font-medium">Assistant IA configuré</span>
        <span className="text-muted-foreground">
          {status.provider} · {status.model || "modèle inconnu"} ·{" "}
          {status.base_url || "URL non exposée"}
        </span>
        <span className="ml-auto text-muted-foreground">
          Extraits bornés et masqués côté serveur · aucune exécution de code
        </span>
      </div>
    );
  }
  return (
    <div className="surface border-warning/40 p-4 text-[11.5px]">
      <div className="flex items-start gap-2">
        {status.enabled ? (
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
        ) : (
          <XCircle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
        )}
        <div className="min-w-0">
          <div className="font-medium">
            {status.enabled ? "Assistant activé mais non configuré" : "Assistant IA désactivé"}
          </div>
          <p className="mt-0.5 text-muted-foreground">{status.message}</p>
          <p className="mt-2 text-muted-foreground">
            Renseignez <code className="font-mono">ASSISTANT_ENABLED=true</code>,{" "}
            <code className="font-mono">ASSISTANT_BASE_URL</code> et{" "}
            <code className="font-mono">ASSISTANT_MODEL</code> côté serveur (
            <code className="font-mono">ASSISTANT_PROVIDER=openai_compatible</code>).{" "}
            <code className="font-mono">ASSISTANT_API_KEY</code> reste optionnelle pour un serveur
            local compatible Ollama. Aucun appel réseau n'est effectué sans configuration complète.
          </p>
        </div>
      </div>
    </div>
  );
}

export function AssistantAnswer({ message }: { message: AIMessage }) {
  const location =
    message.file_path +
    (message.line_start
      ? `:${message.line_start}${message.line_end && message.line_end !== message.line_start ? `-${message.line_end}` : ""}`
      : "");
  return (
    <article className="space-y-2 p-4" data-testid="assistant-answer">
      <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
        <span className="rounded bg-violet/15 px-2 py-0.5 font-medium text-violet">
          {assistantKindLabels[message.kind]}
        </span>
        <span className="flex items-center gap-1">
          <Clock className="size-3" /> {formatDate(message.created_at)}
        </span>
        <span className="font-mono text-[10px]">
          {message.provider} · {message.model}
        </span>
        {message.truncated && (
          <span className="rounded bg-warning/15 px-1.5 py-0.5 text-warning">réponse tronquée</span>
        )}
        {location && (
          <span className="max-w-[280px] truncate text-cyan" title={location}>
            {location}
          </span>
        )}
      </div>
      <div className="rounded border bg-card/60 px-3 py-2 text-[11.5px] text-muted-foreground">
        <span className="font-medium text-foreground">Demande : </span>
        <span className="whitespace-pre-wrap break-words">{message.prompt}</span>
      </div>
      <pre
        data-testid="assistant-answer-response"
        className="max-h-[420px] overflow-auto whitespace-pre-wrap break-words rounded border bg-editor px-3 py-2 font-sans text-[12px] leading-relaxed"
      >
        {message.response}
      </pre>
    </article>
  );
}

export function AssistantHistoryList({
  messages,
  emptyTitle = "Aucune conversation enregistrée",
  emptyDescription = "Les réponses réelles du fournisseur apparaîtront ici, dans la limite de l'historique configuré.",
}: {
  messages: AIMessage[];
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  if (messages.length === 0) {
    return <EmptyBlock title={emptyTitle} description={emptyDescription} />;
  }
  return (
    <div className="divide-y">
      {messages.map((message) => (
        <AssistantAnswer key={message.id} message={message} />
      ))}
    </div>
  );
}

export function AssistantUntrustedNote({ className }: { className?: string }) {
  return (
    <p className={cn("flex items-start gap-1.5 text-[10.5px] text-muted-foreground", className)}>
      <ShieldAlert className="mt-0.5 size-3 shrink-0" />
      Les réponses du modèle sont affichées comme texte brut, jamais exécutées ni interprétées comme
      du HTML. Vérifiez-les avant toute modification du code.
    </p>
  );
}
