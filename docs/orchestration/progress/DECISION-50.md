# Tiến độ thực thi — `DECISION-50`: Quyết định có duyệt và theo dõi kết quả

- **Thứ tự v4:** `25 / 45` (hoàn tất **Đợt F — Phương án và quyết định**)
- **Phụ thuộc đã kiểm chứng bằng code & DB:**
  - `17 MODEL-48` (`READY_FOR_REVIEW`, `20261125_0017`): sổ đăng ký phiên bản dự báo, giám sát thực tế sau ngày chốt, không dùng `100 - WAPE`.
  - `19 ALERTS-36` (`READY_FOR_REVIEW`, `20261125_0019`): `create_operational_task(..., commit=False)`, phân công theo chi nhánh `ORG-45`, tách `ACKNOWLEDGED != RESOLVED`.
  - `20 ASSISTANT-35` (`READY_FOR_REVIEW`, `20261125_0020`): kiểm chứng dẫn chứng số học và trích dẫn có quyền.
  - `24 SCENARIO-37` (`READY_FOR_REVIEW`, `20261126_0024`): `WhatIfScenario`, đóng băng snapshot tái lập và bảo vệ `pinned_snapshot_id` khi dọn dẹp lakehouse.

## Nhật ký M0 — Khảo sát & Xác minh Ràng buộc Bảo vệ (`DONE`)
- Xác nhận giữ nguyên 100% tương thích ngược cho `GET /api/v1/recommendations/overview` và `POST /api/v1/recommendations/reviews` (`DecisionAlertReview.review_status = 'ACKNOWLEDGED'` không bao giờ tự chuyển thành `APPROVED`).
- Xác nhận giữ nguyên tiến trình `9router` tại `http://localhost:20128/`, giữ nguyên `VALID_DASHBOARD_WIDGET_IDS = 13` và `AllowlistedToolExecutor = 7` công cụ AI.
- Xác nhận ranh giới nghiệp vụ: hệ thống chưa có dữ liệu giá vốn/biên lợi nhuận (`FINANCE-31`), thời gian giao hàng NCC / tồn an toàn / MOQ (`STOCK-28`/`PURCHASE-29`) và chiến dịch khuyến mãi (`MARKETING-62`), nên không sinh số lượng đặt mua khi thiếu tham số và không thực thi hành động tự động ngoài phạm vi tác vụ vận hành.

## Nhật ký M1 — Thiết kế Kiến trúc & Hợp đồng Dữ liệu (`DONE`)
1. **Phân quyền & Tách biệt Phiên bản (`20261126_0025`):**
   - Bổ sung `decisions:propose` (`admin`, `manager`, `analyst`) và `decisions:approve` (`admin`, `manager`; `analyst` & `viewer` không có quyền phê duyệt).
   - 4 bảng PostgreSQL mới: `decision_proposals`, `decision_proposal_versions` (bất biến `v1, v2, ...`), `decision_audit_events` (chỉ thêm mới), `decision_outcome_evaluations` (`CheckConstraint("attribution_type = 'OBSERVATIONAL_BEFORE_AFTER_ONLY'")`).
2. **Công thức Xếp hạng Tất định (`decision-rank-v1.0`) & Cổng An toàn:**
   - `priority_score = clamp_[0,100](0.45 * impact_score + 0.35 * urgency_score + 0.20 * evidence_completeness_score - 0.50 * risk_penalty)` (`Decimal`, `ROUND_HALF_UP`), phân tầng `P1_CRITICAL | P2_HIGH | P3_MODERATE`, công khai `is_probability_of_success = False` và các ràng buộc thiếu dữ liệu.
   - Chặn `422` khi nhập `proposed_purchase_quantity`; ép `execution_mode = 'DRAFT_ONLY_UNSUPPORTED_DOMAIN'` cho `STOCK_REPLENISHMENT_ADVISORY` & `PROMOTION_CAMPAIGN_ADVISORY` (`409 DECISION_ACTION_CAPABILITY_NOT_READY` khi thử thực thi).
   - Cổng phê duyệt khóa dòng `FOR UPDATE`, kiểm tra `ORG-45`, `expected_version`, replay idempotency key, `409 DECISION_EVIDENCE_STALE` khi snapshot nền đã đổi, và tạo tác vụ `ALERTS-36` nguyên tử cùng giao dịch khi chọn.
3. **Đánh giá Kết quả Sau Phê duyệt (`OBSERVATIONAL_BEFORE_AFTER_ONLY`):**
   - Tách riêng cửa sổ trước–sau không chồng lấn (`outcome_start_date > baseline_end_date`), theo dõi mức độ tuân thủ thực thi (`adherence_pct`), gắn `confounders` (ngày nghỉ lịch `OrgBusinessCalendarDay`, thiếu ngày, biến động ngoại lai) và ghi rõ `causal_design_status = 'DEFERRED_TO_CAUSAL_64'`.
4. **Nối `/decisions` (3 tab) & `/dashboard` (`D10` + `D20`):**
   - `GET /api/v1/decisions/overview-summary` cấp dữ liệu thực về trạng thái duyệt, người phụ trách và kết quả theo dõi cho `PriorityRecommendationsCard` (`D10`) và `TargetProgressCard` (`D20`), `0` lượt gọi LLM thụ động.

## Nhật ký M2–M6
- `M2` (Migration `0025`, Ranking Engine `decision-rank-v1.0`, Approval/Outcome Service & Router, Lakehouse Snapshot Protection, Pytest `23/23` pass): `DONE`
- `M3–M4` (BFF allowlist, `/decisions` 3 tab, nối `D10` + `D20` `/dashboard` & Web unit tests `87/87`, `eslint`, `tsc --noEmit`): `DONE`
- `M5` (`.\scripts\check.ps1` `309` pytest / `87` Web unit / `26` routes + Chrome Playwright E2E QA `11/11` checks pass): `DONE`
- `M6` (Nâng cấp DB chuẩn `20261126_0025`, kiểm bất biến & runtime `:8000/:3000/:20128`, `ADR-035`, `DECISION-50.md`, `DECISION-50_RESULTS.json`): `DONE` (`READY_FOR_REVIEW`)
