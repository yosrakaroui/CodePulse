import { createFileRoute, Outlet, redirect } from "@tanstack/react-router";
import { ensureSession } from "@/api/auth";

export const Route = createFileRoute("/_authenticated")({
  ssr: false,
  beforeLoad: async () => {
    const user = await ensureSession();
    if (!user) throw redirect({ to: "/login" });
    return { user };
  },
  component: () => <Outlet />,
});
