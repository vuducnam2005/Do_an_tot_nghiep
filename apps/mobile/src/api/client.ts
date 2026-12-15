import type {
  AiProviderStatus,
  AlertsWorkspaceResponse,
  AssistantConversationDetailResponse,
  AssistantConversationSummaryItem,
  DecisionWorkspaceResponse,
  LoginOrChallengeResponse,
  LoginResponse,
  MobileBiometricType,
  MobileBootstrapResponse,
  MobileCommerceOrderItem,
  MobileCompatibilityResponse,
  MobileCskhTicketDetail,
  MobileCskhTicketSummary,
  MobileDeviceItem,
  MobileDevicesWorkspaceResponse,
  MobilePlatform,
  MobilePushPermissionStatus,
  MobilePushProvider,
  MobileReadSyncBundleResponse,
  ReportPreviewResponse,
  TestMobilePushDispatchResponse,
} from "./types";

export const MOBILE_APP_VERSION = "1.0.0";
export const EXPECTED_CONTRACT_VERSION = "v1";

export class MobileApiError extends Error {
  readonly status: number;
  readonly errorCode: string;

  constructor(status: number, errorCode: string, message: string) {
    super(message);
    this.name = "MobileApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export interface MobileClientConfig {
  baseUrl: string;
  getToken: () => string | null;
  getDeviceInstallId: () => string;
  getTenantHeaders?: () => { tenantId?: string; workspaceId?: string };
  onSessionInvalidated?: (reason: string) => void;
  fetchImpl?: typeof fetch;
}

export function normalizeBaseUrl(raw: string): string {
  const cleaned = raw.trim().replace(/\/+$/, "");
  if (!/^https?:\/\/[A-Za-z0-9._:-]+$/.test(cleaned)) {
    throw new MobileApiError(
      422,
      "INVALID_SERVER_URL",
      "Địa chỉ máy chủ không hợp lệ. Chỉ chấp nhận đường dẫn http:// hoặc https:// hợp lệ.",
    );
  }
  return cleaned;
}

export function isAppVersionCompatible(
  currentVersion: string,
  minSupportedVersion: string,
): boolean {
  const parse = (v: string): [number, number, number] => {
    const parts = v.split(".").map((n) => Number.parseInt(n, 10) || 0);
    return [parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0];
  };
  const cur = parse(currentVersion);
  const min = parse(minSupportedVersion);
  for (let i = 0; i < 3; i += 1) {
    if (cur[i] > min[i]) return true;
    if (cur[i] < min[i]) return false;
  }
  return true;
}

export class SharedMobileApiClient {
  private readonly cfg: MobileClientConfig;

  constructor(cfg: MobileClientConfig) {
    this.cfg = cfg;
  }

  private async request<T>(
    path: string,
    init: {
      method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
      body?: unknown;
      requiresAuth?: boolean;
      timeoutMs?: number;
    } = {},
  ): Promise<T> {
    const method = init.method ?? "GET";
    const requiresAuth = init.requiresAuth ?? true;
    const baseUrl = normalizeBaseUrl(this.cfg.baseUrl);
    const url = `${baseUrl}${path}`;

    const headers: Record<string, string> = {
      Accept: "application/json",
      "X-Mobile-App-Version": MOBILE_APP_VERSION,
      "X-Mobile-Device-ID": this.cfg.getDeviceInstallId(),
    };
    if (init.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (requiresAuth) {
      const token = this.cfg.getToken();
      if (!token) {
        throw new MobileApiError(
          401,
          "AUTHENTICATION_REQUIRED",
          "Phiên đăng nhập không tồn tại. Vui lòng đăng nhập lại.",
        );
      }
      headers.Authorization = `Bearer ${token}`;
    }
    const tenantHeaders = this.cfg.getTenantHeaders?.();
    if (tenantHeaders?.tenantId) {
      headers["X-Tenant-ID"] = tenantHeaders.tenantId;
    }
    if (tenantHeaders?.workspaceId) {
      headers["X-Workspace-ID"] = tenantHeaders.workspaceId;
    }

    const fetchFn = this.cfg.fetchImpl ?? fetch;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), init.timeoutMs ?? 15000);

    let res: Response;
    try {
      res = await fetchFn(url, {
        method,
        headers,
        body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
        signal: controller.signal,
      });
    } catch {
      throw new MobileApiError(
        0,
        "NETWORK_UNAVAILABLE",
        "Không thể kết nối tới máy chủ. Kiểm tra kết nối mạng hoặc xem dữ liệu ngoại tuyến đã lưu.",
      );
    } finally {
      clearTimeout(timer);
    }

    const contractVer = res.headers.get("X-Contract-Version");
    if (contractVer && contractVer !== EXPECTED_CONTRACT_VERSION) {
      throw new MobileApiError(
        426,
        "CONTRACT_VERSION_MISMATCH",
        "Phiên bản ứng dụng di động cần cập nhật để tương thích với máy chủ hiện tại.",
      );
    }

    const rawText = await res.text();
    let parsed: Record<string, unknown> | null = null;
    if (rawText) {
      try {
        parsed = JSON.parse(rawText) as Record<string, unknown>;
      } catch {
        parsed = null;
      }
    }

    if (!res.ok) {
      const errCode =
        typeof parsed?.error_code === "string" ? parsed.error_code : `HTTP_${res.status}`;
      const errMsg =
        typeof parsed?.message === "string"
          ? parsed.message
          : "Không thể hoàn tất yêu cầu với máy chủ.";
      if (res.status === 401 && requiresAuth) {
        this.cfg.onSessionInvalidated?.(errMsg);
      }
      throw new MobileApiError(res.status, errCode, errMsg);
    }

    return (parsed ?? {}) as T;
  }

  getCompatibility(): Promise<MobileCompatibilityResponse> {
    return this.request<MobileCompatibilityResponse>("/api/v1/mobile/compatibility", {
      requiresAuth: false,
    });
  }

  login(username: string, password: string): Promise<LoginOrChallengeResponse> {
    return this.request<LoginOrChallengeResponse>("/api/v1/auth/login", {
      method: "POST",
      requiresAuth: false,
      body: { username: username.trim(), password },
    });
  }

  verifyMfaLogin(challengeToken: string, code: string): Promise<LoginResponse> {
    return this.request<LoginResponse>("/api/v1/identity/mfa/verify-login", {
      method: "POST",
      requiresAuth: false,
      body: { challenge_token: challengeToken, code: code.trim() },
    });
  }

  changePassword(currentPassword: string, newPassword: string): Promise<LoginResponse> {
    return this.request<LoginResponse>("/api/v1/auth/change-password", {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    });
  }

  logout(): Promise<{ message: string }> {
    return this.request<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
  }

  getBootstrap(): Promise<MobileBootstrapResponse> {
    return this.request<MobileBootstrapResponse>("/api/v1/mobile/bootstrap");
  }

  getReadSyncBundle(params?: {
    clientSnapshotToken?: string;
    locationId?: string;
  }): Promise<MobileReadSyncBundleResponse> {
    const q = new URLSearchParams();
    if (params?.clientSnapshotToken) q.set("client_snapshot_token", params.clientSnapshotToken);
    if (params?.locationId) q.set("location_id", params.locationId);
    const suffix = q.toString() ? `?${q.toString()}` : "";
    return this.request<MobileReadSyncBundleResponse>(`/api/v1/mobile/sync/read-bundle${suffix}`, {
      timeoutMs: 30000,
    });
  }

  getReportPreview(reportType: string, page = 1, pageSize = 15): Promise<ReportPreviewResponse> {
    const q = new URLSearchParams({
      report_type: reportType,
      page: String(page),
      page_size: String(pageSize),
    });
    return this.request<ReportPreviewResponse>(`/api/v1/reports/preview?${q.toString()}`);
  }

  getAlertsWorkspace(severity?: string): Promise<AlertsWorkspaceResponse> {
    const q = new URLSearchParams();
    if (severity && severity !== "ALL") q.set("severity", severity);
    const suffix = q.toString() ? `?${q.toString()}` : "";
    return this.request<AlertsWorkspaceResponse>(`/api/v1/alerts/workspace${suffix}`);
  }

  markAlertRead(alertId: string, isRead = true): Promise<unknown> {
    return this.request(`/api/v1/alerts/events/${encodeURIComponent(alertId)}/read`, {
      method: "POST",
      body: { is_read: isRead },
    });
  }

  triageAlert(
    alertId: string,
    action: "ACKNOWLEDGE" | "RESOLVE",
    note: string,
  ): Promise<unknown> {
    return this.request(`/api/v1/alerts/events/${encodeURIComponent(alertId)}/triage`, {
      method: "POST",
      body: { action, note },
    });
  }

  getDecisionWorkspace(): Promise<DecisionWorkspaceResponse> {
    return this.request<DecisionWorkspaceResponse>("/api/v1/decisions/workspace");
  }

  approveDecisionProposal(
    proposalId: string,
    expectedVersion: number,
    idempotencyKey: string,
    note: string,
  ): Promise<unknown> {
    return this.request(`/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/approve`, {
      method: "POST",
      body: {
        expected_version: expectedVersion,
        idempotency_key: idempotencyKey,
        decision_reason: note,
      },
    });
  }

  rejectDecisionProposal(
    proposalId: string,
    expectedVersion: number,
    idempotencyKeyOrReason: string,
    reason?: string,
  ): Promise<unknown> {
    const decisionReason = reason !== undefined ? reason : idempotencyKeyOrReason;
    return this.request(`/api/v1/decisions/proposals/${encodeURIComponent(proposalId)}/reject`, {
      method: "POST",
      body: {
        expected_version: expectedVersion,
        decision_reason: decisionReason,
      },
    });
  }

  getAiStatus(): Promise<AiProviderStatus> {
    return this.request<AiProviderStatus>("/api/v1/ai/status");
  }

  listAssistantConversations(): Promise<{ items: AssistantConversationSummaryItem[] }> {
    return this.request<{ items: AssistantConversationSummaryItem[] }>(
      "/api/v1/ai/conversations",
    );
  }

  createAssistantConversation(title?: string): Promise<AssistantConversationSummaryItem> {
    return this.request<AssistantConversationSummaryItem>("/api/v1/ai/conversations", {
      method: "POST",
      body: title ? { title } : {},
    });
  }

  getAssistantConversationDetail(
    conversationId: string,
  ): Promise<AssistantConversationDetailResponse> {
    return this.request<AssistantConversationDetailResponse>(
      `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`,
    );
  }

  sendAssistantTurn(
    conversationId: string,
    question: string,
  ): Promise<{ assistant_message: { content_text: string; verification_status?: string } }> {
    return this.request(
      `/api/v1/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
      {
        method: "POST",
        body: { question },
        timeoutMs: 30000,
      },
    );
  }

  getMobileDevices(): Promise<MobileDevicesWorkspaceResponse> {
    return this.request<MobileDevicesWorkspaceResponse>("/api/v1/mobile/devices");
  }

  registerMobileDevice(payload: {
    device_install_id: string;
    platform: MobilePlatform;
    device_name: string;
    os_version: string;
    app_version: string;
    biometric_unlock_enabled: boolean;
    biometric_type: MobileBiometricType;
  }): Promise<MobileDeviceItem> {
    return this.request<MobileDeviceItem>("/api/v1/mobile/devices/register", {
      method: "POST",
      body: { ...payload, contract_version: EXPECTED_CONTRACT_VERSION },
    });
  }

  revokeMobileDevice(deviceId: string, reason: string): Promise<MobileDeviceItem> {
    return this.request<MobileDeviceItem>(
      `/api/v1/mobile/devices/${encodeURIComponent(deviceId)}/revoke`,
      {
        method: "POST",
        body: { reason },
      },
    );
  }

  updatePushSubscription(
    deviceId: string,
    payload: {
      provider: MobilePushProvider;
      permission_status: MobilePushPermissionStatus;
      push_token?: string;
      min_severity: "CRITICAL" | "WARNING" | "INFO";
      is_enabled: boolean;
    },
  ): Promise<MobileDeviceItem> {
    return this.request<MobileDeviceItem>(
      `/api/v1/mobile/devices/${encodeURIComponent(deviceId)}/push-subscription`,
      {
        method: "PUT",
        body: payload,
      },
    );
  }

  testPushDispatch(payload: {
    device_id?: string;
    title_vi: string;
    deep_link_url: string;
  }): Promise<TestMobilePushDispatchResponse> {
    return this.request<TestMobilePushDispatchResponse>("/api/v1/mobile/push/test-dispatch", {
      method: "POST",
      body: payload,
    });
  }

  listCommerceOrders(statusFilter?: string): Promise<{ items: MobileCommerceOrderItem[]; total: number }> {
    const q = new URLSearchParams({ page: "1", page_size: "30" });
    if (statusFilter && statusFilter !== "ALL") q.set("order_status", statusFilter);
    return this.request(`/api/v1/commerce/admin/orders?${q.toString()}`);
  }

  transitionCommerceOrder(orderId: string, action: string): Promise<unknown> {
    return this.request(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/fulfillment`, {
      method: "POST",
      body: { action },
    });
  }

  verifyPickupCode(orderId: string, pickupCode: string): Promise<{ verified: boolean }> {
    return this.request(`/api/v1/commerce/admin/orders/${encodeURIComponent(orderId)}/verify-pickup`, {
      method: "POST",
      body: { pickup_code: pickupCode.trim() },
    });
  }

  listCskhTickets(): Promise<MobileCskhTicketSummary[]> {
    return this.request<MobileCskhTicketSummary[]>("/api/v1/cskh/staff/tickets");
  }

  getCskhTicketDetail(conversationId: string): Promise<MobileCskhTicketDetail> {
    return this.request<MobileCskhTicketDetail>(
      `/api/v1/cskh/staff/tickets/${encodeURIComponent(conversationId)}`,
    );
  }

  sendCskhMessage(
    conversationId: string,
    bodyText: string,
    visibility: "PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE",
  ): Promise<unknown> {
    return this.request(`/api/v1/cskh/staff/tickets/${encodeURIComponent(conversationId)}/messages`, {
      method: "POST",
      body: { body_text: bodyText.trim(), visibility },
    });
  }
}
