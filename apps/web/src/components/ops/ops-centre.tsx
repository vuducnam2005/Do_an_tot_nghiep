"use client";

import { ActionLogTab } from "@/components/ops/action-log-tab";
import { ClosingsTab } from "@/components/ops/closings-tab";
import { OverviewTab } from "@/components/ops/overview-tab";
import { RequestsTab } from "@/components/ops/requests-tab";
import { EmptyNote } from "@/components/shared/load-state";
import { PageTabs, type PageTab } from "@/components/ui/page-tabs";
import { useUrlParams } from "@/lib/use-url-params";
import type { AuthUserPublic } from "@/types/auth";

type Tab = "overview" | "closings" | "requests" | "log";

/** One place to see that the chain is run properly. A store manager sees the books and requests of the store. */
export function OpsCentre({ user }: { user: AuthUserPublic }) {
  const [params, update] = useUrlParams();
  const may = (permission: string) => user.permissions.includes(permission);
  const wholeChain = may("ops:view") && user.location_access_mode !== "SCOPED";
  const canMessage = may("messages:use");
  const tabs: PageTab<Tab>[] = [
    ...(wholeChain ? [{ id: "overview", label: "Tổng quan", testId: "ops-tab-overview" } as const] : []),
    ...(may("branch_closing:view")
      ? [
          { id: "closings", label: "Chốt sổ", testId: "ops-tab-closings" } as const,
          ...(may("branch_requests:create") || may("branch_requests:approve")
            ? [{ id: "requests", label: "Đề xuất của cơ sở", testId: "ops-tab-requests" } as const]
            : []),
        ]
      : []),
    ...(wholeChain ? [{ id: "log", label: "Nhật ký", testId: "ops-tab-log" } as const] : []),
  ];
  const asked = params.get("tab");
  const active = tabs.find((tab) => tab.id === asked)?.id ?? tabs[0]?.id;

  if (!active) {
    return (
      <EmptyNote title="Tài khoản này không phụ trách vận hành">
        Liên hệ quản trị viên nếu bạn cần chốt sổ hoặc gửi đề xuất cho cơ sở.
      </EmptyNote>
    );
  }
  return (
    <div className="space-y-5" data-testid="ops-centre">
      <PageTabs
        label="Vận hành và đối soát"
        tabs={tabs}
        active={active}
        onSelect={(tab) =>
          update({
            tab: tab === tabs[0]?.id ? null : tab,
            closing_date: null,
            closing_id: null,
            request_id: null,
            show: null,
            location_id: null,
          })
        }
      />
      {active === "overview" ? <OverviewTab canViewClosings={may("branch_closing:view")} /> : null}
      {active === "closings" ? (
        <ClosingsTab
          canSubmit={may("branch_closing:submit")}
          canReview={may("branch_closing:review")}
          canMessage={canMessage}
        />
      ) : null}
      {active === "requests" ? (
        <RequestsTab
          username={user.username}
          canCreate={may("branch_requests:create")}
          canApprove={may("branch_requests:approve")}
          canMessage={canMessage}
        />
      ) : null}
      {active === "log" ? <ActionLogTab /> : null}
    </div>
  );
}
