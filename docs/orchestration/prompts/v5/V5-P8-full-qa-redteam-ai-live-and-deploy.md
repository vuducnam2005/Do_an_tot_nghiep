# V5-P8 — Kiểm Thử Toàn Diện, Red-Team Bảo Mật 5 Vai Trò, AI Live & Bàn Giao Production

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 8 (Giai đoạn nghiệm thu & bàn giao cuối cùng)** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): chạy toàn bộ bộ kiểm thử tự động (Backend + Web + Mobile + Security + Load), đối soát số liệu độc lập `0 ₫`, kiểm thử trình duyệt thật & **Red-Team bảo mật chéo chi nhánh trên đủ 5 vai trò**, kiểm thử **AI Live qua `9router :20128`**, sửa triệt để mọi phát hiện, triển khai bản production tại `http://127.0.0.1:3000`, thu hồi sạch tài khoản QA tạm, và cập nhật đầy đủ hồ sơ dự án.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P0.md` đến `V5-P7.md` (xác nhận 100% GĐ 0–7 đã hoàn thành).
- **Thành quả cuối GĐ 8:**
  1. Toàn bộ cổng kiểm thử tự động **100% `PASS`** sau lần sửa cuối cùng (`0` fail, `0` skip).
  2. Data Oracle độc lập xác nhận đối soát **`0 ₫`** giữa PostgreSQL ↔ DuckDB Gold ↔ API ↔ UI (cả Doanh thu, Giá vốn, Lợi nhuận gộp theo Toàn chuỗi và từng Chi nhánh).
  3. **0 lỗ hổng bảo mật chéo chi nhánh & ẩn giá gốc** qua kịch bản Red-Team trên đủ 5 vai trò (`admin`, `branch_manager CN1`, `branch_manager CN2`, `branch_staff CN1`, `viewer`).
  4. **AI Live Verified (`VERIFIED_GROUNDED`)** qua `9router :20128` trên `/dashboard`, `/reports` (xu hướng đa chi nhánh), `/analytics?tab=health` (chẩn đoán sức khỏe doanh nghiệp), và Contextual AI ở tối thiểu 6 trang dữ liệu khác nhau — với **`passivePaidAiCalls == 0`**.
  5. Triển khai bản production chuẩn tại `http://127.0.0.1:3000` (FastAPI `127.0.0.1:8000`), bảo toàn nguyên trạng `9router :20128`, thu hồi sạch tài khoản QA tạm (`active_admins == ["admin"]`), và lưu trọn bộ hồ sơ nghiệm thu tại `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/<RUN_ID>/`.

---

## 2. Ràng buộc bất biến (Tuyệt đối tuân thủ)

1. Đọc `AGENTS.md`. **TUYỆT ĐỐI KHÔNG DỪNG, KILL, RESTART HOẶC THAY CẤU HÌNH `9router` tại `http://localhost:20128/`.** Kiểm tra và ghi nhận PID của `9router` trước và sau khi chạy (phải trùng nhau 100%).
2. Cổng bàn giao duy nhất: Web `http://127.0.0.1:3000`, FastAPI `127.0.0.1:8000`. Không bàn giao cổng 3001/3002.
3. Tuyệt đối **không báo PASS nếu chưa thực sự chạy lệnh kiểm thử và quan sát output sau lần sửa cuối cùng**; không skip hoặc hạ chuẩn test.
4. Không lộ secret, mật khẩu, DSN, token hay cookie vào báo cáo, ảnh chụp hay terminal output.
5. Không tự gán `USER_APPROVED` (chốt trạng thái `READY_FOR_USER_REVIEW`). Không tự `git commit` hay `git push`.

---

## 3. Tài liệu & Công cụ cần sử dụng

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md`, `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DEPLOY_ROLLBACK_RUNBOOK.md`.
- Scripts kiểm thử & vận hành hiện có: `scripts/check.ps1`, `scripts/ops_security_scan.py`, `scripts/ops_verify_release.py`, `scripts/ops_load_baseline.py`, `scripts/deploy-public.ps1` (nếu cần), và `browser` subagent / `playwright-cli`.

Áp dụng skills: `retail-quality-assurance`, `playwright-cli`, `web-design-guidelines`, `ponytail`.

---

## 4. Kịch Bản Kiểm Thử & Bàn Giao Chi Tiết

### Bước 4.1 — Kiểm thử Tự động Toàn Hệ Thống
1. **Backend `pytest` (schema PostgreSQL cô lập):**
   - Chạy toàn bộ bộ test (gồm 390 bài cũ + tất cả bài test V5 của GĐ 1–6) -> yêu cầu `0` fail, `0` skip.
   - Chạy test chuỗi Alembic migration `upgrade -> downgrade -> upgrade` từ `0044 -> 0047 -> 0044 -> 0047` trên schema cô lập.
2. **Frontend Web (`apps/web`):**
   - `npm.cmd run test:unit` -> `100% PASS`
   - `npm.cmd run lint` -> `0` lỗi
   - `npm.cmd run typecheck` -> `0` lỗi
   - `npm.cmd run build` -> build production sạch 100% routes.
3. **Mobile (`apps/mobile`):**
   - `npm.cmd test` + `npm.cmd run typecheck` -> xác nhận không phá vỡ hợp đồng API `/api/v1` dùng chung Mobile.
4. **An ninh, Tải nền & Phát hành:**
   - `python scripts/ops_security_scan.py` -> `PASSED`
   - `python scripts/ops_verify_release.py` -> `PASSED` (`0` rò rỉ `.env`/secret)
   - `python scripts/ops_load_baseline.py` -> `0` lỗi `5xx`.

### Bước 4.2 — Đối Soát Số Liệu Độc Lập (Data Oracle — `0 ₫`)
Viết và chạy script đối soát độc lập (chỉ đọc) ghi kết quả vào `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/<RUN_ID>/DATA_ORACLE.json`:
- So sánh giữa:
  1. Truy vấn SQL trực tiếp PostgreSQL (`sales_orders` + `sales_order_items` + `products`).
  2. Truy vấn DuckDB trực tiếp tệp Gold mới (`sales_summary.parquet`, `branch_summary.parquet`, `branch_daily_revenue.parquet`).
  3. Phản hồi thực tế từ API (`GET /api/v1/dashboard/branch-overview`, `GET /api/v1/reports/preview?report_type=multi_branch_consolidated`, `GET /api/v1/health-analytics/overview`).
- Xác nhận:
  - `SUM(chi nhánh) == Toàn chuỗi` lệch đúng **`0 ₫`** cả Doanh thu, Giá vốn và Lợi nhuận gộp.
  - Không có sản phẩm thiếu giá vốn nào bị gán nhầm thành `0 ₫`.

### Bước 4.3 — Triển Khai Bản Production Local (`http://127.0.0.1:3000` & `127.0.0.1:8000`)
- Khởi động/cập nhật bản build production mới nhất trên đúng cổng `127.0.0.1:8000` (FastAPI) và `127.0.0.1:3000` (`next start`), kiểm tra chính xác PID của tiến trình dự án trước khi thay thế, **bảo toàn 100% `9router :20128`**.
- Xác minh `/health`, `/health/ready` (`HEALTHY`), `/openapi.json`, và `http://127.0.0.1:3000/login` hoạt động ổn định.

### Bước 4.4 — Kiểm Thử Trình Duyệt Thật, Red-Team 5 Vai Trò & AI Live
Tạo 4 tài khoản QA tạm có tiền tố rõ ràng (`qa_v5_bm_anbinh`, `qa_v5_bm_binhminh`, `qa_v5_staff_anbinh`, `qa_v5_viewer`) qua API thật của Admin và **bắt buộc thu hồi/xóa sạch sau khi kiểm thử xong**:

1. **Hành trình Admin (`admin`):**
   - `/dashboard`: kiểm đủ 6 KPI, chế độ `Toàn chuỗi` → bấm vào `Cửa hàng An Bình` chuyển mượt sang chế độ `1 Chi nhánh` → quay lại `Toàn chuỗi`; kiểm bộ lọc thời gian, danh mục, `margin_band`.
   - `/products`: kiểm bảng tách cột `Giá gốc | Giá bán | Lãi gộp/SP | Biên lãi %`, lọc `Biên mỏng`, mở form sửa nhập giá bán < giá gốc kiểm cảnh báo lỗ live.
   - `/settings` & `/organization`: kiểm tạo tài khoản chi nhánh + gán chi nhánh trong 1 bước; kiểm tab đối soát chốt sổ & duyệt đề xuất.
   - `/reports`: mở `Tổng hợp đa chi nhánh`, tải thật `.xlsx` (xác minh đa sheet) & `.csv`, chạy **AI Phân tích Xu hướng** (Live `9router :20128`) -> `VERIFIED_GROUNDED`, kiểm checkbox đính kèm bản in PDF.
   - `/analytics?tab=health`: kiểm Radar 6 trụ cột, Branch Health Scorecard, chạy **AI Chẩn đoán Sức khỏe Doanh nghiệp** (Live `9router :20128`) -> `VERIFIED_GROUNDED`.
2. **Hành trình Quản lý Chi nhánh (`qa_v5_bm_anbinh` — CN An Bình) & Red-Team Chéo Chi Nhánh:**
   - Đăng nhập: xác nhận Sidebar **không hiển thị** `/organization`, `/ops`, `/audit`; Header hiển thị cố định `Chi nhánh: Cửa hàng An Bình`.
   - `/dashboard`: tự khóa cứng vào CN An Bình, không có nút `Toàn chuỗi`, không lộ doanh thu CN Bình Minh.
   - `/branch-ops`: kiểm chốt sổ cuối ngày CN An Bình, lập đề xuất gửi Tổng công ty, kiểm tạo & khóa nhân viên `branch_staff` thuộc CN An Bình.
   - **Red-Team 10 ca vượt rào (`403` bắt buộc):**
     - Đổi URL/API `location_id` sang CN Bình Minh trên `/dashboard/branch-overview`, `/analytics/overview`, `/reports/preview`, `/reports/export.xlsx`, `/health-analytics/overview`, `/health-analytics/ai-diagnosis`, `/ai/contextual-insight`, `/branch-ops/closings`, `/branch-ops/requests`.
     - Truy cập `/api/v1/auth/users`, `/api/v1/organization/locations`, `/api/v1/ai/llmops/workspace`, duyệt chốt sổ/đề xuất của chính mình.
     - Kết quả bắt buộc: **10/10 trả `403`** và 0 số liệu rò rỉ!
3. **Hành trình Nhân viên Chi nhánh (`qa_v5_staff_anbinh`):**
   - Kiểm `/products` & `/dashboard`: **ẩn hoàn toàn Giá gốc & Lợi nhuận gộp** cả trên UI lẫn JSON Network Response; không hiển thị nút AI quản trị; gọi `/api/v1/ai/contextual-insight` trả `403`.
4. **Kiểm thử Contextual Embedded AI Live (`9router :20128`):**
   - Kiểm `PageAiInsightBar` + `ContextualAiDrawer` (`Alt+A`) chạy live và đạt `VERIFIED_GROUNDED` trên ít nhất **6 trang**: `/dashboard`, `/products`, `/sales`, `/analytics`, `/reports`, `/decisions`.
   - Kiểm lọc điều kiện rỗng (0 bản ghi) → trả `NO_DATA`, không gọi Gemini.
   - Kiểm **`passivePaidAiCalls == 0`** khi mở và chuyển qua lại tất cả các trang mà không bấm nút AI!
5. **Kiểm thử Responsive, Trợ năng & Không từ cấm:**
   - Kiểm `0px` tràn ngang trên `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812` và zoom `200%` (`720×450`).
   - Quét toàn bộ text render trên UI: **0 từ cấm** (“demo”, “giả lập”, “dữ liệu mẫu”, “synthetic”, “mock”).
   - Kiểm `Escape` đóng mọi drawer/modal; kiểm tiêm lỗi mạng `503` + khôi phục bằng nút Thử lại.
6. **Chụp bằng chứng hình ảnh & Làm sạch sau QA:**
   - Lưu ảnh chụp màn hình kiểm định vào `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/<RUN_ID>/screenshots/` và tự đọc kiểm tra trực quan từng ảnh.
   - Xóa/thu hồi sạch 100% tài khoản QA tạm, phiên QA, phiếu chốt sổ/đề xuất thử nghiệm → xác nhận `active_admins == ["admin"]`, `qa_active_remaining == []`, dữ liệu canonical nguyên vẹn.

### Bước 4.5 — Sửa Hết Lỗi Phát Hiện & Cập Nhật Tài Liệu Chính Thức
- Nếu phát hiện bất kỳ lỗi nào trong Bước 4.1–4.4: sửa triệt để nguyên nhân gốc và **chạy lại toàn bộ cổng kiểm thử sau lần sửa cuối cùng**.
- Cập nhật hồ sơ dự án trung thực:
  - `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/<RUN_ID>/FINAL_REPORT.md` & `TEST_RESULTS.json`
  - `docs/PROJECT_STATUS.md` (ghi đầu trang với trạng thái `READY_FOR_USER_REVIEW`)
  - `docs/ARCHITECTURE.md`, `docs/DATA_DICTIONARY.md`
  - `docs/orchestration/handovers/V5-P8.md`

---

## 5. Cổng Nghiệm Thu Cuối Cùng (Final Release Gate)

- [ ] `pytest` Backend: `100% PASS`, `0` fail, `0` skip.
- [ ] Web `test:unit`, `lint`, `typecheck`, `build` + Mobile `test`, `typecheck`: `100% PASS`.
- [ ] `ops_security_scan`, `ops_verify_release`, `ops_load_baseline`: `PASSED`.
- [ ] Data Oracle đối soát `0 ₫` giữa PostgreSQL ↔ Gold ↔ API ↔ UI.
- [ ] Red-Team bảo mật chéo chi nhánh & ẩn giá gốc: `100%` chặn `403` / ẩn sạch.
- [ ] AI Live qua `9router :20128` đạt `VERIFIED_GROUNDED` trên Dashboard, Báo cáo đa chi nhánh, Sức khỏe Doanh nghiệp, và 6+ trang Contextual AI (`passivePaidAiCalls == 0`, PID `9router` nguyên vẹn).
- [ ] Production chạy sạch tại `http://127.0.0.1:3000`, `0px` tràn ngang 6 viewport, tài khoản QA tạm đã thu hồi sạch (`active_admins == ["admin"]`).

---

## 6. Định dạng Báo cáo Bàn Giao Cuối Cùng

Báo cáo rõ ràng, súc tích đủ 6 mục chuẩn `AGENTS.md` §10, kèm liên kết tới `FINAL_REPORT.md`, bảng tổng kết 7 yêu cầu đã đạt, URL truy cập `http://127.0.0.1:3000`, và hướng dẫn hoàn nguyên (rollback) nếu cần.
