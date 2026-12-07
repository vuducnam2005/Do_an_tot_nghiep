# Handover Report — AI-UI-13: Thiết Kế Lại Trợ Lý Phân Tích & Xoá Toàn Bộ Chú Thích Kỹ Thuật Khỏi UI

## 1. Task & Trạng Thái
- **Task ID:** `AI-UI-13` (M0–M6 hoàn tất)
- **Ngày hoàn thành:** `2026-11-23` (Asia/Saigon)
- **Trạng thái bàn giao:** **`READY_FOR_REVIEW`** (chưa tự gán `USER_APPROVED`, `INTEGRATED`, `CLOSED`; chưa `commit`/`push`/`deploy`).
- **Địa chỉ runtime đang chạy:** Web `http://127.0.0.1:3000` (`/assistant`), Backend nội bộ `http://127.0.0.1:8000`.

## 2. Tóm Tắt Thay Đổi UI/UX & Copy Cleanup

| Hạng mục | Trước `AI-UI-13` | Sau `AI-UI-13` |
|---|---|---|
| Trang `/assistant` | Hiển thị nhiều card kỹ thuật (`Grounded AI`, `Minh bạch dữ liệu gửi đi`, `Trạng thái dịch vụ Google Gemini`, 4 card `Khóa & Model Backend` / `Kết nối SDK / Gateway` / `Công tắc sinh diễn giải` / `Khả năng gửi câu hỏi`, `Gold Parquet (DuckDB)`, `UNVERIFIED_LLM_OUTPUT`, `provider`/`model`, raw `errorCode`), nhiều khoảng trắng | Thiết kế mới **Retail Signal** gọn, hiện đại: subtitle ngắn `"Hỏi về doanh thu, đơn hàng và sản phẩm trong kỳ phân tích."` + chip trạng thái gọn (`Sẵn sàng` / `Đang xử lý` / `Tạm thời chưa sẵn sàng`). Bố cục desktop **2 cột** (`Phạm vi phân tích` ~34% bên trái, `Đặt câu hỏi` ~66% bên phải); mobile **1 cột** (bộ lọc thu gọn/mở rộng được, chip gợi ý cuộn ngang có focus, nút gửi full width). |
| Hành vi ô hỏi & Kết quả | Khối kết quả tách nhiều card, nhiều badge kỹ thuật | Textarea **rỗng** khi mở trang; chip gợi ý chỉ điền câu hỏi không tự gửi; nút `Xoá câu hỏi`; đổi bộ lọc huỷ request cũ và xoá kết quả cũ ngay; card `Kết quả phân tích` gọn gồm câu trả lời dạng text thuần an toàn, hàng 4 chỉ số compact (`Doanh thu`, `Đơn hàng`, `Sản lượng`, `Giá trị đơn TB`), `Cập nhật lúc` và dòng ngắn `Kết quả AI mang tính tham khảo.` |
| Toàn bộ UI các phân hệ khác | Footer sidebar hiển thị `/api/v1`; `ApiStatusBadge` hiển thị `API trực tuyến`; nhiều màn hình (`/login`, `/change-password`, `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/decisions`, `/sales`, `/settings`) hiển thị `Backend`, `FastAPI`, `PostgreSQL`, `Gold`/`Silver`/`Bronze`, `DuckDB`, `Parquet`, `Endpoint: ...`, raw `errorCode` | Đã xoá sạch chú thích kỹ thuật và từ bị cấm khỏi toàn bộ UI người dùng cuối (body text, badge, ARIA, `title`, `placeholder`, `document.title`, trạng thái loading/empty/error). Giữ nguyên toàn bộ API paths, structured metadata, provenance (`DEMO_SYNTHETIC_DATA`, `is_demo`) và test/tài liệu Backend. |

## 3. Danh Sách File Tạo / Sửa

```text
apps/web/
├── src/app/
│   ├── assistant/page.tsx                              [SỬA] Metadata title "Trợ lý phân tích"
│   └── settings/page.tsx                               [SỬA] Bỏ Authentication / RBAC / Backend / PostgreSQL
├── src/components/
│   ├── assistant/
│   │   ├── assistant-helpers.ts                        [SỬA] Copy trạng thái & lỗi nghiệp vụ sạch kỹ thuật
│   │   └── assistant-view.tsx                          [SỬA] Thiết kế lại hoàn toàn 2 cột desktop / 1 cột mobile
│   ├── layout/
│   │   ├── app-shell.tsx                               [SỬA] Bỏ /api/v1 ở footer, bỏ Backend/PostgreSQL ở lỗi logout
│   │   ├── api-status-badge.tsx                        [SỬA] Đổi "API trực tuyến" -> "Hệ thống trực tuyến"
│   │   └── nav-items.ts                                [SỬA] Sửa label/description /assistant & /data-quality
│   ├── auth/{login-view,change-password-view,auth-service-unavailable}.tsx [SỬA] Xoá chữ kỹ thuật & raw errorCode badge
│   ├── dashboard/{dashboard-view,placeholder-module}.tsx [SỬA] Xoá Backend API / FastAPI / /health / Gold Parquet (DuckDB)
│   ├── analytics/analytics-view.tsx                    [SỬA] Xoá Endpoint / Gold / Silver / Backend API
│   ├── quality/data-quality-view.tsx                   [SỬA] Chuẩn hoá nhãn tiếng Việt, ẩn prefix kỹ thuật & path Parquet
│   ├── decisions/{decisions-view,decision-helpers}.ts  [SỬA] Xoá Backend API / Tầng Gold Parquet
│   ├── forecasting/forecasting-view.tsx                [SỬA] Xoá NOT_TRAINED / LEGACY / CLI / target-aware / Backend
│   └── sales/{sales-view,sales-orders-panel,sales-import-wizard,sales-import-history-panel,order-detail-drawer}.tsx [SỬA]
├── src/lib/api/client.ts                               [SỬA] Thông điệp fallback lỗi kết nối không lộ từ "Backend" / "API"
└── tests/
    ├── unit/{assistant-helpers,decision-helpers}.test.mjs [SỬA] Kiểm tra copy sạch từ cấm & trạng thái rỗng ban đầu
    └── e2e/
        ├── ai-assistant.playwright.txt                 [SỬA] Cập nhật regression fault/XSS cho giao diện mới
        └── ai-ui-13-live.playwright.txt                [MỚI] Kịch bản live E2E + audit copy 3 viewport & toàn bộ routes

docs/
├── PROJECT_STATUS.md                                   [SỬA]
└── orchestration/
    ├── {CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md  [SỬA]
    ├── progress/AI-UI-13.md                            [SỬA]
    ├── handovers/AI-UI-13.md                           [MỚI]
    └── evidence/
        ├── AI_UI_13_RESULTS.json                       [MỚI]
        └── ai_ui_13/
            ├── 01_assistant_ready_1440.png             [MỚI]
            ├── 02_assistant_tablet_768.png             [MỚI]
            ├── 03_assistant_mobile_375.png             [MỚI]
            ├── 04_assistant_result_1440.png            [MỚI]
            ├── 05_assistant_result_mobile_375.png      [MỚI]
            ├── assistant_aria_snapshot.txt             [MỚI]
            └── browser_e2e_run.json                    [MỚI]
```

## 4. Kết Quả Kiểm Thử Sau Lần Sửa Cuối

| Hạng mục | Lệnh / Kịch bản | Kết quả quan sát |
|---|---|---|
| Full Gate (`check.ps1`) | `.\scripts\check.ps1 -EnvFile .env.auth.local` | **Exit `0`**: **157 pytest passed** (`47.79s`, `0` failed, `0` skipped), **31 Web unit tests passed** (`0` failed), ESLint `0` lỗi, TypeScript `tsc --noEmit` `0` lỗi, `next build` (`16` routes) thành công. |
| Live Playwright E2E + Full UI Audit | `apps/web/tests/e2e/ai-ui-13-live.playwright.txt` trên Web `:3000` + FastAPI `:8000` + PG `:5433` + Gateway `:20128` | **71/71 checks PASS**: `1440×900`, `768×1024`, `375×812` (`0` overflow ngang); textarea rỗng; chip gợi ý không tự gửi; `Xoá câu hỏi`; empty scope khoá nút gửi; gọi AI thật HTTP `200` (`21.487 ms`); đổi filter xoá kết quả cũ; audit sạch body/ARIA/title trên `/login`, `/assistant`, `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/decisions`, `/sales`, `/settings`; `0` lỗi console/page/5xx; logout sạch. |
| Accessibility Tree | `page.locator('body').ariaSnapshot()` trên `/assistant` | `2.655` ký tự YAML, **0** từ kỹ thuật bị cấm (`assistant_aria_snapshot.txt`). |
| Fault/XSS Regression | `apps/web/tests/e2e/ai-assistant.playwright.txt` (`MOCK_FOR_TEST_ONLY`) | **19/19 checks PASS**: trạng thái tắt, double-submit guard, XSS render text thuần (`__xssProbe === undefined`), 422/429/504/502 sạch raw error code + `Thử lại`, outage UI sạch. |
| Bảo toàn dữ liệu & DB | `verify_a11y_and_hashes.py` | **26/26** tệp dữ liệu/mô hình khớp SHA-256 `AI_12_BASELINE.json`; `auth_users` chỉ còn `['admin']`, `sales_orders = 0`. |

## 5. Lưu Ý & Bước Tiếp Theo
- Chưa tự commit, push, deploy hoặc gán `USER_APPROVED`.
- Người dùng nghiệm thu trực tiếp tại `http://127.0.0.1:3000/assistant`.
