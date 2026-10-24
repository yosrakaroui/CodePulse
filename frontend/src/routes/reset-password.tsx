import { createFileRoute, Link } from "@tanstack/react-router";
import { MailX } from "lucide-react";
import { AuthLayout } from "@/components/auth/AuthBits";

export const Route = createFileRoute("/reset-password")({
  head: () => ({
    meta: [
      { title: "Reset password · CodePulse AI" },
      {
        name: "description",
        content: "Password reset availability for your CodePulse AI account.",
      },
      { property: "og:title", content: "Reset password · CodePulse AI" },
      {
        property: "og:description",
        content: "Password reset availability for your CodePulse AI account.",
      },
    ],
  }),
  component: ResetPage,
});

function ResetPage() {
  return (
    <AuthLayout
      title="Password reset unavailable"
      subtitle="This backend does not expose an email password-reset endpoint."
    >
      <div className="flex flex-col items-center gap-4 text-center">
        <MailX className="size-10 text-warning" />
        <p className="text-[13px] text-muted-foreground">
          Ask your workspace administrator to update your password. The rest of the application
          remains available with your current credentials.
        </p>
        <Link to="/login" className="text-[13px] text-primary hover:underline">
          Back to log in
        </Link>
      </div>
    </AuthLayout>
  );
}
