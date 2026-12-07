"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  Gauge,
  HardDrive,
  History,
  Layers,
  Lock,
  PackageCheck,
  Plug,
  RefreshCw,
  Rocket,
  Server,
  ShieldCheck,
} from "lucide-react";
import { JobsView } from "@/components/jobs/jobs-view";
import { LakehouseView } from "@/components/lakehouse/lakehouse-view";
import { SourcesView } from "@/components/sources/sources-view";
import {
  formatDurationCompactVi,
  getDeployEnvLabelVi,
  getDeployEventLabelVi,
  getDeployStatusMetaVi,
  getProbeStatusMetaVi,
  getReadinessMetaVi,
  getRouteGroupLabelVi,
  getVerificationKindLabelVi,
  getVerificationStatusMetaVi,
} from "@/components/ops/ops-helpers";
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
  fetchOpsOverview,
  flushOpsTelemetry,
  recordOpsDeploymentEvent,
  triggerOpsLoadBaseline,
  triggerOpsReleaseRepro,
  triggerOpsSecurityScan,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  OpsDeployEventType,
  OpsDeployStatus,
  OpsEnvName,
  OpsOverviewResponse,
} from "@/types/ops";

type OpsTabKey = "readiness" | "queues" | "verify" | "deployments";

export interface OpsViewProps {
  canViewOps: boolean;
  canManageOps: boolean;
}

const OPS_TABS: readonly {
  key: OpsTabKey;
  label: string;
  icon: typeof Activity;
}[] = [
  { key: "readiness", label: "Sức khỏe & Độ trễ", icon: Activity },
  { key: "queues", label: "Hàng đợi & Tài nguyên", icon: Server },
  { key: "verify", label: "Kiểm định & Tải mẫu", icon: Gauge },
  { key: "deployments", label: "Phát hành & Hoàn nguyên", icon: Rocket },
];

export function OpsView({ canViewOps, canManageOps }: OpsViewProps) {
  const [activeTab, setActiveTab] = useState<OpsTabKey>("readiness");
  const [overview, setOverview] = useState<OpsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(canViewOps);
  const [errorMsg, setErrorMsg] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [actionErr, setActionErr] = useState("");

  const [flushBusy, setFlushBusy] = useState(false);
  const [secScanBusy, setSecScanBusy] = useState(false);
  const [loadBusy, setLoadBusy] = useState(false);
  const [loadRounds, setLoadRounds] = useState(25);
  const [releaseBusy, setReleaseBusy] = useState(false);

  const [depEnv, setDepEnv] = useState<OpsEnvName>("staging");
  const [depVersion, setDepVersion] = useState("0.2.0");
  const [depEventType, setDepEventType] =
    useState<OpsDeployEventType>("STAGING_PREFLIGHT");
  const [depStatus, setDepStatus] = useState<OpsDeployStatus>("VERIFIED");
  const [depTargetRef, setDepTargetRef] = useState("staging_isolated");
  const [depNotes, setDepNotes] = useState("");
  const [depBusy, setDepBusy] = useState(false);

  const loadWorkspace = useCallback(async () => {
    if (!canViewOps) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await fetchOpsOverview();
      setOverview(res);
    } catch (err) {
      setErrorMsg(
        formatUserFacingError(
          err,
          "Không thể tải số liệu giám sát và phát hành.",
        ),
      );
    } finally {
      setLoading(false);
    }
  }, [canViewOps]);

  useEffect(() => {
    if (!canViewOps) {
      return;
    }
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [canViewOps, loadWorkspace]);

  const handleFlushTelemetry = async () => {
    setFlushBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const created = await flushOpsTelemetry();
      setActionMsg(
        `Đã lưu mốc đo lường (${formatNumberVi(created.request_count)} lượt gọi, P95 ${created.latency_p95_ms.toFixed(1)} ms).`,
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể lưu mốc đo lường hiệu năng."),
      );
    } finally {
      setFlushBusy(false);
    }
  };

  const handleSecurityScan = async () => {
    setSecScanBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const run = await triggerOpsSecurityScan();
      setActionMsg(
        run.status === "PASSED"
          ? "Quét an toàn & thư viện phụ thuộc đạt chuẩn (không phát hiện rò rỉ bí mật)."
          : "Phát hiện hạng mục cần xử lý trong lượt quét an toàn.",
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể chạy quét an toàn hệ thống."),
      );
    } finally {
      setSecScanBusy(false);
    }
  };

  const handleLoadBaseline = async () => {
    setLoadBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const run = await triggerOpsLoadBaseline(loadRounds);
      const p95 =
        typeof run.summary.latency_p95_ms === "number"
          ? run.summary.latency_p95_ms
          : 0;
      setActionMsg(
        `Đã hoàn tất đo tải (${formatNumberVi(loadRounds)} lượt, ngưỡng P95: ${p95.toFixed(1)} ms).`,
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể chạy kiểm thử tải cơ sở."),
      );
    } finally {
      setLoadBusy(false);
    }
  };

  const handleReleaseRepro = async () => {
    setReleaseBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const run = await triggerOpsReleaseRepro();
      setActionMsg(
        run.status === "PASSED"
          ? "Đóng gói sạch & giải nén tái lập phát hành đạt chuẩn (không chứa tệp cấu hình bí mật)."
          : "Kiểm thử đóng gói phát hành sạch phát hiện cảnh báo.",
      );
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể kiểm thử đóng gói phát hành."),
      );
    } finally {
      setReleaseBusy(false);
    }
  };

  const handleRecordDeploy = async () => {
    setDepBusy(true);
    setActionErr("");
    setActionMsg("");
    try {
      const created = await recordOpsDeploymentEvent({
        environment_name: depEnv,
        release_version: depVersion.trim() || "0.2.0",
        git_revision: "local-verified",
        event_type: depEventType,
        status: depStatus,
        target_ref: depTargetRef.trim() || null,
        notes_vi: depNotes.trim() || null,
      });
      setActionMsg(
        `Đã ghi nhận sự kiện ${getDeployEventLabelVi(created.event_type)} cho ${getDeployEnvLabelVi(created.environment_name)}.`,
      );
      setDepNotes("");
      await loadWorkspace();
    } catch (err) {
      setActionErr(
        formatUserFacingError(err, "Không thể ghi nhận sự kiện phát hành."),
      );
    } finally {
      setDepBusy(false);
    }
  };

  if (!canViewOps) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-14 text-center">
          <Lock className="h-8 w-8 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-base font-semibold text-on-surface">
            Bạn chưa được cấp quyền truy cập Giám sát &amp; Phát hành
          </p>
          <p className="mt-1 max-w-md text-xs text-text-secondary">
            Chỉ quản trị viên và quản lý được phân công mới xem được số liệu
            tình trạng vận hành, độ trễ xử lý và lịch sử phát hành hệ thống.
          </p>
        </CardContent>
      </Card>
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-label="Đang tải số liệu vận hành">
        <Skeleton className="h-28 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  if (errorMsg || !overview) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
          <AlertTriangle
            className="h-8 w-8 text-danger-text"
            aria-hidden="true"
          />
          <p className="text-sm font-semibold text-on-surface">
            {errorMsg || "Không thể tải số liệu giám sát vận hành."}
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

  const effectiveCanManageOps = canManageOps && overview.can_manage_ops;
  const readinessMeta = getReadinessMetaVi(overview.readiness.readiness_status);

  return (
    <div className="min-w-0 space-y-5" data-testid="ops-workspace">
      {/* Unified 1-Line Tab & Readiness Bar */}
      <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-surface p-2 xl:flex-row xl:items-center xl:justify-between">
        <div
          role="tablist"
          aria-label="Phân mục giám sát và phát hành"
          className="flex items-center gap-1 overflow-x-auto"
        >
          {OPS_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`ops-tab-${tab.key}`}
                onClick={() => setActiveTab(tab.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  active
                    ? "bg-primary text-on-primary shadow-xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-1 xl:shrink-0 xl:px-0">
          <Badge variant={readinessMeta.variant} className="whitespace-nowrap">
            {readinessMeta.label}
          </Badge>
          <Badge variant="neutral" className="whitespace-nowrap tabular-nums">
            {formatNumberVi(overview.telemetry.request_count)} lượt · Mức 95%{" "}
            {overview.telemetry.latency_p95_ms.toFixed(1)} ms
          </Badge>
          <Badge
            variant={
              overview.compat_contract.staging_isolation_verified
                ? "teal"
                : "warning"
            }
            className="whitespace-nowrap"
          >
            {overview.compat_contract.staging_isolation_verified
              ? "Thử nghiệm tách cổng"
              : "Chưa tách cổng thử nghiệm"}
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
          data-testid="ops-feedback-success"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs font-medium text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionMsg}</span>
        </div>
      ) : null}

      {actionErr ? (
        <div
          role="alert"
          data-testid="ops-feedback-error"
          className="flex items-center gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs font-medium text-danger-text"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionErr}</span>
        </div>
      ) : null}

      {/* TAB 1: DEPENDENCY READINESS & LATENCY TELEMETRY */}
      {activeTab === "readiness" ? (
        <div className="min-w-0 space-y-5" data-testid="ops-readiness-panel">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            {overview.readiness.checks.map((chk) => {
              const meta = getProbeStatusMetaVi(chk.status);
              return (
                <Card key={chk.component} className="min-w-0 overflow-hidden">
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <CardTitle className="min-w-0 text-sm leading-snug">
                        {chk.label_vi}
                      </CardTitle>
                      <Badge
                        variant={meta.variant}
                        className="shrink-0 whitespace-nowrap"
                      >
                        {meta.label}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-1 text-xs text-text-secondary">
                    <p>{chk.detail_vi}</p>
                    <p className="text-[11px] text-text-muted tabular-nums">
                      Độ trễ kiểm tra:{" "}
                      {chk.latency_ms !== null
                        ? `${chk.latency_ms.toFixed(1)} ms`
                        : "Không áp dụng"}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-3 pb-3">
              <div>
                <CardTitle className="text-base">
                  Độ trễ phản hồi &amp; tỷ lệ lỗi thực tế theo nhóm nghiệp vụ
                </CardTitle>
                <CardDescription className="text-xs">
                  Tổng hợp từ bộ đệm theo dõi gần nhất (tối đa{" "}
                  {formatNumberVi(overview.telemetry.buffer_capacity)} mẫu),
                  gắn mã truy vết từng lượt xử lý.
                </CardDescription>
              </div>
              {effectiveCanManageOps ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={flushBusy}
                  data-testid="ops-flush-telemetry-btn"
                  onClick={() => void handleFlushTelemetry()}
                >
                  <History className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {flushBusy ? "Đang chụp mốc..." : "Chụp mốc hiệu năng"}
                  </span>
                </Button>
              ) : null}
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 tabular-nums">
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <span className="block text-[11px] text-text-muted">
                    Độ trễ trung vị (50%)
                  </span>
                  <span className="text-lg font-bold text-on-surface">
                    {overview.telemetry.latency_p50_ms.toFixed(1).replace(".", ",")} ms
                  </span>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <span className="block text-[11px] text-text-muted">
                    Độ trễ mức 95%
                  </span>
                  <span className="text-lg font-bold text-on-surface">
                    {overview.telemetry.latency_p95_ms.toFixed(1).replace(".", ",")} ms
                  </span>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <span className="block text-[11px] text-text-muted">
                    Độ trễ mức 99%
                  </span>
                  <span className="text-lg font-bold text-on-surface">
                    {overview.telemetry.latency_p99_ms.toFixed(1).replace(".", ",")} ms
                  </span>
                </div>
                <div className="rounded-xl border border-border bg-neutral/50 p-3">
                  <span className="block text-[11px] text-text-muted">
                    Tỷ lệ lỗi máy chủ
                  </span>
                  <span
                    className={cn(
                      "text-lg font-bold",
                      overview.telemetry.server_5xx_count > 0
                        ? "text-danger-text"
                        : "text-success-text",
                    )}
                  >
                    {overview.telemetry.error_5xx_rate_pct.toFixed(2)}% (
                    {formatNumberVi(overview.telemetry.server_5xx_count)})
                  </span>
                </div>
              </div>

              {overview.telemetry.by_group.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral/50 px-4 py-6 text-center text-xs text-text-secondary">
                  Chưa có mẫu lưu lượng mới trong cửa sổ hiện tại.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table
                    className="w-full text-left text-xs tabular-nums"
                    data-testid="ops-telemetry-table"
                  >
                    <thead>
                      <tr className="border-b border-border text-text-secondary">
                        <th className="py-2 pr-3">Nhóm chức năng</th>
                        <th className="px-2 py-2">Tổng lượt</th>
                        <th className="px-2 py-2">Thành công</th>
                        <th className="px-2 py-2">Từ chối / Nhập lỗi</th>
                        <th className="px-2 py-2">Lỗi hệ thống</th>
                        <th className="px-2 py-2">Trung vị (ms)</th>
                        <th className="pl-2 py-2">Mức 95% (ms)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {overview.telemetry.by_group.map((grp) => (
                        <tr key={grp.route_group}>
                          <td className="py-2 pr-3 font-medium text-on-surface">
                            {getRouteGroupLabelVi(grp.route_group)}
                          </td>
                          <td className="px-2 py-2">
                            {formatNumberVi(grp.request_count)}
                          </td>
                          <td className="px-2 py-2 text-success-text">
                            {formatNumberVi(grp.success_2xx_count)}
                          </td>
                          <td className="px-2 py-2 text-warning-text">
                            {formatNumberVi(grp.client_4xx_count)}
                          </td>
                          <td className="px-2 py-2">
                            {formatNumberVi(grp.server_5xx_count)}
                          </td>
                          <td className="px-2 py-2">
                            {grp.latency_p50_ms.toFixed(1)}
                          </td>
                          <td className="pl-2 py-2 font-semibold">
                            {grp.latency_p95_ms.toFixed(1)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 2: QUEUES & HOST RESOURCES */}
      {activeTab === "queues" ? (
        <div
          className="grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-2"
          data-testid="ops-queues-panel"
        >
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">
                  Hàng đợi xử lý nền &amp; Tiến trình tự động
                </CardTitle>
                <Link
                  href="/ops?section=jobs"
                  className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                >
                  <span>Trung tâm tác vụ</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
              <CardDescription className="text-xs">
                Số liệu trực tiếp từ hàng đợi nhập liệu bán hàng và tác vụ định kỳ.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-xs tabular-nums">
              <div className="rounded-lg border border-border bg-neutral/50 p-3">
                <span className="block text-[11px] text-text-muted">
                  Tác vụ nền đang chờ / chạy
                </span>
                <span className="font-semibold text-on-surface">
                  {formatNumberVi(overview.queues.platform_queued)} chờ ·{" "}
                  {formatNumberVi(overview.queues.platform_running)} chạy
                </span>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3">
                <span className="block text-[11px] text-text-muted">
                  Lô nhập dữ liệu chờ xử lý
                </span>
                <span className="font-semibold text-on-surface">
                  {formatNumberVi(overview.queues.sales_imports_queued)} chờ ·{" "}
                  {formatNumberVi(overview.queues.sales_imports_failed)} lỗi
                </span>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3">
                <span className="block text-[11px] text-text-muted">
                  Tác vụ lỗi / Quá hạn giữ khóa
                </span>
                <span className="font-semibold text-on-surface">
                  {formatNumberVi(overview.queues.platform_failed)} lỗi ·{" "}
                  {formatNumberVi(overview.queues.platform_stale_leases)} quá hạn
                </span>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3">
                <span className="block text-[11px] text-text-muted">
                  Lịch định kỳ đang bật
                </span>
                <span className="font-semibold text-on-surface">
                  {formatNumberVi(overview.queues.enabled_schedules_count)} lịch
                </span>
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Tài nguyên tiến trình &amp; Hợp đồng vận hành
              </CardTitle>
              <CardDescription className="text-xs">
                Đo trực tiếp trên tiến trình máy chủ ứng dụng hiện hành.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs tabular-nums">
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border border-border bg-neutral/50 p-3">
                  <span className="inline-flex items-center gap-1 text-[11px] text-text-muted">
                    <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
                    Bộ nhớ sử dụng
                  </span>
                  <p className="font-semibold text-on-surface">
                    {overview.resources.process_rss_mb.toFixed(1)} MB (
                    {formatNumberVi(overview.resources.active_threads)} luồng)
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-neutral/50 p-3">
                  <span className="inline-flex items-center gap-1 text-[11px] text-text-muted">
                    <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                    Ổ đĩa còn trống
                  </span>
                  <p className="font-semibold text-on-surface">
                    {formatNumberVi(Math.round(overview.resources.disk_free_mb))}{" "}
                    MB ({(100 - overview.resources.disk_used_pct).toFixed(1)}%
                    trống)
                  </p>
                </div>
              </div>
              <div className="rounded-lg border border-border bg-neutral/50 p-3 space-y-1">
                <p className="font-semibold text-on-surface">
                  Thời gian hoạt động liên tục:{" "}
                  {formatDurationCompactVi(overview.resources.uptime_seconds)}
                </p>
                <p className="text-[11px] text-text-secondary">
                  Kiểm thử tự động từ xa:{" "}
                  {overview.compat_contract.remote_ci_status ===
                  "CONFIG_DEFINED_NOT_LOCALLY_REMOTE_PROVEN"
                    ? "Đã có quy trình cấu hình sẵn (chỉ công nhận kết quả khi chạy trực tiếp trên máy chủ tích hợp)."
                    : overview.compat_contract.remote_ci_status}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 3: SECURITY SCAN, LOAD BASELINE & RELEASE REPRO */}
      {activeTab === "verify" ? (
        <div className="min-w-0 space-y-6" data-testid="ops-verify-panel">
          <Card className="min-w-0 overflow-hidden">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Kiểm định An toàn, Đo tải cơ sở &amp; Tái lập Đóng gói sạch
              </CardTitle>
              <CardDescription className="text-xs">
                Mọi bài kiểm định chạy trực tiếp trên kho mã hiện tại với quy tắc
                chống lộ bí mật cấu hình và ghi nhận bằng chứng có dấu thời gian.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {effectiveCanManageOps ? (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <Button
                    type="button"
                    variant="outline"
                    className="h-auto w-full whitespace-normal py-2.5 text-center"
                    disabled={secScanBusy}
                    data-testid="ops-run-security-scan-btn"
                    onClick={() => void handleSecurityScan()}
                  >
                    <ShieldCheck
                      className="h-4 w-4 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                    <span>
                      {secScanBusy
                        ? "Đang quét an toàn..."
                        : "Chạy quét an toàn & thư viện"}
                    </span>
                  </Button>

                  <div className="flex flex-wrap items-center gap-2">
                    <label className="sr-only" htmlFor="ops-load-rounds-input">
                      Số lượt đo tải
                    </label>
                    <input
                      id="ops-load-rounds-input"
                      type="number"
                      min={10}
                      max={120}
                      value={loadRounds}
                      onChange={(e) =>
                        setLoadRounds(Number(e.target.value) || 25)
                      }
                      className="w-20 rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      className="h-auto flex-1 whitespace-normal py-2.5 text-center"
                      disabled={loadBusy}
                      data-testid="ops-run-load-baseline-btn"
                      onClick={() => void handleLoadBaseline()}
                    >
                      <Gauge
                        className="h-4 w-4 shrink-0 text-secondary"
                        aria-hidden="true"
                      />
                      <span>
                        {loadBusy
                          ? "Đang đo tải..."
                          : "Chạy đo tải & độ trễ cơ sở"}
                      </span>
                    </Button>
                  </div>

                  <Button
                    type="button"
                    className="h-auto w-full whitespace-normal py-2.5 text-center"
                    disabled={releaseBusy}
                    data-testid="ops-run-release-repro-btn"
                    onClick={() => void handleReleaseRepro()}
                  >
                    <PackageCheck
                      className="h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      {releaseBusy
                        ? "Đang kiểm thử đóng gói..."
                        : "Kiểm thử đóng gói phát hành sạch"}
                    </span>
                  </Button>
                </div>
              ) : (
                <div className="rounded-xl border border-border bg-neutral/50 px-4 py-3 text-xs text-text-secondary">
                  Chỉ Quản trị viên toàn hệ thống mới có quyền khởi chạy quét an
                  toàn, đo tải hoặc kiểm thử đóng gói phát hành.
                </div>
              )}

              {overview.recent_verifications.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral/50 px-4 py-8 text-center text-text-secondary">
                  Chưa có lượt kiểm định nào được lưu trong cơ sở dữ liệu.
                </div>
              ) : (
                <div className="space-y-2.5" data-testid="ops-verifications-list">
                  {overview.recent_verifications.map((vr) => {
                    const meta = getVerificationStatusMetaVi(vr.status);
                    return (
                      <div
                        key={vr.run_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3.5 py-2.5"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold text-on-surface">
                              {getVerificationKindLabelVi(vr.run_kind)}
                            </span>
                            <Badge variant={meta.variant}>{meta.label}</Badge>
                          </div>
                          <p className="text-[11px] text-text-secondary tabular-nums">
                            {vr.run_kind === "LOAD_BASELINE"
                              ? `${formatNumberVi(Number(vr.summary.rounds ?? 0))} lượt · P50 ${Number(vr.summary.latency_p50_ms ?? 0).toFixed(1)} ms · P95 ${Number(vr.summary.latency_p95_ms ?? 0).toFixed(1)} ms · Lỗi hệ thống: ${formatNumberVi(Number(vr.summary.server_5xx_count ?? 0))}`
                              : vr.run_kind === "SECURITY_SCAN"
                                ? `Quét ${formatNumberVi(Number(vr.summary.files_scanned ?? 0))} tệp · Phát hiện rò rỉ: ${formatNumberVi(Number(vr.summary.secret_findings_count ?? 0))}`
                                : `Đóng gói sạch ${formatNumberVi(Number(vr.summary.files_packaged ?? 0))} tệp · Rò rỉ môi trường: ${formatNumberVi(Array.isArray(vr.summary.env_leak_files) ? vr.summary.env_leak_files.length : 0)}`}
                          </p>
                        </div>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(vr.created_at)} · {vr.duration_ms} ms
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 4: DEPLOYMENTS & ROLLBACK LEDGER */}
      {activeTab === "deployments" ? (
        <div
          className="grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-12"
          data-testid="ops-deployments-panel"
        >
          <div className="min-w-0 space-y-4 lg:col-span-5">
            <Card className="min-w-0 overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Ghi nhận sự kiện Phát hành &amp; Hoàn nguyên
                </CardTitle>
                <CardDescription className="text-xs">
                  Chỉ ghi nhận sự kiện đã kiểm chứng thực tế trên máy cục bộ hoặc
                  môi trường thử nghiệm tách cổng; không tự đẩy mã nguồn ra ngoài.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Môi trường mục tiêu
                  </span>
                  <div className="relative">
                    <select
                      value={depEnv}
                      onChange={(e) => setDepEnv(e.target.value as OpsEnvName)}
                      disabled={!effectiveCanManageOps}
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs"
                    >
                      <option value="staging">Thử nghiệm tách biệt</option>
                      <option value="local_release">Bản đóng gói phát hành</option>
                      <option value="development">Phát triển cục bộ</option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Loại sự kiện
                  </span>
                  <div className="relative">
                    <select
                      value={depEventType}
                      onChange={(e) =>
                        setDepEventType(e.target.value as OpsDeployEventType)
                      }
                      disabled={!effectiveCanManageOps}
                      data-testid="ops-deploy-event-select"
                      className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs"
                    >
                      <option value="STAGING_PREFLIGHT">
                        Kiểm tra tiền phát hành
                      </option>
                      <option value="RELEASE_PACKAGED">Đóng gói phát hành</option>
                      <option value="READINESS_VERIFIED">
                        Xác minh sẵn sàng
                      </option>
                      <option value="ROLLBACK_EXECUTED">
                        Hoàn nguyên phiên bản
                      </option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </label>

                <div className="grid grid-cols-2 gap-2">
                  <label className="block space-y-1">
                    <span className="font-medium text-text-secondary">
                      Phiên bản phát hành
                    </span>
                    <input
                      type="text"
                      value={depVersion}
                      onChange={(e) => setDepVersion(e.target.value)}
                      disabled={!effectiveCanManageOps}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                    />
                  </label>
                  <label className="block space-y-1">
                    <span className="font-medium text-text-secondary">
                      Kết quả sự kiện
                    </span>
                    <div className="relative">
                      <select
                        value={depStatus}
                        onChange={(e) =>
                          setDepStatus(e.target.value as OpsDeployStatus)
                        }
                        disabled={!effectiveCanManageOps}
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-8 text-xs"
                      >
                        <option value="VERIFIED">Đã xác minh</option>
                        <option value="RECORDED">Đã ghi nhận</option>
                        <option value="ROLLED_BACK">Đã hoàn nguyên</option>
                        <option value="FAILED">Thất bại</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </label>
                </div>

                <label className="block space-y-1">
                  <span className="font-medium text-text-secondary">
                    Tham chiếu đích / Ghi chú vận hành
                  </span>
                  <input
                    type="text"
                    value={depTargetRef}
                    onChange={(e) => setDepTargetRef(e.target.value)}
                    disabled={!effectiveCanManageOps}
                    placeholder="Ví dụ: môi trường thử nghiệm tách cổng"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  />
                  <input
                    type="text"
                    value={depNotes}
                    onChange={(e) => setDepNotes(e.target.value)}
                    disabled={!effectiveCanManageOps}
                    data-testid="ops-deploy-notes-input"
                    placeholder="Mô tả bước kiểm thử hoặc lý do hoàn nguyên..."
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  />
                </label>

                {effectiveCanManageOps ? (
                  <Button
                    type="button"
                    className="w-full"
                    disabled={depBusy}
                    data-testid="ops-record-deploy-btn"
                    onClick={() => void handleRecordDeploy()}
                  >
                    <Rocket className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>
                      {depBusy
                        ? "Đang ghi nhận..."
                        : "Ghi nhận sự kiện phát hành"}
                    </span>
                  </Button>
                ) : null}
              </CardContent>
            </Card>
          </div>

          <div className="min-w-0 space-y-4 lg:col-span-7">
            <Card className="min-w-0 overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Sổ nhật ký Phát hành &amp; Hoàn nguyên
                </CardTitle>
                <CardDescription className="text-xs">
                  Luôn sao lưu và kiểm thử khôi phục tách biệt trước khi nâng
                  cấp cấu trúc dữ liệu mới.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {overview.recent_deployments.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-neutral/50 px-4 py-8 text-center text-text-secondary">
                    Chưa có sự kiện phát hành hoặc hoàn nguyên nào được ghi nhận.
                  </div>
                ) : (
                  <div className="space-y-2.5" data-testid="ops-deployments-list">
                    {overview.recent_deployments.map((ev) => {
                      const st = getDeployStatusMetaVi(ev.status);
                      return (
                        <div
                          key={ev.event_id}
                          className="rounded-xl border border-border bg-surface p-3.5 space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-on-surface">
                                {getDeployEventLabelVi(ev.event_type)} · v
                                {ev.release_version}
                              </span>
                              <Badge variant={st.variant}>{st.label}</Badge>
                              <Badge variant="neutral">
                                {getDeployEnvLabelVi(ev.environment_name)}
                              </Badge>
                            </div>
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(ev.created_at)}
                            </span>
                          </div>
                          {ev.notes_vi ? (
                            <p className="text-text-secondary">{ev.notes_vi}</p>
                          ) : null}
                          <p
                            className="text-[11px] text-text-muted"
                            title={ev.target_ref ? `Tham chiếu: ${ev.target_ref}` : undefined}
                          >
                            Thực hiện bởi: {ev.actor_username}
                            {ev.target_ref
                              ? ` · Đích: ${ev.target_ref === "staging_isolated" ? "Môi trường thử nghiệm tách cổng" : ev.target_ref}`
                              : ""}
                          </p>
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
    </div>
  );
}

export type OpsHubSectionKey = "ops" | "jobs" | "sources" | "lakehouse";

export interface OpsHubViewProps {
  canViewOps: boolean;
  canManageOps: boolean;
  canViewJobs: boolean;
  canManageJobs: boolean;
  canViewSources: boolean;
  canManageSources: boolean;
  canViewLakehouse: boolean;
  canManageLakehouse: boolean;
  canViewOrg: boolean;
  canViewAnalytics: boolean;
}

export function OpsHubView({
  canViewOps,
  canManageOps,
  canViewJobs,
  canManageJobs,
  canViewSources,
  canManageSources,
  canViewLakehouse,
  canManageLakehouse,
  canViewOrg,
  canViewAnalytics,
}: OpsHubViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();

  const permittedSections: {
    key: OpsHubSectionKey;
    label: string;
    icon: typeof Activity;
  }[] = [];
  if (canViewOps) {
    permittedSections.push({
      key: "ops",
      label: "Giám sát dịch vụ",
      icon: Activity,
    });
  }
  if (canViewJobs) {
    permittedSections.push({
      key: "jobs",
      label: "Tiến trình nền",
      icon: Clock,
    });
  }
  if (canViewSources) {
    permittedSections.push({
      key: "sources",
      label: "Kết nối nguồn",
      icon: Plug,
    });
  }
  if (canViewLakehouse) {
    permittedSections.push({
      key: "lakehouse",
      label: "Kho dữ liệu & Từ điển",
      icon: Layers,
    });
  }

  if (permittedSections.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-center">
          <Lock className="h-8 w-8 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-base font-semibold text-on-surface">
            Bạn chưa được cấp quyền truy cập Hệ thống &amp; Dữ liệu nền
          </p>
          <p className="mt-1 max-w-md text-xs text-text-secondary">
            Chỉ quản trị viên hoặc thành viên được phân quyền vận hành dữ liệu mới có thể mở phân khu này.
          </p>
        </CardContent>
      </Card>
    );
  }

  const rawSection = searchParams.get("section");
  const activeSection: OpsHubSectionKey = permittedSections.some(
    (item) => item.key === rawSection,
  )
    ? (rawSection as OpsHubSectionKey)
    : permittedSections[0].key;

  const handleSelectSection = (nextSection: OpsHubSectionKey) => {
    const target =
      nextSection === permittedSections[0].key
        ? "/ops"
        : `/ops?section=${nextSection}`;
    router.replace(target, { scroll: false });
  };

  return (
    <div className="min-w-0 space-y-5" data-testid="ops-hub-workspace">
      {permittedSections.length > 1 ? (
        <nav
          aria-label="Phân khu Hệ thống và Dữ liệu nền"
          data-testid="ops-hub-sections"
          className="flex items-center gap-1.5 overflow-x-auto rounded-xl border border-border bg-surface p-2"
        >
          {permittedSections.map((section) => {
            const Icon = section.icon;
            const active = activeSection === section.key;
            return (
              <button
                key={section.key}
                type="button"
                data-testid={`ops-hub-section-${section.key}`}
                onClick={() => handleSelectSection(section.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  active
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{section.label}</span>
              </button>
            );
          })}
        </nav>
      ) : null}

      {activeSection === "ops" && canViewOps ? (
        <OpsView canViewOps={canViewOps} canManageOps={canManageOps} />
      ) : null}

      {activeSection === "jobs" && canViewJobs ? (
        <JobsView
          canManageJobs={canManageJobs}
          canViewSources={canViewSources}
          canViewOrg={canViewOrg}
        />
      ) : null}

      {activeSection === "sources" && canViewSources ? (
        <SourcesView
          canManageSources={canManageSources}
          canViewOrg={canViewOrg}
        />
      ) : null}

      {activeSection === "lakehouse" && canViewLakehouse ? (
        <LakehouseView
          embedded
          canViewLakehouse={canViewLakehouse}
          canManageLakehouse={canManageLakehouse}
          canViewAnalytics={canViewAnalytics}
        />
      ) : null}
    </div>
  );
}
