# Tiến độ thực thi — `AGENT-61`: AI Agent có công cụ, phê duyệt và hủy

- **Thứ tự v4:** `23 / 45` (`Đợt E — Conversational AI, RAG & Agents`)
- **Trạng thái:** **`READY_FOR_REVIEW`** *(hoàn tất M0–M6, hoàn tất Đợt E, chưa tự gán `USER_APPROVED`)*
- **Phụ thuộc đã kiểm chứng bằng code & DB:**
  - `19 ALERTS-36`: `services/api/app/modules/alerts/{models,schemas,service,router}.py`, tạo/gán việc vận hành có audit (`create_operational_task`) và `get_inbox_summary` (`20261124_0019`).
  - `20 ASSISTANT-35`: `services/api/app/ai/{conversational_schemas,conversational_service,tools,verifier}.py`, sổ dẫn chứng `EvidenceLedger` (`20261125_0020`).
  - `21 LLMOPS-60`: `services/api/app/ai/{llmops_models,llmops_service}.py`, kiểm soát hạn mức ngày, ngân sách chi phí, bộ nhớ đệm gắn quyền & nhật ký ẩn danh (`20261125_0021`).
  - `22 KNOWLEDGE-51`: `services/api/app/ai/{knowledge_models,knowledge_service,knowledge_router}.py`, RAG có ACL trước truy xuất, quét khóa bí mật, trích dẫn version/page/section & đánh giá (`20261125_0022`).

## Nhật ký M0 — Khảo sát & Kiểm tra Điều kiện Tiên quyết (`DONE`)
- Xác nhận rõ ranh giới: **Tác nhân (Agent) lập trình phát triển hệ thống** hoàn toàn tách biệt với **Quy trình tự động đa bước trong sản phẩm** (`IN_PRODUCT_WORKFLOW_AGENT`). Quy trình trong sản phẩm chỉ chạy trong phạm vi phân quyền của người dùng hiện tại, qua danh mục công cụ chỉ đọc được phê duyệt và dừng chờ con người xác nhận trước mọi thao tác ghi.
- Kiểm tra tiến trình `9router` tại `http://localhost:20128/`: vẫn giữ nguyên hoạt động phục vụ kiểm định thực tế.
- Kiểm tra chữ ký hàm thực thi tác vụ thật: `create_operational_task` (`alerts/service.py`), `create_report_template` (`analytics/reports_service.py`), `get_forecast_monitoring` (`ml/registry_service.py`).

## Nhật ký M1 — Thiết kế Kiến trúc & Hợp đồng Dữ liệu (`DONE`)
1. **Phân quyền & Tách biệt Vai trò:**
   - Bổ sung quyền `agent_workflows:use` và `agent_workflows:approve_actions` cho `admin`, `manager`, `analyst` (`viewer` không được chạy quy trình tự động hoặc phê duyệt hành động).
   - Mọi hành động đề xuất thực thi (`CREATE_OPERATIONAL_TASK`, `SAVE_REPORT_TEMPLATE`) phải kiểm tra lại quyền nghiệp vụ đích (`alerts:triage`, `reports:manage`), phạm vi chi nhánh `ORG-45` và tính hợp lệ của phiên chụp dữ liệu trước khi ghi sổ.
2. **Mô hình Lưu trữ (`20261126_0023_create_product_agent_workflow_tables.py`):**
   - `ai_agent_runs`: trạng thái (`RUNNING`, `AWAITING_APPROVAL`, `COMPLETED`, `CANCELLED`, `TIMED_OUT`, `BUDGET_EXCEEDED`, `FAILED`, `ABSTAINED`), ngân sách bước (`max_steps`), ngân sách công cụ (`max_tool_calls`), giới hạn thời gian (`timeout_seconds`), giới hạn lượt gọi dịch vụ (`max_provider_calls`), cờ `cancel_requested`, dẫn chứng số liệu + tài liệu và thống kê usage/cost trung thực.
   - `ai_agent_run_steps`: nhật ký từng bước theo DAG có hướng không chu trình (`PLANNER_COORDINATOR -> ANALYTICS_AGENT -> FORECAST_MONITORING_AGENT -> DATA_QUALITY_AGENT -> KNOWLEDGE_RAG_AGENT -> REPORT_ACTION_AGENT`), lưu gói `AgentHandoffPacket` đã kiểm schema (tuyệt đối không truyền tiếp văn bản thô chưa kiểm chứng thành mệnh lệnh).
   - `ai_agent_action_proposals`: bản xem trước hành động kèm `idempotency_key` duy nhất mỗi lượt chạy (`uq_ai_agent_action_run_idem`) bảo đảm phê duyệt lặp lại hoặc đồng thời không tạo trùng việc/mẫu báo cáo; chặn ngay `UNSUPPORTED_FUTURE_DOMAIN` cho các yêu cầu chưa triển khai (tự động đặt mua PO, điều chỉnh/chuyển tồn kho, gửi thông điệp ra ngoài).
3. **Mở rộng Công cụ Chỉ đọc & Cổng Hủy / Phê duyệt:**
   - Bổ sung công cụ thứ 7 `query_forecast_and_anomaly_monitoring` vào `AllowlistedToolExecutor`.
   - API `/api/v1/ai/agents/{workspace,runs,runs/{id},runs/{id}/cancel,actions/{id}/approve,actions/{id}/reject}` kiểm tra sở hữu, khóa dòng `FOR UPDATE`, xử lý hủy và phê duyệt idempotent, nối trạng thái thực vào `D19` trên `/dashboard` (0 LLM call khi tải trang).

## Nhật ký M2–M6
- `M2` (Migration `0023`, Monitoring tool, Agent Engine & Eval/Approval/Cancel tests): `DONE` (`test_agent_61_workflows_approval_cancel.py` + AI/Knowledge/Auth suite `22/22 passed`)
- `M3–M4` (UI Quy trình tự động, Bàn giao, Phê duyệt/Hủy & `D19` Overview): `DONE` (`bff.ts`, `types/ai.ts`, `client.ts`, `assistant-agent-workflows-panel.tsx`, `assistant-view.tsx`, `assistant-overview-card.tsx`; `81/81` Web unit tests, `lint` & `typecheck` PASS)
- `M5` (`check.ps1` + Chrome Playwright + Live Gemini E2E): `DONE` — `.\scripts\check.ps1 -EnvFile .env.auth.local` thoát `0` (**302 pytest (0 fail/skip)**, **81/81 Web unit**, ESLint `0`, TypeScript `0`, `next build` `25` routes); Chrome Playwright cô lập + Live Gemini qua gateway cục bộ đạt **`9/9` checks `ALL_PASSED`** (chờ duyệt thật -> phê duyệt tạo `1` việc `/alerts`, hủy an toàn, chặn miền tương lai chưa mở, cô lập chi nhánh `analyst SCOPED` `ABSTAINED`, chặn `viewer` `403`, `0px` tràn ngang tại `768`/`375`, `0` lỗi console/page/HTTP 5xx, `8` ảnh bằng chứng tại `docs/orchestration/evidence/agent_61/`).
- `M6` (Nâng cấp DB chuẩn `0023`, khởi động dev runtime & hoàn thiện hồ sơ bàn giao): `DONE` — DB chuẩn `retail_decision_ai` ở `20261126_0023` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `7` bảng mới `knowledge_*` + `ai_agent_*`, `0` schema tạm còn sót, `suite_20261125_015345_081834_325dda` & `4/4` SHA-256 nguyên vẹn), dịch vụ `http://127.0.0.1:8000` (`/health`, `/openapi.json` `196` paths / `219` operations) & `http://127.0.0.1:3000` (`/login`) trả `200 OK`, tiến trình `9router` tại `:20128` giữ nguyên; hoàn tất [Handover AGENT-61](../handovers/AGENT-61.md) và [Evidence](../evidence/AGENT-61_RESULTS.json).
