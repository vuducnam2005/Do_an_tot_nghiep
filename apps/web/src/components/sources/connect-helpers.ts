import type {
  ApiKeyScope,
  CdcEventStatus,
  CdcOperationType,
  ConnectorType,
  DatabaseTlsMode,
  DeadLetterStage,
  DeadLetterStatus,
  ReconciliationStatus,
  SchemaDriftPolicy,
  SchemaDriftStatus,
  SourcesOverviewSummaryResponse,
  SyncModeType,
  SyncTriggerType,
} from "@/types/sources";

export const PULL_CONNECTOR_TYPE_SET: ReadonlySet<ConnectorType> = new Set([
  "REST_API_READ",
  "POSTGRES_READ",
  "MYSQL_READ",
  "SQLSERVER_READ",
  "POS_HTTP_READ",
  "ERP_HTTP_READ",
]);

export const DB_CONNECTOR_TYPE_SET: ReadonlySet<ConnectorType> = new Set([
  "POSTGRES_READ",
  "MYSQL_READ",
  "SQLSERVER_READ",
]);

export const POS_ERP_CONNECTOR_TYPE_SET: ReadonlySet<ConnectorType> = new Set([
  "POS_HTTP_READ",
  "ERP_HTTP_READ",
]);

export function isPullConnectorType(type: ConnectorType): boolean {
  return PULL_CONNECTOR_TYPE_SET.has(type);
}

export function isDatabaseConnectorType(type: ConnectorType): boolean {
  return DB_CONNECTOR_TYPE_SET.has(type);
}

export function isPosErpConnectorType(type: ConnectorType): boolean {
  return POS_ERP_CONNECTOR_TYPE_SET.has(type);
}

export const CONNECTOR_TYPE_LABELS_VI: Readonly<Record<ConnectorType, string>> = {
  MANUAL_FILE: "Nguồn tệp bảng tính thủ công",
  REST_API_READ: "Kết nối trực tuyến (chỉ đọc)",
  POSTGRES_READ: "Cơ sở dữ liệu PG (đọc tăng dần)",
  MYSQL_READ: "Cơ sở dữ liệu MySQL (đọc tăng dần)",
  SQLSERVER_READ: "Cơ sở dữ liệu SQL Server (đọc tăng dần)",
  POS_HTTP_READ: "Phần mềm bán hàng tại quầy (POS)",
  ERP_HTTP_READ: "Hệ thống kế toán & quản trị (ERP)",
  WEBHOOK_INTAKE: "Điểm nhận đẩy tự động có chữ ký",
  CDC_EVENT_INTAKE: "Luồng biến động dữ liệu trực tiếp",
};

export const SYNC_MODE_LABELS_VI: Readonly<Record<SyncModeType, string>> = {
  MANUAL_BATCH: "Nhập tệp thủ công",
  BATCH_INCREMENTAL: "Đồng bộ tăng dần theo lô",
  EVENT_DRIVEN_WEBHOOK: "Đẩy sự kiện có chữ ký",
  CDC_EVENT_INTAKE: "Tiếp nhận biến động trực tiếp",
};

export const TRIGGER_LABELS_VI: Readonly<Record<SyncTriggerType, string>> = {
  MANUAL: "Đồng bộ chủ động",
  TEST_CONNECTION: "Kiểm tra kết nối",
  WEBHOOK: "Nhận đẩy tự động",
  SCHEDULED: "Chạy theo lịch định kỳ",
  BACKFILL: "Kéo bù kỳ cũ",
  CDC: "Tiếp nhận biến động",
  REPLAY: "Phát lại bản ghi lỗi",
  DISCOVERY: "Khảo sát cấu trúc cột",
};

export const SCHEMA_DRIFT_POLICY_LABELS_VI: Readonly<
  Record<SchemaDriftPolicy, string>
> = {
  ALLOW_ADDITIVE: "Cho phép thêm cột mới",
  WARN_ON_DRIFT: "Cảnh báo khi lệch cấu trúc",
  BLOCK_ON_BREAKING: "Tạm khóa khi mất hoặc đổi kiểu cột",
};

export const SCHEMA_DRIFT_STATUS_META_VI: Readonly<
  Record<
    SchemaDriftStatus,
    { label: string; variant: "success" | "warning" | "danger" | "neutral" }
  >
> = {
  INITIAL: { label: "Ảnh chụp ban đầu", variant: "neutral" },
  UNCHANGED: { label: "Cấu trúc ổn định", variant: "success" },
  ADDITIVE: { label: "Có cột bổ sung", variant: "warning" },
  BREAKING: { label: "Biến động cấu trúc lớn", variant: "danger" },
};

export const TLS_MODE_LABELS_VI: Readonly<Record<DatabaseTlsMode, string>> = {
  REQUIRE: "Bắt buộc mã hóa TLS",
  VERIFY_CA: "Xác thực chứng chỉ máy chủ (CA)",
  VERIFY_FULL: "Xác thực đầy đủ tên miền & chứng chỉ",
  PREFER_DEV_LOOPBACK: "Nội bộ kiểm thử (chỉ môi trường phát triển)",
};

export const API_KEY_SCOPE_LABELS_VI: Readonly<Record<ApiKeyScope, string>> = {
  "sources:webhook_ingest": "Gửi dữ liệu qua điểm nhận ký xác thực",
  "sources:cdc_ingest": "Gửi sự kiện biến động dữ liệu",
  "sources:read": "Đọc danh sách nguồn và lịch sử đồng bộ",
};

export const CDC_OPERATION_LABELS_VI: Readonly<Record<CdcOperationType, string>> = {
  INSERT: "Thêm mới",
  UPDATE: "Cập nhật",
  UPSERT: "Thêm hoặc cập nhật",
  DELETE: "Yêu cầu xóa",
  SNAPSHOT: "Ảnh chụp khởi tạo",
};

export const CDC_EVENT_STATUS_META_VI: Readonly<
  Record<
    CdcEventStatus,
    { label: string; variant: "success" | "warning" | "danger" | "neutral" }
  >
> = {
  COMMITTED: { label: "Đã ghi nhận", variant: "success" },
  DUPLICATE_IGNORED: { label: "Bỏ qua trùng lặp", variant: "neutral" },
  QUARANTINED: { label: "Đã cách ly đối soát", variant: "warning" },
  DEAD_LETTERED: { label: "Chờ xử lý lại", variant: "danger" },
  REPLAYED: { label: "Đã phát lại thành công", variant: "success" },
};

export const DLQ_STAGE_LABELS_VI: Readonly<Record<DeadLetterStage, string>> = {
  VALIDATION: "Lỗi định dạng dữ liệu",
  SCHEMA_DRIFT: "Lệch cấu trúc bảng nguồn",
  LATE_ARRIVAL: "Dữ liệu đến trễ kỳ đã khóa",
  CONFLICT: "Xung đột đơn hàng đã lưu",
  TOMBSTONE: "Cách ly yêu cầu xóa lịch sử",
  COMMIT: "Lỗi ghi nhận giao dịch",
};

export const DLQ_STATUS_META_VI: Readonly<
  Record<
    DeadLetterStatus,
    { label: string; variant: "success" | "warning" | "danger" | "neutral" }
  >
> = {
  PENDING: { label: "Chờ xử lý", variant: "warning" },
  REPLAYED: { label: "Đã phát lại", variant: "success" },
  DISMISSED: { label: "Đã đóng đối soát", variant: "neutral" },
};

export const RECONCILIATION_STATUS_META_VI: Readonly<
  Record<
    ReconciliationStatus,
    { label: string; variant: "success" | "warning" | "danger" }
  >
> = {
  MATCHED: { label: "Khớp hoàn toàn", variant: "success" },
  DISCREPANCY_FOUND: { label: "Có chênh lệch cần kiểm tra", variant: "warning" },
  SOURCE_UNAVAILABLE: { label: "Không kết nối được nguồn", variant: "danger" },
};

export const POS_PROFILE_OPTIONS: ReadonlyArray<{
  code: string;
  label: string;
  defaultEndpoint: string;
  defaultItemsPath: string;
  defaultLinesPath: string;
}> = [
  {
    code: "KIOTVIET_V1",
    label: "Hồ sơ KiotViet chuẩn (hóa đơn & dòng chi tiết)",
    defaultEndpoint: "/invoices",
    defaultItemsPath: "data",
    defaultLinesPath: "invoiceDetails",
  },
  {
    code: "SAPO_POS_V1",
    label: "Hồ sơ Sapo POS chuẩn (đơn hàng tại quầy)",
    defaultEndpoint: "/orders",
    defaultItemsPath: "orders",
    defaultLinesPath: "order_line_items",
  },
  {
    code: "HARAVAN_POS_V1",
    label: "Hồ sơ Haravan chuẩn (đơn hàng đa kênh)",
    defaultEndpoint: "/orders",
    defaultItemsPath: "orders",
    defaultLinesPath: "line_items",
  },
  {
    code: "GENERIC_POS_V1",
    label: "Hồ sơ POS tùy chỉnh theo cấu trúc chuẩn",
    defaultEndpoint: "/orders",
    defaultItemsPath: "items",
    defaultLinesPath: "lines",
  },
];

export const ERP_PROFILE_OPTIONS: ReadonlyArray<{
  code: string;
  label: string;
  defaultEndpoint: string;
  defaultItemsPath: string;
  defaultLinesPath: string;
}> = [
  {
    code: "MISA_AMIS_V1",
    label: "Hồ sơ MISA AMIS chuẩn (chứng từ bán hàng)",
    defaultEndpoint: "/sales-vouchers",
    defaultItemsPath: "data",
    defaultLinesPath: "document_lines",
  },
  {
    code: "ODOO_REST_V1",
    label: "Hồ sơ Odoo chuẩn (đơn bán & chi tiết dòng)",
    defaultEndpoint: "/sale-orders",
    defaultItemsPath: "records",
    defaultLinesPath: "order_line",
  },
  {
    code: "SAP_ODATA_READ_V1",
    label: "Hồ sơ SAP chuẩn (chứng từ bán hàng chỉ đọc)",
    defaultEndpoint: "/sales-documents",
    defaultItemsPath: "value",
    defaultLinesPath: "ToItems",
  },
  {
    code: "GENERIC_ERP_V1",
    label: "Hồ sơ ERP tùy chỉnh theo cấu trúc chuẩn",
    defaultEndpoint: "/documents",
    defaultItemsPath: "items",
    defaultLinesPath: "lines",
  },
];

export function defaultPortForDatabaseType(type: ConnectorType): number {
  if (type === "MYSQL_READ") {
    return 3306;
  }
  if (type === "SQLSERVER_READ") {
    return 1433;
  }
  return 5432;
}

export function defaultSchemaForDatabaseType(type: ConnectorType): string {
  if (type === "SQLSERVER_READ") {
    return "dbo";
  }
  if (type === "MYSQL_READ") {
    return "retail_pos";
  }
  return "public";
}

export function formatObservedLatencyVi(ms: number | null | undefined): string {
  if (typeof ms !== "number" || Number.isNaN(ms) || ms < 0) {
    return "Chưa có phép đo";
  }
  if (ms < 1000) {
    return `${Math.round(ms)} ms`;
  }
  return `${(ms / 1000).toFixed(2).replace(".", ",")} giây`;
}

export function formatObservedLagVi(seconds: number | null | undefined): string {
  if (typeof seconds !== "number" || Number.isNaN(seconds) || seconds < 0) {
    return "Chưa có phép đo";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)} giây`;
  }
  if (seconds < 3600) {
    return `${Math.round(seconds / 60)} phút`;
  }
  return `${(seconds / 3600).toFixed(1).replace(".", ",")} giờ`;
}

export function getOverviewSlaBadgeMeta(
  status: SourcesOverviewSummaryResponse["sla_status"],
): { label: string; variant: "success" | "warning" | "neutral" } {
  if (status === "WITHIN_SLA") {
    return { label: "Đạt mục tiêu độ trễ", variant: "success" };
  }
  if (status === "SLA_BREACHED") {
    return { label: "Vượt ngưỡng độ trễ", variant: "warning" };
  }
  return { label: "Chưa phát sinh phép đo", variant: "neutral" };
}
