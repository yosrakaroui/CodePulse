import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { z } from "zod";
import { Check, X } from "lucide-react";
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
import { passwordRules, signUpWithEmail } from "@/lib/auth";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/signup")({
  head: () => ({
    meta: [
      { title: "Sign up · CodePulse AI" },
      {
        name: "description",
        content: "Create your CodePulse AI account and start analyzing your code.",
      },
      { property: "og:title", content: "Sign up · CodePulse AI" },
      {
        property: "og:description",
        content: "Create your CodePulse AI account and start analyzing your code.",
      },
    ],
  }),
  component: SignupPage,
});

function SignupPage() {
  const navigate = useNavigate();
  const [v, setV] = useState({ name: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [loading, setLoading] = useState(false);
  const set = (k: keyof typeof v) => (val: string) => setV((s) => ({ ...s, [k]: val }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError("");
    const errs: Record<string, string> = {};
    const name = z.string().trim().min(2).max(100).safeParse(v.name);
    if (!name.success) errs["name"] = "Enter your full name (2–100 characters)";
    const email = z.string().trim().email().max(255).safeParse(v.email);
    if (!email.success) errs["email"] = "Enter a valid email address";
    if (!passwordRules.every((r) => r.test(v.password)))
      errs["password"] = "Password doesn't meet the requirements";
    if (v.confirm !== v.password || !v.confirm) errs["confirm"] = "Passwords don't match";
    setErrors(errs);
    if (Object.keys(errs).length || !name.success || !email.success) return;
    setLoading(true);
    try {
      await signUpWithEmail(name.data, email.data, v.password);
      navigate({ to: "/", replace: true });
    } catch (err) {
      setFormError(friendlyApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout title="Create your account" subtitle="Start analyzing your code in minutes.">
      <SocialButtons onSignedIn={() => navigate({ to: "/", replace: true })} />
      <Divider />
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field id="name" label="Full name" error={errors["name"]}>
          <input
            id="name"
            autoComplete="name"
            value={v.name}
            onChange={(e) => set("name")(e.target.value)}
            aria-invalid={!!errors["name"]}
            className={inputCls}
          />
        </Field>
        <Field id="email" label="Email address" error={errors["email"]}>
          <input
            id="email"
            type="email"
            autoComplete="email"
            value={v.email}
            onChange={(e) => set("email")(e.target.value)}
            aria-invalid={!!errors["email"]}
            className={inputCls}
          />
        </Field>
        <Field id="password" label="Password" error={errors["password"]}>
          <PasswordInput
            id="password"
            value={v.password}
            onChange={set("password")}
            error={errors["password"]}
            autoComplete="new-password"
          />
          <ul className="mt-2 space-y-1 text-[12px]">
            {passwordRules.map((r) => {
              const ok = r.test(v.password);
              return (
                <li
                  key={r.label}
                  className={cn(
                    "flex items-center gap-1.5",
                    ok ? "text-success" : "text-muted-foreground",
                  )}
                >
                  {ok ? <Check className="size-3.5" /> : <X className="size-3.5" />} {r.label}
                </li>
              );
            })}
          </ul>
        </Field>
        <Field id="confirm" label="Confirm password" error={errors["confirm"]}>
          <PasswordInput
            id="confirm"
            value={v.confirm}
            onChange={set("confirm")}
            error={errors["confirm"]}
            autoComplete="new-password"
          />
        </Field>
        {formError && (
          <p
            role="alert"
            className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-[12.5px] text-critical"
          >
            {formError}
          </p>
        )}
        <SubmitButton loading={loading}>Sign up</SubmitButton>
      </form>
      <p className="mt-5 text-center text-[12.5px] text-muted-foreground">
        Already have an account?{" "}
        <Link to="/login" className="text-primary hover:underline">
          Log in
        </Link>
      </p>
    </AuthLayout>
  );
}
