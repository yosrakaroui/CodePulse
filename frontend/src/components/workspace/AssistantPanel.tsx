import { Bot, ShieldOff, X } from "lucide-react";
import { useWorkspace } from "@/store/workspace";

export function AssistantPanel() {
  const setOpen = useWorkspace((state) => state.setAssistantOpen);

  return (
    <div className="surface flex h-full min-h-0 flex-col">
      <div className="flex h-12 items-center gap-2.5 border-b px-4">
        <span className="grid size-7 place-items-center rounded-full bg-violet/80">
          <Bot className="size-4" />
        </span>
        <span className="font-semibold">AI Assistant</span>
        <span className="flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-[10.5px] text-muted-foreground">
          Désactivé
        </span>
        <button aria-label="Close assistant" className="ml-auto" onClick={() => setOpen(false)}>
          <X className="size-4 text-muted-foreground" />
        </button>
      </div>
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
        <span className="grid size-11 place-items-center rounded-full bg-violet/15 text-violet">
          <ShieldOff className="size-5" />
        </span>
        <div className="text-[13px] font-medium">Assistant IA désactivé par défaut</div>
        <p className="max-w-[260px] text-[11.5px] leading-relaxed text-muted-foreground">
          Aucun endpoint d'assistant n'est exposé par le backend et aucun fournisseur payant n'est
          configuré. Aucune conversation simulée n'est affichée.
        </p>
        <p className="max-w-[260px] text-[11px] text-muted-foreground">
          Les findings, explications et recommandations restent disponibles dans les sections
          d'analyse et les rapports.
        </p>
      </div>
      <div className="border-t p-3">
        <div className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 opacity-60">
          <input
            disabled
            placeholder="Assistant indisponible"
            className="flex-1 bg-transparent text-[12px] outline-none placeholder:text-muted-foreground"
          />
          <button type="button" aria-label="Send" disabled>
            <Bot className="size-4 text-muted-foreground" />
          </button>
        </div>
      </div>
    </div>
  );
}
