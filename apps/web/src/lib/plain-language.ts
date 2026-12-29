
// "Gold", "Silver" and "Model" are also product names, so they only count next to a data word.
const LAYER = "(?:Gold|Silver|Bronze)";
const LAYER_BEFORE = "(?:tầng|lớp|bảng|tệp|dữ liệu|bản chụp|snapshot|dataset)";
const LAYER_AFTER = "(?:snapshot|layer|dataset|run|parquet|table)";
const DATA_LAYER_PATTERN = new RegExp(
  `${LAYER_BEFORE}\\s+${LAYER}(?![\\p{L}\\p{N}])|\\b${LAYER}\\s+${LAYER_AFTER}\\b`,
  "iu",
);
const BANNED_UI_MESSAGE_PATTERN =
  /Grounded\s*AI|Backend|FastAPI|Python|\bNode(?:\.js)?\b|Next\.js|\bSDK\b|\bGateway\b|\bprompt\b|\bJSON\b|\bschema\b|\bendpoint\b|\broute\b|\brequest\b|\bresponse\b|DuckDB|Parquet|Lakehouse|pipeline|manifest|lineage|source_layer|classification|namespace|\bKPI\b|\bSKU\b|\bAOV\b|order_id|product_id|DEMO_SYNTHETIC_DATA|REAL_DATA|EXTERNAL_RESEARCH_DATA|\bAPI\b|\bdemo\b|giả lập|dữ liệu mẫu|\bsynthetic\b|\bmock\b|PostgreSQL|Argon2|\bHTTP\s*\d{3}\b|\b503\b|AI_PROVIDER_ERROR|SOURCE_MISMATCH|AUTHENTICATION_REQUIRED|LAKEHOUSE_NOT_READY|BACKEND_UNREACHABLE/i;

export const DEFAULT_USER_ERROR_MESSAGE =
  "Không thể tải dữ liệu. Vui lòng thử lại.";

export function containsTechnicalTerms(text: string): boolean {
  return BANNED_UI_MESSAGE_PATTERN.test(text) || DATA_LAYER_PATTERN.test(text);
}

export function formatUserFacingError(
  error: unknown,
  fallbackMessage = DEFAULT_USER_ERROR_MESSAGE,
): string {
  if (typeof error === "object" && error !== null) {
    const record = error as {
      isNetworkError?: unknown;
      errorCode?: unknown;
      message?: unknown;
      status?: unknown;
    };

    if (
      record.isNetworkError === true ||
      record.errorCode === "BACKEND_UNREACHABLE" ||
      record.errorCode === "GATEWAY_TIMEOUT" ||
      record.errorCode === "BFF_CONFIG_ERROR" ||
      record.errorCode === "INVALID_UPSTREAM_RESPONSE" ||
      record.errorCode === "LAKEHOUSE_NOT_READY" ||
      record.errorCode === "DATABASE_UNAVAILABLE" ||
      record.errorCode === "AUTH_NOT_CONFIGURED"
    ) {
      return fallbackMessage;
    }

    if (typeof record.message === "string") {
      // Input errors start with the field path, such as "body.new_password: ".
      const trimmed = record.message.trim().replace(/^(?:body|query|path)(?:\.\w+)*:\s*/, "");
      if (trimmed.length > 0 && !containsTechnicalTerms(trimmed)) {
        return trimmed;
      }
    }
  }

  if (error instanceof Error) {
    const trimmed = error.message.trim();
    if (trimmed.length > 0 && !containsTechnicalTerms(trimmed)) {
      return trimmed;
    }
  }

  return fallbackMessage;
}

const QUALITY_AND_IMPORT_ERROR_LABELS: Readonly<Record<string, string>> = {
  NEGATIVE_QUANTITY_UNCONFIRMED_RETURN: "Số lượng âm",
  CANCELLED_TRANSACTION: "Đơn đã hủy",
  DUPLICATE_ORDER_PRODUCT: "Trùng sản phẩm trong đơn",
  DUPLICATE_LINE_ITEM: "Trùng dòng sản phẩm trong đơn",
  DUPLICATE_LINE: "Dòng trùng lặp",
  ZERO_PRICE_PROMO_WARNING: "Đơn giá bằng 0",
  MISSING_REQUIRED_FIELD: "Thiếu thông tin bắt buộc",
  EMPTY_VALUE: "Thiếu dữ liệu",
  INVALID_DATE: "Ngày không hợp lệ",
  AMBIGUOUS_DATE_FORMAT: "Định dạng ngày chưa rõ ràng",
  INVALID_QUANTITY: "Số lượng không hợp lệ",
  NEGATIVE_QUANTITY: "Số lượng âm",
  ZERO_QUANTITY: "Số lượng bằng 0",
  INVALID_UNIT_PRICE: "Đơn giá không hợp lệ",
  NEGATIVE_UNIT_PRICE: "Đơn giá âm",
  UNSUPPORTED_CURRENCY_PRECISION: "Đơn giá có phần thập phân không hợp lệ với VND",
  INVALID_CURRENCY: "Đơn vị tiền tệ không hợp lệ",
  MIXED_CURRENCY: "Trộn nhiều đơn vị tiền tệ",
  CURRENCY_MISMATCH: "Khác đơn vị tiền tệ",
  ORDER_CONFLICT: "Xung đột dữ liệu đơn hàng",
  CONFLICTING_ORDER_DATE: "Khác ngày giao dịch",
  CONFLICTING_ORDER_CHANNEL: "Khác kênh bán",
  CONFLICTING_LINE_ITEMS: "Khác chi tiết đơn hàng",
  CONFLICTING_BRANCH_CODE: "Khác chi nhánh trong cùng đơn hàng",
  BRANCH_SCOPE_DENIED: "Chi nhánh ngoài phạm vi được phép",
  FORMULA_CELL_REJECTED: "Ô chứa công thức Excel chưa được phép",
  INVALID_HEADER: "Tiêu đề cột chưa đúng",
  MISSING_COLUMN: "Thiếu cột bắt buộc",
  MALFORMED_CSV: "Định dạng tệp chưa đúng",
  TOO_MANY_ROWS: "Vượt quá số dòng cho phép",
};

export function mapErrorCodeToLabel(code: string): string {
  const normalized = code.trim().toUpperCase();
  if (QUALITY_AND_IMPORT_ERROR_LABELS[normalized]) {
    return QUALITY_AND_IMPORT_ERROR_LABELS[normalized];
  }
  if (normalized.includes("CONFLICT")) {
    return "Xung đột đơn hàng";
  }
  if (normalized.includes("DUPLICATE")) {
    return "Dữ liệu trùng lặp";
  }
  if (normalized.includes("DATE")) {
    return "Ngày không hợp lệ";
  }
  if (normalized.includes("PRICE")) {
    return "Đơn giá không hợp lệ";
  }
  if (normalized.includes("QUANTITY")) {
    return "Số lượng không hợp lệ";
  }
  if (normalized.includes("CURRENCY")) {
    return "Sai đơn vị tiền tệ";
  }
  if (normalized.includes("MISSING") || normalized.includes("EMPTY")) {
    return "Thiếu thông tin";
  }
  return "Dữ liệu chưa hợp lệ";
}

const FIELD_NAME_LABELS: Readonly<Record<string, string>> = {
  order_id: "Mã đơn hàng",
  external_order_id: "Mã đơn hàng",
  order_date: "Ngày bán",
  sale_date: "Ngày bán",
  product_id: "Mã sản phẩm",
  product_code: "Mã SP",
  product_name: "Tên sản phẩm",
  quantity: "Số lượng",
  quantity_sold: "Số lượng bán",
  unit_price: "Đơn giá",
  line_revenue: "Thành tiền dòng",
  total_revenue: "Tổng tiền đơn",
  net_revenue: "Doanh thu thuần",
  selling_price: "Giá bán",
  cost_price: "Giá vốn",
  initial_stock: "Tồn kho ban đầu",
  reorder_point: "Mức tối thiểu",
  reorder_level: "Mức tối thiểu",
  snapshot_date: "Ngày chốt",
  location: "Địa điểm kho",
  location_id: "Chi nhánh / Kho",
  location_name: "Tên chi nhánh",
  branch_code: "Mã chi nhánh",
  quantity_on_hand: "Số lượng tồn",
  available_quantity: "Tồn khả dụng",
  unit: "Đơn vị",
  pack_spec: "Quy cách đóng gói",
  brand_name: "Thương hiệu",
  barcode: "Mã vạch",
  status: "Trạng thái",
  order_status: "Trạng thái đơn",
  payment_status: "Trạng thái thanh toán",
  category: "Danh mục",
  category_name: "Nhóm hàng",
  channel: "Kênh bán",
  sales_channel: "Kênh bán",
  currency: "Đơn vị tiền tệ",
  customer_name: "Khách hàng",
  order_count: "Số đơn hàng",
  revenue: "Doanh thu",
  total_quantity: "Tổng số lượng",
  avg_order_value: "Giá trị trung bình đơn",
  source_namespace: "Nguồn dữ liệu",
  import_id: "Lần nhập tệp",
};

export function mapFieldNameToLabel(fieldName: string | null | undefined): string {
  if (!fieldName) {
    return "";
  }
  const normalized = fieldName.trim().toLowerCase();
  return FIELD_NAME_LABELS[normalized] ?? "Thông tin dòng";
}

export function sanitizeBusinessNote(raw: string): string {
  return raw
    .replace(/\bSOURCE_MISMATCH\b/g, "nguồn dữ liệu chưa khớp")
    .replace(/\bOUT_OF_STOCK_WITH_DEMAND\b/g, "hết hàng nhưng đang có sức mua")
    .replace(/\bHIGH_DEMAND_LOW_STOCK\b/g, "bán tốt nhưng tồn kho thấp")
    .replace(/\bBELOW_REORDER_POINT\b/g, "dưới ngưỡng tối thiểu")
    .replace(/\bMISSING_PRODUCT_DATA\b/g, "thiếu dữ liệu đối chiếu")
    .replace(/\bSLOW_MOVING_HIGH_STOCK\b/g, "tồn kho cao so với sức bán")
    .replace(/^ASSUMPTION:\s*/i, "")
    .replace(/\(\s*[A-Z0-9]+(?:_[A-Z0-9]+)+\s*\)/g, "")
    .replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, "quy tắc kiểm tra")
    .replace(/\(order_id,\s*product_id\)/gi, "mã đơn hàng và mã sản phẩm")
    .replace(/\border_id\b/gi, "mã đơn hàng")
    .replace(/\bproduct_id\b/gi, "mã sản phẩm")
    .replace(/\brejected_records\b/gi, "danh sách dòng lỗi")
    .replace(/\(ví dụ\s+GBP\s*->\s*VND\)/gi, "")
    .replace(/\(lead time\)/gi, "")
    .replace(/\blead time\b/gi, "thời gian giao hàng")
    .replace(/mô hình AI/gi, "công cụ phân tích")
    .replace(new RegExp(DATA_LAYER_PATTERN.source, "giu"), "dữ liệu phân tích")
    .replace(
      /\b(Parquet|DuckDB|Lakehouse|Backend|API|FastAPI|PostgreSQL)\b/gi,
      "hệ thống",
    )
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([,.;:])/g, "$1")
    .trim();
}
