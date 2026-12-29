import { forgetAnswers } from "@/lib/api/runtime-cache";
import type { ReportDataStatus } from "@/types/report-status";
import type { BusinessHealthOverviewResponse, HealthWindowDays } from "@/types/health";
import type {
  BranchDailyClosingItem,
  BranchDailyClosingListResponse,
  BranchDailyClosingPreviewRequest,
  BranchDailyClosingPreviewResponse,
  BranchOperationalRequestItem,
  BranchOperationalRequestListResponse,
  BranchRequestStatus,
  BranchRequestType,
  BranchStaffListResponse,
  CreateBranchRequestPayload,
  CreateBranchStaffPayload,
  DailyClosingStatus,
  DecideBranchRequestPayload,
  ReviewBranchDailyClosingRequest,
  UpdateBranchStaffPayload,
  UpsertBranchDailyClosingRequest,
} from "@/types/branch-ops";
import type {
  AlertChannelDeliveryLogItem,
  AlertChannelPreferencePublic,
  AlertChannelType,
  AlertEvaluationSummaryResponse,
  AlertInboxItem,
  AlertInboxSummaryResponse,
  AlertLifecycleStatus,
  AlertRuleConfigItem,
  AlertSeverity,
  AlertsWorkspaceResponse,
  AlertTriageAction,
  CreateOperationalTaskPayload,
  MarkAllAlertsReadResponse,
  NavigationNotificationSummaryResponse,
  OperationalTaskItem,
  OperationalTaskStatus,
  UpdateAlertChannelPreferencePayload,
  UpdateAlertRuleConfigPayload,
  UpdateOperationalTaskPayload,
} from "@/types/alerts";
import type {
  AuthUserListResponse,
  AuthUserSummary,
  BffAuthSessionResponse,
  BffLoginResult,
  ChangePasswordRequestPayload,
  CreateUserRequestPayload,
  LoginRequestPayload,
  LogoutResponsePayload,
  RevokeSessionsResponsePayload,
  UpdateUserRequestPayload,
  UserRole,
} from "@/types/auth";
import type {
  AccessRequestItem,
  AdminRecoveryHandoffResponse,
  IdentityAdminWorkspaceResponse,
  IdentityMeWorkspaceResponse,
  IdentityUserProfilePublic,
  MfaDisableResponse,
  MfaEnrollConfirmResponse,
  MfaEnrollStartResponse,
  PublicAuthOptionsResponse,
  RecoveryConfirmPayload,
  RecoveryConfirmResponse,
  RecoveryInitiateResponse,
  RegistrationRequestItem,
  SafeRegistrableRole,
  SelfRegisterPayload,
  SelfRegisterResponse,
  UpdateSelfProfilePayload,
} from "@/types/identity";
import type { ApiErrorPayload, HealthResponse } from "@/types/dashboard";
import type {
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastResearchWorkspaceResponse,
  ForecastScopeType,
  ForecastTargetMetric,
  HistoricalForecastLedgerResponse,
  MlMonitoringPolicyPublic,
  MlRegistryActionResponse,
  MlRegistryWorkspaceResponse,
  MlRetrainScheduleItem,
  MlRunComparisonResponse,
  PromoteMlSuiteRunPayload,
  RejectMlSuiteRunPayload,
  RollbackMlSuiteRunPayload,
  RunForecastResearchPayload,
  RunForecastResearchResponse,
  ScopedEvaluationResponse,
  ScopedForecastChoicesResponse,
  ScopedForecastResponse,
  TriggerScopedForecastTrainPayload,
  TriggerScopedForecastTrainResponse,
  UpdateMlMonitoringPolicyPayload,
  UpsertMlRetrainSchedulePayload,
} from "@/types/forecasting";
import type { MetricCompareMode } from "@/types/metrics";
import type { OrgLocationsResponse } from "@/types/organization";
import type {
  ApproveDecisionProposalPayload,
  AssignDecisionProposalPayload,
  CreateDecisionProposalPayload,
  CreateProposalVersionPayload,
  DecisionProposalDetailResponse,
  DecisionWorkspaceResponse,
  EvaluateProposalOutcomePayload,
  ExecuteProposalActionPayload,
  RejectDecisionProposalPayload,
  SubmitDecisionProposalPayload,
} from "@/types/decisions-governance";
import type {
  AdjustReplenishmentPlanPayload,
  ApproveReplenishmentPlanPayload,
  CreateReplenishmentDraftsPayload,
  CreateReplenishmentPlanPayload,
  EvaluateReplenishmentOutcomePayload,
  RejectReplenishmentPlanPayload,
  ReplenishmentComputationResult,
  ReplenishmentPlanDetailResponse,
  ReplenishmentPlansListResponse,
  ReplenishmentPolicyPayload,
  ReplenishmentWorkspaceResponse,
} from "@/types/replenishment";
import type {
  CreateScenarioPayload,
  ExplainScenarioPayload,
  ScenarioComparisonResponse,
  ScenarioDetailResponse,
  ScenarioExplainResponse,
  ScenarioOverviewSelectionResponse,
  ScenarioPreviewPayload,
  ScenarioPreviewResponse,
  ScenarioSummaryItem,
  ScenarioWorkspaceResponse,
  ShareScenarioPayload,
  UpdateScenarioPayload,
} from "@/types/scenarios";
import type {
  BatchCommitRequestPayload,
  BatchCommitResponse,
  CancelOperationalSaleRequestPayload,
  CollectSalePaymentPayload,
  ConfirmOperationalSaleRequestPayload,
  CreateOperationalSaleRequestPayload,
  MappingProfileItem,
  MappingProfileListResponse,
  OperationalSaleOrderDetail,
  OperationalSaleOrderListResponse,
  OperationalSaleQuoteResponse,
  OperationalSaleReceiptResponse,
  OperationalSalesWorkspaceResponse,
  QuoteOperationalSaleRequestPayload,
  SalesImportCommitResponse,
  SalesImportDetailResponse,
  SalesImportErrorListResponse,
  SalesImportInspectRequestPayload,
  SalesImportInspectResponse,
  SalesImportListResponse,
  SalesImportPreviewRequestPayload,
  SalesImportPreviewResponse,
  SalesOrderDetailResponse,
  SalesOrderListResponse,
  SalesOrderOriginFilter,
  SalesOrderSortOption,
  SaveMappingProfileRequestPayload,
  SuggestMappingRequestPayload,
  SuggestMappingResponse,
  UpdateOperationalSaleRequestPayload,
} from "@/types/sales";
import type {
  CategoryTreeItem,
  CategoryTreeResponse,
  CreateCategoryPayload,
  CreatePriceListPayload,
  CreateProductRequestPayload,
  IncompleteProductFilter,
  MarginBandFilter,
  PriceListCollectionResponse,
  PriceListItemEntry,
  PriceListSummary,
  ProductDetailResponse,
  ProductImportCommitResponse,
  ProductImportErrorListResponse,
  ProductImportPreviewRequestPayload,
  ProductImportPreviewResponse,
  ProductListResponse,
  ProductSortOption,
  ProductStatus,
  ProductSummaryItem,
  PublishedOnlineFilter,
  StockLevelFilter,
  UpdateCategoryPayload,
  UpdateProductRequestPayload,
  EndPriceListItemPayload,
  EndPriceListItemResponse,
  ReplacePriceListItemPayload,
  UpsertPriceListItemPayload,
} from "@/types/products";
import type {
  CreateAdjustmentDocRequest,
  CreateStocktakeRequest,
  CreateTransferRequest,
  DispatchTransferRequest,
  CutoverResponse,
  InventoryLotExpiryBucket,
  InventoryLotRecord,
  InventoryLotsListResponse,
  LedgerStockLevelFilter,
  PostStocktakeRequest,
  QuickExecuteTransferRequest,
  QuickExecuteTransferResponse,
  ReceiveTransferRequest,
  ReverseAdjustmentDocRequest,
  StockAdjustmentDocItem,
  StockAdjustmentDocsListResponse,
  StockAdjustmentDocType,
  StockBalanceDetailResponse,
  StockBalancesListResponse,
  StockLedgerMovementType,
  StockMovementsListResponse,
  StockReconcileResponse,
  StocktakeListResponse,
  StocktakeSessionItem,
  StockTransferItem,
  StockTransferListResponse,
  TransferLotOptionsResponse,
  StockWorkspaceResponse,
} from "@/types/inventory";
import type {
  CreateCustomerReturnRequestPayload,
  CustomerReturnDetailResponse,
  CustomerReturnQuoteRequestPayload,
  CustomerReturnQuoteResponse,
  CustomerReturnsListResponse,
  CostDeclarationItem,
  CreateCostDeclarationPayload,
  InventoryValuationCoverageResponse,
  CostDeclarationBatchResult,
  CostDeclarationFilePreview,
  ProductCostDeclarationsResponse,
  ProfitabilityReportResponse,
  ReturnableSalesListResponse,
  UpdateCustomerRefundRequestPayload,
} from "@/types/finance";
import type {
  CashflowPeriodPreset,
  CreatePurchaseOrderRequest,
  CreateQuickReceiptRequest,
  CreateReceiptPaymentRequest,
  CreateSupplierRequest,
  CreateSupplierTermRequest,
  DisbursementPaymentMethod,
  GoodsReceiptItem,
  GoodsReceiptListResponse,
  PostGoodsReceiptRequest,
  PostVendorReturnRequest,
  PurchaseCostSnapshotListResponse,
  PurchaseOrderActionRequest,
  PurchaseOrderItem,
  PurchaseOrderListResponse,
  PurchasingCashflowSummaryResponse,
  PurchasingWorkspaceResponse,
  QuickReceiptResponse,
  ReceiptPaymentResponse,
  SupplierDisbursementListResponse,
  SupplierItem,
  SupplierListResponse,
  SupplierProductTermItem,
  SupplierTermListResponse,
  VendorReturnItem,
  VendorReturnListResponse,
} from "@/types/purchasing";
import type {
  ReportMarginBandFilter,
  ReportPeriodGrain,
  ReportProductStatusFilter,
  ReportStockLevelFilter,
  ReportsWorkspaceResponse,
  ReportType,
} from "@/types/reports";

// Browser calls same-origin Next.js BFF routes (/api/v1/*, /health).
export const API_BASE_URL = "";

export class ApiClientError extends Error {
  readonly status: number | null;
  readonly errorCode: string;
  readonly isNetworkError: boolean;
  readonly details: readonly string[] | null;

  constructor(options: {
    message: string;
    status: number | null;
    errorCode: string;
    isNetworkError: boolean;
    details?: readonly string[] | null;
  }) {
    super(options.message);
    this.name = "ApiClientError";
    this.status = options.status;
    this.errorCode = options.errorCode;
    this.isNetworkError = options.isNetworkError;
    this.details = options.details ?? null;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  skipAuthRedirect?: boolean;
  bypassCache?: boolean;
}

export const AUTH_REDIRECT_EVENT = "retail-decision-auth-redirect";

export function handleCentralizedAuthRedirect(
  status: number,
  errorCode: string,
): void {
  if (typeof window === "undefined") {
    return;
  }

  const pathname = window.location.pathname;
  let target: string | null = null;

  if (status === 401 && errorCode === "AUTHENTICATION_REQUIRED") {
    if (pathname !== "/login") {
      const currentTarget = `${pathname}${window.location.search}`;
      const nextQuery =
        pathname !== "/change-password" && pathname !== "/"
          ? `?next=${encodeURIComponent(currentTarget)}`
          : "";
      target = `/login${nextQuery}`;
    }
  } else if (status === 403 && errorCode === "PASSWORD_CHANGE_REQUIRED") {
    if (pathname !== "/change-password") {
      target = "/change-password";
    }
  }

  if (target) {
    clearInFlightGetRequests();
    window.dispatchEvent(
      new CustomEvent<{ target: string }>(AUTH_REDIRECT_EVENT, {
        detail: { target },
      }),
    );
  }
}

interface InFlightGetEntry {
  controller: AbortController;
  waiters: number;
  createdAt: number;
  promise: Promise<unknown>;
}

interface ShortGetCacheEntry {
  value: unknown;
  expiresAt: number;
}

const IN_FLIGHT_STALE_MS = 15_000;
const SHORT_GET_CACHE_TTL_MS = 15_000;
const SHORT_GET_CACHE_MAX_ENTRIES = 80;
const CLIENT_DEFAULT_FETCH_TIMEOUT_MS = 22_000;
const CLIENT_LONG_FETCH_TIMEOUT_MS = 95_000;

const SHORT_CACHEABLE_GET_PREFIXES: readonly string[] = [
  "/api/v1/decisions/workspace",
  "/api/v1/dashboard/",
  "/api/v1/products",
  "/api/v1/inventory/",
  "/api/v1/health-analytics/",
  "/api/v1/org/locations",
  "/api/v1/reports/",
  "/api/v1/advisor/",
  "/api/v1/finance/",
  "/api/v1/purchasing/",
  "/api/v1/replenishment/",
];

const inFlightGetRequests = new Map<string, InFlightGetEntry>();
const shortGetCache = new Map<string, ShortGetCacheEntry>();

function isShortCacheableGetPath(path: string): boolean {
  return SHORT_CACHEABLE_GET_PREFIXES.some((prefix) => path.startsWith(prefix));
}

function getClientFetchTimeoutMs(path: string): number {
  if (
    path.startsWith("/api/v1/ai") ||
    path.includes("/ai-") ||
    path.includes("/export.") ||
    path.includes("/import") ||
    path.startsWith("/api/v1/decisions/policy-board") ||
    // Saving a plan for the whole chain writes tens of thousands of evidence lines
    path.startsWith("/api/v1/replenishment/plans") ||
    path.includes("/train")
  ) {
    return CLIENT_LONG_FETCH_TIMEOUT_MS;
  }
  return CLIENT_DEFAULT_FETCH_TIMEOUT_MS;
}

function readShortGetCache<T>(url: string): T | null {
  const hit = shortGetCache.get(url);
  if (!hit) return null;
  if (Date.now() >= hit.expiresAt) {
    shortGetCache.delete(url);
    return null;
  }
  return hit.value as T;
}

function writeShortGetCache(url: string, value: unknown): void {
  if (shortGetCache.size >= SHORT_GET_CACHE_MAX_ENTRIES) {
    const oldestKey = shortGetCache.keys().next().value;
    if (oldestKey) shortGetCache.delete(oldestKey);
  }
  shortGetCache.set(url, {
    value,
    expiresAt: Date.now() + SHORT_GET_CACHE_TTL_MS,
  });
}

export function clearInFlightGetRequests(): void {
  inFlightGetRequests.clear();
  shortGetCache.clear();
  forgetAnswers();
}

export function invalidateShortGetCache(): void {
  shortGetCache.clear();
}

function racePromiseWithSignal<T>(
  promise: Promise<T>,
  signal: AbortSignal | undefined,
  onAbortWaiter: () => void,
): Promise<T> {
  if (!signal) {
    return promise;
  }
  if (signal.aborted) {
    onAbortWaiter();
    return Promise.reject(new DOMException("The operation was aborted.", "AbortError"));
  }
  return new Promise<T>((resolve, reject) => {
    const handleAbort = () => {
      onAbortWaiter();
      reject(new DOMException("The operation was aborted.", "AbortError"));
    };
    signal.addEventListener("abort", handleAbort, { once: true });
    promise.then(
      (val) => {
        signal.removeEventListener("abort", handleAbort);
        resolve(val);
      },
      (err) => {
        signal.removeEventListener("abort", handleAbort);
        reject(err);
      },
    );
  });
}

async function executeFetchJsonOnce<T>(
  url: string,
  method: string,
  headers: Record<string, string>,
  body: unknown,
  signal: AbortSignal | undefined,
  skipAuthRedirect: boolean | undefined,
  timeoutMs: number,
): Promise<T> {
  const attemptController = new AbortController();
  let timedOut = false;
  const timerId =
    typeof window !== "undefined"
      ? window.setTimeout(() => {
          timedOut = true;
          attemptController.abort();
        }, timeoutMs)
      : null;

  const onCallerAbort = () => attemptController.abort();
  if (signal) {
    if (signal.aborted) {
      if (timerId !== null) window.clearTimeout(timerId);
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    signal.addEventListener("abort", onCallerAbort, { once: true });
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
      signal: attemptController.signal,
    });
  } catch (error) {
    if (timerId !== null) window.clearTimeout(timerId);
    if (signal) signal.removeEventListener("abort", onCallerAbort);
    if (!timedOut && (signal?.aborted || (error instanceof DOMException && error.name === "AbortError"))) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    throw new ApiClientError({
      message: timedOut
        ? "Yêu cầu tải dữ liệu quá lâu. Vui lòng thử lại."
        : "Không thể tải dữ liệu. Vui lòng thử lại.",
      status: timedOut ? 504 : null,
      errorCode: timedOut ? "GATEWAY_TIMEOUT" : "BACKEND_UNREACHABLE",
      isNetworkError: !timedOut,
    });
  } finally {
    if (timerId !== null) window.clearTimeout(timerId);
    if (signal) signal.removeEventListener("abort", onCallerAbort);
  }

  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }

    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    if (!skipAuthRedirect) {
      handleCentralizedAuthRedirect(response.status, errorCode);
    }

    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể tải dữ liệu. Vui lòng thử lại.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }

  if (response.status === 204 || response.headers.get("content-length") === "0") {
    return undefined as T;
  }

  return (await response.json()) as T;
}

async function executeFetchJson<T>(
  url: string,
  method: string,
  headers: Record<string, string>,
  body: unknown,
  signal: AbortSignal | undefined,
  skipAuthRedirect: boolean | undefined,
  timeoutMs: number,
): Promise<T> {
  try {
    return await executeFetchJsonOnce<T>(
      url,
      method,
      headers,
      body,
      signal,
      skipAuthRedirect,
      timeoutMs,
    );
  } catch (err) {
    const isTransientGetError =
      method === "GET" &&
      !signal?.aborted &&
      err instanceof ApiClientError &&
      (err.isNetworkError ||
        err.status === 502 ||
        err.status === 503 ||
        err.status === 504);
    if (!isTransientGetError) {
      throw err;
    }
    await new Promise<void>((resolve) => {
      if (typeof window !== "undefined") {
        window.setTimeout(resolve, 250);
      } else {
        resolve();
      }
    });
    if (signal?.aborted) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    return executeFetchJsonOnce<T>(
      url,
      method,
      headers,
      body,
      signal,
      skipAuthRedirect,
      timeoutMs,
    );
  }
}

export async function requestJson<T>(
  path: string,
  options: RequestOptions | AbortSignal = {},
): Promise<T> {
  const normalized: RequestOptions =
    options instanceof AbortSignal ? { signal: options } : options;
  const method = normalized.method ?? "GET";
  const url = `${API_BASE_URL}${path}`;
  const timeoutMs = getClientFetchTimeoutMs(path);
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (normalized.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  // Coalesce identical concurrent GET requests and serve short-lived cache for read-only views
  // so route/tab switches feel instant and stale hung sockets never trap subsequent navigations.
  if (method === "GET" && normalized.body === undefined && typeof window !== "undefined") {
    if (normalized.signal?.aborted) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
    const cacheable = !normalized.bypassCache && isShortCacheableGetPath(path);
    if (cacheable) {
      const cached = readShortGetCache<T>(url);
      if (cached !== null) {
        return cached;
      }
    }

    const existing = inFlightGetRequests.get(url);
    if (existing) {
      if (Date.now() - existing.createdAt > IN_FLIGHT_STALE_MS) {
        inFlightGetRequests.delete(url);
      } else {
        existing.waiters += 1;
        let decremented = false;
        const onAbort = () => {
          if (decremented) return;
          decremented = true;
          existing.waiters -= 1;
          if (existing.waiters <= 0) {
            inFlightGetRequests.delete(url);
            existing.controller.abort();
          }
        };
        return racePromiseWithSignal(existing.promise as Promise<T>, normalized.signal, onAbort);
      }
    }

    const sharedController = new AbortController();
    const entry: InFlightGetEntry = {
      controller: sharedController,
      waiters: 1,
      createdAt: Date.now(),
      promise: Promise.resolve(undefined),
    };
    entry.promise = executeFetchJson<T>(
      url,
      method,
      headers,
      undefined,
      sharedController.signal,
      normalized.skipAuthRedirect,
      timeoutMs,
    )
      .then((res) => {
        if (cacheable) {
          writeShortGetCache(url, res);
        }
        return res;
      })
      .finally(() => {
        if (inFlightGetRequests.get(url) === entry) {
          inFlightGetRequests.delete(url);
        }
      });
    inFlightGetRequests.set(url, entry);

    let decremented = false;
    const onAbort = () => {
      if (decremented) return;
      decremented = true;
      entry.waiters -= 1;
      if (entry.waiters <= 0) {
        if (inFlightGetRequests.get(url) === entry) {
          inFlightGetRequests.delete(url);
        }
        sharedController.abort();
      }
    };
    return racePromiseWithSignal(entry.promise as Promise<T>, normalized.signal, onAbort);
  }

  if (method !== "GET") clearInFlightGetRequests();

  return executeFetchJson<T>(
    url,
    method,
    headers,
    normalized.body,
    normalized.signal,
    normalized.skipAuthRedirect,
    timeoutMs,
  );
}

export interface ReportQueryOptions {
  reportType: ReportType;
  startDate?: string;
  endDate?: string;
  category?: string;
  channel?: string;
  productId?: string;
  locationId?: string;
  location?: string;
  grain?: ReportPeriodGrain;
  compareMode?: MetricCompareMode;
  stockLevel?: ReportStockLevelFilter;
  status?: ReportProductStatusFilter;
  marginBand?: ReportMarginBandFilter;
  q?: string;
  sortBy?: string;
  sortDir?: "asc" | "desc";
  page?: number;
  pageSize?: number;
  includeAllRows?: boolean;
}

function buildReportSearchParams(options: ReportQueryOptions): URLSearchParams {
  const params = new URLSearchParams();
  params.set("report_type", options.reportType);
  if (options.startDate?.trim()) {
    params.set("start_date", options.startDate.trim());
  }
  if (options.endDate?.trim()) {
    params.set("end_date", options.endDate.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.channel?.trim()) {
    params.set("channel", options.channel.trim());
  }
  if (options.productId?.trim()) {
    params.set("product_id", options.productId.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.location?.trim()) {
    params.set("location", options.location.trim());
  }
  if (options.grain) {
    params.set("grain", options.grain);
  }
  if (options.compareMode && options.compareMode !== "none") {
    params.set("compare_mode", options.compareMode);
  }
  if (options.stockLevel && options.stockLevel !== "ALL") {
    params.set("stock_level", options.stockLevel);
  }
  if (options.status && options.status !== "ALL") {
    params.set("status", options.status);
  }
  if (options.marginBand && options.marginBand !== "ALL") {
    params.set("margin_band", options.marginBand);
  }
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.sortBy?.trim()) {
    params.set("sort_by", options.sortBy.trim());
    params.set("sort_dir", options.sortDir === "asc" ? "asc" : "desc");
  }
  return params;
}

export interface ReportCsvDownloadResult {
  blob: Blob;
  filename: string;
}

const XLSX_ACCEPT_MIME =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

async function downloadBinaryAttachment(
  url: string,
  fallbackFilename: string,
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${url}`, {
      method: "GET",
      headers: {
        Accept: `application/zip, ${XLSX_ACCEPT_MIME}, text/csv, application/json`,
      },
      credentials: "same-origin",
      cache: "no-store",
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể tải tệp báo cáo. Vui lòng thử lại.",
      status: null,
      errorCode: "BACKEND_UNREACHABLE",
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    handleCentralizedAuthRedirect(response.status, errorCode);
    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể tải tệp báo cáo. Vui lòng thử lại.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }

  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (
    !contentType.includes("text/csv") &&
    !contentType.includes(XLSX_ACCEPT_MIME) &&
    !contentType.includes("application/zip")
  ) {
    throw new ApiClientError({
      message: "Tệp báo cáo trả về không đúng định dạng. Vui lòng thử lại.",
      status: 502,
      errorCode: "INVALID_UPSTREAM_RESPONSE",
      isNetworkError: false,
    });
  }

  const disposition = response.headers.get("content-disposition") ?? "";
  const match = disposition.match(/filename="([a-z0-9._-]+\.(?:csv|xlsx|zip))"/i);
  const filename = match ? match[1] : fallbackFilename;
  const blob = await response.blob();
  return { blob, filename };
}

export async function downloadReportXlsx(
  options: ReportQueryOptions & {
    expectedSnapshotToken?: string;
    templateId?: string;
    recordHistory?: boolean;
  },
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  const params = buildReportSearchParams(options);
  if (options.expectedSnapshotToken?.trim()) {
    params.set("expected_snapshot_token", options.expectedSnapshotToken.trim());
  }
  if (options.templateId?.trim()) {
    params.set("template_id", options.templateId.trim());
  }
  if (options.recordHistory) {
    params.set("record_history", "true");
  }
  return downloadBinaryAttachment(
    `/api/v1/reports/export.xlsx?${params.toString()}`,
    `bao-cao-${options.reportType}.xlsx`,
    signal,
  );
}

export function fetchReportsWorkspace(
  signal?: AbortSignal,
): Promise<ReportsWorkspaceResponse> {
  return requestJson<ReportsWorkspaceResponse>(
    "/api/v1/reports/workspace",
    signal,
  );
}

export function downloadReportExportArtifact(
  exportId: string,
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  return downloadBinaryAttachment(
    `/api/v1/reports/exports/${encodeURIComponent(exportId)}/download`,
    `bao-cao-${exportId}.xlsx`,
    signal,
  );
}

export function postAuthLogin(
  payload: LoginRequestPayload,
  signal?: AbortSignal,
): Promise<BffLoginResult> {
  return requestJson<BffLoginResult>("/api/v1/auth/login", {
    method: "POST",
    body: payload,
    signal,
    skipAuthRedirect: true,
  });
}

export function postAuthLogout(
  signal?: AbortSignal,
): Promise<LogoutResponsePayload> {
  return requestJson<LogoutResponsePayload>("/api/v1/auth/logout", {
    method: "POST",
    body: {},
    signal,
    skipAuthRedirect: true,
  });
}

export function postAuthChangePassword(
  payload: ChangePasswordRequestPayload,
  signal?: AbortSignal,
): Promise<BffAuthSessionResponse> {
  return requestJson<BffAuthSessionResponse>("/api/v1/auth/change-password", {
    method: "POST",
    body: payload,
    signal,
    skipAuthRedirect: false,
  });
}

export function revokeOwnSession(
  sessionId: string,
  signal?: AbortSignal,
): Promise<RevokeSessionsResponsePayload> {
  return requestJson<RevokeSessionsResponsePayload>(
    `/api/v1/auth/sessions/${encodeURIComponent(sessionId)}/revoke`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export interface UsersDirectoryFilters {
  q?: string;
  role?: UserRole | "";
  is_active?: boolean | null;
  locationId?: string;
  page?: number;
  pageSize?: number;
}

export function fetchUsersDirectory(
  filters: UsersDirectoryFilters = {},
  signal?: AbortSignal,
): Promise<AuthUserListResponse> {
  const params = new URLSearchParams();
  if (filters.q && filters.q.trim()) {
    params.set("q", filters.q.trim());
  }
  if (filters.role) {
    params.set("role", filters.role);
  }
  if (typeof filters.is_active === "boolean") {
    params.set("is_active", String(filters.is_active));
  }
  if (filters.locationId && filters.locationId.trim()) {
    params.set("location_id", filters.locationId.trim());
  }
  if (typeof filters.page === "number") {
    params.set("page", String(filters.page));
  }
  if (typeof filters.pageSize === "number") {
    params.set("page_size", String(filters.pageSize));
  }
  const query = params.toString();
  return requestJson<AuthUserListResponse>(
    `/api/v1/auth/users${query ? `?${query}` : ""}`,
    signal,
  );
}

export function createMemberUser(
  payload: CreateUserRequestPayload,
  signal?: AbortSignal,
): Promise<AuthUserSummary> {
  return requestJson<AuthUserSummary>("/api/v1/auth/users", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateMemberUser(
  userId: number,
  payload: UpdateUserRequestPayload,
  signal?: AbortSignal,
): Promise<AuthUserSummary> {
  return requestJson<AuthUserSummary>(`/api/v1/auth/users/${userId}`, {
    method: "PATCH",
    body: payload,
    signal,
  });
}

export function deleteMemberUser(
  userId: number,
  signal?: AbortSignal,
): Promise<{ user_id: number; username: string }> {
  return requestJson<{ user_id: number; username: string }>(`/api/v1/auth/users/${userId}`, {
    method: "DELETE",
    signal,
  });
}

export function revokeUserSessions(
  userId: number,
  signal?: AbortSignal,
): Promise<RevokeSessionsResponsePayload> {
  return requestJson<RevokeSessionsResponsePayload>(
    `/api/v1/auth/users/${userId}/revoke-sessions`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", {
    signal,
    skipAuthRedirect: true,
  });
}

export function fetchReportDataStatus(signal?: AbortSignal): Promise<ReportDataStatus> {
  return requestJson<ReportDataStatus>("/api/v1/dashboard/data-status", { signal, bypassCache: true });
}

/** Chỉ xếp hàng việc cập nhật; trạng thái trả về vẫn là "đang cập nhật" cho tới khi số liệu mới được dùng. */
export function requestReportDataRefresh(): Promise<ReportDataStatus> {
  return requestJson<ReportDataStatus>("/api/v1/dashboard/data-status/refresh", { method: "POST", body: {} });
}

export interface ScopedForecastQueryOptions {
  scopeType?: ForecastScopeType;
  category?: string;
  productId?: string;
  locationId?: string;
  targetMetric?: ForecastTargetMetric;
  horizon?: ForecastHorizon;
}

function buildScopedForecastSearchParams(
  options: ScopedForecastQueryOptions = {},
): URLSearchParams {
  const params = new URLSearchParams();
  params.set("scope_type", options.scopeType ?? "overall");
  if (options.scopeType === "category" && options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.scopeType === "product" && options.productId?.trim()) {
    params.set("product_id", options.productId.trim());
  }
  if (options.scopeType === "location" && options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  params.set("target_metric", options.targetMetric ?? "revenue");
  params.set("horizon", String(options.horizon ?? 7));
  return params;
}

export function fetchScopedForecastLatest(
  options: ScopedForecastQueryOptions = {},
  signal?: AbortSignal,
): Promise<ScopedForecastResponse> {
  const params = buildScopedForecastSearchParams(options);
  return requestJson<ScopedForecastResponse>(
    `/api/v1/forecast/scoped/latest?${params.toString()}`,
    signal,
  );
}

export function fetchForecastChoices(
  targetMetric: ForecastTargetMetric,
  horizon: ForecastHorizon,
  signal?: AbortSignal,
): Promise<ScopedForecastChoicesResponse> {
  return requestJson<ScopedForecastChoicesResponse>(
    `/api/v1/forecast/scoped/choices?target_metric=${targetMetric}&horizon=${horizon}`,
    signal,
  );
}

export function fetchScopedForecastEvaluation(
  options: ScopedForecastQueryOptions = {},
  signal?: AbortSignal,
): Promise<ScopedEvaluationResponse> {
  const params = buildScopedForecastSearchParams(options);
  return requestJson<ScopedEvaluationResponse>(
    `/api/v1/forecast/scoped/evaluation?${params.toString()}`,
    signal,
  );
}

export function triggerScopedForecastTrain(
  payload: TriggerScopedForecastTrainPayload = {},
  signal?: AbortSignal,
): Promise<TriggerScopedForecastTrainResponse> {
  return requestJson<TriggerScopedForecastTrainResponse>(
    "/api/v1/forecast/scoped/train",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchForecastRegistry(
  signal?: AbortSignal,
): Promise<MlRegistryWorkspaceResponse> {
  return requestJson<MlRegistryWorkspaceResponse>(
    "/api/v1/forecast/registry",
    signal,
  );
}

export interface ForecastRegistryCompareOptions {
  candidateRunId: string;
  baseRunId?: string;
  scopeType?: ForecastScopeType;
  category?: string;
  productId?: string;
  locationId?: string;
  targetMetric?: ForecastTargetMetric;
  horizon?: ForecastHorizon;
}

export function fetchForecastRegistryComparison(
  options: ForecastRegistryCompareOptions,
  signal?: AbortSignal,
): Promise<MlRunComparisonResponse> {
  const params = buildScopedForecastSearchParams({
    scopeType: options.scopeType ?? "overall",
    category: options.category,
    productId: options.productId,
    locationId: options.locationId,
    targetMetric: options.targetMetric ?? "revenue",
    horizon: options.horizon ?? 7,
  });
  params.set("candidate_run_id", options.candidateRunId.trim());
  if (options.baseRunId?.trim()) {
    params.set("base_run_id", options.baseRunId.trim());
  }
  return requestJson<MlRunComparisonResponse>(
    `/api/v1/forecast/registry/compare?${params.toString()}`,
    signal,
  );
}

export function promoteForecastSuiteRun(
  suiteRunId: string,
  payload: PromoteMlSuiteRunPayload,
  signal?: AbortSignal,
): Promise<MlRegistryActionResponse> {
  return requestJson<MlRegistryActionResponse>(
    `/api/v1/forecast/registry/runs/${encodeURIComponent(suiteRunId)}/promote`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function rejectForecastSuiteRun(
  suiteRunId: string,
  payload: RejectMlSuiteRunPayload,
  signal?: AbortSignal,
): Promise<MlRegistryActionResponse> {
  return requestJson<MlRegistryActionResponse>(
    `/api/v1/forecast/registry/runs/${encodeURIComponent(suiteRunId)}/reject`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function rollbackForecastSuiteRun(
  payload: RollbackMlSuiteRunPayload,
  signal?: AbortSignal,
): Promise<MlRegistryActionResponse> {
  return requestJson<MlRegistryActionResponse>(
    "/api/v1/forecast/registry/rollback",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function upsertForecastRetrainSchedule(
  payload: UpsertMlRetrainSchedulePayload,
  signal?: AbortSignal,
): Promise<MlRetrainScheduleItem> {
  return requestJson<MlRetrainScheduleItem>(
    "/api/v1/forecast/registry/retrain-schedules",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchHistoricalForecastLedger(
  options: ScopedForecastQueryOptions & { limit?: number } = {},
  signal?: AbortSignal,
): Promise<HistoricalForecastLedgerResponse> {
  const params = buildScopedForecastSearchParams(options);
  if (typeof options.limit === "number") {
    params.set("limit", String(options.limit));
  }
  return requestJson<HistoricalForecastLedgerResponse>(
    `/api/v1/forecast/historical?${params.toString()}`,
    signal,
  );
}

export function fetchForecastMonitoring(
  options: ScopedForecastQueryOptions & { includeDqSensitivity?: boolean } = {},
  signal?: AbortSignal,
): Promise<ForecastMonitoringResponse> {
  const params = buildScopedForecastSearchParams(options);
  if (options.includeDqSensitivity === false) {
    params.set("include_dq_sensitivity", "false");
  }
  return requestJson<ForecastMonitoringResponse>(
    `/api/v1/forecast/monitoring?${params.toString()}`,
    signal,
  );
}

export function updateForecastMonitoringPolicy(
  payload: UpdateMlMonitoringPolicyPayload,
  signal?: AbortSignal,
): Promise<MlMonitoringPolicyPublic> {
  return requestJson<MlMonitoringPolicyPublic>(
    "/api/v1/forecast/monitoring/policy",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function fetchForecastResearchWorkspace(
  options: ScopedForecastQueryOptions = {},
  signal?: AbortSignal,
): Promise<ForecastResearchWorkspaceResponse> {
  const params = buildScopedForecastSearchParams(options);
  return requestJson<ForecastResearchWorkspaceResponse>(
    `/api/v1/forecast/research/workspace?${params.toString()}`,
    signal,
  );
}

export function triggerForecastResearchRun(
  payload: RunForecastResearchPayload,
  signal?: AbortSignal,
): Promise<RunForecastResearchResponse> {
  return requestJson<RunForecastResearchResponse>(
    "/api/v1/forecast/research/run",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export interface SalesOrdersFilters {
  q?: string;
  dateFrom?: string;
  dateTo?: string;
  channel?: string;
  category?: string;
  locationId?: string;
  origin?: SalesOrderOriginFilter;
  page?: number;
  pageSize?: number;
  sort?: SalesOrderSortOption;
}

export function fetchSalesOrders(
  filters: SalesOrdersFilters = {},
  signal?: AbortSignal,
): Promise<SalesOrderListResponse> {
  const params = new URLSearchParams();
  if (filters.q) {
    params.set("q", filters.q);
  }
  if (filters.dateFrom) {
    params.set("date_from", filters.dateFrom);
  }
  if (filters.dateTo) {
    params.set("date_to", filters.dateTo);
  }
  if (filters.channel) {
    params.set("channel", filters.channel);
  }
  if (filters.category) {
    params.set("category", filters.category);
  }
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  if (filters.origin && filters.origin !== "ALL") {
    params.set("origin", filters.origin);
  }
  if (filters.page !== undefined) {
    params.set("page", String(filters.page));
  }
  if (filters.pageSize !== undefined) {
    params.set("page_size", String(filters.pageSize));
  }
  if (filters.sort) {
    params.set("sort", filters.sort);
  }
  const query = params.toString();
  return requestJson<SalesOrderListResponse>(
    `/api/v1/sales/orders${query ? `?${query}` : ""}`,
    signal,
  );
}

export function fetchSalesOrderDetail(
  orderId: string,
  signal?: AbortSignal,
): Promise<SalesOrderDetailResponse> {
  return requestJson<SalesOrderDetailResponse>(
    `/api/v1/sales/orders/${encodeURIComponent(orderId)}`,
    signal,
  );
}

export function fetchSalesImports(
  page = 1,
  pageSize = 10,
  signal?: AbortSignal,
): Promise<SalesImportListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson<SalesImportListResponse>(
    `/api/v1/sales/imports?${params.toString()}`,
    signal,
  );
}

export function postSalesImportPreview(
  payload: SalesImportPreviewRequestPayload,
  signal?: AbortSignal,
): Promise<SalesImportPreviewResponse> {
  return requestJson<SalesImportPreviewResponse>("/api/v1/sales/imports/preview", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchSalesImportDetail(
  importId: string,
  signal?: AbortSignal,
): Promise<SalesImportDetailResponse> {
  return requestJson<SalesImportDetailResponse>(
    `/api/v1/sales/imports/${encodeURIComponent(importId)}`,
    signal,
  );
}

export function fetchSalesImportErrors(
  importId: string,
  page = 1,
  pageSize = 25,
  signal?: AbortSignal,
): Promise<SalesImportErrorListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson<SalesImportErrorListResponse>(
    `/api/v1/sales/imports/${encodeURIComponent(importId)}/errors?${params.toString()}`,
    signal,
  );
}

export function postSalesImportCommit(
  importId: string,
  signal?: AbortSignal,
): Promise<SalesImportCommitResponse> {
  return requestJson<SalesImportCommitResponse>(
    `/api/v1/sales/imports/${encodeURIComponent(importId)}/commit`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function postSalesImportRetry(
  importId: string,
  signal?: AbortSignal,
): Promise<SalesImportCommitResponse> {
  return requestJson<SalesImportCommitResponse>(
    `/api/v1/sales/imports/${encodeURIComponent(importId)}/retry`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function postSalesImportInspect(
  payload: SalesImportInspectRequestPayload,
  signal?: AbortSignal,
): Promise<SalesImportInspectResponse> {
  return requestJson<SalesImportInspectResponse>("/api/v1/sales/imports/inspect", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchSalesMappingProfiles(
  signal?: AbortSignal,
): Promise<MappingProfileListResponse> {
  return requestJson<MappingProfileListResponse>(
    "/api/v1/sales/imports/mapping-profiles",
    signal,
  );
}

export function postSalesMappingProfile(
  payload: SaveMappingProfileRequestPayload,
  signal?: AbortSignal,
): Promise<MappingProfileItem> {
  return requestJson<MappingProfileItem>("/api/v1/sales/imports/mapping-profiles", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postSalesSuggestMapping(
  payload: SuggestMappingRequestPayload,
  signal?: AbortSignal,
): Promise<SuggestMappingResponse> {
  return requestJson<SuggestMappingResponse>("/api/v1/sales/imports/suggest-mapping", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postSalesBatchCommit(
  payload: BatchCommitRequestPayload,
  signal?: AbortSignal,
): Promise<BatchCommitResponse> {
  return requestJson<BatchCommitResponse>("/api/v1/sales/imports/batch-commit", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function getSalesImportErrorsCsvUrl(importId: string): string {
  return `/api/v1/sales/imports/${encodeURIComponent(importId)}/errors.csv`;
}

export interface OperationalSalesFilters {
  status?: string;
  locationId?: string;
  paymentStatus?: string;
  owedOnly?: boolean;
  q?: string;
  dateFrom?: string;
  dateTo?: string;
  page?: number;
  pageSize?: number;
}

export function fetchOperationalSalesWorkspace(
  signal?: AbortSignal,
): Promise<OperationalSalesWorkspaceResponse> {
  return requestJson<OperationalSalesWorkspaceResponse>(
    "/api/v1/sales/operational-workspace",
    signal,
  );
}

export function postOperationalSaleQuote(
  payload: QuoteOperationalSaleRequestPayload,
  signal?: AbortSignal,
): Promise<OperationalSaleQuoteResponse> {
  return requestJson<OperationalSaleQuoteResponse>(
    "/api/v1/sales/operational-orders/quote",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchOperationalSales(
  filters: OperationalSalesFilters = {},
  signal?: AbortSignal,
): Promise<OperationalSaleOrderListResponse> {
  const params = new URLSearchParams();
  if (filters.status?.trim()) {
    params.set("status", filters.status.trim());
  }
  if (filters.locationId?.trim()) {
    params.set("location_id", filters.locationId.trim());
  }
  if (filters.paymentStatus?.trim()) {
    params.set("payment_status", filters.paymentStatus.trim());
  }
  if (filters.owedOnly) {
    params.set("owed_only", "true");
  }
  if (filters.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  if (filters.dateFrom?.trim()) {
    params.set("date_from", filters.dateFrom.trim());
  }
  if (filters.dateTo?.trim()) {
    params.set("date_to", filters.dateTo.trim());
  }
  params.set("page", String(filters.page ?? 1));
  params.set("page_size", String(filters.pageSize ?? 15));
  return requestJson<OperationalSaleOrderListResponse>(
    `/api/v1/sales/operational-orders?${params.toString()}`,
    signal,
  );
}

export function fetchOperationalSaleDetail(
  saleId: string,
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}`,
    signal,
  );
}

export function createOperationalSaleDraft(
  payload: CreateOperationalSaleRequestPayload,
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    "/api/v1/sales/operational-orders",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function updateOperationalSaleDraft(
  saleId: string,
  payload: UpdateOperationalSaleRequestPayload,
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function confirmOperationalSale(
  saleId: string,
  payload: ConfirmOperationalSaleRequestPayload = {},
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/confirm`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function cancelOperationalSale(
  saleId: string,
  payload: CancelOperationalSaleRequestPayload,
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/cancel`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function collectSalePayment(
  saleId: string,
  payload: CollectSalePaymentPayload,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/collections`,
    { method: "POST", body: payload },
  );
}

export function reverseSaleCollection(
  saleId: string,
  collectionId: string,
  reason: string,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/collections/${encodeURIComponent(collectionId)}/reverse`,
    { method: "POST", body: { reason } },
  );
}

export function publishOperationalSale(
  saleId: string,
  signal?: AbortSignal,
): Promise<OperationalSaleOrderDetail> {
  return requestJson<OperationalSaleOrderDetail>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/publish`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchOperationalSaleReceipt(
  saleId: string,
  signal?: AbortSignal,
): Promise<OperationalSaleReceiptResponse> {
  return requestJson<OperationalSaleReceiptResponse>(
    `/api/v1/sales/operational-orders/${encodeURIComponent(saleId)}/receipt`,
    signal,
  );
}

export interface ProductQueryOptions {
  q?: string;
  category?: string;
  status?: ProductStatus | "ALL";
  attentionOnly?: boolean;
  marginBand?: MarginBandFilter;
  stockLevel?: StockLevelFilter;
  publishedFilter?: PublishedOnlineFilter;
  incomplete?: IncompleteProductFilter;
  locationId?: string;
  sort?: ProductSortOption;
  page?: number;
  pageSize?: number;
}

export function fetchProducts(
  options: ProductQueryOptions = {},
  signal?: AbortSignal,
): Promise<ProductListResponse> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.status && options.status !== "ALL") {
    params.set("status", options.status);
  }
  if (options.attentionOnly) {
    params.set("attention_only", "true");
  }
  if (options.marginBand && options.marginBand !== "ALL") {
    params.set("margin_band", options.marginBand);
  }
  if (options.stockLevel && options.stockLevel !== "ALL") {
    params.set("stock_level", options.stockLevel);
  }
  if (options.publishedFilter && options.publishedFilter !== "ALL") {
    params.set("published_filter", options.publishedFilter);
  }
  if (options.incomplete && options.incomplete !== "ALL") {
    params.set("incomplete", options.incomplete);
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.sort) {
    params.set("sort", options.sort);
  }
  params.set("page", String(options.page ?? 1));
  params.set("page_size", String(options.pageSize ?? 20));
  return requestJson<ProductListResponse>(
    `/api/v1/products?${params.toString()}`,
    signal,
  );
}

export function fetchProductDetail(
  productId: string,
  signal?: AbortSignal,
  locationId?: string,
): Promise<ProductDetailResponse> {
  const query = locationId?.trim()
    ? `?location_id=${encodeURIComponent(locationId.trim())}`
    : "";
  return requestJson<ProductDetailResponse>(
    `/api/v1/products/${encodeURIComponent(productId)}${query}`,
    signal,
  );
}

export function createProductItem(
  payload: CreateProductRequestPayload,
  signal?: AbortSignal,
): Promise<ProductSummaryItem> {
  return requestJson<ProductSummaryItem>("/api/v1/products", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateProductItem(
  productId: string,
  payload: UpdateProductRequestPayload,
  signal?: AbortSignal,
): Promise<ProductSummaryItem> {
  return requestJson<ProductSummaryItem>(
    `/api/v1/products/${encodeURIComponent(productId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export async function downloadProductsCsv(
  options: Omit<ProductQueryOptions, "page" | "pageSize" | "sort"> = {},
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.status && options.status !== "ALL") {
    params.set("status", options.status);
  }
  if (options.attentionOnly) {
    params.set("attention_only", "true");
  }
  if (options.marginBand && options.marginBand !== "ALL") {
    params.set("margin_band", options.marginBand);
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  const query = params.toString();

  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/api/v1/products/export.csv${query ? `?${query}` : ""}`,
      {
        method: "GET",
        headers: {
          Accept: "text/csv, application/json",
        },
        credentials: "same-origin",
        cache: "no-store",
        signal,
      },
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể tải tệp danh mục sản phẩm. Vui lòng thử lại.",
      status: null,
      errorCode: "BACKEND_UNREACHABLE",
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    handleCentralizedAuthRedirect(response.status, errorCode);
    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể tải tệp danh mục sản phẩm. Vui lòng thử lại.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }

  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (!contentType.includes("text/csv")) {
    throw new ApiClientError({
      message: "Tệp danh mục trả về không đúng định dạng. Vui lòng thử lại.",
      status: 502,
      errorCode: "INVALID_UPSTREAM_RESPONSE",
      isNetworkError: false,
    });
  }

  const disposition = response.headers.get("content-disposition") ?? "";
  const match = disposition.match(/filename="([a-z0-9._-]+\.csv)"/i);
  const filename = match ? match[1] : "danh-muc-san-pham.csv";
  const blob = await response.blob();
  return { blob, filename };
}

export async function downloadProductsXlsx(
  options: Omit<ProductQueryOptions, "page" | "pageSize" | "sort"> & {
    publishedOnly?: boolean;
  } = {},
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.status && options.status !== "ALL") {
    params.set("status", options.status);
  }
  if (options.attentionOnly) {
    params.set("attention_only", "true");
  }
  if (options.marginBand && options.marginBand !== "ALL") {
    params.set("margin_band", options.marginBand);
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.publishedOnly) {
    params.set("published_only", "true");
  }
  const query = params.toString();

  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/api/v1/products/export.xlsx${query ? `?${query}` : ""}`,
      {
        method: "GET",
        headers: {
          Accept:
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json",
        },
        credentials: "same-origin",
        cache: "no-store",
        signal,
      },
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể tải tệp Excel danh mục sản phẩm. Vui lòng thử lại.",
      status: null,
      errorCode: "BACKEND_UNREACHABLE",
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    handleCentralizedAuthRedirect(response.status, errorCode);
    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể tải tệp Excel danh mục sản phẩm. Vui lòng thử lại.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }

  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (
    !contentType.includes(
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
  ) {
    throw new ApiClientError({
      message: "Tệp Excel danh mục trả về không đúng định dạng. Vui lòng thử lại.",
      status: 502,
      errorCode: "INVALID_UPSTREAM_RESPONSE",
      isNetworkError: false,
    });
  }

  const disposition = response.headers.get("content-disposition") ?? "";
  const match = disposition.match(/filename="([a-z0-9._-]+\.xlsx)"/i);
  const filename = match ? match[1] : "danh-muc-san-pham.xlsx";
  const blob = await response.blob();
  return { blob, filename };
}

export async function downloadInventoryXlsx(
  options: {
    q?: string;
    locationId?: string;
    category?: string;
    stockLevel?: string;
  } = {},
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.stockLevel && options.stockLevel !== "ALL") {
    params.set("stock_level", options.stockLevel);
  }
  const query = params.toString();

  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/api/v1/inventory/export.xlsx${query ? `?${query}` : ""}`,
      {
        method: "GET",
        headers: {
          Accept:
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/json",
        },
        credentials: "same-origin",
        cache: "no-store",
        signal,
      },
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể tải tệp Excel tồn kho. Vui lòng thử lại.",
      status: null,
      errorCode: "BACKEND_UNREACHABLE",
      isNetworkError: true,
    });
  }

  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    handleCentralizedAuthRedirect(response.status, errorCode);
    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể tải tệp Excel tồn kho. Vui lòng thử lại.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }

  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (
    !contentType.includes(
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
  ) {
    throw new ApiClientError({
      message: "Tệp Excel tồn kho trả về không đúng định dạng. Vui lòng thử lại.",
      status: 502,
      errorCode: "INVALID_UPSTREAM_RESPONSE",
      isNetworkError: false,
    });
  }

  const disposition = response.headers.get("content-disposition") ?? "";
  const match = disposition.match(/filename="([a-z0-9._-]+\.xlsx)"/i);
  const filename = match ? match[1] : "ton-kho-chi-nhanh.xlsx";
  const blob = await response.blob();
  return { blob, filename };
}

export function fetchCategoryTree(signal?: AbortSignal): Promise<CategoryTreeResponse> {
  return requestJson<CategoryTreeResponse>("/api/v1/products/categories", signal);
}

export function createCategoryItem(
  payload: CreateCategoryPayload,
  signal?: AbortSignal,
): Promise<CategoryTreeItem> {
  return requestJson<CategoryTreeItem>("/api/v1/products/categories", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateCategoryItem(
  categoryId: string,
  payload: UpdateCategoryPayload,
  signal?: AbortSignal,
): Promise<CategoryTreeItem> {
  return requestJson<CategoryTreeItem>(
    `/api/v1/products/categories/${encodeURIComponent(categoryId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function fetchPriceLists(signal?: AbortSignal): Promise<PriceListCollectionResponse> {
  return requestJson<PriceListCollectionResponse>("/api/v1/products/price-lists", signal);
}

export function createPriceList(
  payload: CreatePriceListPayload,
  signal?: AbortSignal,
): Promise<PriceListSummary> {
  return requestJson<PriceListSummary>("/api/v1/products/price-lists", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function upsertPriceListItem(
  priceListId: string,
  payload: UpsertPriceListItemPayload,
  signal?: AbortSignal,
): Promise<PriceListItemEntry> {
  return requestJson<PriceListItemEntry>(
    `/api/v1/products/price-lists/${encodeURIComponent(priceListId)}/items`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function replacePriceListItem(
  item: Pick<PriceListItemEntry, "price_list_id" | "price_item_id">,
  payload: ReplacePriceListItemPayload,
): Promise<PriceListItemEntry> {
  return requestJson<PriceListItemEntry>(
    `/api/v1/products/price-lists/${encodeURIComponent(item.price_list_id)}/items/${encodeURIComponent(item.price_item_id)}/replace`,
    { method: "POST", body: payload },
  );
}

export function endPriceListItem(
  item: Pick<PriceListItemEntry, "price_list_id" | "price_item_id">,
  payload: EndPriceListItemPayload,
): Promise<EndPriceListItemResponse> {
  return requestJson<EndPriceListItemResponse>(
    `/api/v1/products/price-lists/${encodeURIComponent(item.price_list_id)}/items/${encodeURIComponent(item.price_item_id)}/end`,
    { method: "POST", body: payload },
  );
}

export function postProductImportPreview(
  payload: ProductImportPreviewRequestPayload,
  signal?: AbortSignal,
): Promise<ProductImportPreviewResponse> {
  return requestJson<ProductImportPreviewResponse>("/api/v1/products/preview", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postProductImportCommit(
  importId: string,
  signal?: AbortSignal,
): Promise<ProductImportCommitResponse> {
  return requestJson<ProductImportCommitResponse>(
    `/api/v1/products/preview/${encodeURIComponent(importId)}/commit`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchProductImportErrors(
  importId: string,
  page = 1,
  pageSize = 25,
  signal?: AbortSignal,
): Promise<ProductImportErrorListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson<ProductImportErrorListResponse>(
    `/api/v1/products/preview/${encodeURIComponent(importId)}/errors?${params.toString()}`,
    signal,
  );
}

export function fetchOrgLocations(
  includeInactive = false,
  signal?: AbortSignal,
): Promise<OrgLocationsResponse> {
  const query = includeInactive ? "?include_inactive=true" : "";
  return requestJson<OrgLocationsResponse>(`/api/v1/org/locations${query}`, signal);
}

export const ALERTS_REFRESH_EVENT = "retail:alerts-refresh";
export const NOTIFICATIONS_REFRESH_EVENT = "retail:notifications-refresh";

export function dispatchAlertsRefreshEvent(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(ALERTS_REFRESH_EVENT));
    window.dispatchEvent(new CustomEvent(NOTIFICATIONS_REFRESH_EVENT));
  }
}

export function fetchNavigationNotificationSummary(
  signal?: AbortSignal,
): Promise<NavigationNotificationSummaryResponse> {
  return requestJson<NavigationNotificationSummaryResponse>(
    "/api/v1/alerts/navigation-summary",
    { signal },
  );
}

export function fetchAlertsInboxSummary(
  options: { locationId?: string; limit?: number } = {},
  signal?: AbortSignal,
): Promise<AlertInboxSummaryResponse> {
  const params = new URLSearchParams();
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (typeof options.limit === "number") {
    params.set("limit", String(options.limit));
  }
  const qs = params.toString();
  return requestJson<AlertInboxSummaryResponse>(
    `/api/v1/alerts/inbox/summary${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export interface AlertsWorkspaceQueryOptions {
  locationId?: string;
  severity?: AlertSeverity;
  lifecycleStatus?: AlertLifecycleStatus;
  sourceDomain?: string;
  inboxFilter?: string;
  taskStatus?: OperationalTaskStatus;
  assigneeFilter?: string;
}

export function fetchAlertsWorkspace(
  options: AlertsWorkspaceQueryOptions = {},
  signal?: AbortSignal,
): Promise<AlertsWorkspaceResponse> {
  const params = new URLSearchParams();
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.severity) {
    params.set("severity", options.severity);
  }
  if (options.lifecycleStatus) {
    params.set("lifecycle_status", options.lifecycleStatus);
  }
  if (options.sourceDomain?.trim() && options.sourceDomain !== "ALL") {
    params.set("source_domain", options.sourceDomain.trim());
  }
  if (options.inboxFilter && options.inboxFilter !== "ALL") {
    params.set("inbox_filter", options.inboxFilter);
  }
  if (options.taskStatus) {
    params.set("task_status", options.taskStatus);
  }
  if (options.assigneeFilter && options.assigneeFilter !== "ALL") {
    params.set("assignee_filter", options.assigneeFilter);
  }
  const qs = params.toString();
  return requestJson<AlertsWorkspaceResponse>(
    `/api/v1/alerts/workspace${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function triggerAlertEvaluation(
  signal?: AbortSignal,
): Promise<AlertEvaluationSummaryResponse> {
  return requestJson<AlertEvaluationSummaryResponse>("/api/v1/alerts/evaluate", {
    method: "POST",
    body: {},
    signal,
  });
}

export function markAllAlertsRead(
  locationId?: string,
  signal?: AbortSignal,
): Promise<MarkAllAlertsReadResponse> {
  const params = new URLSearchParams();
  if (locationId?.trim()) {
    params.set("location_id", locationId.trim());
  }
  const qs = params.toString();
  return requestJson<MarkAllAlertsReadResponse>(
    `/api/v1/alerts/inbox/read-all${qs ? `?${qs}` : ""}`,
    {
      method: "POST",
      signal,
    },
  );
}

export function markAlertReadState(
  alertId: string,
  isRead: boolean,
  signal?: AbortSignal,
): Promise<AlertInboxItem> {
  return requestJson<AlertInboxItem>(
    `/api/v1/alerts/events/${encodeURIComponent(alertId)}/read`,
    {
      method: "POST",
      body: { is_read: isRead },
      signal,
    },
  );
}

export function snoozeAlertEvent(
  alertId: string,
  snoozeMinutes: number,
  reason?: string,
  signal?: AbortSignal,
): Promise<AlertInboxItem> {
  return requestJson<AlertInboxItem>(
    `/api/v1/alerts/events/${encodeURIComponent(alertId)}/snooze`,
    {
      method: "POST",
      body: {
        snooze_minutes: snoozeMinutes,
        ...(reason ? { reason } : {}),
      },
      signal,
    },
  );
}

export function triageAlertEvent(
  alertId: string,
  action: AlertTriageAction,
  note?: string,
  signal?: AbortSignal,
): Promise<AlertInboxItem> {
  return requestJson<AlertInboxItem>(
    `/api/v1/alerts/events/${encodeURIComponent(alertId)}/triage`,
    {
      method: "POST",
      body: {
        action,
        ...(note ? { note } : {}),
      },
      signal,
    },
  );
}

export function createOperationalTask(
  payload: CreateOperationalTaskPayload,
  signal?: AbortSignal,
): Promise<OperationalTaskItem> {
  return requestJson<OperationalTaskItem>("/api/v1/alerts/tasks", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateOperationalTask(
  taskId: string,
  payload: UpdateOperationalTaskPayload,
  signal?: AbortSignal,
): Promise<OperationalTaskItem> {
  return requestJson<OperationalTaskItem>(
    `/api/v1/alerts/tasks/${encodeURIComponent(taskId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function addOperationalTaskNote(
  taskId: string,
  note: string,
  signal?: AbortSignal,
): Promise<OperationalTaskItem> {
  return requestJson<OperationalTaskItem>(
    `/api/v1/alerts/tasks/${encodeURIComponent(taskId)}/notes`,
    {
      method: "POST",
      body: { note },
      signal,
    },
  );
}

export function updateAlertRuleConfig(
  ruleCode: string,
  payload: UpdateAlertRuleConfigPayload,
  signal?: AbortSignal,
): Promise<AlertRuleConfigItem> {
  return requestJson<AlertRuleConfigItem>(
    `/api/v1/alerts/rules/${encodeURIComponent(ruleCode)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function updateAlertChannelPreferences(
  payload: UpdateAlertChannelPreferencePayload,
  signal?: AbortSignal,
): Promise<AlertChannelPreferencePublic> {
  return requestJson<AlertChannelPreferencePublic>(
    "/api/v1/alerts/channels/preferences",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function testAlertChannelDispatch(
  channel: AlertChannelType,
  alertId?: string,
  signal?: AbortSignal,
): Promise<AlertChannelDeliveryLogItem> {
  return requestJson<AlertChannelDeliveryLogItem>(
    "/api/v1/alerts/channels/test-dispatch",
    {
      method: "POST",
      body: {
        channel,
        ...(alertId ? { alert_id: alertId } : {}),
      },
      signal,
    },
  );
}

export function fetchScenariosWorkspace(
  signal?: AbortSignal,
): Promise<ScenarioWorkspaceResponse> {
  return requestJson<ScenarioWorkspaceResponse>(
    "/api/v1/scenarios/workspace",
    signal,
  );
}

export function previewWhatIfScenario(
  payload: ScenarioPreviewPayload,
  signal?: AbortSignal,
): Promise<ScenarioPreviewResponse> {
  return requestJson<ScenarioPreviewResponse>("/api/v1/scenarios/preview", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function createWhatIfScenario(
  payload: CreateScenarioPayload,
  signal?: AbortSignal,
): Promise<ScenarioDetailResponse> {
  return requestJson<ScenarioDetailResponse>("/api/v1/scenarios", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchWhatIfScenarioDetail(
  scenarioId: string,
  signal?: AbortSignal,
): Promise<ScenarioDetailResponse> {
  return requestJson<ScenarioDetailResponse>(
    `/api/v1/scenarios/${encodeURIComponent(scenarioId)}`,
    signal,
  );
}

export function updateWhatIfScenario(
  scenarioId: string,
  payload: UpdateScenarioPayload,
  signal?: AbortSignal,
): Promise<ScenarioDetailResponse> {
  return requestJson<ScenarioDetailResponse>(
    `/api/v1/scenarios/${encodeURIComponent(scenarioId)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export async function deleteWhatIfScenario(
  scenarioId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/scenarios/${encodeURIComponent(scenarioId)}`,
    {
      method: "DELETE",
      credentials: "same-origin",
      cache: "no-store",
      signal,
    },
  );
  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    const errorCode = errorPayload?.error_code || "HTTP_ERROR";
    handleCentralizedAuthRedirect(response.status, errorCode);
    throw new ApiClientError({
      message:
        errorPayload?.message ||
        "Không thể xóa phương án mô phỏng lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function shareWhatIfScenario(
  scenarioId: string,
  payload: ShareScenarioPayload,
  signal?: AbortSignal,
): Promise<ScenarioSummaryItem> {
  return requestJson<ScenarioSummaryItem>(
    `/api/v1/scenarios/${encodeURIComponent(scenarioId)}/share`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function compareWhatIfScenarios(
  scenarioIds: string[],
  signal?: AbortSignal,
): Promise<ScenarioComparisonResponse> {
  return requestJson<ScenarioComparisonResponse>("/api/v1/scenarios/compare", {
    method: "POST",
    body: { scenario_ids: scenarioIds },
    signal,
  });
}

export function explainWhatIfScenario(
  payload: ExplainScenarioPayload,
  signal?: AbortSignal,
): Promise<ScenarioExplainResponse> {
  return requestJson<ScenarioExplainResponse>("/api/v1/scenarios/explain", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateOverviewScenarioSelection(
  scenarioId: string | null,
  signal?: AbortSignal,
): Promise<ScenarioOverviewSelectionResponse> {
  return requestJson<ScenarioOverviewSelectionResponse>(
    "/api/v1/scenarios/overview-selection",
    {
      method: "PUT",
      body: { scenario_id: scenarioId },
      signal,
    },
  );
}

export function fetchDecisionsWorkspace(
  signalOrLocation?: AbortSignal | string,
  signal?: AbortSignal,
): Promise<DecisionWorkspaceResponse> {
  const isLoc = typeof signalOrLocation === "string";
  const locationId = isLoc ? signalOrLocation.trim() : "";
  const effectiveSignal = isLoc ? signal : signalOrLocation;
  const suffix = locationId
    ? `?location_id=${encodeURIComponent(locationId)}`
    : "";
  return requestJson<DecisionWorkspaceResponse>(
    `/api/v1/decisions/workspace${suffix}`,
    effectiveSignal,
  );
}

export function createDecisionProposal(
  payload: CreateDecisionProposalPayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>("/api/v1/decisions/proposals", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchDecisionProposalDetail(
  proposalId: string,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}`,
    signal,
  );
}

export function createDecisionProposalVersion(
  proposalId: string,
  payload: CreateProposalVersionPayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/versions`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function submitDecisionProposal(
  proposalId: string,
  payload: SubmitDecisionProposalPayload = {},
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/submit`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function approveDecisionProposal(
  proposalId: string,
  payload: ApproveDecisionProposalPayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/approve`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function rejectDecisionProposal(
  proposalId: string,
  payload: RejectDecisionProposalPayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/reject`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function assignDecisionProposal(
  proposalId: string,
  payload: AssignDecisionProposalPayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/assign`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function executeDecisionProposalAction(
  proposalId: string,
  payload: ExecuteProposalActionPayload = {},
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/execute-action`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function evaluateDecisionProposalOutcome(
  proposalId: string,
  payload: EvaluateProposalOutcomePayload,
  signal?: AbortSignal,
): Promise<DecisionProposalDetailResponse> {
  return requestJson<DecisionProposalDetailResponse>(
    `/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/outcomes/evaluate`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

// =============================================================================
// STOCK-28: Sổ kho, kiểm kê, chuyển kho và mở sổ kỳ đầu
// =============================================================================

export function fetchStockWorkspace(
  signal?: AbortSignal,
): Promise<StockWorkspaceResponse> {
  return requestJson<StockWorkspaceResponse>("/api/v1/inventory/workspace", {
    signal,
  });
}

export function fetchStockBalances(
  params?: {
    q?: string;
    locationId?: string;
    category?: string;
    stockLevel?: LedgerStockLevelFilter;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<StockBalancesListResponse> {
  const sp = new URLSearchParams();
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.category?.trim()) {
    sp.set("category", params.category.trim());
  }
  if (params?.stockLevel) {
    sp.set("stock_level", params.stockLevel);
  }
  if (params?.page) {
    sp.set("page", String(params.page));
  }
  if (params?.pageSize) {
    sp.set("page_size", String(params.pageSize));
  }
  const qs = sp.toString();
  return requestJson<StockBalancesListResponse>(
    `/api/v1/inventory/balances${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchStockBalanceDetail(
  locationId: string,
  productId: string,
  signal?: AbortSignal,
): Promise<StockBalanceDetailResponse> {
  return requestJson<StockBalanceDetailResponse>(
    `/api/v1/inventory/balances/${encodeURIComponent(locationId)}/${encodeURIComponent(productId)}`,
    { signal },
  );
}

export function fetchInventoryLots(
  params?: {
    locationId?: string;
    productId?: string;
    bucket?: InventoryLotExpiryBucket | "";
    q?: string;
    includeDepleted?: boolean;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<InventoryLotsListResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.productId?.trim()) {
    sp.set("product_id", params.productId.trim());
  }
  if (params?.bucket) {
    sp.set("bucket", params.bucket);
  }
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.includeDepleted) {
    sp.set("include_depleted", "true");
  }
  if (params?.page) {
    sp.set("page", String(params.page));
  }
  if (params?.pageSize) {
    sp.set("page_size", String(params.pageSize));
  }
  const qs = sp.toString();
  return requestJson<InventoryLotsListResponse>(
    `/api/v1/inventory/lots${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function createInventoryLotRecord(
  payload: {
    location_id: string;
    product_id: string;
    lot_code: string;
    quantity: number;
    manufactured_date?: string | null;
    expiry_date?: string | null;
    expiry_date_type?: "EXPIRY" | "BEST_BEFORE" | "NONE";
    note?: string | null;
    idempotency_key?: string | null;
  },
  signal?: AbortSignal,
): Promise<InventoryLotRecord> {
  return requestJson<InventoryLotRecord>("/api/v1/inventory/lots", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateInventoryLotRecordStatus(
  lotPublicId: string,
  payload: {
    action: "QUARANTINE" | "RELEASE" | "INSPECT";
    quarantined_quantity?: number | null;
    note: string;
  },
  signal?: AbortSignal,
): Promise<InventoryLotRecord> {
  return requestJson<InventoryLotRecord>(
    `/api/v1/inventory/lots/${encodeURIComponent(lotPublicId)}/status`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchStockMovements(
  params?: {
    locationId?: string;
    productId?: string;
    movementType?: StockLedgerMovementType | "";
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<StockMovementsListResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.productId?.trim()) {
    sp.set("product_id", params.productId.trim());
  }
  if (params?.movementType) {
    sp.set("movement_type", params.movementType);
  }
  if (params?.page) {
    sp.set("page", String(params.page));
  }
  if (params?.pageSize) {
    sp.set("page_size", String(params.pageSize));
  }
  const qs = sp.toString();
  return requestJson<StockMovementsListResponse>(
    `/api/v1/inventory/movements${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchCutoverStatus(
  signal?: AbortSignal,
): Promise<CutoverResponse> {
  return requestJson<CutoverResponse>("/api/v1/inventory/cutover", { signal });
}

export function stageOpeningCutover(
  notes?: string | null,
  signal?: AbortSignal,
): Promise<CutoverResponse> {
  return requestJson<CutoverResponse>("/api/v1/inventory/cutover/stage", {
    method: "POST",
    body: { notes: notes ?? null },
    signal,
  });
}

export function applyOpeningCutover(
  cutoverId: string,
  signal?: AbortSignal,
): Promise<CutoverResponse> {
  return requestJson<CutoverResponse>(
    `/api/v1/inventory/cutover/${encodeURIComponent(cutoverId)}/apply`,
    { method: "POST", body: {}, signal },
  );
}

export function fetchStockReconciliation(
  signal?: AbortSignal,
): Promise<StockReconcileResponse> {
  return requestJson<StockReconcileResponse>("/api/v1/inventory/reconcile", {
    signal,
  });
}

export function fetchStocktakes(
  signal?: AbortSignal,
): Promise<StocktakeListResponse> {
  return requestJson<StocktakeListResponse>("/api/v1/inventory/stocktakes", {
    signal,
  });
}

export function fetchStocktakeDetail(
  stocktakeId: string,
  signal?: AbortSignal,
): Promise<StocktakeSessionItem> {
  return requestJson<StocktakeSessionItem>(
    `/api/v1/inventory/stocktakes/${encodeURIComponent(stocktakeId)}`,
    { signal },
  );
}

export function createStocktakeSession(
  payload: CreateStocktakeRequest,
  signal?: AbortSignal,
): Promise<StocktakeSessionItem> {
  return requestJson<StocktakeSessionItem>("/api/v1/inventory/stocktakes", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postStocktakeSession(
  stocktakeId: string,
  payload: PostStocktakeRequest = {},
  signal?: AbortSignal,
): Promise<StocktakeSessionItem> {
  return requestJson<StocktakeSessionItem>(
    `/api/v1/inventory/stocktakes/${encodeURIComponent(stocktakeId)}/post`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchStockTransfers(
  signal?: AbortSignal,
): Promise<StockTransferListResponse> {
  return requestJson<StockTransferListResponse>("/api/v1/inventory/transfers?finished_lines=false", {
    signal,
  });
}

export function fetchStockTransfer(transferId: string, signal?: AbortSignal): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>(`/api/v1/inventory/transfers/${encodeURIComponent(transferId)}`, {
    signal,
  });
}

export function createStockTransfer(
  payload: CreateTransferRequest,
  signal?: AbortSignal,
): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>("/api/v1/inventory/transfers", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function quickExecuteStockTransfer(
  payload: QuickExecuteTransferRequest,
  signal?: AbortSignal,
): Promise<QuickExecuteTransferResponse> {
  return requestJson<QuickExecuteTransferResponse>("/api/v1/inventory/transfers/quick-execute", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function dispatchStockTransfer(
  transferId: string,
  payload: DispatchTransferRequest,
  signal?: AbortSignal,
): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>(
    `/api/v1/inventory/transfers/${encodeURIComponent(transferId)}/dispatch`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchTransferLotOptions(
  transferId: string,
  signal?: AbortSignal,
): Promise<TransferLotOptionsResponse> {
  return requestJson<TransferLotOptionsResponse>(
    `/api/v1/inventory/transfers/${encodeURIComponent(transferId)}/lot-options`,
    { signal },
  );
}

export function cancelStockTransfer(
  transferId: string,
  reason: string,
  signal?: AbortSignal,
): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>(
    `/api/v1/inventory/transfers/${encodeURIComponent(transferId)}/cancel`,
    { method: "POST", body: { reason }, signal },
  );
}

export function receiveStockTransfer(
  transferId: string,
  payload: ReceiveTransferRequest,
  signal?: AbortSignal,
): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>(
    `/api/v1/inventory/transfers/${encodeURIComponent(transferId)}/receive`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchStockAdjustmentDocs(
  params?: { locationId?: string; docType?: StockAdjustmentDocType | "" },
  signal?: AbortSignal,
): Promise<StockAdjustmentDocsListResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.docType) {
    sp.set("doc_type", params.docType);
  }
  const qs = sp.toString();
  return requestJson<StockAdjustmentDocsListResponse>(
    `/api/v1/inventory/documents${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function createStockAdjustmentDoc(
  payload: CreateAdjustmentDocRequest,
  signal?: AbortSignal,
): Promise<StockAdjustmentDocItem> {
  return requestJson<StockAdjustmentDocItem>("/api/v1/inventory/documents", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function reverseStockAdjustmentDoc(
  docId: string,
  payload: ReverseAdjustmentDocRequest,
  signal?: AbortSignal,
): Promise<StockAdjustmentDocItem> {
  return requestJson<StockAdjustmentDocItem>(
    `/api/v1/inventory/documents/${encodeURIComponent(docId)}/reverse`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchPurchasingWorkspace(
  signal?: AbortSignal,
): Promise<PurchasingWorkspaceResponse> {
  return requestJson<PurchasingWorkspaceResponse>("/api/v1/purchasing/workspace", {
    signal,
  });
}

export function fetchSuppliers(
  params?: { q?: string; status?: "ACTIVE" | "INACTIVE" | "" },
  signal?: AbortSignal,
): Promise<SupplierListResponse> {
  const sp = new URLSearchParams();
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.status) {
    sp.set("status", params.status);
  }
  const qs = sp.toString();
  return requestJson<SupplierListResponse>(
    `/api/v1/purchasing/suppliers${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function createSupplier(
  payload: CreateSupplierRequest,
  signal?: AbortSignal,
): Promise<SupplierItem> {
  return requestJson<SupplierItem>("/api/v1/purchasing/suppliers", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchSupplierTerms(
  params?: { supplierId?: string; productId?: string; activeOnly?: boolean },
  signal?: AbortSignal,
): Promise<SupplierTermListResponse> {
  const sp = new URLSearchParams();
  if (params?.supplierId?.trim()) {
    sp.set("supplier_id", params.supplierId.trim());
  }
  if (params?.productId?.trim()) {
    sp.set("product_id", params.productId.trim());
  }
  if (params?.activeOnly) {
    sp.set("active_only", "true");
  }
  const qs = sp.toString();
  return requestJson<SupplierTermListResponse>(
    `/api/v1/purchasing/terms${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function createSupplierTerm(
  payload: CreateSupplierTermRequest,
  signal?: AbortSignal,
): Promise<SupplierProductTermItem> {
  return requestJson<SupplierProductTermItem>("/api/v1/purchasing/terms", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchPurchaseOrders(
  params?: { status?: string; locationId?: string; supplierId?: string },
  signal?: AbortSignal,
): Promise<PurchaseOrderListResponse> {
  const sp = new URLSearchParams();
  if (params?.status?.trim()) {
    sp.set("status", params.status.trim());
  }
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.supplierId?.trim()) {
    sp.set("supplier_id", params.supplierId.trim());
  }
  const qs = sp.toString();
  return requestJson<PurchaseOrderListResponse>(
    `/api/v1/purchasing/orders${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchPurchaseOrderDetail(
  poId: string,
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}`,
    { signal },
  );
}

export function createPurchaseOrder(
  payload: CreatePurchaseOrderRequest,
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>("/api/v1/purchasing/orders", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function submitPurchaseOrder(
  poId: string,
  payload: PurchaseOrderActionRequest = {},
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}/submit`,
    { method: "POST", body: payload, signal },
  );
}

export function approvePurchaseOrder(
  poId: string,
  payload: PurchaseOrderActionRequest = {},
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}/approve`,
    { method: "POST", body: payload, signal },
  );
}

export function closePurchaseOrderRemaining(
  poId: string,
  payload: PurchaseOrderActionRequest = {},
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}/close`,
    { method: "POST", body: payload, signal },
  );
}

export function cancelPurchaseOrder(
  poId: string,
  payload: PurchaseOrderActionRequest = {},
  signal?: AbortSignal,
): Promise<PurchaseOrderItem> {
  return requestJson<PurchaseOrderItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}/cancel`,
    { method: "POST", body: payload, signal },
  );
}

export function fetchGoodsReceipts(
  params?: { poId?: string; locationId?: string },
  signal?: AbortSignal,
): Promise<GoodsReceiptListResponse> {
  const sp = new URLSearchParams();
  if (params?.poId?.trim()) {
    sp.set("po_id", params.poId.trim());
  }
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  const qs = sp.toString();
  return requestJson<GoodsReceiptListResponse>(
    `/api/v1/purchasing/receipts${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function postGoodsReceipt(
  poId: string,
  payload: PostGoodsReceiptRequest,
  signal?: AbortSignal,
): Promise<GoodsReceiptItem> {
  return requestJson<GoodsReceiptItem>(
    `/api/v1/purchasing/orders/${encodeURIComponent(poId)}/receipts`,
    { method: "POST", body: payload, signal },
  );
}

export function fetchVendorReturns(
  params?: { receiptId?: string },
  signal?: AbortSignal,
): Promise<VendorReturnListResponse> {
  const sp = new URLSearchParams();
  if (params?.receiptId?.trim()) {
    sp.set("receipt_id", params.receiptId.trim());
  }
  const qs = sp.toString();
  return requestJson<VendorReturnListResponse>(
    `/api/v1/purchasing/vendor-returns${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function postVendorReturn(
  receiptId: string,
  payload: PostVendorReturnRequest,
  signal?: AbortSignal,
): Promise<VendorReturnItem> {
  return requestJson<VendorReturnItem>(
    `/api/v1/purchasing/receipts/${encodeURIComponent(receiptId)}/vendor-returns`,
    { method: "POST", body: payload, signal },
  );
}

export function fetchPurchaseCostSnapshots(
  params?: { locationId?: string; productId?: string },
  signal?: AbortSignal,
): Promise<PurchaseCostSnapshotListResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.productId?.trim()) {
    sp.set("product_id", params.productId.trim());
  }
  const qs = sp.toString();
  return requestJson<PurchaseCostSnapshotListResponse>(
    `/api/v1/purchasing/cost-snapshots${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function createQuickReceipt(
  payload: CreateQuickReceiptRequest,
  signal?: AbortSignal,
): Promise<QuickReceiptResponse> {
  return requestJson<QuickReceiptResponse>("/api/v1/purchasing/quick-receipts", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function recordReceiptPayment(
  receiptId: string,
  payload: CreateReceiptPaymentRequest,
  signal?: AbortSignal,
): Promise<ReceiptPaymentResponse> {
  return requestJson<ReceiptPaymentResponse>(
    `/api/v1/purchasing/receipts/${encodeURIComponent(receiptId)}/payments`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchSupplierDisbursements(
  params?: {
    startDate?: string;
    endDate?: string;
    locationId?: string;
    supplierId?: string;
    paymentMethod?: DisbursementPaymentMethod | "";
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<SupplierDisbursementListResponse> {
  const sp = new URLSearchParams();
  if (params?.startDate?.trim()) sp.set("start_date", params.startDate.trim());
  if (params?.endDate?.trim()) sp.set("end_date", params.endDate.trim());
  if (params?.locationId?.trim()) sp.set("location_id", params.locationId.trim());
  if (params?.supplierId?.trim()) sp.set("supplier_id", params.supplierId.trim());
  if (params?.paymentMethod) sp.set("payment_method", params.paymentMethod);
  if (params?.limit) sp.set("limit", String(params.limit));
  const qs = sp.toString();
  return requestJson<SupplierDisbursementListResponse>(
    `/api/v1/purchasing/disbursements${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchPurchasingCashflowSummary(
  params?: {
    startDate?: string;
    endDate?: string;
    preset?: CashflowPeriodPreset;
    locationId?: string | null;
    bypassCache?: boolean;
  },
  signal?: AbortSignal,
): Promise<PurchasingCashflowSummaryResponse> {
  const sp = new URLSearchParams();
  if (params?.startDate?.trim()) sp.set("start_date", params.startDate.trim());
  if (params?.endDate?.trim()) sp.set("end_date", params.endDate.trim());
  if (params?.preset) sp.set("preset", params.preset);
  if (params?.locationId?.trim()) sp.set("location_id", params.locationId.trim());
  const qs = sp.toString();
  return requestJson<PurchasingCashflowSummaryResponse>(
    `/api/v1/purchasing/cashflow-summary${qs ? `?${qs}` : ""}`,
    {
      signal,
      bypassCache: params?.bypassCache ?? params?.preset === "today",
    },
  );
}

// =============================================================================
// FINANCE-31: Khách trả hàng, giá vốn bình quân tại lúc xuất và lợi nhuận gộp
// =============================================================================

export interface ProfitabilityQueryFilters {
  startDate?: string;
  endDate?: string;
  locationId?: string;
  category?: string;
  productId?: string;
}

export function fetchProfitabilityReport(
  filters: ProfitabilityQueryFilters = {},
  signal?: AbortSignal,
): Promise<ProfitabilityReportResponse> {
  const sp = new URLSearchParams();
  if (filters.startDate?.trim()) {
    sp.set("start_date", filters.startDate.trim());
  }
  if (filters.endDate?.trim()) {
    sp.set("end_date", filters.endDate.trim());
  }
  if (filters.locationId?.trim()) {
    sp.set("location_id", filters.locationId.trim());
  }
  if (filters.category?.trim()) {
    sp.set("category", filters.category.trim());
  }
  if (filters.productId?.trim()) {
    sp.set("product_id", filters.productId.trim());
  }
  const qs = sp.toString();
  return requestJson<ProfitabilityReportResponse>(
    `/api/v1/finance/profitability${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchInventoryCostCoverage(
  params?: { locationId?: string; category?: string; q?: string },
  signal?: AbortSignal,
): Promise<InventoryValuationCoverageResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.category?.trim()) {
    sp.set("category", params.category.trim());
  }
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  const qs = sp.toString();
  return requestJson<InventoryValuationCoverageResponse>(
    `/api/v1/finance/cost-coverage${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function fetchCostDeclarations(
  productId: string,
  signal?: AbortSignal,
): Promise<ProductCostDeclarationsResponse> {
  return requestJson<ProductCostDeclarationsResponse>(
    `/api/v1/finance/cost-declarations?${new URLSearchParams({ product_id: productId })}`,
    { signal },
  );
}

export function createCostDeclaration(payload: CreateCostDeclarationPayload): Promise<CostDeclarationItem> {
  return requestJson<CostDeclarationItem>("/api/v1/finance/cost-declarations", { method: "POST", body: payload });
}

export function downloadCostDeclarationTemplate(locationId?: string): Promise<ReportCsvDownloadResult> {
  const query = locationId ? `?${new URLSearchParams({ location_id: locationId })}` : "";
  return downloadBinaryAttachment(`/api/v1/finance/cost-declarations/template.xlsx${query}`, "khai-gia-von.xlsx");
}

export function previewCostDeclarationFile(payload: {
  filename: string;
  file_content_base64: string;
  reason: string;
}): Promise<CostDeclarationFilePreview> {
  return requestJson<CostDeclarationFilePreview>("/api/v1/finance/cost-declarations/file-preview", {
    method: "POST",
    body: payload,
  });
}

export function createCostDeclarations(
  items: CreateCostDeclarationPayload[],
): Promise<{ results: CostDeclarationBatchResult[] }> {
  return requestJson<{ results: CostDeclarationBatchResult[] }>("/api/v1/finance/cost-declarations/batch", {
    method: "POST",
    body: { items },
  });
}

export function voidCostDeclaration(declarationId: string, reason: string): Promise<CostDeclarationItem> {
  return requestJson<CostDeclarationItem>(
    `/api/v1/finance/cost-declarations/${encodeURIComponent(declarationId)}/void`,
    { method: "POST", body: { reason } },
  );
}

export function fetchReturnableSales(
  params?: { locationId?: string; q?: string; onlyWithRemaining?: boolean },
  signal?: AbortSignal,
): Promise<ReturnableSalesListResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.onlyWithRemaining) {
    sp.set("only_with_remaining", "true");
  }
  const qs = sp.toString();
  return requestJson<ReturnableSalesListResponse>(
    `/api/v1/finance/returnable-sales${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function postCustomerReturnQuote(
  payload: CustomerReturnQuoteRequestPayload,
  signal?: AbortSignal,
): Promise<CustomerReturnQuoteResponse> {
  return requestJson<CustomerReturnQuoteResponse>(
    "/api/v1/finance/returns/quote",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export interface CustomerReturnsQueryFilters {
  locationId?: string;
  refundStatus?: string;
  itemCondition?: string;
  q?: string;
  dateFrom?: string;
  dateTo?: string;
  page?: number;
  pageSize?: number;
}

export function fetchCustomerReturns(
  filters: CustomerReturnsQueryFilters = {},
  signal?: AbortSignal,
): Promise<CustomerReturnsListResponse> {
  const sp = new URLSearchParams();
  if (filters.locationId?.trim()) {
    sp.set("location_id", filters.locationId.trim());
  }
  if (filters.refundStatus?.trim()) {
    sp.set("refund_status", filters.refundStatus.trim());
  }
  if (filters.itemCondition?.trim()) {
    sp.set("item_condition", filters.itemCondition.trim());
  }
  if (filters.q?.trim()) {
    sp.set("q", filters.q.trim());
  }
  if (filters.dateFrom?.trim()) {
    sp.set("date_from", filters.dateFrom.trim());
  }
  if (filters.dateTo?.trim()) {
    sp.set("date_to", filters.dateTo.trim());
  }
  sp.set("page", String(filters.page ?? 1));
  sp.set("page_size", String(filters.pageSize ?? 15));
  return requestJson<CustomerReturnsListResponse>(
    `/api/v1/finance/returns?${sp.toString()}`,
    { signal },
  );
}

export function createCustomerReturn(
  payload: CreateCustomerReturnRequestPayload,
  signal?: AbortSignal,
): Promise<CustomerReturnDetailResponse> {
  return requestJson<CustomerReturnDetailResponse>("/api/v1/finance/returns", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchCustomerReturnDetail(
  returnId: string,
  signal?: AbortSignal,
): Promise<CustomerReturnDetailResponse> {
  return requestJson<CustomerReturnDetailResponse>(
    `/api/v1/finance/returns/${encodeURIComponent(returnId)}`,
    { signal },
  );
}

export function updateCustomerReturnRefund(
  returnId: string,
  payload: UpdateCustomerRefundRequestPayload,
  signal?: AbortSignal,
): Promise<CustomerReturnDetailResponse> {
  return requestJson<CustomerReturnDetailResponse>(
    `/api/v1/finance/returns/${encodeURIComponent(returnId)}/refund`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

// ---------------------------------------------------------------------------
// Replenishment & Stock Allocation Plans (REPLENISH-34)
// ---------------------------------------------------------------------------

export function fetchReplenishmentWorkspace(
  signal?: AbortSignal,
): Promise<ReplenishmentWorkspaceResponse> {
  return requestJson<ReplenishmentWorkspaceResponse>(
    "/api/v1/replenishment/workspace",
    { signal },
  );
}

/** The totals cover everything in scope; only this many lines of each group come back. */
export const REPLENISHMENT_LINES_PER_GROUP = 100;

export function previewReplenishmentEvaluation(
  payload: ReplenishmentPolicyPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentComputationResult> {
  return requestJson<ReplenishmentComputationResult>(
    `/api/v1/replenishment/preview?lines_per_group=${REPLENISHMENT_LINES_PER_GROUP}`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchReplenishmentPlans(
  params?: {
    status?: string;
    locationId?: string;
    page?: number;
    pageSize?: number;
  },
  signal?: AbortSignal,
): Promise<ReplenishmentPlansListResponse> {
  const sp = new URLSearchParams();
  if (params?.status?.trim()) {
    sp.set("status", params.status.trim());
  }
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  sp.set("page", String(params?.page ?? 1));
  sp.set("page_size", String(params?.pageSize ?? 20));
  return requestJson<ReplenishmentPlansListResponse>(
    `/api/v1/replenishment/plans?${sp.toString()}`,
    { signal },
  );
}

export function createReplenishmentPlan(
  payload: CreateReplenishmentPlanPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    "/api/v1/replenishment/plans",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchReplenishmentPlanDetail(
  planId: string,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}`,
    { signal },
  );
}

export function adjustReplenishmentPlan(
  planId: string,
  payload: AdjustReplenishmentPlanPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/adjust`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function submitReplenishmentPlan(
  planId: string,
  note?: string | null,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/submit`,
    {
      method: "POST",
      body: { note: note?.trim() || null },
      signal,
    },
  );
}

export function approveReplenishmentPlan(
  planId: string,
  payload: ApproveReplenishmentPlanPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/approve`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function rejectReplenishmentPlan(
  planId: string,
  payload: RejectReplenishmentPlanPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/reject`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function createReplenishmentDrafts(
  planId: string,
  payload: CreateReplenishmentDraftsPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/create-drafts`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function evaluateReplenishmentOutcome(
  planId: string,
  payload: EvaluateReplenishmentOutcomePayload,
  signal?: AbortSignal,
): Promise<ReplenishmentPlanDetailResponse> {
  return requestJson<ReplenishmentPlanDetailResponse>(
    `/api/v1/replenishment/plans/${encodeURIComponent(planId)}/evaluate-outcome`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

// ============================================================================
// SIMULATION-66: Monte Carlo Risk Simulation & Cost-Aware MILP Optimization
// ============================================================================

import type {
  CreateSimulationStudyPayload,
  ExplainSimulationPayload,
  MonteCarloPreviewPayload,
  MonteCarloPreviewResponse,
  OptimizationPreviewPayload,
  OptimizationPreviewResponse,
  ProposeSimulationDecisionPayload,
  ProposeSimulationDecisionResponse,
  ShareSimulationStudyPayload,
  SimulationComparisonPayload,
  SimulationComparisonResponse,
  SimulationExplainResponse,
  SimulationStudyDetailResponse,
  SimulationStudySummaryItem,
  SimulationWorkspaceResponse,
  UpdateSimulationStudyPayload,
} from "@/types/simulation";

export function fetchSimulationWorkspace(
  signal?: AbortSignal,
): Promise<SimulationWorkspaceResponse> {
  return requestJson<SimulationWorkspaceResponse>(
    "/api/v1/simulation/workspace",
    { signal },
  );
}

export function previewMonteCarloSimulation(
  payload: MonteCarloPreviewPayload,
  signal?: AbortSignal,
): Promise<MonteCarloPreviewResponse> {
  return requestJson<MonteCarloPreviewResponse>(
    "/api/v1/simulation/monte-carlo/preview",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function previewStockBudgetOptimization(
  payload: OptimizationPreviewPayload,
  signal?: AbortSignal,
): Promise<OptimizationPreviewResponse> {
  return requestJson<OptimizationPreviewResponse>(
    "/api/v1/simulation/optimization/preview",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function createSimulationStudy(
  payload: CreateSimulationStudyPayload,
  signal?: AbortSignal,
): Promise<SimulationStudyDetailResponse> {
  return requestJson<SimulationStudyDetailResponse>(
    "/api/v1/simulation/studies",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchSimulationStudyDetail(
  studyId: string,
  signal?: AbortSignal,
): Promise<SimulationStudyDetailResponse> {
  return requestJson<SimulationStudyDetailResponse>(
    `/api/v1/simulation/studies/${encodeURIComponent(studyId)}`,
    { signal },
  );
}

export function updateSimulationStudy(
  studyId: string,
  payload: UpdateSimulationStudyPayload,
  signal?: AbortSignal,
): Promise<SimulationStudyDetailResponse> {
  return requestJson<SimulationStudyDetailResponse>(
    `/api/v1/simulation/studies/${encodeURIComponent(studyId)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export async function deleteSimulationStudy(
  studyId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/simulation/studies/${encodeURIComponent(studyId)}`,
    {
      method: "DELETE",
      credentials: "same-origin",
      cache: "no-store",
      signal,
    },
  );
  if (!response.ok) {
    let errorPayload: ApiErrorPayload | null = null;
    try {
      errorPayload = (await response.json()) as ApiErrorPayload;
    } catch {
      errorPayload = null;
    }
    throw new ApiClientError({
      message: errorPayload?.message || "Không thể lưu trữ phương án này.",
      status: response.status,
      errorCode: errorPayload?.error_code || "HTTP_ERROR",
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function shareSimulationStudy(
  studyId: string,
  payload: ShareSimulationStudyPayload,
  signal?: AbortSignal,
): Promise<SimulationStudySummaryItem> {
  return requestJson<SimulationStudySummaryItem>(
    `/api/v1/simulation/studies/${encodeURIComponent(studyId)}/share`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function proposeDecisionFromSimulationStudy(
  studyId: string,
  payload: ProposeSimulationDecisionPayload = {},
  signal?: AbortSignal,
): Promise<ProposeSimulationDecisionResponse> {
  return requestJson<ProposeSimulationDecisionResponse>(
    `/api/v1/simulation/studies/${encodeURIComponent(studyId)}/propose-decision`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function compareSimulationStudies(
  payload: SimulationComparisonPayload,
  signal?: AbortSignal,
): Promise<SimulationComparisonResponse> {
  return requestJson<SimulationComparisonResponse>(
    "/api/v1/simulation/comparisons",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function explainSimulationGrounded(
  payload: ExplainSimulationPayload,
  signal?: AbortSignal,
): Promise<SimulationExplainResponse> {
  return requestJson<SimulationExplainResponse>("/api/v1/simulation/explain", {
    method: "POST",
    body: payload,
    signal,
  });
}

// ---------- IDENTITY-68 ----------

export function fetchPublicAuthOptions(
  signal?: AbortSignal,
): Promise<PublicAuthOptionsResponse> {
  return requestJson<PublicAuthOptionsResponse>("/api/v1/auth/public-options", {
    method: "GET",
    signal,
    skipAuthRedirect: true,
  });
}

export function postSelfRegister(
  payload: SelfRegisterPayload,
  signal?: AbortSignal,
): Promise<SelfRegisterResponse> {
  return requestJson<SelfRegisterResponse>("/api/v1/auth/register", {
    method: "POST",
    body: payload,
    signal,
    skipAuthRedirect: true,
  });
}

export function postRecoveryRequest(
  identifier: string,
  signal?: AbortSignal,
): Promise<RecoveryInitiateResponse> {
  return requestJson<RecoveryInitiateResponse>("/api/v1/auth/recovery/request", {
    method: "POST",
    body: { identifier },
    signal,
    skipAuthRedirect: true,
  });
}

export function postRecoveryConfirm(
  payload: RecoveryConfirmPayload,
  signal?: AbortSignal,
): Promise<RecoveryConfirmResponse> {
  return requestJson<RecoveryConfirmResponse>("/api/v1/auth/recovery/confirm", {
    method: "POST",
    body: payload,
    signal,
    skipAuthRedirect: true,
  });
}

export function postMfaVerifyLogin(
  code: string,
  signal?: AbortSignal,
): Promise<BffAuthSessionResponse> {
  return requestJson<BffAuthSessionResponse>("/api/v1/identity/mfa/verify-login", {
    method: "POST",
    body: { code },
    signal,
    skipAuthRedirect: true,
  });
}

export function fetchIdentityMeWorkspace(
  signal?: AbortSignal,
): Promise<IdentityMeWorkspaceResponse> {
  return requestJson<IdentityMeWorkspaceResponse>(
    "/api/v1/identity/me/workspace",
    signal,
  );
}

export function updateIdentitySelfProfile(
  payload: UpdateSelfProfilePayload,
  signal?: AbortSignal,
): Promise<IdentityUserProfilePublic> {
  return requestJson<IdentityUserProfilePublic>("/api/v1/identity/me/profile", {
    method: "PATCH",
    body: payload,
    signal,
  });
}

export async function uploadIdentitySelfAvatar(
  file: File,
  signal?: AbortSignal,
): Promise<IdentityUserProfilePublic> {
  const form = new FormData();
  form.append("file", file);

  let response: Response;
  try {
    response = await fetch("/api/v1/identity/me/avatar", {
      method: "POST",
      body: form,
      credentials: "same-origin",
      cache: "no-store",
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể kết nối để tải ảnh đại diện. Vui lòng thử lại.",
      status: null,
      errorCode: "NETWORK_ERROR",
      isNetworkError: true,
    });
  }

  const rawText = await response.text();
  let parsed: unknown = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errObj =
      parsed && typeof parsed === "object"
        ? (parsed as { error_code?: string; message?: string; details?: string[] | null })
        : null;
    throw new ApiClientError({
      message: errObj?.message || "Không thể cập nhật ảnh đại diện lúc này.",
      status: response.status,
      errorCode: errObj?.error_code || "AVATAR_UPLOAD_FAILED",
      isNetworkError: false,
      details: errObj?.details ?? null,
    });
  }

  return parsed as IdentityUserProfilePublic;
}

export function deleteIdentitySelfAvatar(
  signal?: AbortSignal,
): Promise<IdentityUserProfilePublic> {
  return requestJson<IdentityUserProfilePublic>("/api/v1/identity/me/avatar", {
    method: "DELETE",
    signal,
  });
}

export function startMfaEnrollment(
  signal?: AbortSignal,
): Promise<MfaEnrollStartResponse> {
  return requestJson<MfaEnrollStartResponse>("/api/v1/identity/mfa/enroll/start", {
    method: "POST",
    body: {},
    signal,
  });
}

export function confirmMfaEnrollment(
  payload: { code: string; factor_label?: string | null },
  signal?: AbortSignal,
): Promise<MfaEnrollConfirmResponse> {
  return requestJson<MfaEnrollConfirmResponse>(
    "/api/v1/identity/mfa/enroll/confirm",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function disableMfa(
  payload: { current_password: string; code: string },
  signal?: AbortSignal,
): Promise<MfaDisableResponse> {
  return requestJson<MfaDisableResponse>("/api/v1/identity/mfa/disable", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function decideAccessRequest(
  requestId: string,
  payload: { decision: "APPROVE" | "REJECT"; review_note?: string | null },
  signal?: AbortSignal,
): Promise<AccessRequestItem> {
  return requestJson<AccessRequestItem>(
    `/api/v1/identity/access-requests/${encodeURIComponent(requestId)}/decide`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchIdentityAdminWorkspace(
  signal?: AbortSignal,
): Promise<IdentityAdminWorkspaceResponse> {
  return requestJson<IdentityAdminWorkspaceResponse>(
    "/api/v1/identity/admin/workspace",
    signal,
  );
}

export function decideRegistrationRequest(
  requestId: string,
  payload: {
    decision: "APPROVE" | "REJECT";
    assigned_role?: SafeRegistrableRole | null;
    review_note?: string | null;
  },
  signal?: AbortSignal,
): Promise<RegistrationRequestItem> {
  return requestJson<RegistrationRequestItem>(
    `/api/v1/identity/admin/registrations/${encodeURIComponent(requestId)}/decide`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function issueAdminRecoveryHandoff(
  userId: number,
  signal?: AbortSignal,
): Promise<AdminRecoveryHandoffResponse> {
  return requestJson<AdminRecoveryHandoffResponse>(
    `/api/v1/identity/admin/users/${userId}/recovery-handoff`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

// ---------------------------------------------------------------------------
// Branch Operations (/api/v1/branch-ops/*, V5-P3)
// ---------------------------------------------------------------------------

export interface BranchClosingsQuery {
  locationId?: string;
  status?: DailyClosingStatus | "";
  closingDate?: string;
  limit?: number;
}

export function fetchBranchClosings(
  filters: BranchClosingsQuery = {},
  signal?: AbortSignal,
): Promise<BranchDailyClosingListResponse> {
  const params = new URLSearchParams();
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.closingDate) {
    params.set("closing_date", filters.closingDate);
  }
  if (typeof filters.limit === "number") {
    params.set("limit", String(filters.limit));
  }
  const q = params.toString();
  return requestJson<BranchDailyClosingListResponse>(
    `/api/v1/branch-ops/closings${q ? `?${q}` : ""}`,
    signal,
  );
}

export function previewBranchClosing(
  payload: BranchDailyClosingPreviewRequest,
  signal?: AbortSignal,
): Promise<BranchDailyClosingPreviewResponse> {
  return requestJson<BranchDailyClosingPreviewResponse>(
    "/api/v1/branch-ops/closings/preview",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function upsertBranchClosing(
  payload: UpsertBranchDailyClosingRequest,
  signal?: AbortSignal,
): Promise<BranchDailyClosingItem> {
  return requestJson<BranchDailyClosingItem>("/api/v1/branch-ops/closings", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function reviewBranchClosing(
  closingId: string,
  payload: ReviewBranchDailyClosingRequest,
  signal?: AbortSignal,
): Promise<BranchDailyClosingItem> {
  return requestJson<BranchDailyClosingItem>(
    `/api/v1/branch-ops/closings/${encodeURIComponent(closingId)}/review`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export interface BranchRequestsQuery {
  locationId?: string;
  status?: BranchRequestStatus | "";
  requestType?: BranchRequestType | "";
  limit?: number;
}

export function fetchBranchRequests(
  filters: BranchRequestsQuery = {},
  signal?: AbortSignal,
): Promise<BranchOperationalRequestListResponse> {
  const params = new URLSearchParams();
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.requestType) {
    params.set("request_type", filters.requestType);
  }
  if (typeof filters.limit === "number") {
    params.set("limit", String(filters.limit));
  }
  const q = params.toString();
  return requestJson<BranchOperationalRequestListResponse>(
    `/api/v1/branch-ops/requests${q ? `?${q}` : ""}`,
    signal,
  );
}

export function createBranchRequest(
  payload: CreateBranchRequestPayload,
  signal?: AbortSignal,
): Promise<BranchOperationalRequestItem> {
  return requestJson<BranchOperationalRequestItem>(
    "/api/v1/branch-ops/requests",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function decideBranchRequest(
  requestId: string,
  payload: DecideBranchRequestPayload,
  signal?: AbortSignal,
): Promise<BranchOperationalRequestItem> {
  return requestJson<BranchOperationalRequestItem>(
    `/api/v1/branch-ops/requests/${encodeURIComponent(requestId)}/decide`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchBranchStaff(
  signal?: AbortSignal,
): Promise<BranchStaffListResponse> {
  return requestJson<BranchStaffListResponse>("/api/v1/branch-ops/staff", signal);
}

export function createBranchStaff(
  payload: CreateBranchStaffPayload,
  signal?: AbortSignal,
): Promise<AuthUserSummary> {
  return requestJson<AuthUserSummary>("/api/v1/branch-ops/staff", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateBranchStaff(
  userId: number,
  payload: UpdateBranchStaffPayload,
  signal?: AbortSignal,
): Promise<AuthUserSummary> {
  return requestJson<AuthUserSummary>(`/api/v1/branch-ops/staff/${userId}`, {
    method: "PATCH",
    body: payload,
    signal,
  });
}

export interface BusinessHealthOverviewFilters {
  window_days?: HealthWindowDays;
  start_date?: string | null;
  end_date?: string | null;
  location_id?: string | null;
}

export function fetchBusinessHealthOverview(
  filters: BusinessHealthOverviewFilters = {},
  signal?: AbortSignal,
): Promise<BusinessHealthOverviewResponse> {
  const params = new URLSearchParams();
  params.set("window_days", String(filters.window_days ?? 30));
  if (filters.start_date) params.set("start_date", filters.start_date);
  if (filters.end_date) params.set("end_date", filters.end_date);
  if (filters.location_id) params.set("location_id", filters.location_id);
  const qs = params.toString();
  return requestJson<BusinessHealthOverviewResponse>(
    `/api/v1/health-analytics/overview${qs ? `?${qs}` : ""}`,
    signal,
  );
}
