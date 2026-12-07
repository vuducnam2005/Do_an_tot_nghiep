# Bàn Giao Kỹ Thuật — AGENT-61: AI Agent Có Công Cụ, Phê Duyệt & Hủy

- **Mã tác vụ:** `AGENT-61` (Thứ tự `23/45` — hoàn tất Đợt E: Conversational AI, RAG & Agents)
- **Ngày hoàn tất:** `2026-11-26`
- **Trạng thái:** **`READY_FOR_REVIEW`** *(chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Phụ thuộc đã kiểm chứng:** `19 ALERTS-36` (`20261125_0019`), `20 ASSISTANT-35` (`20261125_0020`), `21 LLMOPS-60` (`20261125_0021`), `22 KNOWLEDGE-51` (`20261125_0022`)
- **Mục tính năng đáp ứng:** `F8-10`, `F10-08`, `F21-09`, `F22-03`, `F22-04`, `F22-05`, `F26-05`
- **Khối Tổng quan kết nối:** `D19` (`AssistantOverviewCard` trên `/dashboard` hiển thị quyền dùng quy trình, số đề xuất chờ phê duyệt thật & lối vào `/assistant?view=workflows`, `0` lượt LLM trả phí khi tải/làm mới)

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Ranh giới Tác nhân Lập trình vs Quy trình Tự động Trong Sản phẩm (`IN_PRODUCT_WORKFLOW_AGENT`):**
   - Phân tách hoàn toàn bộ tác nhân lập trình (`AGENTS.md`) với **Quy trình tự động đa bước trong sản phẩm** phục vụ người dùng doanh nghiệp.
   - Bổ sung quyền `agent_workflows:use` và `agent_workflows:approve_actions` (`admin`, `manager`, `analyst`; `viewer` nhận `403`, bị ẩn mục điều hướng và xác minh bằng E2E).
2. **Lược đồ CSDL & Điều phối DAG Có Giới Hạn (`20261126_0023_create_product_agent_workflow_tables.py` — 3 bảng):**
   - `ai_agent_runs`: quản lý vòng đời trạng thái (`RUNNING`, `AWAITING_APPROVAL`, `COMPLETED`, `CANCELLED`, `TIMED_OUT`, `BUDGET_EXCEEDED`, `FAILED`, `ABSTAINED`), ngân sách cứng (`max_steps` tối đa `6`, `max_tool_calls` tối đa `4`, `timeout_seconds` `25`, tối đa `4` bước bàn giao, tối đa `1` lượt gọi mô hình), cờ `cancel_requested`, danh mục dẫn chứng + trích dẫn tài liệu và thống kê usage/cost trung thực.
   - `ai_agent_run_steps`: nhật ký từng bước theo đồ thị không chu trình (`PLANNER_COORDINATOR -> ANALYTICS_AGENT -> FORECAST_MONITORING_AGENT -> DATA_QUALITY_AGENT -> KNOWLEDGE_RAG_AGENT -> REPORT_ACTION_AGENT`) truyền nhận gói `AgentHandoffPacket` đã kiểm schema (`ConfigDict(extra="forbid")`), không truyền văn bản thô thành mệnh lệnh.
   - `ai_agent_action_proposals`: bản xem trước hành động gắn khóa chống trùng lặp `uq_ai_agent_action_run_idem` trên mỗi lượt chạy, chặn ngay `BLOCKED_UNSUPPORTED` cho các miền ghi tương lai chưa triển khai (tự động đặt mua PO, điều chỉnh/chuyển tồn kho, gửi thông điệp ra ngoài).
3. **Mở rộng Công cụ Thứ 7 & Cưỡng bức An toàn / Phê duyệt Nguyên tử:**
   - Bổ sung công cụ chỉ đọc thứ 7 `query_forecast_and_anomaly_monitoring` vào `AllowlistedToolExecutor` (đồng thời sửa lỗi gọi nhầm `b_item.distinct_orders` thành `b_item.orders_count` trong `_run_deep_analytics` tại `services/api/app/ai/tools.py`).
   - Áp dụng tường lửa chống tiêm chỉ dẫn gián tiếp (indirect prompt injection) và cô lập chi nhánh `ORG-45` (`SCOPED` hỏi chi nhánh khác bị chặn trung thực với `ABSTAINED`).
   - Luồng phê duyệt (`POST /api/v1/ai/agents/actions/{action_id}/approve`) dùng khóa dòng `FOR UPDATE`, kiểm tra lại quyền nghiệp vụ đích (`alerts:triage`, `reports:manage`), kiểm tra trôi phiên chụp (`snapshot_id`), thực thi nguyên tử trong cùng giao dịch DB qua `create_operational_task(..., commit=False)` và `create_report_template(..., commit=False)`, và bảo đảm idempotent nếu bấm lặp lại.
   - Luồng hủy (`POST /api/v1/ai/agents/runs/{run_id}/cancel`) làm hết hiệu lực các đề xuất chưa duyệt một cách an toàn và nhất quán.
4. **API REST (6 endpoints `/api/v1/ai/agents/*`) & Giao diện Tiếng Việt:**
   - Mở `GET /workspace`, `POST /runs`, `GET /runs/{run_id}`, `POST /runs/{run_id}/cancel`, `POST /actions/{action_id}/approve`, `POST /actions/{action_id}/reject` cùng `can_use_agent_workflows`, `pending_agent_approvals_count`, `recent_agent_runs_count` trong `GET /api/v1/ai/operational-summary`.
   - Xây dựng `assistant-agent-workflows-panel.tsx` (`/assistant?view=workflows`) hiển thị trực quan chuỗi bước bàn giao, căn cứ số liệu/tài liệu, bản xem trước hành động chờ con người xác nhận, và nút hủy/phê duyệt/từ chối bằng tiếng Việt đời thường, nối với `D19` trên `/dashboard`.

---

## 2. Danh Sách Tệp Đã Tạo / Sửa

### Backend (`services/api`)
- Tạo mới: `services/api/app/ai/agent_models.py`, `services/api/app/ai/agent_schemas.py`, `services/api/app/ai/agent_service.py`, `services/api/migrations/versions/20261126_0023_create_product_agent_workflow_tables.py`, `services/api/tests/ai/test_agent_61_workflows_approval_cancel.py`
- Cập nhật: `services/api/migrations/env.py`, `services/api/app/core/errors.py`, `services/api/app/modules/auth/schemas.py`, `services/api/app/ai/tools.py`, `services/api/app/ai/llmops_schemas.py`, `services/api/app/ai/llmops_service.py`, `services/api/app/ai/router.py`, `services/api/app/modules/alerts/service.py`, `services/api/app/modules/analytics/reports_governance.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`

### Frontend (`apps/web`)
- Tạo mới: `apps/web/src/components/assistant/assistant-agent-workflows-panel.tsx`
- Cập nhật: `apps/web/src/lib/auth/bff.ts`, `apps/web/src/types/ai.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/assistant/assistant-helpers.ts`, `apps/web/src/components/assistant/assistant-view.tsx`, `apps/web/src/components/dashboard/assistant-overview-card.tsx`
- Kiểm thử đơn vị: `apps/web/tests/unit/plain-language.test.mjs`, `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/assistant-helpers.test.mjs`

### Tài liệu & Hồ sơ Điều phối (`docs/`)
- Tạo mới: `docs/orchestration/progress/AGENT-61.md`, `docs/orchestration/handovers/AGENT-61.md`, `docs/orchestration/evidence/AGENT-61_RESULTS.json`, và `8` ảnh chụp tại `docs/orchestration/evidence/agent_61/`
- Cập nhật: `docs/AI_ASSISTANT.md`, `docs/DECISIONS.md` (`ADR-033`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Bằng Chứng Kiểm Thử & Trạng Thái Hạ Tầng Chuẩn

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **Exit code `0`** — `302/302` Backend `pytest` (`0` fail/skip), `81/81` Web unit tests (`0` fail), ESLint `0`, TypeScript `0`, `next build` `25/25` routes.
- **Chrome Playwright E2E + Live Gemini QA (`docs/orchestration/evidence/agent_61/`):** **`9/9` kiểm tra `ALL_PASSED`** trên stack thật (tạo quy trình dừng tại `Chờ phê duyệt tác vụ` -> phê duyệt tạo `1` việc vận hành thật trên `/alerts` -> hủy lượt chạy -> chặn `BLOCKED_UNSUPPORTED` cho yêu cầu tự động ghi kho/PO -> `analyst SCOPED` hỏi chi nhánh khác bị `ABSTAINED` -> `viewer` bị chặn `403` & không thấy tab -> responsive `768`/`375` `0px` tràn ngang, `0` lỗi console/page/HTTP 5xx, `8` ảnh đã rà soát trực quan).
- **CSDL & Dịch vụ chuẩn:** DB `retail_decision_ai` ở `20261126_0023` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `7` bảng mới `knowledge_*` + `ai_agent_*`, `0` schema tạm còn sót, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 Gold/model); `:8000` (`/health`, `/openapi.json` `196` paths / `219` operations) và `:3000` (`/login`) trả `200 OK`; tiến trình `9router` tại `http://localhost:20128/` được giữ nguyên tuyệt đối.

---

## 4. Giới Hạn Hiện Hữu & Bước Tiếp Theo

- **Giới hạn hiện hữu:**
  - Chưa mở hành động ghi cho đặt hàng nhà cung cấp (`PURCHASE-29`), sổ kho (`STOCK-28`), hoàn trả/lợi nhuận (`SALES-30`/`FINANCE-31`) — hệ thống chặn trung thực bằng `BLOCKED_UNSUPPORTED` cho tới khi các phân hệ Đợt G được triển khai.
  - Nguồn dữ liệu phân tích hiện hành là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`); Direct `google-genai` SDK không qua gateway và GitHub Actions remote CI chưa chạy live (`NOT_RUN`).
- **Bước tiếp theo đủ điều kiện (mở đầu Đợt F — Mô phỏng & Ra quyết định):** **Prompt 24 — `SCENARIO-37`: Mô phỏng giá, lượng bán và phương án** (`docs/orchestration/prompts/v4/24-SCENARIO-37-what-if-scenarios.md`, đã đủ các phụ thuộc `03 METRIC-41`, `12 ANALYTICS-32`, `20 ASSISTANT-35`).
