"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  ChevronDown,
  Download,
  FileLock2,
  HardDriveDownload,
  Lock,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import {
  AUDIT_DOMAIN_OPTIONS,
  formatByteSizeVi,
  getAccessReviewStatusMetaVi,
  getAccessReviewTypeLabelVi,
  getAuditActionLabelVi,
  getAuditDomainLabelVi,
  getAuditOutcomeMetaVi,
  getAuditSeverityMetaVi,
  getBackupScopeLabelVi,
  getBackupStatusMetaVi,
  getThreatControlMetaVi,
  type AuditWorkspaceTab,
} from "@/components/audit/audit-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createBackupBundle,
  decideAccessReview,
  fetchAuditEvents,
  fetchAuditWorkspace,
  getAuditEventsExportCsvUrl,
  runAccessReviewScan,
  updatePrivacyPolicy,
  verifyAuditChain,
  verifyBackupIsolatedRestore,
  verifyThreatReview,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AccessReviewType,
  AuditWorkspaceResponse,
  BackupBundleScope,
  CentralAuditEventItem,
} from "@/types/audit";

interface AuditSecurityViewProps {
  canViewAudit: boolean;
  canManageAudit: boolean;
  canManageBackups: boolean;
}

export function AuditSecurityView({
  canViewAudit,
  canManageAudit,
  canManageBackups,
}: AuditSecurityViewProps) {
  const [activeTab, setActiveTab] = useState<AuditWorkspaceTab>("events");
  const [workspace, setWorkspace] = useState<AuditWorkspaceResponse | null>(
    null,
  );
  const [events, setEvents] = useState<CentralAuditEventItem[]>([]);
  const [loading, setLoading] = useState(canViewAudit);
  const [errorMsg, setErrorMsg] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [actionErr, setActionErr] = useState("");

  // Event filters
  const [domainFilter, setDomainFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [eventsBusy, setEventsBusy] = useState(false);

  // Governance actions busy flags
  const [chainBusy, setChainBusy] = useState(false);
  const [reviewScanType, setReviewScanType] = useState<AccessReviewType>(
    "ROLE_PERMISSION_REVIEW",
  );
  const [reviewScanBusy, setReviewScanBusy] = useState(false);
  const [decidingReviewId, setDecidingReviewId] = useState<string | null>(null);

  // Privacy policy form state
  const [retentionDays, setRetentionDays] = useState(365);
  const [maskIp, setMaskIp] = useState(true);
  const [maskExports, setMaskExports] = useState(true);
  const [exportMaxRows, setExportMaxRows] = useState(10000);
  const [backupRetCount, setBackupRetCount] = useState(7);
  const [policyBusy, setPolicyBusy] = useState(false);

  // Backup state
  const [backupScope, setBackupScope] = useState<BackupBundleScope>(
    "FULL_SYSTEM_CONSISTENT",
  );
  const [includeAuthPartition, setIncludeAuthPartition] = useState(true);
  const [backupBusy, setBackupBusy] = useState(false);
  const [restoringBackupId, setRestoringBackupId] = useState<string | null>(
    null,
  );
  const [verifyingThreatId, setVerifyingThreatId] = useState<string | null>(
    null,
  );

  const loadWorkspace = useCallback(async () => {
    if (!canViewAudit) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMsg("");
    try {
      const ws = await fetchAuditWorkspace(100);
      setWorkspace(ws);
      setEvents(ws.events);
      setRetentionDays(ws.policy.audit_retention_days);
      setMaskIp(ws.policy.mask_ip_addresses);
      setMaskExports(ws.policy.mask_pii_in_exports);
      setExportMaxRows(ws.policy.export_max_rows_scoped);
      setBackupRetCount(ws.policy.backup_retention_count);
    } catch (err) {
      setErrorMsg(
        formatUserFacingError(
          err,
          "Không thể tải nhật ký kiểm toán và cấu hình an toàn dữ liệu.",
        ),
      );
    } finally {
      setLoading(false);
    }
  }, [canViewAudit]);

  useEffect(() => {
    if (!canViewAudit) {
      return;
    }
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [canViewAudit, loadWorkspace]);

  const applyEventFilters = async () => {
    setEventsBusy(true);
    setActionErr("");
    try {
      const res = await fetchAuditEvents({
        event_domain: domainFilter || undefined,
        severity: severityFilter || undefined,
        q: searchQuery.trim() || undefined,
        limit: 120,
      });
      setEvents(res.events);
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể lọc danh sách nhật ký."),
      );
    } finally {
      setEventsBusy(false);
    }
  };

  const handleVerifyChain = async () => {
    setChainBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const res = await verifyAuditChain();
      setActionMsg(res.message_vi);
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể kiểm tra chuỗi toàn vẹn."),
      );
    } finally {
      setChainBusy(false);
    }
  };

  const handleRunAccessReview = async () => {
    setReviewScanBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const created = await runAccessReviewScan(reviewScanType);
      setActionMsg(`Đã tạo hồ sơ rà soát quyền ${created.review_id}.`);
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể chạy rà soát quyền truy cập."),
      );
    } finally {
      setReviewScanBusy(false);
    }
  };

  const handleDecideReview = async (
    reviewId: string,
    decision: "APPROVED" | "REVOKED",
  ) => {
    setDecidingReviewId(reviewId);
    setActionErr("");
    setActionMsg("");
    try {
      await decideAccessReview(reviewId, {
        decision,
        review_note:
          decision === "APPROVED"
            ? "Đã xác nhận danh sách quyền hợp lệ theo đơn vị."
            : "Yêu cầu thu hồi quyền vượt phạm vi.",
      });
      setActionMsg(
        decision === "APPROVED"
          ? "Đã phê duyệt hồ sơ rà soát quyền."
          : "Đã ghi nhận yêu cầu thu hồi quyền.",
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể chốt kết quả rà soát quyền."),
      );
    } finally {
      setDecidingReviewId(null);
    }
  };

  const handleSavePrivacyPolicy = async () => {
    setPolicyBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      await updatePrivacyPolicy({
        audit_retention_days: retentionDays,
        mask_ip_addresses: maskIp,
        mask_pii_in_exports: maskExports,
        export_max_rows_scoped: exportMaxRows,
        backup_retention_count: backupRetCount,
      });
      setActionMsg(
        "Đã lưu chính sách bảo lưu nhật ký, che giấu và giới hạn xuất dữ liệu.",
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể cập nhật chính sách riêng tư."),
      );
    } finally {
      setPolicyBusy(false);
    }
  };

  const handleCreateBackup = async () => {
    setBackupBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const created = await createBackupBundle({
        bundle_scope: backupScope,
        include_auth_partition:
          backupScope === "OPERATIONAL_NO_AUTH" ? false : includeAuthPartition,
      });
      setActionMsg(
        `Đã khởi tạo gói sao lưu đồng bộ ${created.bundle_code} và khóa mã kiểm tra toàn vẹn.`,
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể tạo gói sao lưu đồng bộ."),
      );
    } finally {
      setBackupBusy(false);
    }
  };

  const handleVerifyRestore = async (backupId: string) => {
    setRestoringBackupId(backupId);
    setActionErr("");
    setActionMsg("");
    try {
      const res = await verifyBackupIsolatedRestore(backupId);
      setActionMsg(
        res.restore_verification_status === "PASSED"
          ? `Kiểm thử khôi phục cô lập gói ${res.bundle_code} ĐẠT toàn bộ đối soát.`
          : `Kiểm thử khôi phục gói ${res.bundle_code} phát hiện sai lệch.`,
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(
          err,
          "Không thể chạy kiểm thử khôi phục trên môi trường tách biệt.",
        ),
      );
    } finally {
      setRestoringBackupId(null);
    }
  };

  const handleVerifyThreat = async (reviewId: string) => {
    setVerifyingThreatId(reviewId);
    setActionErr("");
    setActionMsg("");
    try {
      await verifyThreatReview(reviewId, {});
      setActionMsg("Đã xác nhận lại trạng thái kiểm soát rủi ro phân hệ.");
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể xác nhận kiểm soát rủi ro."),
      );
    } finally {
      setVerifyingThreatId(null);
    }
  };

  if (!canViewAudit) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-14 text-center">
          <Lock className="h-8 w-8 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-base font-semibold text-on-surface">
            Bạn chưa được cấp quyền truy cập Nhật ký &amp; Bảo mật
          </p>
          <p className="mt-1 max-w-md text-xs text-text-secondary">
            Chỉ quản trị viên và quản lý được phân công mới xem được nhật ký
            kiểm toán trong phạm vi đơn vị của mình.
          </p>
        </CardContent>
      </Card>
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-label="Đang tải nhật ký kiểm toán">
        <Skeleton className="h-28 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  if (errorMsg || !workspace) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
          <AlertTriangle
            className="h-8 w-8 text-danger-text"
            aria-hidden="true"
          />
          <p className="text-sm font-semibold text-on-surface">
            {errorMsg || "Không thể tải dữ liệu kiểm toán."}
          </p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const effectiveCanManageAudit = canManageAudit && workspace.can_manage_audit;
  const effectiveCanManageBackups =
    canManageBackups && workspace.can_manage_backups;

  const exportUrl = getAuditEventsExportCsvUrl({
    event_domain: domainFilter || undefined,
    severity: severityFilter || undefined,
  });

  return (
    <div className="min-w-0 space-y-5" data-testid="audit-security-workspace">
      {/* Unified 1-Line Tab & Integrity Bar */}
      <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-surface p-2 xl:flex-row xl:items-center xl:justify-between">
        <div
          role="tablist"
          aria-label="Phân mục nhật ký và bảo mật"
          className="flex items-center gap-1 overflow-x-auto"
        >
          {(
            [
              {
                key: "events" as const,
                label: "Nhật ký kiểm toán",
                icon: FileLock2,
              },
              ...(effectiveCanManageAudit
                ? [
                    {
                      key: "privacy_reviews" as const,
                      label: "Rà soát & Riêng tư",
                      icon: UserCheck,
                    },
                    {
                      key: "threats" as const,
                      label: "Ma trận rủi ro",
                      icon: ShieldAlert,
                    },
                  ]
                : []),
              ...(effectiveCanManageBackups
                ? [
                    {
                      key: "backups" as const,
                      label: "Sao lưu & Khôi phục",
                      icon: Archive,
                    },
                  ]
                : []),
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`audit-tab-${tab.key}`}
                onClick={() => setActiveTab(tab.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  active
                    ? "bg-primary text-on-primary shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-1 xl:shrink-0 xl:px-0">
          <Badge
            variant={workspace.chain_verified ? "success" : "danger"}
            className="whitespace-nowrap"
          >
            {workspace.chain_verified
              ? "Chuỗi toàn vẹn hợp lệ"
              : "Sai lệch chuỗi toàn vẹn"}
          </Badge>
          <Badge variant="neutral" className="whitespace-nowrap tabular-nums">
            {formatNumberVi(workspace.total_events_count)} bản ghi · Lưu{" "}
            {formatNumberVi(workspace.policy.audit_retention_days)} ngày
          </Badge>
          <Badge
            variant={
              workspace.applied_location_scope === "ALL_LOCATIONS"
                ? "default"
                : "teal"
            }
            className="whitespace-nowrap"
          >
            {workspace.applied_location_scope === "ALL_LOCATIONS"
              ? "Toàn hệ thống"
              : "Theo đơn vị"}
          </Badge>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Làm mới</span>
          </Button>
        </div>
      </div>

      {actionMsg ? (
        <div
          role="status"
          data-testid="audit-feedback-success"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs font-medium text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionMsg}</span>
        </div>
      ) : null}

      {actionErr ? (
        <div
          role="alert"
          data-testid="audit-feedback-error"
          className="flex items-center gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs font-medium text-danger-text"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionErr}</span>
        </div>
      ) : null}

      {/* TAB 1: APPEND-ONLY CENTRAL AUDIT STREAM */}
      {activeTab === "events" ? (
        <div className="min-w-0 space-y-4" data-testid="audit-events-panel">
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-base">
                    Bộ lọc nhật ký tập trung (đã che thông tin nhạy cảm)
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Các bản ghi được khóa cứng chỉ thêm mới; tự động che mật
                    khẩu, chuỗi kết nối, mã xác thực và thông tin liên hệ.
                  </CardDescription>
                </div>
                <div className="flex flex-wrap gap-2">
                  {effectiveCanManageAudit ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-auto max-w-full whitespace-normal py-1.5"
                      disabled={chainBusy}
                      data-testid="audit-verify-chain-btn"
                      onClick={() => void handleVerifyChain()}
                    >
                      <ShieldCheck
                        className="h-3.5 w-3.5 shrink-0"
                        aria-hidden="true"
                      />
                      <span>
                        {chainBusy
                          ? "Đang kiểm tra..."
                          : "Kiểm tra chuỗi toàn vẹn"}
                      </span>
                    </Button>
                  ) : null}
                  <a
                    href={exportUrl}
                    data-testid="audit-export-csv-link"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 py-1.5 text-xs font-medium text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <Download
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                    />
                    <span>Xuất tệp bảng tính (theo phạm vi)</span>
                  </a>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Phân hệ sự kiện
                  </span>
                  <div className="relative">
                    <select
                      value={domainFilter}
                      onChange={(e) => setDomainFilter(e.target.value)}
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs text-on-surface"
                    >
                      {AUDIT_DOMAIN_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">Mức độ</span>
                  <div className="relative">
                    <select
                      value={severityFilter}
                      onChange={(e) => setSeverityFilter(e.target.value)}
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs text-on-surface"
                    >
                      <option value="">Tất cả mức độ</option>
                      <option value="INFO">Thông tin</option>
                      <option value="WARNING">Cảnh báo</option>
                      <option value="HIGH">Cao</option>
                      <option value="CRITICAL">Nghiêm trọng</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Tìm theo tài khoản hoặc nội dung
                  </span>
                  <input
                    type="text"
                    value={searchQuery}
                    placeholder="Nhập từ khóa tìm kiếm..."
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  />
                </label>

                <div className="flex items-end">
                  <Button
                    type="button"
                    size="sm"
                    className="h-9 w-full"
                    disabled={eventsBusy}
                    data-testid="audit-filter-apply-btn"
                    onClick={() => void applyEventFilters()}
                  >
                    <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{eventsBusy ? "Đang lọc..." : "Lọc nhật ký"}</span>
                  </Button>
                </div>
              </div>

              {events.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral/50 px-4 py-8 text-center text-xs text-text-secondary">
                  Không có sự kiện kiểm toán nào khớp với bộ lọc và phạm vi đơn
                  vị của bạn.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table
                    className="w-full text-left text-xs tabular-nums"
                    data-testid="audit-events-table"
                  >
                    <thead>
                      <tr className="border-b border-border text-text-secondary">
                        <th className="py-2 pr-3">#</th>
                        <th className="px-2 py-2">Thời gian</th>
                        <th className="px-2 py-2">Phân hệ &amp; Thao tác</th>
                        <th className="px-2 py-2">Mức độ</th>
                        <th className="px-2 py-2">Tài khoản</th>
                        <th className="px-2 py-2">Đơn vị &amp; Mạng</th>
                        <th className="pl-2 py-2">Nội dung đã làm sạch</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {events.map((ev) => {
                        const sev = getAuditSeverityMetaVi(ev.severity);
                        const out = getAuditOutcomeMetaVi(ev.outcome);
                        return (
                          <tr key={ev.audit_id}>
                            <td className="py-2.5 pr-3 font-medium text-text-muted">
                              {ev.sequence_no}
                            </td>
                            <td className="px-2 py-2.5 whitespace-nowrap text-text-secondary">
                              {formatDateTimeVi(ev.created_at)}
                            </td>
                            <td className="px-2 py-2.5">
                              <p className="font-semibold text-on-surface">
                                {getAuditDomainLabelVi(ev.event_domain)}
                              </p>
                              <p
                                className="text-[11px] text-text-muted"
                                title={`Mã thao tác: ${ev.event_action}`}
                              >
                                {getAuditActionLabelVi(ev.event_action)}
                              </p>
                            </td>
                            <td className="px-2 py-2.5">
                              <div className="flex flex-wrap gap-1">
                                <Badge variant={sev.variant}>{sev.label}</Badge>
                                <Badge variant={out.variant}>{out.label}</Badge>
                              </div>
                            </td>
                            <td className="px-2 py-2.5">
                              <span className="font-medium text-on-surface">
                                {ev.actor_username_redacted || "Hệ thống"}
                              </span>
                              {ev.actor_role &&
                              ev.actor_role.toLowerCase() !==
                                (ev.actor_username_redacted || "").toLowerCase() ? (
                                <span className="block text-[11px] text-text-muted">
                                  {ev.actor_role === "admin"
                                    ? "Quản trị viên"
                                    : ev.actor_role === "manager"
                                      ? "Quản lý vận hành"
                                      : ev.actor_role === "analyst"
                                        ? "Chuyên viên phân tích"
                                        : ev.actor_role === "viewer"
                                          ? "Người xem báo cáo"
                                          : ev.actor_role}
                                </span>
                              ) : ev.actor_role === "admin" ? (
                                <span className="block text-[11px] text-text-muted">
                                  Quản trị viên
                                </span>
                              ) : null}
                            </td>
                            <td className="px-2 py-2.5 text-[11px] text-text-secondary">
                              <span>{ev.location_name || "Toàn hệ thống"}</span>
                              {ev.ip_masked ? (
                                <span className="block">{ev.ip_masked}</span>
                              ) : null}
                            </td>
                            <td className="pl-2 py-2.5 text-on-surface">
                              <p>{ev.summary_vi}</p>
                              {ev.redaction_applied ? (
                                <span className="text-[10px] text-secondary">
                                  Đã kiểm tra che dữ liệu nhạy cảm
                                </span>
                              ) : null}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 2: ACCESS REVIEWS & PRIVACY / RETENTION POLICIES */}
      {activeTab === "privacy_reviews" && effectiveCanManageAudit ? (
        <div
          className="grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-12"
          data-testid="audit-privacy-reviews-panel"
        >
          <div className="min-w-0 space-y-4 lg:col-span-5">
            <Card className="min-w-0 overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Chính sách che giấu, lưu giữ &amp; xuất dữ liệu
                </CardTitle>
                <CardDescription className="text-xs">
                  Kiểm soát thời hạn lưu giữ nhật ký tối thiểu, che địa chỉ
                  mạng, trần dòng xuất dữ liệu theo phạm vi và mã hóa phân vùng
                  xác thực khi sao lưu.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Thời hạn lưu giữ nhật ký (90–3.650 ngày)
                  </span>
                  <input
                    type="number"
                    min={90}
                    max={3650}
                    value={retentionDays}
                    data-testid="audit-policy-retention-input"
                    onChange={(e) =>
                      setRetentionDays(Number(e.target.value) || 365)
                    }
                    className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                  />
                </label>

                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Giới hạn số dòng mỗi lần xuất bảng tính (100–100.000)
                  </span>
                  <input
                    type="number"
                    min={100}
                    max={100000}
                    value={exportMaxRows}
                    onChange={(e) =>
                      setExportMaxRows(Number(e.target.value) || 10000)
                    }
                    className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                  />
                </label>

                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Số gói sao lưu giữ lại gần nhất (1–90)
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={90}
                    value={backupRetCount}
                    onChange={(e) =>
                      setBackupRetCount(Number(e.target.value) || 7)
                    }
                    className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                  />
                </label>

                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={maskIp}
                    onChange={(e) => setMaskIp(e.target.checked)}
                    className="accent-primary"
                  />
                  <span>Che phần cuối địa chỉ mạng khi lưu nhật ký</span>
                </label>

                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={maskExports}
                    onChange={(e) => setMaskExports(e.target.checked)}
                    className="accent-primary"
                  />
                  <span>Bắt buộc che thông tin cá nhân trong tệp xuất</span>
                </label>

                <Button
                  type="button"
                  className="h-auto w-full max-w-full whitespace-normal py-2 text-center"
                  disabled={policyBusy}
                  data-testid="audit-policy-save-btn"
                  onClick={() => void handleSavePrivacyPolicy()}
                >
                  <span>
                    {policyBusy
                      ? "Đang lưu chính sách..."
                      : "Lưu chính sách riêng tư & lưu giữ"}
                  </span>
                </Button>
              </CardContent>
            </Card>
          </div>

          <div className="min-w-0 space-y-4 lg:col-span-7">
            <Card className="min-w-0 overflow-hidden">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">
                      Rà soát quyền truy cập định kỳ
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Quét số lượng tài khoản hoạt động, tài khoản chưa đổi mật
                      khẩu, quyền toàn hệ thống và lưu vết phê duyệt.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <select
                      value={reviewScanType}
                      onChange={(e) =>
                        setReviewScanType(e.target.value as AccessReviewType)
                      }
                      className="h-9 appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs text-on-surface"
                    >
                      <option value="ROLE_PERMISSION_REVIEW">
                        Rà soát vai trò &amp; quyền hạn
                      </option>
                      <option value="LOCATION_SCOPE_AUDIT">
                        Kiểm tra phạm vi chi nhánh
                      </option>
                      <option value="PII_ACCESS_AUDIT">
                        Kiểm tra truy cập thông tin liên hệ
                      </option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    className="h-auto max-w-full whitespace-normal py-2"
                    disabled={reviewScanBusy}
                    data-testid="audit-run-access-review-btn"
                    onClick={() => void handleRunAccessReview()}
                  >
                    <UserCheck
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      {reviewScanBusy
                        ? "Đang quét..."
                        : "Chạy quét rà soát quyền"}
                    </span>
                  </Button>
                </div>

                {workspace.access_reviews.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border p-6 text-center text-text-secondary">
                    Chưa có hồ sơ rà soát quyền nào. Hãy chạy lượt quét đầu tiên.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {workspace.access_reviews.map((rev) => {
                      const st = getAccessReviewStatusMetaVi(rev.status);
                      return (
                        <div
                          key={rev.review_id}
                          data-testid={`audit-access-review-${rev.review_id}`}
                          className="rounded-xl border border-border bg-neutral/40 p-3.5 space-y-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="font-semibold text-on-surface">
                                {getAccessReviewTypeLabelVi(rev.review_type)}
                              </p>
                              <p
                                className="text-[11px] text-text-muted tabular-nums"
                                title={`Mã rà soát: ${rev.review_id}`}
                              >
                                Tạo lúc {formatDateTimeVi(rev.created_at)}
                              </p>
                            </div>
                            <Badge variant={st.variant}>{st.label}</Badge>
                          </div>
                          <p className="text-text-secondary">
                            {rev.findings_summary_vi}
                          </p>
                          {rev.status === "PENDING_REVIEW" ? (
                            <div className="flex flex-wrap gap-2 pt-1">
                              <Button
                                type="button"
                                size="sm"
                                disabled={decidingReviewId === rev.review_id}
                                data-testid={`audit-approve-review-${rev.review_id}`}
                                onClick={() =>
                                  void handleDecideReview(
                                    rev.review_id,
                                    "APPROVED",
                                  )
                                }
                              >
                                Phê duyệt đạt chuẩn
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={decidingReviewId === rev.review_id}
                                onClick={() =>
                                  void handleDecideReview(
                                    rev.review_id,
                                    "REVOKED",
                                  )
                                }
                              >
                                Yêu cầu thu hồi quyền
                              </Button>
                            </div>
                          ) : rev.review_note ? (
                            <p className="text-[11px] text-text-muted">
                              Ghi chú duyệt: {rev.review_note}
                            </p>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}

      {/* TAB 3: CONSISTENT BACKUPS & ISOLATED RESTORE VERIFICATION */}
      {activeTab === "backups" && effectiveCanManageBackups ? (
        <div
          className="min-w-0 space-y-6"
          data-testid="audit-backups-panel"
        >
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Khởi tạo gói sao lưu đồng bộ &amp; Kiểm thử khôi phục tách biệt
              </CardTitle>
              <CardDescription className="text-xs">
                Đóng gói đồng bộ dữ liệu vận hành, lớp tổng hợp và bộ dự báo
                kèm mã kiểm tra toàn vẹn; không bao giờ sao chép bí mật cấu
                hình hay phiên đăng nhập trực tiếp. Kiểm thử khôi phục chỉ chạy
                trên môi trường tạm cô lập và đối soát khớp số dòng trước khi
                dọn dẹp môi trường tạm.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <label className="space-y-1 md:col-span-2">
                  <span className="font-medium text-text-secondary">
                    Phạm vi đóng gói sao lưu
                  </span>
                  <div className="relative">
                    <select
                      value={backupScope}
                      data-testid="audit-backup-scope-select"
                      onChange={(e) =>
                        setBackupScope(e.target.value as BackupBundleScope)
                      }
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs text-on-surface"
                    >
                      <option value="FULL_SYSTEM_CONSISTENT">
                        {getBackupScopeLabelVi("FULL_SYSTEM_CONSISTENT")}
                      </option>
                      <option value="ANALYTICAL_GOLD_MODELS">
                        {getBackupScopeLabelVi("ANALYTICAL_GOLD_MODELS")}
                      </option>
                      <option value="OPERATIONAL_NO_AUTH">
                        {getBackupScopeLabelVi("OPERATIONAL_NO_AUTH")}
                      </option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <div className="flex items-end">
                  <Button
                    type="button"
                    className="h-auto w-full max-w-full whitespace-normal py-2 text-center"
                    disabled={backupBusy}
                    data-testid="audit-create-backup-btn"
                    onClick={() => void handleCreateBackup()}
                  >
                    <HardDriveDownload
                      className="h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      {backupBusy
                        ? "Đang đóng gói đồng bộ..."
                        : "Tạo gói sao lưu đồng bộ"}
                    </span>
                  </Button>
                </div>
              </div>

              {backupScope !== "OPERATIONAL_NO_AUTH" ? (
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={includeAuthPartition}
                    onChange={(e) => setIncludeAuthPartition(e.target.checked)}
                    className="accent-primary"
                  />
                  <span>
                    Tách và mã hóa phân vùng thông tin tài khoản (thu hồi mọi
                    phiên trước khi đóng gói)
                  </span>
                </label>
              ) : null}

              {workspace.backups.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral/50 px-4 py-8 text-center text-text-secondary">
                  Chưa có gói sao lưu nào trong phạm vi này. Hãy tạo gói đầu
                  tiên để kiểm thử khôi phục cô lập.
                </div>
              ) : (
                <div className="space-y-3">
                  {workspace.backups.map((bk) => {
                    const meta = getBackupStatusMetaVi(bk.status);
                    const isRestoring = restoringBackupId === bk.backup_id;
                    const tablesVerified =
                      typeof bk.restore_report?.tables_verified === "number"
                        ? bk.restore_report.tables_verified
                        : null;
                    const rowsRestored =
                      typeof bk.restore_report?.total_rows_restored === "number"
                        ? bk.restore_report.total_rows_restored
                        : null;
                    return (
                      <div
                        key={bk.backup_id}
                        data-testid={`audit-backup-card-${bk.backup_id}`}
                        className="rounded-xl border border-border bg-surface p-4 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="font-semibold text-on-surface">
                              {bk.bundle_code}
                            </p>
                            <p className="text-[11px] text-text-secondary">
                              {getBackupScopeLabelVi(bk.bundle_scope)} ·{" "}
                              {formatByteSizeVi(bk.artifact_bytes)} · Tạo lúc{" "}
                              {formatDateTimeVi(bk.created_at)}
                            </p>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={meta.variant}>{meta.label}</Badge>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-auto max-w-full whitespace-normal py-1.5"
                              disabled={isRestoring}
                              data-testid={`audit-restore-test-btn-${bk.backup_id}`}
                              onClick={() =>
                                void handleVerifyRestore(bk.backup_id)
                              }
                            >
                              <RotateCcw
                                className="h-3.5 w-3.5 shrink-0"
                                aria-hidden="true"
                              />
                              <span>
                                {isRestoring
                                  ? "Đang kiểm thử khôi phục..."
                                  : "Kiểm thử khôi phục cô lập"}
                              </span>
                            </Button>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 tabular-nums">
                          <div className="rounded-lg border border-border bg-neutral/50 p-2">
                            <span className="block text-[10px] text-text-muted">
                              Số bảng &amp; dòng sao lưu
                            </span>
                            <span className="font-semibold text-on-surface">
                              {formatNumberVi(bk.db_tables_count)} bảng ·{" "}
                              {formatNumberVi(bk.db_total_rows)} dòng
                            </span>
                          </div>
                          <div className="rounded-lg border border-border bg-neutral/50 p-2">
                            <span className="block text-[10px] text-text-muted">
                              Phân vùng xác thực
                            </span>
                            <span className="font-semibold text-on-surface">
                              {bk.auth_partition_included
                                ? "Đã tách & mã hóa riêng"
                                : "Không kèm trong gói"}
                            </span>
                          </div>
                          <div className="rounded-lg border border-border bg-neutral/50 p-2">
                            <span className="block text-[10px] text-text-muted">
                              Dữ liệu phân tích &amp; Dự báo
                            </span>
                            <span className="font-semibold text-on-surface">
                              {bk.gold_snapshot_id ? "Có bản tổng hợp" : "Chưa có"}{" "}
                              · {bk.active_model_run_id ? "Có bộ dự báo" : "Chưa có"}
                            </span>
                          </div>
                          <div className="rounded-lg border border-border bg-neutral/50 p-2">
                            <span className="block text-[10px] text-text-muted">
                              Kết quả khôi phục thử
                            </span>
                            <span className="font-semibold text-on-surface">
                              {bk.restore_verification_status === "PASSED" &&
                              tablesVerified !== null
                                ? `Đạt (${formatNumberVi(tablesVerified)} bảng / ${formatNumberVi(rowsRestored ?? 0)} dòng)`
                                : bk.restore_verification_status === "FAILED"
                                  ? "Thất bại"
                                  : "Chưa chạy thử"}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 4: PER-MODULE THREAT REVIEW MATRIX */}
      {activeTab === "threats" && effectiveCanManageAudit ? (
        <div
          className="min-w-0 grid grid-cols-1 gap-4 md:grid-cols-2"
          data-testid="audit-threats-panel"
        >
          {workspace.threat_reviews.map((tr) => {
            const ctrl = getThreatControlMetaVi(tr.control_status);
            return (
              <Card key={tr.review_id} className="min-w-0 overflow-hidden">
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <CardTitle className="text-sm">
                        {tr.module_label_vi}
                      </CardTitle>
                      <CardDescription
                        className="text-[11px]"
                        title={`Mã phân hệ: ${tr.module_code}`}
                      >
                        Mức ưu tiên: {getAuditSeverityMetaVi(tr.severity).label}
                      </CardDescription>
                    </div>
                    <Badge
                      variant={ctrl.variant}
                      className="max-w-full whitespace-normal text-left"
                    >
                      {ctrl.label}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <p className="leading-relaxed text-text-secondary">
                    {tr.mitigation_summary_vi}
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-text-muted">
                    <span>
                      Xác nhận gần nhất: {formatDateTimeVi(tr.last_verified_at)}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={verifyingThreatId === tr.review_id}
                      onClick={() => void handleVerifyThreat(tr.review_id)}
                    >
                      {verifyingThreatId === tr.review_id
                        ? "Đang xác nhận..."
                        : "Xác nhận lại kiểm soát"}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
