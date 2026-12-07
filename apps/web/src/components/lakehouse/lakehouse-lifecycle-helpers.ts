import type {
  CancellationPolicyCode,
  CurrencyPolicyCode,
  DedupStrategyCode,
  LateArrivalModeCode,
  MigrationOperationType,
  MigrationRunStatus,
  SchemaCompatMode,
  SchemaCompatResult,
  SchemaEvolutionStatus,
  StorageProvisioningStatus,
} from "@/types/lakehouse";

export type BadgeTone = "success" | "warning" | "danger" | "default" | "neutral" | "teal";

export function formatStorageBytesVi(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${Math.round(bytes)} B`;
  }
  if (bytes < 1_048_576) {
    return `${(bytes / 1024).toFixed(1).replace(".", ",")} KB`;
  }
  return `${(bytes / 1_048_576).toFixed(2).replace(".", ",")} MB`;
}

export function getProvisioningStatusMetaVi(
  status: StorageProvisioningStatus,
): { label: string; variant: BadgeTone } {
  switch (status) {
    case "ACTIVE_LOCAL":
      return { label: "Đang chạy chế độ cục bộ", variant: "success" };
    case "READY_ISOLATED":
      return { label: "Sẵn sàng trên môi trường tách biệt", variant: "teal" };
    case "PREFLIGHT_BLOCKED":
      return { label: "Chưa đủ tiền điều kiện nâng cấp", variant: "warning" };
    default:
      return { label: "Chưa cấp phát hạ tầng", variant: "neutral" };
  }
}

export const DEDUP_STRATEGY_LABELS_VI: Readonly<Record<DedupStrategyCode, string>> = {
  STRICT_REJECT_DUPLICATE: "Từ chối nghiêm ngặt bản ghi trùng (đưa vào cách ly)",
  ORDER_PRODUCT_LAST_WRITE_WINS: "Ưu tiên bản cập nhật mới nhất theo mã đơn và mặt hàng",
};

export const CANCELLATION_POLICY_LABELS_VI: Readonly<Record<CancellationPolicyCode, string>> = {
  EXCLUDE_CANCELLED: "Loại trừ đơn đã hủy khỏi doanh thu thực bán",
  FLAG_SEPARATE_METRIC: "Gắn cờ tách riêng đơn hủy ở chỉ số đối chiếu",
};

export const CURRENCY_POLICY_LABELS_VI: Readonly<Record<CurrencyPolicyCode, string>> = {
  SINGLE_CURRENCY_VND: "Chuẩn hóa một đơn vị tiền tệ duy nhất (VND)",
  PRESERVE_SOURCE_CURRENCY: "Bảo toàn nguyên đơn vị tiền tệ của nguồn gốc",
};

export const LATE_ARRIVAL_MODE_LABELS_VI: Readonly<Record<LateArrivalModeCode, string>> = {
  WATERMARK_QUARANTINE: "Cách ly giao dịch đến muộn ngoài cửa sổ để kiểm duyệt",
  WATERMARK_REBUILD_SNAPSHOT: "Chấp nhận đến muộn và tái dựng phiên chụp phân tích",
};

export const SCHEMA_COMPAT_MODE_LABELS_VI: Readonly<Record<SchemaCompatMode, string>> = {
  BACKWARD_COMPATIBLE: "Tương thích ngược (cho phép thêm cột tùy chọn)",
  FULL_COMPATIBLE: "Tương thích hai chiều (đọc và ghi an toàn)",
  STRICT_NO_BREAKING: "Nghiêm ngặt (cấm mọi thay đổi phá vỡ)",
};

export function getSchemaCompatResultMetaVi(
  result: SchemaCompatResult,
): { label: string; variant: BadgeTone } {
  switch (result) {
    case "UNCHANGED":
      return { label: "Không đổi cấu trúc", variant: "neutral" };
    case "ADDITIVE_COMPATIBLE":
      return { label: "Mở rộng tương thích ngược", variant: "success" };
    case "BREAKING_INCOMPATIBLE":
      return { label: "Thay đổi phá vỡ — cần kế hoạch chuyển đổi", variant: "danger" };
  }
}

export function getSchemaEvolutionStatusMetaVi(
  status: SchemaEvolutionStatus,
): { label: string; variant: BadgeTone } {
  switch (status) {
    case "APPROVED":
      return { label: "Đã phê duyệt hiệu lực", variant: "success" };
    case "PROPOSED":
      return { label: "Đang chờ phê duyệt", variant: "warning" };
    case "REJECTED":
      return { label: "Đã từ chối", variant: "danger" };
    case "SUPERSEDED":
      return { label: "Đã thay thế bởi bản mới", variant: "neutral" };
  }
}

export const MIGRATION_OP_LABELS_VI: Readonly<Record<MigrationOperationType, string>> = {
  DUAL_WRITE_SHADOW_VERIFY: "Đối chiếu song song toàn vẹn số liệu cục bộ",
  BACKFILL_REBUILD_STAGING: "Tái dựng lát dữ liệu lịch sử tại vùng đệm cô lập",
  ICEBERG_TARGET_PREFLIGHT: "Kiểm tra tiền điều kiện nâng cấp bảng phân tán tách biệt",
  ROLLBACK_TO_LOCAL: "Hoàn nguyên an toàn về chế độ phân tích cục bộ",
};

export function getMigrationStatusMetaVi(
  status: MigrationRunStatus,
): { label: string; variant: BadgeTone } {
  switch (status) {
    case "SUCCEEDED":
      return { label: "Đạt kiểm chứng", variant: "success" };
    case "BLOCKED_INFRA_NOT_PROVISIONED":
      return { label: "Chặn — Hạ tầng chưa cấp phát", variant: "warning" };
    case "ROLLED_BACK":
      return { label: "Đã hoàn nguyên an toàn", variant: "teal" };
    default:
      return { label: "Thất bại", variant: "danger" };
  }
}

export function getRestoreStatusMetaVi(status: string): {
  label: string;
  variant: BadgeTone;
} {
  if (status === "PASSED") {
    return { label: "Khôi phục thử: Đạt kiểm chứng", variant: "success" };
  }
  if (status === "FAILED") {
    return { label: "Khôi phục thử: Chưa đạt", variant: "danger" };
  }
  return { label: "Chưa chạy khôi phục thử", variant: "neutral" };
}

export function mapToolDisplayNameVi(toolName: string): string {
  const key = toolName.toLowerCase();
  if (key.startsWith("duck")) {
    return "Động cơ truy vấn phân tích cục bộ";
  }
  if (key === "pyarrow") {
    return "Thư viện định dạng cột tốc độ cao";
  }
  if (key === "pandas") {
    return "Bộ xử lý khung dữ liệu kiểm định";
  }
  if (key === "sqlalchemy") {
    return "Lớp quản trị kết nối sổ giao dịch";
  }
  if (key === "psycopg") {
    return "Trình kết nối cơ sở dữ liệu vận hành";
  }
  if (key === "pyiceberg") {
    return "Trình điều khiển bảng phân tán (tùy chọn)";
  }
  if (key === "s3fs") {
    return "Trình kết nối kho đối tượng S3 (tùy chọn)";
  }
  if (key === "boto3") {
    return "Bộ thư viện kho đối tượng đám mây (tùy chọn)";
  }
  return toolName;
}

export function formatMissingPrerequisiteVi(code: string): string {
  if (code.startsWith("MISSING_DRIVER:pyiceberg")) {
    return "Chưa cài trình điều khiển bảng phân tán phiên bản ghim 0.8.1";
  }
  if (code.startsWith("MISSING_DRIVER:s3fs")) {
    return "Chưa cài trình kết nối kho lưu trữ đối tượng S3/MinIO";
  }
  if (code.endsWith(":iceberg")) {
    return "Chưa cài phần mở rộng đọc bảng phân tán trong động cơ truy vấn";
  }
  if (code.endsWith(":httpfs")) {
    return "Chưa cài phần mở rộng truyền tải tệp từ xa trong động cơ truy vấn";
  }
  if (code.startsWith("MISSING_CONFIG:isolated_catalog_uri")) {
    return "Chưa khai báo địa chỉ danh mục bảng tách biệt";
  }
  if (code.startsWith("MISSING_CONFIG:isolated_warehouse_uri")) {
    return "Chưa khai báo đường dẫn kho đối tượng tách biệt";
  }
  if (code.startsWith("INFRA_NOT_PROVISIONED")) {
    return "Hạ tầng kho đối tượng & danh mục tách biệt chưa được cấp phát trực tuyến";
  }
  return code;
}
