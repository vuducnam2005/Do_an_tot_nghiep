import test from "node:test";
import assert from "node:assert/strict";
import {
  EXPECTED_CONTRACT_VERSION,
  isAppVersionCompatible,
  normalizeBaseUrl,
  SharedMobileApiClient,
} from "../src/api/client.ts";
import {
  buildMobileDeepLink,
  parseMobileDeepLink,
  userCanAccessTab,
} from "../src/navigation/deepLinks.ts";

test("app version compatibility and base URL sanitization behave strictly", () => {
  assert.equal(isAppVersionCompatible("1.0.0", "1.0.0"), true);
  assert.equal(isAppVersionCompatible("1.2.0", "1.0.0"), true);
  assert.equal(isAppVersionCompatible("0.9.5", "1.0.0"), false);
  assert.equal(normalizeBaseUrl("http://127.0.0.1:8000///"), "http://127.0.0.1:8000");
  assert.throws(() => normalizeBaseUrl("javascript:alert(1)"), /không hợp lệ/i);
});

test("deep link parser enforces scheme allowlist, path safety, and RBAC permissions", () => {
  const viewerPerms = ["dashboard:view", "analytics:view", "alerts:view", "decisions:view"];
  const adminPerms = [...viewerPerms, "assistant:use", "forecasting:view"];

  const okAlert = parseMobileDeepLink("retaildecision://alerts/alrt_12345", viewerPerms);
  assert.equal(okAlert.valid, true);
  assert.equal(okAlert.tab, "alerts");
  assert.equal(okAlert.targetId, "alrt_12345");

  // Viewer cannot deep-link into assistant without assistant:use
  const blockedAssistant = parseMobileDeepLink("retaildecision://assistant", viewerPerms);
  assert.equal(blockedAssistant.valid, false);
  assert.equal(userCanAccessTab(viewerPerms, "assistant"), false);
  assert.equal(userCanAccessTab(adminPerms, "assistant"), true);

  // External URLs and traversal are rejected
  assert.equal(parseMobileDeepLink("https://evil.example/steal").valid, false);
  assert.equal(parseMobileDeepLink("retaildecision://alerts/../../etc").valid, false);
  assert.equal(buildMobileDeepLink("decisions", "dprop_abc123"), "retaildecision://decisions/dprop_abc123");
});

test("SharedMobileApiClient checks X-Contract-Version and triggers session revocation callback on 401", async () => {
  let invalidatedReason = "";
  const client = new SharedMobileApiClient({
    baseUrl: "http://127.0.0.1:8000",
    getToken: () => "opaque_test_token_1234567890123456",
    getDeviceInstallId: () => "mdev_inst_00112233",
    onSessionInvalidated: (reason) => {
      invalidatedReason = reason;
    },
    fetchImpl: async (url, init) => {
      const headers = new Headers(init?.headers);
      assert.equal(headers.get("Authorization"), "Bearer opaque_test_token_1234567890123456");
      assert.equal(headers.get("X-Mobile-Device-ID"), "mdev_inst_00112233");
      if (String(url).includes("bootstrap")) {
        return new Response(
          JSON.stringify({
            error_code: "AUTHENTICATION_REQUIRED",
            message: "Phiên đã bị thu hồi từ máy chủ.",
          }),
          {
            status: 401,
            headers: { "Content-Type": "application/json", "X-Contract-Version": EXPECTED_CONTRACT_VERSION },
          },
        );
      }
      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { "Content-Type": "application/json", "X-Contract-Version": "v99" },
      });
    },
  });

  await assert.rejects(() => client.getBootstrap(), (err) => err.status === 401);
  assert.match(invalidatedReason, /thu hồi/i);

  await assert.rejects(() => client.getMobileDevices(), (err) => err.errorCode === "CONTRACT_VERSION_MISMATCH");
});

test("SharedMobileApiClient aligns alerts, decisions, assistant, MFA challenge, and report preview contracts with FastAPI", async () => {
  const calls = [];
  const client = new SharedMobileApiClient({
    baseUrl: "http://127.0.0.1:8000",
    getToken: () => "opaque_test_token_1234567890123456",
    getDeviceInstallId: () => "mdev_inst_00112233",
    fetchImpl: async (url, init) => {
      const parsedBody = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url: String(url), method: init?.method ?? "GET", body: parsedBody });

      if (String(url).endsWith("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            mfa_required: true,
            challenge_token: "mfa_chal_01",
            challenge_expires_at: "2026-11-29T01:00:00Z",
            factors: ["TOTP"],
            username: "admin",
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json", "X-Contract-Version": EXPECTED_CONTRACT_VERSION },
          },
        );
      }

      if (String(url).includes("/api/v1/reports/preview")) {
        return new Response(
          JSON.stringify({
            report_type: "daily_revenue",
            report_title: "Doanh thu theo ngày",
            snapshot_token: "snap_0011223344",
            pagination: { page: 1, page_size: 12, total: 91, total_pages: 8 },
            summary: { total_rows: 91 },
            columns: [{ key: "date", label: "Ngày" }],
            rows: [{ date: "2026-11-24" }],
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json", "X-Contract-Version": EXPECTED_CONTRACT_VERSION },
          },
        );
      }

      if (String(url).endsWith("/messages")) {
        return new Response(
          JSON.stringify({
            assistant_message: {
              content_text: "Tổng doanh thu kỳ hiện tại đạt mức ổn định.",
              verification_status: "NUMERICALLY_VERIFIED",
            },
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json", "X-Contract-Version": EXPECTED_CONTRACT_VERSION },
          },
        );
      }

      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json", "X-Contract-Version": EXPECTED_CONTRACT_VERSION },
      });
    },
  });

  await client.markAlertRead("alrt_01", true);
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8000/api/v1/alerts/events/alrt_01/read");
  assert.deepEqual(calls.at(-1).body, { is_read: true });

  await client.triageAlert("alrt_01", "ACKNOWLEDGE", "Đã kiểm tra cảnh báo.");
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8000/api/v1/alerts/events/alrt_01/triage");
  assert.deepEqual(calls.at(-1).body, { action: "ACKNOWLEDGE", note: "Đã kiểm tra cảnh báo." });

  await client.approveDecisionProposal("dprop_01", 2, "idem_approve_01", "Đồng ý triển khai.");
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8000/api/v1/decisions/proposals/dprop_01/approve");
  assert.deepEqual(calls.at(-1).body, {
    expected_version: 2,
    idempotency_key: "idem_approve_01",
    decision_reason: "Đồng ý triển khai.",
  });

  await client.rejectDecisionProposal("dprop_01", 2, "idem_reject_01", "Chưa đủ tồn kho an toàn.");
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8000/api/v1/decisions/proposals/dprop_01/reject");
  assert.deepEqual(calls.at(-1).body, {
    expected_version: 2,
    decision_reason: "Chưa đủ tồn kho an toàn.",
  });
  assert.equal("idempotency_key" in calls.at(-1).body, false);

  const turnRes = await client.sendAssistantTurn("conv_01", "Doanh thu tuần này thế nào?");
  assert.equal(calls.at(-1).url, "http://127.0.0.1:8000/api/v1/ai/conversations/conv_01/messages");
  assert.deepEqual(calls.at(-1).body, { question: "Doanh thu tuần này thế nào?" });
  assert.equal(turnRes.assistant_message.content_text, "Tổng doanh thu kỳ hiện tại đạt mức ổn định.");

  const loginRes = await client.login("admin", "MatKhauAnToan123!");
  assert.equal("mfa_required" in loginRes && loginRes.mfa_required, true);
  assert.equal(loginRes.message, undefined);

  const previewRes = await client.getReportPreview("daily_revenue", 1, 12);
  assert.equal(previewRes.pagination.total, 91);
});
