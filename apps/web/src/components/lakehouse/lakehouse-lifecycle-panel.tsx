"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  GitBranch,
  HardDrive,
  Layers,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sliders,
} from "lucide-react";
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
  decideLakehouseSchemaEvolution,
  fetchLakehouseLifecycleWorkspace,
  proposeLakehouseSchemaEvolution,
  publishLakehouseSourceSemantics,
  rollbackLakehouseMigration,
  triggerLakehouseCompaction,
  triggerLakehouseMigration,
  updateLakehouseStorageTarget,
} from "@/lib/api/client";
import {
  formatCurrencyVnd,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  CancellationPolicyCode,
  CompressionCodec,
  CurrencyPolicyCode,
  DedupStrategyCode,
  LakehouseLifecycleWorkspaceResponse,
  LateArrivalModeCode,
  PartitionGranularity,
  SchemaCompatMode,
  StorageTargetCode,
} from "@/types/lakehouse";
import {
  CANCELLATION_POLICY_LABELS_VI,
  CURRENCY_POLICY_LABELS_VI,
  DEDUP_STRATEGY_LABELS_VI,
  formatMissingPrerequisiteVi,
  formatStorageBytesVi,
  getMigrationStatusMetaVi,
  getProvisioningStatusMetaVi,
  getRestoreStatusMetaVi,
  getSchemaCompatResultMetaVi,
  getSchemaEvolutionStatusMetaVi,
  LATE_ARRIVAL_MODE_LABELS_VI,
  mapToolDisplayNameVi,
  MIGRATION_OP_LABELS_VI,
  SCHEMA_COMPAT_MODE_LABELS_VI,
} from "@/components/lakehouse/lakehouse-lifecycle-helpers";

interface LakehouseLifecyclePanelProps {
  canManageLakehouse: boolean;
  onLifecycleMutated?: () => void;
}

export function LakehouseLifecyclePanel({
  canManageLakehouse,
  onLifecycleMutated,
}: LakehouseLifecyclePanelProps) {
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [workspace, setWorkspace] =
    useState<LakehouseLifecycleWorkspaceResponse | null>(null);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "warning" | "danger";
    message: string;
  } | null>(null);

  // Isolated target preflight form state
  const [catalogUri, setCatalogUri] = useState("http://127.0.0.1:18181");
  const [warehouseUri, setWarehouseUri] = useState(
    "s3://retail-lakehouse-isolated/warehouse",
  );
  const [targetReason, setTargetReason] = useState(
    "Kiểm tra tiền điều kiện nâng cấp kho phân tán tách biệt",
  );
  const [isSavingTarget, setIsSavingTarget] = useState(false);

  // Compaction form state
  const [granularity, setGranularity] =
    useState<PartitionGranularity>("YEAR_MONTH");
  const [codec, setCodec] = useState<CompressionCodec>("ZSTD");
  const [compactionReason, setCompactionReason] = useState(
    "Nén gộp phân vùng định kỳ không ảnh hưởng dữ liệu gốc",
  );
  const [isRunningCompaction, setIsRunningCompaction] = useState(false);

  // Multi-source semantics form state
  const [dedupStrategy, setDedupStrategy] = useState<DedupStrategyCode>(
    "STRICT_REJECT_DUPLICATE",
  );
  const [cancelPolicy, setCancelPolicy] =
    useState<CancellationPolicyCode>("EXCLUDE_CANCELLED");
  const [currencyPolicy, setCurrencyPolicy] = useState<CurrencyPolicyCode>(
    "SINGLE_CURRENCY_VND",
  );
  const [lateArrivalMode, setLateArrivalMode] =
    useState<LateArrivalModeCode>("WATERMARK_QUARANTINE");
  const [semanticsSummary, setSemanticsSummary] = useState("");
  const [isSavingSemantics, setIsSavingSemantics] = useState(false);

  // Schema evolution form state
  const [schemaDatasetId, setSchemaDatasetId] = useState("daily_revenue");
  const [schemaCompatMode, setSchemaCompatMode] = useState<SchemaCompatMode>(
    "BACKWARD_COMPATIBLE",
  );
  const [newColName, setNewColName] = useState("discount_total");
  const [newColType, setNewColType] = useState("BIGINT");
  const [newColNullable, setNewColNullable] = useState(true);
  const [schemaSummary, setSchemaSummary] = useState(
    "Bổ sung trường tổng chiết khấu tùy chọn tương thích ngược",
  );
  const [isProposingSchema, setIsProposingSchema] = useState(false);
  const [decidingId, setDecidingId] = useState<string>("");

  // Migration / Backfill / Rollback state
  const [migOpType, setMigOpType] = useState<
    | "DUAL_WRITE_SHADOW_VERIFY"
    | "BACKFILL_REBUILD_STAGING"
    | "ICEBERG_TARGET_PREFLIGHT"
  >("DUAL_WRITE_SHADOW_VERIFY");
  const [migTargetCode, setMigTargetCode] = useState<StorageTargetCode>(
    "LOCAL_DUCKDB_PARQUET",
  );
  const [bfStart, setBfStart] = useState("");
  const [bfEnd, setBfEnd] = useState("");
  const [migReason, setMigReason] = useState(
    "Đối chiếu toàn vẹn song song giữa phiên chụp và phân vùng cục bộ",
  );
  const [isRunningMigration, setIsRunningMigration] = useState(false);
  const [rollingBackId, setRollingBackId] = useState("");

  const loadWorkspace = useCallback(async (opts?: { silent?: boolean }) => {
    if (opts?.silent) {
      setIsRefreshing(true);
    } else {
      setStatus("loading");
    }
    setErrorMessage("");
    try {
      const res = await fetchLakehouseLifecycleWorkspace();
      setWorkspace(res);
      setDedupStrategy(res.active_semantics.dedup_strategy);
      setCancelPolicy(res.active_semantics.cancellation_policy);
      setCurrencyPolicy(res.active_semantics.currency_policy);
      setLateArrivalMode(res.active_semantics.late_arrival_mode);
      const isoTarget = res.storage_targets.find(
        (t) => t.target_code === "ISOLATED_ICEBERG_REST_S3",
      );
      if (isoTarget?.catalog_uri) {
        setCatalogUri(isoTarget.catalog_uri);
      }
      if (isoTarget?.warehouse_uri) {
        setWarehouseUri(isoTarget.warehouse_uri);
      }
      setStatus("ready");
    } catch (error) {
      setErrorMessage(
        formatUserFacingError(
          error,
          "Không thể tải không gian quản trị vòng đời kho dữ liệu lúc này.",
        ),
      );
      setStatus("error");
    } finally {
      setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => {
      window.clearTimeout(timer);
    };
  }, [loadWorkspace]);

  const handleSaveIsolatedTarget = async (activate: boolean) => {
    setIsSavingTarget(true);
    setFeedback(null);
    try {
      const updated = await updateLakehouseStorageTarget({
        target_code: "ISOLATED_ICEBERG_REST_S3",
        catalog_uri: catalogUri.trim() || null,
        warehouse_uri: warehouseUri.trim() || null,
        activate,
        run_preflight: true,
        reason: targetReason.trim() || "Kiểm tra tiền điều kiện nâng cấp",
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: updated.provisioning_status === "READY_ISOLATED" ? "success" : "warning",
        message:
          updated.missing_prerequisites.length > 0
            ? `Đã lưu hồ sơ đích tách biệt và rà soát tiền điều kiện (${updated.missing_prerequisites.length} điều kiện chưa đáp ứng); hệ thống tiếp tục chạy an toàn ở chế độ cục bộ.`
            : "Đã cập nhật hồ sơ đích lưu trữ tách biệt.",
      });
    } catch (error) {
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: "warning",
        message: formatUserFacingError(
          error,
          "Hạ tầng nâng cấp tách biệt chưa được cấp phát; hệ thống giữ nguyên chế độ cục bộ.",
        ),
      });
    } finally {
      setIsSavingTarget(false);
    }
  };

  const handleTriggerCompaction = async (dryRun: boolean) => {
    setIsRunningCompaction(true);
    setFeedback(null);
    try {
      const res = await triggerLakehouseCompaction({
        partition_granularity: granularity,
        compression_codec: codec,
        dry_run: dryRun,
        reason: compactionReason.trim() || "Thực thi nén gộp phân vùng",
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: "success",
        message: dryRun
          ? `Hoàn tất kiểm tra thử nén gộp: dự kiến chia ${formatNumberVi(res.partitions_written)} phân vùng (${formatNumberVi(res.rows_verified)} dòng); toàn bộ dữ liệu gốc được giữ nguyên.`
          : `Đã nén gộp thành công ${formatNumberVi(res.partitions_written)} phân vùng (${formatNumberVi(res.rows_verified)} dòng, khớp ${formatCurrencyVnd(res.revenue_verified)}); không chỉnh sửa dữ liệu gốc hay phiên đang hoạt động.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể thực thi nén gộp phân vùng lúc này.",
        ),
      });
    } finally {
      setIsRunningCompaction(false);
    }
  };

  const handlePublishSemantics = async () => {
    if (semanticsSummary.trim().length < 4) {
      setFeedback({
        tone: "danger",
        message: "Vui lòng nhập mô tả thay đổi ngữ nghĩa tối thiểu 4 ký tự.",
      });
      return;
    }
    setIsSavingSemantics(true);
    setFeedback(null);
    try {
      const res = await publishLakehouseSourceSemantics({
        dedup_strategy: dedupStrategy,
        cancellation_policy: cancelPolicy,
        currency_policy: currencyPolicy,
        late_arrival_mode: lateArrivalMode,
        change_summary: semanticsSummary.trim(),
      });
      setSemanticsSummary("");
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: "success",
        message: `Đã ban hành hợp đồng ngữ nghĩa đa nguồn phiên bản v${res.semantics_version} gắn bộ chỉ số v${res.metric_registry_version}.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể ban hành phiên bản ngữ nghĩa mới.",
        ),
      });
    } finally {
      setIsSavingSemantics(false);
    }
  };

  const handleProposeSchemaEvolution = async () => {
    const cleanCol = newColName.trim().toLowerCase();
    if (!/^[a-z][a-z0-9_]{0,63}$/.test(cleanCol)) {
      setFeedback({
        tone: "danger",
        message: "Tên trường mới phải bắt đầu bằng chữ cái thường và chỉ gồm a–z, 0–9, gạch dưới.",
      });
      return;
    }
    setIsProposingSchema(true);
    setFeedback(null);
    try {
      const baseColumns =
        schemaDatasetId === "daily_revenue"
          ? [
              { column_name: "date", storage_type: "DATE", nullable: false },
              { column_name: "revenue", storage_type: "BIGINT", nullable: false },
              { column_name: "order_count", storage_type: "BIGINT", nullable: false },
              { column_name: "quantity_sold", storage_type: "BIGINT", nullable: false },
              { column_name: "data_classification", storage_type: "VARCHAR", nullable: false },
              { column_name: "silver_run_id", storage_type: "VARCHAR", nullable: false },
              { column_name: "bronze_batch_id", storage_type: "VARCHAR", nullable: false },
            ]
          : [
              { column_name: "period_start", storage_type: "DATE", nullable: false },
              { column_name: "period_end", storage_type: "DATE", nullable: false },
              { column_name: "total_revenue", storage_type: "BIGINT", nullable: false },
              { column_name: "total_orders", storage_type: "BIGINT", nullable: false },
              { column_name: "total_quantity_sold", storage_type: "BIGINT", nullable: false },
              { column_name: "total_valid_records", storage_type: "BIGINT", nullable: false },
              { column_name: "currency", storage_type: "VARCHAR", nullable: false },
              { column_name: "data_classification", storage_type: "VARCHAR", nullable: false },
              { column_name: "silver_run_id", storage_type: "VARCHAR", nullable: false },
              { column_name: "bronze_batch_id", storage_type: "VARCHAR", nullable: false },
              { column_name: "published_at", storage_type: "VARCHAR", nullable: false },
            ];
      const existingNames = new Set(baseColumns.map((c) => c.column_name));
      const proposedColumns = existingNames.has(cleanCol)
        ? baseColumns
        : [
            ...baseColumns,
            {
              column_name: cleanCol,
              storage_type: newColType,
              nullable: newColNullable,
            },
          ];
      const res = await proposeLakehouseSchemaEvolution({
        dataset_id: schemaDatasetId,
        compatibility_mode: schemaCompatMode,
        proposed_columns: proposedColumns,
        change_summary:
          schemaSummary.trim() || `Đề xuất mở rộng trường ${cleanCol}`,
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: res.compatibility_result === "BREAKING_INCOMPATIBLE" ? "warning" : "success",
        message: `Đã ghi nhận đề xuất tiến hóa cấu trúc v${res.evolution_version} cho ${res.dataset_id}: ${getSchemaCompatResultMetaVi(res.compatibility_result).label}.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể tạo đề xuất tiến hóa cấu trúc lúc này.",
        ),
      });
    } finally {
      setIsProposingSchema(false);
    }
  };

  const handleDecideSchema = async (
    evolutionId: string,
    decision: "APPROVE" | "REJECT",
  ) => {
    setDecidingId(evolutionId);
    setFeedback(null);
    try {
      const res = await decideLakehouseSchemaEvolution(evolutionId, {
        decision,
        review_note:
          decision === "APPROVE"
            ? "Đã rà soát tương thích và phê duyệt hiệu lực"
            : "Từ chối đề xuất tiến hóa cấu trúc",
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: decision === "APPROVE" ? "success" : "warning",
        message: `Đã ${decision === "APPROVE" ? "phê duyệt" : "từ chối"} phiên bản cấu trúc v${res.evolution_version} (${res.dataset_id}).`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể cập nhật trạng thái phê duyệt cấu trúc.",
        ),
      });
    } finally {
      setDecidingId("");
    }
  };

  const handleTriggerMigration = async (dryRun: boolean) => {
    setIsRunningMigration(true);
    setFeedback(null);
    try {
      const res = await triggerLakehouseMigration({
        target_code:
          migOpType === "ICEBERG_TARGET_PREFLIGHT"
            ? "ISOLATED_ICEBERG_REST_S3"
            : migTargetCode,
        operation_type: migOpType,
        dry_run: dryRun,
        backfill_start_date:
          migOpType === "BACKFILL_REBUILD_STAGING" && bfStart ? bfStart : null,
        backfill_end_date:
          migOpType === "BACKFILL_REBUILD_STAGING" && bfEnd ? bfEnd : null,
        reason: migReason.trim() || "Thực thi kiểm chứng vòng đời chuyển đổi",
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone:
          res.status === "SUCCEEDED"
            ? "success"
            : res.status === "BLOCKED_INFRA_NOT_PROVISIONED"
              ? "warning"
              : "danger",
        message:
          res.summary_notes ||
          `Hoàn tất thao tác ${MIGRATION_OP_LABELS_VI[res.operation_type]} với trạng thái ${getMigrationStatusMetaVi(res.status).label}.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể thực thi phiên chuyển đổi hoặc tái dựng lịch sử.",
        ),
      });
    } finally {
      setIsRunningMigration(false);
    }
  };

  const handleRollbackMigration = async (migrationId: string) => {
    setRollingBackId(migrationId);
    setFeedback(null);
    try {
      await rollbackLakehouseMigration(migrationId, {
        reason: "Hoàn nguyên an toàn về chế độ phân tích cục bộ tiêu chuẩn",
      });
      await loadWorkspace({ silent: true });
      onLifecycleMutated?.();
      setFeedback({
        tone: "success",
        message:
          "Đã hoàn nguyên an toàn về chế độ phân tích cục bộ; dữ liệu gốc và phiên chụp hoạt động đã được xác minh nguyên vẹn.",
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể hoàn nguyên phiên chuyển đổi này.",
        ),
      });
    } finally {
      setRollingBackId("");
    }
  };

  if (status === "loading") {
    return (
      <div className="space-y-4" aria-label="Đang tải quản trị vòng đời kho dữ liệu">
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  if (status === "error" || !workspace) {
    return (
      <Card className="border-danger-border bg-danger-bg/60" role="alert">
        <CardContent className="flex flex-col gap-3 p-5 text-xs text-danger-text sm:flex-row sm:items-center sm:justify-between">
          <p className="font-medium">{errorMessage}</p>
          <Button variant="outline" size="sm" onClick={() => void loadWorkspace()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const rt = workspace.runtime_compatibility;
  const part = workspace.partition_health;
  const restoreMeta = getRestoreStatusMetaVi(
    workspace.restore_evidence.latest_restore_status,
  );
  const isolatedTarget = workspace.storage_targets.find(
    (t) => t.target_code === "ISOLATED_ICEBERG_REST_S3",
  );

  return (
    <section
      className="space-y-6"
      aria-label="Quản trị vòng đời, phân vùng và lộ trình nâng cấp kho dữ liệu"
      data-testid="lakehouse-lifecycle-panel"
    >
      {feedback ? (
        <Card
          role="status"
          data-testid="lakehouse-lifecycle-feedback"
          className={cn(
            feedback.tone === "success" && "border-success-border bg-success-bg/70",
            feedback.tone === "warning" && "border-warning-border bg-warning-bg/70",
            feedback.tone === "danger" && "border-danger-border bg-danger-bg/70",
          )}
        >
          <CardContent className="flex items-start justify-between gap-3 p-4 text-xs">
            <p
              className={cn(
                "font-medium leading-relaxed",
                feedback.tone === "success" && "text-success-text",
                feedback.tone === "warning" && "text-warning-text",
                feedback.tone === "danger" && "text-danger-text",
              )}
            >
              {feedback.message}
            </p>
            <button
              type="button"
              onClick={() => setFeedback(null)}
              className="shrink-0 rounded px-2 py-0.5 font-medium text-text-secondary hover:bg-surface"
            >
              Đóng
            </button>
          </CardContent>
        </Card>
      ) : null}

      {/* SECTION 1: Architecture Honesty, Pinned Compatibility & Isolated Upgrade Target */}
      <Card>
        <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Chế độ lưu trữ hiện hành &amp; tương thích công cụ được ghim</span>
            </CardTitle>
            <CardDescription>
              Phân định rõ chế độ phân tích cục bộ đang hoạt động với đích bảng phân tán &amp; kho đối tượng tách biệt (chỉ kích hoạt trên hạ tầng riêng đã cấp phát)
            </CardDescription>
          </div>
          <Button
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={() => void loadWorkspace({ silent: true })}
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
              aria-hidden="true"
            />
            <span>Làm mới</span>
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {workspace.storage_targets.map((tgt) => {
              const meta = getProvisioningStatusMetaVi(tgt.provisioning_status);
              return (
                <div
                  key={tgt.target_id}
                  data-testid={`storage-target-${tgt.target_code}`}
                  className="rounded-lg border border-border bg-neutral/50 p-4 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      {tgt.display_name}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {tgt.is_active ? (
                        <Badge variant="success">Đang vận hành</Badge>
                      ) : null}
                      <Badge variant={meta.variant}>{meta.label}</Badge>
                    </div>
                  </div>
                  <p className="text-text-secondary">
                    Môi trường:{" "}
                    <strong className="text-on-surface">
                      {tgt.environment_scope === "LOCAL_CANONICAL"
                        ? "Cục bộ chuẩn"
                        : "Môi trường nâng cấp tách biệt"}
                    </strong>
                    {tgt.catalog_uri ? ` · Danh mục: ${tgt.catalog_uri}` : ""}
                  </p>
                  {tgt.missing_prerequisites.length > 0 ? (
                    <div className="rounded-md border border-warning-border bg-warning-bg/60 p-2.5 text-[11px] text-warning-text space-y-1">
                      <p className="font-semibold">
                        Tiền điều kiện chưa đáp ứng ({tgt.missing_prerequisites.length}):
                      </p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {tgt.missing_prerequisites.slice(0, 4).map((m) => (
                          <li key={m}>{formatMissingPrerequisiteVi(m)}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
            <Badge variant={rt.all_core_pins_ok ? "success" : "warning"}>
              Ghim phiên bản lõi: {rt.all_core_pins_ok ? "Khớp 100%" : "Cần rà soát"}
            </Badge>
            <Badge variant="neutral">
              Bảng phân tán: {rt.iceberg_enabled ? "Đã bật" : "Chưa bật"}
            </Badge>
            <Badge variant="neutral">
              Xử lý phân tán lớn / luồng trực tuyến: Chưa triển khai
            </Badge>
            <Badge variant={rt.isolated_compose_present ? "teal" : "neutral"}>
              Bản thiết kế môi trường tách biệt:{" "}
              {rt.isolated_compose_present ? "Đã sẵn sàng" : "Chưa có"}
            </Badge>
          </div>

          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full min-w-[620px] border-collapse text-left text-xs">
              <thead className="bg-neutral text-text-secondary">
                <tr className="border-b border-border">
                  <th className="px-3 py-2 font-semibold">Thành phần</th>
                  <th className="px-3 py-2 font-semibold">Phạm vi</th>
                  <th className="px-3 py-2 font-semibold">Phiên bản cài đặt</th>
                  <th className="px-3 py-2 font-semibold">Phiên bản ghim</th>
                  <th className="px-3 py-2 font-semibold">Trạng thái</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border bg-surface">
                {rt.tools.map((tool) => (
                  <tr key={tool.tool_name}>
                    <td className="px-3 py-2 font-medium text-on-surface">
                      {mapToolDisplayNameVi(tool.tool_name)}
                    </td>
                    <td className="px-3 py-2 text-text-secondary">
                      {tool.role_scope === "CORE_LOCAL"
                        ? "Lõi cục bộ"
                        : "Mở rộng tách biệt"}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] tabular-nums">
                      {tool.installed_version ?? "Chưa cài đặt"}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] tabular-nums">
                      {tool.pinned_version ?? "—"}
                    </td>
                    <td className="px-3 py-2">
                      <Badge
                        variant={
                          tool.status === "READY"
                            ? "success"
                            : tool.status === "VERSION_MISMATCH"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {tool.status === "READY"
                          ? "Sẵn sàng"
                          : tool.status === "VERSION_MISMATCH"
                            ? "Lệch phiên bản ghim"
                            : "Chưa cài đặt"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {canManageLakehouse && isolatedTarget ? (
            <div className="rounded-lg border border-border bg-neutral/40 p-4 space-y-3">
              <p className="text-xs font-semibold text-on-surface">
                Khai báo &amp; kiểm tra tiền điều kiện đích nâng cấp tách biệt
              </p>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Địa chỉ danh mục tách biệt
                  </span>
                  <input
                    type="text"
                    value={catalogUri}
                    onChange={(e) => setCatalogUri(e.target.value)}
                    placeholder="http://127.0.0.1:18181"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Đường dẫn kho đối tượng tách biệt
                  </span>
                  <input
                    type="text"
                    value={warehouseUri}
                    onChange={(e) => setWarehouseUri(e.target.value)}
                    placeholder="s3://retail-lakehouse-isolated/warehouse"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Lý do kiểm tra / cấu hình
                  </span>
                  <input
                    type="text"
                    value={targetReason}
                    onChange={(e) => setTargetReason(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-preflight-isolated-target"
                  disabled={isSavingTarget}
                  onClick={() => void handleSaveIsolatedTarget(false)}
                >
                  <span>Lưu &amp; kiểm tra tiền điều kiện</span>
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-try-activate-isolated-target"
                  disabled={isSavingTarget}
                  onClick={() => void handleSaveIsolatedTarget(true)}
                >
                  <span>Thử kích hoạt đích tách biệt (khóa an toàn)</span>
                </Button>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* SECTION 2: Partitioning & Non-Destructive Compaction */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-secondary" aria-hidden="true" />
            <span>Phân vùng dữ liệu &amp; nén gộp tệp không phá hủy</span>
          </CardTitle>
          <CardDescription>
            Đo mật độ phân vùng, số lượng tệp nhỏ và nén gộp sang thư mục phiên bản độc lập có đối chiếu khớp doanh thu — giữ nguyên 100% dữ liệu gốc và phiên đang hoạt động
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-[11px] text-text-muted">Phân vùng tháng logic</p>
              <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(part.logical_month_partitions.length)} tháng
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-[11px] text-text-muted">Dung lượng tầng chuẩn hóa</p>
              <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                {formatStorageBytesVi(part.silver_total_bytes)}
              </p>
              <p className="text-[11px] text-text-secondary tabular-nums">
                {formatNumberVi(part.silver_file_count)} tệp dữ liệu
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-[11px] text-text-muted">Số tệp nhỏ dưới ngưỡng 1 MB</p>
              <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(part.small_files_count)} tệp
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral/50 p-3">
              <p className="text-[11px] text-text-muted">Phiên nén gộp đã sinh</p>
              <p className="mt-1 text-xl font-bold text-on-surface tabular-nums">
                {formatNumberVi(part.compacted_run_dir_count)} bản
              </p>
            </div>
          </div>

          {canManageLakehouse ? (
            <div className="rounded-lg border border-border bg-neutral/40 p-4 space-y-3">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Mức phân vùng
                  </span>
                  <select
                    value={granularity}
                    onChange={(e) =>
                      setGranularity(e.target.value as PartitionGranularity)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="YEAR_MONTH">Theo năm / tháng</option>
                    <option value="DATE">Theo từng ngày giao dịch</option>
                  </select>
                </label>
                <label className="space-y-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Chuẩn nén tệp
                  </span>
                  <select
                    value={codec}
                    onChange={(e) => setCodec(e.target.value as CompressionCodec)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="ZSTD">Nén cân bằng hiệu suất cao (ZSTD)</option>
                    <option value="SNAPPY">Nén đọc nhanh (SNAPPY)</option>
                  </select>
                </label>
                <label className="space-y-1 text-xs md:col-span-2">
                  <span className="font-medium text-text-secondary">
                    Lý do thực hiện
                  </span>
                  <input
                    type="text"
                    value={compactionReason}
                    onChange={(e) => setCompactionReason(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                  />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-compaction-dry-run"
                  disabled={isRunningCompaction}
                  onClick={() => void handleTriggerCompaction(true)}
                >
                  <span>Kiểm tra thử phân vùng</span>
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="btn-compaction-execute"
                  disabled={isRunningCompaction}
                  onClick={() => void handleTriggerCompaction(false)}
                >
                  <span>Thực thi nén gộp không phá hủy</span>
                </Button>
              </div>
            </div>
          ) : null}

          {workspace.compaction_runs.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead className="bg-neutral text-text-secondary">
                  <tr className="border-b border-border">
                    <th className="px-3 py-2 font-semibold">Thời gian</th>
                    <th className="px-3 py-2 font-semibold">Chế độ</th>
                    <th className="px-3 py-2 font-semibold">Phân vùng</th>
                    <th className="px-3 py-2 font-semibold text-right">Dòng xác minh</th>
                    <th className="px-3 py-2 font-semibold text-right">Doanh thu khớp</th>
                    <th className="px-3 py-2 font-semibold">Trạng thái</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {workspace.compaction_runs.map((run) => (
                    <tr key={run.compaction_id} data-testid={`compaction-row-${run.compaction_id}`}>
                      <td className="px-3 py-2 text-text-secondary tabular-nums">
                        {formatDateTimeVi(run.created_at)}
                      </td>
                      <td className="px-3 py-2">
                        {run.dry_run
                          ? "Kiểm tra thử"
                          : run.compression_codec === "SNAPPY"
                            ? "Nén thật (chuẩn đọc nhanh)"
                            : "Nén thật (chuẩn cân bằng)"}
                      </td>
                      <td className="px-3 py-2 tabular-nums">
                        {formatNumberVi(run.partitions_written)} phân vùng
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {formatNumberVi(run.rows_verified)}
                      </td>
                      <td className="px-3 py-2 text-right font-medium tabular-nums">
                        {formatCurrencyVnd(run.revenue_verified)}
                      </td>
                      <td className="px-3 py-2">
                        <Badge
                          variant={
                            run.status === "SUCCEEDED"
                              ? "success"
                              : run.status === "DRY_RUN_PLANNED"
                                ? "teal"
                                : "danger"
                          }
                        >
                          {run.status === "SUCCEEDED"
                            ? "Đạt · Dữ liệu gốc nguyên vẹn"
                            : run.status === "DRY_RUN_PLANNED"
                              ? "Đã lập kế hoạch thử"
                              : "Thất bại"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-text-muted">
              Chưa có lượt nén gộp phân vùng nào được ghi nhận trong không gian nguồn này.
            </p>
          )}
        </CardContent>
      </Card>

      {/* SECTION 3: Multi-Source Versioned Semantics & Schema Evolution */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <GitBranch className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>Hợp đồng ngữ nghĩa đa nguồn có phiên bản</span>
            </CardTitle>
            <CardDescription>
              Đồng bộ nhất quán quy tắc khử trùng lặp, đơn hủy, tiền tệ và dữ liệu đến muộn giữa Tổng quan, Chất lượng dữ liệu và các nguồn đồng bộ
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div
              data-testid="active-semantics-box"
              className="rounded-lg border border-border bg-surface-subtle/60 p-3.5 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-on-surface">
                  Phiên bản hiệu lực: v{workspace.active_semantics.semantics_version}
                </span>
                <Badge variant="success">
                  Bộ chỉ số dùng chung v{workspace.active_semantics.metric_registry_version}
                </Badge>
              </div>
              <p className="text-text-secondary">
                • Trùng lặp:{" "}
                <strong className="text-on-surface">
                  {DEDUP_STRATEGY_LABELS_VI[workspace.active_semantics.dedup_strategy]}
                </strong>
              </p>
              <p className="text-text-secondary">
                • Đơn hủy:{" "}
                <strong className="text-on-surface">
                  {CANCELLATION_POLICY_LABELS_VI[workspace.active_semantics.cancellation_policy]}
                </strong>
              </p>
              <p className="text-text-secondary">
                • Tiền tệ:{" "}
                <strong className="text-on-surface">
                  {CURRENCY_POLICY_LABELS_VI[workspace.active_semantics.currency_policy]}
                </strong>
              </p>
              <p className="text-text-secondary">
                • Dữ liệu đến muộn:{" "}
                <strong className="text-on-surface">
                  {LATE_ARRIVAL_MODE_LABELS_VI[workspace.active_semantics.late_arrival_mode]}
                </strong>
              </p>
            </div>

            {canManageLakehouse ? (
              <div className="space-y-2.5 rounded-lg border border-border bg-neutral/40 p-3.5">
                <p className="font-semibold text-on-surface">
                  Ban hành phiên bản ngữ nghĩa kế tiếp
                </p>
                <div className="grid grid-cols-1 gap-2.5">
                  <select
                    aria-label="Chiến lược chống trùng lặp"
                    value={dedupStrategy}
                    onChange={(e) =>
                      setDedupStrategy(e.target.value as DedupStrategyCode)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    {Object.entries(DEDUP_STRATEGY_LABELS_VI).map(([k, lbl]) => (
                      <option key={k} value={k}>
                        {lbl}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Chính sách dữ liệu đến muộn"
                    value={lateArrivalMode}
                    onChange={(e) =>
                      setLateArrivalMode(e.target.value as LateArrivalModeCode)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    {Object.entries(LATE_ARRIVAL_MODE_LABELS_VI).map(([k, lbl]) => (
                      <option key={k} value={k}>
                        {lbl}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={semanticsSummary}
                    onChange={(e) => setSemanticsSummary(e.target.value)}
                    placeholder="Nhập mô tả lý do cập nhật phiên bản ngữ nghĩa..."
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs"
                  />
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="btn-publish-semantics"
                  disabled={isSavingSemantics}
                  onClick={() => void handlePublishSemantics()}
                >
                  <span>Ban hành phiên bản v{workspace.active_semantics.semantics_version + 1}</span>
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <Sliders className="h-4 w-4 text-secondary" aria-hidden="true" />
              <span>Tiến hóa cấu trúc bảng có kiểm soát</span>
            </CardTitle>
            <CardDescription>
              Phân loại tự động thay đổi tương thích ngược và chặn mọi thay đổi phá vỡ thiếu kế hoạch chuyển đổi
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {canManageLakehouse ? (
              <div className="space-y-2.5 rounded-lg border border-border bg-neutral/40 p-3.5">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <select
                    aria-label="Tập dữ liệu áp dụng"
                    value={schemaDatasetId}
                    onChange={(e) => setSchemaDatasetId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    <option value="daily_revenue">Doanh thu theo ngày</option>
                    <option value="sales_summary">Tổng hợp chỉ số toàn kỳ</option>
                  </select>
                  <select
                    aria-label="Chế độ kiểm soát tương thích"
                    value={schemaCompatMode}
                    onChange={(e) =>
                      setSchemaCompatMode(e.target.value as SchemaCompatMode)
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    {Object.entries(SCHEMA_COMPAT_MODE_LABELS_VI).map(([k, lbl]) => (
                      <option key={k} value={k}>
                        {lbl}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <input
                    type="text"
                    value={newColName}
                    onChange={(e) => setNewColName(e.target.value)}
                    placeholder="Tên cột mới (vd: discount_total)"
                    className="h-9 rounded-lg border border-border bg-surface px-2.5 text-xs"
                  />
                  <select
                    aria-label="Kiểu lưu trữ trường mới"
                    value={newColType}
                    onChange={(e) => setNewColType(e.target.value)}
                    className="h-9 rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    <option value="BIGINT">Số nguyên lớn</option>
                    <option value="VARCHAR">Chuỗi ký tự</option>
                    <option value="DOUBLE">Số thập phân</option>
                  </select>
                  <label className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-2.5 text-xs">
                    <input
                      type="checkbox"
                      checked={newColNullable}
                      onChange={(e) => setNewColNullable(e.target.checked)}
                    />
                    <span>Cho phép rỗng</span>
                  </label>
                </div>
                <input
                  type="text"
                  value={schemaSummary}
                  onChange={(e) => setSchemaSummary(e.target.value)}
                  placeholder="Mô tả thay đổi cấu trúc..."
                  className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs"
                />
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-propose-schema-evolution"
                  disabled={isProposingSchema}
                  onClick={() => void handleProposeSchemaEvolution()}
                >
                  <span>Đề xuất &amp; kiểm tra tương thích</span>
                </Button>
              </div>
            ) : null}

            {workspace.schema_evolutions.length === 0 ? (
              <p className="text-text-muted">
                Chưa có đề xuất tiến hóa cấu trúc bảng nào.
              </p>
            ) : (
              <div className="space-y-2">
                {workspace.schema_evolutions.slice(0, 5).map((ev) => {
                  const resMeta = getSchemaCompatResultMetaVi(ev.compatibility_result);
                  const stMeta = getSchemaEvolutionStatusMetaVi(ev.status);
                  return (
                    <div
                      key={ev.evolution_id}
                      data-testid={`schema-evolution-${ev.evolution_id}`}
                      className="rounded-lg border border-border bg-surface p-3 space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-on-surface">
                          {ev.dataset_id === "daily_revenue"
                            ? "Doanh thu theo ngày"
                            : ev.dataset_id === "sales_summary"
                              ? "Tổng hợp chỉ số toàn kỳ"
                              : ev.dataset_id}{" "}
                          · v{ev.evolution_version}
                        </span>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant={resMeta.variant}>{resMeta.label}</Badge>
                          <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                        </div>
                      </div>
                      <p className="text-text-secondary">{ev.change_summary}</p>
                      {canManageLakehouse && ev.status === "PROPOSED" ? (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button
                            variant="primary"
                            size="sm"
                            data-testid={`btn-approve-schema-${ev.evolution_id}`}
                            disabled={decidingId === ev.evolution_id}
                            onClick={() =>
                              void handleDecideSchema(ev.evolution_id, "APPROVE")
                            }
                          >
                            <span>Phê duyệt</span>
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={decidingId === ev.evolution_id}
                            onClick={() =>
                              void handleDecideSchema(ev.evolution_id, "REJECT")
                            }
                          >
                            <span>Từ chối</span>
                          </Button>
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* SECTION 4: Migration, Backfill, Safe Rollback & Restore Evidence */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                <span>Chuyển đổi, tái dựng lịch sử, hoàn nguyên &amp; bằng chứng khôi phục</span>
              </CardTitle>
              <CardDescription>
                Bảo đảm tương thích 100% chế độ phân tích cục bộ khi chưa chuyển hạ tầng và đối soát trực tiếp kết quả khôi phục thử cô lập
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={restoreMeta.variant} data-testid="lakehouse-restore-badge">
                {restoreMeta.label}
              </Badge>
              <Link
                href="/audit"
                className="inline-flex items-center gap-1 rounded text-xs font-medium text-primary hover:underline"
              >
                <span>Nhật ký &amp; Sao lưu</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {canManageLakehouse ? (
            <div className="rounded-lg border border-border bg-neutral/40 p-4 space-y-3">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                <label className="space-y-1 text-xs md:col-span-2">
                  <span className="font-medium text-text-secondary">
                    Nghiệp vụ kiểm chứng / chuyển đổi
                  </span>
                  <select
                    value={migOpType}
                    onChange={(e) => {
                      const next = e.target.value as typeof migOpType;
                      setMigOpType(next);
                      setMigTargetCode(
                        next === "ICEBERG_TARGET_PREFLIGHT"
                          ? "ISOLATED_ICEBERG_REST_S3"
                          : "LOCAL_DUCKDB_PARQUET",
                      );
                    }}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                  >
                    <option value="DUAL_WRITE_SHADOW_VERIFY">
                      {MIGRATION_OP_LABELS_VI.DUAL_WRITE_SHADOW_VERIFY}
                    </option>
                    <option value="BACKFILL_REBUILD_STAGING">
                      {MIGRATION_OP_LABELS_VI.BACKFILL_REBUILD_STAGING}
                    </option>
                    <option value="ICEBERG_TARGET_PREFLIGHT">
                      {MIGRATION_OP_LABELS_VI.ICEBERG_TARGET_PREFLIGHT}
                    </option>
                  </select>
                </label>
                {migOpType === "BACKFILL_REBUILD_STAGING" ? (
                  <>
                    <label className="space-y-1 text-xs">
                      <span className="font-medium text-text-secondary">Từ ngày</span>
                      <input
                        type="date"
                        value={bfStart}
                        onChange={(e) => setBfStart(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                      />
                    </label>
                    <label className="space-y-1 text-xs">
                      <span className="font-medium text-text-secondary">Đến ngày</span>
                      <input
                        type="date"
                        value={bfEnd}
                        onChange={(e) => setBfEnd(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs"
                      />
                    </label>
                  </>
                ) : (
                  <label className="space-y-1 text-xs md:col-span-2">
                    <span className="font-medium text-text-secondary">
                      Lý do thực thi
                    </span>
                    <input
                      type="text"
                      value={migReason}
                      onChange={(e) => setMigReason(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs"
                    />
                  </label>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  size="sm"
                  data-testid="btn-run-migration-op"
                  disabled={isRunningMigration}
                  onClick={() =>
                    void handleTriggerMigration(
                      migOpType === "ICEBERG_TARGET_PREFLIGHT",
                    )
                  }
                >
                  <span>Thực thi kiểm chứng</span>
                </Button>
              </div>
            </div>
          ) : null}

          {workspace.migration_runs.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full min-w-[700px] border-collapse text-left text-xs">
                <thead className="bg-neutral text-text-secondary">
                  <tr className="border-b border-border">
                    <th className="px-3 py-2 font-semibold">Thời gian</th>
                    <th className="px-3 py-2 font-semibold">Thao tác</th>
                    <th className="px-3 py-2 font-semibold">Trạng thái</th>
                    <th className="px-3 py-2 font-semibold">Tương thích cục bộ</th>
                    <th className="px-3 py-2 font-semibold">Ghi chú kết quả</th>
                    <th className="px-3 py-2 font-semibold text-right">Hoàn nguyên</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {workspace.migration_runs.map((m) => {
                    const stMeta = getMigrationStatusMetaVi(m.status);
                    return (
                      <tr key={m.migration_id} data-testid={`migration-row-${m.migration_id}`}>
                        <td className="px-3 py-2 text-text-secondary tabular-nums">
                          {formatDateTimeVi(m.created_at)}
                        </td>
                        <td className="px-3 py-2 font-medium text-on-surface">
                          {MIGRATION_OP_LABELS_VI[m.operation_type]}
                        </td>
                        <td className="px-3 py-2">
                          <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                        </td>
                        <td className="px-3 py-2">
                          {m.duckdb_local_compatible ? (
                            <span className="inline-flex items-center gap-1 text-success-text font-medium">
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Giữ tương thích</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-warning-text">
                              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Cần kiểm tra</span>
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-text-secondary">
                          {m.summary_notes ?? m.reason}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {canManageLakehouse && m.status !== "ROLLED_BACK" ? (
                            <Button
                              variant="outline"
                              size="sm"
                              data-testid={`btn-rollback-mig-${m.migration_id}`}
                              disabled={rollingBackId === m.migration_id}
                              onClick={() =>
                                void handleRollbackMigration(m.migration_id)
                              }
                            >
                              <RotateCcw className="h-3 w-3" aria-hidden="true" />
                              <span>Hoàn nguyên</span>
                            </Button>
                          ) : (
                            <span className="text-text-muted">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-dashed border-border bg-neutral/40 p-4 text-xs text-text-muted">
              <Database className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Chưa có phiên đối chiếu song song, tái dựng lịch sử hay kiểm tra nâng cấp nào được chạy.
              </span>
            </div>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
