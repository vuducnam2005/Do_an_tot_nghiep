import { Suspense } from "react";
import { redirect } from "next/navigation";
import { getServerAuthState } from "@/lib/auth/server";

async function RootRedirect(): Promise<React.ReactNode> {
  const auth = await getServerAuthState();
  if (auth.status === "authenticated") {
    redirect(
      auth.user.must_change_password ? "/change-password" : "/dashboard",
    );
  }
  redirect("/login");
}

export default function HomePage() {
  return (
    <Suspense fallback={null}>
      <RootRedirect />
    </Suspense>
  );
}
