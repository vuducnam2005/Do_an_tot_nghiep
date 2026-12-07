"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  Archive,
  Building2,
  CheckCircle2,
  ChevronDown,
  Download,
  Layers,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";

import {
  computeQuotaUtilizationPercent,
  getQuotaBarSeverity,
  mapIsolationModeLabel,
  mapTenantRoleLabel,
  mapTenantStatusLabel,
  mapTenantTierLabel,
  mapWorkspaceTypeLabel,
} from "@/components/organization/tenant-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createTenantOrg,
  createTenantPortabilityBundle,
  createTenantWorkspace,
  downloadTenantPortabilityBundle,
  fetchCrossOrgSummary,
  fetchTenantAdminWorkspace,
  runTenantRetention,
  switchTenantContext,
  TENANT_CONTEXT_CHANGED_EVENT,
  updateTenantOrg,
  updateTenantQuota,
  upsertTenantMembership,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { UserRole } from "@/types/auth";
import type {
  CrossOrgAggregationResponse,
  TenantAdminWorkspaceResponse,
  TenantRole,
  TenantTier,
  WorkspaceType,
} from "@/types/tenant";

const LIFECYCLE_ACTION_LABELS: Record<string, string> = {
  ONBOARDED: "Khởi tạo tổ chức",
  WORKSPACE_CREATED: "Tạo không gian làm việc",
  CONTEXT_SWITCHED: "Chuyển ngữ cảnh làm việc",
  MEMBERSHIP_UPDATED: "Cập nhật phân quyền thành viên",
  QUOTA_UPDATED: "Điều chỉnh hạn mức tài nguyên",
  RESOURCE_BOUND: "Gán quyền sở hữu tài nguyên",
  RETENTION_APPLIED: "Thực thi chính sách lưu giữ",
  EXPORT_PORTABILITY_CREATED: "Xuất gói chuyển đổi dữ liệu",
  CROSS_TENANT_SPOOF_BLOCKED: "Chặn truy cập chéo tổ chức",
  SUSPENDED: "Tạm khóa tổ chức",
  REACTIVATED: "Kích hoạt lại tổ chức",
};

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function TenantGovernancePanel({
  currentUserRole,
  onStatusBanner,
}: {
  currentUserRole: UserRole;
  onStatusBanner: (banner: { type: "success" | "error"; text: string }) => void;
}) {
  const router = useRouter();
  const isGlobalAdmin = currentUserRole === "admin";

  const [workspaceData, setWorkspaceData] =
    useState<TenantAdminWorkspaceResponse | null>(null);
  const [crossOrgData, setCrossOrgData] =
    useState<CrossOrgAggregationResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Onboarding form
  const [newTenantCode, setNewTenantCode] = useState("");
  const [newTenantName, setNewTenantName] = useState("");
  const [newTenantTier, setNewTenantTier] = useState<TenantTier>("PRO");
  const [newTenantRetentionDays, setNewTenantRetentionDays] = useState(365);
  const [newInitialWorkspaceName, setNewInitialWorkspaceName] =
    useState("Không gian chính");

  // Workspace creation form
  const [wsCodeInput, setWsCodeInput] = useState("");
  const [wsNameInput, setWsNameInput] = useState("");
  const [wsTypeInput, setWsTypeInput] = useState<WorkspaceType>("PRODUCTION");

  // Membership form
  const [memUserIdInput, setMemUserIdInput] = useState("");
  const [memRoleInput, setMemRoleInput] = useState<TenantRole>("MEMBER");
  const [memCanExport, setMemCanExport] = useState(false);
  const [memCanCrossOrg, setMemCanCrossOrg] = useState(false);

  // Quota form
  const [quotaWorkspaces, setQuotaWorkspaces] = useState(10);
  const [quotaUsers, setQuotaUsers] = useState(100);
  const [quotaLocations, setQuotaLocations] = useState(30);
  const [quotaSources, setQuotaSources] = useState(25);
  const [quotaDocs, setQuotaDocs] = useState(250);
  const [quotaAiPerDay, setQuotaAiPerDay] = useState(500);
  const [quotaJobsPerDay, setQuotaJobsPerDay] = useState(120);
  const [quotaEnforced, setQuotaEnforced] = useState(true);

  const [retentionReportVi, setRetentionReportVi] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const adminWs = await fetchTenantAdminWorkspace(signal);
      if (signal?.aborted) {
        return;
      }
      setWorkspaceData(adminWs);
      const q = adminWs.context.quota;
      setQuotaWorkspaces(q.max_workspaces);
      setQuotaUsers(q.max_users);
      setQuotaLocations(q.max_locations);
      setQuotaSources(q.max_data_sources);
      setQuotaDocs(q.max_knowledge_docs);
      setQuotaAiPerDay(q.max_ai_requests_per_day);
      setQuotaJobsPerDay(q.max_jobs_per_day);
      setQuotaEnforced(q.enforce_quotas);

      if (adminWs.context.cross_org_aggregation_allowed) {
        const agg = await fetchCrossOrgSummary(signal).catch(() => null);
        if (!signal?.aborted) {
          setCrossOrgData(agg);
        }
      } else {
        setCrossOrgData(null);
      }
    } catch (error) {
      if (isAbortError(error)) {
        return;
      }
      setLoadError(formatUserFacingError(error));
    } finally {
      if (!signal?.aborted) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    const onTenantChanged = () => {
      void loadWorkspace();
    };
    window.addEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
      window.removeEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    };
  }, [loadWorkspace]);

  const handleSwitchContext = async (tenantId: string, workspaceId?: string) => {
    setBusyAction("switch");
    try {
      const updated = await switchTenantContext({
        tenant_id: tenantId,
        workspace_id: workspaceId ?? null,
      });
      await loadWorkspace();
      router.refresh();
      onStatusBanner({
        type: "success",
        text: `Đã chuyển ngữ cảnh làm việc sang "${updated.active_tenant.tenant_name}" (${updated.active_workspace.workspace_name}).`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleOnboardTenant = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusyAction("onboard");
    try {
      const created = await createTenantOrg({
        tenant_code: newTenantCode.trim().toLowerCase(),
        tenant_name: newTenantName.trim(),
        tier: newTenantTier,
        retention_days: newTenantRetentionDays,
        initial_workspace_name: newInitialWorkspaceName.trim(),
      });
      setNewTenantCode("");
      setNewTenantName("");
      await loadWorkspace();
      router.refresh();
      onStatusBanner({
        type: "success",
        text: `Đã khởi tạo đơn vị tổ chức "${created.active_tenant.tenant_name}" thành công.`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleToggleTenantStatus = async () => {
    if (!workspaceData) {
      return;
    }
    const t = workspaceData.context.active_tenant;
    const nextStatus = t.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE";
    setBusyAction("status");
    try {
      const updated = await updateTenantOrg(t.tenant_id, { status: nextStatus });
      await loadWorkspace();
      router.refresh();
      onStatusBanner({
        type: "success",
        text: `Đã chuyển trạng thái "${updated.tenant_name}" sang "${mapTenantStatusLabel(updated.status)}".`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateWorkspace = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!workspaceData) {
      return;
    }
    setBusyAction("workspace");
    try {
      const ws = await createTenantWorkspace(
        workspaceData.context.active_tenant.tenant_id,
        {
          workspace_code: wsCodeInput.trim().toLowerCase(),
          workspace_name: wsNameInput.trim(),
          workspace_type: wsTypeInput,
        },
      );
      setWsCodeInput("");
      setWsNameInput("");
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: `Đã tạo không gian làm việc "${ws.workspace_name}".`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleUpsertMember = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!workspaceData) {
      return;
    }
    const parsedId = Number(memUserIdInput.trim());
    if (!Number.isInteger(parsedId) || parsedId <= 0) {
      onStatusBanner({
        type: "error",
        text: "Vui lòng nhập mã số tài khoản hợp lệ.",
      });
      return;
    }
    setBusyAction("member");
    try {
      const item = await upsertTenantMembership(
        workspaceData.context.active_tenant.tenant_id,
        {
          user_id: parsedId,
          tenant_role: memRoleInput,
          can_export_portability: memCanExport,
          can_cross_org_aggregate: memCanCrossOrg,
          is_active: true,
        },
      );
      setMemUserIdInput("");
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: `Đã cập nhật phân quyền cho "${item.username}".`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveQuotas = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!workspaceData) {
      return;
    }
    setBusyAction("quota");
    try {
      await updateTenantQuota(workspaceData.context.active_tenant.tenant_id, {
        max_workspaces: quotaWorkspaces,
        max_users: quotaUsers,
        max_locations: quotaLocations,
        max_data_sources: quotaSources,
        max_knowledge_docs: quotaDocs,
        max_ai_requests_per_day: quotaAiPerDay,
        max_jobs_per_day: quotaJobsPerDay,
        enforce_quotas: quotaEnforced,
      });
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: "Đã cập nhật hạn mức tài nguyên cho tổ chức hiện tại.",
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRetention = async (dryRun: boolean) => {
    if (!workspaceData) {
      return;
    }
    setBusyAction(dryRun ? "retention-dry" : "retention-apply");
    try {
      const res = await runTenantRetention(
        workspaceData.context.active_tenant.tenant_id,
        dryRun,
      );
      setRetentionReportVi(res.message_vi);
      await loadWorkspace();
      onStatusBanner({ type: "success", text: res.message_vi });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreatePortability = async () => {
    if (!workspaceData) {
      return;
    }
    setBusyAction("portability");
    try {
      const bundle = await createTenantPortabilityBundle(
        workspaceData.context.active_tenant.tenant_id,
        "TENANT_PORTABILITY_EXPORT",
      );
      await loadWorkspace();
      onStatusBanner({
        type: "success",
        text: `Đã tạo gói xuất dữ liệu chuyển đổi (${bundle.records_count} bản ghi, đã loại bỏ thông tin mật).`,
      });
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  const handleDownloadPortability = async (bundleId: string) => {
    if (!workspaceData) {
      return;
    }
    setBusyAction(`dl-${bundleId}`);
    try {
      const { blob, filename } = await downloadTenantPortabilityBundle(
        workspaceData.context.active_tenant.tenant_id,
        bundleId,
      );
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      onStatusBanner({ type: "error", text: formatUserFacingError(error) });
    } finally {
      setBusyAction(null);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-36 w-full rounded-xl" />
        <Skeleton className="h-56 w-full rounded-xl" />
      </div>
    );
  }

  if (loadError || !workspaceData) {
    return (
      <Card className="border-danger-border bg-danger-bg text-danger-text">
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 text-danger-text" />
            <div>
              <p className="text-sm font-semibold text-danger-text">
                Không thể tải không gian quản trị phân tách tổ chức
              </p>
              <p className="text-xs text-danger-text/90">
                {loadError ?? "Dữ liệu quản trị hiện chưa sẵn sàng."}
              </p>
            </div>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="mr-1.5 h-4 w-4" />
            Thử lại
          </Button>
        </CardContent>
      </Card>
    );
  }

  const ctx = workspaceData.context;
  const activeTenant = ctx.active_tenant;
  const activeWs = ctx.active_workspace;
  const isDefaultTenant = activeTenant.tenant_code === "default_retail";
  const isTenantOwnerOrAdmin =
    isGlobalAdmin || ctx.membership_role === "TENANT_OWNER";
  const canMutateTenantAdmin =
    ctx.can_manage_tenant && isTenantOwnerOrAdmin;
  const effectiveTenantRoleLabel =
    !isTenantOwnerOrAdmin && currentUserRole === "manager"
      ? "Quản lý đơn vị"
      : mapTenantRoleLabel(ctx.membership_role);

  const quotaMetrics = [
    {
      label: "Không gian làm việc",
      used: ctx.usage.workspaces_count,
      max: ctx.quota.max_workspaces,
    },
    {
      label: "Thành viên hoạt động",
      used: ctx.usage.users_count,
      max: ctx.quota.max_users,
    },
    {
      label: "Chi nhánh & Kho hàng",
      used: ctx.usage.locations_count,
      max: ctx.quota.max_locations,
    },
    {
      label: "Nguồn kết nối dữ liệu",
      used: ctx.usage.data_sources_count,
      max: ctx.quota.max_data_sources,
    },
    {
      label: "Tài liệu tri thức nội bộ",
      used: ctx.usage.knowledge_docs_count,
      max: ctx.quota.max_knowledge_docs,
    },
    {
      label: "Lượt hỏi trợ lý hôm nay",
      used: ctx.usage.ai_requests_today,
      max: ctx.quota.max_ai_requests_per_day,
    },
    {
      label: "Tác vụ nền trong ngày",
      used: ctx.usage.jobs_today,
      max: ctx.quota.max_jobs_per_day,
    },
  ];

  return (
    <div className="space-y-6" data-testid="tenant-governance-panel">
      {/* 1. Active Context & Isolation Boundary */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <ShieldCheck className="h-5 w-5 text-primary" />
              Ngữ cảnh phân tách tổ chức & Không gian làm việc hiện tại
            </CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={
                  activeTenant.status === "ACTIVE" ? "success" : "warning"
                }
              >
                {mapTenantStatusLabel(activeTenant.status)}
              </Badge>
              <Badge variant="neutral">
                Gói cấu hình: {mapTenantTierLabel(activeTenant.tier)}
              </Badge>
              {!isDefaultTenant && isTenantOwnerOrAdmin ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busyAction === "status"}
                  onClick={() => void handleToggleTenantStatus()}
                >
                  {activeTenant.status === "ACTIVE"
                    ? "Tạm khóa tổ chức"
                    : "Kích hoạt lại"}
                </Button>
              ) : null}
            </div>
          </div>
          <p className="text-xs text-text-secondary">{ctx.isolation_note_vi}</p>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <div
              className="rounded-lg border border-border bg-surface-muted p-3"
              title={`Mã nội bộ: ${activeTenant.tenant_code}`}
            >
              <p className="text-xs text-text-muted">Đơn vị tổ chức</p>
              <p className="mt-1 text-sm font-semibold text-navy-900">
                {activeTenant.tenant_name}
              </p>
              <p className="text-xs text-text-muted">
                {mapTenantTierLabel(activeTenant.tier)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface-muted p-3">
              <p className="text-xs text-text-muted">Không gian làm việc</p>
              <p className="mt-1 text-sm font-semibold text-navy-900">
                {activeWs.workspace_name}
              </p>
              <p className="text-xs text-text-muted">
                {mapWorkspaceTypeLabel(activeWs.workspace_type)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface-muted p-3">
              <p className="text-xs text-text-muted">Chế độ cô lập</p>
              <p className="mt-1 text-xs font-medium text-navy-900">
                {mapIsolationModeLabel(activeTenant.isolation_mode)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface-muted p-3">
              <p className="text-xs text-text-muted">Thời hạn lưu giữ</p>
              <p className="mt-1 text-sm font-semibold text-navy-900 tabular-nums">
                {formatNumberVi(activeTenant.retention_days)} ngày
              </p>
              <p className="text-xs text-text-muted">
                Vai trò tổ chức: {effectiveTenantRoleLabel}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 border-t border-border pt-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-medium text-neutral-700">
              <span>Chuyển nhanh đơn vị tổ chức</span>
              <div className="relative">
                <select
                  aria-label="Chọn đơn vị tổ chức làm việc"
                  data-testid="tenant-admin-switch-tenant"
                  value={activeTenant.tenant_id}
                  disabled={busyAction === "switch"}
                  onChange={(e) => void handleSwitchContext(e.target.value)}
                  className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900"
                >
                  {ctx.accessible_tenants.map((item) => (
                    <option key={item.tenant_id} value={item.tenant_id}>
                      {item.tenant_name} ({mapTenantStatusLabel(item.status)})
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </label>
            <label className="space-y-1 text-xs font-medium text-neutral-700">
              <span>Không gian trong tổ chức đang chọn</span>
              <div className="relative">
                <select
                  aria-label="Chọn không gian làm việc trong tổ chức"
                  data-testid="tenant-admin-switch-workspace"
                  value={activeWs.workspace_id}
                  disabled={busyAction === "switch"}
                  onChange={(e) =>
                    void handleSwitchContext(activeTenant.tenant_id, e.target.value)
                  }
                  className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm text-navy-900"
                >
                  {ctx.workspaces_in_active_tenant.map((ws) => (
                    <option key={ws.workspace_id} value={ws.workspace_id}>
                      {ws.workspace_name}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </label>
          </div>
        </CardContent>
      </Card>

      {/* 2. Onboarding & Workspaces */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {isGlobalAdmin ? (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-sm font-semibold text-navy-900">
                <Building2 className="h-4 w-4 text-primary" />
                Khởi tạo đơn vị tổ chức độc lập mới
              </CardTitle>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => void handleOnboardTenant(e)}
                className="grid grid-cols-1 gap-3 sm:grid-cols-2"
              >
                <label className="space-y-1 text-xs font-medium text-neutral-700">
                  <span>Mã định danh tổ chức</span>
                  <input
                    type="text"
                    required
                    value={newTenantCode}
                    onChange={(e) => setNewTenantCode(e.target.value)}
                    placeholder="VD: mien_bac_retail"
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm"
                  />
                </label>
                <label className="space-y-1 text-xs font-medium text-neutral-700">
                  <span>Tên đơn vị tổ chức</span>
                  <input
                    type="text"
                    required
                    value={newTenantName}
                    onChange={(e) => setNewTenantName(e.target.value)}
                    placeholder="VD: Chuỗi Bán lẻ Miền Bắc"
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm"
                  />
                </label>
                <label className="space-y-1 text-xs font-medium text-neutral-700">
                  <span>Nhóm hạn mức tài nguyên</span>
                  <div className="relative">
                    <select
                      value={newTenantTier}
                      onChange={(e) =>
                        setNewTenantTier(e.target.value as TenantTier)
                      }
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-sm"
                    >
                      <option value="FREE">Khởi đầu giới hạn</option>
                      <option value="PRO">Mở rộng nhiều đơn vị</option>
                      <option value="ENTERPRISE">Doanh nghiệp chuyên biệt</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>
                <label className="space-y-1 text-xs font-medium text-neutral-700">
                  <span>Lưu giữ dữ liệu (ngày)</span>
                  <input
                    type="number"
                    min={30}
                    max={3650}
                    value={newTenantRetentionDays}
                    onChange={(e) =>
                      setNewTenantRetentionDays(Number(e.target.value) || 365)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm"
                  />
                </label>
                <label className="space-y-1 text-xs font-medium text-neutral-700 sm:col-span-2">
                  <span>Tên không gian làm việc khởi đầu</span>
                  <input
                    type="text"
                    required
                    value={newInitialWorkspaceName}
                    onChange={(e) => setNewInitialWorkspaceName(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm"
                  />
                </label>
                <div className="sm:col-span-2">
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyAction === "onboard"}
                    data-testid="create-tenant-submit-btn"
                  >
                    {busyAction === "onboard" ? (
                      <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
                    ) : (
                      <Plus className="mr-1.5 h-4 w-4" />
                    )}
                    Khởi tạo tổ chức mới
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        ) : null}

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <Layers className="h-4 w-4 text-primary" />
              Không gian làm việc trực thuộc ({ctx.workspaces_in_active_tenant.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              {ctx.workspaces_in_active_tenant.map((ws) => (
                <div
                  key={ws.workspace_id}
                  title={`Mã không gian: ${ws.workspace_code}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-navy-900">
                      {ws.workspace_name}
                    </p>
                    <p className="text-text-muted">
                      {mapWorkspaceTypeLabel(ws.workspace_type)}
                    </p>
                  </div>
                  {ws.is_default ? (
                    <Badge variant="teal">Mặc định</Badge>
                  ) : null}
                </div>
              ))}
            </div>

            {canMutateTenantAdmin ? (
              <form
                onSubmit={(e) => void handleCreateWorkspace(e)}
                className="grid grid-cols-1 gap-2 border-t border-border pt-3 sm:grid-cols-3"
              >
                <input
                  type="text"
                  required
                  aria-label="Mã không gian làm việc mới"
                  value={wsCodeInput}
                  onChange={(e) => setWsCodeInput(e.target.value)}
                  placeholder="Mã không gian (VD: kho_tong)"
                  className="h-9 rounded-lg border border-border bg-white px-2.5 text-xs"
                />
                <input
                  type="text"
                  required
                  aria-label="Tên không gian làm việc mới"
                  value={wsNameInput}
                  onChange={(e) => setWsNameInput(e.target.value)}
                  placeholder="Tên không gian mới"
                  className="h-9 rounded-lg border border-border bg-white px-2.5 text-xs"
                />
                <div className="flex gap-2">
                  <div className="relative flex-1">
                    <select
                      aria-label="Loại không gian làm việc mới"
                      value={wsTypeInput}
                      onChange={(e) =>
                        setWsTypeInput(e.target.value as WorkspaceType)
                      }
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2 pr-7 text-xs"
                    >
                      <option value="PRODUCTION">Chính thức</option>
                      <option value="SANDBOX">Thử nghiệm</option>
                      <option value="REGIONAL_UNIT">Theo vùng</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyAction === "workspace"}
                  >
                    Thêm
                  </Button>
                </div>
              </form>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* 3. Resource Quotas & Utilization */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <Lock className="h-4 w-4 text-primary" />
              Hạn mức tài nguyên & Mức sử dụng theo tổ chức
            </CardTitle>
            <Badge variant={ctx.quota.enforce_quotas ? "success" : "neutral"}>
              {ctx.quota.enforce_quotas
                ? "Đang thực thi chặn vượt ngưỡng"
                : "Đang tạm mở giới hạn"}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {quotaMetrics.map((m) => {
              const pct = computeQuotaUtilizationPercent(m.used, m.max);
              const sev = getQuotaBarSeverity(m.used, m.max);
              return (
                <div
                  key={m.label}
                  className="rounded-lg border border-border bg-surface p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-text-secondary">
                      {m.label}
                    </span>
                    <span className="font-semibold text-navy-900 tabular-nums">
                      {formatNumberVi(m.used)}/{formatNumberVi(m.max)}
                    </span>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full border border-border/80 bg-surface-muted">
                    <div
                      className={cn(
                        "h-full rounded-full transition-all",
                        sev === "critical"
                          ? "bg-danger"
                          : sev === "warning"
                            ? "bg-warning"
                            : "bg-primary",
                      )}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {isGlobalAdmin ? (
            <form
              onSubmit={(e) => void handleSaveQuotas(e)}
              className="grid grid-cols-2 gap-3 border-t border-border pt-4 sm:grid-cols-4 lg:grid-cols-8"
            >
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Không gian</span>
                <input
                  type="number"
                  min={1}
                  value={quotaWorkspaces}
                  onChange={(e) => setQuotaWorkspaces(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Thành viên</span>
                <input
                  type="number"
                  min={1}
                  value={quotaUsers}
                  onChange={(e) => setQuotaUsers(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Chi nhánh</span>
                <input
                  type="number"
                  min={1}
                  value={quotaLocations}
                  onChange={(e) => setQuotaLocations(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Nguồn dữ liệu</span>
                <input
                  type="number"
                  min={1}
                  value={quotaSources}
                  onChange={(e) => setQuotaSources(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Tài liệu</span>
                <input
                  type="number"
                  min={1}
                  value={quotaDocs}
                  onChange={(e) => setQuotaDocs(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Hỏi đáp/ngày</span>
                <input
                  type="number"
                  min={1}
                  value={quotaAiPerDay}
                  onChange={(e) => setQuotaAiPerDay(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs text-neutral-600">
                <span>Tác vụ/ngày</span>
                <input
                  type="number"
                  min={1}
                  value={quotaJobsPerDay}
                  onChange={(e) => setQuotaJobsPerDay(Number(e.target.value) || 1)}
                  className="h-8 w-full rounded border border-border px-2 text-xs"
                />
              </label>
              <div className="flex flex-col justify-end gap-1">
                <label className="flex items-center gap-1.5 text-xs text-neutral-700">
                  <input
                    type="checkbox"
                    checked={quotaEnforced}
                    onChange={(e) => setQuotaEnforced(e.target.checked)}
                  />
                  <span>Bật chặn</span>
                </label>
                <Button
                  type="submit"
                  size="sm"
                  disabled={busyAction === "quota"}
                >
                  Lưu hạn mức
                </Button>
              </div>
            </form>
          ) : null}
        </CardContent>
      </Card>

      {/* 4. Memberships & Retention/Portability */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <Users className="h-4 w-4 text-primary" />
              Thành viên thuộc đơn vị tổ chức ({workspaceData.memberships.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-2">
              {workspaceData.memberships.map((m) => (
                <div
                  key={m.membership_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-navy-900">
                      {m.display_name}
                      {m.username.toLowerCase() !== m.display_name.trim().toLowerCase()
                        ? ` (@${m.username})`
                        : ""}
                    </p>
                    <p className="text-text-muted">
                      {!isTenantOwnerOrAdmin &&
                      m.username === "manager" &&
                      m.tenant_role === "TENANT_ADMIN"
                        ? "Quản lý đơn vị"
                        : mapTenantRoleLabel(m.tenant_role)}
                      {m.can_export_portability ? " · Xuất gói chuyển đổi" : ""}
                      {m.can_cross_org_aggregate
                        ? " · Tổng hợp liên tổ chức"
                        : ""}
                    </p>
                  </div>
                  <Badge variant={m.is_active ? "success" : "neutral"}>
                    {m.is_active ? "Hoạt động" : "Tạm ngưng"}
                  </Badge>
                </div>
              ))}
            </div>

            {canMutateTenantAdmin ? (
              <form
                onSubmit={(e) => void handleUpsertMember(e)}
                className="space-y-2 border-t border-border pt-3"
              >
                <p className="text-xs font-medium text-text-secondary">
                  Thêm hoặc cập nhật thành viên theo mã số tài khoản
                </p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <input
                    type="number"
                    min={1}
                    required
                    aria-label="Mã số tài khoản thành viên"
                    value={memUserIdInput}
                    onChange={(e) => setMemUserIdInput(e.target.value)}
                    placeholder="Mã số tài khoản"
                    className="h-9 rounded-lg border border-border px-2.5 text-xs"
                  />
                  <div className="relative">
                    <select
                      aria-label="Vai trò thành viên trong tổ chức"
                      value={memRoleInput}
                      onChange={(e) =>
                        setMemRoleInput(e.target.value as TenantRole)
                      }
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-white pl-2.5 pr-8 text-xs"
                    >
                      <option value="MEMBER">Thành viên vận hành</option>
                      <option value="TENANT_ADMIN">Quản trị viên tổ chức</option>
                      <option value="TENANT_OWNER">Chủ sở hữu tổ chức</option>
                      <option value="CROSS_ORG_AUDITOR">
                        Kiểm soát liên tổ chức
                      </option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    disabled={busyAction === "member"}
                  >
                    Cập nhật thành viên
                  </Button>
                </div>
                <div className="flex flex-wrap gap-4 text-xs text-text-secondary">
                  <label className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={memCanExport}
                      onChange={(e) => setMemCanExport(e.target.checked)}
                    />
                    <span>Cho phép xuất gói chuyển đổi dữ liệu</span>
                  </label>
                  <label className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={memCanCrossOrg}
                      onChange={(e) => setMemCanCrossOrg(e.target.checked)}
                    />
                    <span>Cho phép xem tổng hợp liên tổ chức</span>
                  </label>
                </div>
              </form>
            ) : (
              <p className="border-t border-border pt-3 text-xs text-text-muted">
                Chế độ xem dành cho {effectiveTenantRoleLabel.toLowerCase()} — thao tác phân quyền thành viên tổ chức chỉ dành cho chủ sở hữu tổ chức hoặc quản trị viên hệ thống.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm font-semibold text-navy-900">
              <Archive className="h-4 w-4 text-primary" />
              Lưu giữ dữ liệu & Xuất gói chuyển đổi riêng tổ chức
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {isTenantOwnerOrAdmin ? (
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busyAction !== null}
                  onClick={() => void handleRetention(true)}
                >
                  Chạy thử kiểm tra lưu giữ
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busyAction !== null}
                  onClick={() => void handleRetention(false)}
                >
                  Thực thi dọn dữ liệu quá hạn
                </Button>
                {ctx.can_export_portability ? (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busyAction !== null}
                    onClick={() => void handleCreatePortability()}
                    data-testid="export-portability-btn"
                  >
                    <CheckCircle2 className="mr-1.5 h-4 w-4" />
                    Tạo gói xuất chuyển đổi
                  </Button>
                ) : null}
              </div>
            ) : (
              <p className="rounded-lg border border-border bg-surface-muted px-3 py-2 text-xs text-text-muted">
                Thao tác dọn dữ liệu quá hạn và tạo gói xuất chuyển đổi yêu cầu quyền chủ sở hữu tổ chức hoặc quản trị viên hệ thống.
              </p>
            )}

            {retentionReportVi ? (
              <p className="rounded-lg border border-border bg-surface-muted px-3 py-2 text-xs text-navy-900">
                {retentionReportVi}
              </p>
            ) : null}

            <div className="space-y-2">
              {workspaceData.portability_bundles.length === 0 ? (
                <p className="text-xs text-neutral-500">
                  Chưa có gói xuất chuyển đổi nào được tạo cho đơn vị tổ chức này.
                </p>
              ) : (
                workspaceData.portability_bundles.map((b) => (
                  <div
                    key={b.bundle_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-navy-900">
                        {formatNumberVi(b.records_count)} bản ghi · Lưu giữ{" "}
                        {formatNumberVi(b.retention_days_applied)} ngày
                      </p>
                      <p
                        className="text-neutral-500"
                        title={`Mã kiểm chứng toàn vẹn: ${b.manifest_sha256}`}
                      >
                        Đã ký kiểm chứng toàn vẹn ·{" "}
                        {formatDateTimeVi(b.created_at)}
                      </p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyAction === `dl-${b.bundle_id}`}
                      onClick={() =>
                        void handleDownloadPortability(b.bundle_id)
                      }
                    >
                      <Download className="mr-1.5 h-3.5 w-3.5" />
                      Tải gói ZIP
                    </Button>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* 5. Controlled Cross-Org Aggregation (rendered ONLY when explicitly authorized) */}
      {ctx.cross_org_aggregation_allowed && crossOrgData ? (
        <Card data-testid="cross-org-summary-card">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-semibold text-navy-900">
              Tổng hợp có kiểm soát liên đơn vị tổ chức (
              {formatNumberVi(crossOrgData.permitted_tenants_count)} tổ chức)
            </CardTitle>
            <p className="text-xs text-neutral-600">{crossOrgData.scope_note_vi}</p>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-neutral-500">
                    <th className="py-2 pr-3 font-medium">Đơn vị tổ chức</th>
                    <th className="py-2 pr-3 font-medium">Không gian</th>
                    <th className="py-2 pr-3 font-medium">Thành viên</th>
                    <th className="py-2 pr-3 font-medium">Nguồn kết nối</th>
                    <th className="py-2 pr-3 font-medium">Tài liệu</th>
                    <th className="py-2 font-medium">Tác vụ hôm nay</th>
                  </tr>
                </thead>
                <tbody>
                  {crossOrgData.items.map((row) => (
                    <tr
                      key={row.tenant_id}
                      className="border-b border-border/60 text-navy-900"
                    >
                      <td
                        className="py-2 pr-3 font-medium"
                        title={`Mã định danh: ${row.tenant_code}`}
                      >
                        {row.tenant_name}
                      </td>
                      <td className="py-2 pr-3">
                        {formatNumberVi(row.workspaces_count)}
                      </td>
                      <td className="py-2 pr-3">
                        {formatNumberVi(row.active_members_count)}
                      </td>
                      <td className="py-2 pr-3">
                        {formatNumberVi(row.sources_count)}
                      </td>
                      <td className="py-2 pr-3">
                        {formatNumberVi(row.docs_count)}
                      </td>
                      <td className="py-2">{formatNumberVi(row.jobs_today)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* 6. Lifecycle Audit Stream */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-semibold text-navy-900">
            Nhật ký quản trị & ngăn chặn truy cập chéo tổ chức gần đây
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {workspaceData.lifecycle_events.slice(0, 8).map((evt) => (
            <div
              key={evt.event_id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/70 px-3 py-2 text-xs"
            >
              <div>
                <span className="font-semibold text-navy-900">
                  {LIFECYCLE_ACTION_LABELS[evt.action_type] ?? evt.action_type}
                </span>
                <span className="mx-1.5 text-text-muted">·</span>
                <span className="text-text-secondary">{evt.summary_vi}</span>
              </div>
              <span className="text-text-muted tabular-nums">
                {formatDateTimeVi(evt.created_at)}
              </span>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
