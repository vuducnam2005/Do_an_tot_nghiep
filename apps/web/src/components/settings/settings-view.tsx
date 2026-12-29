"use client";

import { useRouter } from "next/navigation";
import { ChangePasswordCard } from "@/components/account/change-password-card";
import { PersonalProfileCard } from "@/components/account/personal-profile-card";
import { AccountsPanel } from "@/components/settings/accounts-panel";
import { SessionsPanel } from "@/components/settings/sessions-panel";
import { TwoStepCard } from "@/components/settings/two-step-card";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { LoadError } from "@/components/shared/load-state";
import { PageTabs } from "@/components/ui/page-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchIdentityMeWorkspace } from "@/lib/api/client";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import type { AuthUserPublic } from "@/types/auth";

type Tab = "profile" | "users" | "sessions";

/** The names these areas had in older links. */
const OLD_NAMES: Record<string, Tab> = {
  account: "profile",
  requests: "users",
  policies: "users",
  "branch-staff": "users",
};

/** My own account for everybody; the directory of accounts for those who run it. */
export function SettingsView({ user }: { user: AuthUserPublic }) {
  const router = useRouter();
  const [params, update] = useUrlParams();
  const runsEveryAccount = userHasPermission(user, "users:manage");
  const runsOwnStaff = !runsEveryAccount && userHasPermission(user, "branch_users:manage_own");
  const tabs = [
    { id: "profile", label: "Hồ sơ của tôi", testId: "settings-tab-profile" },
    ...(runsEveryAccount || runsOwnStaff
      ? [
          {
            id: "users",
            label: runsOwnStaff ? "Nhân viên cơ sở" : "Tài khoản",
            testId: "settings-tab-users",
          } as const,
        ]
      : []),
    { id: "sessions", label: "Phiên đăng nhập", testId: "settings-tab-sessions" },
  ] as const;
  const asked = params.get("tab") ?? "";
  const wanted = OLD_NAMES[asked] ?? asked;
  const active: Tab =
    tabs.find((tab) => tab.id === wanted)?.id ?? (runsEveryAccount && !asked ? "users" : "profile");

  const me = useRequest(
    active === "users" ? null : "me",
    fetchIdentityMeWorkspace,
    "Chưa tải được tài khoản của bạn.",
  );
  useRealtimeDomains(
    ["org_ops"],
    () => {
      if (active !== "users") {
        me.reload({ silent: true });
      }
    },
    { enabled: active !== "users", debounceMs: 300 },
  );

  return (
    <div className="space-y-5">
      <PageTabs
        label="Tài khoản và phân quyền"
        tabs={tabs}
        active={active}
        onSelect={(tab) =>
          update({
            tab,
            q: null,
            role: null,
            location_id: null,
            state: null,
            page: null,
            create: null,
          })
        }
      />

      {active === "users" ? (
        <AccountsPanel user={user} ownStaff={runsOwnStaff} />
      ) : me.data ? (
        active === "sessions" ? (
          <SessionsPanel sessions={me.data.sessions} onChanged={me.reload} />
        ) : (
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <PersonalProfileCard
              user={user}
              profile={me.data.profile}
              onProfileSaved={() => {
                me.reload();
                router.refresh();
              }}
            />
            <div className="space-y-4">
              <ChangePasswordCard onPasswordChanged={me.reload} />
              <TwoStepCard mfa={me.data.mfa} onChanged={me.reload} />
            </div>
          </div>
        )
      ) : me.error ? (
        <LoadError message={me.error} onRetry={me.reload} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <Skeleton className="h-[30rem] rounded-xl" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      )}
    </div>
  );
}
