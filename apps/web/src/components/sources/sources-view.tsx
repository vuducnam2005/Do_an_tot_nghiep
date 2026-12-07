"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Database,
  KeyRound,
  Link2,
  Loader2,
  PauseCircle,
  PlayCircle,
  Plus,
  RefreshCw,
  Scale,
  SearchCheck,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Wrench,
} from "lucide-react";
import {
  API_KEY_SCOPE_LABELS_VI,
  CONNECTOR_TYPE_LABELS_VI,
  defaultPortForDatabaseType,
  defaultSchemaForDatabaseType,
  ERP_PROFILE_OPTIONS,
  formatObservedLagVi,
  formatObservedLatencyVi,
  isDatabaseConnectorType,
  isPosErpConnectorType,
  isPullConnectorType,
  POS_PROFILE_OPTIONS,
  SCHEMA_DRIFT_POLICY_LABELS_VI,
  SYNC_MODE_LABELS_VI,
  TLS_MODE_LABELS_VI,
  TRIGGER_LABELS_VI,
} from "@/components/sources/connect-helpers";
import { SourceGovernancePanel } from "@/components/sources/source-governance-panel";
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
  createDataSource,
  createIntegrationApiKey,
  discoverDataSourceSchema,
  fetchConnectorCatalog,
  fetchIntegrationApiKeys,
  fetchOrgLocations,
  fetchSourcesOverview,
  revokeIntegrationApiKey,
  TENANT_CONTEXT_CHANGED_EVENT,
  testDataSourceConnection,
  triggerDataSourceSync,
  updateDataSource,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { OrgLocationItem } from "@/types/organization";
import type {
  ApiKeyScope,
  ConnectorCatalogEntry,
  ConnectorType,
  CreateIntegrationApiKeyResponse,
  DatabaseTlsMode,
  DataSourcePublic,
  IntegrationApiKeyItem,
  SchemaDriftPolicy,
  SourceListResponse,
  SourceSyncRunItem,
  SourceTestConnectionResponse,
} from "@/types/sources";

export interface SourcesViewProps {
  canManageSources?: boolean;
  canViewOrg?: boolean;
}

type SourceTabKey = "connectors" | "governance" | "keys" | "catalog";
type SourceAuthScheme = "Bearer" | "ApiKey" | "None";

const SOURCE_STATUS_META: Readonly<
  Record<
    DataSourcePublic["status"],
    { label: string; variant: "success" | "warning" | "danger" | "neutral" }
  >
> = {
  ACTIVE: { label: "Đang hoạt động", variant: "success" },
  PAUSED: { label: "Đang tạm dừng", variant: "neutral" },
  ERROR: { label: "Cần kiểm tra", variant: "danger" },
  UNCONFIGURED: { label: "Chưa cấu hình", variant: "warning" },
};

const DEFAULT_CANONICAL_FIELDS: Readonly<
  Array<{ targetKey: string; label: string; placeholder: string }>
> = [
  { targetKey: "order_id", label: "Trường mã đơn hàng nguồn", placeholder: "Mã đơn gốc" },
  { targetKey: "order_date", label: "Trường ngày bán", placeholder: "Ngày giao dịch" },
  { targetKey: "product_id", label: "Trường mã sản phẩm", placeholder: "Mã hàng nguồn" },
  { targetKey: "product_name", label: "Trường tên sản phẩm", placeholder: "Tên hàng nguồn" },
  { targetKey: "quantity", label: "Trường số lượng", placeholder: "Số lượng bán" },
  { targetKey: "unit_price", label: "Trường đơn giá", placeholder: "Đơn giá bán" },
];

const CATALOG_COPY_VI: Readonly<
  Record<string, { title: string; description: string }>
> = {
  MANUAL_FILE: {
    title: "Nhập tệp bảng tính thủ công",
    description:
      "Nạp tệp dữ liệu bán hàng có kiểm tra cấu trúc, xem trước và tách riêng bản ghi lỗi.",
  },
  REST_API_READ: {
    title: "Đầu nối dịch vụ trực tuyến (chỉ đọc)",
    description:
      "Kết nối một chiều chỉ đọc qua giao thức bảo mật HTTPS, khóa chuyển hướng và chỉ tiến dấu trang sau khi lưu thành công.",
  },
  POSTGRES_READ: {
    title: "Cơ sở dữ liệu PG (đọc tăng dần chỉ đọc)",
    description:
      "Đọc trực tiếp bảng bán hàng trong đúng phạm vi được cấp phép, ép giao dịch chỉ đọc, phát hiện thay đổi cột và hỗ trợ kéo bù kỳ cũ.",
  },
  MYSQL_READ: {
    title: "Cơ sở dữ liệu MySQL (đọc tăng dần chỉ đọc)",
    description:
      "Hợp đồng đọc tăng dần theo cột thời gian và mã phá hòa cho MySQL; yêu cầu trình điều khiển tương ứng trên máy chủ khi chạy trực tiếp.",
  },
  SQLSERVER_READ: {
    title: "Cơ sở dữ liệu SQL Server (đọc tăng dần chỉ đọc)",
    description:
      "Hợp đồng đọc tăng dần chỉ đọc cho SQL Server với mã hóa đường truyền; yêu cầu trình điều khiển tương ứng trên máy chủ khi chạy trực tiếp.",
  },
  POS_HTTP_READ: {
    title: "Phần mềm bán hàng tại quầy (POS)",
    description:
      "Đồng bộ tăng dần hóa đơn bán hàng tại quầy (KiotViet, Sapo, Haravan hoặc hồ sơ chuẩn), tự tách dòng chi tiết và loại bỏ đơn hủy.",
  },
  ERP_HTTP_READ: {
    title: "Hệ thống kế toán & quản trị (ERP)",
    description:
      "Đọc một chiều chứng từ bán hàng từ hệ thống ERP (MISA AMIS, Odoo, SAP hoặc hồ sơ chuẩn) có đối soát và chống trùng lặp.",
  },
  WEBHOOK_INTAKE: {
    title: "Điểm nhận sự kiện đẩy có chữ ký xác thực",
    description:
      "Tiếp nhận đơn hàng đẩy tự động theo chữ ký theo dấu thời gian, cửa sổ chống phát lại và chống trùng mã giao hàng.",
  },
  CDC_EVENT_INTAKE: {
    title: "Luồng tiếp nhận biến động dữ liệu trực tiếp",
    description:
      "Ghi nhận sự kiện thêm/cập nhật/xóa có thứ tự, chống trùng theo mã sự kiện, cách ly yêu cầu xóa lịch sử sang hàng đợi đối soát và đo độ trễ thực.",
  },
};

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function buildReverseFieldMap(
  mapping: Record<string, string> | null | undefined,
): Record<string, string> {
  const result: Record<string, string> = {};
  if (!mapping) {
    return result;
  }
  for (const [srcCol, targetCol] of Object.entries(mapping)) {
    if (srcCol.trim() && targetCol.trim()) {
      result[targetCol.trim()] = srcCol.trim();
    }
  }
  return result;
}

export function SourcesView({
  canManageSources = false,
  canViewOrg = false,
}: SourcesViewProps) {
  const [activeTab, setActiveTab] = useState<SourceTabKey>("connectors");
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);

  const [overview, setOverview] = useState<SourceListResponse | null>(null);
  const [catalog, setCatalog] = useState<ConnectorCatalogEntry[]>([]);
  const [apiKeys, setApiKeys] = useState<IntegrationApiKeyItem[]>([]);
  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  // Create/Edit source form state
  const [formOpen, setFormOpen] = useState(false);
  const [editingSource, setEditingSource] = useState<DataSourcePublic | null>(null);
  const [formType, setFormType] = useState<ConnectorType>("POSTGRES_READ");
  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [formLocationId, setFormLocationId] = useState("");
  const [formDriftPolicy, setFormDriftPolicy] =
    useState<SchemaDriftPolicy>("WARN_ON_DRIFT");
  const [formSlaSeconds, setFormSlaSeconds] = useState("900");

  // REST & POS/ERP fields
  const [formBaseUrl, setFormBaseUrl] = useState("");
  const [formEndpointPath, setFormEndpointPath] = useState("/orders");
  const [formItemsPath, setFormItemsPath] = useState("items");
  const [formLinesPath, setFormLinesPath] = useState("invoiceDetails");
  const [formNextCursorPath, setFormNextCursorPath] = useState("next_cursor");
  const [formProviderProfile, setFormProviderProfile] = useState("KIOTVIET_V1");
  const [formDefaultChannel, setFormDefaultChannel] = useState("POS tại quầy");
  const [formProxyUrl, setFormProxyUrl] = useState("");
  const [formAuthScheme, setFormAuthScheme] = useState<SourceAuthScheme>("Bearer");
  const [formAuthHeader, setFormAuthHeader] = useState("Authorization");

  // Database fields
  const [formDbHost, setFormDbHost] = useState("");
  const [formDbPort, setFormDbPort] = useState("5432");
  const [formDbName, setFormDbName] = useState("");
  const [formDbUser, setFormDbUser] = useState("");
  const [formDbSchema, setFormDbSchema] = useState("public");
  const [formDbTable, setFormDbTable] = useState("");
  const [formDbWatermarkCol, setFormDbWatermarkCol] = useState("updated_at");
  const [formDbTiebreakerCol, setFormDbTiebreakerCol] = useState("order_id");
  const [formDbTlsMode, setFormDbTlsMode] = useState<DatabaseTlsMode>("REQUIRE");

  // CDC fields
  const [formCdcStream, setFormCdcStream] = useState("sales_orders");
  const [formCdcExpectedVer, setFormCdcExpectedVer] = useState("v1");
  const [formCdcMaxLateness, setFormCdcMaxLateness] = useState("86400");

  const [formSecret, setFormSecret] = useState("");
  const [formFieldSources, setFormFieldSources] = useState<Record<string, string>>({});
  const [isSavingSource, setIsSavingSource] = useState(false);

  // Per-source probe / sync window / busy states
  const [busySourceId, setBusySourceId] = useState<string | null>(null);
  const [probeResults, setProbeResults] = useState<
    Record<string, SourceTestConnectionResponse>
  >({});
  const [syncWindows, setSyncWindows] = useState<
    Record<string, { start: string; end: string }>
  >({});

  // Access key form state
  const [keyName, setKeyName] = useState("");
  const [keyScopes, setKeyScopes] = useState<ApiKeyScope[]>([
    "sources:webhook_ingest",
  ]);
  const [keyLocationId, setKeyLocationId] = useState("");
  const [isCreatingKey, setIsCreatingKey] = useState(false);
  const [revokingKeyId, setRevokingKeyId] = useState<string | null>(null);
  const [revealedKey, setRevealedKey] =
    useState<CreateIntegrationApiKeyResponse | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  const mountedRef = useRef(true);
  const requestSeqRef = useRef(0);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      const seq = ++requestSeqRef.current;
      setIsLoading(true);
      setLoadError("");
      try {
        const [sourcesRes, catalogRes, keysRes, locRes] = await Promise.all([
          fetchSourcesOverview(signal),
          fetchConnectorCatalog(signal),
          fetchIntegrationApiKeys(signal),
          canViewOrg
            ? fetchOrgLocations(false, signal).catch(() => null)
            : Promise.resolve(null),
        ]);
        if (!mountedRef.current || seq !== requestSeqRef.current || signal?.aborted) {
          return;
        }
        setOverview(sourcesRes);
        setCatalog(catalogRes.items);
        setApiKeys(keysRes.items);
        if (locRes?.items) {
          setOrgLocations(locRes.items);
        }
        if (sourcesRes.items.length > 0) {
          setSelectedSourceId((prev) =>
            prev && sourcesRes.items.some((s) => s.source_id === prev)
              ? prev
              : sourcesRes.items[0].source_id,
          );
        }
      } catch (error) {
        if (!mountedRef.current || seq !== requestSeqRef.current || isAbortError(error) || signal?.aborted) {
          return;
        }
        setLoadError(
          formatUserFacingError(
            error,
            "Không thể tải danh sách nguồn kết nối dữ liệu lúc này.",
          ),
        );
      } finally {
        if (mountedRef.current && seq === requestSeqRef.current) {
          setIsLoading(false);
        }
      }
    },
    [canViewOrg],
  );

  useEffect(() => {
    mountedRef.current = true;
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (!cancelled && mountedRef.current) {
        void loadAll();
      }
    });
    const onTenantChanged = () => {
      if (!cancelled && mountedRef.current) {
        void loadAll();
      }
    };
    window.addEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    return () => {
      cancelled = true;
      mountedRef.current = false;
      window.removeEventListener(TENANT_CONTEXT_CHANGED_EVENT, onTenantChanged);
    };
  }, [loadAll]);

  const applyConnectorTypeDefaults = (nextType: ConnectorType) => {
    setFormType(nextType);
    if (isDatabaseConnectorType(nextType)) {
      setFormDbPort(String(defaultPortForDatabaseType(nextType)));
      setFormDbSchema(defaultSchemaForDatabaseType(nextType));
    } else if (nextType === "POS_HTTP_READ") {
      const def = POS_PROFILE_OPTIONS[0];
      setFormProviderProfile(def.code);
      setFormEndpointPath(def.defaultEndpoint);
      setFormItemsPath(def.defaultItemsPath);
      setFormLinesPath(def.defaultLinesPath);
      setFormDefaultChannel("POS tại quầy");
    } else if (nextType === "ERP_HTTP_READ") {
      const def = ERP_PROFILE_OPTIONS[0];
      setFormProviderProfile(def.code);
      setFormEndpointPath(def.defaultEndpoint);
      setFormItemsPath(def.defaultItemsPath);
      setFormLinesPath(def.defaultLinesPath);
      setFormDefaultChannel("Hệ thống ERP");
    } else if (nextType === "REST_API_READ") {
      setFormEndpointPath("/orders");
      setFormItemsPath("items");
      setFormNextCursorPath("next_cursor");
    }
  };

  const resetFormToCreate = () => {
    setEditingSource(null);
    setFormType("POSTGRES_READ");
    setFormName("");
    setFormDesc("");
    setFormLocationId("");
    setFormDriftPolicy("WARN_ON_DRIFT");
    setFormSlaSeconds("900");
    setFormBaseUrl("");
    setFormEndpointPath("/orders");
    setFormItemsPath("items");
    setFormLinesPath("invoiceDetails");
    setFormNextCursorPath("next_cursor");
    setFormProviderProfile("KIOTVIET_V1");
    setFormDefaultChannel("POS tại quầy");
    setFormProxyUrl("");
    setFormAuthScheme("Bearer");
    setFormAuthHeader("Authorization");
    setFormDbHost("");
    setFormDbPort("5432");
    setFormDbName("");
    setFormDbUser("");
    setFormDbSchema("public");
    setFormDbTable("");
    setFormDbWatermarkCol("updated_at");
    setFormDbTiebreakerCol("order_id");
    setFormDbTlsMode("REQUIRE");
    setFormCdcStream("sales_orders");
    setFormCdcExpectedVer("v1");
    setFormCdcMaxLateness("86400");
    setFormSecret("");
    setFormFieldSources({});
  };

  const openCreateForm = () => {
    resetFormToCreate();
    setFormOpen(true);
    setFeedback(null);
  };

  const openEditForm = (src: DataSourcePublic) => {
    setEditingSource(src);
    setFormType(src.connector_type);
    setFormName(src.name);
    setFormDesc(src.description ?? "");
    setFormLocationId(src.location_public_id ?? "");
    setFormDriftPolicy(src.schema_drift_policy);
    setFormSlaSeconds(src.sla_target_seconds ? String(src.sla_target_seconds) : "900");

    setFormBaseUrl(src.rest_config?.base_url ?? src.pos_erp_config?.base_url ?? "");
    setFormEndpointPath(
      src.rest_config?.endpoint_path ?? src.pos_erp_config?.endpoint_path ?? "/orders",
    );
    setFormItemsPath(
      src.rest_config?.items_json_path ?? src.pos_erp_config?.items_json_path ?? "items",
    );
    setFormLinesPath(src.pos_erp_config?.lines_json_path ?? "invoiceDetails");
    setFormNextCursorPath(
      src.rest_config?.next_cursor_json_path ??
        src.pos_erp_config?.next_cursor_json_path ??
        "",
    );
    setFormProviderProfile(
      src.pos_erp_config?.provider_profile ??
        (src.connector_type === "ERP_HTTP_READ" ? "MISA_AMIS_V1" : "KIOTVIET_V1"),
    );
    setFormDefaultChannel(src.pos_erp_config?.default_channel ?? "POS tại quầy");
    setFormProxyUrl(src.rest_config?.proxy_url ?? src.pos_erp_config?.proxy_url ?? "");
    setFormAuthScheme(
      src.rest_config?.auth_scheme ?? src.pos_erp_config?.auth_scheme ?? "Bearer",
    );
    setFormAuthHeader(
      src.rest_config?.auth_header_name ??
        src.pos_erp_config?.auth_header_name ??
        "Authorization",
    );

    if (src.database_config) {
      setFormDbHost(src.database_config.host);
      setFormDbPort(String(src.database_config.port));
      setFormDbName(src.database_config.database_name);
      setFormDbUser(src.database_config.username);
      setFormDbSchema(src.database_config.allowed_schema);
      setFormDbTable(src.database_config.source_table);
      setFormDbWatermarkCol(src.database_config.watermark_column);
      setFormDbTiebreakerCol(src.database_config.tiebreaker_column);
      setFormDbTlsMode(src.database_config.tls_mode);
    }
    if (src.cdc_config) {
      setFormCdcStream(src.cdc_config.stream_name);
      setFormCdcExpectedVer(src.cdc_config.expected_schema_version);
      setFormCdcMaxLateness(String(src.cdc_config.max_lateness_seconds));
    }

    setFormSecret("");
    const existingMap =
      src.rest_config?.field_mapping ??
      src.database_config?.field_mapping ??
      src.pos_erp_config?.field_mapping ??
      src.webhook_config?.field_mapping ??
      src.cdc_config?.field_mapping;
    setFormFieldSources(buildReverseFieldMap(existingMap));
    setFormOpen(true);
    setFeedback(null);
  };

  const buildFieldMappingPayload = (): Record<string, string> => {
    const out: Record<string, string> = {};
    for (const field of DEFAULT_CANONICAL_FIELDS) {
      const srcField = (formFieldSources[field.targetKey] ?? "").trim();
      if (srcField && srcField !== field.targetKey) {
        out[srcField] = field.targetKey;
      }
    }
    return out;
  };

  const handleSaveSource = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageSources || isSavingSource) {
      return;
    }
    setIsSavingSource(true);
    setFeedback(null);

    try {
      const mapping = buildFieldMappingPayload();
      const parsedSla = Number.parseInt(formSlaSeconds, 10);
      const slaTargetSeconds =
        Number.isFinite(parsedSla) && parsedSla >= 60 ? parsedSla : 900;

      const restConfig =
        formType === "REST_API_READ"
          ? {
              base_url: formBaseUrl.trim(),
              endpoint_path: formEndpointPath.trim() || "/orders",
              items_json_path: formItemsPath.trim() || "items",
              next_cursor_json_path: formNextCursorPath.trim() || null,
              cursor_param: editingSource?.rest_config?.cursor_param ?? "cursor",
              from_param: editingSource?.rest_config?.from_param ?? "from",
              to_param: editingSource?.rest_config?.to_param ?? "to",
              auth_header_name: formAuthHeader.trim() || "Authorization",
              auth_scheme: formAuthScheme,
              proxy_url: formProxyUrl.trim() || null,
              field_mapping: mapping,
            }
          : undefined;

      const databaseConfig = isDatabaseConnectorType(formType)
        ? {
            host: formDbHost.trim(),
            port: Number.parseInt(formDbPort, 10) || defaultPortForDatabaseType(formType),
            database_name: formDbName.trim(),
            username: formDbUser.trim(),
            allowed_schema: formDbSchema.trim() || defaultSchemaForDatabaseType(formType),
            source_table: formDbTable.trim(),
            watermark_column: formDbWatermarkCol.trim() || "updated_at",
            tiebreaker_column: formDbTiebreakerCol.trim() || "order_id",
            order_date_column:
              editingSource?.database_config?.order_date_column ?? "order_date",
            tls_mode: formDbTlsMode,
            connect_timeout_seconds:
              editingSource?.database_config?.connect_timeout_seconds ?? 8,
            statement_timeout_ms:
              editingSource?.database_config?.statement_timeout_ms ?? 10000,
            batch_size: editingSource?.database_config?.batch_size ?? 500,
            field_mapping: mapping,
          }
        : undefined;

      const posErpConfig = isPosErpConnectorType(formType)
        ? {
            provider_profile: formProviderProfile,
            base_url: formBaseUrl.trim(),
            endpoint_path: formEndpointPath.trim() || "/invoices",
            items_json_path: formItemsPath.trim() || "data",
            lines_json_path: formLinesPath.trim() || null,
            next_cursor_json_path: formNextCursorPath.trim() || null,
            cursor_param: editingSource?.pos_erp_config?.cursor_param ?? "cursor",
            from_param: editingSource?.pos_erp_config?.from_param ?? "updated_from",
            to_param: editingSource?.pos_erp_config?.to_param ?? "updated_to",
            auth_header_name: formAuthHeader.trim() || "Authorization",
            auth_scheme: formAuthScheme,
            proxy_url: formProxyUrl.trim() || null,
            status_field: editingSource?.pos_erp_config?.status_field ?? "status",
            exclude_statuses: editingSource?.pos_erp_config?.exclude_statuses ?? [
              "CANCELLED",
              "VOID",
              "DRAFT",
            ],
            default_channel: formDefaultChannel.trim() || "POS tại quầy",
            field_mapping: mapping,
          }
        : undefined;

      const webhookConfig =
        formType === "WEBHOOK_INTAKE"
          ? {
              event_types: editingSource?.webhook_config?.event_types ?? [
                "sales.order.created",
              ],
              field_mapping: mapping,
            }
          : undefined;

      const cdcConfig =
        formType === "CDC_EVENT_INTAKE"
          ? {
              stream_name: formCdcStream.trim() || "sales_orders",
              allowed_operations: editingSource?.cdc_config?.allowed_operations ?? [
                "INSERT",
                "UPDATE",
                "UPSERT",
                "DELETE",
                "SNAPSHOT",
              ],
              expected_schema_version: formCdcExpectedVer.trim() || "v1",
              max_lateness_seconds: Number.parseInt(formCdcMaxLateness, 10) || 86400,
              field_mapping: mapping,
            }
          : undefined;

      const trimmedSecret = formSecret.trim();

      if (editingSource) {
        await updateDataSource(editingSource.source_id, {
          name: formName.trim(),
          description: formDesc.trim() || null,
          location_public_id: formLocationId || null,
          schema_drift_policy: formDriftPolicy,
          sla_target_seconds: slaTargetSeconds,
          rest_config: restConfig ?? null,
          database_config: databaseConfig ?? null,
          pos_erp_config: posErpConfig ?? null,
          webhook_config: webhookConfig ?? null,
          cdc_config: cdcConfig ?? null,
          secret_value: trimmedSecret ? trimmedSecret : undefined,
        });
        setFeedback({
          kind: "success",
          text: `Đã cập nhật cấu hình nguồn "${formName.trim()}".`,
        });
      } else {
        const created = await createDataSource({
          name: formName.trim(),
          description: formDesc.trim() || null,
          connector_type: formType,
          location_public_id: formLocationId || null,
          schema_drift_policy: formDriftPolicy,
          sla_target_seconds: slaTargetSeconds,
          rest_config: restConfig ?? null,
          database_config: databaseConfig ?? null,
          pos_erp_config: posErpConfig ?? null,
          webhook_config: webhookConfig ?? null,
          cdc_config: cdcConfig ?? null,
          secret_value: trimmedSecret ? trimmedSecret : null,
        });
        setSelectedSourceId(created.source_id);
        setFeedback({
          kind: "success",
          text: `Đã tạo nguồn kết nối "${formName.trim()}" thành công.`,
        });
      }

      setFormOpen(false);
      resetFormToCreate();
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể lưu cấu hình nguồn kết nối. Vui lòng kiểm tra thông tin nhập.",
        ),
      });
    } finally {
      setIsSavingSource(false);
    }
  };

  const handleToggleStatus = async (src: DataSourcePublic) => {
    if (!canManageSources || busySourceId) {
      return;
    }
    const nextStatus = src.status === "PAUSED" ? "ACTIVE" : "PAUSED";
    setBusySourceId(src.source_id);
    setFeedback(null);
    try {
      await updateDataSource(src.source_id, { status: nextStatus });
      setFeedback({
        kind: "success",
        text:
          nextStatus === "PAUSED"
            ? `Đã tạm dừng nguồn "${src.name}".`
            : `Đã kích hoạt lại nguồn "${src.name}".`,
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể thay đổi trạng thái nguồn kết nối.",
        ),
      });
    } finally {
      setBusySourceId(null);
    }
  };

  const handleTestConnection = async (src: DataSourcePublic) => {
    if (!canManageSources || busySourceId) {
      return;
    }
    setBusySourceId(src.source_id);
    setFeedback(null);
    try {
      const res = await testDataSourceConnection(src.source_id);
      setProbeResults((prev) => ({ ...prev, [src.source_id]: res }));
      setFeedback({
        kind: res.ok ? "success" : "error",
        text: sanitizeBusinessNote(
          `${src.name}: ${res.message} (phát hiện ${formatNumberVi(res.records_detected)} bản ghi).`,
        ),
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          `Kiểm tra kết nối tới "${src.name}" không thành công.`,
        ),
      });
    } finally {
      setBusySourceId(null);
    }
  };

  const handleDiscoverQuick = async (src: DataSourcePublic) => {
    if (!canManageSources || busySourceId) {
      return;
    }
    setBusySourceId(src.source_id);
    setFeedback(null);
    try {
      const res = await discoverDataSourceSchema(src.source_id);
      setFeedback({
        kind: res.drift_blocked ? "error" : "success",
        text: sanitizeBusinessNote(`${src.name}: ${res.message}`),
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          `Không thể khảo sát cấu trúc cột từ "${src.name}".`,
        ),
      });
    } finally {
      setBusySourceId(null);
    }
  };

  const handleTriggerSync = async (src: DataSourcePublic) => {
    if (!canManageSources || busySourceId) {
      return;
    }
    setBusySourceId(src.source_id);
    setFeedback(null);
    const windowRange = syncWindows[src.source_id];
    try {
      const run = await triggerDataSourceSync(src.source_id, {
        window_start: windowRange?.start || null,
        window_end: windowRange?.end || null,
      });
      setFeedback({
        kind: "success",
        text: `Đã đồng bộ "${src.name}": đọc ${formatNumberVi(run.records_fetched)} dòng, lưu ${formatNumberVi(run.records_committed)} đơn hàng mới, bỏ qua ${formatNumberVi(run.skipped_duplicates)} trùng lặp (${formatObservedLatencyVi(run.duration_ms)}).`,
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          `Đồng bộ dữ liệu từ "${src.name}" thất bại; dấu mốc lịch sử được giữ nguyên để không mất dữ liệu.`,
        ),
      });
      await loadAll();
    } finally {
      setBusySourceId(null);
    }
  };

  const handleToggleKeyScope = (scope: ApiKeyScope) => {
    setKeyScopes((prev) => {
      if (prev.includes(scope)) {
        const next = prev.filter((item) => item !== scope);
        return next.length > 0 ? next : prev;
      }
      return [...prev, scope];
    });
  };

  const handleCreateApiKey = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canManageSources || isCreatingKey || !keyName.trim()) {
      return;
    }
    setIsCreatingKey(true);
    setFeedback(null);
    setCopiedKey(false);
    try {
      const created = await createIntegrationApiKey({
        name: keyName.trim(),
        scopes: keyScopes,
        location_public_id: keyLocationId || null,
      });
      setRevealedKey(created);
      setKeyName("");
      setFeedback({
        kind: "success",
        text: `Đã phát hành khóa kết nối "${created.name}". Hãy sao chép mã khóa ngay bây giờ.`,
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể tạo khóa kết nối mới."),
      });
    } finally {
      setIsCreatingKey(false);
    }
  };

  const handleRevokeApiKey = async (item: IntegrationApiKeyItem) => {
    if (!canManageSources || revokingKeyId) {
      return;
    }
    setRevokingKeyId(item.key_id);
    setFeedback(null);
    try {
      await revokeIntegrationApiKey(item.key_id);
      if (revealedKey?.key_id === item.key_id) {
        setRevealedKey(null);
      }
      setFeedback({
        kind: "success",
        text: `Đã thu hồi khóa "${item.name}".`,
      });
      await loadAll();
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể thu hồi khóa kết nối."),
      });
    } finally {
      setRevokingKeyId(null);
    }
  };

  const handleCopyPlaintextKey = async () => {
    if (!revealedKey?.plaintext_key) {
      return;
    }
    try {
      await navigator.clipboard.writeText(revealedKey.plaintext_key);
      setCopiedKey(true);
    } catch {
      setCopiedKey(false);
    }
  };

  const sources = overview?.items ?? [];
  const recentRuns: SourceSyncRunItem[] = overview?.recent_runs ?? [];
  const activeCount = sources.filter((item) => item.status === "ACTIVE").length;
  const totalSynced = sources.reduce(
    (sum, item) => sum + item.total_synced_records,
    0,
  );
  const totalPendingDlq = sources.reduce(
    (sum, item) => sum + item.pending_dead_letters_count,
    0,
  );
  const latestRun = recentRuns[0] ?? null;
  const selectedSource =
    sources.find((s) => s.source_id === selectedSourceId) ?? sources[0] ?? null;
  const profileOptions =
    formType === "ERP_HTTP_READ" ? ERP_PROFILE_OPTIONS : POS_PROFILE_OPTIONS;

  return (
    <div className="space-y-5">
      {/* Single 1-Line Tab & Primary Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
        <div
          role="tablist"
          aria-label="Phân mục quản lý kết nối dữ liệu"
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto whitespace-nowrap"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "connectors"}
            onClick={() => setActiveTab("connectors")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "connectors"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Nguồn kết nối &amp; đồng bộ</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "governance"}
            onClick={() => setActiveTab("governance")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "governance"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <Scale className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Biến động, đối soát &amp; khôi phục</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "keys"}
            onClick={() => setActiveTab("keys")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "keys"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Khóa kết nối &amp; điểm nhận đẩy</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "catalog"}
            onClick={() => setActiveTab("catalog")}
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              activeTab === "catalog"
                ? "bg-primary text-white shadow-xs"
                : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
            )}
          >
            <Database className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Danh mục đầu nối hỗ trợ</span>
          </button>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5 whitespace-nowrap">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadAll()}
            disabled={isLoading}
            className="h-8 px-2.5 text-xs"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isLoading ? "animate-spin" : "")}
              aria-hidden="true"
            />
            <span>Làm mới</span>
          </Button>
          {canManageSources ? (
            <Button size="sm" onClick={openCreateForm} className="h-8 px-3 text-xs">
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thêm nguồn kết nối</span>
            </Button>
          ) : null}
        </div>
      </div>

      {/* Compact 4-Metric Strip */}
      <div className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-surface px-4 py-3 sm:grid-cols-4">
        <div>
          <p className="text-xs text-text-muted">Nguồn đã khai báo</p>
          <p className="mt-0.5 text-lg font-bold text-on-surface tabular-nums">
            {formatNumberVi(sources.length)}
          </p>
        </div>
        <div>
          <p className="text-xs text-text-muted">Đang hoạt động</p>
          <p className="mt-0.5 text-lg font-bold text-secondary tabular-nums">
            {formatNumberVi(activeCount)}
          </p>
        </div>
        <div>
          <p className="text-xs text-text-muted">Tổng đơn đã đồng bộ</p>
          <p className="mt-0.5 text-lg font-bold text-on-surface tabular-nums">
            {formatNumberVi(totalSynced)}
          </p>
        </div>
        <div>
          <p className="text-xs text-text-muted">Lượt chạy gần nhất</p>
          <p className="mt-0.5 text-sm font-semibold text-on-surface tabular-nums">
            {latestRun
              ? formatDateTimeVi(latestRun.started_at)
              : "Chưa phát sinh lượt đồng bộ"}
          </p>
          {totalPendingDlq > 0 ? (
            <p className="text-[11px] font-medium text-warning-text tabular-nums">
              {formatNumberVi(totalPendingDlq)} bản ghi chờ khôi phục
            </p>
          ) : null}
        </div>
      </div>

      {feedback ? (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={cn(
            "flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm",
            feedback.kind === "error"
              ? "border-danger-border bg-danger-bg/60 text-danger-text"
              : "border-success-border bg-success-bg/70 text-success-text",
          )}
        >
          {feedback.kind === "error" ? (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <p className="leading-relaxed">{feedback.text}</p>
        </div>
      ) : null}

      {isLoading && !overview ? (
        <div className="space-y-4" aria-label="Đang tải danh sách kết nối dữ liệu">
          <Skeleton className="h-36 w-full rounded-xl" />
          <Skeleton className="h-44 w-full rounded-xl" />
        </div>
      ) : loadError ? (
        <Card className="border-danger-border bg-danger-bg text-danger-text">
          <CardContent className="py-8 text-center">
            <ShieldAlert
              className="mx-auto h-8 w-8 text-danger-text"
              aria-hidden="true"
            />
            <p className="mt-2 text-sm font-semibold text-danger-text">
              {loadError}
            </p>
            <Button
              variant="outline"
              size="sm"
              className="mt-4"
              onClick={() => void loadAll()}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử tải lại</span>
            </Button>
          </CardContent>
        </Card>
      ) : activeTab === "connectors" ? (
        <div className="space-y-6">
          {formOpen && canManageSources ? (
            <Card>
              <CardHeader>
                <CardTitle>
                  {editingSource
                    ? `Chỉnh sửa nguồn: ${editingSource.name}`
                    : "Khai báo nguồn kết nối mới"}
                </CardTitle>
                <CardDescription>
                  Thông tin bí mật được mã hóa phía máy chủ và không hiển thị lại
                  dạng văn bản gốc. Mọi kết nối đọc đều khóa phạm vi bảng hoặc
                  đường dẫn cụ thể.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form className="space-y-4" onSubmit={handleSaveSource}>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <label
                        htmlFor="src-name"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Tên nguồn dữ liệu *
                      </label>
                      <input
                        id="src-name"
                        type="text"
                        required
                        minLength={2}
                        maxLength={120}
                        value={formName}
                        onChange={(e) => setFormName(e.target.value)}
                        placeholder="Ví dụ: CSDL POS Chi nhánh Trung tâm"
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="src-type"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Loại đầu nối
                      </label>
                      <select
                        id="src-type"
                        value={formType}
                        disabled={Boolean(editingSource)}
                        onChange={(e) =>
                          applyConnectorTypeDefaults(e.target.value as ConnectorType)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="POSTGRES_READ">
                          {CONNECTOR_TYPE_LABELS_VI.POSTGRES_READ}
                        </option>
                        <option value="MYSQL_READ">
                          {CONNECTOR_TYPE_LABELS_VI.MYSQL_READ}
                        </option>
                        <option value="SQLSERVER_READ">
                          {CONNECTOR_TYPE_LABELS_VI.SQLSERVER_READ}
                        </option>
                        <option value="POS_HTTP_READ">
                          {CONNECTOR_TYPE_LABELS_VI.POS_HTTP_READ}
                        </option>
                        <option value="ERP_HTTP_READ">
                          {CONNECTOR_TYPE_LABELS_VI.ERP_HTTP_READ}
                        </option>
                        <option value="REST_API_READ">
                          {CONNECTOR_TYPE_LABELS_VI.REST_API_READ}
                        </option>
                        <option value="CDC_EVENT_INTAKE">
                          {CONNECTOR_TYPE_LABELS_VI.CDC_EVENT_INTAKE}
                        </option>
                        <option value="WEBHOOK_INTAKE">
                          {CONNECTOR_TYPE_LABELS_VI.WEBHOOK_INTAKE}
                        </option>
                        <option value="MANUAL_FILE">
                          {CONNECTOR_TYPE_LABELS_VI.MANUAL_FILE}
                        </option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <div>
                      <label
                        htmlFor="src-desc"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Mô tả ngắn (tùy chọn)
                      </label>
                      <input
                        id="src-desc"
                        type="text"
                        maxLength={300}
                        value={formDesc}
                        onChange={(e) => setFormDesc(e.target.value)}
                        placeholder="Ghi chú phạm vi dữ liệu bán hàng"
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="src-location"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Chi nhánh áp dụng (tùy chọn)
                      </label>
                      <select
                        id="src-location"
                        value={formLocationId}
                        onChange={(e) => setFormLocationId(e.target.value)}
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="">Toàn hệ thống</option>
                        {orgLocations.map((loc) => (
                          <option key={loc.location_id} value={loc.location_id}>
                            {loc.location_name} ({loc.location_code})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="src-drift-policy"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Chính sách khi đổi cấu trúc cột
                      </label>
                      <select
                        id="src-drift-policy"
                        value={formDriftPolicy}
                        onChange={(e) =>
                          setFormDriftPolicy(e.target.value as SchemaDriftPolicy)
                        }
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {(
                          Object.keys(
                            SCHEMA_DRIFT_POLICY_LABELS_VI,
                          ) as SchemaDriftPolicy[]
                        ).map((pol) => (
                          <option key={pol} value={pol}>
                            {SCHEMA_DRIFT_POLICY_LABELS_VI[pol]}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Database read-only incremental config */}
                  {isDatabaseConnectorType(formType) ? (
                    <div className="space-y-4 rounded-xl border border-border bg-neutral/40 p-4">
                      <p className="text-xs font-semibold text-on-surface">
                        Cấu hình đọc tăng dần cơ sở dữ liệu (khóa phạm vi 1 bảng chỉ đọc)
                      </p>
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="src-db-host"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Địa chỉ máy chủ dữ liệu *
                          </label>
                          <input
                            id="src-db-host"
                            type="text"
                            required
                            value={formDbHost}
                            onChange={(e) => setFormDbHost(e.target.value)}
                            placeholder="db.doitac-banle.vn"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-port"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Cổng kết nối *
                          </label>
                          <input
                            id="src-db-port"
                            type="number"
                            min={1}
                            max={65535}
                            required
                            value={formDbPort}
                            onChange={(e) => setFormDbPort(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface tabular-nums"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-name"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Tên cơ sở dữ liệu *
                          </label>
                          <input
                            id="src-db-name"
                            type="text"
                            required
                            value={formDbName}
                            onChange={(e) => setFormDbName(e.target.value)}
                            placeholder="retail_pos"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="src-db-user"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Tài khoản chỉ đọc *
                          </label>
                          <input
                            id="src-db-user"
                            type="text"
                            required
                            value={formDbUser}
                            onChange={(e) => setFormDbUser(e.target.value)}
                            placeholder="ro_analytics"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-schema"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Phạm vi phân vùng được cấp *
                          </label>
                          <input
                            id="src-db-schema"
                            type="text"
                            required
                            value={formDbSchema}
                            onChange={(e) => setFormDbSchema(e.target.value)}
                            placeholder="public"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-table"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Tên bảng dữ liệu được cấp *
                          </label>
                          <input
                            id="src-db-table"
                            type="text"
                            required
                            value={formDbTable}
                            onChange={(e) => setFormDbTable(e.target.value)}
                            placeholder="v_sales_orders"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="src-db-wm"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Cột mốc tăng dần
                          </label>
                          <input
                            id="src-db-wm"
                            type="text"
                            required
                            value={formDbWatermarkCol}
                            onChange={(e) => setFormDbWatermarkCol(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-tb"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Cột khóa phá hòa
                          </label>
                          <input
                            id="src-db-tb"
                            type="text"
                            required
                            value={formDbTiebreakerCol}
                            onChange={(e) => setFormDbTiebreakerCol(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-db-tls"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Chế độ mã hóa đường truyền
                          </label>
                          <select
                            id="src-db-tls"
                            value={formDbTlsMode}
                            onChange={(e) =>
                              setFormDbTlsMode(e.target.value as DatabaseTlsMode)
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          >
                            {(Object.keys(TLS_MODE_LABELS_VI) as DatabaseTlsMode[]).map(
                              (m) => (
                                <option key={m} value={m}>
                                  {TLS_MODE_LABELS_VI[m]}
                                </option>
                              ),
                            )}
                          </select>
                        </div>
                      </div>
                    </div>
                  ) : null}

                  {/* REST or POS/ERP HTTP read config */}
                  {formType === "REST_API_READ" || isPosErpConnectorType(formType) ? (
                    <div className="space-y-4 rounded-xl border border-border bg-neutral/40 p-4">
                      <p className="text-xs font-semibold text-on-surface">
                        {isPosErpConnectorType(formType)
                          ? "Cấu hình đầu nối POS / ERP chỉ đọc qua HTTPS"
                          : "Cấu hình đọc dữ liệu an toàn qua kết nối HTTPS"}
                      </p>

                      {isPosErpConnectorType(formType) ? (
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                          <div>
                            <label
                              htmlFor="src-provider-profile"
                              className="mb-1.5 block text-xs font-medium text-on-surface"
                            >
                              Hồ sơ nhà cung cấp chuẩn
                            </label>
                            <select
                              id="src-provider-profile"
                              value={formProviderProfile}
                              onChange={(e) => {
                                const code = e.target.value;
                                setFormProviderProfile(code);
                                const picked = profileOptions.find(
                                  (p) => p.code === code,
                                );
                                if (picked) {
                                  setFormEndpointPath(picked.defaultEndpoint);
                                  setFormItemsPath(picked.defaultItemsPath);
                                  setFormLinesPath(picked.defaultLinesPath);
                                }
                              }}
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                            >
                              {profileOptions.map((opt) => (
                                <option key={opt.code} value={opt.code}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label
                              htmlFor="src-default-channel"
                              className="mb-1.5 block text-xs font-medium text-on-surface"
                            >
                              Kênh bán mặc định
                            </label>
                            <input
                              id="src-default-channel"
                              type="text"
                              value={formDefaultChannel}
                              onChange={(e) => setFormDefaultChannel(e.target.value)}
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                            />
                          </div>
                        </div>
                      ) : null}

                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        <div>
                          <label
                            htmlFor="src-base-url"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Địa chỉ máy chủ nguồn (HTTPS) *
                          </label>
                          <input
                            id="src-base-url"
                            type="url"
                            required
                            value={formBaseUrl}
                            onChange={(e) => setFormBaseUrl(e.target.value)}
                            placeholder="https://partner.example.com"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-endpoint-path"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Đường dẫn danh sách đơn hàng *
                          </label>
                          <input
                            id="src-endpoint-path"
                            type="text"
                            required
                            value={formEndpointPath}
                            onChange={(e) => setFormEndpointPath(e.target.value)}
                            placeholder="/orders"
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="src-items-path"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Đường dẫn danh sách bản ghi
                          </label>
                          <input
                            id="src-items-path"
                            type="text"
                            value={formItemsPath}
                            onChange={(e) => setFormItemsPath(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        {isPosErpConnectorType(formType) ? (
                          <div>
                            <label
                              htmlFor="src-lines-path"
                              className="mb-1.5 block text-xs font-medium text-on-surface"
                            >
                              Trường dòng hàng hóa lồng nhau
                            </label>
                            <input
                              id="src-lines-path"
                              type="text"
                              value={formLinesPath}
                              onChange={(e) => setFormLinesPath(e.target.value)}
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                            />
                          </div>
                        ) : (
                          <div>
                            <label
                              htmlFor="src-cursor-path"
                              className="mb-1.5 block text-xs font-medium text-on-surface"
                            >
                              Trường dấu trang kế tiếp
                            </label>
                            <input
                              id="src-cursor-path"
                              type="text"
                              value={formNextCursorPath}
                              onChange={(e) => setFormNextCursorPath(e.target.value)}
                              className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                            />
                          </div>
                        )}
                        <div>
                          <label
                            htmlFor="src-auth-scheme"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Kiểu xác thực
                          </label>
                          <select
                            id="src-auth-scheme"
                            value={formAuthScheme}
                            onChange={(e) =>
                              setFormAuthScheme(e.target.value as SourceAuthScheme)
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          >
                            <option value="Bearer">Mã xác thực Bearer</option>
                            <option value="ApiKey">Khóa tiêu đề trực tiếp</option>
                            <option value="None">Không yêu cầu khóa</option>
                          </select>
                        </div>
                      </div>

                      <div>
                        <label
                          htmlFor="src-proxy-url"
                          className="mb-1.5 block text-xs font-medium text-on-surface"
                        >
                          Máy chủ trung gian HTTPS (tùy chọn, mặc định tắt proxy ngoài)
                        </label>
                        <input
                          id="src-proxy-url"
                          type="url"
                          value={formProxyUrl}
                          onChange={(e) => setFormProxyUrl(e.target.value)}
                          placeholder="Để trống nếu kết nối trực tiếp"
                          className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                        />
                      </div>
                    </div>
                  ) : null}

                  {/* CDC config */}
                  {formType === "CDC_EVENT_INTAKE" ? (
                    <div className="space-y-4 rounded-xl border border-border bg-neutral/40 p-4">
                      <p className="text-xs font-semibold text-on-surface">
                        Cấu hình luồng tiếp nhận sự kiện biến động dữ liệu (CDC)
                      </p>
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="src-cdc-stream"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Tên luồng sự kiện *
                          </label>
                          <input
                            id="src-cdc-stream"
                            type="text"
                            required
                            value={formCdcStream}
                            onChange={(e) => setFormCdcStream(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-cdc-ver"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Phiên bản cấu trúc kỳ vọng
                          </label>
                          <input
                            id="src-cdc-ver"
                            type="text"
                            required
                            value={formCdcExpectedVer}
                            onChange={(e) => setFormCdcExpectedVer(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="src-cdc-late"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Ngưỡng đánh dấu sự kiện trễ (giây)
                          </label>
                          <input
                            id="src-cdc-late"
                            type="number"
                            min={60}
                            max={2592000}
                            value={formCdcMaxLateness}
                            onChange={(e) => setFormCdcMaxLateness(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface tabular-nums"
                          />
                        </div>
                      </div>
                    </div>
                  ) : null}

                  {formType !== "MANUAL_FILE" ? (
                    <div className="space-y-3 rounded-xl border border-border bg-neutral/40 p-4">
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        <div>
                          <label
                            htmlFor="src-secret"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            {formType === "WEBHOOK_INTAKE" ||
                            formType === "CDC_EVENT_INTAKE"
                              ? editingSource
                                ? "Khóa bí mật ký xác thực mới (bỏ trống để giữ nguyên)"
                                : "Khóa bí mật ký xác thực (tối thiểu 16 ký tự) *"
                              : isDatabaseConnectorType(formType)
                                ? editingSource
                                  ? "Mật khẩu tài khoản chỉ đọc mới (bỏ trống để giữ nguyên)"
                                  : "Mật khẩu tài khoản chỉ đọc (mã hóa phía máy chủ)"
                                : editingSource
                                  ? "Mã xác thực mới (bỏ trống để giữ nguyên)"
                                  : "Mã xác thực kết nối (lưu mã hóa phía máy chủ)"}
                          </label>
                          <input
                            id="src-secret"
                            type="password"
                            autoComplete="new-password"
                            required={
                              (formType === "WEBHOOK_INTAKE" ||
                                formType === "CDC_EVENT_INTAKE") &&
                              !editingSource
                            }
                            minLength={
                              (formType === "WEBHOOK_INTAKE" ||
                                formType === "CDC_EVENT_INTAKE") &&
                              formSecret.length > 0
                                ? 16
                                : undefined
                            }
                            value={formSecret}
                            onChange={(e) => setFormSecret(e.target.value)}
                            placeholder={
                              editingSource?.secret_configured &&
                              editingSource.secret_mask
                                ? `Đã cấu hình (${editingSource.secret_mask})`
                                : "Nhập thông tin bí mật kết nối"
                            }
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                          />
                        </div>

                        <div>
                          <label
                            htmlFor="src-sla-sec"
                            className="mb-1.5 block text-xs font-medium text-on-surface"
                          >
                            Ngưỡng độ trễ mục tiêu (giây)
                          </label>
                          <input
                            id="src-sla-sec"
                            type="number"
                            min={60}
                            max={604800}
                            value={formSlaSeconds}
                            onChange={(e) => setFormSlaSeconds(e.target.value)}
                            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface tabular-nums"
                          />
                        </div>
                      </div>

                      <div>
                        <p className="mb-2 text-xs font-medium text-on-surface">
                          Ánh xạ tên cột từ hệ thống ngoài (bỏ trống nếu trùng tên chuẩn)
                        </p>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                          {DEFAULT_CANONICAL_FIELDS.map((field) => (
                            <div key={field.targetKey}>
                              <label
                                htmlFor={`map-${field.targetKey}`}
                                className="mb-1 block text-[11px] text-text-secondary"
                              >
                                {field.label}
                              </label>
                              <input
                                id={`map-${field.targetKey}`}
                                type="text"
                                value={formFieldSources[field.targetKey] ?? ""}
                                onChange={(e) =>
                                  setFormFieldSources((prev) => ({
                                    ...prev,
                                    [field.targetKey]: e.target.value,
                                  }))
                                }
                                placeholder={field.placeholder}
                                className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                              />
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  ) : null}

                  <div className="flex flex-wrap items-center justify-end gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setFormOpen(false);
                        resetFormToCreate();
                      }}
                    >
                      Hủy
                    </Button>
                    <Button type="submit" size="sm" disabled={isSavingSource}>
                      {isSavingSource ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>
                        {editingSource ? "Lưu thay đổi" : "Tạo nguồn kết nối"}
                      </span>
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {sources.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-10 text-center">
                <Link2
                  className="h-9 w-9 text-text-muted"
                  strokeWidth={1.6}
                  aria-hidden="true"
                />
                <p className="mt-3 text-sm font-semibold text-on-surface">
                  Chưa có nguồn kết nối ngoài nào được cấu hình
                </p>
                <p className="mt-1 max-w-md text-xs leading-relaxed text-text-secondary">
                  Bạn có thể thêm kết nối cơ sở dữ liệu chỉ đọc, đầu nối POS/ERP
                  hoặc điểm tiếp nhận sự kiện biến động có chữ ký xác thực để đồng
                  bộ đơn hàng mới vào hệ thống.
                </p>
                {canManageSources ? (
                  <Button size="sm" className="mt-4" onClick={openCreateForm}>
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thêm nguồn kết nối đầu tiên</span>
                  </Button>
                ) : null}
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {sources.map((src) => {
                const statusMeta = SOURCE_STATUS_META[src.status];
                const isBusy = busySourceId === src.source_id;
                const probe = probeResults[src.source_id];
                const win = syncWindows[src.source_id] ?? { start: "", end: "" };
                const canPull = isPullConnectorType(src.connector_type);

                return (
                  <Card
                    key={src.source_id}
                    data-testid={`source-card-${src.source_id}`}
                  >
                    <CardHeader className="pb-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <CardTitle className="text-base">{src.name}</CardTitle>
                          <CardDescription className="mt-0.5">
                            {CONNECTOR_TYPE_LABELS_VI[src.connector_type]}
                            {src.location_name
                              ? ` · Chi nhánh: ${src.location_name}`
                              : " · Toàn hệ thống"}
                          </CardDescription>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {src.schema_drift_blocked ? (
                            <Badge variant="danger">Khóa do đổi cột</Badge>
                          ) : null}
                          <Badge variant={statusMeta.variant}>
                            {statusMeta.label}
                          </Badge>
                        </div>
                      </div>
                    </CardHeader>

                    <CardContent className="space-y-3 text-xs">
                      {src.description ? (
                        <p className="text-text-secondary">{src.description}</p>
                      ) : null}

                      <div className="grid grid-cols-2 gap-2.5 rounded-lg border border-border bg-neutral/50 p-3">
                        <div>
                          <span className="text-text-muted">Chế độ đồng bộ</span>
                          <p className="mt-0.5 font-medium text-on-surface">
                            {SYNC_MODE_LABELS_VI[src.sync_mode]}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-muted">Khóa bảo mật</span>
                          <p className="mt-0.5 font-medium text-on-surface">
                            {src.secret_configured && src.secret_mask
                              ? src.secret_mask
                              : "Không sử dụng"}
                          </p>
                        </div>
                        {src.database_config ? (
                          <div className="col-span-2">
                            <span className="text-text-muted">
                              Phạm vi bảng chỉ đọc được cấp
                            </span>
                            <p className="mt-0.5 truncate font-mono text-on-surface">
                              {src.database_config.host}:{src.database_config.port}/
                              {src.database_config.database_name} ·{" "}
                              {src.database_config.allowed_schema}.
                              {src.database_config.source_table}
                            </p>
                          </div>
                        ) : null}
                        {src.rest_config || src.pos_erp_config ? (
                          <div className="col-span-2">
                            <span className="text-text-muted">
                              Địa chỉ kết nối đọc
                            </span>
                            <p className="mt-0.5 truncate font-mono text-on-surface">
                              {(src.rest_config ?? src.pos_erp_config)!.base_url}
                              {(src.rest_config ?? src.pos_erp_config)!.endpoint_path}
                            </p>
                          </div>
                        ) : null}
                        <div>
                          <span className="text-text-muted">Độ trễ thực đo</span>
                          <p className="mt-0.5 font-medium text-on-surface tabular-nums">
                            {formatObservedLatencyVi(src.observed_latency_ms)}
                            {src.observed_lag_seconds !== null
                              ? ` · Trễ ${formatObservedLagVi(src.observed_lag_seconds)}`
                              : ""}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-muted">Đã đồng bộ</span>
                          <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                            {formatNumberVi(src.total_synced_records)} đơn hàng
                            {src.pending_dead_letters_count > 0
                              ? ` · ${formatNumberVi(src.pending_dead_letters_count)} chờ xử lý`
                              : ""}
                          </p>
                        </div>
                      </div>

                      {src.last_sync_at ? (
                        <p className="text-text-secondary tabular-nums">
                          Đồng bộ gần nhất:{" "}
                          <strong className="text-on-surface">
                            {formatDateTimeVi(src.last_sync_at)}
                          </strong>
                        </p>
                      ) : (
                        <p className="text-text-muted">
                          Chưa có lượt đồng bộ nào được thực hiện.
                        </p>
                      )}

                      {src.last_error_message ? (
                        <div
                          role="alert"
                          className="rounded-lg border border-danger-border bg-danger-bg/60 px-3 py-2 text-danger-text"
                        >
                          {formatUserFacingError(
                            { message: src.last_error_message },
                            "Lần chạy gần nhất gặp sự cố kết nối hoặc dữ liệu.",
                          )}
                        </div>
                      ) : null}

                      {probe ? (
                        <div
                          className={cn(
                            "rounded-lg border px-3 py-2",
                            probe.ok
                              ? "border-success-border bg-success-bg/60 text-success-text"
                              : "border-warning-border bg-warning-bg text-warning-text",
                          )}
                        >
                          <p className="font-semibold">
                            Kết nối sẵn sàng · Phát hiện{" "}
                            {formatNumberVi(probe.records_detected)} bản ghi
                            {probe.observed_latency_ms
                              ? ` (${formatObservedLatencyVi(probe.observed_latency_ms)})`
                              : ""}
                          </p>
                        </div>
                      ) : null}

                      {canManageSources && canPull ? (
                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <div>
                            <label
                              htmlFor={`win-start-${src.source_id}`}
                              className="mb-1 block text-[11px] text-text-muted"
                            >
                              Từ ngày (tùy chọn)
                            </label>
                            <input
                              id={`win-start-${src.source_id}`}
                              type="date"
                              value={win.start}
                              onChange={(e) =>
                                setSyncWindows((prev) => ({
                                  ...prev,
                                  [src.source_id]: {
                                    ...win,
                                    start: e.target.value,
                                  },
                                }))
                              }
                              className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface"
                            />
                          </div>
                          <div>
                            <label
                              htmlFor={`win-end-${src.source_id}`}
                              className="mb-1 block text-[11px] text-text-muted"
                            >
                              Đến ngày (tùy chọn)
                            </label>
                            <input
                              id={`win-end-${src.source_id}`}
                              type="date"
                              value={win.end}
                              onChange={(e) =>
                                setSyncWindows((prev) => ({
                                  ...prev,
                                  [src.source_id]: {
                                    ...win,
                                    end: e.target.value,
                                  },
                                }))
                              }
                              className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface"
                            />
                          </div>
                        </div>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setSelectedSourceId(src.source_id);
                            setActiveTab("governance");
                          }}
                        >
                          <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Quản trị &amp; đối soát</span>
                        </Button>

                        {canManageSources && canPull ? (
                          <>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleTestConnection(src)}
                            >
                              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Kiểm tra kết nối</span>
                            </Button>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleDiscoverQuick(src)}
                            >
                              <SearchCheck
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Khảo sát cột</span>
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              disabled={
                                isBusy ||
                                src.status === "PAUSED" ||
                                src.schema_drift_blocked
                              }
                              onClick={() => void handleTriggerSync(src)}
                            >
                              {isBusy ? (
                                <Loader2
                                  className="h-3.5 w-3.5 animate-spin"
                                  aria-hidden="true"
                                />
                              ) : (
                                <RefreshCw
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                              )}
                              <span>Đồng bộ ngay</span>
                            </Button>
                          </>
                        ) : null}

                        {canManageSources ? (
                          <>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => openEditForm(src)}
                            >
                              <Wrench className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Chỉnh sửa</span>
                            </Button>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleToggleStatus(src)}
                            >
                              {src.status === "PAUSED" ? (
                                <>
                                  <PlayCircle
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Kích hoạt lại</span>
                                </>
                              ) : (
                                <>
                                  <PauseCircle
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Tạm dừng</span>
                                </>
                              )}
                            </Button>
                          </>
                        ) : null}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Lịch sử đồng bộ gần đây</CardTitle>
              <CardDescription>
                Dấu mốc tăng dần chỉ được cập nhật khi giao dịch ghi nhận đơn hàng
                mới hoàn tất an toàn.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {recentRuns.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-6 text-center text-xs text-text-muted">
                  Chưa có lượt đồng bộ, kéo bù hoặc khảo sát nào được ghi nhận.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">Nguồn</th>
                        <th className="py-2 pr-3 font-medium">Kiểu chạy</th>
                        <th className="py-2 pr-3 font-medium">Đọc / Lưu / Trùng</th>
                        <th className="py-2 pr-3 font-medium">Độ trễ thực đo</th>
                        <th className="py-2 pr-3 font-medium">Thời điểm</th>
                        <th className="py-2 font-medium">Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {recentRuns.map((run) => (
                        <tr key={run.run_id}>
                          <td className="py-2.5 pr-3 font-medium text-on-surface">
                            {run.source_name}
                          </td>
                          <td className="py-2.5 pr-3 text-text-secondary">
                            {TRIGGER_LABELS_VI[run.trigger_type] ?? run.trigger_type}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-on-surface">
                            {formatNumberVi(run.records_fetched)} /{" "}
                            {formatNumberVi(run.records_committed)} /{" "}
                            {formatNumberVi(run.skipped_duplicates)}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                            {formatObservedLatencyVi(run.duration_ms)}
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                            {formatDateTimeVi(run.started_at)}
                          </td>
                          <td className="py-2.5">
                            <Badge
                              variant={
                                run.status === "SUCCEEDED"
                                  ? "success"
                                  : run.status === "FAILED"
                                    ? "danger"
                                    : "default"
                              }
                            >
                              {run.status === "SUCCEEDED"
                                ? "Thành công"
                                : run.status === "FAILED"
                                  ? "Thất bại"
                                  : "Đang chạy"}
                            </Badge>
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
      ) : activeTab === "governance" ? (
        <div className="space-y-4">
          {sources.length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-xs text-text-secondary">
                Chưa có nguồn kết nối nào để theo dõi dấu mốc, biến động cột hay
                đối soát số liệu.
              </CardContent>
            </Card>
          ) : (
            <>
              <Card>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3.5">
                  <label
                    htmlFor="gov-source-select"
                    className="text-xs font-semibold text-on-surface"
                  >
                    Chọn nguồn dữ liệu để quản trị &amp; đối soát:
                  </label>
                  <select
                    id="gov-source-select"
                    value={selectedSource?.source_id ?? ""}
                    onChange={(e) => setSelectedSourceId(e.target.value)}
                    className="h-9 min-w-[260px] rounded-lg border border-border bg-surface px-3 text-xs text-on-surface"
                  >
                    {sources.map((s) => (
                      <option key={s.source_id} value={s.source_id}>
                        {s.name} ({CONNECTOR_TYPE_LABELS_VI[s.connector_type]})
                      </option>
                    ))}
                  </select>
                </CardContent>
              </Card>
              {selectedSource ? (
                <SourceGovernancePanel
                  source={selectedSource}
                  canManageSources={canManageSources}
                  onRefreshParent={() => loadAll()}
                />
              ) : null}
            </>
          )}
        </div>
      ) : activeTab === "keys" ? (
        <div className="space-y-6">
          {revealedKey ? (
            <Card className="border-success-border bg-success-bg/40">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-success-text">
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                  <span>Khóa kết nối vừa phát hành (chỉ hiển thị một lần)</span>
                </CardTitle>
                <CardDescription>
                  Hệ thống chỉ lưu giá trị băm một chiều. Sau khi đóng khung này,
                  bạn sẽ không thể xem lại chuỗi khóa đầy đủ.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-col gap-2 rounded-lg border border-success-border bg-surface p-3 sm:flex-row sm:items-center sm:justify-between">
                  <code className="break-all font-mono text-xs text-on-surface">
                    {revealedKey.plaintext_key}
                  </code>
                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void handleCopyPlaintextKey()}
                    >
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{copiedKey ? "Đã sao chép" : "Sao chép khóa"}</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setRevealedKey(null)}
                    >
                      Đã lưu an toàn
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ) : null}

          {canManageSources ? (
            <Card>
              <CardHeader>
                <CardTitle>Tạo khóa kết nối theo phạm vi</CardTitle>
                <CardDescription>
                  Cấp quyền tối thiểu cho hệ thống ngoài khi đẩy đơn hàng, gửi sự
                  kiện biến động hoặc đọc trạng thái đồng bộ.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form className="space-y-4" onSubmit={handleCreateApiKey}>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <label
                        htmlFor="key-name"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Tên khóa kết nối *
                      </label>
                      <input
                        id="key-name"
                        type="text"
                        required
                        minLength={2}
                        maxLength={120}
                        value={keyName}
                        onChange={(e) => setKeyName(e.target.value)}
                        placeholder="Ví dụ: Khóa đẩy sự kiện cửa hàng trung tâm"
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="key-location"
                        className="mb-1.5 block text-xs font-medium text-on-surface"
                      >
                        Giới hạn chi nhánh (tùy chọn)
                      </label>
                      <select
                        id="key-location"
                        value={keyLocationId}
                        onChange={(e) => setKeyLocationId(e.target.value)}
                        className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface"
                      >
                        <option value="">Toàn hệ thống</option>
                        {orgLocations.map((loc) => (
                          <option key={loc.location_id} value={loc.location_id}>
                            {loc.location_name} ({loc.location_code})
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <p className="mb-2 text-xs font-medium text-on-surface">
                      Phạm vi quyền áp dụng
                    </p>
                    <div className="flex flex-wrap gap-3">
                      {(
                        [
                          "sources:webhook_ingest",
                          "sources:cdc_ingest",
                          "sources:read",
                        ] as ApiKeyScope[]
                      ).map((scope) => (
                        <label
                          key={scope}
                          className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-neutral/40 px-3 py-2 text-xs text-on-surface"
                        >
                          <input
                            type="checkbox"
                            checked={keyScopes.includes(scope)}
                            onChange={() => handleToggleKeyScope(scope)}
                            className="h-4 w-4 rounded border-border text-primary"
                          />
                          <span>{API_KEY_SCOPE_LABELS_VI[scope]}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="flex justify-end">
                    <Button type="submit" size="sm" disabled={isCreatingKey}>
                      {isCreatingKey ? (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Phát hành khóa kết nối</span>
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Danh sách khóa đã phát hành</CardTitle>
              <CardDescription>
                Quản lý tiền tố nhận diện, phạm vi và thu hồi ngay khi không còn
                sử dụng.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {apiKeys.length === 0 ? (
                <p className="rounded-lg border border-dashed border-border bg-neutral/50 py-6 text-center text-xs text-text-muted">
                  Chưa có khóa kết nối nào được tạo.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="py-2 pr-3 font-medium">Tên khóa</th>
                        <th className="py-2 pr-3 font-medium">Tiền tố</th>
                        <th className="py-2 pr-3 font-medium">Phạm vi</th>
                        <th className="py-2 pr-3 font-medium">Trạng thái</th>
                        <th className="py-2 pr-3 font-medium">Lần dùng cuối</th>
                        {canManageSources ? (
                          <th className="py-2 text-right font-medium">Thao tác</th>
                        ) : null}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {apiKeys.map((item) => (
                        <tr key={item.key_id}>
                          <td className="py-2.5 pr-3 font-medium text-on-surface">
                            {item.name}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-text-secondary">
                            {item.key_prefix}•••
                          </td>
                          <td className="py-2.5 pr-3 text-text-secondary">
                            {item.scopes
                              .map((sc) => API_KEY_SCOPE_LABELS_VI[sc] ?? sc)
                              .join("; ")}
                          </td>
                          <td className="py-2.5 pr-3">
                            <Badge variant={item.is_active ? "success" : "neutral"}>
                              {item.is_active ? "Đang hiệu lực" : "Đã thu hồi"}
                            </Badge>
                          </td>
                          <td className="py-2.5 pr-3 tabular-nums text-text-secondary">
                            {item.last_used_at
                              ? formatDateTimeVi(item.last_used_at)
                              : "Chưa sử dụng"}
                          </td>
                          {canManageSources ? (
                            <td className="py-2.5 text-right">
                              {item.is_active ? (
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  disabled={revokingKeyId === item.key_id}
                                  onClick={() => void handleRevokeApiKey(item)}
                                >
                                  <Trash2
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                  <span>Thu hồi</span>
                                </Button>
                              ) : (
                                <span className="text-[11px] text-text-muted">
                                  Đã thu hồi
                                </span>
                              )}
                            </td>
                          ) : null}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {catalog.map((entry) => {
            const copy = CATALOG_COPY_VI[entry.connector_type];
            const isReady = entry.status === "READY";
            const isDriverMissing = entry.status === "OPTIONAL_DRIVER_MISSING";
            return (
              <Card key={entry.connector_type}>
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <CardTitle className="text-sm">
                      {copy?.title ?? sanitizeBusinessNote(entry.title)}
                    </CardTitle>
                    <Badge
                      variant={
                        isReady ? "success" : isDriverMissing ? "warning" : "neutral"
                      }
                    >
                      {isReady
                        ? "Sẵn sàng sử dụng"
                        : isDriverMissing
                          ? "Chưa cài trình điều khiển"
                          : "Theo lộ trình"}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5 text-xs text-text-secondary">
                  <p className="leading-relaxed">
                    {copy?.description ?? sanitizeBusinessNote(entry.description)}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    <Badge variant="neutral">
                      {SYNC_MODE_LABELS_VI[entry.sync_mode]}
                    </Badge>
                    {entry.read_only_enforced ? (
                      <Badge variant="teal">Khóa chỉ đọc</Badge>
                    ) : null}
                    {entry.supports_schema_discovery ? (
                      <Badge variant="default">Khảo sát cấu trúc cột</Badge>
                    ) : null}
                    {entry.supports_backfill ? (
                      <Badge variant="default">Kéo bù kỳ cũ</Badge>
                    ) : null}
                    {entry.supports_cdc ? (
                      <Badge variant="teal">Chống trùng sự kiện</Badge>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
