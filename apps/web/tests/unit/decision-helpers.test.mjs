import assert from "node:assert/strict";
import test from "node:test";
import {
  classifyDecisionGovernanceError,
  formatTaskStatusVi,
  getAuditEventLabel,
  getEvaluationStatusMeta,
  getExecutionModeMeta,
  getExecutionStatusLabel,
  getOutcomeVerdictMeta,
  getPriorityTierMeta,
  getProposalStatusMeta,
  getProposalTypeLabel,
  getRiskLevelMeta,
  sanitizeDecisionTextVi,
} from "../../src/components/decisions/decision-helpers.ts";

test("decision statuses, outcomes and refusals read as plain Vietnamese", () => {
  assert.equal(getProposalStatusMeta("PENDING_APPROVAL").variant, "warning");
  assert.equal(getProposalStatusMeta("APPROVED").variant, "success");
  assert.equal(getProposalStatusMeta("REJECTED").variant, "danger");

  assert.equal(getPriorityTierMeta("P1_CRITICAL").variant, "danger");
  assert.equal(getRiskLevelMeta("LOW").variant, "success");
  assert.equal(getExecutionModeMeta("DRAFT_ONLY_UNSUPPORTED_DOMAIN").variant, "neutral");
  assert.equal(getExecutionStatusLabel("EXECUTED_AS_PLANNED"), "Thực hiện đúng kế hoạch");
  assert.equal(getEvaluationStatusMeta("OBSERVATIONAL_READY").variant, "teal");
  assert.equal(getOutcomeVerdictMeta("POSITIVE_OBSERVED").variant, "success");
  assert.equal(getAuditEventLabel("APPROVED"), "Phê duyệt quyết định");
  assert.match(getProposalTypeLabel("PRICE_ADJUSTMENT"), /Điều chỉnh giá/);

  const staleErr = classifyDecisionGovernanceError({ errorCode: "DECISION_EVIDENCE_STALE" });
  assert.match(staleErr, /đồng bộ phiên bản mới/i);
  const capErr = classifyDecisionGovernanceError({
    errorCode: "DECISION_ACTION_CAPABILITY_NOT_READY",
  });
  assert.match(capErr, /chỉ lưu tham khảo/i);
});

test("internal codes never reach the text of a decision", () => {
  const sanitized = sanitizeDecisionTextVi(
    "Đang dùng cửa sổ so sánh 7 ngày với decision-rank-v1.0 và CAUSAL-64 (OBSERVATIONAL_BEFORE_AFTER_ONLY) snap_20261219_abc PENDING_APPROVAL",
  );
  assert.doesNotMatch(
    sanitized,
    /cửa sổ so sánh|decision-rank-v|CAUSAL-64|OBSERVATIONAL_BEFORE_AFTER_ONLY|snap_|PENDING_APPROVAL/i,
  );
  assert.match(sanitized, /khoảng thời gian/i);

  assert.equal(formatTaskStatusVi("IN_PROGRESS"), "Đang thực hiện");
});
