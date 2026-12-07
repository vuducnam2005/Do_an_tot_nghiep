import { Suspense } from "react";
import { redirect } from "next/navigation";
import { AuthServiceUnavailable } from "@/components/auth/auth-service-unavailable";
import { BrandLogo } from "@/components/brand/brand-logo";
import { AppShell } from "@/components/layout/app-shell";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

function ProtectedShellFallback() {
  return (
    <div
      className="min-h-screen bg-neutral text-on-surface"
      aria-busy="true"
      aria-label="Đang tải không gian làm việc"
    >
      <aside
        aria-hidden="true"
        className="fixed inset-y-0 left-0 z-30 hidden w-[240px] border-r border-navy-800 bg-navy-900 lg:block print:hidden"
      >
        <div className="flex h-full flex-col">
          <div className="flex h-14 shrink-0 items-center border-b border-white/10 px-3">
            <BrandLogo
              variant="dark"
              size="md"
              showWordmark
              className="gap-2.5"
            />
          </div>

          <div className="flex-1 space-y-4 overflow-hidden px-2.5 py-3">
            <div className="space-y-1.5">
              <div className="mx-2 h-3 w-28 rounded bg-white/10" />
              <div className="h-8 rounded-lg bg-navy-800/80" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
            </div>
            <div className="space-y-1.5">
              <div className="mx-2 h-3 w-24 rounded bg-white/10" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
            </div>
            <div className="space-y-1.5">
              <div className="mx-2 h-3 w-28 rounded bg-white/10" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
              <div className="h-8 rounded-lg bg-white/[0.04]" />
            </div>
          </div>

          <div className="shrink-0 space-y-2 border-t border-white/10 px-2.5 py-2.5">
            <div className="h-11 rounded-lg border border-white/10 bg-white/[0.04]" />
            <div className="grid grid-cols-2 gap-1.5">
              <div className="h-7 rounded-lg border border-white/10 bg-white/[0.04]" />
              <div className="h-7 rounded-lg border border-white/10 bg-white/[0.04]" />
            </div>
          </div>
        </div>
      </aside>

      <div className="min-w-0 lg:pl-[240px] print:pl-0">
        <header
          aria-hidden="true"
          className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-border bg-surface/95 px-3.5 sm:px-5 xl:px-7 print:hidden"
        >
          <div className="flex items-center gap-2.5">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-5 w-44 rounded-md" />
          </div>
          <div className="flex items-center gap-2">
            <Skeleton className="hidden h-8 w-36 rounded-lg md:block" />
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        </header>

        <main className="mx-auto w-full min-w-0 max-w-[1560px] space-y-4 px-3.5 py-4 sm:px-5 sm:py-5 xl:px-7 print:max-w-none print:p-0">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
            <Skeleton className="h-24 rounded-xl" />
          </div>
          <Skeleton className="h-72 rounded-xl" />
        </main>
      </div>
    </div>
  );
}

async function ProtectedAppSection({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const auth = await getServerAuthState();

  if (auth.status === "unauthenticated") {
    redirect("/login");
  }

  if (auth.status === "unavailable") {
    return (
      <AuthServiceUnavailable
        errorCode={auth.errorCode}
        message={auth.message}
      />
    );
  }

  if (auth.user.must_change_password) {
    redirect("/change-password");
  }

  return <AppShell user={auth.user}>{children}</AppShell>;
}

export function AppSectionLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <Suspense fallback={<ProtectedShellFallback />}>
      <ProtectedAppSection>{children}</ProtectedAppSection>
    </Suspense>
  );
}
