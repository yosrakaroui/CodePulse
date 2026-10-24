import { useMemo, useState, type ReactNode } from "react";
import { Copy, FileCode, Loader2, Maximize2, Minimize2, X } from "lucide-react";
import { toast } from "sonner";

import { useActiveProject, useFileContent, useFindings, useProjectFiles } from "@/api/hooks";
import { friendlyApiError } from "@/api/errors";
import type { Finding, Severity } from "@/api/types";
import { severityLabels } from "@/components/findings/FindingBits";
import { ErrorBlock } from "@/components/common/AsyncState";
import { useWorkspace } from "@/store/workspace";
import { cn } from "@/lib/utils";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

const KEYWORDS =
  /^(import|from|export|class|private|public|constructor|return|let|const|if|new|true|false|null|undefined|any|string|never|unknown|number|async|await|def|function|interface|type)$/;
const TOKEN = /(\/\/.*$|#.*$)|('[^']*'|`[^`]*`|"[^"]*")|(@\w+)|(\b[A-Za-z_]\w*\b)|(\s+|.)/g;

function highlight(line: string): ReactNode[] {
  const out: ReactNode[] = [];
  let match: RegExpExecArray | null;
  let index = 0;
  TOKEN.lastIndex = 0;
  while ((match = TOKEN.exec(line))) {
    const [token, comment, text, decorator, word] = match;
    let cls = "";
    if (comment) cls = "text-tok-com italic";
    else if (text) cls = "text-tok-str";
    else if (decorator) cls = "text-tok-dec";
    else if (word) {
      if (KEYWORDS.test(word)) cls = "text-tok-key";
      else if (/^[A-Z]/.test(word)) cls = "text-tok-type";
      else if (line[match.index + word.length] === "(" || line[match.index + word.length] === "<")
        cls = "text-tok-fn";
    }
    out.push(
      <span key={index++} className={cls}>
        {token}
      </span>,
    );
    if (match.index === TOKEN.lastIndex) TOKEN.lastIndex++;
  }
  return out;
}

const lineTones: Record<Severity, string> = {
  critical: "bg-critical/15",
  high: "bg-critical/10",
  medium: "bg-warning/10",
  low: "bg-cyan/10",
  info: "bg-success/10",
};

export function CodeEditor() {
  const { openTabs, activeFile, openFile, closeTab } = useWorkspace();
  const { project } = useActiveProject();
  const files = useProjectFiles(project?.id);
  const file = files.data?.find((item) => item.path === activeFile);
  const content = useFileContent(project?.id, file?.id);
  const findings = useFindings(project?.id, { page_size: 100 });
  const [expanded, setExpanded] = useState(false);

  const fileFindings = useMemo(
    () => (findings.data?.results ?? []).filter((finding) => finding.file_path === activeFile),
    [activeFile, findings.data],
  );
  const byLine = useMemo(() => {
    const map = new Map<number, Finding[]>();
    for (const finding of fileFindings) {
      if (!finding.line_start) continue;
      const list = map.get(finding.line_start) ?? [];
      list.push(finding);
      map.set(finding.line_start, list);
    }
    return map;
  }, [fileFindings]);

  const code = content.data?.content ?? "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      toast.success("Code copié dans le presse-papiers.");
    } catch (error) {
      toast.error(`Copie impossible : ${friendlyApiError(error)}`);
    }
  };

  return (
    <div
      className={cn(
        "flex min-w-0 flex-1 flex-col bg-editor",
        expanded && "fixed inset-4 z-50 rounded-xl border",
      )}
    >
      <div className="flex h-10 items-center border-b">
        <div className="flex flex-1 overflow-x-auto">
          {openTabs.map((tab) => (
            <div
              key={tab}
              className={cn(
                "flex shrink-0 items-center gap-2 border-r px-3 py-2.5 text-[12px]",
                tab === activeFile
                  ? "border-b-2 border-b-primary bg-panel"
                  : "text-muted-foreground",
              )}
            >
              <button onClick={() => openFile(tab)} className="flex items-center gap-1.5">
                <FileCode className="size-3.5 text-primary" /> {tab.split("/").pop()}
              </button>
              <button aria-label="Close tab" onClick={() => closeTab(tab)}>
                <X className="size-3 hover:text-foreground" />
              </button>
            </div>
          ))}
        </div>
        <div className="flex items-center gap-3 px-3 text-muted-foreground">
          {file && <span className="text-[10.5px] uppercase">{file.language}</span>}
          <span
            className="rounded border px-1.5 py-px text-[9.5px] uppercase"
            title="Le backend ne modifie pas le code importé"
          >
            Lecture seule
          </span>
          <Tooltip>
            <TooltipTrigger disabled={!code} onClick={() => void copy()}>
              <Copy className="size-3.5" />
            </TooltipTrigger>
            <TooltipContent>Copier</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger onClick={() => setExpanded(!expanded)}>
              {expanded ? <Minimize2 className="size-3.5" /> : <Maximize2 className="size-3.5" />}
            </TooltipTrigger>
            <TooltipContent>{expanded ? "Réduire" : "Agrandir"}</TooltipContent>
          </Tooltip>
        </div>
      </div>
      <div className="flex-1 overflow-auto py-2 font-mono text-[12px] leading-[1.6]">
        {!activeFile ? (
          <div className="p-6 text-muted-foreground">
            Sélectionnez un fichier dans l'explorateur.
          </div>
        ) : files.isLoading || content.isLoading ? (
          <div className="flex items-center gap-2 p-6 text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Chargement du fichier…
          </div>
        ) : content.isError ? (
          <ErrorBlock error={content.error} onRetry={() => void content.refetch()} />
        ) : !file ? (
          <div className="p-6 text-muted-foreground">
            Ce fichier n'appartient pas au projet sélectionné.
          </div>
        ) : (
          code.split("\n").map((line, index) => {
            const lineFindings = byLine.get(index + 1) ?? [];
            const worst = lineFindings[0]?.severity;
            return (
              <div
                key={index}
                className={cn("group flex", worst && lineTones[worst])}
                title={
                  lineFindings
                    .map((finding) => `${severityLabels[finding.severity]} · ${finding.title}`)
                    .join("\n") || undefined
                }
              >
                <span className="w-12 shrink-0 select-none pr-4 text-right text-muted-foreground/60">
                  {index + 1}
                </span>
                <span
                  className={cn(
                    "w-1 shrink-0",
                    worst === "critical" || worst === "high"
                      ? "bg-critical"
                      : worst
                        ? "bg-warning"
                        : "",
                  )}
                />
                <pre className="flex-1 whitespace-pre pl-3">{highlight(line)}</pre>
                {lineFindings.length > 0 && (
                  <span
                    className={cn(
                      "max-w-[40%] truncate pr-3 text-[10.5px]",
                      worst === "critical" || worst === "high" ? "text-critical" : "text-warning",
                    )}
                  >
                    ● {lineFindings[0]?.title}
                    {lineFindings.length > 1 ? ` (+${lineFindings.length - 1})` : ""}
                  </span>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
