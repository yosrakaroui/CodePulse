import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import { z } from "zod";
import { toast } from "sonner";
import { friendlyApiError } from "@/api/errors";
import {
  AuthLayout,
  Divider,
  Field,
  PasswordInput,
  SocialButtons,
  SubmitButton,
  inputCls,
} from "@/components/auth/AuthBits";
import { sendPasswordReset, signInWithEmail } from "@/lib/auth";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [
      { title: "Log in · CodePulse AI" },
      {
        name: "description",
        content: "Log in to CodePulse AI to analyze, fix, test and deploy your code.",
      },
      { property: "og:title", content: "Log in · CodePulse AI" },
      {
        property: "og:description",
        content: "Log in to CodePulse AI to analyze, fix, test and deploy your code.",
      },
    ],
  }),
  component: LoginPage,
});

const schema = z.object({
  email: z.string().trim().email("Enter a valid email address").max(255),
  password: z.string().min(1, "Enter your password"),
});

function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [loading, setLoading] = useState(false);
  const [resetting, setResetting] = useState(false);
  useEffect(() => {
    const message = new URLSearchParams(window.location.search).get("oauth_error");
    if (message) setFormError(message);
  }, []);
  const done = () => navigate({ to: "/", replace: true });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError("");
    const r = schema.safeParse({ email, password });
    if (!r.success) {
      setErrors(Object.fromEntries(r.error.issues.map((i) => [i.path[0], i.message])));
      return;
    }
    setErrors({});
    setLoading(true);
    try {
      await signInWithEmail(r.data.email, r.data.password);
      done();
    } catch (err) {
      setFormError(friendlyApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const forgot = async () => {
    const r = z.string().trim().email().safeParse(email);
    if (!r.success) {
      setErrors({ email: "Enter your email above to reset your password" });
      return;
    }
    setResetting(true);
    try {
      await sendPasswordReset(r.data);
    } catch (err) {
      toast.info(err instanceof Error ? err.message : "Password reset is unavailable");
    } finally {
      setResetting(false);
    }
  };

  return (
    <AuthLayout title="Welcome back" subtitle="Log in to continue to your workspace.">
      <SocialButtons onSignedIn={done} />
      <Divider />
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field id="email" label="Email" error={errors["email"]}>
          <input
            id="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={!!errors["email"]}
            className={inputCls}
            placeholder="you@company.com"
          />
        </Field>
        <Field id="password" label="Password" error={errors["password"]}>
          <PasswordInput
            id="password"
            value={password}
            onChange={setPassword}
            error={errors["password"]}
            autoComplete="current-password"
          />
        </Field>
        <div className="flex items-center justify-between text-[12.5px]">
          <span className="text-muted-foreground">You stay signed in for this browser tab.</span>
          <button
            type="button"
            onClick={forgot}
            disabled={resetting}
            className="text-primary hover:underline disabled:opacity-60"
          >
            {resetting ? "Sending..." : "Forgot password?"}
          </button>
        </div>
        {formError && (
          <p
            role="alert"
            className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-[12.5px] text-critical"
          >
            {formError}
          </p>
        )}
        <SubmitButton loading={loading}>Log in</SubmitButton>
      </form>
      <p className="mt-5 text-center text-[12.5px] text-muted-foreground">
        No account yet?{" "}
        <Link to="/signup" className="text-primary hover:underline">
          Sign up
        </Link>
      </p>
    </AuthLayout>
  );
}
