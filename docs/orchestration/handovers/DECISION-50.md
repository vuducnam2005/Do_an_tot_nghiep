# Handover — `DECISION-50`: Quyết định có duyệt và theo dõi kết quả

- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit`/`git push`)*
- **Ngày hoàn tất:** 2026-11-26
- **Thứ tự v4:** `25 / 45` (**hoàn tất Đợt F — Phương án và quyết định**)
- **Mã tính năng (`PROMPT_BACKLOG_V4.json`):** `F19-01`, `F19-03`, `F19-04`, `F19-06`, `F24-04`, `F31-04`
- **Tài liệu liên quan:** [ADR-035](../../DECISIONS.md), [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md), [Tiến độ DECISION-50](../progress/DECISION-50.md), [Evidence JSON](../evidence/DECISION-50_RESULTS.json)

---

## 1. Tóm tắt kiến trúc & ranh giới nghiệp vụ đã triển khai

1. **Migration PostgreSQL `20261126_0025` & Phân quyền tách biệt (`ACK != APPROVED`):**
   - Bổ sung 4 bảng PostgreSQL: `decision_proposals`, `decision_proposal_versions` (phiên bản bất biến `v1, v2, ...`), `decision_audit_events` (chỉ thêm mới) và `decision_outcome_evaluations` (ràng buộc `CheckConstraint("attribution_type = 'OBSERVATIONAL_BEFORE_AFTER_ONLY'")`).
   - Bổ sung quyền `decisions:propose` (`admin`, `manager`, `analyst`) và `decisions:approve` (`admin`, `manager`; `analyst` và `viewer` không có quyền phê duyệt/từ chối/đính chính kết quả).
   - Giữ nguyên 100% tương thích ngược của `GET /api/v1/recommendations/overview` và `POST /api/v1/recommendations/reviews`: thao tác đánh dấu `ACKNOWLEDGED` (`Đã xem`) chỉ ghi nhận rà soát nội bộ và không bao giờ tự động tạo hoặc tự động phê duyệt `DecisionProposal`.

2. **Xếp hạng tất định `decision-rank-v1.0` & Cổng domain chưa sẵn sàng:**
   - Công thức `Decimal` (`ROUND_HALF_UP`): `priority_score = clamp_[0,100](0.45 * impact_score + 0.35 * urgency_score + 0.20 * evidence_completeness_score - 0.50 * risk_penalty)` với 3 mức `P1_CRITICAL | P2_HIGH | P3_MODERATE`, công khai `is_probability_of_success = False` và các tham số còn thiếu (`COGS`, `lead_time`, tồn kho an toàn, `MOQ`).
   - Chặn `422` khi người dùng truyền `proposed_purchase_quantity`; ép `execution_mode = "DRAFT_ONLY_UNSUPPORTED_DOMAIN"` cho `STOCK_REPLENISHMENT_ADVISORY` và `PROMOTION_CAMPAIGN_ADVISORY`, và chặn `409 DECISION_ACTION_CAPABILITY_NOT_READY` khi thử thực thi hành động tự động cho tới khi Đợt G–H hoàn thiện sổ kho/mua hàng/khuyến mãi.

3. **Cổng phê duyệt đồng thời an toàn, làm mới dẫn chứng & cô lập `ORG-45`:**
   - Mở `11` endpoints (`/api/v1/decisions/*`) có `SELECT ... FOR UPDATE` (`populate_existing=True`) kèm `session.expire_all()` sau commit, replay khóa idempotency, kiểm tra `expected_version` (`409 DECISION_VERSION_CONFLICT`) và kiểm tra trôi phiên chụp (`409 DECISION_EVIDENCE_STALE`) kèm luồng làm mới snapshot sang phiên bản bất biến kế tiếp (`v1 -> v2`).
   - Thực thi phân quyền chi nhánh `ORG-45` `UserLocationScope` (`403 LOCATION_ACCESS_DENIED` chéo chi nhánh; tài khoản `SCOPED` một chi nhánh không truyền `location_id` được tự động ghim về đúng chi nhánh của mình), bảo vệ `source_snapshot_id` trong `_collect_db_references` của lakehouse, và tạo tác vụ `ALERTS-36` nguyên tử cùng giao dịch (`commit=False`).

4. **Đánh giá kết quả trước–sau phi nhân quả & tích hợp giao diện `/decisions`, `/dashboard`:**
   - Đánh giá trên cửa sổ trước–sau không chồng lấn (`outcome_start_date > baseline_end_date`) ở chế độ chỉ quan sát (`OBSERVATIONAL_BEFORE_AFTER_ONLY`, `causal_claim_allowed = False`, `causal_design_status = "DEFERRED_TO_CAUSAL_64"`), theo dõi tuân thủ thực thi (`adherence_pct`), gắn tự động (`NO_SALES_CONTROL_GROUP`, `INCOMPLETE_OBSERVED_DAYS`, ngày nghỉ/đặc biệt từ `OrgBusinessCalendarDay`) và thủ công các yếu tố nhiễu bên ngoài.
   - Nâng cấp `/decisions` thành 3 phân mục tiếng Việt đời thường (`Cảnh báo & Gợi ý nguồn`, `Đề xuất & Phê duyệt`, `Theo dõi kết quả & Tuân thủ`), thêm nút `"Lập đề xuất duyệt"` trên cảnh báo & quy tắc nguồn, mở BFF allowlist, và kết nối `GET /api/v1/decisions/overview-summary` vào khối `D10` (`PriorityRecommendationsCard`) & `D20` (`TargetProgressCard`) trên `/dashboard` (`0` lượt gọi LLM thụ động, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 13` và `ALLOWLISTED_TOOL_SPECS = 7`).

---

## 2. Danh sách tệp chính đã tạo/cập nhật

- **Backend & DB:**
  - `services/api/migrations/versions/20261126_0025_create_decision_proposals_and_outcomes_tables.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/recommendations/models.py`
  - `services/api/app/modules/recommendations/decision_schemas.py`
  - `services/api/app/modules/recommendations/decision_service.py`
  - `services/api/app/modules/recommendations/decision_router.py`
  - `services/api/app/modules/lakehouse/service.py`
  - `services/api/app/main.py`
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
  - `services/api/tests/recommendations/test_decision_50_approval_and_outcomes.py`
- **Frontend Web & Unit Tests:**
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/types/decisions-governance.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/decisions/decision-helpers.ts`
  - `apps/web/src/components/decisions/decision-proposals-tab.tsx`
  - `apps/web/src/components/decisions/decision-outcomes-tab.tsx`
  - `apps/web/src/components/decisions/decisions-view.tsx`
  - `apps/web/src/app/decisions/page.tsx`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/dashboard-target-variance-cards.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/tests/unit/decision-helpers.test.mjs`
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`

---

## 3. Kết quả kiểm chứng sau lần sửa mã cuối

- **Backend & Frontend Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`, exit `0`):**
  - Backend pytest: **309 passed, 0 failed, 0 skipped, 3 warnings** trong `399.24s` (kèm bộ test chuyên đề `pytest tests/auth/test_auth_contract_and_guards.py tests/recommendations/ -v --strict-markers`: **23 passed, 0 failed**).
  - Web unit tests: **87 passed, 0 failed, 0 skipped**.
  - ESLint (`npm run lint`): **0 lỗi, 0 cảnh báo**.
  - TypeScript (`npm run typecheck`): **0 lỗi**.
  - Next.js production build (`npm run build`): **26 routes** biên dịch thành công.
- **Playwright Chrome cô lập (`11/11 checks PASS`, `docs/orchestration/evidence/decision_50/qa_summary.json`):**
  - Kiểm chứng đầy đủ `ACK != APPROVED`, khóa trôi phiên chụp & làm mới `v1 -> v2`, phê duyệt tạo tác vụ liên kết `/alerts?tab=tasks&task_id=otask_1bbfdd35bc8e26377b1e`, đề xuất `STOCK_REPLENISHMENT_ADVISORY` ở trạng thái `DRAFT_ONLY_UNSUPPORTED_DOMAIN` & chặn thực thi `409`, đối chiếu trước–sau phi nhân quả + yếu tố nhiễu tự động/thủ công, liên kết `D10` + `D20` trên `/dashboard` (`0` lượt gọi AI thụ động), `viewer` chỉ đọc, `ORG-45` `403` chéo chi nhánh, `0px` tràn ngang trên cả 6 viewport (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x900`, `375x812`), `0` console/page/HTTP 5xx và `zero_operational_mutations = true` (`6` ảnh chụp đã rà soát trực quan tại `docs/orchestration/evidence/decision_50/`).
- **CSDL chuẩn & Runtime trực tiếp:**
  - `alembic_version = "20261126_0025"`, `student_retail_v2_1` bảo toàn `41.136` đơn hàng và `1` tài khoản `admin` hoạt động, `4` bảng mới có `0` bản ghi thử nghiệm rò rỉ, `0` schema tạm còn sót (`leftover_test_schemas = []`), `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 Gold/model giữ nguyên 100%.
  - Backend `:8000` (`/health` `200`, `/openapi.json` `200` — `215` paths / `241` operations), Web `:3000` (`/login` `200`, `/decisions` `200`) và tiến trình `9router` cổng `:20128` hoạt động bình thường.

---

## 4. Giới hạn trung thực & Bước tiếp theo

- Dữ liệu hiện dùng là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`), chưa kết nối dữ liệu doanh nghiệp thật (`REAL_DATA`), chưa mở mobile app (`MOBILE-54`), và chưa chạy remote GitHub Actions CI live.
- Chưa có dữ liệu giá vốn `COGS`, biên lợi nhuận (`FINANCE-31`), thời gian giao hàng NCC / tồn kho an toàn / `MOQ` (`STOCK-28` / `PURCHASE-29`) và chiến dịch khuyến mãi (`MARKETING-62`); đánh giá trước–sau là mô tả quan sát phi nhân quả (`CAUSAL-64`).
- **Bước tiếp theo đủ điều kiện mở Đợt G:** **Prompt 26 — `STOCK-28`: Sổ kho, kiểm kê và chuyển kho** (`docs/orchestration/prompts/v4/26-STOCK-28-stock-ledger-transfers.md`, toàn bộ phụ thuộc `05 ORG-45`, `06 PRODUCT-57`, `09 JOBS-58` đã ở trạng thái `READY_FOR_REVIEW`).
