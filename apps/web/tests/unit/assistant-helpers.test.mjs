import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  buildAssistantDeepLinkHref,
  classifyAiError,
  formatHonestCostUsd,
  formatHonestTokenCount,
  formatLocationDisplayName,
  formatScopeDisplayText,
  formatServiceProfileLabel,
  getAgentActionStatusBadgeInfo,
  getAgentRunStatusBadgeInfo,
  getAiStatusPresentation,
  getAssistantSubmitGuard,
  getClassificationBadgeInfo,
  getEvalReviewStatusBadgeInfo,
  getEvalVerdictBadgeInfo,
  getKnowledgeTrustBadgeInfo,
  getLiveObservationBadgeInfo,
  getToolStatusBadgeInfo,
  getVerificationBadgePresentation,
  normalizeQuestionDraft,
  parseAssistantSearchParams,
  SUGGESTED_ASSISTANT_QUESTIONS,
  validateAssistantForm,
} from "../../src/components/assistant/assistant-helpers.ts";

const BANNED_UI_COPY_RE =
  /Grounded\s*AI|Backend|FastAPI|Python|DuckDB|Parquet|\bGold\b|\bBronze\b|\bSilver\b|Analytics\s*API|\bSDK\b|\bGateway\b|\bJSON\b|\bschema\b|\bendpoint\b|API\s*key|khóa\s*API|công\s*tắc|GET\s*\/api|POST\s*\/api|\/api\/v1|GEMINI_API_KEY|GEMINI_MODEL|GEMINI_GENERATION_ENABLED|google-genai|Google\s*Gemini|\bGemini\b|\bAPI\b|\bdemo\b|giả lập|dữ liệu mẫu|\bsynthetic\b|\bmock\b|UNVERIFIED_LLM_OUTPUT|READY_WITH_API_KEY|AI_CONTEXT_EMPTY|AI_PROVIDER_ERROR|SOURCE_MISMATCH|20\s*\+\s*67/i;

test("getAiStatusPresentation reflects all readiness states with clean business copy", () => {
  const notConfigured = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: false,
      sdk_installed: false,
      model_configured: false,
      generation_enabled: false,
      can_generate: false,
      status: "NOT_CONFIGURED",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "Missing key",
    },
    false,
  );
  assert.equal(notConfigured.canSubmit, false);
  assert.equal(notConfigured.badgeLabel, "Tạm thời chưa sẵn sàng");
  assert.equal(notConfigured.badgeVariant, "warning");

  const sdkMissing = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: true,
      sdk_installed: false,
      model_configured: true,
      generation_enabled: true,
      can_generate: false,
      status: "SDK_MISSING",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "SDK missing",
    },
    false,
  );
  assert.equal(sdkMissing.canSubmit, false);
  assert.equal(sdkMissing.badgeLabel, "Tạm thời chưa sẵn sàng");
  assert.equal(sdkMissing.badgeVariant, "warning");

  const disabled = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: true,
      sdk_installed: true,
      model_configured: true,
      generation_enabled: false,
      can_generate: false,
      status: "DISABLED",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "Disabled",
    },
    false,
  );
  assert.equal(disabled.canSubmit, false);
  assert.equal(disabled.badgeLabel, "Tạm thời chưa sẵn sàng");
  assert.equal(disabled.badgeVariant, "warning");

  const ready = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: true,
      sdk_installed: true,
      model_configured: true,
      generation_enabled: true,
      can_generate: true,
      status: "READY_WITH_API_KEY",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "Ready",
    },
    false,
  );
  assert.equal(ready.canSubmit, true);
  assert.equal(ready.badgeLabel, "Sẵn sàng");
  assert.equal(ready.badgeVariant, "success");

  const loading = getAiStatusPresentation(null, false);
  assert.equal(loading.canSubmit, false);
  assert.equal(loading.badgeLabel, "Đang xử lý");

  const errored = getAiStatusPresentation(null, true);
  assert.equal(errored.canSubmit, false);
  assert.equal(errored.badgeLabel, "Tạm thời chưa sẵn sàng");
  assert.equal(errored.badgeVariant, "danger");
});

test("validateAssistantForm normalizes control chars and rejects invalid length or inverted dates", () => {
  assert.equal(normalizeQuestionDraft("  ab\x00  "), "ab");
  assert.ok(validateAssistantForm("   \x00\x07  ", "", "") !== null);
  assert.ok(validateAssistantForm("ab", "", "") !== null);
  assert.ok(validateAssistantForm("a".repeat(501), "", "") !== null);
  assert.ok(
    validateAssistantForm("Doanh thu thế nào?", "2026-11-10", "2026-11-01") !== null,
  );
  assert.equal(
    validateAssistantForm("Doanh thu thế nào?", "2026-11-01", "2026-11-10"),
    null,
  );
});

test("classifyAiError maps Backend error codes to clean user-facing Vietnamese without raw codes", () => {
  const cases = [
    ["AI_CONTEXT_EMPTY", 422, "empty"],
    ["VALIDATION_ERROR", 422, "validation"],
    ["AI_RATE_LIMITED", 429, "rate_limit"],
    ["AI_BUSY", 429, "rate_limit"],
    ["AI_PROVIDER_TIMEOUT", 504, "timeout"],
    ["GATEWAY_TIMEOUT", 504, "timeout"],
    ["AI_PROVIDER_ERROR", 502, "provider_error"],
    ["AI_GENERATION_DISABLED", 503, "unavailable"],
    ["BACKEND_UNREACHABLE", null, "network"],
  ];

  for (const [code, status, expectedKind] of cases) {
    const res = classifyAiError(code, status);
    assert.equal(res.kind, expectedKind);
    assert.doesNotMatch(res.title, BANNED_UI_COPY_RE);
    assert.doesNotMatch(res.guidance, BANNED_UI_COPY_RE);
  }
});

test("getClassificationBadgeInfo uses neutral UI labels without demo text and keeps 3 modes distinct", () => {
  const ext = getClassificationBadgeInfo("EXTERNAL_RESEARCH_DATA");
  const demo = getClassificationBadgeInfo("DEMO_SYNTHETIC_DATA");
  const real = getClassificationBadgeInfo("REAL_DATA");

  assert.equal(ext.label, "Nguồn dữ liệu nghiên cứu");
  assert.equal(ext.variant, "neutral");
  assert.equal(demo.label, "Nguồn dữ liệu phân tích");
  assert.equal(demo.variant, "teal");
  assert.equal(real.label, "Nguồn dữ liệu vận hành");
  assert.equal(real.variant, "default");

  for (const info of [ext, demo, real]) {
    assert.doesNotMatch(info.label, BANNED_UI_COPY_RE);
  }
});

test("getAssistantSubmitGuard blocks submission on unavailable AI, analytics loading/error, and empty scope", () => {
  const ready = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: true,
      sdk_installed: true,
      model_configured: true,
      generation_enabled: true,
      can_generate: true,
      status: "READY_WITH_API_KEY",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "Ready",
    },
    false,
  );
  const disabled = getAiStatusPresentation(
    {
      provider: "google_gemini",
      configured: true,
      sdk_installed: true,
      model_configured: true,
      generation_enabled: false,
      can_generate: false,
      status: "DISABLED",
      capabilities_enabled_in_phase: "GROUNDED_ANALYTICS_INSIGHTS",
      message: "Disabled",
    },
    false,
  );

  const guardDisabled = getAssistantSubmitGuard({
    statusPresentation: disabled,
    analyticsLoading: false,
    analyticsError: "",
    analyticsTotalRecords: 10,
  });
  assert.equal(guardDisabled.canSubmit, false);
  assert.doesNotMatch(guardDisabled.reason, BANNED_UI_COPY_RE);

  const guardError = getAssistantSubmitGuard({
    statusPresentation: ready,
    analyticsLoading: false,
    analyticsError: "Không thể tải dữ liệu",
    analyticsTotalRecords: null,
  });
  assert.equal(guardError.canSubmit, false);
  assert.doesNotMatch(guardError.reason, BANNED_UI_COPY_RE);

  const guardLoading = getAssistantSubmitGuard({
    statusPresentation: ready,
    analyticsLoading: true,
    analyticsError: "",
    analyticsTotalRecords: null,
  });
  assert.equal(guardLoading.canSubmit, false);
  assert.doesNotMatch(guardLoading.reason, BANNED_UI_COPY_RE);

  const emptyGuard = getAssistantSubmitGuard({
    statusPresentation: ready,
    analyticsLoading: false,
    analyticsError: "",
    analyticsTotalRecords: 0,
  });
  assert.equal(emptyGuard.canSubmit, false);
  assert.match(emptyGuard.reason, /chưa có giao dịch hợp lệ/i);
  assert.doesNotMatch(emptyGuard.reason, BANNED_UI_COPY_RE);

  assert.equal(
    getAssistantSubmitGuard({
      statusPresentation: ready,
      analyticsLoading: false,
      analyticsError: "",
      analyticsTotalRecords: 38,
    }).canSubmit,
    true,
  );
});

test("assistant user-facing copy and initial state contain zero banned technical annotations", () => {
  assert.ok(SUGGESTED_ASSISTANT_QUESTIONS.length >= 3);
  for (const q of SUGGESTED_ASSISTANT_QUESTIONS) {
    assert.doesNotMatch(q, BANNED_UI_COPY_RE);
  }

  const viewPath = path.resolve(
    import.meta.dirname,
    "../../src/components/assistant/assistant-view.tsx",
  );
  const viewSource = fs.readFileSync(viewPath, "utf8");
  assert.match(viewSource, /useState<string>\(""\)/);
  assert.doesNotMatch(viewSource, /20\s*\+\s*67/);
  assert.doesNotMatch(viewSource, /Minh bạch dữ liệu gửi đi/);
  assert.doesNotMatch(viewSource, /Trạng thái dịch vụ Google Gemini/);
  assert.doesNotMatch(viewSource, /Khóa &amp; Model Backend|Khóa & Model Backend/);
  assert.doesNotMatch(viewSource, /Kết nối SDK \/ Gateway/);
  assert.doesNotMatch(viewSource, /Công tắc sinh diễn giải/);
  assert.doesNotMatch(viewSource, /Dữ liệu đầu vào từ Analytics API/);
});


test("ASSISTANT-35 deep-link parser, builder, verification badges, and tool status badges stay clean and deterministic", () => {
  const href = buildAssistantDeepLinkHref({
    from: "dashboard",
    widget: "D19",
    startDate: "2025-12-01",
    endDate: "2025-12-31",
    category: "Đồ uống",
    locationId: "loc_0123456789abcdef",
    grain: "month",
    compareMode: "previous_period",
    prompt: "So sánh doanh thu tháng này?",
    chart: true,
    report: true,
  });

  const url = new URL(`http://127.0.0.1:3000${href}`);
  const parsed = parseAssistantSearchParams((k) => url.searchParams.get(k));
  assert.equal(parsed.originSurface, "dashboard");
  assert.equal(parsed.originWidgetId, "D19");
  assert.equal(parsed.scope.start_date, "2025-12-01");
  assert.equal(parsed.scope.end_date, "2025-12-31");
  assert.equal(parsed.scope.category, "Đồ uống");
  assert.equal(parsed.scope.location_id, "loc_0123456789abcdef");
  assert.equal(parsed.scope.grain, "month");
  assert.equal(parsed.scope.compare_mode, "previous_period");
  assert.equal(parsed.prefillPrompt, "So sánh doanh thu tháng này?");
  assert.equal(parsed.requestedChartDraft, true);
  assert.equal(parsed.requestedReportDraft, true);

  for (const status of [
    "VERIFIED_GROUNDED",
    "PARTIAL_UNVERIFIED",
    "NUMERIC_MISMATCH_BLOCKED",
    "ABSTAINED_INSUFFICIENT_EVIDENCE",
  ]) {
    const info = getVerificationBadgePresentation(status);
    assert.doesNotMatch(info.label, BANNED_UI_COPY_RE);
  }

  for (const tStatus of [
    "SUCCEEDED",
    "EMPTY_DATA",
    "ACCESS_DENIED",
    "BUDGET_EXCEEDED",
    "TOOL_NOT_ALLOWLISTED",
    "VALIDATION_FAILED",
    "SOURCE_MISMATCH",
  ]) {
    const tb = getToolStatusBadgeInfo(tStatus);
    assert.doesNotMatch(tb.label, BANNED_UI_COPY_RE);
  }
});

test("LLMOPS-60 view query params, quota errors, honest usage/cost formatters, and eval badges contain zero banned jargon", () => {
  const opsHref = buildAssistantDeepLinkHref({
    view: "operations",
    from: "dashboard",
    widget: "D19",
  });
  const opsUrl = new URL(`http://127.0.0.1:3000${opsHref}`);
  const parsedOps = parseAssistantSearchParams((k) => opsUrl.searchParams.get(k));
  assert.equal(parsedOps.view, "operations");
  assert.equal(parsedOps.originSurface, "dashboard");

  const evalUrl = new URL("http://127.0.0.1:3000/assistant?view=evaluation");
  assert.equal(
    parseAssistantSearchParams((k) => evalUrl.searchParams.get(k)).view,
    "evaluation",
  );
  const badViewUrl = new URL("http://127.0.0.1:3000/assistant?view=hacked");
  assert.equal(
    parseAssistantSearchParams((k) => badViewUrl.searchParams.get(k)).view,
    "chat",
  );

  const quotaErr = classifyAiError("AI_QUOTA_EXCEEDED", 429);
  assert.equal(quotaErr.kind, "rate_limit");
  assert.match(quotaErr.title, /hạn mức/i);
  assert.doesNotMatch(quotaErr.title, BANNED_UI_COPY_RE);
  assert.doesNotMatch(quotaErr.guidance, BANNED_UI_COPY_RE);

  // Honest token & cost formatters never guess when UNKNOWN
  assert.equal(
    formatHonestTokenCount(null, "UNKNOWN"),
    "Chưa được dịch vụ cung cấp",
  );
  assert.equal(
    formatHonestTokenCount(420, "UNKNOWN"),
    "Chưa được dịch vụ cung cấp",
  );
  assert.match(formatHonestTokenCount(1450, "REPORTED"), /1\.450 đơn vị/);
  assert.match(formatHonestTokenCount(null, "NOT_APPLICABLE"), /bộ nhớ đệm/);

  assert.equal(formatHonestCostUsd(null, "UNKNOWN_MISSING_USAGE"), "Chưa xác định");
  assert.equal(formatHonestCostUsd(0.05, "UNKNOWN_NO_PRICING_RATE"), "Chưa xác định");
  assert.equal(formatHonestCostUsd(0, "ZERO_NO_PROVIDER_CALL"), "$0,0000");
  assert.match(formatHonestCostUsd(0.00125, "CALCULATED"), /^\$0,00125/);

  for (const obs of [
    "RECENTLY_OBSERVED_OK",
    "RECENT_PROVIDER_ERROR",
    "UNOBSERVED_CONFIG_ONLY",
    "UNAVAILABLE",
  ]) {
    const b = getLiveObservationBadgeInfo(obs);
    assert.doesNotMatch(b.label, BANNED_UI_COPY_RE);
  }

  for (const rawProfile of [
    "google_gemini",
    "gemini/gemini-3.5-flash-lite",
    "offline-deterministic-verifier",
    "*",
  ]) {
    const label = formatServiceProfileLabel(rawProfile);
    assert.doesNotMatch(label, BANNED_UI_COPY_RE);
    assert.doesNotMatch(label, /\bmodel\b/i);
  }

  for (const revStatus of [
    "PENDING_HUMAN_REVIEW",
    "PARTIALLY_REVIEWED",
    "REVIEW_COMPLETED",
  ]) {
    assert.doesNotMatch(
      getEvalReviewStatusBadgeInfo(revStatus).label,
      BANNED_UI_COPY_RE,
    );
  }
  for (const verdict of ["PENDING", "APPROVED", "FLAGGED_ISSUE"]) {
    assert.doesNotMatch(
      getEvalVerdictBadgeInfo(verdict).label,
      BANNED_UI_COPY_RE,
    );
  }

  const knowUrl = new URL("http://127.0.0.1:3000/assistant?view=knowledge");
  assert.equal(
    parseAssistantSearchParams((k) => knowUrl.searchParams.get(k)).view,
    "knowledge",
  );
  const wfUrl = new URL("http://127.0.0.1:3000/assistant?view=workflows&run_id=arun_0123456789abcdef0123");
  const parsedWf = parseAssistantSearchParams((k) => wfUrl.searchParams.get(k));
  assert.equal(parsedWf.view, "workflows");
  assert.equal(parsedWf.runId, "arun_0123456789abcdef0123");

  const builtWfHref = buildAssistantDeepLinkHref({
    view: "workflows",
    runId: "arun_0123456789abcdef0123",
    from: "dashboard",
    widget: "D19",
  });
  assert.match(builtWfHref, /view=workflows/);
  assert.match(builtWfHref, /run_id=arun_0123456789abcdef0123/);

  for (const rStatus of [
    "RUNNING",
    "AWAITING_APPROVAL",
    "COMPLETED",
    "CANCELLED",
    "TIMED_OUT",
    "BUDGET_EXCEEDED",
    "FAILED",
    "ABSTAINED",
  ]) {
    const info = getAgentRunStatusBadgeInfo(rStatus);
    assert.doesNotMatch(info.label, BANNED_UI_COPY_RE);
  }
  for (const aStatus of [
    "PENDING_APPROVAL",
    "APPROVED_EXECUTED",
    "REJECTED",
    "EXPIRED_OR_CANCELLED",
    "BLOCKED_UNSUPPORTED",
  ]) {
    const info = getAgentActionStatusBadgeInfo(aStatus);
    assert.doesNotMatch(info.label, BANNED_UI_COPY_RE);
  }
  for (const tier of [
    "GOVERNED_SYSTEM_SOURCE",
    "INTERNAL_OPERATIONAL_DOC",
    "UNVERIFIED_USER_UPLOAD",
  ]) {
    const info = getKnowledgeTrustBadgeInfo(tier);
    assert.doesNotMatch(info.label, BANNED_UI_COPY_RE);
  }

  assert.equal(
    formatLocationDisplayName("Cửa hàng An Bình", "CỬA_HÀNG_AN_BÌNH"),
    "Cửa hàng An Bình",
  );
  assert.equal(
    formatLocationDisplayName("", "CỬA_HÀNG_AN_BÌNH"),
    "Cửa hàng An Bình",
  );
  assert.equal(
    formatScopeDisplayText(
      "24/11/2024 – 23/11/2026 · Cửa hàng An Bình (CỬA_HÀNG_AN_BÌNH) · CỬA_HÀNG_BÌNH_MINH",
    ),
    "24/11/2024 – 23/11/2026 · Cửa hàng An Bình · Cửa hàng Bình Minh",
  );
});
