import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import {
  AlertTriangle,
  Bell,
  ChevronDown,
  Compass,
  FileCode,
  Loader2,
  LogOut,
  Search,
  Moon,
  Sun,
} from "lucide-react";
import { toast } from "sonner";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useActiveProject, useFindings, useProjectFiles, useSignOut } from "@/api/hooks";
import { useSessionStore } from "@/api/session";
import { friendlyApiError } from "@/api/errors";
import { SeverityBadge } from "@/components/findings/FindingBits";
import { useWorkspace } from "@/store/workspace";

const destinations = [
  ["Dashboard", "/"],
  ["Security", "/analysis/security"],
  ["Code Smells", "/analysis/smells"],
  ["Testing", "/testing"],
  ["Reports", "/reports"],
  ["Settings", "/settings"],
] as const;

export function AppHeader() {
  const [open, setOpen] = useState(false);
  const [isDark, setIsDark] = useState(true);
  const navigate = useNavigate();
  const openFile = useWorkspace((state) => state.openFile);
  const user = useSessionStore((state) => state.user);
  const signOut = useSignOut();
  const { project } = useActiveProject();
  const files = useProjectFiles(project?.id);
  const findings = useFindings(project?.id, { page_size: 100 });

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("codepulse-theme");
    const dark = savedTheme ? savedTheme === "dark" : true;
    setIsDark(dark);
    document.documentElement.classList.toggle("dark", dark);
  }, []);

  const toggleTheme = () => {
    const nextIsDark = !isDark;
    setIsDark(nextIsDark);
    document.documentElement.classList.toggle("dark", nextIsDark);
    window.localStorage.setItem("codepulse-theme", nextIsDark ? "dark" : "light");
  };

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const label = user?.display_name?.trim() || user?.email.split("@")[0] || "Compte";
  const initials = useMemo(() => {
    const name = user?.display_name?.trim();
    if (name) {
      return name
        .split(/\s+/)
        .slice(0, 2)
        .map((part) => part[0]?.toUpperCase())
        .join("");
    }
    return (user?.email[0] ?? "?").toUpperCase();
  }, [user]);

  const openPath = (path: string) => {
    openFile(path);
    void navigate({ to: "/" });
    setOpen(false);
  };

  const handleSignOut = async () => {
    try {
      await signOut.mutateAsync();
    } catch (error) {
      toast.error(friendlyApiError(error));
    } finally {
      void navigate({ to: "/login", replace: true });
    }
  };

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b bg-sidebar px-5">
      <button
        onClick={() => setOpen(true)}
        className="flex h-9 w-full max-w-[380px] items-center gap-2.5 rounded-lg border bg-card px-3 text-muted-foreground hover:border-primary/60"
      >
        <Search className="size-4" />{" "}
        <span className="text-[12.5px]">Search files, code, issues... (Ctrl + K)</span>
      </button>
      <div className="ml-auto flex items-center gap-5">
        <button
          aria-label="Notifications"
          title="Aucun endpoint de notifications disponible"
          disabled
          className="relative cursor-not-allowed opacity-50"
        >
          <Bell className="size-[18px]" />
        </button>
        <button
          aria-label={isDark ? "Passer au thème clair" : "Passer au thème sombre"}
          title={isDark ? "Passer au thème clair" : "Passer au thème sombre"}
          aria-pressed={isDark}
          onClick={toggleTheme}
          className="rounded-md p-1 transition-colors hover:bg-accent"
        >
          {isDark ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
        </button>
        <DropdownMenu>
          <DropdownMenuTrigger className="flex items-center gap-2.5">
            <span className="grid size-9 place-items-center rounded-full bg-gradient-primary text-[12px] font-semibold">
              {initials}
            </span>
            <span className="text-left leading-tight">
              <span className="block max-w-[160px] truncate text-[12.5px] font-medium">
                {label}
              </span>
              <span className="block max-w-[160px] truncate text-[11px] text-muted-foreground">
                {user?.email ?? "Session inconnue"}
              </span>
            </span>
            <ChevronDown className="size-4 text-muted-foreground" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => void navigate({ to: "/settings" })}>
              Profil et préférences
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => void navigate({ to: "/reports" })}>
              Rapports
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              data-testid="sign-out"
              disabled={signOut.isPending}
              onClick={() => void handleSignOut()}
            >
              {signOut.isPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <LogOut className="size-4" />
              )}
              Se déconnecter
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <CommandDialog open={open} onOpenChange={setOpen}>
        <CommandInput placeholder="Search files, issues, pages..." />
        <CommandList>
          <CommandEmpty>Nothing matches your search.</CommandEmpty>
          <CommandGroup heading={project ? `Files · ${project.name}` : "Files"}>
            {(files.data ?? []).map((file) => (
              <CommandItem key={file.id} value={file.path} onSelect={() => openPath(file.path)}>
                <FileCode className="size-4" /> {file.path}
              </CommandItem>
            ))}
          </CommandGroup>
          <CommandGroup heading="Findings">
            {(findings.data?.results ?? []).map((finding) => (
              <CommandItem
                key={finding.id}
                value={`${finding.title} ${finding.file_path}`}
                onSelect={() => openPath(finding.file_path)}
              >
                <AlertTriangle className="size-4" />
                <span className="flex-1 truncate">{finding.title}</span>
                <SeverityBadge severity={finding.severity} />
              </CommandItem>
            ))}
          </CommandGroup>
          <CommandGroup heading="Go to">
            {destinations.map(([labelText, to]) => (
              <CommandItem
                key={to}
                onSelect={() => {
                  void navigate({ to });
                  setOpen(false);
                }}
              >
                <Compass className="size-4" /> {labelText}
              </CommandItem>
            ))}
          </CommandGroup>
        </CommandList>
      </CommandDialog>
    </header>
  );
}
