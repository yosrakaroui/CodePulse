import { useState, type ReactNode } from "react";
import { Code2, Eye, EyeOff, Hexagon, Loader2 } from "lucide-react";
import { toast } from "sonnerr";
import {
  AuthUnavailableError,
  signInWithProvider,
  socialProviders,
  type SocialProvider,
} from "@/lib/auth";
import { cn } from "@/lib/utils";

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="grid min-h-screen place-items-center bg-background px-4 py-10">
      <div className="w-full max-w-[440px]">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <div className="relative grid size-10 place-items-center text-primary drop-shadow-[0_0_8px_var(--primary)]">
            <Hexagon className="size-10 fill-primary/25" strokeWidth={1.6} />
            <Code2 className="absolute size-4 text-foreground" />
          </div>
          <div className="text-[18px] font-semibold">CodePulse AI</div>
        </div>
        <div className="surface p-6 sm:p-8">
          <h1 className="text-[22px] font-semibold">{title}</h1>
          <p className="mb-6 mt-1 text-muted-foreground">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  );
}

export function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string | undefined;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-[12.5px] font-medium">
        {label}
      </label>
      {children}
      {error && (
        <p id={`${id}-err`} role="alert" className="text-[12px] text-critical">
          {error}
        </p>
      )}
    </div>
  );
}

export const inputCls =
  "h-10 w-full rounded-lg border bg-card px-3 text-[13px] outline-none transition placeholder:text-muted-foreground focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-ring/40 aria-[invalid=true]:border-critical";

export function PasswordInput({
  id,
  value,
  onChange,
  error,
  autoComplete,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  error?: string | undefined;
  autoComplete: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input
        id={id}
        type={show ? "text" : "password"}
        value={value}
        autoComplete={autoComplete}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={!!error}
        aria-describedby={error ? `${id}-err` : undefined}
        className={cn(inputCls, "pr-10")}
      />
      <button
        type="button"
        onClick={() => setShow(!show)}
        aria-label={show ? "Hide password" : "Show password"}
        className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
      </button>
    </div>
  );
}

export function SubmitButton({ loading, children }: { loading: boolean; children: ReactNode }) {
  return (
    <button
      type="submit"
      disabled={loading}
      className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-gradient-primary font-medium text-primary-foreground shadow-glow transition hover:opacity-95 focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
    >
      {loading && <Loader2 className="size-4 animate-spin" />} {children}
    </button>
  );
}

const icons: Record<SocialProvider, ReactNode> = {
  google: (
    <svg viewBox="0 0 24 24" className="size-4" aria-hidden>
      <path
        fill="#EA4335"
        d="M12 10.2v3.9h5.5c-.2 1.3-1.6 3.8-5.5 3.8-3.3 0-6-2.7-6-6.1s2.7-6.1 6-6.1c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.8 3.2 14.6 2.2 12 2.2 6.6 2.2 2.2 6.6 2.2 12s4.4 9.8 9.8 9.8c5.7 0 9.4-4 9.4-9.6 0-.6-.1-1.1-.2-1.6H12z"
      />
    </svg>
  ),
  github: (
    <svg viewBox="0 0 24 24" className="size-4 fill-current" aria-hidden>
      <path d="M12 .5a11.5 11.5 0 0 0-3.6 22.4c.6.1.8-.3.8-.6v-2c-3.2.7-3.9-1.5-3.9-1.5-.5-1.3-1.3-1.7-1.3-1.7-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.7 1.3 3.4 1 .1-.8.4-1.3.7-1.6-2.6-.3-5.3-1.3-5.3-5.7 0-1.3.5-2.3 1.2-3.1-.1-.3-.5-1.5.1-3.1 0 0 1-.3 3.2 1.2a11 11 0 0 1 5.8 0c2.2-1.5 3.2-1.2 3.2-1.2.6 1.6.2 2.8.1 3.1.8.8 1.2 1.9 1.2 3.1 0 4.4-2.7 5.4-5.3 5.7.4.4.8 1.1.8 2.2v3.3c0 .3.2.7.8.6A11.5 11.5 0 0 0 12 .5z" />
    </svg>
  ),
  gitlab: (
    <svg viewBox="0 0 24 24" className="size-4" aria-hidden>
      <path
        fill="#FC6D26"
        d="m23.6 9.6-.03-.09-3.27-8.53a.85.85 0 0 0-1.62.06l-2.2 6.75H7.52L5.32 1.04a.85.85 0 0 0-1.62-.06L.43 9.5l-.03.09a6.07 6.07 0 0 0 2.01 7.01l.01.01.03.02 4.98 3.73 2.46 1.86 1.5 1.13a1 1 0 0 0 1.22 0l1.5-1.13 2.46-1.86 5.01-3.75a6.07 6.07 0 0 0 2.01-7.01z"
      />
    </svg>
  ),
  facebook: (
    <svg viewBox="0 0 24 24" className="size-4" aria-hidden>
      <path
        fill="#1877F2"
        d="M24 12a12 12 0 1 0-13.9 11.9v-8.4h-3V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12z"
      />
    </svg>
  ),
};

export function SocialButtons({ onSignedIn }: { onSignedIn: () => void }) {
  const [busy, setBusy] = useState<SocialProvider | null>(null);
  const go = async (p: SocialProvider) => {
    setBusy(p);
    try {
      if (await signInWithProvider(p)) onSignedIn();
    } catch (e) {
      if (e instanceof AuthUnavailableError) toast.info(e.message);
      else toast.error(e instanceof Error ? e.message : "Sign-in failed");
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      {socialProviders.map((p) => (
        <button
          key={p.id}
          type="button"
          onClick={() => go(p.id)}
          disabled={busy !== null}
          className="relative flex h-10 items-center justify-center gap-2 rounded-lg border bg-card text-[12.5px] font-medium transition hover:border-primary/60 hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
        >
          {busy === p.id ? <Loader2 className="size-4 animate-spin" /> : icons[p.id]}
          Continue with {p.label}
          {!p.available && (
            <span className="absolute -top-2 right-2 rounded-full bg-muted px-1.5 text-[9.5px] text-muted-foreground">
              Soon
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

export function Divider() {
  return (
    <div className="my-5 flex items-center gap-3 text-[11.5px] text-muted-foreground">
      <span className="h-px flex-1 bg-border" /> or continue with email{" "}
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}
