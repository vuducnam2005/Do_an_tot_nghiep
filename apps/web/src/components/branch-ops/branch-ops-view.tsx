"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { ClipboardCheck, FileSpreadsheet, Users } from "lucide-react";
import {
  BranchClosingsPanel,
  BranchOwnStaffPanel,
  BranchRequestsPanel,
} from "@/components/branch-ops/branch-ops-panels";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";

export interface BranchOpsViewProps {
  user: AuthUserPublic;
}

type BranchOpsTab = "closings" | "requests" | "staff";

export function BranchOpsView({ user }: BranchOpsViewProps) {
  const searchParams = useSearchParams();
  const canSubmitClosing = userHasPermission(user, "branch_closing:submit");
  const canReviewClosing = userHasPermission(user, "branch_closing:review");
  const canCreateRequest = userHasPermission(user, "branch_requests:create");
  const canApproveRequest = userHasPermission(user, "branch_requests:approve");
  const canManageOwnStaff = userHasPermission(user, "branch_users:manage_own");

  const isAdminCoordinator = canReviewClosing || canApproveRequest;

  const tabs: {
    key: BranchOpsTab;
    label: string;
    icon: typeof ClipboardCheck;
    visible: boolean;
  }[] = [
    {
      key: "closings",
      label: isAdminCoordinator
        ? "Đối soát chốt sổ các chi nhánh"
        : "Chốt sổ cuối ngày",
      icon: ClipboardCheck,
      visible: canSubmitClosing || canReviewClosing,
    },
    {
      key: "requests",
      label: isAdminCoordinator
        ? "Phê duyệt đề xuất chi nhánh"
        : "Đề xuất gửi Tổng công ty",
      icon: FileSpreadsheet,
      visible: canCreateRequest || canApproveRequest,
    },
    {
      key: "staff",
      label: "Nhân viên chi nhánh tôi",
      icon: Users,
      visible: canManageOwnStaff,
    },
  ];

  const visibleTabs = tabs.filter((t) => t.visible);
  const urlTab = searchParams.get("tab");
  const initialTab: BranchOpsTab =
    urlTab && visibleTabs.some((t) => t.key === urlTab)
      ? (urlTab as BranchOpsTab)
      : (visibleTabs[0]?.key ?? "closings");

  const [activeTab, setActiveTab] = useState<BranchOpsTab>(initialTab);
  const [prevUrlTab, setPrevUrlTab] = useState<string | null>(urlTab);

  if (urlTab !== prevUrlTab) {
    setPrevUrlTab(urlTab);
    if (urlTab && visibleTabs.some((t) => t.key === urlTab)) {
      setActiveTab(urlTab as BranchOpsTab);
    }
  }

  return (
    <div className="space-y-5">
      <div
        role="tablist"
        aria-label="Phân mục vận hành chi nhánh"
        className="flex flex-wrap gap-2 border-b border-border pb-3"
      >
        {visibleTabs.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.key)}
              className={cn(
                "inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                active
                  ? "border-primary bg-primary text-white"
                  : "border-border bg-surface text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {activeTab === "closings" ? (
        <BranchClosingsPanel
          user={user}
          canSubmit={canSubmitClosing}
          canReview={canReviewClosing}
        />
      ) : null}

      {activeTab === "requests" ? (
        <BranchRequestsPanel
          user={user}
          canCreate={canCreateRequest}
          canApprove={canApproveRequest}
        />
      ) : null}

      {activeTab === "staff" && canManageOwnStaff ? (
        <BranchOwnStaffPanel user={user} />
      ) : null}
    </div>
  );
}
