# BÁO CÁO BÀN GIAO — THESIS-FOCUS-CLEANUP (`TFC_20261206_2216`)

> **Trạng thái:** `READY_FOR_USER_REVIEW` · `UI_VERIFIED` · `CLEANUP_VERIFIED` · `AI_LOCAL_VERIFIED` · `AI_LIVE_DEPLOY_VERIFIED` · `DEPLOYED_VERIFIED` *(chưa tự gán `USER_APPROVED`)*

---

## 1. Tóm Tắt Phạm Vi Mới & Lý Do Đúng Trọng Tâm Đề Tài Hơn

- **Đề tài giữ nguyên:** *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.”*
- **Tên sản phẩm hiển thị:** **Bán Lẻ Thông Minh** *(áp dụng thống nhất trên Web UI, tiêu đề trang, `/login`, `/change-password`, bản in báo cáo và tài liệu hoạt động; giữ nguyên tên DB, `source_namespace`, đường dẫn API `/api/v1/*`, cookie, migrations và package IDs)*.
- **Luồng sản phẩm xuyên suốt nổi bật:** **Nhập dữ liệu (`/sales`) → Kiểm tra/chuẩn hóa (`/data-quality`) → Sản phẩm & Tồn kho (`/products`) → Phân tích (`/analytics`) → Dự báo (`/forecasting`) → Hỗ trợ quyết định (`/decisions`) → Giải thích bằng AI (`/assistant`) → Báo cáo & Xuất tệp (`/reports`)**.

So với bản mở rộng cũ có `28` tuyến ngang hàng và `11` khối chuyên sâu trên Dashboard (nhiều phần thuộc ERP cung ứng, CRM/tiếp thị, thử nghiệm nhân quả chưa có dữ liệu thực), phiên bản sau thu gọn tập trung đúng đóng góp khoa học và thực tiễn của đề tài:
- Menu điều hướng rút từ `28` tuyến / `5` nhóm còn **6 nhóm dễ hiểu theo phân quyền** (`13` mục cho `admin`, mặc định hiển thị `9` mục lõi + `Quản trị` thu gọn; `7` mục cho `viewer`).
- Dashboard cắt giảm từ `51 → 20` lượt gọi API (`-60,8%`), bỏ `6` widget ngoài trọng tâm khỏi mặc định mà không phá bố cục đã lưu của người dùng, giữ `0` lượt gọi LLM thụ động.
- Các luồng điều hành rời rạc được gộp đúng tác vụ (cảnh báo + bất thường + hộp thư giao việc + đề xuất + kết quả trong `/decisions`; hội thoại + tài liệu quy chuẩn trong `/assistant`; giám sát + tiến trình + nguồn + kho dữ liệu trong `/ops`).

---

## 2. Tổng Hợp Giữ / Gộp / Chuyển / Bỏ & Các Tệp Chính Đã Dọn

| Phân loại | Hạng mục cụ thể | Tác động chính |
|---|---|---|
| **Giữ lõi (`KEEP_CORE`)** | `/dashboard`, `/sales`, `/data-quality`, `/products`, `/analytics`, `/reports`, `/forecasting`, `/decisions`, `/assistant`, `/settings` | Đổi brand **Bán Lẻ Thông Minh**, đồng bộ bộ lọc `/analytics ↔ /reports`, sửa cắt chữ tab `/assistant` & `/decisions`, cập nhật toàn bộ liên kết nội bộ trỏ thẳng route đích. |
| **Gộp (`COMBINE`)** | `/anomalies` & `/alerts` → `/decisions?tab=anomalies\|inbox`; `/knowledge` → `/assistant?view=knowledge`; `/jobs`, `/sources`, `/lakehouse` → `/ops?section=...`; gộp helper `formatFileSizeVi` & `createClientActionKey` | 6 tuyến cũ trở thành server redirect bảo toàn query/deep link (giữ lớp bảo vệ đăng nhập `AppSectionLayout`); xóa wrapper dư thừa và liên kết cũ trỏ qua redirect. |
| **Chuyển mở rộng / quản trị (`MOVE_ADMIN_OR_EXTENSION`)** | `/organization`, `/audit`, `/ops` (nhóm `Quản trị` theo quyền); `/inventory`, `/finance`, `/purchasing`, `/replenishment`, `/scenarios` (`EXTENSION_ROUTE_ITEMS` truy cập theo ngữ cảnh) | Không còn ngang hàng với luồng lõi trên sidebar, nhưng vẫn giữ nguyên nghiệp vụ tồn kho/giá vốn/lợi nhuận/phương án so sánh để KPI và giao dịch không sai lệch. |
| **Xóa có kiểm chứng (`REMOVE_VERIFIED_UNUSED`)** | `4` bộ Web UI ngoài trọng tâm (`customers`, `marketing`, `product-recommendations`, `experiments` — route + component + types + unit test đặc tả lỗi thời); `6` widget Dashboard cũ (`customer-overview-card`, `marketing-overview-card`, `product-recommendation-overview-card`, `assistant-overview-card`, `saved-scenario-overview-card`, `source-sync-card`); `types/mobile.ts`; `-881` dòng hàm gọi API Web không còn caller trong `client.ts`; `.next-ui07-preview` & `.next-tfc` | Route đã xóa trả thật `HTTP 404`; giảm route build từ `36 → 32` routes; không còn file mồ côi (`0` orphan TS/TSX files). |
| **Giữ do phụ thuộc (`RETAINED_DEPENDENCY`)** | Toàn bộ `39` router Backend FastAPI (`services/api/app/`), PostgreSQL `208` bảng & migrations `0001..0044`, `apps/mobile/`, `apps/web/public/brand/*` (được `docs/brand/brand-sheet.html` tham chiếu), dữ liệu Bronze/Silver/Gold/ML và hồ sơ QA lịch sử | Bảo toàn 100% tính toàn vẹn dữ liệu, hợp đồng `/api/v1` dùng chung Mobile và bộ `390` pytest; ghi nhận đầy đủ trong `CLEANUP_MANIFEST.csv`. |

---

## 3. Kết Quả Kiểm Thử, Triển Khai & AI Live

- **Backend `pytest` (kèm PostgreSQL integration):** **`390 passed, 0 failed, 0 skipped`** (`1.147,36s`).
- **Frontend Web (`apps/web`):** `test:unit` **`131/131 PASS`**, `lint` **`0` lỗi**, `typecheck` **`0` lỗi** trên `.next` mới, `next build` **`32/32` routes** (`BUILD_ID: d18JkYNwZ8HtNL-JwMRpA`).
- **Mobile (`apps/mobile`):** `test:unit` **`9/9 PASS`**, `typecheck` **`0` lỗi**.
- **An toàn & Phát hành:** `verify-gemini-sdk-offline.py` **PASS**, `ops_security_scan.py` **PASS** (`1.196` tệp / `284` AST, `0` bí mật, `0` vấn đề), `ops_verify_release.py` **PASS** (`1.196` tệp, `0` rò rỉ `.env`), Docker Compose (`staging`, `lakehouse-iceberg`, `deploy`) **3/3 PASS**, `ops_load_baseline.py` (`10/10` `2xx`, `0` `5xx`).
- **Trình duyệt thật (`playwright-core` Chrome headless + xác minh độc lập `Antigravity browser` `BROWSER_HOST_FACTS` `b6fc97bc`):**
  - Xác nhận 4 vai trò (`admin` `13` mục, `manager` `13` mục, `analyst` `11` mục chỉ mở `lakehouse` trong `/ops`, `viewer` `7` mục & `0` lỗi `403`, bị chặn sạch trên `/assistant` và `/ops`).
  - Xác nhận `6/6` redirect cũ, `4/4` route xóa trả `404`, `0px` tràn ngang trên `1920/1440/1280/768/375` và zoom `200%` (`720×450`), `Escape` cho drawer/builder, `prefers-reduced-motion`, tiêm lỗi mạng `503` + khôi phục bằng nút thử lại.
  - Xuất tệp thật trên `/reports`: `.csv` (`19.775 B`, `731` dòng) và `.xlsx` (`22.063 B`).
  - **AI Live 2 lượt liên tiếp qua `9router :20128` (PID `23336`, giữ nguyên trạng 100%):**
    - Local `http://127.0.0.1:3000`: Lượt 1 `200` (`4.315ms`), Lượt 2 `200` (`11.419ms`), cả hai **`VERIFIED_GROUNDED`** (`✓ Số liệu khớp nguồn đối chiếu`: *Gạo và ngũ cốc đóng gói `874.855.400 ₫`, `18,94%` `[C10]`*).
    - HTTPS công khai `https://elvis-incentive-bedroom-sys.trycloudflare.com`: Cookie `HttpOnly + Secure=true`, `0` lỗi HTTP, Lượt 1 & 2 đều `200` **`VERIFIED_GROUNDED`** (*Gạo thơm túi 5kg `285.627.400 ₫`, `6,18%` `[C5]`*).
- **Dữ liệu & An ninh sau kiểm thử:** Thu hồi sạch `4` tài khoản QA tạm (`10` phiên), `active_admins == ["admin"]`, `qa_active_remaining == []`. CSDL canonical nguyên vẹn `20261128_0044` (`208` bảng, `4.618.756.400 ₫` / `41.136` đơn / `4.039` tồn `student_retail_v2_1`, `667.340.000 ₫` / `1.800` đơn / `8.537` tồn `default_retail`).

---

## 4. Điểm Truy Cập, Giới Hạn Trung Thực & Quy Trình Rollback

- **Web local bàn giao duy nhất:** `http://127.0.0.1:3000` (API nội bộ `127.0.0.1:8000`, `9router :20128` giữ nguyên PID `23336`).
- **URL HTTPS công khai hiện tại (Cloudflare Quick Tunnel HTTP/2):** `https://elvis-incentive-bedroom-sys.trycloudflare.com` *(đường hầm nhanh `trycloudflare.com` mang tính phiên tạm thời; nếu cần tên miền ổn định lâu dài cần Named Tunnel hoặc máy chủ triển khai có tên miền cố định)*.
- **Giới hạn thực tế ghi nhận trung thực:** Dữ liệu vẫn là nguồn tổng hợp có cấu trúc `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA` trong metadata/AI context/tài liệu, chưa có `REAL_DATA` doanh nghiệp); Mobile chưa kiểm trên thiết bị iOS/Android vật lý (`NOT_RUN_PHYSICAL_DEVICE`); GitHub Actions CI chưa có bằng chứng chạy remote live; dải chọn loại báo cáo trên `/reports` có cuộn ngang nhẹ ở mục cuối tại `1440px`.
- **Hoàn nguyên (Rollback Runbook):**
  1. Khởi động lại bản production hiện hành: `powershell -ExecutionPolicy Bypass -File .\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -TunnelProtocol http2` (tự động bảo vệ `9router :20128`).
  2. Hoàn nguyên mã nguồn về trạng thái trước `THESIS-FOCUS-CLEANUP` (`pre_change_aggregate_sha256 = 0e01c418...`): giải nén `%TEMP%\retail-decision-ai-tfc-recovery\TFC_20261206_2216\pre_change_source.zip`, rồi chạy `deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -RebuildWeb -TunnelProtocol http2`.
  3. Lược đồ và dữ liệu PostgreSQL **không thay đổi** trong suốt đợt thu gọn (`alembic_version = 20261128_0044`, `208` bảng).
