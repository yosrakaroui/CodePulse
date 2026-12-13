import { Link, useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import {
  LayoutDashboard,
  ScanSearch,
  Shield,
  Boxes,
  Bug,
  Copy,
  FlaskConical,
  GitMerge,
  Rocket,
  Bot,
  FileText,
  Settings,
  ChevronDown,
  ChevronUp,
  Hexagon,
  Code2,
  X,
  ArrowRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useApiHealth, useAssistantStatus, useGitHubActionsStatus } from "@/api/hooks";
import { ProjectSwitcher } from "@/components/projects/ProjectSwitcher";
import { ProjectImportDialog } from "@/components/projects/ProjectImportDialog";

const analysisChildren = [
  { to: "/analysis/security", label: "Security", icon: Shield },
  { to: "/analysis/architecture", label: "Architecture", icon: Boxes },
  { to: "/analysis/smells", label: "Code Smells", icon: Bug },
  { to: "/analysis/redundancy", label: "Redundancy", icon: Copy },
] as const;

const rest = [
  { to: "/testing", label: "Testing", icon: FlaskConical },
  { to: "/cicd", label: "CI/CD", icon: GitMerge },
  { to: "/deployments", label: "Deployments", icon: Rocket },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/reports", label: "Reports", icon: FileText },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

const item =
  "flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-foreground/85 transition-colors hover:bg-accent";
const active = "bg-gradient-primary text-primary-foreground shadow-glow hover:bg-transparent";

export function AppSidebar() {
  const path = useRouterState({ select: (r) => r.location.pathname });
  const [open, setOpen] = useState(true);
  const [dismissed, setDismissed] = useState(false);
  const health = useApiHealth();
  const githubActions = useGitHubActionsStatus();
  const githubActionsOn = githubActions.data?.configured === true;
  const assistant = useAssistantStatus();
  const assistantOn = assistant.data?.configured === true;

  const healthUp = health.data?.status === "ok";
  const healthLabel = health.isLoading
    ? "Vérification…"
    : health.isError
      ? "API indisponible"
      : healthUp
        ? `API opérationnelle${health.data?.version ? ` · ${health.data.version}` : ""}`
        : "Un service est indisponible";
  const healthDetail = health.isLoading
    ? "Interrogation de /api/health/ready/"
    : health.isError
      ? "Vérifiez le backend et VITE_API_URL"
      : Object.entries(health.data?.checks ?? {})
          .map(([name, value]) => `${name} : ${value.status}`)
          .join(" · ");

  return (
    <aside className="hidden w-[215px] shrink-0 flex-col border-r bg-sidebar lg:flex">
      <div className="flex items-center gap-2.5 px-4 pb-4 pt-4">
        <div className="relative grid size-9 place-items-center text-primary drop-shadow-[0_0_8px_var(--primary)]">
          <Hexagon className="size-9 fill-primary/25" strokeWidth={1.6} />
          <Code2 className="absolute size-4 text-foreground" />
        </div>
        <div>
          <div className="text-[15px] font-semibold leading-tight">CodePulse AI</div>
          <div className="text-[10.5px] text-muted-foreground">Analyze • Fix • Test • Deploy</div>
        </div>
      </div>

      <ProjectSwitcher />

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        <Link to="/" className={cn(item, path === "/" && active)}>
          <LayoutDashboard className="size-4" /> Dashboard
        </Link>
        <button
          onClick={() => setOpen(!open)}
          className={cn(item, "w-full", path.startsWith("/analysis") && "text-primary")}
        >
          <ScanSearch className="size-4" /> <span className="flex-1 text-left">Code Analysis</span>
          {open ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
        </button>
        {open && (
          <div className="space-y-0.5 pl-4">
            {analysisChildren.map((c) => (
              <Link key={c.to} to={c.to} className={cn(item, "py-1.5", path === c.to && active)}>
                <c.icon className="size-3.5" /> {c.label}
              </Link>
            ))}
          </div>
        )}
        {rest.map((r) => {
          const githubActionsItem = r.to === "/cicd" || r.to === "/deployments";
          const assistantItem = r.to === "/assistant";
          const badge = githubActionsItem
            ? githubActions.data
            : assistantItem
              ? assistant.data
              : undefined;
          const badgeOn = githubActionsItem ? githubActionsOn : assistantOn;
          const badgeLabel = assistantItem
            ? assistantOn
              ? "On"
              : "Setup"
            : badgeOn
              ? "On"
              : "Off";
          const badgeTitle = githubActionsItem
            ? githubActions.data?.message || "GitHub Actions configuré"
            : assistant.data?.message || "Assistant IA configuré";
          return (
            <Link key={r.to} to={r.to} className={cn(item, path === r.to && active)}>
              <r.icon className="size-4" /> <span className="flex-1">{r.label}</span>
              {badge && (
                <span
                  title={badgeTitle}
                  className={cn(
                    "rounded-full px-1.5 py-px text-[10px]",
                    badgeOn
                      ? "bg-success/15 text-success"
                      : assistantItem
                        ? "bg-warning/15 text-warning"
                        : "bg-muted text-muted-foreground",
                  )}
                >
                  {badgeLabel}
                </span>
              )}
            </Link>
          );
        })}

        <div className="mt-6 rounded-lg border bg-card p-3">
          <div className="mb-2 flex items-center gap-2 font-medium">
            <span
              className={cn(
                "grid size-7 place-items-center rounded-md",
                assistantOn ? "bg-violet/80" : "bg-muted",
              )}
            >
              <Bot className="size-4" />
            </span>
            AI Assistant
            {assistant.data && (
              <span
                title={assistant.data.message || "État réel de l'assistant"}
                className={cn(
                  "ml-auto rounded-full px-1.5 py-px text-[9.5px]",
                  assistantOn ? "bg-success/15 text-success" : "bg-warning/15 text-warning",
                )}
              >
                {assistantOn ? "On" : "Setup"}
              </span>
            )}
          </div>
          <p className="mb-3 truncate text-[11.5px] leading-snug text-muted-foreground">
            {assistant.isLoading
              ? "Vérification de l'état de l'assistant…"
              : assistant.isError
                ? "État de l'assistant indisponible."
                : assistantOn
                  ? `${assistant.data?.provider} · ${assistant.data?.model}`
                  : assistant.data?.message || "Assistant IA désactivé par défaut."}
          </p>
          <Link
            to="/assistant"
            className="flex items-center justify-center gap-1 rounded-md border bg-card py-1.5 text-[12px] font-medium hover:border-primary/60"
          >
            {assistantOn ? "Ouvrir l'assistant" : "Voir l'état"} <ArrowRight className="size-3.5" />
          </Link>
        </div>
      </nav>

      {!dismissed && (
        <div className="m-3 rounded-lg border bg-card p-3 text-[11.5px]">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 font-medium">
              <span
                className={cn(
                  "size-2 rounded-full",
                  healthUp
                    ? "bg-success"
                    : health.isLoading || health.data
                      ? "bg-warning"
                      : "bg-critical",
                )}
              />
              API
            </span>
            <button onClick={() => setDismissed(true)} aria-label="Dismiss">
              <X className="size-3.5 text-muted-foreground" />
            </button>
          </div>
          <div className="mt-1 truncate">{healthLabel}</div>
          <div className="truncate text-muted-foreground" title={healthDetail}>
            {healthDetail}
          </div>
        </div>
      )}

      <ProjectImportDialog />
    </aside>
  );
}
