import type {
  BusinessHealthAiDiagnosisRequest,
  BusinessHealthAiDiagnosisResponse,
  BusinessHealthOverviewResponse,
  HealthWindowDays,
} from "@/types/health";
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
  ActivatePromptVersionPayload,
  AgentActionDecisionResponse,
  AgentRunDetailResponse,
  AgentWorkspaceResponse,
  AiEvalRunDetailResponse,
  AiGovernancePolicyPublic,
  AiInsightRequest,
  AiInsightResponse,
  AiLlmopsWorkspaceResponse,
  AiMessageFeedbackItem,
  AiModelPricingRateItem,
  AiOperationalSummaryResponse,
  AiPromptVersionItem,
  AiProviderStatus,
  AssistantChatTurnPayload,
  AssistantChatTurnResponse,
  AssistantConversationDetailResponse,
  AssistantConversationListResponse,
  AssistantConversationSummaryItem,
  AssistantRetentionPolicyPublic,
  AssistantToolCatalogResponse,
  CreateAgentRunPayload,
  CreateAssistantConversationPayload,
  CreateKnowledgeDocumentPayload,
  CreateKnowledgeVersionPayload,
  CreateModelPricingRatePayload,
  CreatePromptVersionPayload,
  DeleteKnowledgeDocumentResponse,
  KnowledgeDocumentDetailResponse,
  KnowledgeDocumentSummaryItem,
  KnowledgeEvalRunDetailResponse,
  KnowledgeRetrievalStrategy,
  KnowledgeSearchPayload,
  KnowledgeSearchResponse,
  KnowledgeWorkspaceResponse,
  PurgeAiCacheResponse,
  PurgeExpiredKnowledgeResponse,
  ReportTrendAiRequestPayload,
  ReportTrendAiResponse,
  ReviewAiEvalCasePayload,
  ReviewMessageFeedbackPayload,
  SubmitMessageFeedbackPayload,
  TriggerAiEvalRunPayload,
  UpdateAiGovernancePolicyPayload,
  UpdateAssistantRetentionPolicyPayload,
  UpdateKnowledgeGovernancePayload,
} from "@/types/ai";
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
  OperationalTaskItem,
  OperationalTaskListResponse,
  OperationalTaskStatus,
  UpdateAlertChannelPreferencePayload,
  UpdateAlertRuleConfigPayload,
  UpdateOperationalTaskPayload,
} from "@/types/alerts";
import type {
  AnomalyDirection,
  AnomalyEvaluationResponse,
  AnomalyEventDetailResponse,
  AnomalyMetricId,
  AnomalyOverviewResponse,
  AnomalyScopeType,
  AnomalySeverity,
  SubmitAnomalyFeedbackPayload,
  UpdateAnomalyPolicyPayload,
} from "@/types/anomalies";
import type {
  AccessReviewAttestationItem,
  AccessReviewDecision,
  AccessReviewType,
  AuditWorkspaceResponse,
  BackupBundleScope,
  BackupRecoveryManifestItem,
  CentralAuditEventsResponse,
  ChainVerificationResponse,
  PrivacyAccessReviewPolicyPublic,
  SecurityThreatReviewItem,
  ThreatControlStatus,
  UpdatePrivacyPolicyPayload,
} from "@/types/audit";
import type {
  OpsDeploymentEventItem,
  OpsOverviewResponse,
  OpsTelemetryRollupItem,
  OpsVerificationRunItem,
  RecordDeploymentEventPayload,
} from "@/types/ops";
import type {
  CreateTenantPayload,
  CreateWorkspacePayload,
  CrossOrgAggregationResponse,
  TenantAdminWorkspaceResponse,
  TenantContextResponse,
  TenantMembershipItem,
  TenantPortabilityBundleItem,
  TenantPublic,
  TenantQuotaPublic,
  TenantRetentionRunResponse,
  TenantWorkspacePublic,
  UpdateTenantPayload,
  UpdateTenantQuotaPayload,
  UpsertTenantMembershipPayload,
} from "@/types/tenant";
import type {
  AuthSessionListResponse,
  AuthUserListResponse,
  AuthUserPublic,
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
  AbacEvaluatePayload,
  AbacEvaluateResponse,
  AbacPolicyItem,
  AccessRequestItem,
  AdminRecoveryHandoffResponse,
  CreateAbacPolicyPayload,
  CreateAccessRequestPayload,
  IdentityAdminWorkspaceResponse,
  IdentityMeWorkspaceResponse,
  IdentityOidcProviderPublic,
  IdentitySecurityPolicyPublic,
  IdentitySsoLinkPublic,
  IdentityUserProfilePublic,
  MfaDisableResponse,
  MfaEnrollConfirmResponse,
  MfaEnrollStartResponse,
  OidcProviderKey,
  PublicAuthOptionsResponse,
  RecoveryConfirmPayload,
  RecoveryConfirmResponse,
  RecoveryInitiateResponse,
  RegistrationRequestItem,
  SafeRegistrableRole,
  SelfRegisterPayload,
  SelfRegisterResponse,
  UpdateIdentitySecurityPolicyPayload,
  UpdateSelfProfilePayload,
  UpsertOidcProviderPayload,
} from "@/types/identity";
import type {
  ApiErrorPayload,
  BusinessAnalyticsResponse,
  DashboardBranchOverviewResponse,
  DashboardSummaryResponse,
  HealthResponse,
  LakehouseStatusResponse,
  RevenueTrendResponse,
} from "@/types/dashboard";
import type {
  CreateDashboardLayoutPayload,
  CreateDashboardSnapshotPayload,
  DashboardLayoutItem,
  DashboardPreferencePublic,
  DashboardSnapshotDetailResponse,
  DashboardWorkspaceResponse,
  UpdateDashboardLayoutPayload,
  UpdateDashboardPreferencePayload,
  UpdateDashboardSnapshotAclPayload,
} from "@/types/dashboard-builder";
import type {
  BaselineComparison,
  EvaluationDetailResponse,
  ForecastHorizon,
  ForecastMonitoringResponse,
  ForecastResearchOverviewSummaryResponse,
  ForecastResearchWorkspaceResponse,
  ForecastResponse,
  ForecastScopeType,
  ForecastStatusResponse,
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
  ScopedForecastCapabilitiesResponse,
  ScopedForecastResponse,
  TriggerScopedForecastTrainPayload,
  TriggerScopedForecastTrainResponse,
  UpdateMlMonitoringPolicyPayload,
  UpsertMlRetrainSchedulePayload,
} from "@/types/forecasting";
import type {
  CreateContractProposalPayload,
  DataContractVersionItem,
  DatasetProfileResponse,
  FreshnessMonitorSummary,
  GenerateQualitySuggestionsPayload,
  ProfileDatasetId,
  QualityOverviewResponse,
  QualitySuggestionItem,
  ReviewContractProposalPayload,
  ReviewQualitySuggestionPayload,
  UpdateFreshnessPolicyPayload,
} from "@/types/quality";
import type {
  AnalyticsSavedViewItem,
  AnalyticsSavedViewListResponse,
  BusinessTargetListResponse,
  BusinessTargetProgressItem,
  CreateAnalyticsSavedViewPayload,
  CreateBusinessTargetPayload,
  DeepAnalyticsResponse,
  UpdateBusinessTargetPayload,
} from "@/types/analytics-deep";
import type {
  MetricCompareMode,
  MetricDefinitionsResponse,
  MetricGrain,
  MetricQueryRequestPayload,
  MetricQueryResponse,
} from "@/types/metrics";
import type {
  BranchPerformanceResponse,
  CreateOrgLocationPayload,
  OrganizationProfileItem,
  OrgCalendarDayItem,
  OrgCalendarResponse,
  OrgChannelMappingItem,
  OrgChannelMappingsResponse,
  OrgLocationItem,
  OrgLocationsResponse,
  OrgMembershipsResponse,
  UpdateChannelMappingPayload,
  UpdateOrganizationProfilePayload,
  UpdateOrgLocationPayload,
  UpdateUserMembershipsPayload,
  UpdateUserOrgPreferencePayload,
  UpsertCalendarDayPayload,
  UserLocationMembershipView,
  UserOrgPreferenceResponse,
} from "@/types/organization";
import type {
  BillingProviderConfigPublic,
  SaasCapabilitiesResponse,
  SaasInvoicePublic,
  SaasPlanPublic,
  SaasWorkspaceResponse,
  TenantBrandDomainPublic,
  UpdateBillingProviderPayload,
  UpdateBrandDomainPayload,
  UpdateSubscriptionPayload,
} from "@/types/saas";
import type {
  AlertFilter,
  DecisionReviewRequestPayload,
  DecisionReviewSummary,
  RecommendationsOverviewResponse,
  WindowDays,
} from "@/types/recommendations";
import type {
  ApproveDecisionProposalPayload,
  AssignDecisionProposalPayload,
  CreateDecisionProposalPayload,
  CreateProposalVersionPayload,
  DecisionOverviewSummaryResponse,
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
  ReplenishmentHorizonDays,
  ReplenishmentOverviewSummaryResponse,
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
  ConnectorCatalogResponse,
  CreateIntegrationApiKeyPayload,
  CreateIntegrationApiKeyResponse,
  CreateSourcePayload,
  DataSourcePublic,
  IntegrationApiKeyListResponse,
  ReplayDeadLetterPayload,
  ReplayDeadLetterResponse,
  SourceDiscoveryResponse,
  SourceGovernanceResponse,
  SourceListResponse,
  SourceReconciliationRunItem,
  SourceRunListResponse,
  SourceSchemaSnapshotItem,
  SourceSyncRunItem,
  SourceTestConnectionResponse,
  TriggerBackfillPayload,
  TriggerReconciliationPayload,
  TriggerSourceSyncPayload,
  UpdateSourcePayload,
} from "@/types/sources";
import type {
  CreateSchedulePayload,
  EnqueueJobPayload,
  IngestionPolicyPublic,
  JobsOverviewResponse,
  JobScheduleItem,
  PlatformJobItem,
  ReopenWatermarkPayload,
  UnifiedTaskItem,
  UpdateIngestionPolicyPayload,
  UpdateSchedulePayload,
} from "@/types/jobs";
import type {
  ActivateSnapshotRequestPayload,
  ActivateSnapshotResponse,
  ApplyRetentionPayload,
  ApplyRetentionResponse,
  CatalogLayerCode,
  CompactionRunItem,
  CreateSourceSemanticsPayload,
  DecideSchemaEvolutionPayload,
  GovernanceEventItem,
  LakehouseCatalogResponse,
  LakehouseLifecycleWorkspaceResponse,
  LakehouseLineageResponse,
  LakehouseOverviewSummaryResponse,
  MigrationRunItem,
  ProposeSchemaEvolutionPayload,
  RetentionPlanResponse,
  RetentionPolicyPublic,
  RollbackMigrationPayload,
  SchemaEvolutionItem,
  SnapshotAsOfResponse,
  SnapshotsListResponse,
  SourceSemanticsItem,
  StorageTargetItem,
  TriggerCompactionPayload,
  TriggerMigrationPayload,
  UpdateRetentionPolicyPayload,
  UpdateStorageTargetPayload,
} from "@/types/lakehouse";
import type {
  CategoryTreeItem,
  CategoryTreeResponse,
  CreateCategoryPayload,
  CreateInventoryAdjustmentRequestPayload,
  CreatePriceListPayload,
  CreateProductRequestPayload,
  CreateVariantPayload,
  EffectivePriceResponse,
  InventoryAdjustmentResponse,
  InventoryHistoryResponse,
  InventoryImportCommitResponse,
  InventoryImportErrorListResponse,
  InventoryImportPreviewRequestPayload,
  InventoryImportPreviewResponse,
  InventoryListResponse,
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
  ProductVariantItem,
  StockLevelFilter,
  UpdateCategoryPayload,
  UpdateProductRequestPayload,
  UpdateVariantPayload,
  UpsertPriceListItemPayload,
} from "@/types/products";
import type {
  CreateAdjustmentDocRequest,
  CreateStocktakeRequest,
  CreateTransferRequest,
  CutoverResponse,
  DashboardInventoryOverviewSummary,
  LedgerStockLevelFilter,
  PostStocktakeRequest,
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
  StockWorkspaceResponse,
} from "@/types/inventory";
import type {
  CreateCustomerReturnRequestPayload,
  CustomerReturnDetailResponse,
  CustomerReturnQuoteRequestPayload,
  CustomerReturnQuoteResponse,
  CustomerReturnsListResponse,
  InventoryValuationCoverageResponse,
  ProfitabilityReportResponse,
  ReturnableSalesListResponse,
  UpdateCustomerRefundRequestPayload,
} from "@/types/finance";
import type {
  CreatePurchaseOrderRequest,
  CreateSupplierRequest,
  CreateSupplierTermRequest,
  GoodsReceiptItem,
  GoodsReceiptListResponse,
  PostGoodsReceiptRequest,
  PostVendorReturnRequest,
  PurchaseCostSnapshotListResponse,
  PurchaseOrderActionRequest,
  PurchaseOrderItem,
  PurchaseOrderListResponse,
  PurchasingWorkspaceResponse,
  SupplierItem,
  SupplierListResponse,
  SupplierProductTermItem,
  SupplierTermListResponse,
  UpdateSupplierRequest,
  UpdateSupplierTermRequest,
  VendorReturnItem,
  VendorReturnListResponse,
} from "@/types/purchasing";
import type {
  CreateReportTemplatePayload,
  EnqueueReportExportPayload,
  ReportDeliveryLogItem,
  ReportDeliveryPolicyPublic,
  ReportExportRunItem,
  ReportMarginBandFilter,
  ReportPeriodGrain,
  ReportPreviewResponse,
  ReportProductStatusFilter,
  ReportStockLevelFilter,
  ReportsWorkspaceResponse,
  ReportTemplateItem,
  ReportType,
  TriggerReportDeliveryPayload,
  UpdateReportDeliveryPolicyPayload,
  UpdateReportTemplatePayload,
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
}

export const AUTH_REDIRECT_EVENT = "retail-decision-auth-redirect";

function handleCentralizedAuthRedirect(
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
    window.dispatchEvent(
      new CustomEvent<{ target: string }>(AUTH_REDIRECT_EVENT, {
        detail: { target },
      }),
    );
  }
}

async function requestJson<T>(
  path: string,
  options: RequestOptions | AbortSignal = {},
): Promise<T> {
  const normalized: RequestOptions =
    options instanceof AbortSignal ? { signal: options } : options;
  const method = normalized.method ?? "GET";
  const url = `${API_BASE_URL}${path}`;
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (normalized.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body:
        normalized.body !== undefined
          ? JSON.stringify(normalized.body)
          : undefined,
      credentials: "same-origin",
      cache: "no-store",
      signal: normalized.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiClientError({
      message: "Không thể tải dữ liệu. Vui lòng thử lại.",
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
    if (!normalized.skipAuthRedirect) {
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
  return params;
}

export function fetchReportPreview(
  options: ReportQueryOptions,
  signal?: AbortSignal,
): Promise<ReportPreviewResponse> {
  const params = buildReportSearchParams(options);
  params.set("page", String(options.page ?? 1));
  params.set("page_size", String(options.pageSize ?? 25));
  if (options.includeAllRows) {
    params.set("include_all_rows", "true");
  }
  return requestJson<ReportPreviewResponse>(
    `/api/v1/reports/preview?${params.toString()}`,
    signal,
  );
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

export async function downloadReportCsv(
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
    `/api/v1/reports/export.csv?${params.toString()}`,
    `bao-cao-${options.reportType}.csv`,
    signal,
  );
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

export function createReportTemplate(
  payload: CreateReportTemplatePayload,
  signal?: AbortSignal,
): Promise<ReportTemplateItem> {
  return requestJson<ReportTemplateItem>("/api/v1/reports/templates", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateReportTemplate(
  templateId: string,
  payload: UpdateReportTemplatePayload,
  signal?: AbortSignal,
): Promise<ReportTemplateItem> {
  return requestJson<ReportTemplateItem>(
    `/api/v1/reports/templates/${encodeURIComponent(templateId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export async function deleteReportTemplate(
  templateId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/reports/templates/${encodeURIComponent(templateId)}`,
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
      message: errorPayload?.message || "Không thể xóa mẫu báo cáo lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function enqueueReportExport(
  payload: EnqueueReportExportPayload,
  signal?: AbortSignal,
): Promise<ReportExportRunItem> {
  return requestJson<ReportExportRunItem>("/api/v1/reports/exports", {
    method: "POST",
    body: payload,
    signal,
  });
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

export function updateReportDeliveryPolicy(
  payload: UpdateReportDeliveryPolicyPayload,
  signal?: AbortSignal,
): Promise<ReportDeliveryPolicyPublic> {
  return requestJson<ReportDeliveryPolicyPublic>(
    "/api/v1/reports/delivery-policy",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function triggerReportEmailDelivery(
  exportId: string,
  payload: TriggerReportDeliveryPayload,
  signal?: AbortSignal,
): Promise<ReportDeliveryLogItem[]> {
  return requestJson<ReportDeliveryLogItem[]>(
    `/api/v1/reports/exports/${encodeURIComponent(exportId)}/deliver`,
    {
      method: "POST",
      body: payload,
      signal,
    },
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

export function fetchAuthMe(signal?: AbortSignal): Promise<AuthUserPublic> {
  return requestJson<AuthUserPublic>("/api/v1/auth/me", signal);
}

export function fetchOwnSessions(
  signal?: AbortSignal,
): Promise<AuthSessionListResponse> {
  return requestJson<AuthSessionListResponse>("/api/v1/auth/sessions", signal);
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

export interface DashboardBranchOverviewFilters {
  startDate?: string;
  endDate?: string;
  locationId?: string;
  category?: string;
  channel?: string;
  compareMode?: "none" | "previous_period" | "same_period_last_year";
  grain?: "day" | "week" | "month";
}

export function fetchDashboardBranchOverview(
  filters: DashboardBranchOverviewFilters = {},
  signal?: AbortSignal,
): Promise<DashboardBranchOverviewResponse> {
  const params = new URLSearchParams();
  if (filters.startDate) {
    params.set("start_date", filters.startDate);
  }
  if (filters.endDate) {
    params.set("end_date", filters.endDate);
  }
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  if (filters.category) {
    params.set("category", filters.category);
  }
  if (filters.channel) {
    params.set("channel", filters.channel);
  }
  if (filters.compareMode) {
    params.set("compare_mode", filters.compareMode);
  }
  if (filters.grain) {
    params.set("grain", filters.grain);
  }
  const query = params.toString();
  return requestJson<DashboardBranchOverviewResponse>(
    `/api/v1/dashboard/branch-overview${query ? `?${query}` : ""}`,
    signal,
  );
}

export function fetchDashboardSummary(
  topLimit = 5,
  signal?: AbortSignal,
): Promise<DashboardSummaryResponse> {
  const params = new URLSearchParams({ top_limit: String(topLimit) });
  return requestJson<DashboardSummaryResponse>(
    `/api/v1/dashboard/summary?${params.toString()}`,
    signal,
  );
}

export function fetchRevenueTrend(
  days?: number,
  signal?: AbortSignal,
): Promise<RevenueTrendResponse> {
  const query =
    typeof days === "number"
      ? `?${new URLSearchParams({ days: String(days) }).toString()}`
      : "";
  return requestJson<RevenueTrendResponse>(
    `/api/v1/dashboard/revenue-trend${query}`,
    signal,
  );
}

export interface BusinessAnalyticsFilters {
  startDate?: string;
  endDate?: string;
  category?: string;
  productId?: string;
  channel?: string;
  locationId?: string;
}

export function fetchBusinessAnalytics(
  filters: BusinessAnalyticsFilters = {},
  signal?: AbortSignal,
): Promise<BusinessAnalyticsResponse> {
  const params = new URLSearchParams();
  if (filters.startDate) {
    params.set("start_date", filters.startDate);
  }
  if (filters.endDate) {
    params.set("end_date", filters.endDate);
  }
  if (filters.category) {
    params.set("category", filters.category);
  }
  if (filters.productId) {
    params.set("product_id", filters.productId);
  }
  if (filters.channel) {
    params.set("channel", filters.channel);
  }
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  const query = params.toString();
  return requestJson<BusinessAnalyticsResponse>(
    `/api/v1/analytics/overview${query ? `?${query}` : ""}`,
    signal,
  );
}

export function fetchLakehouseStatus(
  signal?: AbortSignal,
): Promise<LakehouseStatusResponse> {
  return requestJson<LakehouseStatusResponse>("/api/v1/lakehouse/status", signal);
}

export function fetchMetricDefinitions(
  signal?: AbortSignal,
): Promise<MetricDefinitionsResponse> {
  return requestJson<MetricDefinitionsResponse>("/api/v1/metrics/definitions", signal);
}

export function postMetricQuery(
  payload: MetricQueryRequestPayload,
  signal?: AbortSignal,
): Promise<MetricQueryResponse> {
  return requestJson<MetricQueryResponse>("/api/v1/metrics/query", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchForecastStatus(
  signal?: AbortSignal,
): Promise<ForecastStatusResponse> {
  return requestJson<ForecastStatusResponse>("/api/v1/forecast/status", signal);
}

export function fetchLatestForecast(
  signal?: AbortSignal,
): Promise<ForecastResponse> {
  return requestJson<ForecastResponse>("/api/v1/forecast/latest", signal);
}

export function fetchForecastEvaluation(
  signal?: AbortSignal,
): Promise<EvaluationDetailResponse> {
  return requestJson<EvaluationDetailResponse>("/api/v1/forecast/evaluation", signal);
}

export function fetchForecastModels(
  signal?: AbortSignal,
): Promise<BaselineComparison[]> {
  return requestJson<BaselineComparison[]>("/api/v1/forecast/models", signal);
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

export function fetchScopedForecastCapabilities(
  signal?: AbortSignal,
): Promise<ScopedForecastCapabilitiesResponse> {
  return requestJson<ScopedForecastCapabilitiesResponse>(
    "/api/v1/forecast/capabilities",
    signal,
  );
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

export function fetchForecastResearchOverviewSummary(
  options: ScopedForecastQueryOptions = {},
  signal?: AbortSignal,
): Promise<ForecastResearchOverviewSummaryResponse> {
  const params = buildScopedForecastSearchParams(options);
  return requestJson<ForecastResearchOverviewSummaryResponse>(
    `/api/v1/forecast/research/overview-summary?${params.toString()}`,
    signal,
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

export function fetchAiStatus(
  signal?: AbortSignal,
): Promise<AiProviderStatus> {
  return requestJson<AiProviderStatus>("/api/v1/ai/status", signal);
}

export function postAiInsight(
  payload: AiInsightRequest,
  signal?: AbortSignal,
): Promise<AiInsightResponse> {
  return requestJson<AiInsightResponse>("/api/v1/ai/insights", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchAssistantTools(
  signal?: AbortSignal,
): Promise<AssistantToolCatalogResponse> {
  return requestJson<AssistantToolCatalogResponse>("/api/v1/ai/tools", signal);
}

export function fetchAssistantRetentionPolicy(
  signal?: AbortSignal,
): Promise<AssistantRetentionPolicyPublic> {
  return requestJson<AssistantRetentionPolicyPublic>(
    "/api/v1/ai/retention-policy",
    signal,
  );
}

export function updateAssistantRetentionPolicy(
  payload: UpdateAssistantRetentionPolicyPayload,
  signal?: AbortSignal,
): Promise<AssistantRetentionPolicyPublic> {
  return requestJson<AssistantRetentionPolicyPublic>(
    "/api/v1/ai/retention-policy",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function fetchAssistantConversations(
  limit = 30,
  signal?: AbortSignal,
): Promise<AssistantConversationListResponse> {
  const params = new URLSearchParams({ limit: String(limit) });
  return requestJson<AssistantConversationListResponse>(
    `/api/v1/ai/conversations?${params.toString()}`,
    signal,
  );
}

export function createAssistantConversation(
  payload: CreateAssistantConversationPayload,
  signal?: AbortSignal,
): Promise<AssistantConversationSummaryItem> {
  return requestJson<AssistantConversationSummaryItem>(
    "/api/v1/ai/conversations",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchAssistantConversationDetail(
  conversationId: string,
  signal?: AbortSignal,
): Promise<AssistantConversationDetailResponse> {
  return requestJson<AssistantConversationDetailResponse>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`,
    signal,
  );
}

export async function deleteAssistantConversation(
  conversationId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`,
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
        errorPayload?.message || "Không thể xóa cuộc trò chuyện lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function postAssistantChatTurn(
  payload: AssistantChatTurnPayload,
  signal?: AbortSignal,
): Promise<AssistantChatTurnResponse> {
  return requestJson<AssistantChatTurnResponse>("/api/v1/ai/chat", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postAiReportTrendAnalysis(
  payload: ReportTrendAiRequestPayload,
  signal?: AbortSignal,
): Promise<ReportTrendAiResponse> {
  return requestJson<ReportTrendAiResponse>("/api/v1/ai/report-trend-analysis", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postAssistantConversationMessage(
  conversationId: string,
  payload: AssistantChatTurnPayload,
  signal?: AbortSignal,
): Promise<AssistantChatTurnResponse> {
  return requestJson<AssistantChatTurnResponse>(
    `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchAiOperationalSummary(
  signal?: AbortSignal,
): Promise<AiOperationalSummaryResponse> {
  return requestJson<AiOperationalSummaryResponse>(
    "/api/v1/ai/operational-summary",
    signal,
  );
}

export function submitAssistantMessageFeedback(
  messageId: string,
  payload: SubmitMessageFeedbackPayload,
  signal?: AbortSignal,
): Promise<AiMessageFeedbackItem> {
  return requestJson<AiMessageFeedbackItem>(
    `/api/v1/ai/messages/${encodeURIComponent(messageId)}/feedback`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchAiLlmopsWorkspace(
  signal?: AbortSignal,
): Promise<AiLlmopsWorkspaceResponse> {
  return requestJson<AiLlmopsWorkspaceResponse>(
    "/api/v1/ai/llmops/workspace",
    signal,
  );
}

export function createAiPromptVersion(
  payload: CreatePromptVersionPayload,
  signal?: AbortSignal,
): Promise<AiPromptVersionItem> {
  return requestJson<AiPromptVersionItem>("/api/v1/ai/llmops/prompts", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function activateAiPromptVersion(
  versionId: string,
  payload: ActivatePromptVersionPayload = {},
  signal?: AbortSignal,
): Promise<AiPromptVersionItem> {
  return requestJson<AiPromptVersionItem>(
    `/api/v1/ai/llmops/prompts/${encodeURIComponent(versionId)}/activate`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function createAiModelPricingRate(
  payload: CreateModelPricingRatePayload,
  signal?: AbortSignal,
): Promise<AiModelPricingRateItem> {
  return requestJson<AiModelPricingRateItem>("/api/v1/ai/llmops/pricing", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateAiGovernancePolicy(
  payload: UpdateAiGovernancePolicyPayload,
  signal?: AbortSignal,
): Promise<AiGovernancePolicyPublic> {
  return requestJson<AiGovernancePolicyPublic>("/api/v1/ai/llmops/policy", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export function purgeAiResponseCache(
  signal?: AbortSignal,
): Promise<PurgeAiCacheResponse> {
  return requestJson<PurgeAiCacheResponse>("/api/v1/ai/llmops/cache/purge", {
    method: "POST",
    body: {},
    signal,
  });
}

export function reviewAiMessageFeedback(
  feedbackId: string,
  payload: ReviewMessageFeedbackPayload,
  signal?: AbortSignal,
): Promise<AiMessageFeedbackItem> {
  return requestJson<AiMessageFeedbackItem>(
    `/api/v1/ai/llmops/feedback/${encodeURIComponent(feedbackId)}/review`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function triggerAiEvalRun(
  payload: TriggerAiEvalRunPayload = { execution_mode: "DETERMINISTIC_OFFLINE" },
  signal?: AbortSignal,
): Promise<AiEvalRunDetailResponse> {
  return requestJson<AiEvalRunDetailResponse>("/api/v1/ai/llmops/eval-runs", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchAiEvalRunDetail(
  evalRunId: string,
  signal?: AbortSignal,
): Promise<AiEvalRunDetailResponse> {
  return requestJson<AiEvalRunDetailResponse>(
    `/api/v1/ai/llmops/eval-runs/${encodeURIComponent(evalRunId)}`,
    signal,
  );
}

export function reviewAiEvalCase(
  caseResultId: string,
  payload: ReviewAiEvalCasePayload,
  signal?: AbortSignal,
): Promise<AiEvalRunDetailResponse> {
  return requestJson<AiEvalRunDetailResponse>(
    `/api/v1/ai/llmops/eval-cases/${encodeURIComponent(caseResultId)}/review`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchKnowledgeWorkspace(
  signal?: AbortSignal,
): Promise<KnowledgeWorkspaceResponse> {
  return requestJson<KnowledgeWorkspaceResponse>(
    "/api/v1/knowledge/workspace",
    signal,
  );
}

export function searchKnowledgeDocuments(
  payload: KnowledgeSearchPayload,
  signal?: AbortSignal,
): Promise<KnowledgeSearchResponse> {
  return requestJson<KnowledgeSearchResponse>("/api/v1/knowledge/search", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchKnowledgeDocumentDetail(
  documentId: string,
  versionLabel?: string | null,
  signal?: AbortSignal,
): Promise<KnowledgeDocumentDetailResponse> {
  const qs = versionLabel?.trim()
    ? `?${new URLSearchParams({ version: versionLabel.trim() }).toString()}`
    : "";
  return requestJson<KnowledgeDocumentDetailResponse>(
    `/api/v1/knowledge/documents/${encodeURIComponent(documentId)}${qs}`,
    signal,
  );
}

export function createKnowledgeDocument(
  payload: CreateKnowledgeDocumentPayload,
  signal?: AbortSignal,
): Promise<KnowledgeDocumentDetailResponse> {
  return requestJson<KnowledgeDocumentDetailResponse>(
    "/api/v1/knowledge/documents",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function publishKnowledgeDocumentVersion(
  documentId: string,
  payload: CreateKnowledgeVersionPayload,
  signal?: AbortSignal,
): Promise<KnowledgeDocumentDetailResponse> {
  return requestJson<KnowledgeDocumentDetailResponse>(
    `/api/v1/knowledge/documents/${encodeURIComponent(documentId)}/versions`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function updateKnowledgeDocumentGovernance(
  documentId: string,
  payload: UpdateKnowledgeGovernancePayload,
  signal?: AbortSignal,
): Promise<KnowledgeDocumentSummaryItem> {
  return requestJson<KnowledgeDocumentSummaryItem>(
    `/api/v1/knowledge/documents/${encodeURIComponent(documentId)}/governance`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export async function deleteKnowledgeDocument(
  documentId: string,
  signal?: AbortSignal,
): Promise<DeleteKnowledgeDocumentResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/knowledge/documents/${encodeURIComponent(documentId)}`,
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
      message: errorPayload?.message || "Không thể xóa tài liệu lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
  return (await response.json()) as DeleteKnowledgeDocumentResponse;
}

export function purgeExpiredKnowledgeDocuments(
  signal?: AbortSignal,
): Promise<PurgeExpiredKnowledgeResponse> {
  return requestJson<PurgeExpiredKnowledgeResponse>(
    "/api/v1/knowledge/retention/purge-expired",
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function triggerKnowledgeEvalRun(
  strategy: KnowledgeRetrievalStrategy = "HYBRID",
  signal?: AbortSignal,
): Promise<KnowledgeEvalRunDetailResponse> {
  return requestJson<KnowledgeEvalRunDetailResponse>(
    "/api/v1/knowledge/eval-runs",
    {
      method: "POST",
      body: { strategy },
      signal,
    },
  );
}

export function fetchKnowledgeEvalRunDetail(
  evalRunId: string,
  signal?: AbortSignal,
): Promise<KnowledgeEvalRunDetailResponse> {
  return requestJson<KnowledgeEvalRunDetailResponse>(
    `/api/v1/knowledge/eval-runs/${encodeURIComponent(evalRunId)}`,
    signal,
  );
}

export function fetchAgentWorkspace(
  signal?: AbortSignal,
): Promise<AgentWorkspaceResponse> {
  return requestJson<AgentWorkspaceResponse>(
    "/api/v1/ai/agents/workspace",
    signal,
  );
}

export function postCreateAgentRun(
  payload: CreateAgentRunPayload,
  signal?: AbortSignal,
): Promise<AgentRunDetailResponse> {
  return requestJson<AgentRunDetailResponse>("/api/v1/ai/agents/runs", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchAgentRunDetail(
  runId: string,
  signal?: AbortSignal,
): Promise<AgentRunDetailResponse> {
  return requestJson<AgentRunDetailResponse>(
    `/api/v1/ai/agents/runs/${encodeURIComponent(runId)}`,
    signal,
  );
}

export function postCancelAgentRun(
  runId: string,
  reason?: string,
  signal?: AbortSignal,
): Promise<AgentRunDetailResponse> {
  return requestJson<AgentRunDetailResponse>(
    `/api/v1/ai/agents/runs/${encodeURIComponent(runId)}/cancel`,
    {
      method: "POST",
      body: { reason: reason ?? "" },
      signal,
    },
  );
}

export function postApproveAgentAction(
  actionId: string,
  decisionNote?: string,
  signal?: AbortSignal,
): Promise<AgentActionDecisionResponse> {
  return requestJson<AgentActionDecisionResponse>(
    `/api/v1/ai/agents/actions/${encodeURIComponent(actionId)}/approve`,
    {
      method: "POST",
      body: { decision_note: decisionNote ?? "" },
      signal,
    },
  );
}

export function postRejectAgentAction(
  actionId: string,
  decisionNote?: string,
  signal?: AbortSignal,
): Promise<AgentActionDecisionResponse> {
  return requestJson<AgentActionDecisionResponse>(
    `/api/v1/ai/agents/actions/${encodeURIComponent(actionId)}/reject`,
    {
      method: "POST",
      body: { decision_note: decisionNote ?? "" },
      signal,
    },
  );
}

export interface RecommendationsFilters {
  windowDays?: WindowDays;
  asOfDate?: string;
  category?: string;
  q?: string;
  alertFilter?: AlertFilter;
}

export function fetchRecommendationsOverview(
  filters: RecommendationsFilters = {},
  signal?: AbortSignal,
): Promise<RecommendationsOverviewResponse> {
  const params = new URLSearchParams();
  if (filters.windowDays !== undefined) {
    params.set("window_days", String(filters.windowDays));
  }
  if (filters.asOfDate) {
    params.set("as_of_date", filters.asOfDate);
  }
  if (filters.category) {
    params.set("category", filters.category);
  }
  if (filters.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  if (filters.alertFilter && filters.alertFilter !== "ALL") {
    params.set("alert_filter", filters.alertFilter);
  }
  const query = params.toString();
  return requestJson<RecommendationsOverviewResponse>(
    `/api/v1/recommendations/overview${query ? `?${query}` : ""}`,
    signal,
  );
}

export function postDecisionAlertReview(
  payload: DecisionReviewRequestPayload,
  signal?: AbortSignal,
): Promise<DecisionReviewSummary> {
  return requestJson<DecisionReviewSummary>("/api/v1/recommendations/reviews", {
    method: "POST",
    body: payload,
    signal,
  });
}

export interface SalesOrdersFilters {
  q?: string;
  dateFrom?: string;
  dateTo?: string;
  channel?: string;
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

export function putSalesMappingProfile(
  profileId: string,
  payload: SaveMappingProfileRequestPayload,
  signal?: AbortSignal,
): Promise<MappingProfileItem> {
  return requestJson<MappingProfileItem>(
    `/api/v1/sales/imports/mapping-profiles/${encodeURIComponent(profileId)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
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

export function createProductVariant(
  productId: string,
  payload: CreateVariantPayload,
  signal?: AbortSignal,
): Promise<ProductVariantItem> {
  return requestJson<ProductVariantItem>(
    `/api/v1/products/${encodeURIComponent(productId)}/variants`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function updateProductVariant(
  productId: string,
  variantId: string,
  payload: UpdateVariantPayload,
  signal?: AbortSignal,
): Promise<ProductVariantItem> {
  return requestJson<ProductVariantItem>(
    `/api/v1/products/${encodeURIComponent(productId)}/variants/${encodeURIComponent(variantId)}`,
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

export function fetchEffectivePrice(
  productId: string,
  options: {
    effectiveOn?: string;
    channel?: string;
    locationId?: string;
    variantId?: string;
  } = {},
  signal?: AbortSignal,
): Promise<EffectivePriceResponse> {
  const params = new URLSearchParams();
  if (options.effectiveOn?.trim()) {
    params.set("effective_on", options.effectiveOn.trim());
  }
  if (options.channel?.trim()) {
    params.set("channel", options.channel.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.variantId?.trim()) {
    params.set("variant_id", options.variantId.trim());
  }
  const query = params.toString();
  return requestJson<EffectivePriceResponse>(
    `/api/v1/products/${encodeURIComponent(productId)}/effective-price${query ? `?${query}` : ""}`,
    signal,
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

export interface InventoryQueryOptions {
  q?: string;
  category?: string;
  stockLevel?: StockLevelFilter;
  status?: ProductStatus | "ALL";
  page?: number;
  pageSize?: number;
}

export function fetchInventory(
  options: InventoryQueryOptions = {},
  signal?: AbortSignal,
): Promise<InventoryListResponse> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.stockLevel && options.stockLevel !== "ALL") {
    params.set("stock_level", options.stockLevel);
  }
  if (options.status && options.status !== "ALL") {
    params.set("status", options.status);
  }
  params.set("page", String(options.page ?? 1));
  params.set("page_size", String(options.pageSize ?? 20));
  return requestJson<InventoryListResponse>(
    `/api/v1/inventory?${params.toString()}`,
    signal,
  );
}

export function postInventoryAdjustment(
  payload: CreateInventoryAdjustmentRequestPayload,
  signal?: AbortSignal,
): Promise<InventoryAdjustmentResponse> {
  return requestJson<InventoryAdjustmentResponse>("/api/v1/inventory/adjustments", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchInventoryHistory(
  productId: string,
  page = 1,
  pageSize = 20,
  signal?: AbortSignal,
): Promise<InventoryHistoryResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson<InventoryHistoryResponse>(
    `/api/v1/inventory/${encodeURIComponent(productId)}/history?${params.toString()}`,
    signal,
  );
}

export function postInventoryImportPreview(
  payload: InventoryImportPreviewRequestPayload,
  signal?: AbortSignal,
): Promise<InventoryImportPreviewResponse> {
  return requestJson<InventoryImportPreviewResponse>("/api/v1/inventory/imports/preview", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function postInventoryImportCommit(
  importId: string,
  signal?: AbortSignal,
): Promise<InventoryImportCommitResponse> {
  return requestJson<InventoryImportCommitResponse>(
    `/api/v1/inventory/imports/${encodeURIComponent(importId)}/commit`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchInventoryImportErrors(
  importId: string,
  page = 1,
  pageSize = 25,
  signal?: AbortSignal,
): Promise<InventoryImportErrorListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return requestJson<InventoryImportErrorListResponse>(
    `/api/v1/inventory/imports/${encodeURIComponent(importId)}/errors?${params.toString()}`,
    signal,
  );
}

export function fetchOrgProfile(signal?: AbortSignal): Promise<OrganizationProfileItem> {
  return requestJson<OrganizationProfileItem>("/api/v1/org/profile", signal);
}

export function patchOrgProfile(
  payload: UpdateOrganizationProfilePayload,
  signal?: AbortSignal,
): Promise<OrganizationProfileItem> {
  return requestJson<OrganizationProfileItem>("/api/v1/org/profile", {
    method: "PATCH",
    body: payload,
    signal,
  });
}

export function fetchOrgLocations(
  includeInactive = false,
  signal?: AbortSignal,
): Promise<OrgLocationsResponse> {
  const query = includeInactive ? "?include_inactive=true" : "";
  return requestJson<OrgLocationsResponse>(`/api/v1/org/locations${query}`, signal);
}

export function createOrgLocation(
  payload: CreateOrgLocationPayload,
  signal?: AbortSignal,
): Promise<OrgLocationItem> {
  return requestJson<OrgLocationItem>("/api/v1/org/locations", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function patchOrgLocation(
  locationId: string,
  payload: UpdateOrgLocationPayload,
  signal?: AbortSignal,
): Promise<OrgLocationItem> {
  return requestJson<OrgLocationItem>(
    `/api/v1/org/locations/${encodeURIComponent(locationId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function fetchOrgCalendar(
  locationId?: string | null,
  signal?: AbortSignal,
): Promise<OrgCalendarResponse> {
  const query = locationId?.trim()
    ? `?${new URLSearchParams({ location_id: locationId.trim() }).toString()}`
    : "";
  return requestJson<OrgCalendarResponse>(`/api/v1/org/calendar${query}`, signal);
}

export function putOrgCalendarDay(
  payload: UpsertCalendarDayPayload,
  signal?: AbortSignal,
): Promise<OrgCalendarDayItem> {
  return requestJson<OrgCalendarDayItem>("/api/v1/org/calendar/days", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export async function deleteOrgCalendarDay(
  calendarId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/org/calendar/days/${encodeURIComponent(calendarId)}`,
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
      message: errorPayload?.message || "Không thể xóa ngày trên lịch kinh doanh.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function fetchOrgChannelMappings(
  signal?: AbortSignal,
): Promise<OrgChannelMappingsResponse> {
  return requestJson<OrgChannelMappingsResponse>("/api/v1/org/channel-mappings", signal);
}

export function putOrgChannelMapping(
  mappingId: string,
  payload: UpdateChannelMappingPayload,
  signal?: AbortSignal,
): Promise<OrgChannelMappingItem> {
  return requestJson<OrgChannelMappingItem>(
    `/api/v1/org/channel-mappings/${encodeURIComponent(mappingId)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function fetchOrgMemberships(signal?: AbortSignal): Promise<OrgMembershipsResponse> {
  return requestJson<OrgMembershipsResponse>("/api/v1/org/memberships", signal);
}

export function putOrgMemberships(
  userId: number,
  payload: UpdateUserMembershipsPayload,
  signal?: AbortSignal,
): Promise<UserLocationMembershipView> {
  return requestJson<UserLocationMembershipView>(
    `/api/v1/org/memberships/${userId}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function fetchOrgPreference(
  signal?: AbortSignal,
): Promise<UserOrgPreferenceResponse> {
  return requestJson<UserOrgPreferenceResponse>("/api/v1/org/preference", signal);
}

export function putOrgPreference(
  payload: UpdateUserOrgPreferencePayload,
  signal?: AbortSignal,
): Promise<UserOrgPreferenceResponse> {
  return requestJson<UserOrgPreferenceResponse>("/api/v1/org/preference", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export interface BranchPerformanceFilters {
  startDate?: string;
  endDate?: string;
  locationId?: string;
}

export function fetchBranchPerformance(
  filters: BranchPerformanceFilters = {},
  signal?: AbortSignal,
): Promise<BranchPerformanceResponse> {
  const params = new URLSearchParams();
  if (filters.startDate) {
    params.set("start_date", filters.startDate);
  }
  if (filters.endDate) {
    params.set("end_date", filters.endDate);
  }
  if (filters.locationId) {
    params.set("location_id", filters.locationId);
  }
  const query = params.toString();
  return requestJson<BranchPerformanceResponse>(
    `/api/v1/org/branch-performance${query ? `?${query}` : ""}`,
    signal,
  );
}

export function fetchConnectorCatalog(
  signal?: AbortSignal,
): Promise<ConnectorCatalogResponse> {
  return requestJson<ConnectorCatalogResponse>(
    "/api/v1/sources/connector-catalog",
    signal,
  );
}

export function fetchSourcesOverview(
  signal?: AbortSignal,
): Promise<SourceListResponse> {
  return requestJson<SourceListResponse>("/api/v1/sources", signal);
}

export function discoverDataSourceSchema(
  sourceId: string,
  signal?: AbortSignal,
): Promise<SourceDiscoveryResponse> {
  return requestJson<SourceDiscoveryResponse>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/discover`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchSourceGovernance(
  sourceId: string,
  signal?: AbortSignal,
): Promise<SourceGovernanceResponse> {
  return requestJson<SourceGovernanceResponse>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/governance`,
    signal,
  );
}

export function triggerDataSourceBackfill(
  sourceId: string,
  payload: TriggerBackfillPayload,
  signal?: AbortSignal,
): Promise<SourceSyncRunItem> {
  return requestJson<SourceSyncRunItem>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/backfill`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function acknowledgeSourceSchemaDrift(
  sourceId: string,
  snapshotId: string,
  note?: string | null,
  signal?: AbortSignal,
): Promise<SourceSchemaSnapshotItem> {
  return requestJson<SourceSchemaSnapshotItem>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/schema-snapshots/${encodeURIComponent(snapshotId)}/acknowledge`,
    {
      method: "POST",
      body: { note: note ?? null },
      signal,
    },
  );
}

export function resolveSourceDeadLetter(
  sourceId: string,
  dlqId: string,
  payload: ReplayDeadLetterPayload,
  signal?: AbortSignal,
): Promise<ReplayDeadLetterResponse> {
  return requestJson<ReplayDeadLetterResponse>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/dead-letters/${encodeURIComponent(dlqId)}/replay`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function triggerSourceReconciliation(
  sourceId: string,
  payload: TriggerReconciliationPayload = {},
  signal?: AbortSignal,
): Promise<SourceReconciliationRunItem> {
  return requestJson<SourceReconciliationRunItem>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/reconcile`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function createDataSource(
  payload: CreateSourcePayload,
  signal?: AbortSignal,
): Promise<DataSourcePublic> {
  return requestJson<DataSourcePublic>("/api/v1/sources", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateDataSource(
  sourceId: string,
  payload: UpdateSourcePayload,
  signal?: AbortSignal,
): Promise<DataSourcePublic> {
  return requestJson<DataSourcePublic>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function testDataSourceConnection(
  sourceId: string,
  signal?: AbortSignal,
): Promise<SourceTestConnectionResponse> {
  return requestJson<SourceTestConnectionResponse>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/test-connection`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function triggerDataSourceSync(
  sourceId: string,
  payload: TriggerSourceSyncPayload = {},
  signal?: AbortSignal,
): Promise<SourceSyncRunItem> {
  return requestJson<SourceSyncRunItem>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/sync`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchDataSourceRuns(
  sourceId: string,
  signal?: AbortSignal,
): Promise<SourceRunListResponse> {
  return requestJson<SourceRunListResponse>(
    `/api/v1/sources/${encodeURIComponent(sourceId)}/runs`,
    signal,
  );
}

export function fetchIntegrationApiKeys(
  signal?: AbortSignal,
): Promise<IntegrationApiKeyListResponse> {
  return requestJson<IntegrationApiKeyListResponse>(
    "/api/v1/sources/api-keys",
    signal,
  );
}

export function createIntegrationApiKey(
  payload: CreateIntegrationApiKeyPayload,
  signal?: AbortSignal,
): Promise<CreateIntegrationApiKeyResponse> {
  return requestJson<CreateIntegrationApiKeyResponse>("/api/v1/sources/api-keys", {
    method: "POST",
    body: payload,
    signal,
  });
}

export async function revokeIntegrationApiKey(
  keyId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/sources/api-keys/${encodeURIComponent(keyId)}`,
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
      message: errorPayload?.message || "Không thể thu hồi khóa kết nối lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function fetchJobsOverview(
  signal?: AbortSignal,
): Promise<JobsOverviewResponse> {
  return requestJson<JobsOverviewResponse>("/api/v1/jobs", signal);
}

export function createJobSchedule(
  payload: CreateSchedulePayload,
  signal?: AbortSignal,
): Promise<JobScheduleItem> {
  return requestJson<JobScheduleItem>("/api/v1/jobs/schedules", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateJobSchedule(
  scheduleId: string,
  payload: UpdateSchedulePayload,
  signal?: AbortSignal,
): Promise<JobScheduleItem> {
  return requestJson<JobScheduleItem>(
    `/api/v1/jobs/schedules/${encodeURIComponent(scheduleId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function triggerJobScheduleNow(
  scheduleId: string,
  signal?: AbortSignal,
): Promise<PlatformJobItem> {
  return requestJson<PlatformJobItem>(
    `/api/v1/jobs/schedules/${encodeURIComponent(scheduleId)}/trigger`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function enqueuePlatformJob(
  payload: EnqueueJobPayload,
  signal?: AbortSignal,
): Promise<PlatformJobItem> {
  return requestJson<PlatformJobItem>("/api/v1/jobs", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function retryPlatformJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<UnifiedTaskItem> {
  return requestJson<UnifiedTaskItem>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/retry`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function cancelPlatformJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<UnifiedTaskItem> {
  return requestJson<UnifiedTaskItem>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export async function downloadJobArtifactCsv(
  jobId: string,
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  return downloadBinaryAttachment(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/artifact`,
    `bao-cao-${jobId}.csv`,
    signal,
  );
}

export function updateIngestionPolicy(
  payload: UpdateIngestionPolicyPayload,
  signal?: AbortSignal,
): Promise<IngestionPolicyPublic> {
  return requestJson<IngestionPolicyPublic>("/api/v1/jobs/policy", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export function reopenIngestionWatermark(
  payload: ReopenWatermarkPayload,
  signal?: AbortSignal,
): Promise<IngestionPolicyPublic> {
  return requestJson<IngestionPolicyPublic>("/api/v1/jobs/policy/reopen", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function fetchLakehouseCatalog(
  options: { q?: string; layer?: CatalogLayerCode } = {},
  signal?: AbortSignal,
): Promise<LakehouseCatalogResponse> {
  const params = new URLSearchParams();
  if (options.q?.trim()) {
    params.set("q", options.q.trim());
  }
  if (options.layer) {
    params.set("layer", options.layer);
  }
  const qs = params.toString();
  return requestJson<LakehouseCatalogResponse>(
    `/api/v1/lakehouse/catalog${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function fetchLakehouseLineage(
  snapshotRef?: string,
  signal?: AbortSignal,
): Promise<LakehouseLineageResponse> {
  const params = new URLSearchParams();
  if (snapshotRef?.trim()) {
    params.set("snapshot_ref", snapshotRef.trim());
  }
  const qs = params.toString();
  return requestJson<LakehouseLineageResponse>(
    `/api/v1/lakehouse/lineage${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function fetchLakehouseSnapshots(
  signal?: AbortSignal,
): Promise<SnapshotsListResponse> {
  return requestJson<SnapshotsListResponse>(
    "/api/v1/lakehouse/snapshots",
    signal,
  );
}

export function fetchSnapshotAsOf(
  snapshotRef: string,
  options: {
    startDate?: string;
    endDate?: string;
    category?: string;
    topLimit?: number;
    compareWith?: string;
  } = {},
  signal?: AbortSignal,
): Promise<SnapshotAsOfResponse> {
  const params = new URLSearchParams();
  if (options.startDate) {
    params.set("start_date", options.startDate);
  }
  if (options.endDate) {
    params.set("end_date", options.endDate);
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.topLimit !== undefined) {
    params.set("top_limit", String(options.topLimit));
  }
  if (options.compareWith?.trim()) {
    params.set("compare_with", options.compareWith.trim());
  }
  const qs = params.toString();
  return requestJson<SnapshotAsOfResponse>(
    `/api/v1/lakehouse/snapshots/${encodeURIComponent(snapshotRef)}/as-of${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function activateLakehouseSnapshot(
  snapshotRef: string,
  payload: ActivateSnapshotRequestPayload,
  signal?: AbortSignal,
): Promise<ActivateSnapshotResponse> {
  return requestJson<ActivateSnapshotResponse>(
    `/api/v1/lakehouse/snapshots/${encodeURIComponent(snapshotRef)}/activate`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchRetentionPlan(
  signal?: AbortSignal,
): Promise<RetentionPlanResponse> {
  return requestJson<RetentionPlanResponse>(
    "/api/v1/lakehouse/retention-plan",
    signal,
  );
}

export function updateRetentionPolicy(
  payload: UpdateRetentionPolicyPayload,
  signal?: AbortSignal,
): Promise<RetentionPolicyPublic> {
  return requestJson<RetentionPolicyPublic>(
    "/api/v1/lakehouse/retention-policy",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function applyRetentionPlan(
  payload: ApplyRetentionPayload,
  signal?: AbortSignal,
): Promise<ApplyRetentionResponse> {
  return requestJson<ApplyRetentionResponse>(
    "/api/v1/lakehouse/retention-plan/apply",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchGovernanceEvents(
  limit = 25,
  signal?: AbortSignal,
): Promise<GovernanceEventItem[]> {
  return requestJson<GovernanceEventItem[]>(
    `/api/v1/lakehouse/governance-events?limit=${limit}`,
    signal,
  );
}

export function fetchLakehouseOverviewSummary(
  signal?: AbortSignal,
): Promise<LakehouseOverviewSummaryResponse> {
  return requestJson<LakehouseOverviewSummaryResponse>(
    "/api/v1/lakehouse/overview-summary",
    signal,
  );
}

export function fetchLakehouseLifecycleWorkspace(
  signal?: AbortSignal,
): Promise<LakehouseLifecycleWorkspaceResponse> {
  return requestJson<LakehouseLifecycleWorkspaceResponse>(
    "/api/v1/lakehouse/lifecycle/workspace",
    signal,
  );
}

export function updateLakehouseStorageTarget(
  payload: UpdateStorageTargetPayload,
  signal?: AbortSignal,
): Promise<StorageTargetItem> {
  return requestJson<StorageTargetItem>(
    "/api/v1/lakehouse/lifecycle/storage-targets",
    { method: "PUT", body: payload, signal },
  );
}

export function publishLakehouseSourceSemantics(
  payload: CreateSourceSemanticsPayload,
  signal?: AbortSignal,
): Promise<SourceSemanticsItem> {
  return requestJson<SourceSemanticsItem>(
    "/api/v1/lakehouse/lifecycle/source-semantics",
    { method: "POST", body: payload, signal },
  );
}

export function proposeLakehouseSchemaEvolution(
  payload: ProposeSchemaEvolutionPayload,
  signal?: AbortSignal,
): Promise<SchemaEvolutionItem> {
  return requestJson<SchemaEvolutionItem>(
    "/api/v1/lakehouse/lifecycle/schema-evolutions",
    { method: "POST", body: payload, signal },
  );
}

export function decideLakehouseSchemaEvolution(
  evolutionId: string,
  payload: DecideSchemaEvolutionPayload,
  signal?: AbortSignal,
): Promise<SchemaEvolutionItem> {
  return requestJson<SchemaEvolutionItem>(
    `/api/v1/lakehouse/lifecycle/schema-evolutions/${encodeURIComponent(evolutionId)}/decide`,
    { method: "POST", body: payload, signal },
  );
}

export function triggerLakehouseCompaction(
  payload: TriggerCompactionPayload,
  signal?: AbortSignal,
): Promise<CompactionRunItem> {
  return requestJson<CompactionRunItem>(
    "/api/v1/lakehouse/lifecycle/compaction-runs",
    { method: "POST", body: payload, signal },
  );
}

export function triggerLakehouseMigration(
  payload: TriggerMigrationPayload,
  signal?: AbortSignal,
): Promise<MigrationRunItem> {
  return requestJson<MigrationRunItem>(
    "/api/v1/lakehouse/lifecycle/migrations",
    { method: "POST", body: payload, signal },
  );
}

export function rollbackLakehouseMigration(
  migrationId: string,
  payload: RollbackMigrationPayload,
  signal?: AbortSignal,
): Promise<MigrationRunItem> {
  return requestJson<MigrationRunItem>(
    `/api/v1/lakehouse/lifecycle/migrations/${encodeURIComponent(migrationId)}/rollback`,
    { method: "POST", body: payload, signal },
  );
}

export function fetchQualityOverview(
  signal?: AbortSignal,
): Promise<QualityOverviewResponse> {
  return requestJson<QualityOverviewResponse>(
    "/api/v1/quality/overview",
    signal,
  );
}

export function fetchQualityProfiling(
  datasetId: ProfileDatasetId = "daily_revenue",
  signal?: AbortSignal,
): Promise<DatasetProfileResponse> {
  const params = new URLSearchParams({ dataset_id: datasetId });
  return requestJson<DatasetProfileResponse>(
    `/api/v1/quality/profiling?${params.toString()}`,
    signal,
  );
}

export function updateFreshnessPolicy(
  payload: UpdateFreshnessPolicyPayload,
  signal?: AbortSignal,
): Promise<FreshnessMonitorSummary> {
  return requestJson<FreshnessMonitorSummary>(
    "/api/v1/quality/freshness-policy",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function createContractProposal(
  payload: CreateContractProposalPayload,
  signal?: AbortSignal,
): Promise<DataContractVersionItem> {
  return requestJson<DataContractVersionItem>(
    "/api/v1/quality/contracts/proposals",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function reviewContractProposal(
  contractId: string,
  payload: ReviewContractProposalPayload,
  signal?: AbortSignal,
): Promise<DataContractVersionItem> {
  return requestJson<DataContractVersionItem>(
    `/api/v1/quality/contracts/proposals/${encodeURIComponent(contractId)}/review`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function generateQualitySuggestions(
  payload: GenerateQualitySuggestionsPayload,
  signal?: AbortSignal,
): Promise<QualitySuggestionItem[]> {
  return requestJson<QualitySuggestionItem[]>(
    "/api/v1/quality/suggestions/generate",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function reviewQualitySuggestion(
  suggestionId: string,
  payload: ReviewQualitySuggestionPayload,
  signal?: AbortSignal,
): Promise<QualitySuggestionItem> {
  return requestJson<QualitySuggestionItem>(
    `/api/v1/quality/suggestions/${encodeURIComponent(suggestionId)}/review`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export interface DeepAnalyticsFilters {
  startDate?: string;
  endDate?: string;
  category?: string;
  productId?: string;
  channel?: string;
  locationId?: string;
  grain?: MetricGrain;
  compareMode?: MetricCompareMode;
}

export function fetchDeepAnalytics(
  filters: DeepAnalyticsFilters = {},
  signal?: AbortSignal,
): Promise<DeepAnalyticsResponse> {
  const params = new URLSearchParams();
  if (filters.startDate) params.set("start_date", filters.startDate);
  if (filters.endDate) params.set("end_date", filters.endDate);
  if (filters.category) params.set("category", filters.category);
  if (filters.productId) params.set("product_id", filters.productId);
  if (filters.channel) params.set("channel", filters.channel);
  if (filters.locationId) params.set("location_id", filters.locationId);
  if (filters.grain) params.set("grain", filters.grain);
  if (filters.compareMode) params.set("compare_mode", filters.compareMode);
  const qs = params.toString();
  return requestJson<DeepAnalyticsResponse>(
    `/api/v1/analytics/deep-dive${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function fetchBusinessTargets(
  options: {
    includeArchived?: boolean;
    locationId?: string;
    category?: string;
  } = {},
  signal?: AbortSignal,
): Promise<BusinessTargetListResponse> {
  const params = new URLSearchParams();
  if (options.includeArchived) params.set("include_archived", "true");
  if (options.locationId) params.set("location_id", options.locationId);
  if (options.category) params.set("category", options.category);
  const qs = params.toString();
  return requestJson<BusinessTargetListResponse>(
    `/api/v1/analytics/targets${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function createBusinessTarget(
  payload: CreateBusinessTargetPayload,
  signal?: AbortSignal,
): Promise<BusinessTargetProgressItem> {
  return requestJson<BusinessTargetProgressItem>("/api/v1/analytics/targets", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateBusinessTarget(
  targetId: string,
  payload: UpdateBusinessTargetPayload,
  signal?: AbortSignal,
): Promise<BusinessTargetProgressItem> {
  return requestJson<BusinessTargetProgressItem>(
    `/api/v1/analytics/targets/${encodeURIComponent(targetId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function fetchAnalyticsSavedViews(
  signal?: AbortSignal,
): Promise<AnalyticsSavedViewListResponse> {
  return requestJson<AnalyticsSavedViewListResponse>(
    "/api/v1/analytics/saved-views",
    signal,
  );
}

export function createAnalyticsSavedView(
  payload: CreateAnalyticsSavedViewPayload,
  signal?: AbortSignal,
): Promise<AnalyticsSavedViewItem> {
  return requestJson<AnalyticsSavedViewItem>("/api/v1/analytics/saved-views", {
    method: "POST",
    body: payload,
    signal,
  });
}

export async function deleteAnalyticsSavedView(
  viewId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/analytics/saved-views/${encodeURIComponent(viewId)}`,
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
      message: errorPayload?.message || "Không thể xóa bộ lọc đã lưu lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function fetchDashboardWorkspace(
  signal?: AbortSignal,
): Promise<DashboardWorkspaceResponse> {
  return requestJson<DashboardWorkspaceResponse>(
    "/api/v1/dashboard/workspace",
    signal,
  );
}

export function updateDashboardPreference(
  payload: UpdateDashboardPreferencePayload,
  signal?: AbortSignal,
): Promise<DashboardPreferencePublic> {
  return requestJson<DashboardPreferencePublic>("/api/v1/dashboard/preferences", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export function resetDashboardPreference(
  signal?: AbortSignal,
): Promise<DashboardWorkspaceResponse> {
  return requestJson<DashboardWorkspaceResponse>(
    "/api/v1/dashboard/preferences/reset",
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function createDashboardLayout(
  payload: CreateDashboardLayoutPayload,
  signal?: AbortSignal,
): Promise<DashboardLayoutItem> {
  return requestJson<DashboardLayoutItem>("/api/v1/dashboard/layouts", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateDashboardLayout(
  layoutId: string,
  payload: UpdateDashboardLayoutPayload,
  signal?: AbortSignal,
): Promise<DashboardLayoutItem> {
  return requestJson<DashboardLayoutItem>(
    `/api/v1/dashboard/layouts/${encodeURIComponent(layoutId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export async function deleteDashboardLayout(
  layoutId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/dashboard/layouts/${encodeURIComponent(layoutId)}`,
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
      message: errorPayload?.message || "Không thể xóa bố cục đã lưu lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export function createDashboardSnapshot(
  payload: CreateDashboardSnapshotPayload,
  signal?: AbortSignal,
): Promise<DashboardSnapshotDetailResponse> {
  return requestJson<DashboardSnapshotDetailResponse>(
    "/api/v1/dashboard/snapshots",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchDashboardSnapshotDetail(
  snapshotId: string,
  signal?: AbortSignal,
): Promise<DashboardSnapshotDetailResponse> {
  return requestJson<DashboardSnapshotDetailResponse>(
    `/api/v1/dashboard/snapshots/${encodeURIComponent(snapshotId)}`,
    signal,
  );
}

export function updateDashboardSnapshotAcl(
  snapshotId: string,
  payload: UpdateDashboardSnapshotAclPayload,
  signal?: AbortSignal,
): Promise<DashboardSnapshotDetailResponse> {
  return requestJson<DashboardSnapshotDetailResponse>(
    `/api/v1/dashboard/snapshots/${encodeURIComponent(snapshotId)}/acl`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export async function deleteDashboardSnapshot(
  snapshotId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/dashboard/snapshots/${encodeURIComponent(snapshotId)}`,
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
      message: errorPayload?.message || "Không thể xóa bản chụp tổng quan lúc này.",
      status: response.status,
      errorCode,
      isNetworkError: false,
      details: errorPayload?.details ?? null,
    });
  }
}

export interface AnomaliesOverviewQueryOptions {
  scopeType?: AnomalyScopeType;
  category?: string;
  productId?: string;
  locationId?: string;
  metricId?: AnomalyMetricId;
  severity?: AnomalySeverity;
  direction?: AnomalyDirection;
  feedbackFilter?: string;
  startDate?: string;
  endDate?: string;
  limit?: number;
}

export function fetchAnomaliesOverview(
  options: AnomaliesOverviewQueryOptions = {},
  signal?: AbortSignal,
): Promise<AnomalyOverviewResponse> {
  const params = new URLSearchParams();
  if (options.scopeType) {
    params.set("scope_type", options.scopeType);
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.productId?.trim()) {
    params.set("product_id", options.productId.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.metricId) {
    params.set("metric_id", options.metricId);
  }
  if (options.severity) {
    params.set("severity", options.severity);
  }
  if (options.direction) {
    params.set("direction", options.direction);
  }
  if (options.feedbackFilter && options.feedbackFilter !== "ALL") {
    params.set("feedback_filter", options.feedbackFilter);
  }
  if (options.startDate?.trim()) {
    params.set("start_date", options.startDate.trim());
  }
  if (options.endDate?.trim()) {
    params.set("end_date", options.endDate.trim());
  }
  if (typeof options.limit === "number") {
    params.set("limit", String(options.limit));
  }
  const qs = params.toString();
  return requestJson<AnomalyOverviewResponse>(
    `/api/v1/anomalies/overview${qs ? `?${qs}` : ""}`,
    signal,
  );
}

export function fetchAnomalyEventDetail(
  eventId: string,
  signal?: AbortSignal,
): Promise<AnomalyEventDetailResponse> {
  return requestJson<AnomalyEventDetailResponse>(
    `/api/v1/anomalies/events/${encodeURIComponent(eventId)}`,
    signal,
  );
}

export function submitAnomalyFeedback(
  eventId: string,
  payload: SubmitAnomalyFeedbackPayload,
  signal?: AbortSignal,
): Promise<AnomalyEventDetailResponse> {
  return requestJson<AnomalyEventDetailResponse>(
    `/api/v1/anomalies/events/${encodeURIComponent(eventId)}/feedback`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function fetchAnomalyEvaluation(
  signal?: AbortSignal,
): Promise<AnomalyEvaluationResponse> {
  return requestJson<AnomalyEvaluationResponse>(
    "/api/v1/anomalies/evaluation",
    signal,
  );
}

export function triggerAnomalyScan(
  reason?: string,
  signal?: AbortSignal,
): Promise<AnomalyEvaluationResponse> {
  return requestJson<AnomalyEvaluationResponse>("/api/v1/anomalies/runs/scan", {
    method: "POST",
    body: reason ? { reason } : {},
    signal,
  });
}

export function updateAnomalyPolicy(
  payload: UpdateAnomalyPolicyPayload,
  signal?: AbortSignal,
): Promise<AnomalyEvaluationResponse> {
  return requestJson<AnomalyEvaluationResponse>("/api/v1/anomalies/policy", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export const ALERTS_REFRESH_EVENT = "retail:alerts-refresh";

export function dispatchAlertsRefreshEvent(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(ALERTS_REFRESH_EVENT));
  }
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

export function fetchOperationalTasks(
  options: {
    locationId?: string;
    statusFilter?: OperationalTaskStatus;
    limit?: number;
  } = {},
  signal?: AbortSignal,
): Promise<OperationalTaskListResponse> {
  const params = new URLSearchParams();
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.statusFilter) {
    params.set("status_filter", options.statusFilter);
  }
  if (typeof options.limit === "number") {
    params.set("limit", String(options.limit));
  }
  const qs = params.toString();
  return requestJson<OperationalTaskListResponse>(
    `/api/v1/alerts/tasks${qs ? `?${qs}` : ""}`,
    signal,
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

export function fetchOperationalTaskDetail(
  taskId: string,
  signal?: AbortSignal,
): Promise<OperationalTaskItem> {
  return requestJson<OperationalTaskItem>(
    `/api/v1/alerts/tasks/${encodeURIComponent(taskId)}`,
    signal,
  );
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
  signal?: AbortSignal,
): Promise<DecisionWorkspaceResponse> {
  return requestJson<DecisionWorkspaceResponse>("/api/v1/decisions/workspace", signal);
}

export function fetchDecisionsOverviewSummary(
  locationId?: string,
  signal?: AbortSignal,
): Promise<DecisionOverviewSummaryResponse> {
  const suffix = locationId?.trim()
    ? `?location_id=${encodeURIComponent(locationId.trim())}`
    : "";
  return requestJson<DecisionOverviewSummaryResponse>(
    `/api/v1/decisions/overview-summary${suffix}`,
    signal,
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

export function fetchInventoryOverviewSummary(
  params?: {
    locationId?: string;
    category?: string;
    startDate?: string;
    endDate?: string;
  },
  signal?: AbortSignal,
): Promise<DashboardInventoryOverviewSummary> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.category?.trim()) {
    sp.set("category", params.category.trim());
  }
  if (params?.startDate?.trim()) {
    sp.set("start_date", params.startDate.trim());
  }
  if (params?.endDate?.trim()) {
    sp.set("end_date", params.endDate.trim());
  }
  const qs = sp.toString();
  return requestJson<DashboardInventoryOverviewSummary>(
    `/api/v1/inventory/overview-summary${qs ? `?${qs}` : ""}`,
    { signal },
  );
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
  return requestJson<StockTransferListResponse>("/api/v1/inventory/transfers", {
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

export function dispatchStockTransfer(
  transferId: string,
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<StockTransferItem> {
  return requestJson<StockTransferItem>(
    `/api/v1/inventory/transfers/${encodeURIComponent(transferId)}/dispatch`,
    {
      method: "POST",
      body: idempotencyKey ? { idempotency_key: idempotencyKey } : {},
      signal,
    },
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

export function updateSupplier(
  supplierId: string,
  payload: UpdateSupplierRequest,
  signal?: AbortSignal,
): Promise<SupplierItem> {
  return requestJson<SupplierItem>(
    `/api/v1/purchasing/suppliers/${encodeURIComponent(supplierId)}`,
    { method: "PATCH", body: payload, signal },
  );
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

export function updateSupplierTerm(
  termId: string,
  payload: UpdateSupplierTermRequest,
  signal?: AbortSignal,
): Promise<SupplierProductTermItem> {
  return requestJson<SupplierProductTermItem>(
    `/api/v1/purchasing/terms/${encodeURIComponent(termId)}`,
    { method: "PATCH", body: payload, signal },
  );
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

export function fetchGoodsReceiptDetail(
  receiptId: string,
  signal?: AbortSignal,
): Promise<GoodsReceiptItem> {
  return requestJson<GoodsReceiptItem>(
    `/api/v1/purchasing/receipts/${encodeURIComponent(receiptId)}`,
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

export function fetchReplenishmentOverviewSummary(
  params?: {
    locationId?: string;
    reviewHorizonDays?: ReplenishmentHorizonDays;
  },
  signal?: AbortSignal,
): Promise<ReplenishmentOverviewSummaryResponse> {
  const sp = new URLSearchParams();
  if (params?.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  if (params?.reviewHorizonDays) {
    sp.set("review_horizon_days", String(params.reviewHorizonDays));
  }
  const qs = sp.toString();
  return requestJson<ReplenishmentOverviewSummaryResponse>(
    `/api/v1/replenishment/overview-summary${qs ? `?${qs}` : ""}`,
    { signal },
  );
}

export function previewReplenishmentEvaluation(
  payload: ReplenishmentPolicyPayload,
  signal?: AbortSignal,
): Promise<ReplenishmentComputationResult> {
  return requestJson<ReplenishmentComputationResult>(
    "/api/v1/replenishment/preview",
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

// ---------------------------------------------------------------------------
// AUDIT-67: Centralized Append-Only Audit, Privacy, Access Reviews & Backups
// ---------------------------------------------------------------------------

export function fetchAuditWorkspace(
  limit = 80,
  signal?: AbortSignal,
): Promise<AuditWorkspaceResponse> {
  const qs = new URLSearchParams({ limit: String(limit) });
  return requestJson<AuditWorkspaceResponse>(
    `/api/v1/audit/workspace?${qs.toString()}`,
    { signal },
  );
}

export function fetchAuditEvents(
  params?: {
    event_domain?: string;
    severity?: string;
    outcome?: string;
    location_id?: string;
    q?: string;
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<CentralAuditEventsResponse> {
  const qs = new URLSearchParams();
  if (params?.event_domain) qs.set("event_domain", params.event_domain);
  if (params?.severity) qs.set("severity", params.severity);
  if (params?.outcome) qs.set("outcome", params.outcome);
  if (params?.location_id) qs.set("location_id", params.location_id);
  if (params?.q) qs.set("q", params.q);
  if (params?.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return requestJson<CentralAuditEventsResponse>(
    `/api/v1/audit/events${query ? `?${query}` : ""}`,
    { signal },
  );
}

export function getAuditEventsExportCsvUrl(params?: {
  event_domain?: string;
  severity?: string;
  location_id?: string;
}): string {
  const qs = new URLSearchParams();
  if (params?.event_domain) qs.set("event_domain", params.event_domain);
  if (params?.severity) qs.set("severity", params.severity);
  if (params?.location_id) qs.set("location_id", params.location_id);
  const query = qs.toString();
  return `${API_BASE_URL}/api/v1/audit/events/export${query ? `?${query}` : ""}`;
}

export function verifyAuditChain(
  signal?: AbortSignal,
): Promise<ChainVerificationResponse> {
  return requestJson<ChainVerificationResponse>("/api/v1/audit/verify-chain", {
    method: "POST",
    body: {},
    signal,
  });
}

export function updatePrivacyPolicy(
  payload: UpdatePrivacyPolicyPayload,
  signal?: AbortSignal,
): Promise<PrivacyAccessReviewPolicyPublic> {
  return requestJson<PrivacyAccessReviewPolicyPublic>(
    "/api/v1/audit/privacy-policy",
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function runAccessReviewScan(
  reviewType: AccessReviewType = "ROLE_PERMISSION_REVIEW",
  signal?: AbortSignal,
): Promise<AccessReviewAttestationItem> {
  return requestJson<AccessReviewAttestationItem>(
    "/api/v1/audit/access-reviews/run",
    {
      method: "POST",
      body: { review_type: reviewType },
      signal,
    },
  );
}

export function decideAccessReview(
  reviewId: string,
  payload: { decision: AccessReviewDecision; review_note?: string | null },
  signal?: AbortSignal,
): Promise<AccessReviewAttestationItem> {
  return requestJson<AccessReviewAttestationItem>(
    `/api/v1/audit/access-reviews/${encodeURIComponent(reviewId)}/decide`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function verifyThreatReview(
  reviewId: string,
  payload: {
    control_status?: ThreatControlStatus;
    mitigation_summary_vi?: string;
  },
  signal?: AbortSignal,
): Promise<SecurityThreatReviewItem> {
  return requestJson<SecurityThreatReviewItem>(
    `/api/v1/audit/threat-reviews/${encodeURIComponent(reviewId)}/verify`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function createBackupBundle(
  payload: {
    bundle_scope: BackupBundleScope;
    include_auth_partition: boolean;
  },
  signal?: AbortSignal,
): Promise<BackupRecoveryManifestItem> {
  return requestJson<BackupRecoveryManifestItem>("/api/v1/audit/backups", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function verifyBackupIsolatedRestore(
  backupId: string,
  signal?: AbortSignal,
): Promise<BackupRecoveryManifestItem> {
  return requestJson<BackupRecoveryManifestItem>(
    `/api/v1/audit/backups/${encodeURIComponent(backupId)}/verify-restore`,
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function fetchOpsOverview(
  signal?: AbortSignal,
): Promise<OpsOverviewResponse> {
  return requestJson<OpsOverviewResponse>("/api/v1/ops/overview", signal);
}

export function flushOpsTelemetry(
  signal?: AbortSignal,
): Promise<OpsTelemetryRollupItem> {
  return requestJson<OpsTelemetryRollupItem>("/api/v1/ops/telemetry/flush", {
    method: "POST",
    body: {},
    signal,
  });
}

export function triggerOpsSecurityScan(
  signal?: AbortSignal,
): Promise<OpsVerificationRunItem> {
  return requestJson<OpsVerificationRunItem>(
    "/api/v1/ops/verify/security-scan",
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function triggerOpsLoadBaseline(
  rounds = 25,
  signal?: AbortSignal,
): Promise<OpsVerificationRunItem> {
  return requestJson<OpsVerificationRunItem>(
    "/api/v1/ops/verify/load-baseline",
    {
      method: "POST",
      body: { rounds },
      signal,
    },
  );
}

export function triggerOpsReleaseRepro(
  signal?: AbortSignal,
): Promise<OpsVerificationRunItem> {
  return requestJson<OpsVerificationRunItem>(
    "/api/v1/ops/verify/release-repro",
    {
      method: "POST",
      body: {},
      signal,
    },
  );
}

export function recordOpsDeploymentEvent(
  payload: RecordDeploymentEventPayload,
  signal?: AbortSignal,
): Promise<OpsDeploymentEventItem> {
  return requestJson<OpsDeploymentEventItem>("/api/v1/ops/deployments", {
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

export function postOidcStart(
  providerKey: OidcProviderKey,
  redirectUri?: string,
  signal?: AbortSignal,
): Promise<{
  provider_key: OidcProviderKey;
  state: string;
  authorize_url: string;
  expires_at: string;
  live_verified: boolean;
}> {
  return requestJson(`/api/v1/auth/oidc/${encodeURIComponent(providerKey)}/start`, {
    method: "POST",
    body: redirectUri ? { redirect_uri: redirectUri } : {},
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

export function unlinkSsoProvider(
  providerKey: OidcProviderKey,
  signal?: AbortSignal,
): Promise<void> {
  return requestJson<void>(
    `/api/v1/identity/oidc/links/${encodeURIComponent(providerKey)}`,
    {
      method: "DELETE",
      signal,
    },
  );
}

export function createAccessRequest(
  payload: CreateAccessRequestPayload,
  signal?: AbortSignal,
): Promise<AccessRequestItem> {
  return requestJson<AccessRequestItem>("/api/v1/identity/access-requests", {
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

export function revokeAccessRequest(
  requestId: string,
  payload: { review_note?: string | null },
  signal?: AbortSignal,
): Promise<AccessRequestItem> {
  return requestJson<AccessRequestItem>(
    `/api/v1/identity/access-requests/${encodeURIComponent(requestId)}/revoke`,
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

export function updateIdentitySecurityPolicy(
  payload: UpdateIdentitySecurityPolicyPayload,
  signal?: AbortSignal,
): Promise<IdentitySecurityPolicyPublic> {
  return requestJson<IdentitySecurityPolicyPublic>("/api/v1/identity/admin/policy", {
    method: "PUT",
    body: payload,
    signal,
  });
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

export function upsertOidcProviderConfig(
  providerKey: OidcProviderKey,
  payload: UpsertOidcProviderPayload,
  signal?: AbortSignal,
): Promise<IdentityOidcProviderPublic> {
  return requestJson<IdentityOidcProviderPublic>(
    `/api/v1/identity/admin/oidc/providers/${encodeURIComponent(providerKey)}`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function adminCreateSsoLink(
  payload: {
    user_id: number;
    provider_key: OidcProviderKey;
    subject_id: string;
    external_email?: string | null;
  },
  signal?: AbortSignal,
): Promise<IdentitySsoLinkPublic> {
  return requestJson<IdentitySsoLinkPublic>("/api/v1/identity/admin/oidc/links", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function createAbacPolicy(
  payload: CreateAbacPolicyPayload,
  signal?: AbortSignal,
): Promise<AbacPolicyItem> {
  return requestJson<AbacPolicyItem>("/api/v1/identity/admin/abac/policies", {
    method: "POST",
    body: payload,
    signal,
  });
}

export function updateAbacPolicy(
  policyId: string,
  payload: { is_active?: boolean; description_vi?: string | null },
  signal?: AbortSignal,
): Promise<AbacPolicyItem> {
  return requestJson<AbacPolicyItem>(
    `/api/v1/identity/admin/abac/policies/${encodeURIComponent(policyId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function evaluateAbacPolicyTest(
  payload: AbacEvaluatePayload,
  signal?: AbortSignal,
): Promise<AbacEvaluateResponse> {
  return requestJson<AbacEvaluateResponse>("/api/v1/identity/admin/abac/evaluate", {
    method: "POST",
    body: payload,
    signal,
  });
}

export const TENANT_CONTEXT_CHANGED_EVENT = "retail:tenant-context-changed";

export function dispatchTenantContextChangedEvent(
  ctx?: TenantContextResponse,
): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent<{ context?: TenantContextResponse }>(
        TENANT_CONTEXT_CHANGED_EVENT,
        { detail: { context: ctx } },
      ),
    );
  }
}

export function fetchTenantContext(
  signal?: AbortSignal,
): Promise<TenantContextResponse> {
  return requestJson<TenantContextResponse>("/api/v1/tenant/context", {
    signal,
  });
}

export async function switchTenantContext(
  payload: { tenant_id: string; workspace_id?: string | null },
  signal?: AbortSignal,
): Promise<TenantContextResponse> {
  const result = await requestJson<TenantContextResponse>(
    "/api/v1/tenant/context/switch",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
  dispatchTenantContextChangedEvent(result);
  return result;
}

export function fetchTenantAdminWorkspace(
  signal?: AbortSignal,
): Promise<TenantAdminWorkspaceResponse> {
  return requestJson<TenantAdminWorkspaceResponse>(
    "/api/v1/tenant/admin/workspace",
    { signal },
  );
}

export async function createTenantOrg(
  payload: CreateTenantPayload,
  signal?: AbortSignal,
): Promise<TenantContextResponse> {
  const result = await requestJson<TenantContextResponse>(
    "/api/v1/tenant/admin/tenants",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
  dispatchTenantContextChangedEvent(result);
  return result;
}

export function updateTenantOrg(
  tenantId: string,
  payload: UpdateTenantPayload,
  signal?: AbortSignal,
): Promise<TenantPublic> {
  return requestJson<TenantPublic>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}`,
    {
      method: "PATCH",
      body: payload,
      signal,
    },
  );
}

export function createTenantWorkspace(
  tenantId: string,
  payload: CreateWorkspacePayload,
  signal?: AbortSignal,
): Promise<TenantWorkspacePublic> {
  return requestJson<TenantWorkspacePublic>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/workspaces`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function upsertTenantMembership(
  tenantId: string,
  payload: UpsertTenantMembershipPayload,
  signal?: AbortSignal,
): Promise<TenantMembershipItem> {
  return requestJson<TenantMembershipItem>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/memberships`,
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}

export function updateTenantQuota(
  tenantId: string,
  payload: UpdateTenantQuotaPayload,
  signal?: AbortSignal,
): Promise<TenantQuotaPublic> {
  return requestJson<TenantQuotaPublic>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/quotas`,
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function runTenantRetention(
  tenantId: string,
  dryRun = true,
  signal?: AbortSignal,
): Promise<TenantRetentionRunResponse> {
  return requestJson<TenantRetentionRunResponse>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/retention-run`,
    {
      method: "POST",
      body: { dry_run: dryRun },
      signal,
    },
  );
}

export function createTenantPortabilityBundle(
  tenantId: string,
  bundleType: "TENANT_PORTABILITY_EXPORT" | "RETENTION_ARCHIVE" = "TENANT_PORTABILITY_EXPORT",
  signal?: AbortSignal,
): Promise<TenantPortabilityBundleItem> {
  return requestJson<TenantPortabilityBundleItem>(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/export-portability`,
    {
      method: "POST",
      body: {
        bundle_type: bundleType,
        include_workspaces: true,
        include_lifecycle_events: true,
      },
      signal,
    },
  );
}

export async function downloadTenantPortabilityBundle(
  tenantId: string,
  bundleId: string,
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  return downloadBinaryAttachment(
    `/api/v1/tenant/admin/tenants/${encodeURIComponent(tenantId)}/portability/${encodeURIComponent(bundleId)}/download`,
    `goi-chuyen-doi-${tenantId}.zip`,
    signal,
  );
}

export function fetchCrossOrgSummary(
  signal?: AbortSignal,
): Promise<CrossOrgAggregationResponse> {
  return requestJson<CrossOrgAggregationResponse>(
    "/api/v1/tenant/cross-org/summary",
    { signal },
  );
}

export const SAAS_CAPABILITIES_CHANGED_EVENT = "rdai:saas-capabilities-changed";

export function fetchSaasPlans(
  signal?: AbortSignal,
): Promise<SaasPlanPublic[]> {
  return requestJson<SaasPlanPublic[]>("/api/v1/saas/plans", { signal });
}

export function fetchSaasCapabilities(
  signal?: AbortSignal,
): Promise<SaasCapabilitiesResponse> {
  return requestJson<SaasCapabilitiesResponse>("/api/v1/saas/capabilities", {
    signal,
  });
}

export function fetchSaasWorkspace(
  signal?: AbortSignal,
): Promise<SaasWorkspaceResponse> {
  return requestJson<SaasWorkspaceResponse>("/api/v1/saas/workspace", {
    signal,
  });
}

export function updateSaasSubscription(
  payload: UpdateSubscriptionPayload,
  signal?: AbortSignal,
): Promise<SaasWorkspaceResponse> {
  return requestJson<SaasWorkspaceResponse>("/api/v1/saas/subscription", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export function meterAndIssueSaasInvoice(
  notesVi?: string | null,
  signal?: AbortSignal,
): Promise<SaasInvoicePublic> {
  return requestJson<SaasInvoicePublic>("/api/v1/saas/usage/meter-invoice", {
    method: "POST",
    body: { notes_vi: notesVi?.trim() ? notesVi.trim() : null },
    signal,
  });
}

export function updateSaasBillingProvider(
  payload: UpdateBillingProviderPayload,
  signal?: AbortSignal,
): Promise<BillingProviderConfigPublic> {
  return requestJson<BillingProviderConfigPublic>(
    "/api/v1/saas/billing-provider",
    {
      method: "PUT",
      body: payload,
      signal,
    },
  );
}

export function updateTenantBranding(
  payload: UpdateBrandDomainPayload,
  signal?: AbortSignal,
): Promise<TenantBrandDomainPublic> {
  return requestJson<TenantBrandDomainPublic>("/api/v1/saas/branding", {
    method: "PUT",
    body: payload,
    signal,
  });
}

export function verifyDomainPolicy(
  declaredTxtRecord?: string | null,
  signal?: AbortSignal,
): Promise<TenantBrandDomainPublic> {
  return requestJson<TenantBrandDomainPublic>(
    "/api/v1/saas/branding/verify-domain-policy",
    {
      method: "POST",
      body: {
        declared_txt_record: declaredTxtRecord?.trim()
          ? declaredTxtRecord.trim()
          : null,
      },
      signal,
    },
  );
}

export async function downloadSaasInvoiceExport(
  invoiceId: string,
  invoiceNumber: string,
  signal?: AbortSignal,
): Promise<ReportCsvDownloadResult> {
  return downloadBinaryAttachment(
    `/api/v1/saas/invoices/${encodeURIComponent(invoiceId)}/export`,
    `${invoiceNumber || invoiceId}.json`,
    signal,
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

export function postBusinessHealthAiDiagnosis(
  payload: BusinessHealthAiDiagnosisRequest,
  signal?: AbortSignal,
): Promise<BusinessHealthAiDiagnosisResponse> {
  return requestJson<BusinessHealthAiDiagnosisResponse>(
    "/api/v1/health-analytics/ai-diagnosis",
    {
      method: "POST",
      body: payload,
      signal,
    },
  );
}
