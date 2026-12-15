import { API_BASE_URL, ApiClientError } from "@/lib/api/client";
import type {
  AdvisorActionHandoffPayload,
  AdvisorActionHandoffResponse,
  AdvisorActionsResponse,
  AdvisorAiExplainPayload,
  AdvisorAiExplainResponse,
  AdvisorInventoryExpiryResponse,
  AdvisorItemDetailResponse,
  AdvisorOverviewResponse,
  AdvisorProfitFilter,
  AdvisorProfitabilityResponse,
  AdvisorSalesSortBy,
  AdvisorSalesTrendResponse,
  AdvisorSalesViewMode,
  AdvisorStockFilter,
  CreateInventoryLotPayload,
  InventoryLotItem,
  LotCsvImportCommitResponse,
  LotCsvImportPreviewResponse,
  UpdateInventoryLotStatusPayload,
} from "@/types/advisor";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";

interface AdvisorRequestOpts {
  method?: "GET" | "POST";
  body?: unknown;
  signal?: AbortSignal;
}

async function advisorRequestJson<T>(
  path: string,
  options: AdvisorRequestOpts = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError({
      message: "Không thể kết nối máy chủ phân tích. Vui lòng thử lại.",
      status: null,
      errorCode: "NETWORK_ERROR",
      isNetworkError: true,
    });
  }

  let parsed: unknown = null;
  try {
    parsed = await res.json();
  } catch {
    parsed = null;
  }
  if (!res.ok) {
    const obj = (parsed && typeof parsed === "object" ? parsed : {}) as Record<
      string,
      unknown
    >;
    const message =
      typeof obj.message === "string"
        ? obj.message
        : typeof obj.detail === "string"
          ? obj.detail
          : `Yêu cầu thất bại (mã ${res.status}).`;
    const errorCode =
      typeof obj.error_code === "string" ? obj.error_code : `HTTP_${res.status}`;
    throw new ApiClientError({
      message,
      status: res.status,
      errorCode,
      isNetworkError: false,
    });
  }
  return parsed as T;
}

export interface AdvisorBaseQueryParams {
  startDate?: string;
  endDate?: string;
  periodDays?: number;
  compareMode?: MetricCompareMode;
  locationId?: string;
  category?: string;
  channel?: string;
  productId?: string;
  search?: string;
}

function appendBaseParams(
  sp: URLSearchParams,
  params: AdvisorBaseQueryParams,
): void {
  if (params.startDate) sp.set("start_date", params.startDate);
  if (params.endDate) sp.set("end_date", params.endDate);
  if (params.periodDays) sp.set("period_days", String(params.periodDays));
  if (params.compareMode) sp.set("compare_mode", params.compareMode);
  if (params.locationId) sp.set("location_id", params.locationId);
  if (params.category) sp.set("category", params.category);
  if (params.channel) sp.set("channel", params.channel);
  if (params.productId) sp.set("product_id", params.productId);
  if (params.search) sp.set("search", params.search);
}

export function fetchAdvisorOverview(
  params: AdvisorBaseQueryParams,
  signal?: AbortSignal,
): Promise<AdvisorOverviewResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  return advisorRequestJson<AdvisorOverviewResponse>(
    `/api/v1/advisor/overview?${sp.toString()}`,
    { signal },
  );
}

export function fetchAdvisorSalesTrend(
  params: AdvisorBaseQueryParams & {
    grain?: MetricGrain;
    viewMode?: AdvisorSalesViewMode;
    sortBy?: AdvisorSalesSortBy;
    sortDir?: "asc" | "desc";
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<AdvisorSalesTrendResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  if (params.grain) sp.set("grain", params.grain);
  if (params.viewMode) sp.set("view_mode", params.viewMode);
  if (params.sortBy) sp.set("sort_by", params.sortBy);
  if (params.sortDir) sp.set("sort_dir", params.sortDir);
  if (params.page) sp.set("page", String(params.page));
  if (params.pageSize) sp.set("page_size", String(params.pageSize));
  return advisorRequestJson<AdvisorSalesTrendResponse>(
    `/api/v1/advisor/sales-trend?${sp.toString()}`,
    { signal },
  );
}

export function fetchAdvisorInventoryExpiry(
  params: AdvisorBaseQueryParams & {
    stockFilter?: AdvisorStockFilter;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<AdvisorInventoryExpiryResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  if (params.stockFilter) sp.set("stock_filter", params.stockFilter);
  if (params.page) sp.set("page", String(params.page));
  if (params.pageSize) sp.set("page_size", String(params.pageSize));
  return advisorRequestJson<AdvisorInventoryExpiryResponse>(
    `/api/v1/advisor/inventory-expiry?${sp.toString()}`,
    { signal },
  );
}

export function fetchAdvisorProfitability(
  params: AdvisorBaseQueryParams & {
    profitFilter?: AdvisorProfitFilter;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<AdvisorProfitabilityResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  if (params.profitFilter) sp.set("profit_filter", params.profitFilter);
  if (params.page) sp.set("page", String(params.page));
  if (params.pageSize) sp.set("page_size", String(params.pageSize));
  return advisorRequestJson<AdvisorProfitabilityResponse>(
    `/api/v1/advisor/profitability?${sp.toString()}`,
    { signal },
  );
}

export function fetchAdvisorActions(
  params: AdvisorBaseQueryParams & {
    actionCode?: string;
    priority?: string;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<AdvisorActionsResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  if (params.actionCode) sp.set("action_code", params.actionCode);
  if (params.priority) sp.set("priority", params.priority);
  if (params.page) sp.set("page", String(params.page));
  if (params.pageSize) sp.set("page_size", String(params.pageSize));
  return advisorRequestJson<AdvisorActionsResponse>(
    `/api/v1/advisor/actions?${sp.toString()}`,
    { signal },
  );
}

export function fetchAdvisorItemDetail(
  productId: string,
  params: AdvisorBaseQueryParams,
  signal?: AbortSignal,
): Promise<AdvisorItemDetailResponse> {
  const sp = new URLSearchParams();
  appendBaseParams(sp, params);
  return advisorRequestJson<AdvisorItemDetailResponse>(
    `/api/v1/advisor/items/${encodeURIComponent(productId)}?${sp.toString()}`,
    { signal },
  );
}

export function postAdvisorActionHandoff(
  payload: AdvisorActionHandoffPayload,
  signal?: AbortSignal,
): Promise<AdvisorActionHandoffResponse> {
  return advisorRequestJson<AdvisorActionHandoffResponse>(
    "/api/v1/advisor/actions/handoff",
    { method: "POST", body: payload, signal },
  );
}

export function postAdvisorAiExplain(
  payload: AdvisorAiExplainPayload,
  signal?: AbortSignal,
): Promise<AdvisorAiExplainResponse> {
  return advisorRequestJson<AdvisorAiExplainResponse>(
    "/api/v1/advisor/ai-explain",
    { method: "POST", body: payload, signal },
  );
}

export function postCreateInventoryLot(
  payload: CreateInventoryLotPayload,
  signal?: AbortSignal,
): Promise<InventoryLotItem> {
  return advisorRequestJson<InventoryLotItem>("/api/v1/inventory/lots", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postUpdateInventoryLotStatus(
  lotPublicId: string,
  payload: UpdateInventoryLotStatusPayload,
  signal?: AbortSignal,
): Promise<InventoryLotItem> {
  return advisorRequestJson<InventoryLotItem>(
    `/api/v1/inventory/lots/${encodeURIComponent(lotPublicId)}/status`,
    { method: "POST", body: payload, signal },
  );
}

export function postPreviewInventoryLotsCsv(
  payload: { csv_content: string; default_location_id?: string | null },
  signal?: AbortSignal,
): Promise<LotCsvImportPreviewResponse> {
  return advisorRequestJson<LotCsvImportPreviewResponse>(
    "/api/v1/inventory/lots/import/preview",
    { method: "POST", body: payload, signal },
  );
}

export function postCommitInventoryLotsCsv(
  payload: {
    csv_content: string;
    default_location_id?: string | null;
    idempotency_key: string;
  },
  signal?: AbortSignal,
): Promise<LotCsvImportCommitResponse> {
  return advisorRequestJson<LotCsvImportCommitResponse>(
    "/api/v1/inventory/lots/import/commit",
    { method: "POST", body: payload, signal },
  );
}

export async function downloadAdvisorCsv(
  tab: "sales" | "inventory" | "profit" | "actions",
  params: AdvisorBaseQueryParams,
): Promise<{ filename: string; bytes: number }> {
  const sp = new URLSearchParams();
  sp.set("tab", tab);
  appendBaseParams(sp, params);
  const res = await fetch(
    `${API_BASE_URL}/api/v1/advisor/export.csv?${sp.toString()}`,
    {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
    },
  );
  if (!res.ok) {
    let msg = `Xuất tệp thất bại (mã ${res.status}).`;
    try {
      const errJson = (await res.json()) as { message?: string };
      if (errJson.message) msg = errJson.message;
    } catch {
      // ignore
    }
    throw new ApiClientError({
      message: msg,
      status: res.status,
      errorCode: `HTTP_${res.status}`,
      isNetworkError: false,
    });
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const match = cd.match(/filename="([^"]+)"/);
  const filename = match?.[1] ?? `co_van_${tab}.csv`;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  return { filename, bytes: blob.size };
}
