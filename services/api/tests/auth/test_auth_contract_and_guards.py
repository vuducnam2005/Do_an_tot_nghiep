from __future__ import annotations

from contextlib import contextmanager
import logging
from typing import Iterator

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.core.errors import AuthRateLimitedError, InvalidCredentialsError
from app.db.session import normalize_postgres_dsn
from app.main import app
from app.modules.auth import cli as auth_cli
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.rate_limiter import LocalLoginRateLimiter, get_login_rate_limiter
from app.modules.auth.schemas import (
    AuthUserPublic,
    ChangePasswordRequest,
    LoginRequest,
    normalize_username,
)
from app.modules.auth.service import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)

BUSINESS_ROUTES: tuple[tuple[str, str, dict[str, object] | None], ...] = (
    ("GET", "/api/v1/dashboard/summary", None),
    ("GET", "/api/v1/dashboard/revenue-trend", None),
    ("GET", "/api/v1/analytics/overview", None),
    ("GET", "/api/v1/lakehouse/status", None),
    ("GET", "/api/v1/lakehouse/gold/daily-revenue", None),
    ("GET", "/api/v1/lakehouse/gold/products", None),
    ("GET", "/api/v1/lakehouse/quality/latest", None),
    ("GET", "/api/v1/ai/status", None),
    ("GET", "/api/v1/ai/tools", None),
    ("GET", "/api/v1/ai/retention-policy", None),
    ("PUT", "/api/v1/ai/retention-policy", {"retention_days": 90}),
    ("GET", "/api/v1/ai/conversations", None),
    ("POST", "/api/v1/ai/conversations", {"title": "Phiên thử nghiệm"}),
    ("GET", "/api/v1/ai/conversations/aconv_0123456789abcdef0123", None),
    ("DELETE", "/api/v1/ai/conversations/aconv_0123456789abcdef0123", None),
    ("POST", "/api/v1/ai/chat", {"question": "Doanh thu hôm nay thế nào?"}),
    ("POST", "/api/v1/ai/conversations/aconv_0123456789abcdef0123/messages", {"question": "Còn kỳ trước?"}),
    ("POST", "/api/v1/ai/insights", {"question": "Doanh thu hôm nay thế nào?"}),
    ("GET", "/api/v1/ai/operational-summary", None),
    ("POST", "/api/v1/ai/messages/amsg_0123456789abcdef0123/feedback", {"rating": "HELPFUL"}),
    ("GET", "/api/v1/ai/llmops/workspace", None),
    (
        "POST",
        "/api/v1/ai/llmops/prompts",
        {
            "prompt_key": "CONVERSATIONAL_BI",
            "title_vi": "Bản thử nghiệm",
            "template_body": "Nội dung chỉ dẫn đủ sáu mươi ký tự phục vụ kiểm tra phân quyền bảo mật hệ thống.",
            "change_note": "Kiểm tra phân quyền",
        },
    ),
    ("POST", "/api/v1/ai/llmops/prompts/aprv_0123456789abcdef01/activate", {"reason_note": "Duyệt"}),
    (
        "POST",
        "/api/v1/ai/llmops/pricing",
        {
            "provider_name": "google_gemini",
            "model_pattern": "gemini-3.5-flash",
            "input_price_per_1m_usd": "0.15",
            "output_price_per_1m_usd": "0.60",
            "effective_from": "2026-01-01T00:00:00Z",
        },
    ),
    (
        "PUT",
        "/api/v1/ai/llmops/policy",
        {"daily_requests_per_user": 50, "daily_provider_calls_namespace": 500, "cache_ttl_seconds": 900},
    ),
    ("POST", "/api/v1/ai/llmops/cache/purge", None),
    ("POST", "/api/v1/ai/llmops/feedback/afbk_0123456789abcdef01/review", {"review_status": "ACTIONED"}),
    ("POST", "/api/v1/ai/llmops/eval-runs", {"execution_mode": "DETERMINISTIC_OFFLINE"}),
    ("GET", "/api/v1/ai/llmops/eval-runs/aevr_0123456789abcdef01", None),
    ("POST", "/api/v1/ai/llmops/eval-cases/aevc_0123456789abcdef01/review", {"human_verdict": "APPROVED"}),
    ("GET", "/api/v1/ai/agents/workspace", None),
    ("POST", "/api/v1/ai/agents/runs", {"workflow_preset": "COMPREHENSIVE_DIAGNOSIS"}),
    ("GET", "/api/v1/ai/agents/runs/arun_0123456789abcdef0123", None),
    ("POST", "/api/v1/ai/agents/runs/arun_0123456789abcdef0123/cancel", {}),
    ("POST", "/api/v1/ai/agents/actions/aact_0123456789abcdef0123/approve", {}),
    ("POST", "/api/v1/ai/agents/actions/aact_0123456789abcdef0123/reject", {}),
    ("GET", "/api/v1/knowledge/workspace", None),
    ("GET", "/api/v1/knowledge/overview-references", None),
    ("POST", "/api/v1/knowledge/search", {"query": "công thức doanh thu"}),
    (
        "POST",
        "/api/v1/knowledge/documents",
        {
            "title_vi": "Tài liệu kiểm tra quyền",
            "content_text": "Nội dung tài liệu kiểm tra phân quyền đủ độ dài tối thiểu hai mươi ký tự.",
        },
    ),
    ("GET", "/api/v1/knowledge/documents/kdoc_0123456789abcdef01", None),
    (
        "POST",
        "/api/v1/knowledge/documents/kdoc_0123456789abcdef01/versions",
        {
            "content_text": "Nội dung phiên bản thứ hai đủ độ dài phục vụ kiểm tra bảo mật.",
            "change_note_vi": "Cập nhật v2",
        },
    ),
    (
        "PUT",
        "/api/v1/knowledge/documents/kdoc_0123456789abcdef01/governance",
        {"acl_mode": "ALL_USERS", "retention_days": 90},
    ),
    ("DELETE", "/api/v1/knowledge/documents/kdoc_0123456789abcdef01", None),
    ("POST", "/api/v1/knowledge/retention/purge-expired", None),
    ("POST", "/api/v1/knowledge/eval-runs", {"strategy": "HYBRID"}),
    ("GET", "/api/v1/knowledge/eval-runs/kevr_0123456789abcdef01", None),
    ("GET", "/api/v1/forecast/status", None),
    ("GET", "/api/v1/forecast/latest", None),
    ("GET", "/api/v1/forecast/models", None),
    ("GET", "/api/v1/forecast/evaluation", None),
    ("GET", "/api/v1/forecast/capabilities", None),
    ("GET", "/api/v1/forecast/scoped/latest", None),
    ("GET", "/api/v1/forecast/scoped/evaluation", None),
    ("POST", "/api/v1/forecast/scoped/train", {"horizons": [7]}),
    ("GET", "/api/v1/forecast/registry", None),
    ("GET", "/api/v1/forecast/registry/compare?candidate_run_id=suite_test_01", None),
    ("POST", "/api/v1/forecast/registry/runs/suite_test_01/promote", {"reason": "Duyệt"}),
    ("POST", "/api/v1/forecast/registry/runs/suite_test_01/reject", {"reason": "Từ chối"}),
    ("POST", "/api/v1/forecast/registry/rollback", {"reason": "Khôi phục"}),
    ("POST", "/api/v1/forecast/registry/retrain-schedules", {"name": "Lịch dự báo tuần"}),
    ("GET", "/api/v1/forecast/historical", None),
    ("GET", "/api/v1/forecast/monitoring", None),
    ("PUT", "/api/v1/forecast/monitoring/policy", {"min_live_sample_days": 7}),
    ("GET", "/api/v1/anomalies/overview", None),
    ("GET", "/api/v1/anomalies/events/aevt_0123456789abcdef0123", None),
    (
        "POST",
        "/api/v1/anomalies/events/aevt_0123456789abcdef0123/feedback",
        {"verdict": "CONFIRMED_ANOMALY"},
    ),
    ("GET", "/api/v1/anomalies/evaluation", None),
    ("POST", "/api/v1/anomalies/runs/scan", {}),
    ("PUT", "/api/v1/anomalies/policy", {"sensitivity_mode": "BALANCED"}),
    ("GET", "/api/v1/alerts/inbox/summary", None),
    ("GET", "/api/v1/alerts/workspace", None),
    ("POST", "/api/v1/alerts/evaluate", {}),
    ("POST", "/api/v1/alerts/inbox/read-all", None),
    ("POST", "/api/v1/alerts/events/alrt_0123456789abcdef0123/read", {"is_read": True}),
    ("POST", "/api/v1/alerts/events/alrt_0123456789abcdef0123/snooze", {"snooze_minutes": 60}),
    ("POST", "/api/v1/alerts/events/alrt_0123456789abcdef0123/triage", {"action": "ACKNOWLEDGE"}),
    ("GET", "/api/v1/alerts/tasks", None),
    ("POST", "/api/v1/alerts/tasks", {"title": "Kiểm tra tồn kho chi nhánh"}),
    ("GET", "/api/v1/alerts/tasks/otask_0123456789abcdef0123", None),
    ("PATCH", "/api/v1/alerts/tasks/otask_0123456789abcdef0123", {"status": "IN_PROGRESS"}),
    ("POST", "/api/v1/alerts/tasks/otask_0123456789abcdef0123/notes", {"note": "Đã kiểm kê xong"}),
    ("PUT", "/api/v1/alerts/rules/ANOMALY_HIGH_IMPACT", {"cooldown_minutes": 90}),
    ("PUT", "/api/v1/alerts/channels/preferences", {"email_min_severity": "CRITICAL"}),
    ("POST", "/api/v1/alerts/channels/test-dispatch", {"channel": "WEB_INBOX"}),
    ("GET", "/api/v1/recommendations/overview", None),
    ("GET", "/api/v1/scenarios/workspace", None),
    ("GET", "/api/v1/scenarios/overview-selection", None),
    ("PUT", "/api/v1/scenarios/overview-selection", {"scenario_id": None}),
    ("POST", "/api/v1/scenarios/preview", {}),
    ("POST", "/api/v1/scenarios", {"scenario_name": "Phương án thử"}),
    ("POST", "/api/v1/scenarios/compare", {"scenario_ids": ["scen_0123456789abcdef01", "scen_0123456789abcdef02"]}),
    ("POST", "/api/v1/scenarios/explain", {}),
    ("GET", "/api/v1/scenarios/scen_0123456789abcdef01", None),
    ("PUT", "/api/v1/scenarios/scen_0123456789abcdef01", {"change_note": "Cập nhật"}),
    ("DELETE", "/api/v1/scenarios/scen_0123456789abcdef01", None),
    ("PUT", "/api/v1/scenarios/scen_0123456789abcdef01/share", {"share_mode": "PRIVATE"}),
    ("GET", "/api/v1/decisions/workspace", None),
    ("GET", "/api/v1/decisions/overview-summary", None),
    (
        "POST",
        "/api/v1/decisions/proposals",
        {"title": "Đề xuất mẫu", "proposal_type": "PRICE_ADJUSTMENT", "action_summary_vi": "Thử nghiệm"},
    ),
    ("GET", "/api/v1/decisions/proposals/dprop_0123456789abcdef01", None),
    (
        "POST",
        "/api/v1/decisions/proposals/dprop_0123456789abcdef01/versions",
        {"change_note": "Làm mới"},
    ),
    ("POST", "/api/v1/decisions/proposals/dprop_0123456789abcdef01/submit", {}),
    (
        "POST",
        "/api/v1/decisions/proposals/dprop_0123456789abcdef01/approve",
        {"expected_version": 1, "idempotency_key": "idem_01"},
    ),
    (
        "POST",
        "/api/v1/decisions/proposals/dprop_0123456789abcdef01/reject",
        {"decision_reason": "Chưa đạt"},
    ),
    ("POST", "/api/v1/decisions/proposals/dprop_0123456789abcdef01/assign", {}),
    ("POST", "/api/v1/decisions/proposals/dprop_0123456789abcdef01/execute-action", {}),
    (
        "POST",
        "/api/v1/decisions/proposals/dprop_0123456789abcdef01/outcomes/evaluate",
        {"execution_status": "EXECUTED_AS_PLANNED", "adherence_pct": 100},
    ),
    ("GET", "/api/v1/sales/orders", None),
    ("GET", "/api/v1/sales/orders/ord_0123456789abcdef0123", None),
    ("GET", "/api/v1/sales/imports", None),
    (
        "POST",
        "/api/v1/sales/imports/preview",
        {"filename": "test.csv", "csv_text": "order_id,order_date,product_id,product_name,quantity,unit_price\n"},
    ),
    ("GET", "/api/v1/sales/imports/imp_0123456789abcdef0123", None),
    ("GET", "/api/v1/sales/imports/imp_0123456789abcdef0123/errors", None),
    ("POST", "/api/v1/sales/imports/imp_0123456789abcdef0123/commit", {}),
    ("POST", "/api/v1/sales/imports/imp_0123456789abcdef0123/retry", {}),
    ("GET", "/api/v1/sales/operational-workspace", None),
    (
        "POST",
        "/api/v1/sales/operational-orders/quote",
        {
            "location_id": "loc_0123456789abcdef",
            "sale_date": "2026-04-10",
            "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
        },
    ),
    ("GET", "/api/v1/sales/operational-orders", None),
    (
        "POST",
        "/api/v1/sales/operational-orders",
        {
            "location_id": "loc_0123456789abcdef",
            "sale_date": "2026-04-10",
            "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
        },
    ),
    ("GET", "/api/v1/sales/operational-orders/opso_0123456789abcdef0123", None),
    (
        "PATCH",
        "/api/v1/sales/operational-orders/opso_0123456789abcdef0123",
        {
            "location_id": "loc_0123456789abcdef",
            "sale_date": "2026-04-10",
            "lines": [{"product_id": "SP-1", "quantity_sold": 2}],
        },
    ),
    ("POST", "/api/v1/sales/operational-orders/opso_0123456789abcdef0123/confirm", {}),
    ("POST", "/api/v1/sales/operational-orders/opso_0123456789abcdef0123/cancel", {"reason": "Khách đổi ý"}),
    ("POST", "/api/v1/sales/operational-orders/opso_0123456789abcdef0123/publish", {}),
    ("GET", "/api/v1/sales/operational-orders/opso_0123456789abcdef0123/receipt", None),
    ("GET", "/api/v1/purchasing/workspace", None),
    ("GET", "/api/v1/purchasing/suppliers", None),
    ("POST", "/api/v1/purchasing/suppliers", {"supplier_code": "NCC-1", "supplier_name": "NCC Test"}),
    ("GET", "/api/v1/purchasing/terms", None),
    ("POST", "/api/v1/purchasing/terms", {"supplier_id": "sup_0123456789abcdef0123", "product_id": "SP-1", "purchase_unit": "Thùng", "contract_unit_price": "120000"}),
    ("GET", "/api/v1/purchasing/orders", None),
    ("GET", "/api/v1/purchasing/orders/po_0123456789abcdef0123", None),
    ("POST", "/api/v1/purchasing/orders/po_0123456789abcdef0123/submit", {}),
    ("POST", "/api/v1/purchasing/orders/po_0123456789abcdef0123/approve", {}),
    ("POST", "/api/v1/purchasing/orders/po_0123456789abcdef0123/close", {}),
    ("POST", "/api/v1/purchasing/orders/po_0123456789abcdef0123/cancel", {}),
    ("GET", "/api/v1/purchasing/receipts", None),
    ("POST", "/api/v1/purchasing/orders/po_0123456789abcdef0123/receipts", {"lines": [{"product_id": "SP-1", "accepted_base_qty": 1}]}),
    ("GET", "/api/v1/purchasing/vendor-returns", None),
    ("POST", "/api/v1/purchasing/receipts/grn_0123456789abcdef0123/vendor-returns", {"reason": "Lỗi", "lines": [{"product_id": "SP-1", "return_base_qty": 1}]}),
    ("GET", "/api/v1/purchasing/cost-snapshots", None),
    ("GET", "/api/v1/finance/profitability", None),
    ("GET", "/api/v1/finance/cost-coverage", None),
    ("GET", "/api/v1/finance/returnable-sales", None),
    (
        "POST",
        "/api/v1/finance/returns/quote",
        {
            "sale_id": "opso_0123456789abcdef0123",
            "lines": [{"sale_line_id": "opsl_0123456789abcdef0123", "item_condition": "RESTOCKABLE", "return_quantity_sold": 1}],
        },
    ),
    ("GET", "/api/v1/finance/returns", None),
    (
        "POST",
        "/api/v1/finance/returns",
        {
            "sale_id": "opso_0123456789abcdef0123",
            "return_reason": "Khách đổi ý trả hàng",
            "lines": [{"sale_line_id": "opsl_0123456789abcdef0123", "item_condition": "RESTOCKABLE", "return_quantity_sold": 1}],
        },
    ),
    ("GET", "/api/v1/finance/returns/cret_0123456789abcdef0123", None),
    ("PATCH", "/api/v1/finance/returns/cret_0123456789abcdef0123/refund", {"refund_status": "REFUNDED_MANUAL"}),
    ("GET", "/api/v1/replenishment/workspace", None),
    ("GET", "/api/v1/replenishment/overview-summary", None),
    ("POST", "/api/v1/replenishment/preview", {}),
    ("GET", "/api/v1/replenishment/plans", None),
    ("POST", "/api/v1/replenishment/plans", {"title": "Kế hoạch bổ sung mẫu"}),
    ("GET", "/api/v1/replenishment/plans/rpln_0123456789abcdef0123", None),
    (
        "POST",
        "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/adjust",
        {"expected_version": 1, "change_note": "Điều chỉnh thử"},
    ),
    ("POST", "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/submit", {}),
    (
        "POST",
        "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/approve",
        {"expected_version": 1, "idempotency_key": "idem_rpln_01"},
    ),
    (
        "POST",
        "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/reject",
        {"decision_reason": "Chưa đủ ngân sách tuần này"},
    ),
    (
        "POST",
        "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/create-drafts",
        {"idempotency_key": "idem_exec_01"},
    ),
    ("POST", "/api/v1/replenishment/plans/rpln_0123456789abcdef0123/evaluate-outcome", {}),
    ("GET", "/api/v1/customers/workspace", None),
    ("GET", "/api/v1/customers/overview-summary", None),
    ("GET", "/api/v1/customers", None),
    ("POST", "/api/v1/customers", {"external_customer_ref": "CUST-TEST-01"}),
    ("GET", "/api/v1/customers/cust_0123456789abcdef0123", None),
    ("PATCH", "/api/v1/customers/cust_0123456789abcdef0123", {"note": "Cập nhật thử"}),
    (
        "POST",
        "/api/v1/customers/cust_0123456789abcdef0123/privacy-actions",
        {"action": "OPT_OUT_ANALYTICS", "reason_note": "Khách hàng yêu cầu dừng phân nhóm"},
    ),
    (
        "PUT",
        "/api/v1/customers/privacy-policy",
        {
            "inactive_pii_retention_days": 365,
            "rfm_window_days": 365,
            "at_risk_inactivity_days": 60,
            "lapsed_inactivity_days": 120,
        },
    ),
    ("POST", "/api/v1/customers/privacy-policy/run-retention", {"dry_run": True}),
    (
        "POST",
        "/api/v1/customers/imports/links",
        {
            "csv_text": "order_id,external_customer_ref\nORD-1,CUST-1\n",
            "provenance_note": "Kiểm tra phân quyền nhập liên kết",
        },
    ),
    ("GET", "/api/v1/marketing/workspace", None),
    ("GET", "/api/v1/marketing/overview-summary", None),
    (
        "POST",
        "/api/v1/marketing/campaigns",
        {
            "campaign_code": "KM-TEST-01",
            "campaign_name": "Chiến dịch kiểm tra",
            "start_date": "2026-04-01",
            "end_date": "2026-04-07",
            "discount_value": "10",
        },
    ),
    ("GET", "/api/v1/marketing/campaigns/cmp_0123456789abcdef0123", None),
    ("PATCH", "/api/v1/marketing/campaigns/cmp_0123456789abcdef0123", {"campaign_name": "Cập nhật"}),
    (
        "POST",
        "/api/v1/marketing/campaigns/cmp_0123456789abcdef0123/status",
        {"target_status": "PAUSED"},
    ),
    (
        "POST",
        "/api/v1/marketing/campaigns/cmp_0123456789abcdef0123/coupons",
        {"coupon_code": "CPN-TEST-01"},
    ),
    ("PATCH", "/api/v1/marketing/coupons/cpn_0123456789abcdef0123", {"status": "DISABLED"}),
    (
        "POST",
        "/api/v1/marketing/preview-discount",
        {
            "location_id": "loc_0123456789abcdef",
            "sale_date": "2026-04-05",
            "lines": [{"product_id": "SP-1", "quantity": 1}],
        },
    ),
    ("GET", "/api/v1/marketing/research-facts", None),
    (
        "POST",
        "/api/v1/marketing/imports/attributions",
        {
            "csv_text": "order_id,campaign_code\nORD-1,KM-TEST-01\n",
            "provenance_note": "Kiểm tra phân quyền nhập quy thuộc",
        },
    ),
    ("GET", "/api/v1/product-recommender/workspace", None),
    ("GET", "/api/v1/product-recommender/overview-summary", None),
    (
        "POST",
        "/api/v1/product-recommender/basket-suggestions",
        {"cart_product_ids": ["SP-1"]},
    ),
    (
        "POST",
        "/api/v1/product-recommender/personalized-suggestions",
        {"customer_id": "cust_0123456789abcdef0123"},
    ),
    ("GET", "/api/v1/product-recommender/evaluation", None),
    ("POST", "/api/v1/product-recommender/evaluate", {"top_k": 5}),
    (
        "PUT",
        "/api/v1/product-recommender/policy",
        {
            "min_pair_support_count": 3,
            "min_confidence": "0.0500",
            "min_lift": "1.0500",
            "upsell_min_price_ratio": "1.10",
            "upsell_max_price_ratio": "2.50",
            "default_top_k": 5,
            "mmr_diversity_lambda": "0.70",
            "exclude_out_of_stock": True,
            "lookback_days": 365,
        },
    ),
    (
        "POST",
        "/api/v1/product-recommender/merchandising-rules",
        {
            "anchor_product_id": "SP-1",
            "target_product_id": "SP-2",
            "rule_type": "BOOST_PAIR",
        },
    ),
    (
        "PATCH",
        "/api/v1/product-recommender/merchandising-rules/rmrl_0123456789abcdef",
        {"status": "DISABLED"},
    ),
    (
        "POST",
        "/api/v1/product-recommender/feedback",
        {
            "recommendation_mode": "BASKET_CROSS_SELL",
            "recommended_external_product_id": "SP-2",
            "verdict": "HELPFUL",
        },
    ),
    ("GET", "/api/v1/experiments/workspace", None),
    ("GET", "/api/v1/experiments/overview-summary", None),
    ("POST", "/api/v1/experiments/power-check", {}),
    (
        "POST",
        "/api/v1/experiments",
        {
            "experiment_code": "EXP-AUTH-01",
            "title": "Nghiên cứu kiểm tra quyền",
            "hypothesis_vi": "Kiểm tra bảo vệ phân quyền phía máy chủ",
            "study_design": "DIFFERENCE_IN_DIFFERENCES",
            "assignment_unit": "STORE_DAY",
            "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
            "protocol": {
                "pre_period_start": "2026-01-01",
                "pre_period_end": "2026-01-15",
                "post_period_start": "2026-01-16",
                "post_period_end": "2026-01-31",
            },
        },
    ),
    ("GET", "/api/v1/experiments/cexp_0123456789abcdef0123", None),
    (
        "POST",
        "/api/v1/experiments/cexp_0123456789abcdef0123/protocols",
        {
            "pre_period_start": "2026-01-01",
            "pre_period_end": "2026-01-15",
            "post_period_start": "2026-01-16",
            "post_period_end": "2026-01-31",
            "change_note": "Cập nhật giao thức",
        },
    ),
    (
        "POST",
        "/api/v1/experiments/cexp_0123456789abcdef0123/status",
        {"target_status": "RUNNING"},
    ),
    (
        "POST",
        "/api/v1/experiments/cexp_0123456789abcdef0123/assign-customers",
        {"salt_key": "auth-salt"},
    ),
    (
        "POST",
        "/api/v1/experiments/cexp_0123456789abcdef0123/units/import",
        {"source_mode": "EXPLICIT_UNITS", "units": []},
    ),
    ("POST", "/api/v1/experiments/cexp_0123456789abcdef0123/analyze", {}),
)

AUTH_PROTECTED_ROUTES: tuple[tuple[str, str, dict[str, object] | None], ...] = (
    ("GET", "/api/v1/auth/me", None),
    ("POST", "/api/v1/auth/logout", None),
    (
        "POST",
        "/api/v1/auth/change-password",
        {"current_password": "old_password", "new_password": "new_password_1234"},
    ),
)


@contextmanager
def _scoped_overrides(overrides: dict[object, object]) -> Iterator[None]:
    previous = app.dependency_overrides.copy()
    app.dependency_overrides.update(overrides)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_all_protected_endpoints_reject_unauthenticated_and_query_tokens() -> None:
    assert app.dependency_overrides == {}
    with TestClient(app) as client:
        for method, path, body in (*BUSINESS_ROUTES, *AUTH_PROTECTED_ROUTES):
            res_missing = client.request(method, path, json=body)
            assert res_missing.status_code == 401, f"Expected 401 on {method} {path}"
            assert res_missing.json()["error_code"] == "AUTHENTICATION_REQUIRED"
            assert res_missing.headers.get("www-authenticate") == "Bearer"

            res_query = client.request(
                method,
                f"{path}?token=forged-query-token&access_token=forged-query-token",
                json=body,
            )
            assert res_query.status_code == 401
            assert res_query.json()["error_code"] == "AUTHENTICATION_REQUIRED"

            res_basic = client.request(
                method,
                path,
                headers={"Authorization": "Basic dXNlcjpwYXNz"},
                json=body,
            )
            assert res_basic.status_code == 401
            assert res_basic.json()["error_code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.parametrize("bad_dsn", ["", "sqlite:///tmp/forbidden.db", "mysql://u:p@127.0.0.1:3306/db"])
def test_missing_or_non_postgres_database_url_returns_503_fail_closed(bad_dsn: str) -> None:
    if bad_dsn:
        from app.core.errors import AuthNotConfiguredError

        with pytest.raises(AuthNotConfiguredError):
            normalize_postgres_dsn(bad_dsn)

    with TestClient(app) as client:
        with _scoped_overrides({get_settings: lambda: Settings(database_url=bad_dsn)}):
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["auth_status"] == "IMPLEMENTED"

            login_res = client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "any-password"},
            )
            assert login_res.status_code == 503
            assert login_res.json()["error_code"] == "AUTH_NOT_CONFIGURED"

            for method, path, body in (
                ("GET", "/api/v1/auth/me", None),
                ("POST", "/api/v1/auth/logout", None),
                (
                    "POST",
                    "/api/v1/auth/change-password",
                    {"current_password": "old", "new_password": "new_password_123"},
                ),
                ("GET", "/api/v1/dashboard/summary", None),
            ):
                res = client.request(
                    method,
                    path,
                    headers={"Authorization": "Bearer syntactically-valid-forged-token"},
                    json=body,
                )
                assert res.status_code == 503
                assert res.json()["error_code"] == "AUTH_NOT_CONFIGURED"


def test_unreachable_postgres_returns_503_database_unavailable_without_leaking_dsn(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_user = "sentinel_db_user"
    secret_pass = "SENTINEL_DB_PASS_998877"
    secret_db = "sentinel_retail_db"
    unreachable_dsn = (
        f"postgresql+psycopg://{secret_user}:{secret_pass}@127.0.0.1:1/{secret_db}?connect_timeout=1"
    )
    limiter = LocalLoginRateLimiter()

    with caplog.at_level(logging.INFO):
        with TestClient(app) as client:
            with _scoped_overrides(
                {
                    get_settings: lambda: Settings(database_url=unreachable_dsn),
                    get_login_rate_limiter: lambda: limiter,
                }
            ):
                res_login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "admin", "password": "Password#1234"},
                )
                assert res_login.status_code == 503
                assert res_login.json()["error_code"] == "DATABASE_UNAVAILABLE"

                res_me = client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": "Bearer sample-token-for-outage-check"},
                )
                assert res_me.status_code == 503
                assert res_me.json()["error_code"] == "DATABASE_UNAVAILABLE"

    for sensitive in (secret_user, secret_pass, secret_db):
        assert sensitive not in res_login.text
        assert sensitive not in res_me.text
        assert sensitive not in caplog.text

    # DB outage must NOT penalize login rate-limiter budget.
    limiter.check_allowed("admin", "testclient")


def test_must_change_password_blocks_all_business_endpoints_even_for_admin() -> None:
    must_change_admin = AuthUserPublic(
        id=1,
        username="admin",
        display_name="Quản trị viên",
        is_admin=True,
        must_change_password=True,
    )
    with TestClient(app) as client:
        with _scoped_overrides({get_current_user: lambda: must_change_admin}):
            me_res = client.get("/api/v1/auth/me")
            assert me_res.status_code == 200
            assert me_res.json()["must_change_password"] is True

            for method, path, body in BUSINESS_ROUTES:
                res = client.request(method, path, json=body)
                assert res.status_code == 403, f"Expected 403 on {method} {path}"
                assert res.json()["error_code"] == "PASSWORD_CHANGE_REQUIRED"


def test_sales_write_endpoints_require_admin_role() -> None:
    non_admin_user = AuthUserPublic(
        id=2,
        username="analyst",
        display_name="Chuyên viên phân tích",
        is_admin=False,
        must_change_password=False,
    )
    admin_only_routes: tuple[tuple[str, str, dict[str, object]], ...] = (
        (
            "POST",
            "/api/v1/sales/imports/preview",
            {
                "filename": "sales.csv",
                "csv_text": "order_id,order_date,product_id,product_name,quantity,unit_price\n",
            },
        ),
        ("POST", "/api/v1/sales/imports/imp_0123456789abcdef0123/commit", {}),
        ("POST", "/api/v1/sales/imports/imp_0123456789abcdef0123/retry", {}),
    )
    with TestClient(app) as client:
        with _scoped_overrides({get_current_user: lambda: non_admin_user}):
            for method, path, body in admin_only_routes:
                res = client.request(method, path, json=body)
                assert res.status_code == 403, f"Expected 403 ADMIN_REQUIRED on {method} {path}"
                assert res.json()["error_code"] == "ADMIN_REQUIRED"


def test_login_rate_limiter_fake_clock_bounded_and_ignores_xff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [1000.0]
    limiter = LocalLoginRateLimiter(
        max_failures=5,
        window_seconds=900.0,
        max_tracked_keys=2,
        clock=lambda: now[0],
    )

    for idx in range(5):
        limiter.check_allowed("admin", "127.0.0.1")
        limiter.record_failure("admin", "127.0.0.1")
        now[0] += idx

    with pytest.raises(AuthRateLimitedError):
        limiter.check_allowed("admin", "127.0.0.1")

    # Bounded key eviction keeps dict size <= max_tracked_keys
    limiter.record_failure("user2", "127.0.0.2")
    limiter.record_failure("user3", "127.0.0.3")
    assert len(limiter._failures) == 2

    # Window expiration restores access cleanly
    limiter2 = LocalLoginRateLimiter(max_failures=5, window_seconds=900.0, clock=lambda: now[0])
    now[0] = 2000.0
    for _ in range(5):
        limiter2.record_failure("admin", "127.0.0.1")
    with pytest.raises(AuthRateLimitedError):
        limiter2.check_allowed("admin", "127.0.0.1")
    now[0] = 2901.0
    limiter2.check_allowed("admin", "127.0.0.1")

    # HTTP route test: X-Forwarded-For spoofed header does not reset limit
    @contextmanager
    def _fake_scope(_settings: Settings) -> Iterator[object]:
        yield object()

    def _always_invalid(*_args: object, **_kwargs: object) -> object:
        raise InvalidCredentialsError()

    monkeypatch.setattr("app.modules.auth.router.session_scope", _fake_scope)
    monkeypatch.setattr("app.modules.auth.router.authenticate_user", _always_invalid)

    http_limiter = LocalLoginRateLimiter(max_failures=5, window_seconds=900.0, clock=lambda: now[0])
    with TestClient(app) as client:
        with _scoped_overrides({get_login_rate_limiter: lambda: http_limiter}):
            for idx in range(5):
                res = client.post(
                    "/api/v1/auth/login",
                    headers={"X-Forwarded-For": f"198.51.100.{idx + 1}"},
                    json={"username": "  Admin  ", "password": "wrong-password"},
                )
                assert res.status_code == 401
                assert res.json()["error_code"] == "INVALID_CREDENTIALS"

            blocked = client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "203.0.113.250"},
                json={"username": "admin", "password": "wrong-password"},
            )
            assert blocked.status_code == 429
            assert blocked.json()["error_code"] == "AUTH_RATE_LIMITED"


def test_auth_schemas_argon2id_tokens_and_cli_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert normalize_username("  Admin  ") == "admin"
    assert normalize_username("Store.Manager_01@retail") == "store.manager_01@retail"
    with pytest.raises(ValueError):
        normalize_username("ab")
    with pytest.raises(ValueError):
        normalize_username("invalid user!")

    # Login password is NOT trimmed
    req = LoginRequest(username=" Admin ", password="  keep-spaces  ")
    assert req.username == "admin"
    assert req.password == "  keep-spaces  "

    with pytest.raises(Exception):
        LoginRequest.model_validate({"username": "admin", "password": "abc", "is_admin": True})

    # ChangePassword validation
    with pytest.raises(ValueError):
        ChangePasswordRequest(current_password="old_password", new_password="short")
    with pytest.raises(ValueError):
        ChangePasswordRequest(current_password="same_password_12", new_password="same_password_12")
    with pytest.raises(ValueError):
        ChangePasswordRequest(current_password="old_password", new_password=" " * 14)

    pw_hash = hash_password("StrongPass#2026")
    assert pw_hash.startswith("$argon2id$")
    assert verify_password("StrongPass#2026", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False
    assert verify_password("StrongPass#2026", "not-a-valid-hash") is False

    raw_tok, tok_hash = generate_session_token()
    assert len(raw_tok) >= 43
    assert len(tok_hash) == 64
    assert tok_hash == hash_session_token(raw_tok)
    assert raw_tok != tok_hash

    # CLI must never accept password on argv and must not leak bootstrap password when DB missing
    secret_pw = "CLI_SENTINEL_SECRET_999"
    monkeypatch.setenv("AUTH_BOOTSTRAP_PASSWORD", secret_pw)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    exit_code = auth_cli.main(["create-admin", "--username", "admin"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "AUTH_NOT_CONFIGURED" in captured.err
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err

    with pytest.raises(SystemExit) as exc_info:
        auth_cli.main(["create-admin", "--username", "admin", "--password", "x"])
    assert exc_info.value.code == 2
