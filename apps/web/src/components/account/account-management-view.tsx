"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Laptop,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { ChangePasswordCard } from "@/components/account/change-password-card";
import { PersonalProfileCard } from "@/components/account/personal-profile-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchIdentityMeWorkspace } from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AuthUserPublic } from "@/types/auth";
import type {
  IdentityMeWorkspaceResponse,
  IdentityUserProfilePublic,
} from "@/types/identity";

export interface AccountManagementViewProps {
  user: AuthUserPublic;
}

export function AccountManagementView({ user }: AccountManagementViewProps) {
  const router = useRouter();
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [workspace, setWorkspace] =
    useState<IdentityMeWorkspaceResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setStatus("loading");
    setErrorMessage("");
    try {
      const data = await fetchIdentityMeWorkspace(signal);
      setWorkspace(data);
      setStatus("ready");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMessage(
        formatUserFacingError(
          error,
          "Không thể tải thông tin tài khoản lúc này. Vui lòng thử lại.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadWorkspace]);

  const handleProfileSaved = useCallback(
    (updated: IdentityUserProfilePublic) => {
      setWorkspace((prev) => (prev ? { ...prev, profile: updated } : prev));
      router.refresh();
    },
    [router],
  );

  if (status === "loading" && !workspace) {
    return (
      <div
        className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12"
        aria-label="Đang tải trang quản lý tài khoản"
      >
        <Skeleton className="h-[420px] rounded-xl xl:col-span-7" />
        <Skeleton className="h-[360px] rounded-xl xl:col-span-5" />
      </div>
    );
  }

  if (status === "error" && !workspace) {
    return (
      <div
        role="alert"
        className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-5 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Không thể tải hồ sơ tài khoản</p>
            <p className="mt-0.5 text-xs">{errorMessage}</p>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void loadWorkspace()}
          className="self-start sm:self-auto"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Thử lại</span>
        </Button>
      </div>
    );
  }

  if (!workspace) {
    return null;
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <PersonalProfileCard
            user={user}
            profile={workspace.profile}
            onProfileSaved={handleProfileSaved}
          />
        </div>

        <div className="space-y-5 xl:col-span-5">
          <ChangePasswordCard
            idPrefix="account"
            onPasswordChanged={() => {
              void loadWorkspace();
            }}
          />

          <Card>
            <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                    <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                    Bảo vệ đăng nhập
                  </span>
                  <Badge
                    variant={
                      workspace.mfa.is_enabled
                        ? "success"
                        : workspace.mfa.required_by_org_policy
                          ? "warning"
                          : "neutral"
                    }
                  >
                    {workspace.mfa.is_enabled
                      ? "Đã bật xác thực 2 bước"
                      : "Chưa bật xác thực 2 bước"}
                  </Badge>
                </div>
                <p className="flex items-center gap-1.5 text-xs text-text-secondary tabular-nums">
                  <Laptop className="h-3.5 w-3.5 shrink-0 text-text-muted" aria-hidden="true" />
                  <span>
                    Đang mở {formatNumberVi(workspace.sessions.length)} phiên đăng nhập trên tài khoản này.
                  </span>
                </p>
              </div>

              <Link
                href="/settings?tab=sessions"
                prefetch={false}
                className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-lg border border-border bg-surface px-3 py-1.5 text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:self-auto"
              >
                <span>Phiên &amp; bảo mật</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
