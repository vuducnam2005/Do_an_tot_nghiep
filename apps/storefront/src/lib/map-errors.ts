/**
 * Maps Backend / BFF error codes of the OpenStreetMap/OSRM address & routing flow
 * to concise, actionable Vietnamese UI messages without leaking raw provider errors.
 */

export type AddressLookupStep = "SUGGEST" | "PLACE" | "REVERSE" | "ROUTE";

export interface AddressLookupFailure {
  code: string;
  message: string;
  retryable: boolean;
  serviceUnavailable: boolean;
}

const MESSAGES: Record<string, { message: string; retryable: boolean; serviceUnavailable: boolean }> = {
  MAP_RATE_LIMITED: {
    message: "Dịch vụ tra cứu địa chỉ đang bận. Vui lòng thử lại sau ít giây.",
    retryable: true,
    serviceUnavailable: false,
  },
  MAP_TIMEOUT: {
    message: "Tra cứu địa chỉ phản hồi chậm. Vui lòng thử lại.",
    retryable: true,
    serviceUnavailable: false,
  },
  MAP_UNAVAILABLE: {
    message: "Không kết nối được dịch vụ bản đồ. Vui lòng thử lại hoặc chọn nhận tại cửa hàng.",
    retryable: true,
    serviceUnavailable: false,
  },
  MAP_UPSTREAM_ERROR: {
    message: "Dịch vụ bản đồ đang gặp sự cố tạm thời. Vui lòng thử lại.",
    retryable: true,
    serviceUnavailable: false,
  },
  MAP_INVALID_RESPONSE: {
    message: "Không đọc được kết quả tra cứu địa chỉ. Vui lòng thử lại.",
    retryable: true,
    serviceUnavailable: false,
  },
  MAP_ADDRESS_NOT_FOUND: {
    message: "Không tìm thấy địa chỉ phù hợp. Hãy nhập tên đường/phường hoặc chạm chọn vị trí trên bản đồ.",
    retryable: false,
    serviceUnavailable: false,
  },
  MAP_INVALID_COORDINATES: {
    message: "Vị trí nằm ngoài khu vực hỗ trợ. Vui lòng chọn địa chỉ tại Hà Nội.",
    retryable: false,
    serviceUnavailable: false,
  },
  MAP_ROUTE_NOT_FOUND: {
    message: "Không tìm thấy tuyến đường di chuyển giữa hai vị trí này.",
    retryable: false,
    serviceUnavailable: false,
  },
  BACKEND_UNREACHABLE: {
    message: "Kết nối tới máy chủ bị gián đoạn. Vui lòng thử lại.",
    retryable: true,
    serviceUnavailable: false,
  },
  UPSTREAM_TIMEOUT: {
    message: "Máy chủ phản hồi chậm. Vui lòng thử lại.",
    retryable: true,
    serviceUnavailable: false,
  },
};

const STEP_FALLBACK: Record<AddressLookupStep, string> = {
  SUGGEST: "Chưa tải được gợi ý địa chỉ. Vui lòng thử lại.",
  PLACE: "Chưa xác minh được tọa độ của địa chỉ đã chọn. Vui lòng thử lại.",
  REVERSE: "Chưa xác định được địa chỉ tại vị trí ghim. Hãy kéo ghim ra gần mặt đường hoặc nhập địa chỉ.",
  ROUTE: "Chưa tải được tuyến đường di chuyển lúc này. Vui lòng thử lại.",
};

export function describeAddressLookupError(
  code: string | null | undefined,
  step: AddressLookupStep,
): AddressLookupFailure {
  const key = (code ?? "").trim().toUpperCase();
  const known = MESSAGES[key];
  if (known) return { code: key, ...known };
  return {
    code: key || "REQUEST_FAILED",
    message: STEP_FALLBACK[step],
    retryable: true,
    serviceUnavailable: false,
  };
}
