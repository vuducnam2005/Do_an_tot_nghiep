# Tổ chức Đội Kiểm Chứng & Khóa Tài Nguyên (`TEAM_AND_LOCKS.md`)

- **Run ID:** `V45_20261128_1320`
- **Điều phối chính (Lead Integrator):** Antigravity Main Agent (`a98188e4-d519-4242-807c-e8fc75870e4a`)

## 1. Phân vai đội kiểm chứng thực tế

| Vai trò logic | Thực thể thực thi | Chế độ / Công cụ | Phạm vi chịu trách nhiệm | Đầu ra riêng |
|---|---|---|---|---|
| **Lead / Traceability & Release QA** | Main Agent | Full workspace + isolated test runner | Điều phối waves, giữ khóa ghi hồ sơ hợp nhất, kiểm kê 45/206/D01–D20, chạy cổng `pytest` / Web / Mobile / Ops (`ops_security_scan`, `ops_load_baseline`, `ops_verify_release`), hợp nhất findings & handoff QA-46 | `RUN_STATE.json`, ma trận CSV/JSON, `FINAL_VERIFICATION_REPORT.md`, `QA46_HANDOFF.md` |
| **Backend / Contract & Security QA** | Subagent `research` (Wave 1A-1) + Lead executable probes (Wave 3) | Read-only sandbox + isolated PG test schema | Prompts `01, 05, 08..11, 37, 39..43`; OpenAPI `420` paths / `462` ops đối chiếu BFF allowlist, RBAC 4 vai trò, ABAC, MFA/OIDC/recovery, cô lập `TENANT-69`/`ORG-45`, IDOR, audit hash-chain & backup redaction | `agents/backend_security_qa_report.md` |
| **Business / Data Oracle QA** | Subagent `research` (Wave 1A-2) + Lead executable oracle (Wave 3/4) | Read-only sandbox + Python/DuckDB/PG independent oracle | Prompts `03, 06, 07, 12, 13, 24..34, 36`; bất biến tiền tệ `Decimal`, đơn hàng duy nhất, bảo toàn sổ kho `STOCK-28`, mua-nhận `PURCHASE-29`, bán-trả-giá vốn `SALES-30`/`FINANCE-31`, `REPLENISH-34`, CRM/Marketing/Recommender/Causal/Simulation | `agents/business_data_oracle_report.md`, `GOLDEN_EXPECTATIONS.md`, `BUSINESS_INVARIANTS.md` |
| **ML / AI / LLMOps QA** | Subagent `research` (Wave 1A-3) + Lead executable ML/AI checks (Wave 3/4) | Read-only sandbox + isolated ML/AI test harness | Prompts `15..23, 35`; chống rò rỉ dữ liệu chuỗi thời gian, lựa chọn mô hình trên Validation, H7/H14/H30, đối chiếu đa cấp MinT, phân vị không cắt chéo, RAG ACL, chống prompt injection, `EvidenceLedger`, phê duyệt Agent, chi phí LLMOps | `agents/ml_ai_qa_report.md` |
| **Web / Mobile & D01–D20 Traceability QA** | Subagent `research` (Wave 1A-4) + Single Browser Captain (`browser` subagent / Playwright ở Wave 5) | Read-only sandbox + Antigravity built-in Browser / Playwright | Prompts `02, 04, 14, 38, 44, 45`; đối chiếu 31 trang Web, `D01`–`D20`, `apps/mobile` Expo SDK 54, shared `/api/v1` parity, offline cache/revocation, hành trình trình duyệt thực tế tại `http://127.0.0.1:3000` | `agents/web_mobile_traceability_report.md`, `agents/browser_captain_report.md` |

## 2. Quy tắc khóa tài nguyên (Resource & Context Locks)

1. **Khóa tiến trình bất khả xâm phạm (`PROTECTED_PROCESS_LOCK`):**
   - `9router` tại `http://localhost:20128/` (PID `11268`): **CHỈ ĐỌC (`GET /` probe trạng thái)**; cấm tuyệt đối stop/kill/restart/reconfigure hoặc kill theo tên `node`/`python`.
   - Web chuẩn `http://127.0.0.1:3000` (PID `30700`) & FastAPI chuẩn `http://127.0.0.1:8000` (PID `35972`): giữ nguyên phục vụ runtime; khi chạy `next build` kiểm thử dùng `NEXT_DIST_DIR=.next-verify45` tách biệt rồi khôi phục `next-env.d.ts` và dọn sạch `.next-verify45` ngay sau khi thu thập manifest để không đụng `apps/web/.next`.
2. **Khóa cơ sở dữ liệu (`DB_ISOLATION_LOCK`):**
   - `DATABASE_URL` (`retail_decision_ai` trên `:5433`): bảo vệ dữ liệu chuẩn (`student_retail_v2_1`, `default_retail`, tài khoản `admin` gốc, Gold/model pointers). Mọi truy vấn đối soát trực tiếp mở ở chế độ `READ ONLY`. Khi chạy hành trình trình duyệt trên `:3000`, chỉ dùng tài khoản/tổ chức/bản ghi QA có tiền tố `v45_qa_*` được ghi đầy đủ vào `TEST_DATA_LEDGER.csv` và thu hồi/dọn an toàn theo đúng quy tắc nghiệp vụ.
   - `TEST_DATABASE_URL` (`retail_decision_ai_test` trên `:5433`): chỉ **một tiến trình kiểm thử (Lead)** chạy tuần tự tại một thời điểm, mỗi bài test tạo schema tạm sở hữu riêng (`auth_test_*` / `sales_test_*` / `audit_restore_*`) qua `tests/auth/pg_test_guard.py` và xóa sạch khi kết thúc.
3. **Khóa phiên trình duyệt (`SINGLE_BROWSER_CAPTAIN_LOCK`):**
   - Chỉ **một Browser Captain duy nhất** thao tác tuần tự trên `http://127.0.0.1:3000` tại Wave 5, tách riêng phiên theo từng vai trò kiểm thử (`v45_admin_qa`, `v45_manager_qa`, `v45_analyst_qa`, `v45_viewer_qa`), không chạy song song nhiều agent trên cùng cookie/active-tenant context.
4. **Khóa ghi hồ sơ (`SINGLE_REPORT_MERGER_LOCK`):**
   - Subagents ở Wave 1A chạy chế độ chỉ đọc và trả báo cáo phân tích về Lead; chỉ Lead ghi các tệp trong `docs/qa/VERIFY-45/V45_20261128_1320/` để chống ghi đè chéo.
