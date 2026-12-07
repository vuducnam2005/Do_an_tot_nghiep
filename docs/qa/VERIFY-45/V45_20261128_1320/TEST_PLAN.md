# Kế Hoạch Thực Thi Kiểm Chứng Toàn Hệ Thống (`TEST_PLAN.md`)

- **Run ID:** `V45_20261128_1320`
- **Phạm vi:** Toàn bộ kết quả 45 bước phát triển (`01 BASE-40` .. `45 OVERVIEW-73`), `206` mục gộp (`30` nhóm `S02`–`S31`), `20` khối Tổng quan điều hành (`D01`–`D20`), hợp đồng API/BFF/Mobile và `12` hành trình tích hợp xuyên phân hệ.
- **Ranh giới giai đoạn:** Thực hiện kiểm chứng mức hệ thống + functional browser journeys tại `http://127.0.0.1:3000`; **không** thay thế đợt audit từng nút/hover/animation toàn trang của `QA-46A` và **không** sửa mã ứng dụng của `QA-46B`.

## Các đợt thực thi (Waves)

1. **Wave 1 — Kiểm kê phạm vi & Rà soát mã nguồn độc lập đa vai trò:**
   - Sinh tự động `SCOPE_INVENTORY.json` và `API_CONTRACT_MATRIX.csv` đối chiếu trực tiếp cây mã nguồn, OpenAPI runtime (`420` paths / `462` operations), BFF allowlist (`apps/web/src/lib/auth/bff.ts`), `NAV_ITEMS` (`28` tuyến), `31` trang Next.js, `7` màn hình Mobile Expo, `PROMPT_BACKLOG_V4.json` và `FEATURE_BACKLOG_V3.json`.
   - Khởi chạy 4 subagent `research` độc lập rà soát sâu hành vi thực thi của cả 45 prompt (tìm dead controls, sai lệch schema/quyền, rò rỉ dữ liệu, lỗi số học/tồn kho/ML/AI).
2. **Wave 2 — Thực thi mới toàn bộ cổng kiểm thử tự động & vận hành:**
   - Backend `pytest` đầy đủ bao gồm `postgres_integration` trên `TEST_DATABASE_URL` (`retail_decision_ai_test`) với báo cáo JUnit XML mới.
   - Web `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck` và `npm.cmd run build` (cô lập `NEXT_DIST_DIR=.next-verify45`, bảo toàn `.next` đang phục vụ cổng `:3000`).
   - Mobile `npm.cmd run test:unit`, `npm.cmd run typecheck`, `npm.cmd run export:web` (vào thư mục tạm cô lập), `npm.cmd run export:android` (vào thư mục tạm cô lập).
   - Các kịch bản Ops: `scripts/ops_security_scan.py`, `scripts/ops_load_baseline.py`, `scripts/ops_verify_release.py` và kiểm tra cấu hình `infra/compose.*.yml`.
3. **Wave 3 — Data Oracle độc lập, Kiểm chứng Bất biến Nghiệp vụ, ML/AI & Bảo mật/Negative Probes:**
   - Đối chiếu độc lập bằng DuckDB/SQL/Python trực tiếp trên Parquet & PostgreSQL (`student_retail_v2_1` và fixture chuẩn A/B) với kết quả của `METRIC-41`, `/dashboard`, `/analytics`, `/reports` (mở thật file `.xlsx`/`.csv`), `/mobile/sync/read-bundle`.
   - Kiểm chứng bất biến tiền tệ `Decimal`, đơn nhiều dòng không nhân số đơn, lịch sử giá bất biến, cân bằng sổ kho `opening + receipts + returns + adjustments + transfers - sales == ending`, giá vốn bình quân gia quyền & đảo giá vốn trả hàng, chống rò rỉ tương lai ML, MinT coherence, non-crossing quantiles, `EvidenceLedger` numeric verification, chống prompt injection RAG và kiểm tra chuỗi băm kiểm toán + khôi phục cô lập.
   - Kiểm thử ca âm API/BFF: unknown fields (`extra="forbid"`), tràn số/ngày sai/Unicode dài, CSRF Origin mismatch, path traversal, cross-tenant header/query spoofing, IDOR chéo chi nhánh/tài liệu/phiên, replay MFA/recovery/idempotency key khác payload.
4. **Wave 4 — Thực thi 12 Hành trình Tích hợp Xuyên Phân hệ (`CHAIN-01` .. `CHAIN-12`):**
   - Thực thi bộ kịch bản tích hợp 12 chuỗi nghiệp vụ có substeps rõ ràng trên schema PostgreSQL kiểm thử cô lập (kèm đối chiếu trên runtime thật ở các luồng đọc/QA scope), ghi nhận từng bước vào `TEST_EXECUTIONS.jsonl`.
5. **Wave 5 — Hành trình Trình duyệt Thực tế (`http://127.0.0.1:3000`):**
   - Dùng một Browser Captain duy nhất điều khiển trình duyệt thật mở `http://127.0.0.1:3000`, đăng nhập tài khoản QA theo các vai trò (`admin`, `manager`, `analyst`, `viewer`), đi qua các nhóm màn hình chính, kiểm tra filter/drill-down/export/RBAC/console/network và chụp bằng chứng thực tế lưu vào `evidence/`.
6. **Wave 6 — Đối soát an toàn cuối đợt, Tổng hợp Ma trận, Findings & Hồ sơ Bàn giao QA-46:**
   - Xác minh lại `app_code_sha256` không đổi, CSDL chính `retail_decision_ai` sạch dữ liệu rác, `4/4` SHA-256 Gold/model nguyên vẹn, `:3000/:8000/:20128` hoạt động bình thường.
   - Xuất đầy đủ `PROMPT_01_45_MATRIX.csv`, `FEATURE_206_MATRIX.csv`, `DASHBOARD_D01_D20_MATRIX.csv`, `FINDINGS.json/md`, `EXTERNAL_AND_NATIVE_LIMITATIONS.md`, `FINAL_VERIFICATION_REPORT.md`, `QA46_HANDOFF.md` và cập nhật `LATEST_RUN.json` + tài liệu trạng thái dự án.
