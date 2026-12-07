import { Suspense } from "react";
import type { Metadata } from "next";
import { DecisionsView } from "@/components/decisions/decisions-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Hỗ trợ quyết định",
};

function DecisionsFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải màn hình hỗ trợ quyết định">
      <Skeleton className="h-28 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-80 w-full rounded-xl" />
    </div>
  );
}

async function DecisionsContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];
  const currentUserId =
    auth.status === "authenticated" ? auth.user.id : null;
  const locationAccessMode =
    auth.status === "authenticated"
      ? (auth.user.location_access_mode ?? "ALL_LOCATIONS")
      : "ALL_LOCATIONS";

  return (
    <DecisionsView
      currentUserId={currentUserId}
      canAcknowledge={permissions.includes("decisions:acknowledge")}
      canProposeDecisions={permissions.includes("decisions:propose")}
      canApproveDecisions={permissions.includes("decisions:approve")}
      canManageAlerts={permissions.includes("alerts:triage")}
      canViewAlerts={permissions.includes("alerts:view")}
      canCreateTasks={permissions.includes("alerts:manage")}
      canManageAlertRules={
        permissions.includes("alerts:manage") &&
        locationAccessMode === "ALL_LOCATIONS"
      }
      canViewAnomalies={permissions.includes("anomalies:view")}
      canSubmitAnomalyFeedback={permissions.includes("anomalies:feedback")}
      canManageAnomalies={
        permissions.includes("anomalies:manage") &&
        locationAccessMode === "ALL_LOCATIONS"
      }
      canViewOrg={permissions.includes("org:view")}
      isScopedUser={locationAccessMode === "SCOPED"}
      canUseAi={permissions.includes("assistant:use")}
      canViewScenarios={permissions.includes("scenarios:view")}
    />
  );
}

export default function DecisionsPage() {
  return (
    <Suspense fallback={<DecisionsFallback />}>
      <DecisionsContent />
    </Suspense>
  );
}
