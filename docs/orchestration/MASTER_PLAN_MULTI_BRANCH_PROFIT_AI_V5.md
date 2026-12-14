# KẾ HOẠCH TỔNG THỂ & KỊCH BẢN TRIỂN KHAI CHI TIẾT (V5)
## Hệ Thống Quản Trị Đa Chi Nhánh · Giá Gốc/Giá Bán/Lợi Nhuận · Phân Quyền Chi Nhánh · Báo Cáo & AI Phân Tích Sức Khỏe Doanh Nghiệp Toàn Diện

> **Sản phẩm:** Bán Lẻ Thông Minh (`retail-decision-ai`)\
> **Đề tài:** *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo”*\
> **Ngày lập kế hoạch:** `2026-12-13`\
> **Trạng thái:** `PLAN_READY_FOR_EXECUTION` *(chưa thay đổi mã nguồn, chưa chạy migration CSDL, bảo toàn nguyên vẹn runtime & `9router :20128`)*\
> **Tài liệu chuẩn hóa duy nhất:** `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md`

---

## MỤC LỤC NHANH

1. [Phần 0 — Hiện Trạng Factual & Ma Trận Mục Tiêu (7 Yêu Cầu → 8 Giai Đoạn)](#phần-0--hiện-trạng-factual--ma-trận-mục-tiêu)
2. [Phần 1 — Kiến Trúc Tổng Thể Mục Tiêu (Dữ Liệu · Phân Quyền · AI · UI)](#phần-1--kiến-trúc-tổng-thể-mục-tiêu)
3. [Phần 2 — Kịch Bản Thực Thi Siêu Cụ Thể Từng Giai Đoạn (Giai Đoạn 0 → 8)](#phần-2--kịch-bản-thực-thi-chi-tiết-theo-từng-giai-đoạn)
   - [Giai Đoạn 0 — Đóng Băng Baseline, Sao Lưu & Chốt Quy Ước Nghiệp Vụ](#giai-đoạn-0--đóng-băng-baseline-sao-lưu--chốt-quy-ước-nghiệp-vụ)
   - [Giai Đoạn 1 — Nền Tảng Dữ Liệu Đa Chi Nhánh (Branch-First Sales & Gold Lakehouse)](#giai-đoạn-1--nền-tảng-dữ-liệu-đa-chi-nhánh-branch-first-sales--gold-lakehouse)
   - [Giai Đoạn 2 — Sản Phẩm Giá Gốc · Giá Bán · Lợi Nhuận Phân Chia Rõ Ràng](#giai-đoạn-2--sản-phẩm-giá-gốc--giá-bán--lợi-nhuận-phân-chia-rõ-ràng)
   - [Giai Đoạn 3 — Tài Khoản & Phân Quyền Chi Nhánh + Nghiệp Vụ Đặc Thù Chi Nhánh](#giai-đoạn-3--tài-khoản--phân-quyền-chi-nhánh--nghiệp-vụ-đặc-thù-chi-nhánh)
   - [Giai Đoạn 4 — Báo Cáo Tổng Hợp Đa Chi Nhánh & Nhúng AI Phân Tích Xu Hướng](#giai-đoạn-4--báo-cáo-tổng-hợp-đa-chi-nhánh--nhúng-ai-phân-tích-xu-hướng)
   - [Giai Đoạn 5 — Hệ Thống AI Phân Tích Sức Khỏe Doanh Nghiệp (Business Health Engine)](#giai-đoạn-5--hệ-thống-ai-phân-tích-sức-khỏe-doanh-nghiệp-business-health-engine)
   - [Giai Đoạn 6 — AI Len Lỏi Từng Ngóc Ngách (Pervasive Contextual Embedded AI)](#giai-đoạn-6--ai-len-lỏi-từng-ngóc-ngách-pervasive-contextual-embedded-ai)
   - [Giai Đoạn 7 — Thiết Kế Lại Toàn Diện Trang Dashboard & Hệ Thống Bộ Lọc](#giai-đoạn-7--thiết-kế-lại-toàn-diện-trang-dashboard--hệ-thống-bộ-lọc)
   - [Giai Đoạn 8 — Kiểm Thử Tích Hợp, Red-Team Bảo Mật Chéo Chi Nhánh & Bàn Giao Production](#giai-đoạn-8--kiểm-thử-tích-hợp-red-team-bảo-mật-chéo-chi-nhánh--bàn-giao-production)
4. [Phần 3 — Luồng Phụ Thuộc, Quản Trị Rủi Ro & Cổng Kiểm Chứng Bắt Buộc](#phần-3--luồng-phụ-thuộc-quản-trị-rủi-ro--cổng-kiểm-chứng-bắt-buộc)

---

## PHẦN 0 — HIỆN TRẠNG FACTUAL & MA TRẬN MỤC TIÊU

### 0.1. Chẩn đoán thực tế từ mã nguồn & CSDL hiện tại (Verified `2026-12-13`)

Qua kiểm tra trực tiếp mã nguồn và cơ sở dữ liệu PostgreSQL (`retail_decision_ai`, `alembic_version = 20261128_0044`, `208` bảng `public`, sau đợt thu gọn `TFC_20261206_2216`), hệ thống đang có nền móng rất vững (`390/390 pytest`, `131/131 Web unit`, `9/9 Mobile unit`, `9router :20128` chạy sống), nhưng tồn tại **6 khoảng trống cốt lõi** cần xử lý dứt điểm để đạt đủ 7 yêu cầu mới:

| # | Mảng hệ thống | Hiện trạng thực tế trong code & DB (As-Is) | Nguyên nhân gốc rễ / Khoảng trống cần giải quyết (To-Be) |
|---|---|---|---|
| **1** | **Dữ liệu chi nhánh & doanh thu chi nhánh** | `org_locations` đã có `Cửa hàng An Bình`, `Cửa hàng Bình Minh`, `Kho trung tâm` (`student_retail_v2_1`) và `Cửa hàng khu dân cư`, `Cửa hàng trung tâm`, `Kho trung tâm` (`default_retail`). Tuy nhiên `sales_orders` (`41.136` đơn) chỉ lưu cột `channel` (`Tại cửa hàng`, `Trực tuyến`, `Giao hàng`), **chưa có cột `location_id`**, nên `org_channel_location_mappings` đang ở trạng thái `UNMAPPED` và Dashboard hiển thị `0,0% — Chưa áp dụng`. | Cần thêm `location_id` trực tiếp vào `sales_orders`, luồng import CSV/XLSX, và tầng `Silver -> Gold Parquet` (`branch_daily_revenue`, `branch_product_performance`, `branch_summary`) để phân tách rõ **Toàn chuỗi** ↔ **Từng chi nhánh** với độ chính xác đối soát `0 ₫`. |
| **2** | **Giá gốc, giá bán & lợi nhuận sản phẩm** | Bảng `products` đã có đủ **120/120 sản phẩm** có cả `selling_price` (TB `28.516 ₫`) và `cost_price` (TB `21.621 ₫`) ở `student_retail_v2_1` (và 120/120 ở `default_retail`). Nhưng `sales_order_items` & Gold Parquet chưa mang giá vốn/lợi nhuận gộp; màn hình `/products` chưa hiển thị tách bạch `Giá gốc | Giá bán | Lãi gộp/SP | Biên lãi %`; `finance` mới tính trên đơn vận hành mới (`operational_sale_orders`). | Cần chuẩn hóa công thức tính lợi nhuận gộp duy nhất trên toàn hệ thống, tách minh bạch `VERIFIED_LEDGER_WAC` (giá vốn thực tế từ sổ kho) vs `CATALOG_REFERENCE_COST` (giá gốc danh mục `products.cost_price`), hiển thị rõ trên `/products`, `/sales`, `/analytics`, `/reports`, `/dashboard`. |
| **3** | **Tạo tài khoản & Phân quyền chi nhánh** | `auth_users` có 4 role (`admin`, `manager`, `analyst`, `viewer`) + `location_access_mode` (`ALL_LOCATIONS`/`SCOPED`). Tuy nhiên: (a) Form tạo user ở `/settings` (`POST /api/v1/auth/users`) **chưa cho chọn chi nhánh ngay khi tạo**, phải qua `/organization` gán tách rời; (b) `ROLE_PERMISSIONS["manager"]` đang nắm quá nhiều quyền hệ thống (`org:manage`, `sources:manage`, `jobs:manage`, `lakehouse:manage`, `assistant:manage`), gần giống admin hệ thống! | Cần tách rạch ròi vai trò **Quản trị Hệ thống (`admin`)** ↔ **Quản lý Chi nhánh (`branch_manager`, khóa cứng `SCOPED`)** ↔ **Nhân viên Chi nhánh (`branch_staff`, ẩn giá gốc/lợi nhuận)**, gộp quy trình **Tạo tài khoản + Gán chi nhánh trong 1 bước**, và bổ sung **4 nghiệp vụ đặc thù chi nhánh** (Chốt sổ ngày, Quản lý nhân viên chi nhánh mình, Đề xuất nhập/chuyển hàng 2 cấp, Đề xuất giá cục bộ). |
| **4** | **Báo cáo tổng hợp đa chi nhánh & AI xu hướng** | `/reports` đã có 8 mẫu báo cáo và 1 hộp tóm tắt AI 7 dòng (`context_scope="reports"`). Chưa có báo cáo **Tổng hợp đa chi nhánh đầy đủ Doanh thu – Giá vốn – Lợi nhuận – Biên lãi – Tăng trưởng – Xếp hạng**, chưa có bảng Excel đa sheet, và AI trong báo cáo chưa đọc đủ chuỗi thời gian + so sánh liên chi nhánh. | Bổ sung 2 mẫu báo cáo `multi_branch_consolidated` & `branch_profitability`, xuất Excel nhiều sheet, và nhúng **Bảng AI Phân tích Xu hướng Trực tiếp** ngay trong `/reports` (kèm tùy chọn in vào PDF). |
| **5** | **AI Phân tích Sức khỏe Doanh nghiệp** | Hệ thống chưa có động cơ chấm điểm sức khỏe tổng thể 6 trụ cột và chưa có báo cáo chẩn đoán sức khỏe bằng AI. Đặc biệt: `services/api/app/ai/verifier.py` (dòng 33–38) hiện đang **chặn cứng từ khóa `giá vốn`, `biên lợi nhuận`, `lợi nhuận gộp`** vì chưa có AI tool đọc lợi nhuận! | Xây dựng **Business Health Engine (2 tầng)**: Tầng 1 chấm điểm định lượng minh bạch `0–100` theo **6 trụ cột** cho Toàn chuỗi & Từng chi nhánh (`0` LLM); Tầng 2 AI Gemini chẩn đoán nguyên nhân gốc & lộ trình 7–30 ngày qua `EvidenceLedger` + mở khóa có kiểm chứng từ khóa giá vốn/lợi nhuận gộp trong `verifier.py`. |
| **6** | **AI len lỏi từng trang & Redesign Dashboard** | AI hiện tập trung ở `/assistant` và 1 nút nhỏ ở `/reports`; các trang `/dashboard`, `/products`, `/sales`, `/analytics`, `/forecasting`, `/decisions`, `/data-quality`, `/inventory`, `/finance`, `/organization` chưa có lớp AI phân tích trực tiếp theo dữ liệu đang lọc. `dashboard-view.tsx` dài `4.520` dòng, còn nặng tính cấu hình widget chung, chưa lấy **Toàn chuỗi ↔ Từng chi nhánh + Doanh thu/Lợi nhuận + Sức khỏe Doanh nghiệp** làm trục trung tâm. | Xây dựng **Pervasive Contextual Embedded AI Kit** (`PageAiInsightBar` + `ContextualAiDrawer` + `InlineEntityAiButton` + `POST /api/v1/ai/contextual-insight`) phủ `11` trang có data (`0` LLM thụ động, chỉ bật khi có data), và **thiết kế lại hoàn toàn `/dashboard`** theo mô hình Dual-Mode Scope + Smart Filter Bar. |

---

### 0.2. Ma trận Ánh xạ 7 Yêu cầu của Chủ Dự Án → 8 Giai đoạn Thực thi

| Yêu cầu của Chủ Dự Án | Giai đoạn chủ trì | Thành phần đầu ra chính | Tiêu chí nghiệm thu đo lường được |
|---|---|---|---|
| **YC1:** Phân chia rõ ràng Dashboard xem tổng thể các chi nhánh & xem doanh thu từng chi nhánh | **GĐ 1 + GĐ 7** | `sales_orders.location_id`, Gold `branch_*`, API `/dashboard/branch-overview`, Dual-Mode Scope Switcher trên `/dashboard` | Chuyển 1 chạm `Toàn chuỗi` ↔ `Từng chi nhánh`; tổng doanh thu/lợi nhuận các chi nhánh khớp `0 ₫` với toàn chuỗi; độ phủ chi nhánh hiển thị minh bạch (`100%` trên dữ liệu chuẩn hóa). |
| **YC2:** Sản phẩm có giá gốc và giá bán → lợi nhuận, phân chia rõ ràng | **GĐ 1 + GĐ 2** | `profitability.py`, mở rộng `/api/v1/products/*`, `sales_order_items` cost/profit, bảng `/products` tách cột & lọc biên lãi | Mọi sản phẩm/đơn hàng/báo cáo tách rõ `Giá gốc` · `Giá bán` · `Lãi gộp` · `Biên lãi %`; cảnh báo giá bán < giá gốc; ẩn giá gốc với `branch_staff`; đối soát làm tròn `Decimal` VND chính xác `1 ₫`. |
| **YC3:** Admin tạo tài khoản & phân chia chi nhánh; tài khoản chi nhánh toàn quyền chi nhánh mình nhưng không giống admin hệ thống | **GĐ 3** | Role `branch_manager` & `branch_staff`, form 1 bước tạo tài khoản + gán chi nhánh, 4 nghiệp vụ đặc thù chi nhánh, khóa cứng `UserLocationScope` | `branch_manager` toàn quyền vận hành/phân tích/AI/quản lý nhân viên trong đúng chi nhánh mình; mọi thử nghiệm truy cập chi nhánh khác hoặc cấu hình hệ thống trả `403` (0 lỗ hổng Red-Team). |
| **YC4:** Tổng hợp báo cáo từ các chi nhánh & nhúng AI trực tiếp phân tích xu hướng | **GĐ 4** | Báo cáo `multi_branch_consolidated` & `branch_profitability`, Excel đa sheet, `EmbeddedReportAiPanel` + `/ai/report-trend-analysis` | Xem/xuất báo cáo đa chi nhánh kèm Doanh thu – Giá vốn – Lợi nhuận – Tăng trưởng; AI phân tích xu hướng ngay trong `/reports` đạt `VERIFIED_GROUNDED` và đính kèm được vào bản in PDF. |
| **YC5:** AI phân tích sức khỏe doanh nghiệp | **GĐ 5** | Module `app/modules/health/`, điểm sức khỏe 6 trụ cột `0–100`, AI Diagnosis + Radar chart + Branch Health Scorecard | Tính điểm 6 trụ cột < `300ms` (`0` LLM); AI chẩn đoán sức khỏe toàn chuỗi & từng chi nhánh có dẫn chứng `[C1]..[Cn]`, kế hoạch hành động 7–30 ngày, không bịa số. |
| **YC6:** AI len lỏi từng ngóc ngách phân tích trực tiếp tại trang khi có data | **GĐ 6** | `POST /api/v1/ai/contextual-insight`, 11 `PageContextCollector`, `PageAiInsightBar`, `ContextualAiDrawer`, `InlineEntityAiButton` | Phủ 11 trang có dữ liệu; tự ẩn/chặn gọi LLM khi `has_data=false`; `0` lượt gọi LLM thụ động khi mở trang; cache SHA-256 giảm độ trễ lặp; tuân thủ 100% RBAC & cô lập chi nhánh. |
| **YC7:** Thiết kế lại trang Dashboard với tính năng & bộ lọc hợp lý | **GĐ 7 + GĐ 8** | Kiến trúc `/dashboard` modular mới (`DESIGN.md` Retail Signal), Smart Filter Bar, 6 KPI Tài chính–Vận hành, Bảng so sánh chi nhánh, Biểu đồ Doanh thu–Lợi nhuận–Dự báo | KPI hiện < `1.0s`; `<= 14` API calls trang chủ Admin; `0px` tràn ngang trên 6 viewport (`1920..375` + zoom `200%`); 0 lỗi console/4xx/5xx cho cả 5 vai trò. |

---

### 0.3. Nguyên tắc Kỷ luật Bắt buộc (Áp dụng cho mọi Giai đoạn)

1. **Bảo vệ tuyệt đối dịch vụ sống & cổng chuẩn:**
   - **TUYỆT ĐỐI KHÔNG tắt hoặc khởi động lại tiến trình `9router` tại `http://localhost:20128/`.**
   - Giao diện bàn giao duy nhất: `http://127.0.0.1:3000`; Backend FastAPI duy nhất: `http://127.0.0.1:8000` (không tạo thêm Backend Node.js/NestJS/Express).
2. **Tuân thủ Modular Monolith & Mobile Parity:**
   - Mọi endpoint nghiệp vụ đặt dưới `/api/v1/...`, có Pydantic `extra="forbid"` strict schema, OpenAPI tự động, Bearer token độc lập cookie trình duyệt để `apps/mobile/` dùng chung được.
   - Mọi endpoint mới phải được đăng ký tường minh trong Same-Origin Next.js BFF allowlist (`apps/web/src/lib/auth/bff.ts`).
3. **Trung thực dữ liệu & Không giả mạo AI (`AGENTS.md` §6):**
   - Không hiển thị từ “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic”, “mock” trên UI sản phẩm; giữ nguyên `data_classification` chính xác trong API metadata/lineage/AI context/tài liệu.
   - Không gán giá vốn `NULL` thành `0 ₫`; tách rõ `Lợi nhuận gộp trước chi phí vận hành` (không gọi là lợi nhuận ròng); ghi rõ nguồn giá vốn (`Giá vốn bình quân thực tế` vs `Giá gốc tham chiếu danh mục`).
   - **0 lượt gọi LLM thụ động (`passivePaidAiCalls == 0`)**: mọi cuộc gọi Gemini chỉ kích hoạt khi người dùng chủ động bấm nút/gửi câu hỏi, luôn đi qua `EvidenceLedger` + `verifier.py` (`VERIFIED_GROUNDED`) + LLMOps quota/trace/cache.
4. **Tính tương thích ngược & An toàn CSDL:**
   - Mọi migration mới (`20261214_0045` .. `20261216_0047`) phải hỗ trợ cả `upgrade` lẫn `downgrade` sạch sẽ và cập nhật `EXPECTED_ALEMBIC_HEAD`, bảo toàn nguyên vẹn dữ liệu canonical & 390 bài `pytest` hiện hữu.
   - Không sửa file Bronze lịch sử; luôn xây dựng Gold theo phiên bản bất biến (`versions/<gold_run_id>/`) và đổi con trỏ manifest nguyên tử.
5. **Cổng nghiệm thu bắt buộc:** Không tự chuyển sang giai đoạn sau nếu Gate kiểm thử của giai đoạn hiện tại chưa thực sự chạy và `PASS` sau lần sửa cuối cùng.

---

## PHẦN 1 — KIẾN TRÚC TỔNG THỂ MỤC TIÊU

### 1.1. Sơ đồ Kiến trúc Đa Chi nhánh · Lợi nhuận · Sức khỏe Doanh nghiệp · Contextual AI

```mermaid
flowchart TD
    subgraph UI["Web App Next.js :3000 — Retail Signal (Tiếng Việt)"]
        U_DASH["/dashboard\nDual-Mode: Toàn chuỗi ↔ 1 Chi nhánh\nSmart Filter Bar + 6 KPI + So sánh CN"]
        U_PROD["/products\nGiá gốc · Giá bán · Lãi gộp · Biên lãi %"]
        U_REP["/reports\nTổng hợp Đa Chi nhánh\n+ Embedded AI Phân tích Xu hướng"]
        U_HEALTH["Sức khỏe Doanh nghiệp\n6 Trụ cột 0-100 + Radar + AI Chẩn đoán"]
        U_OPS_BR["Nghiệp vụ Chi nhánh\nChốt sổ ngày · Đề xuất 2 cấp · NV Chi nhánh"]
        U_CTX["Pervasive Contextual AI Layer\nPageAiInsightBar + ContextualAiDrawer\n(Phủ 11 trang có data · 0 LLM thụ động)"]
    end

    subgraph BFF["Next.js Same-Origin BFF (/api/v1/[...path])"]
        BFF_GUARD["HttpOnly Session Cookie -> Bearer Token\nOrigin Check + Allowlist + Binary Stream"]
    end

    subgraph API["FastAPI Modular Monolith :8000 (/api/v1)"]
        AUTH_SCOPE["Auth RBAC + Row-Level Branch Guard\nadmin | branch_manager | branch_staff | analyst | viewer"]
        MOD_BRANCH["Organization & Branch Ops\nLocations · Memberships · Daily Closing · Requests"]
        MOD_PROFIT["Products & Profitability Engine\nCost · Price · Margin Band · WAC vs Catalog Cost"]
        MOD_ANALYTICS["Analytics & Multi-Branch Reports\nDashboard Overview · Consolidated XLSX/CSV/PDF"]
        MOD_HEALTH["Business Health Engine (6 Pillars)\nDeterministic Score 0-100 + Branch Scorecard"]
        MOD_AI["Unified Grounded AI Layer\nPageContextCollectors (11) · Report Trend AI\nHealth Diagnosis AI · EvidenceLedger · Verifier"]
    end

    subgraph DATA["Tầng Dữ Liệu Tách Biệt"]
        PG[("PostgreSQL 18 (OLTP)\nauth_users · org_locations · sales_orders(location_id)\nsales_order_items(cost/profit) · products\nbranch_daily_closings · branch_operational_requests\nbusiness_health_snapshots")]
        LAKE[("Medallion Lakehouse (DuckDB + Parquet)\nBronze -> Silver(+location,+cost)\nGold: daily_revenue · product_performance\n+ branch_daily_revenue · branch_summary")]
        ML["Python ML (Scikit-learn)\nForecast H=7/14/30 (Toàn chuỗi & Chi nhánh)"]
        LLM["Gemini AI qua 9router\nhttp://localhost:20128/v1\n(Được bảo vệ nguyên trạng 100%)"]
    end

    UI --> BFF --> AUTH_SCOPE
    AUTH_SCOPE --> MOD_BRANCH & MOD_PROFIT & MOD_ANALYTICS & MOD_HEALTH & MOD_AI
    MOD_BRANCH & MOD_PROFIT --> PG
    MOD_ANALYTICS --> LAKE & PG
    MOD_HEALTH --> LAKE & PG & ML
    MOD_AI --> MOD_ANALYTICS & MOD_PROFIT & MOD_HEALTH & ML
    MOD_AI --> LLM
    PG -. "SalesImportWorker (Snapshot REPEATABLE READ)" .-> LAKE
```

### 1.2. Kiến trúc Phân quyền 3 Tầng & Cô lập Dữ liệu Theo Chi nhánh

```mermaid
flowchart LR
    ADMIN["System Admin (admin)\nMode: ALL_LOCATIONS\nToàn chuỗi + Quản trị hệ thống"]
    BM1["Quản lý Chi nhánh A\n(branch_manager · SCOPED -> CN_A)\nToàn quyền trong CN_A"]
    BM2["Quản lý Chi nhánh B\n(branch_manager · SCOPED -> CN_B)\nToàn quyền trong CN_B"]
    BS1["Nhân viên Chi nhánh A\n(branch_staff · SCOPED -> CN_A)\nBán hàng/Kho · Ẩn giá gốc"]

    ADMIN -->|"Tạo tài khoản & gán CN trong 1 bước"| BM1 & BM2
    ADMIN -->|"Phê duyệt đề xuất 2 cấp & Đối soát chốt sổ"| OPS_ALL["Toàn chuỗi (CN_A + CN_B + Kho)\n/organization · /ops · /audit · /settings"]
    BM1 -->|"Quản lý nhân viên thuộc CN_A"| BS1
    BM1 -->|"Toàn quyền dữ liệu, lợi nhuận, AI, chốt sổ"| DATA_A["Phạm vi dữ liệu CN_A"]
    BM2 -->|"Toàn quyền dữ liệu, lợi nhuận, AI, chốt sổ"| DATA_B["Phạm vi dữ liệu CN_B"]
    BM1 -. "403 LOCATION_ACCESS_DENIED" .-x DATA_B
    BM2 -. "403 LOCATION_ACCESS_DENIED" .-x DATA_A
    BM1 -. "403 ROLE_PERMISSION_DENIED" .-x OPS_ALL
```

### 1.3. Tổng hợp Lược đồ Migrations PostgreSQL Dự kiến (Alembic `0045` → `0047`)

| Migration ID | Phạm vi thay đổi CSDL (PostgreSQL 18, chuẩn 3NF, hỗ trợ `downgrade`) | Bảng / Cột chính |
|---|---|---|
| **`20261214_0045`** | Gắn định danh chi nhánh & thông tin giá vốn/lợi nhuận lên đơn bán lịch sử và cấu hình chỉ tiêu chi nhánh | • `sales_orders`: thêm `location_id` (FK → `org_locations.id`, nullable + index `(source_namespace, location_id, order_date)`), `branch_attribution_basis` (`EXPLICIT_ORDER`, `OPERATIONAL_POS`, `CHANNEL_MAPPING`, `HISTORICAL_SYNTHETIC_SPLIT`, `UNMAPPED`).<br>• `sales_order_items`: thêm `unit_cost_snapshot NUMERIC(18,2)`, `line_cogs NUMERIC(18,0)`, `line_gross_profit NUMERIC(18,0)`, `cost_basis_source VARCHAR(32)` (`VERIFIED_LEDGER_WAC`, `CATALOG_REFERENCE_COST`, `UNVERIFIED_MISSING_COST`).<br>• `sales_import_batches`: thêm `default_location_id` (FK → `org_locations.id`). |
| **`20261215_0046`** | Mở rộng RBAC đa chi nhánh & 3 bảng nghiệp vụ đặc thù chi nhánh | • `auth_users`: mở rộng `ck_auth_users_valid_role` thành `('admin', 'manager', 'branch_manager', 'branch_staff', 'analyst', 'viewer')`; thêm `ck_auth_users_branch_roles_scoped` buộc `branch_manager`/`branch_staff` luôn `location_access_mode = 'SCOPED'`.<br>• Tạo bảng `branch_daily_closings` (chốt sổ doanh thu–giá vốn–lợi nhuận–trả hàng cuối ngày theo `(source_namespace, location_id, closing_date)`).<br>• Tạo bảng `branch_operational_requests` (đề xuất nhập hàng / điều chuyển / đổi giá bán cục bộ từ chi nhánh gửi Admin duyệt).<br>• Tạo bảng `branch_price_overrides` (giá bán cục bộ theo chi nhánh sau khi được duyệt, bảo toàn giá gốc chuẩn toàn chuỗi). |
| **`20261216_0047`** | Lưu lịch sử điểm Sức khỏe Doanh nghiệp & Nhật ký Contextual AI theo trang | • Tạo bảng `business_health_snapshots` (lưu ảnh chụp điểm 6 trụ cột `0–100` theo `(source_namespace, location_id_or_chain, as_of_date, period_window)` để theo dõi xu hướng tăng/giảm sức khỏe qua thời gian).<br>• Mở rộng `ai_request_traces.surface` hỗ trợ thêm `'REPORT_TREND_AI'`, `'BUSINESS_HEALTH_AI'`, `'CONTEXTUAL_PAGE_AI'` để LLMOps đo chi phí/độ trễ từng điểm chạm AI chính xác. |

---

## PHẦN 2 — KỊCH BẢN THỰC THI CHI TIẾT THEO TỪNG GIAI ĐOẠN

---

### GIAI ĐOẠN 0 — Đóng Băng Baseline, Sao Lưu & Chốt Quy Ước Nghiệp Vụ

**Mục tiêu:** Bảo đảm mọi thay đổi ở GĐ 1–8 có điểm hoàn nguyên tuyệt đối an toàn, không chạm `9router :20128`, và chốt rõ mọi giả định nghiệp vụ trước khi code.

#### 0.1. Danh sách công việc cụ thể
1. **Sao lưu PostgreSQL & hiện trạng mã nguồn trước thay đổi:**
   - Xuất `pg_dump` CSDL `retail_decision_ai` sang `tmp/backups/retail_decision_ai_pre_v5_<YYYYMMDD>.dump`.
   - Kiểm tra trạng thái sống của `9router` (`http://localhost:20128/v1/models` — chỉ đọc, không khởi động lại), PostgreSQL (`alembic_version = 20261128_0044`, `208` bảng), FastAPI `:8000` và Web `:3000`.
2. **Ghi nhận quy ước nghiệp vụ vào `docs/UNCONFIRMED_REQUIREMENTS.md` & `docs/DECISIONS.md`:**
   - **ADR-V5-01 (Phân bổ chi nhánh dữ liệu lịch sử tổng hợp):** Dữ liệu `student_retail_v2_1` hiện có `41.136` đơn chỉ ghi `channel` (`Tại cửa hàng`, `Trực tuyến`, `Giao hàng`) chưa có cột chi nhánh gốc. Để hệ thống vận hành đầy đủ tính năng đa chi nhánh trên dữ liệu tổng hợp `DEMO_SYNTHETIC_DATA` mà vẫn trung thực tuyệt đối:
     - Gắn thuộc tính `branch_attribution_basis = 'HISTORICAL_SYNTHETIC_SPLIT'` cho các đơn lịch sử được phân bổ tất định (deterministic hash theo `order_id` + tỷ trọng theo chi nhánh/kênh, ví dụ: `Tại cửa hàng` phân bổ vào `Cửa hàng An Bình` & `Cửa hàng Bình Minh`; `Trực tuyến` / `Giao hàng` phân bổ vào đơn vị `Kênh Trực tuyến & Giao hàng` hoặc chi nhánh phụ trách đơn), bảo đảm **tổng doanh thu & số đơn khớp `0 ₫`**, không thay đổi bất kỳ giá trị đơn hàng nào, và giữ nguyên `data_classification = 'DEMO_SYNTHETIC_DATA'`.
     - Toàn bộ đơn nhập mới (`CSV/XLSX` có cột `branch_code`) và đơn bán vận hành tại quầy (`operational_sale_orders`) dùng `branch_attribution_basis = 'EXPLICIT_ORDER'` hoặc `'OPERATIONAL_POS'`.
   - **ADR-V5-02 (Nguồn giá vốn & Định nghĩa Lợi nhuận gộp):**
     - Ưu tiên bậc 1: `VERIFIED_LEDGER_WAC` (giá vốn bình quân gia quyền từ `sale_line_cost_snapshots` của `FINANCE-31`).
     - Ưu tiên bậc 2: `CATALOG_REFERENCE_COST` (giá gốc `products.cost_price` khi giao dịch lịch sử chưa qua sổ kho nhập hàng).
     - Khi cả 2 đều trống: giữ `NULL` (`UNVERIFIED_MISSING_COST`), **tuyệt đối không gán bằng 0**.
     - Mọi UI & AI ghi rõ: **Lợi nhuận gộp** (trước chi phí mặt bằng, lương, điện nước, thuế) kèm tỷ lệ `% độ phủ giá gốc`.
   - **ADR-V5-03 (Trọng số 6 trụ cột Sức khỏe Doanh nghiệp `health-v1.0`):** Công bố rõ công thức trọng số `20% / 25% / 20% / 15% / 10% / 10%` là chuẩn tham chiếu vận hành bán lẻ của hệ thống (có thể điều chỉnh khi doanh nghiệp thật phê duyệt).

#### 0.2. Cổng kiểm chứng Giai đoạn 0 (Gate 0)
- Tệp backup `.dump` tồn tại và kiểm tra `pg_restore --list` đọc thành công.
- `git status` sạch; `9router :20128` hoạt động bình thường.
- Cập nhật `docs/UNCONFIRMED_REQUIREMENTS.md` & `docs/DECISIONS.md`.

---

### GIAI ĐOẠN 1 — Nền Tảng Dữ Liệu Đa Chi Nhánh (Branch-First Sales & Gold Lakehouse)

**Mục tiêu:** Đưa **Chi nhánh (`location_id`)** và **Giá vốn/Lợi nhuận dòng hàng** thành công dân hạng nhất xuyên suốt từ PostgreSQL → CSV/XLSX Import → Bronze → Silver → Gold Parquet → DuckDB API, chấm dứt trạng thái `0,0% Chưa áp dụng` ở `BranchPerformance`.

#### 1.1. Thay đổi CSDL & Migration (`20261214_0045`)
- **File mới:** `services/api/migrations/versions/20261214_0045_branch_sales_and_profit_columns.py`
- **Cập nhật model:**
  - `services/api/app/modules/sales/models.py`:
    - `SalesOrder`: thêm `location_id: Mapped[int | None]` (FK `org_locations.id`, `ondelete="RESTRICT"`), `branch_attribution_basis: Mapped[str]` (`DEFAULT 'UNMAPPED'`, `CheckConstraint` cho 5 giá trị chuẩn). Index `ix_sales_orders_ns_loc_date (source_namespace, location_id, order_date)`.
    - `SalesOrderItem`: thêm `unit_cost_snapshot: Mapped[Decimal | None]` (`Numeric(18, 2)`), `line_cogs: Mapped[Decimal | None]` (`Numeric(18, 0)`), `line_gross_profit: Mapped[Decimal | None]` (`Numeric(18, 0)`), `cost_basis_source: Mapped[str]` (`DEFAULT 'UNVERIFIED_MISSING_COST'`).
    - `SalesImportBatch`: thêm `default_location_id: Mapped[int | None]` (FK `org_locations.id`).
  - `services/api/app/db/schema_version.py` (hoặc nơi định nghĩa `EXPECTED_ALEMBIC_HEAD`): nâng lên `"20261214_0045"`.
- **Script backfill tất định & idempotent:** `services/api/app/modules/organization/backfill_branch_profit.py` (CLI chạy tường minh, không chạy ngầm trong HTTP request):
  1. Đảm bảo trong `student_retail_v2_1` có đủ các đơn vị bán hàng thực tế rõ ràng (tách rõ `STORE`: `Cửa hàng An Bình`, `Cửa hàng Bình Minh`, bổ sung đơn vị `Kênh Trực tuyến & Giao hàng` kiểu `ONLINE` để tách biệt với `Kho trung tâm` kiểu `WAREHOUSE`).
  2. Gán `location_id` cho các đơn `sales_orders` đang `NULL` theo quy tắc tất định (deterministic, tái lập 100%) theo từng namespace; **kiểm tra bất biến**: `SUM(total_revenue)` và `COUNT(*)` trước và sau backfill lệch đúng `0 ₫` / `0` đơn.
  3. Snapshot `unit_cost_snapshot` từ `products.cost_price` cho các dòng `sales_order_items` chưa có giá vốn thực tế từ `sale_line_cost_snapshots`, tính `line_cogs = round(unit_cost * quantity)` và `line_gross_profit = line_revenue - line_cogs`, gắn `cost_basis_source = 'CATALOG_REFERENCE_COST'` (dòng đã có `SaleLineCostSnapshot` gắn `'VERIFIED_LEDGER_WAC'`).
  4. Kích hoạt `SalesImportWorker` (`PUBLISH_ONLY`) tái xuất bản Gold snapshot phiên bản mới bất biến kèm kiểm SHA-256.

#### 1.2. Nâng cấp Import CSV/XLSX & Đơn bán Vận hành
- **File sửa:** `services/api/app/modules/sales/parser.py`, `services/api/app/modules/sales/service.py`, `services/api/app/modules/sales/operational_service.py`, `services/api/app/modules/sales/worker.py`.
- **Nghiệp vụ chi tiết:**
  - `parser.py` chấp nhận cột tùy chọn `branch_code` / `location_code` / `chi_nhanh` trong CSV/XLSX.
  - Nếu người nhập là tài khoản `SCOPED` (ví dụ `branch_manager`):
    - Nếu file không có cột chi nhánh → tự động gán `default_location_id` = chi nhánh duy nhất của tài khoản đó.
    - Nếu file chứa `branch_code` thuộc chi nhánh khác → **chặn lỗi dòng (`CROSS_BRANCH_IMPORT_FORBIDDEN`)**, trả lỗi ngay ở bước preview, tuyệt đối không commit.
  - Khi tạo đơn bán vận hành (`operational_service.py`), `linked_sales_order` tự động ghi `location_id = op_order.location_id`, `branch_attribution_basis = 'OPERATIONAL_POS'` và đẩy `unit_cost_snapshot`/`line_cogs`/`line_gross_profit` sang `sales_order_items`.
  - Khi `SalesImportWorker` xuất snapshot từ PostgreSQL ra Bronze CSV để chạy Silver → Gold, bổ sung các cột `location_id`, `location_code`, `location_name`, `location_type`, `unit_cost`, `line_cogs`, `line_gross_profit`, `cost_basis_source`.

#### 1.3. Nâng cấp Medallion Pipeline (Silver & Gold Parquet)
- **File sửa:**
  - `services/api/app/data_pipeline/validation/rules.py`
  - `services/api/app/data_pipeline/transformation/silver.py`
  - `services/api/app/data_pipeline/aggregation/gold.py`
  - `services/api/app/data_pipeline/gold_manifest.py`
- **Chi tiết thiết kế:**
  - `SILVER_VALID_SCHEMA` mở rộng backward-compatible thêm các cột nullable: `location_id` (string — `org_locations.public_id`), `location_code` (string), `location_name` (string), `unit_cost` (`decimal128(18,2)`), `line_cogs` (`int64`), `line_gross_profit` (`int64`), `cost_basis_source` (string).
  - `gold.py` giữ nguyên 5 tệp Gold cũ (`daily_revenue`, `product_performance`, `category_performance`, `sales_summary`, `forecasting_dataset`) có bổ sung cột lợi nhuận (`total_cogs`, `total_gross_profit`, `cost_covered_revenue`, `cost_coverage_pct`) **VÀ** sinh thêm 3 tệp Gold mới cho đa chi nhánh:
    1. `branch_summary.parquet`: tổng hợp theo từng `location_id` (`revenue`, `cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct`, `orders_count`, `units_sold`, `aov`, `share_of_revenue_pct`, `share_of_profit_pct`).
    2. `branch_daily_revenue.parquet`: chuỗi theo `(location_id, order_date)` phục vụ biểu đồ xu hướng & dự báo từng chi nhánh siêu nhanh (< 50ms qua DuckDB).
    3. `branch_product_performance.parquet`: hiệu suất từng sản phẩm tại từng chi nhánh (`revenue`, `cogs`, `gross_profit`, `quantity_sold`, `orders_count`).
  - `_verify_staged_gold_invariants` bổ sung kiểm tra bất biến mới:
    - `SUM(branch_summary.revenue) == sales_summary.total_revenue`
    - `SUM(branch_summary.gross_profit) == sales_summary.total_gross_profit`
    - `SUM(branch_daily_revenue.revenue) == sales_summary.total_revenue`

#### 1.4. Nâng cấp API Truy vấn Đa Chi nhánh & Đối soát
- **File sửa:**
  - `services/api/app/modules/analytics/repository.py` (lọc trực tiếp theo `location_id` trên Silver/Gold Parquet thay vì chỉ phụ thuộc `legacy_channel`!)
  - `services/api/app/modules/organization/service.py` (`compute_branch_performance` ưu tiên đọc `location_id` trực tiếp từ Gold/Silver, fallback sang `org_channel_location_mappings` cho snapshot v1 cũ; trả thêm `cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct`, `growth_pct`, `profit_share_pct`, `aov`).
  - `services/api/app/modules/metrics/service.py` & `registry.py` (bổ sung chỉ số chuẩn: `total_cogs`, `gross_profit`, `gross_margin_pct`, `cost_coverage_pct` vào Semantic Metric Engine!).
  - `services/api/app/modules/analytics/dashboard_router.py`: bổ sung endpoint gộp tốc độ cao **`GET /api/v1/dashboard/branch-overview`** trả toàn bộ bức tranh **Tổng thể chuỗi + Danh sách từng chi nhánh + Tỷ trọng + Tăng trưởng kỳ trước** trong 1 request duy nhất!
- **BFF Allowlist:** Mở `GET /api/v1/dashboard/branch-overview` trong `apps/web/src/lib/auth/bff.ts`.

#### 1.5. Cổng kiểm chứng Giai đoạn 1 (Gate 1)
- `pytest` chuyên biệt `test_branch_sales_and_gold_v5.py`:
  - Kiểm migration `upgrade -> downgrade -> upgrade` trên schema test cô lập.
  - Kiểm đối soát `PostgreSQL == DuckDB Gold == API /dashboard/branch-overview` sai lệch `0 ₫`.
  - Kiểm lọc `location_id` trên `/analytics/overview`, `/metrics/query`, `/dashboard/branch-overview`, `/recommendations/overview`.
  - Kiểm toàn bộ `390+` pytest hiện hữu không hồi quy.

---

### GIAI ĐOẠN 2 — Sản Phẩm Giá Gốc · Giá Bán · Lợi Nhuận Phân Chia Rõ Ràng

**Mục tiêu:** Mọi màn hình liên quan đến sản phẩm, đơn bán và phân tích đều hiển thị rạch ròi **Giá gốc (`cost_price`) → Giá bán (`selling_price`) → Lãi gộp/đơn vị → Biên lợi nhuận (%) → Nhóm biên lãi**, hỗ trợ lọc/sắp xếp theo lợi nhuận, cảnh báo bán dưới giá vốn, và phân tách quyền xem giá gốc.

#### 2.1. Công thức Tài chính Dùng Chung (Single Source of Truth)
- **File mới:** `services/api/app/modules/products/profitability.py`
- **Quy tắc chuẩn xác `Decimal` (không dùng float gây sai số làm tròn):**
  - `unit_profit = selling_price - cost_price` (nếu thiếu 1 trong 2 → `None`, **không giả định 0**).
  - `gross_margin_pct = ((selling_price - cost_price) / selling_price) * 100` (làm tròn 2 chữ số thập phân; nếu `selling_price == 0` → `None`).
  - `markup_pct = ((selling_price - cost_price) / cost_price) * 100` (nếu `cost_price == 0` → `None`).
  - Phân nhóm biên lợi nhuận (`MarginBand`):
    - `LOSS`: `unit_profit < 0` (*Bán dưới giá gốc — Cảnh báo đỏ*)
    - `LOW_MARGIN`: `0% <= gross_margin_pct < 15%` (*Biên mỏng — Cảnh báo vàng*)
    - `HEALTHY_MARGIN`: `15% <= gross_margin_pct < 30%` (*Biên ổn định — Trung tính/Xanh dương*)
    - `HIGH_MARGIN`: `gross_margin_pct >= 30%` (*Biên cao — Xanh lá*)
    - `MISSING_COST`: `cost_price IS NULL` hoặc `selling_price IS NULL` (*Thiếu thông tin giá*)
  - Bổ sung `AttentionReason` mới trong `products/schemas.py`: `"SELLING_BELOW_COST"` và `"LOW_MARGIN_ALERT"`.

#### 2.2. Nâng cấp Backend Module `products` & `analytics`
- **File sửa:**
  - `services/api/app/modules/products/schemas.py`
  - `services/api/app/modules/products/service.py`
  - `services/api/app/modules/products/router.py`
- **Mở rộng API `/api/v1/products` & `/api/v1/products/{id}`:**
  - Bổ sung các trường tính sẵn từ server vào `ProductSummaryItem` & `ProductDetailResponse`:
    - `cost_price`, `selling_price`, `effective_branch_selling_price` (nếu có override theo chi nhánh đang chọn), `unit_profit`, `gross_margin_pct`, `markup_pct`, `margin_band`, `period_revenue`, `period_cogs`, `period_gross_profit`, `cost_basis_source`.
  - Bổ sung `CatalogSummaryMetrics` ở đầu danh sách sản phẩm:
    - `products_with_full_pricing_count`, `average_gross_margin_pct`, `loss_making_products_count`, `low_margin_products_count`, `high_margin_products_count`, `total_inventory_cost_value`, `total_inventory_retail_value`, `potential_inventory_gross_profit`.
  - Bổ sung query params lọc & sắp xếp mới:
    - `margin_band`: `ALL | LOSS | LOW_MARGIN | HEALTHY_MARGIN | HIGH_MARGIN | MISSING_COST`
    - `location_id`: lọc doanh thu/lợi nhuận & tồn kho theo đúng chi nhánh đang chọn (tự động clamp với tài khoản `SCOPED`!)
    - `sort`: bổ sung `margin_desc`, `margin_asc`, `unit_profit_desc`, `period_profit_desc`.
  - **Bảo mật ẩn giá gốc theo quyền (`finance:view_cost`):**
    - Nếu `current_user` không có quyền `finance:view_cost` (ví dụ `branch_staff` / thu ngân): Backend chủ động gán `cost_price = None`, `unit_profit = None`, `gross_margin_pct = None`, `markup_pct = None`, `period_cogs = None`, `period_gross_profit = None`, `cost_visibility = "RESTRICTED"` — không trả dữ liệu giá vốn qua mạng (không chỉ ẩn bằng CSS!).

#### 2.3. Nâng cấp Giao diện `/products` (Tách bạch Giá gốc – Giá bán – Lợi nhuận)
- **File sửa:**
  - `apps/web/src/components/products/products-view.tsx`
  - `apps/web/src/components/products/product-form-modal.tsx`
  - `apps/web/src/components/products/product-detail-drawer.tsx`
  - `apps/web/src/components/products/product-helpers.ts`
  - `apps/web/src/types/products.ts`
- **Cải tiến UI/UX cụ thể:**
  1. **Dải 4 thẻ tổng hợp đầu trang `/products`:**
     - `Tổng sản phẩm & Tồn khả dụng`
     - `Giá trị tồn theo Giá gốc` (chỉ hiện với người có `finance:view_cost`)
     - `Giá trị tồn theo Giá bán`
     - `Biên lợi nhuận gộp TB & Cảnh báo` (hiển thị ngay số SKU bán lỗ / biên mỏng, bấm vào để lọc tức thì!).
  2. **Bảng sản phẩm chia cụm cột rõ ràng (Desktop + Card Mobile):**
     - Cụm định danh: `Sản phẩm & Mã SKU` · `Danh mục`
     - Cụm giá & lợi nhuận (tô nền nhạt phân nhóm trực quan): **`Giá gốc`** · **`Giá bán`** · **`Lãi gộp / SP`** · **`Biên lãi %`** (kèm pill màu chuẩn WCAG AA: Đỏ bán lỗ, Vàng biên mỏng, Xanh biên cao)
     - Cụm hiệu quả: `Tồn kho` · `Doanh thu kỳ` · `Lợi nhuận gộp kỳ`
  3. **Form Thêm/Sửa sản phẩm (`ProductFormModal`):**
     - Đặt 2 ô **`Giá gốc (VND)`** và **`Giá bán (VND)`** cạnh nhau kèm **Hộp tính nhẩm Lợi nhuận Live** ở ngay bên dưới:
       - Tự động tính `Lãi gộp/SP`, `Biên lợi nhuận %`, `Tỷ lệ lãi trên giá gốc %` ngay khi người dùng gõ.
       - Nếu `Giá bán < Giá gốc`: hiện banner cảnh báo đỏ *"Giá bán đang thấp hơn giá gốc — sản phẩm sẽ bị lỗ X ₫/đơn vị"* và yêu cầu tích xác nhận chủ đích trước khi lưu.
  4. **Ngăn kéo Chi tiết Sản phẩm (`ProductDetailDrawer`):**
     - Thêm thẻ **Phân tích Cấu trúc Giá & Lợi nhuận** (thanh tỷ lệ `Giá gốc %` vs `Lãi gộp %` trên giá bán), đối chiếu `Giá gốc danh mục` vs `Giá vốn nhập bình quân thực tế (WAC)` và lịch sử thay đổi giá.
     - Nút phân tích nhanh theo sản phẩm (để nối thẳng với Contextual AI ở Giai đoạn 6).

#### 2.4. Cổng kiểm chứng Giai đoạn 2 (Gate 2)
- `pytest` (`test_product_profitability_v5.py`): kiểm tra chính xác làm tròn `Decimal`, trường hợp `cost_price=None`, `selling_price < cost_price`, lọc `margin_band`, sắp xếp lợi nhuận, và **kiểm tra ẩn sạch `cost_price`/`gross_profit` trong JSON response khi gọi bằng `branch_staff`**.
- Web unit tests (`product-helpers.test.mjs`) + `lint` + `typecheck` + `next build`.

---

### GIAI ĐOẠN 3 — Tài Khoản & Phân Quyền Chi Nhánh + Nghiệp Vụ Đặc Thù Chi Nhánh

**Mục tiêu:** Thiết kế hệ thống phân quyền đa chi nhánh **chuẩn chuỗi bán lẻ thực tế** — Admin tạo tài khoản và gán chi nhánh trong 1 thao tác; tài khoản chi nhánh có toàn quyền vận hành & phân tích trong chi nhánh mình nhưng **tuyệt đối không giống Admin hệ thống** và bị cô lập chặt chẽ khỏi mọi chi nhánh khác.

#### 3.1. Ma trận Vai trò & Quyền Hạn Mới (Chi tiết từng nhóm quyền)

| Nhóm chức năng / Quyền | **Quản trị Hệ thống** (`admin`) | **Quản lý Chi nhánh** (`branch_manager`) | **Nhân viên Chi nhánh** (`branch_staff`) | **Chuyên viên Phân tích** (`analyst`) | **Người xem** (`viewer`) |
|---|---|---|---|---|---|
| **Phạm vi dữ liệu (`location_access_mode`)** | `ALL_LOCATIONS` (Toàn chuỗi + Từng CN) | **Khóa cứng `SCOPED`** (Đúng chi nhánh được gán) | **Khóa cứng `SCOPED`** (Đúng chi nhánh được gán) | `ALL_LOCATIONS` hoặc `SCOPED` (Admin chọn) | `ALL_LOCATIONS` hoặc `SCOPED` (Admin chọn) |
| **Dashboard** | Toàn chuỗi + So sánh mọi CN + Từng CN | **Chỉ chi nhánh mình** (toàn bộ KPI, lợi nhuận, sức khỏe, chốt sổ) | Chỉ số bán hàng & tồn kho chi nhánh mình *(ẩn lợi nhuận)* | Theo phạm vi được gán | Theo phạm vi được gán |
| **Giá gốc & Lợi nhuận (`finance:view_cost`)** | Toàn chuỗi & từng chi nhánh | **Chỉ chi nhánh mình** (Xem giá gốc, lãi gộp, biên lãi, trả hàng) | **BỊ ẨN** (chỉ thấy giá bán & tồn kho) | Xem theo phạm vi | Chỉ xem tổng quan doanh thu *(ẩn giá gốc)* |
| **Bán hàng & Nhập liệu (`/sales`)** | Toàn chuỗi | **Toàn quyền chi nhánh mình** (Tạo đơn POS, nhập CSV/XLSX gắn CN mình, xử lý trả hàng) | Tạo đơn POS, lập phiếu trả hàng nháp tại CN mình | Chỉ xem | Không truy cập |
| **Sản phẩm & Tồn kho (`/products`, `/inventory`)** | Thêm/sửa/ngừng bán toàn chuỗi, sửa giá gốc chuẩn, điều chuyển mọi kho | **Toàn quyền tồn kho CN mình** (kiểm kê, điều chỉnh tồn, nhận hàng chuyển kho/PO); gửi **Đề xuất đổi giá bán CN** | Xem danh mục/giá bán, lập phiếu kiểm kê nháp | Chỉ xem | Chỉ xem danh mục/tồn |
| **Nghiệp vụ đặc thù Chi nhánh (MỚI)** | • Phê duyệt **Đề xuất 2 cấp** từ các CN<br>• Đối soát **Bảng Chốt sổ cuối ngày** toàn chuỗi<br>• Giao chỉ tiêu doanh thu/lợi nhuận từng CN | • **Chốt sổ doanh thu–lợi nhuận cuối ngày** & gửi Tổng công ty<br>• **Lập đề xuất nhập hàng / xin chuyển kho / đổi giá CN**<br>• **Quản lý nhân viên (`branch_staff`) thuộc CN mình** | • Xem trạng thái chốt sổ ca/ngày tại CN mình<br>• Lập yêu cầu bổ sung hàng nháp | Xem lịch sử chốt sổ & tiến độ chỉ tiêu | Không |
| **Báo cáo & Xuất tệp (`/reports`)** | Báo cáo tổng hợp đa chi nhánh + từng CN + xuất Excel/CSV/PDF | **Báo cáo đầy đủ chi nhánh mình** + AI xu hướng chi nhánh mình + xuất Excel/CSV/PDF | Không xuất dữ liệu hàng loạt | Xem & xuất theo phạm vi | Xem hạn chế |
| **Dự báo, Cảnh báo, Quyết định & AI** | Toàn chuỗi & từng CN; duyệt quyết định toàn chuỗi; quản trị LLMOps | **Toàn quyền chi nhánh mình**: Dự báo CN, xử lý cảnh báo/bất thường CN, **AI sức khỏe & AI ngữ cảnh mọi trang của CN mình** | Không dùng AI quản trị | Xem & dùng AI theo phạm vi | Không dùng AI |
| **Quản trị Hệ thống (`/organization`, `/ops`, `/audit`, `/settings` bảo mật)** | **ĐỘC QUYỀN:** Tạo/sửa chi nhánh, tạo `branch_manager`, gán phạm vi CN, Lakehouse/Jobs/Sources, Backup, Audit toàn hệ thống, SSO/MFA/ABAC, Gói SaaS | **BỊ CHẶN (`403`)** & ẩn hoàn toàn trên Sidebar *(chỉ vào `/settings` cho hồ sơ cá nhân + tab **Nhân viên chi nhánh tôi**)* | **BỊ CHẶN (`403`)** *(chỉ vào `/settings` đổi mật khẩu & phiên cá nhân)* | Chỉ xem Lakehouse/Data Quality theo quyền | **BỊ CHẶN (`403`)** |

> **Lưu ý tương thích ngược với vai trò `manager` cũ:** Giữ nguyên enum `'manager'` trong DB/tests cũ để không vỡ `390` pytest lịch sử; đồng thời khi một tài khoản `manager` được đặt `location_access_mode = 'SCOPED'`, áp dụng lớp guard tự động thu hẹp các quyền cấp hệ thống (`org:manage`, `sources:manage`, `jobs:manage`, `lakehouse:manage`, `assistant:manage`) để tránh leo thang đặc quyền. Khuyến nghị trên UI dùng rõ 2 vai trò mới **`Quản lý chi nhánh (branch_manager)`** và **`Nhân viên chi nhánh (branch_staff)`** cho vận hành chuỗi thực tế.

#### 3.2. Migration `20261215_0046` & Các Bảng Nghiệp Vụ Đặc Thù Chi Nhánh
- **File mới:** `services/api/migrations/versions/20261215_0046_branch_rbac_and_operations.py`
- **3 bảng nghiệp vụ mới trong `services/api/app/modules/organization/branch_ops_models.py`:**
  1. **`branch_daily_closings` (Chốt sổ cuối ngày chi nhánh):**
     - Khóa duy nhất: `(source_namespace, location_id, closing_date)`.
     - Trường số liệu tự tính từ hệ thống (chống sửa gian lận): `system_orders_count`, `system_gross_revenue_vnd`, `system_returns_amount_vnd`, `system_net_revenue_vnd`, `system_cogs_vnd`, `system_gross_profit_vnd`, `cost_coverage_pct`.
     - Trường Quản lý chi nhánh kê khai đối soát thực tế: `declared_cash_vnd`, `declared_transfer_vnd`, `variance_vnd` (`(cash + transfer) - net_revenue`), `variance_note`, `operational_notes`.
     - Trạng thái: `DRAFT` → `SUBMITTED` (chi nhánh gửi) → `VERIFIED` hoặc `DISCREPANCY_FLAGGED` (Admin đối soát xác nhận).
  2. **`branch_operational_requests` (Đề xuất vận hành 2 cấp từ Chi nhánh gửi Tổng công ty):**
     - `request_type`: `'REPLENISHMENT_REQUEST'` (xin nhập thêm hàng), `'STOCK_TRANSFER_REQUEST'` (xin điều chuyển từ Kho tổng/CN khác), `'LOCAL_PRICE_CHANGE'` (đề xuất giá bán cục bộ), `'STAFF_ACCOUNT_REQUEST'` (đề xuất mở rộng định mức nhân sự).
     - Payload JSON có schema kiểm chặt theo loại (kèm tính toán tự động tác động lên biên lợi nhuận nếu là đổi giá!), `estimated_value_vnd`, `reason_vi`.
     - Luồng trạng thái bất biến: `PENDING_APPROVAL` → `APPROVED` (tự sinh draft PO / StockTransfer / kích hoạt `branch_price_overrides` idempotent!) hoặc `REJECTED` (bắt buộc nhập lý do) hoặc `CANCELLED`.
  3. **`branch_price_overrides` (Giá bán cục bộ chi nhánh sau khi Admin phê duyệt):**
     - `(source_namespace, location_id, product_id, effective_from, effective_to, override_selling_price, approved_request_id, approved_by_user_id, is_active)`.
     - Tuyệt đối không ghi đè `products.cost_price` chuẩn của toàn chuỗi.

#### 3.3. Nâng cấp Quy trình Admin Tạo Tài khoản & Phân chia Chi nhánh Trong 1 Bước
- **Backend (`services/api/app/modules/auth/`):**
  - Mở rộng `CreateUserRequest` & `UpdateUserRequest` thêm:
    - `location_access_mode: LocationAccessMode` (mặc định `ALL_LOCATIONS` cho `admin`, **bắt buộc `SCOPED`** cho `branch_manager` và `branch_staff`).
    - `location_ids: list[str]` (**bắt buộc `len >= 1`** và không chứa `UNKNOWN`/`WAREHOUSE` khi tạo `branch_manager`/`branch_staff`, validate trong cùng transaction PostgreSQL).
  - Bổ sung nhánh API **Quản lý nhân viên thuộc chi nhánh mình** dành riêng cho `branch_manager` (`GET/POST /api/v1/branch-ops/staff`, `PATCH /api/v1/branch-ops/staff/{id}`):
    - Chỉ liệt kê user có `role == 'branch_staff'` thuộc đúng `current_user.allowed_location_ids`.
    - Chỉ cho phép tạo `branch_staff` gán cứng vào đúng chi nhánh của `branch_manager`; chặn `403` mọi nỗ lực nâng role hoặc gán chi nhánh khác!
  - Khi Admin đổi chi nhánh được gán cho 1 tài khoản (hoặc khóa tài khoản): **tự động thu hồi toàn bộ `auth_sessions` đang hoạt động của tài khoản đó trong cùng transaction** + ghi `CentralAuditEvent` để đảm bảo người dùng không tiếp tục giữ ngữ cảnh chi nhánh cũ!
  - Mở rộng `AuthUserPublic` trả thêm `assigned_locations: list[{location_id, location_code, location_name, location_type}]` ngay từ `GET /api/v1/auth/me` để Frontend & Mobile biết tức thì ngữ cảnh chi nhánh mà không cần gọi thêm nhiều API.
- **Frontend:**
  - `/settings` (`settings-view.tsx`):
    - Form **Tạo tài khoản mới** có chọn Vai trò + **Ô chọn Chi nhánh phụ trách trực quan** (hiển thị ngay phạm vi quyền tóm tắt bằng tiếng Việt dễ hiểu để Admin thấy rõ sự khác biệt giữa Admin hệ thống và Quản lý chi nhánh).
    - Bảng danh sách thành viên hiển thị rõ cột **`Chi nhánh phụ trách`** + bộ lọc lọc nhân sự theo chi nhánh + nút sửa gán chi nhánh nhanh.
    - Khi đăng nhập bằng `branch_manager`: hiển thị tab **"Nhân viên chi nhánh tôi"** thay cho tab Quản trị thành viên toàn hệ thống.
  - `/organization` (`organization-view.tsx`):
    - Mỗi thẻ chi nhánh hiển thị danh sách tài khoản đang phụ trách + nút **"Tạo tài khoản cho chi nhánh này"** mở sẵn form đã chọn sẵn chi nhánh đó!
    - Thêm tab **"Chốt sổ & Đề xuất từ các chi nhánh"** cho Admin theo dõi tập trung trạng thái chốt sổ hôm nay của mọi chi nhánh và phê duyệt đề xuất 2 cấp.
  - **Trang/Khu vực Vận hành Chi nhánh (`/branch-ops` hoặc tab trong `/sales` & `/decisions`):**
    - Mở tuyến điều hướng gọn **`Vận hành chi nhánh`** (`/branch-ops`, hiển thị cho `branch_manager` để chốt sổ cuối ngày + gửi đề xuất nhập/chuyển hàng/giá cục bộ + theo dõi phản hồi từ Tổng công ty; hiển thị cho `admin` dạng Bảng điều phối & phê duyệt các chi nhánh).
  - **Sidebar (`nav-items.ts`) & Header (`app-shell.tsx`):**
    - Khi tài khoản thuộc chế độ `SCOPED` (`branch_manager` / `branch_staff`), Header hiển thị rõ huy hiệu cố định **`Chi nhánh: Cửa hàng An Bình`** (không có dropdown chuyển sang chi nhánh khác).
    - Ẩn toàn bộ nhóm Quản trị hệ thống (`/organization`, `/ops`, `/audit`) đối với `branch_manager` và `branch_staff`.

#### 3.4. Rà soát Khóa Chặt Cô Lập Chi Nhánh (Row-Level Security Sweep)
Kiểm tra và gắn `resolve_user_location_scope` + `assert_location_id_permitted` tại **100% module**:
- `analytics` (`/dashboard/*`, `/analytics/*`, `/metrics/*`)
- `sales` (`/sales/orders*`, `/sales/imports*`, `/sales/operational-*`)
- `products` & `inventory` & `finance` (`/products*`, `/inventory*`, `/finance*`)
- `reports` (`/reports/preview`, `/reports/export.*`, `/reports/workspace`)
- `forecasting` (`/forecast/*` — khi `SCOPED`, chỉ phục vụ `scoped forecast` của đúng chi nhánh đó, không lộ dự báo tổng chuỗi!)
- `recommendations`, `anomalies`, `alerts`, `decisions`
- `health` (GĐ 5) & `ai` (GĐ 4, 5, 6 — mọi tool & prompt AI tự động ép `location_id` vào chi nhánh được phép!)

#### 3.5. Cổng kiểm chứng Giai đoạn 3 (Gate 3)
- `pytest` (`test_branch_rbac_isolation_v5.py`):
  - Admin tạo `bm_anbinh` (`branch_manager`, CN An Bình) và `bm_binhminh` (`branch_manager`, CN Bình Minh) và `staff_anbinh` (`branch_staff`, CN An Bình) trong 1 bước.
  - Verify `bm_anbinh` đọc/ghi/chốt sổ/gửi đề xuất/tạo `branch_staff` trong CN An Bình thành công (`200/201`).
  - Verify `bm_anbinh` gọi bất kỳ API nào truyền `location_id = CN Bình Minh` hoặc gọi `/organization`, `/ops`, `/audit`, `/auth/users`, `/ai/llmops/*` đều nhận **`403`**.
  - Verify `staff_anbinh` gọi `/products` không thấy `cost_price` và bị `403` khi gọi chốt sổ hoặc AI.
  - Verify chuyển chi nhánh cho `bm_anbinh` tự động vô hiệu hóa Bearer session cũ (`401`).
- Web unit tests + `lint` + `typecheck` + `next build`.

---

### GIAI ĐOẠN 4 — Báo Cáo Tổng Hợp Đa Chi Nhánh & Nhúng AI Phân Tích Xu Hướng

**Mục tiêu:** Xây dựng trung tâm tổng hợp báo cáo liên chi nhánh đầy đủ **Doanh thu – Giá vốn – Lợi nhuận – Biên lãi – Tăng trưởng** và **nhúng AI trực tiếp ngay trong trang `/reports`** để phân tích xu hướng đa chi nhánh có dẫn chứng, xuất được ra Excel/PDF.

#### 4.1. Mở rộng Hệ thống Báo cáo Đa Chi nhánh (Backend)
- **File sửa:**
  - `services/api/app/modules/analytics/reports_schemas.py`
  - `services/api/app/modules/analytics/reports_service.py`
  - `services/api/app/modules/analytics/xlsx_writer.py`
  - `services/api/app/modules/analytics/reports_router.py`
- **Thêm 2 loại báo cáo chuẩn mới** (tổng cộng `10` mẫu báo cáo, đặt 2 mẫu đa chi nhánh & lợi nhuận lên đầu danh sách):
  1. **`multi_branch_consolidated` — Báo cáo tổng hợp các chi nhánh:**
     - **Với Admin (`ALL_LOCATIONS`):** Mỗi dòng là 1 chi nhánh + dòng tổng cộng chuỗi: `Tên chi nhánh`, `Mã CN`, `Số đơn`, `Sản lượng`, `Doanh thu`, `Giá vốn (COGS)`, `Lợi nhuận gộp`, `Biên lãi (%)`, `Giá trị đơn TB (AOV)`, `Tỷ trọng doanh thu (%)`, `Tỷ trọng lợi nhuận (%)`, `Tăng trưởng DT kỳ trước (%)`, `Tăng trưởng LN kỳ trước (%)`, `Trạng thái chốt sổ gần nhất`, `Xếp hạng`.
     - **Với Quản lý Chi nhánh (`SCOPED`):** Tự động tổng hợp chi tiết chi nhánh mình theo từng tuần/tháng hoặc danh mục + đối chiếu kỳ trước (tuyệt đối không lộ chi nhánh khác).
  2. **`branch_profitability` — Báo cáo giá gốc, giá bán & lợi nhuận theo sản phẩm/chi nhánh:**
     - Lọc theo `start_date`, `end_date`, `location_id`, `category`, `margin_band`.
     - Hiển thị rõ: `Chi nhánh`, `Sản phẩm`, `Danh mục`, `Giá gốc TB`, `Giá bán TB`, `Sản lượng`, `Doanh thu`, `Giá vốn`, `Lợi nhuận gộp`, `Biên lãi (%)`, `Nhóm biên lãi`, `Nguồn giá vốn`.
- **Nâng cấp xuất tệp chuyên nghiệp:**
  - **Excel `.xlsx` nhiều sheet (`build_multi_sheet_workbook_bytes`):**
    - Sheet 1: `Tong_Hop_Chuoi` (KPI tổng + nhận định xu hướng nếu có).
    - Sheet 2: `Chi_Tiet_Chi_Nhanh` (bảng chi tiết đầy đủ cột tiền tệ VND & tỷ lệ %).
    - Sheet 3: `Xu_Huong_Theo_Ky` (chuỗi doanh thu & lợi nhuận theo ngày/tuần/tháng của từng chi nhánh).
  - **CSV (UTF-8 BOM):** giữ nguyên chống CSV Formula Injection (`sanitize_csv_cell`) và snapshot pinning (`409 REPORT_SNAPSHOT_CHANGED`).

#### 4.2. Nhúng AI Trực Tiếp Phân Tích Xu Hướng Ngay Trong `/reports`
- **Backend (`services/api/app/ai/`):**
  - Mở khóa có kiểm chứng nhóm từ khóa **`giá vốn`, `biên lợi nhuận`, `lợi nhuận gộp`** trong `services/api/app/ai/verifier.py` khi turn có công cụ/chứng cứ lợi nhuận trong `EvidenceLedger` (vẫn chặn nghiêm các nội dung bịa *lợi nhuận ròng sau thuế* hoặc *chi phí vận hành ngoài sổ*!).
  - Thêm endpoint **`POST /api/v1/ai/report-trend-analysis`** (BFF allowlist: `POST /api/v1/ai/report-trend-analysis`):
    - Đầu vào: `{ report_type, filters (start_date, end_date, location_id, category, channel, grain, compare_mode, margin_band), analysis_mode ("trend_overview" | "branch_comparison" | "margin_drivers" | "executive_pdf_brief" | "custom"), custom_question? }`.
    - **Server-side Grounding hoàn chỉnh (không giới hạn 7 dòng như cũ!):**
      1. Tổng hợp toàn bộ các chi nhánh trong phạm vi quyền (tối đa 25 chi nhánh) + tổng chuỗi + so sánh kỳ liền trước/cùng kỳ.
      2. Chuỗi thời gian xu hướng doanh thu & lợi nhuận gộp theo kỳ (tối đa 30 điểm) + tính sẵn tốc độ tăng trưởng, điểm đỉnh/đáy, độ biến động, top 5 mặt hàng/danh mục kéo tăng và top 5 kéo giảm.
      3. Nạp toàn bộ con số vào `EvidenceLedger` (`[C1]..[Cn]`), kiểm tra `has_data` (nếu rỗng → trả `NO_DATA`, `0` gọi LLM).
      4. Gọi Gemini qua `9router :20128`, hậu kiểm qua `verifier.py`, lưu cache theo SHA-256 `(scope, snapshot_id, report_type, filters, analysis_mode)` và ghi LLMOps trace (`surface="REPORT_TREND_AI"`).
    - Đầu ra có cấu trúc JSON rõ ràng (`ReportTrendAiResponse`):
      - `headline_vi`: 1 câu kết luận xu hướng cốt lõi
      - `key_trends`: danh sách 3–5 xu hướng chính (kèm trích dẫn `[Cx]`)
      - `branch_highlights`: chi nhánh dẫn đầu / chi nhánh cần chú ý (ẩn hoặc tập trung nội bộ khi `SCOPED`)
      - `margin_and_risk_notes`: nhận xét biên lợi nhuận & rủi ro
      - `recommended_actions`: 2–3 hành động ưu tiên
      - `verification_status`: `"VERIFIED_GROUNDED"` / `"UNVERIFIED_LLM_OUTPUT"`
      - `citations[]`, `disclaimer`, `generated_at`, `snapshot_id`.
- **Frontend (`apps/web/src/components/reports/`):**
  - Tạo **`embedded-report-ai-panel.tsx`** đặt **ngay trên/bên cạnh** bảng xem trước báo cáo trong `reports-view.tsx`:
    - Tự động hiển thị trạng thái sẵn sàng theo dữ liệu báo cáo đang mở (`Đang phân tích trên 3 chi nhánh · 41.136 đơn · Kỳ ...`).
    - **4 nút phân tích xu hướng 1 chạm** (`Xu hướng tăng/giảm`, `So sánh chi nhánh`, `Động lực lợi nhuận`, `Tóm tắt cho bản in PDF`) + ô đặt câu hỏi nối tiếp.
    - Khi thay đổi bộ lọc báo cáo → hiển thị badge *"Bộ lọc đã thay đổi — bấm phân tích lại để cập nhật nhận định AI"* (tránh hiển thị nhận định AI lệch bộ lọc!).
    - Tích chọn **"Đưa tóm tắt AI đã kiểm chứng vào bản in / lưu PDF"** → render khối *Nhận định Xu hướng AI* sạch đẹp trong `PrintableReportDocument` (`@media print` A4 landscape).
  - Bổ sung biểu đồ cột so sánh **Doanh thu vs Lợi nhuận gộp các chi nhánh** ngay trong vùng preview của báo cáo `multi_branch_consolidated`!

#### 4.3. Cổng kiểm chứng Giai đoạn 4 (Gate 4)
- `pytest` (`test_multi_branch_reports_and_ai_trend_v5.py`):
  - Kiểm `multi_branch_consolidated` & `branch_profitability` cho cả Admin và `branch_manager` (đối soát tổng chuỗi == tổng các chi nhánh `0 ₫`, không rò rỉ chi nhánh khác).
  - Kiểm xuất `.xlsx` nhiều sheet đọc lại được bằng `zipfile`/`xml` đúng số liệu; `.csv` chống formula injection.
  - Kiểm `POST /api/v1/ai/report-trend-analysis` (mock provider + offline verifier) đạt `VERIFIED_GROUNDED` với câu hỏi về giá vốn, biên lợi nhuận, tăng trưởng chi nhánh; kiểm `0` LLM call khi dữ liệu rỗng.
- Web unit tests + `lint` + `typecheck` + `next build`.

---

### GIAI ĐOẠN 5 — Hệ Thống AI Phân Tích Sức Khỏe Doanh Nghiệp (Business Health Engine)

**Mục tiêu:** Cung cấp công cụ **"Khám sức khỏe doanh nghiệp & chi nhánh"** chuẩn khoa học gồm 2 tầng: (1) Chấm điểm định lượng 6 trụ cột minh bạch `0–100` chạy tức thì `0` LLM, và (2) Bác sĩ AI Gemini chẩn đoán nguyên nhân gốc rễ + lập kế hoạch cải thiện 7–30 ngày có đối chiếu số liệu `VERIFIED_GROUNDED`.

#### 5.1. Động cơ Chấm Điểm Sức Khỏe 6 Trụ Cột Tất Định (`services/api/app/modules/health/`)
- **Cấu trúc module mới:**
  - `services/api/app/modules/health/models.py` (`BusinessHealthSnapshot` — migration `20261216_0047`)
  - `services/api/app/modules/health/schemas.py`
  - `services/api/app/modules/health/scoring.py` (thuần Python/Decimal, kiểm thử đơn vị 100%)
  - `services/api/app/modules/health/service.py` (thu thập chỉ số từ Lakehouse + PostgreSQL + ML + Alerts/Anomalies + Finance)
  - `services/api/app/modules/health/router.py` (prefix `/api/v1/health-analytics`)
- **6 Trụ cột Sức khỏe (`formula_version = "health-v1.0"`):**

| Trụ cột | Trọng số | Chỉ số định lượng đầu vào (từ dữ liệu thật trong hệ thống) | Logic chấm điểm minh bạch (`0–100`) & Red Flags |
|---|---|---|---|
| **1. Doanh thu & Đà tăng trưởng** | **20%** | Tăng trưởng doanh thu kỳ hiện tại vs kỳ trước (`growth_pct`), tiến độ hoàn thành mục tiêu (`business_targets`), độ ổn định doanh thu ngày (`CV`). | Tăng trưởng `>= +10%` đạt điểm cao; giảm `<= -10%` kích hoạt cảnh báo suy giảm; nếu chưa có mục tiêu thì tự tái chuẩn hóa trọng số con minh bạch (không phạt oan!). |
| **2. Lợi nhuận & Biên lãi gộp** | **25%** | Biên lợi nhuận gộp (`gross_margin_pct`), xu hướng biên lãi kỳ này vs kỳ trước (`margin_delta_pp`), tỷ trọng SKU bán lỗ (`LOSS`) và biên mỏng (`< 15%`), tỷ lệ độ phủ giá gốc. | Biên lãi khỏe (`>= 22%`), không có SKU bán lỗ, biên không bị bào mòn → điểm cao; phát hiện bán dưới giá vốn hoặc biên giảm `>= 2 điểm %` → Red Flag ưu tiên cao! |
| **3. Tồn kho & Cung ứng** | **20%** | Tỷ lệ SKU hết hàng (`OUT_OF_STOCK`), tỷ lệ SKU dưới ngưỡng tồn tối thiểu (`LOW_STOCK`), tỷ lệ tồn cao nhưng 30 ngày không bán (`SLOW_MOVING`), đơn mua hàng trễ hạn. | Đếm trực tiếp từ `stock_balances` / `inventory_location_stocks` theo đúng phạm vi chi nhánh. |
| **4. Cân bằng Cơ cấu & Rủi ro Tập trung** | **15%** | Chỉ số tập trung Pareto Top 3 sản phẩm, Top 1 danh mục, và (khi xem Toàn chuỗi) chỉ số tập trung doanh thu theo chi nhánh (HHI / tỷ trọng chi nhánh lớn nhất). | Cảnh báo nếu `> 60%` doanh thu phụ thuộc 1 danh mục hoặc `> 70%` dồn vào 1 chi nhánh đơn lẻ (rủi ro lệ thuộc). |
| **5. Ổn định Vận hành & Trả hàng** | **10%** | Số cảnh báo mức cao/khẩn cấp chưa xử lý (`alerts`), số bất thường doanh thu giảm đột biến 14 ngày gần nhất (`anomalies`), tỷ lệ giá trị trả hàng/hàng hỏng (`FINANCE-31`), tỷ lệ hoàn tất chốt sổ ngày chi nhánh. | Phản ánh kỷ luật vận hành thực tế tại từng cửa hàng. |
| **6. Tin cậy Dữ liệu & Triển vọng Dự báo** | **10%** | Điểm chất lượng dữ liệu 4 tiêu chí (`quality`), chiều hướng dự báo doanh thu ML 7/14 ngày tới so với trung bình gần nhất (`forecasting`), sai số dự báo (`WAPE`). | Gắn kết Predictive ML & Data Quality vào bức tranh sức khỏe doanh nghiệp. |

- **Xếp hạng Sức khỏe (Health Grades):**
  - `85 – 100`: **`EXCELLENT` (Rất khỏe)** — Màu xanh lá `#065F46`
  - `70 – 84`: **`GOOD` (Ổn định)** — Màu xanh dương `#2457D6`
  - `50 – 69`: **`WATCH` (Cần chú ý)** — Màu vàng hổ phách `#92400E`
  - `0 – 49`: **`CRITICAL` (Cảnh báo rủi ro)** — Màu đỏ `#B91C1C`
- **Endpoints mới (đăng ký đầy đủ vào BFF allowlist & OpenAPI):**
  - `GET /api/v1/health-analytics/overview?start_date=&end_date=&location_id=&window_days=30`: trả điểm tổng thể, 6 trụ cột kèm công thức & số liệu giải trình, **Branch Health Scorecard** (bảng điểm sức khỏe từng chi nhánh khi xem Toàn chuỗi), `red_flags[]`, `strengths[]`, xu hướng lịch sử từ `business_health_snapshots`.
  - `POST /api/v1/health-analytics/ai-diagnosis`: chạy **AI Chẩn đoán Sức khỏe Doanh nghiệp / Chi nhánh** theo yêu cầu (on-demand), nạp toàn bộ 6 trụ cột + bảng điểm chi nhánh + top sản phẩm biên thấp + cảnh báo tồn kho vào `EvidenceLedger` → gọi Gemini qua `9router` → kiểm chứng `verifier.py` → trả báo cáo chẩn đoán có cấu trúc (Tình trạng tổng thể, 3 nguyên nhân gốc rễ, So sánh sức khỏe chi nhánh, Kế hoạch hành động 7 ngày & 30 ngày kèm tác động dự kiến).
- **Mở rộng AI Tools trong `services/api/app/ai/tools.py`:**
  - Thêm 2 công cụ mới vào `ALLOWLISTED_TOOL_SPECS`:
    1. `query_profitability_overview` (đọc Doanh thu – Giá vốn – Lợi nhuận gộp – Biên lãi – Top SKU lãi cao/biên mỏng theo phạm vi chi nhánh, chặn tự động nếu thiếu `finance:view_cost`).
    2. `analyze_business_health` (đọc kết quả chấm điểm 6 trụ cột & bảng điểm sức khỏe các chi nhánh để Trợ lý `/assistant` cũng trả lời được câu hỏi *"Sức khỏe doanh nghiệp tháng này thế nào? Chi nhánh nào đang yếu nhất?"*).

#### 5.2. Giao diện Sức Khỏe Doanh Nghiệp (Dashboard Card + Chuyên trang Phân tích)
- **Component mới (`apps/web/src/components/health/`):**
  1. `business-health-summary-card.tsx`: Thẻ gọn đặt trên `/dashboard` (vòng tròn điểm `0–100`, 6 thanh ngang điểm trụ cột, số Red Flags, 2 nút: **`Xem chi tiết 6 trụ cột`** & **`AI chẩn đoán sức khỏe`**).
  2. `business-health-workspace.tsx`: Không gian phân tích sức khỏe đầy đủ (tích hợp làm tab nổi bật `/analytics?tab=health` và nối link trực tiếp từ Dashboard & Decisions):
     - Biểu đồ **Radar 6 trụ cột** (`Recharts RadarChart`) + Thẻ giải trình từng trụ cột (bấm vào trụ cột nào thấy ngay công thức & chỉ số gốc).
     - **Bảng Chấm điểm Sức khỏe Các Chi nhánh (Branch Health Scorecard)** — khi Admin xem Toàn chuỗi, nhìn ngay chi nhánh nào khỏe ở doanh thu nhưng yếu ở biên lợi nhuận hay tồn kho!
     - **Khung AI Bác sĩ Doanh nghiệp:** nút bấm *"Chạy chẩn đoán sức khỏe bằng AI"*, hiển thị chẩn đoán chia khối rõ ràng + badge `✓ Số liệu khớp nguồn đối chiếu` + danh sách việc cần làm 7 ngày / 30 ngày có nút nhảy thẳng sang trang hành động (`/products`, `/inventory`, `/decisions`, `/branch-ops`).

#### 5.3. Cổng kiểm chứng Giai đoạn 5 (Gate 5)
- `pytest` (`test_business_health_engine_v5.py`):
  - Kiểm tính toán định lượng 6 trụ cột trên dữ liệu tốt, dữ liệu suy giảm, dữ liệu thiếu giá vốn/mục tiêu (tái chuẩn hóa trọng số không crash, không chia cho 0).
  - Kiểm cô lập chi nhánh: `branch_manager` gọi `/health-analytics/overview` chỉ thấy sức khỏe chi nhánh mình, `branch_scorecard` không chứa chi nhánh khác; truyền `location_id` khác → `403`.
  - Kiểm `POST /api/v1/health-analytics/ai-diagnosis` + tool `analyze_business_health` đạt `VERIFIED_GROUNDED` và tuân thủ LLMOps quota/cache.
- Web unit tests (`health-helpers.test.mjs`) + `lint` + `typecheck` + `next build`.

---

### GIAI ĐOẠN 6 — AI Len Lỏi Từng Ngóc Ngách (Pervasive Contextual Embedded AI)

**Mục tiêu:** Đưa **AI có căn cứ (`VERIFIED_GROUNDED`)** len lỏi tự nhiên vào **tất cả 11 trang có dữ liệu** trong hệ thống — phân tích trực tiếp **ngay tại trang đang mở, theo đúng bộ lọc & chi nhánh đang xem**, chỉ kích hoạt khi có dữ liệu và tuyệt đối **0 gọi LLM thụ động**.

#### 6.1. Kiến trúc Backend Tập Trung (`Contextual AI Engine`)
- **File mới:**
  - `services/api/app/ai/contextual_schemas.py`
  - `services/api/app/ai/contextual_collectors.py` (Registry gồm 11 collector phía server — **tuyệt đối không tin số liệu gửi từ client!**)
  - `services/api/app/ai/contextual_service.py`
- **Endpoint duy nhất (thống nhất cho cả Web & Mobile tương lai):**
  - `GET /api/v1/ai/contextual-suggestions?page_key=...&location_id=...` (`0` LLM call, < 100ms): Kiểm tra trang hiện tại + bộ lọc có dữ liệu không (`has_data`), trả 1–2 **tín hiệu nhanh định lượng 0-LLM** (ví dụ: *"Biên lãi giảm 1,8% so kỳ trước"* hoặc *"Có 4 sản phẩm tồn thấp"*) cùng **3–4 gợi ý câu hỏi 1 chạm đúng ngữ cảnh trang đó**.
  - `POST /api/v1/ai/contextual-insight`:
    - Request: `{ page_key, filters: { start_date, end_date, location_id, category, channel, margin_band, report_type, ... }, entity_id?, preset_id?, question?, follow_up_history? (tối đa 3 lượt gần nhất) }`.
    - Pipeline thực thi 6 bước bất biến:
      1. Kiểm tra quyền `assistant:use` + quyền miền dữ liệu của `page_key` + ép buộc `UserLocationScope` (chặn `403` chéo chi nhánh).
      2. Gọi `PageContextCollector[page_key]` truy vấn dữ liệu thực tế đúng theo bộ lọc hiện hành.
      3. **Data Gate:** Nếu `collected.has_data == False` → trả ngay `{ status: "NO_DATA", message_vi: "Chưa có dữ liệu phù hợp bộ lọc hiện tại để AI phân tích." }` — **0 lượt gọi LLM!**
      4. Kiểm tra **SHA-256 Contextual Cache** (`tenant_key + scope_key + snapshot_id + page_key + filters_hash + entity_id + normalized_prompt`) — nếu trùng trả kết quả tức thì (< 30ms, tiết kiệm token!).
      5. Nạp toàn bộ con số của trang vào `EvidenceLedger` → gọi Gemini qua `9router :20128` với system prompt chuyên biệt theo từng trang (ngắn gọn, đi thẳng vào nguyên nhân & hành động, định dạng tiếng Việt sạch thuật ngữ kỹ thuật).
      6. Hậu kiểm bắt buộc qua `verifier.py` → trả `ContextualAiInsightResponse` kèm `verification_status`, `citations[]`, `quick_follow_ups[]`, `deep_link_to_assistant`, và ghi LLMOps trace (`surface="CONTEXTUAL_PAGE_AI"`).

#### 6.2. Ma Trận Phủ AI Từng Ngóc Ngách Trên Toàn Bộ 11 Trang Dữ Liệu

| # | Trang (`page_key`) | Điều kiện `has_data` | Nguồn dữ liệu Server-Side Collector | 3 Gợi ý Phân tích 1-Chạm Đặc thù Trang | Điểm chạm Inline Entity AI |
|---|---|---|---|---|---|
| **1** | **`/dashboard`** (`dashboard`) | `total_orders > 0` | Tổng hợp KPI Doanh thu/Giá vốn/Lợi nhuận + So sánh các chi nhánh + Sức khỏe 6 trụ cột | • Tóm tắt nhanh tình hình kỳ này<br>• Chi nhánh nào đang vượt trội/tụt lại?<br>• Điểm rủi ro sức khỏe cần xử lý ngay | Nút Sparkles trên từng dòng chi nhánh |
| **2** | **`/products`** (`products`) | `products_count > 0` | Tổng hợp giá gốc/giá bán/biên lãi, danh sách SKU bán lỗ/biên mỏng, tồn thấp/chậm bán | • Tìm sản phẩm biên lãi mỏng hoặc bán lỗ<br>• Mặt hàng nào đóng góp lãi gộp cao nhất?<br>• Sản phẩm nào tồn cao nhưng bán chậm? | Nút *"AI phân tích sản phẩm này"* trong `ProductDetailDrawer` |
| **3** | **`/sales`** (`sales`) | `orders_count > 0` | Tổng hợp đơn hàng theo bộ lọc, phân bổ kênh/chi nhánh, AOV, trả hàng, đơn bán vận hành | • Phân tích xu hướng đơn & giá trị đơn TB<br>• Kênh/chi nhánh nào đang dẫn đầu?<br>• Dấu hiệu bất thường trong tệp đơn đang lọc | Nút phân tích nhanh ngay sau khi commit batch nhập liệu mới |
| **4** | **`/analytics`** (`analytics`) | `records_count > 0` | Deep analytics: cầu nối Giá–Lượng–Biên lãi, Pareto 80/20, so sánh hai kỳ | • Giải thích vì sao doanh thu/lợi nhuận thay đổi?<br>• Phân tích cơ cấu Pareto 80/20<br>• Danh mục nào đang kéo biên lãi đi xuống? | Nút giải thích cầu nối biến động & biểu đồ sức khỏe |
| **5** | **`/reports`** (`reports`) | `report_rows > 0` | Dữ liệu báo cáo đang mở + chuỗi xu hướng + đối chiếu kỳ trước (`GĐ 4`) | • Phân tích xu hướng đa chi nhánh<br>• Động lực tăng/giảm biên lợi nhuận<br>• Tạo tóm tắt điều hành cho bản in PDF | Khối `EmbeddedReportAiPanel` nhúng trực tiếp + in PDF |
| **6** | **`/forecasting`** (`forecasting`) | `forecast.status == READY` | Kết quả dự báo ML 7/14/30 ngày, khoảng tin cậy, sai số WAPE, so sánh trung bình gần nhất | • Diễn giải xu hướng dự báo sắp tới<br>• Mức độ tin cậy của khoảng dự báo này?<br>• Cần chuẩn bị hàng hóa thế nào theo dự báo? | Giải thích ngay trên biểu đồ dự báo |
| **7** | **`/decisions`** (`decisions`) | `alerts_or_anomalies > 0` | Cảnh báo đang mở, bất thường doanh thu, đề xuất bổ sung hàng, hộp thư việc | • Xếp thứ tự 3 việc khẩn cấp cần làm hôm nay<br>• Giải thích nguyên nhân gốc các bất thường<br>• Tóm tắt tác động nếu chậm xử lý tồn thấp | Nút *"AI giải thích cảnh báo"* trên từng dòng bất thường/cảnh báo |
| **8** | **`/data-quality`** (`data_quality`) | `quality_report != None` | Điểm 4 tiêu chí chất lượng dữ liệu, phân loại bản ghi lỗi/bị từ chối | • Giải thích các lỗi dữ liệu nghiêm trọng nhất<br>• Cách sửa tệp nguồn để đạt chuẩn 100%<br>• Đánh giá mức độ tin cậy của dữ liệu hiện hành | Giải thích nhóm lỗi bị từ chối nhiều nhất |
| **9** | **`/finance`** (`finance`) | `profitability_rows > 0` | Lợi nhuận gộp thực tế, độ phủ giá vốn, thống kê phiếu trả hàng/hàng hỏng | • Tác động của trả hàng lên lợi nhuận gộp<br>• Nhóm hàng nào bị trả lại nhiều nhất?<br>• Giải thích chênh lệch giá vốn thực vs danh mục | Phân tích ngay trên tab Lợi nhuận & Trả hàng |
| **10** | **`/inventory`** (`inventory`) | `balances_count > 0` | Sổ tồn theo chi nhánh/kho, hàng đang chuyển kho, chênh lệch kiểm kê | • Phát hiện mất cân đối tồn giữa các chi nhánh<br>• Gợi ý điều chuyển từ nơi thừa sang nơi thiếu<br>• Tóm tắt mặt hàng có nguy cơ đứt hàng | Phân tích ngay trên tab Tồn kho & Điều chuyển |
| **11** | **`/organization`** (`organization`, Admin) | `locations_count > 0` | Hiệu suất các chi nhánh, trạng thái chốt sổ ngày, đề xuất 2 cấp chờ duyệt, phân bổ tài khoản | • Tóm tắt tình hình vận hành toàn chuỗi hôm nay<br>• Chi nhánh nào chưa chốt sổ hoặc có biến động?<br>• Ưu tiên duyệt các đề xuất nào từ chi nhánh? | Nút phân tích từng chi nhánh trong danh sách |

#### 6.3. Bộ Component UI AI Tái Sử Dụng (`apps/web/src/components/ai/`)
1. **`contextual-ai-provider.tsx`:** Context nhẹ bọc trong `AppShell`, giữ trạng thái ngăn kéo AI ngữ cảnh (`open`, `pageKey`, `activeFilters`, `entityId`, `hasData`), hỗ trợ phím tắt toàn cục **`Alt + A`**.
2. **`page-ai-insight-bar.tsx`:** Thanh AI ngữ cảnh siêu gọn (cao `48–54px`, viền xanh nhạt `primary-soft` tinh tế chuẩn `DESIGN.md`, không rườm rà) gắn ngay dưới thanh bộ lọc của từng trang có dữ liệu:
   - Tự ẩn nếu user không có quyền `assistant:use` hoặc `hasData === false`.
   - Hiển thị 1 tín hiệu định lượng nhanh (`0` LLM) + 3 chip câu hỏi 1 chạm + nút **`Hỏi AI về dữ liệu này`**.
3. **`contextual-ai-drawer.tsx`:** Ngăn kéo trượt ngang bên phải (`440px` desktop, full-screen sheet mobile, có `useDialogA11y` hỗ trợ `Escape` & focus-trap):
   - Không che khuất dữ liệu chính đang xem; hiển thị rõ **Ngữ cảnh đang đọc** (*Trang · Chi nhánh · Khoảng ngày · Bộ lọc*).
   - Render kết quả phân tích có cấu trúc, trích dẫn `[C1]`, badge xác thực `✓ Số liệu khớp nguồn đối chiếu` (`VERIFIED_GROUNDED`), cho phép hỏi tiếp ngay trong ngăn kéo, sao chép nhanh hoặc bấm **"Mở sâu trong Trợ lý AI"** (chuyển sang `/assistant` giữ nguyên ngữ cảnh).
4. **`inline-entity-ai-button.tsx`:** Nút hành động tinh gọn gắn vào từng Sản phẩm / Chi nhánh / Cảnh báo để mở `ContextualAiDrawer` khóa thẳng vào đúng đối tượng đó.

#### 6.4. Cổng kiểm chứng Giai đoạn 6 (Gate 6)
- `pytest` (`test_contextual_ai_v5.py`):
  - Kiểm đủ **11 `PageContextCollector`** trả đúng cấu trúc, kiểm `has_data=False` không gọi LLM (`provider.call_count == 0`).
  - Kiểm `branch_manager` gọi `POST /api/v1/ai/contextual-insight` với `location_id` chi nhánh khác bị `403`.
  - Kiểm `branch_staff` / `viewer` bị `403 ROLE_PERMISSION_DENIED`.
  - Kiểm cache SHA-256 hit ở lần gọi thứ 2 (`provider.call_count` không tăng).
- Web unit tests (`contextual-ai-helpers.test.mjs`) + `lint` + `typecheck` + `next build`.

---

### GIAI ĐOẠN 7 — Thiết Kế Lại Toàn Diện Trang Dashboard & Hệ Thống Bộ Lọc

**Mục tiêu:** Thiết kế lại `/dashboard` thành một bàn điều hành doanh nghiệp bán lẻ sắc nét, mạch lạc, tải nhanh (< 1s hiện KPI), tách `dashboard-view.tsx` (hiện 4.520 dòng) thành các module sạch dễ bảo trì, phục vụ hoàn hảo **Chế độ Toàn chuỗi ↔ Chế độ Từng chi nhánh**, **Doanh thu – Giá vốn – Lợi nhuận**, **Sức khỏe Doanh nghiệp**, và **AI Ngữ cảnh**.

#### 7.1. Kiến trúc Bố cục Dashboard Mới (Tuân thủ 100% `DESIGN.md` — Retail Signal)

```text
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [KHU VỰC 1 — BỘ CHUYỂN CHẾ ĐỘ CHI NHÁNH (SCOPE HEADER)]                                │
│  Admin:  ( ● Toàn chuỗi (3 chi nhánh) )  ( ○ Xem từng chi nhánh: [Chọn chi nhánh ▾] )  │
│  Branch Manager (SCOPED): [🏢 Chi nhánh: Cửa hàng An Bình · Mã CN_AB · Đã chốt sổ]      │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 2 — THANH BỘ LỌC THÔNG MINH 1 DÒNG (SMART FILTER BAR)]                        │
│  [📅 30 ngày qua ▾] [So sánh: Kỳ trước ▾] [Theo ngày ▾] [Bộ lọc thêm (Danh mục/Biên)▾] │
│                                        [✨ Phân tích AI] [Xuất Excel/CSV ▾] [↻]        │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 3 — DẢI 6 KPI TÀI CHÍNH & VẬN HÀNH (tabular-nums, chuẩn 1440px & 1280px)]     │
│ ┌───────────────┐ ┌───────────┐ ┌───────────────┐ ┌───────────┐ ┌───────────┐ ┌──────┐ │
│ │ TỔNG DOANH THU│ │ GIÁ VỐN   │ │ LỢI NHUẬN GỘP │ │ ĐƠN HÀNG  │ │ SỨC KHỎE  │ │DỰ BÁO│ │
│ │ (Navy Hero)   │ │ (COGS)    │ │ + BIÊN LÃI %  │ │ + AOV     │ │ DOANH NG. │ │ 7N / │ │
│ │ 4,62 tỷ ₫     │ │ 3,50 tỷ ₫ │ │ 1,12 tỷ ₫     │ │ 41.136 đơn│ │ 82/100    │ │CẢNH  │ │
│ │ ▲ +8,4%       │ │ Phủ 100%  │ │ Biên: 24,2%   │ │ TB 112k ₫ │ │ Ổn định   │ │ BÁO  │ │
│ └───────────────┘ └───────────┘ └───────────────┘ └───────────┘ └───────────┘ └──────┘ │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 4 — DẢI AI NGỮ CẢNH TỨC THÌ (PageAiInsightBar · 0 LLM thụ động)]              │
│  ✨ Đang đọc dữ liệu Toàn chuỗi (30N): [Chi nhánh dẫn đầu?] [Biên lãi giảm?] [Hỏi AI→] │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 5 — KHỐI CHI NHÁNH (THÍCH ỨNG THEO CHẾ ĐỘ XEM)]                               │
│  • Chế độ TOÀN CHUỖI:                                                                  │
│    ┌──────────────────────────────┬──────────────────────────────────────────────────┐ │
│    │ Biểu đồ Cột So Sánh Chi Nhánh│ Bảng Xếp Hạng Chi Nhánh (bấm để xem chi nhánh!) │ │
│    │ Doanh thu vs Lợi nhuận gộp   │ CN | Doanh thu | Giá vốn | Lãi gộp | Biên | SứcK│ │
│    └──────────────────────────────┴──────────────────────────────────────────────────┘ │
│  • Chế độ 1 CHI NHÁNH:                                                                 │
│    ┌──────────────────────────────┬──────────────────────────────────────────────────┐ │
│    │ Sức khỏe 6 Trụ cột Chi nhánh │ Tiến độ Mục tiêu · Tồn kho cảnh báo · Chốt sổ   │ │
│    └──────────────────────────────┴──────────────────────────────────────────────────┘ │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 6 — XU HƯỚNG ĐA LỚP & PHÂN BỔ DANH MỤC (8 cột / 4 cột)]                       │
│  ┌─────────────────────────────────────────────┬─────────────────────────────────────┐ │
│  │ Biểu đồ Doanh thu · Giá vốn · Lợi nhuận     │ Phân bổ Danh mục & Biên lãi %       │ │
│  │ Toggle: [DT & Lãi] [So kỳ trước] [+Dự báo]  │ (Donut 100% + Bảng Biên lãi/nhóm)  │ │
│  └─────────────────────────────────────────────┴─────────────────────────────────────┘ │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [KHU VỰC 7 — TOP SẢN PHẨM (DOANH THU & LỢI NHUẬN) + KHU VỰC CHUYÊN SÂU NẠP LƯỜI]       │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐ │
│  │ Top Sản Phẩm  Toggle: [Lợi nhuận cao nhất] [Doanh thu cao nhất] [Biên mỏng/Lỗ]   │ │
│  │ SP | Giá gốc | Giá bán | SL | Doanh thu | Lãi gộp | Biên % | [✨ AI]             │ │
│  └───────────────────────────────────────────────────────────────────────────────────┘ │
│  Tab chuyên sâu nạp lười (2 tab): [Sức khỏe & Cảnh báo ưu tiên] [Mục tiêu & Biến động] │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

#### 7.2. Thiết kế Bộ Lọc Dashboard Hợp Lý & Đồng Bộ URL
Mọi bộ lọc đều đồng bộ hai chiều với URL query params (chia sẻ link, reload trang, drill-down sang `/analytics`, `/reports`, `/products` giữ nguyên bộ lọc!):

| Bộ lọc | Vị trí hiển thị | Hành vi theo vai trò & ngữ cảnh |
|---|---|---|
| **1. Chế độ xem & Chi nhánh (`scope`, `location_id`)** | Nổi bật trên cùng (Scope Switcher) | • **Admin (`ALL_LOCATIONS`):** Chuyển tức thì giữa `Toàn chuỗi` và từng `Chi nhánh cụ thể` (kèm phím tắt bấm trực tiếp vào bất kỳ dòng nào trên bảng so sánh chi nhánh!).<br>• **Branch Manager / Staff (`SCOPED`):** Khóa cứng vào chi nhánh được phân công, hiển thị badge định danh cố định (không hiện nút "Toàn chuỗi"). |
| **2. Khoảng thời gian (`start_date`, `end_date`)** | Luôn hiện trên thanh lọc chính | Preset nhanh 1 chạm: `7 ngày`, `30 ngày`, `90 ngày`, `Tháng này`, `Quý này`, `Toàn kỳ`, kèm chọn lịch `Từ ngày – Đến ngày` có validation chặt. |
| **3. Chế độ so sánh (`compare_mode`)** | Luôn hiện trên thanh lọc chính | `Kỳ liền trước` (mặc định khi chọn 7N/30N/90N), `Cùng kỳ năm trước`, `Không so sánh`. |
| **4. Độ chi tiết (`grain`)** | Luôn hiện trên thanh lọc chính | `Theo ngày`, `Theo tuần`, `Theo tháng` (tự động gợi ý theo độ dài kỳ lọc). |
| **5. Nhóm bộ lọc chuyên sâu (Popover gọn)** | Nút `Bộ lọc thêm (N)` + Chip đang bật có nút `×` xóa nhanh | • `Danh mục sản phẩm` (`category`)<br>• `Kênh bán hàng` (`channel`)<br>• **`Nhóm biên lợi nhuận` (`margin_band`):** `Tất cả`, `Biên cao >=30%`, `Ổn định 15–30%`, `Biên mỏng <15%`, `Bán lỗ <0%`<br>• `Sản phẩm cụ thể` (`product_id`). |

#### 7.3. Tái cấu trúc Modular Mã Nguồn Frontend Dashboard
Tách `apps/web/src/components/dashboard/dashboard-view.tsx` (`4.520` dòng) thành các component gọn, sạch, dễ kiểm thử:
- `dashboard-scope-header.tsx`: Chuyển đổi chế độ `Toàn chuỗi` ↔ `Từng chi nhánh` + định danh chi nhánh khóa cứng cho `SCOPED`.
- `dashboard-smart-filter-bar.tsx`: Thay thế toolbar cũ, gom bộ lọc thông minh 1 dòng trên desktop + drawer gọn trên mobile (`< 64px` chiều cao mobile).
- `dashboard-kpi-strip.tsx`: 6 thẻ KPI Tài chính & Vận hành (ẩn tự động thẻ Giá vốn/Lợi nhuận nếu tài khoản không có `finance:view_cost`, giữ lưới cân đối không lệch hàng!).
- `dashboard-branch-comparison-section.tsx`: Chế độ Toàn chuỗi (Biểu đồ so sánh Doanh thu–Lợi nhuận theo chi nhánh + Bảng xếp hạng chi nhánh có click drill-down + nút AI phân tích chi nhánh) vs Chế độ 1 Chi nhánh (Hồ sơ 6 trụ cột sức khỏe + Tiến độ mục tiêu + Chốt sổ ngày).
- `revenue-profit-trend-chart.tsx`: Nâng cấp `revenue-trend-chart.tsx` hỗ trợ 3 chế độ chuỗi (`Doanh thu & Lợi nhuận gộp`, `Doanh thu so kỳ trước`, `Doanh thu & Dự báo ML`), vạch phân tách dự báo, bảng dữ liệu cho trợ năng, và màu chuẩn WCAG AA (`#2457D6`, `#0F766E`, `#B45309`).
- `top-products-profit-table.tsx`: Nâng cấp `top-products-table.tsx` hiển thị đủ `Giá gốc`, `Giá bán`, `Doanh thu`, `Lợi nhuận gộp`, `Biên lãi %` + 3 tab nhanh (`Lợi nhuận cao nhất` / `Doanh thu cao nhất` / `Biên mỏng & Lỗ`).
- `use-dashboard-data.ts`: Custom hook quản lý tải 3 tầng có hủy request (`AbortController`, tương thích hoàn toàn React StrictMode, tối ưu còn `<= 14` request Admin & `0` lỗi `403` cho mọi role).
- Giữ tương thích ngược với chức năng lưu/tùy chỉnh bố cục & bản chụp (`DashboardBuilderDrawer` & `DashboardSnapshotModal`).

#### 7.4. Cổng kiểm chứng Giai đoạn 7 (Gate 7)
- Web unit tests cho toàn bộ helper lọc, tính toán KPI, phân tách chế độ `ALL_BRANCHES` ↔ `SINGLE_BRANCH`.
- ESLint `0` lỗi, TypeScript strict `0` lỗi, `next build` thành công 100% routes.
- Kiểm thử tốc độ tải: KPI hiện `< 1.0s`, `0` lượt gọi LLM thụ động, `0px` tràn ngang tại `1920`, `1440`, `1280`, `768`, `375` và zoom `200%` (`720×450`).

---

### GIAI ĐOẠN 8 — Kiểm Thử Tích Hợp, Red-Team Bảo Mật Chéo Chi Nhánh & Bàn Giao Production

**Mục tiêu:** Nghiệm thu độc lập toàn diện trước khi bàn giao cho người dùng: xác minh số liệu `0 ₫` sai lệch, kiểm thử đột nhập bảo mật chéo chi nhánh, kiểm thử AI Live qua `9router :20128`, kiểm thử trình duyệt thật trên cả **5 vai trò**, và triển khai production chuẩn tại `http://127.0.0.1:3000`.

#### 8.1. Bộ Cổng Kiểm Thử Tự Động (Chạy sau lần sửa cuối cùng)
1. **Backend `pytest` toàn hệ thống:** Chạy trọn bộ `390+` bài cũ + toàn bộ suite mới của V5 (`branch_sales_and_gold`, `product_profitability`, `branch_rbac_isolation`, `multi_branch_reports_ai`, `business_health_engine`, `contextual_ai`) trên schema PostgreSQL cô lập -> bắt buộc `0` fail, `0` skip.
2. **Kiểm tra Migration Upgrade / Downgrade:** Xác nhận chuỗi `0001 -> 0047 -> 0044 -> 0047` chạy sạch không lỗi ràng buộc.
3. **Frontend & Mobile Quality Gates:**
   - `apps/web`: `npm run test:unit`, `npm run lint`, `npm run typecheck`, `npm run build`.
   - `apps/mobile`: `npm test`, `npm run typecheck` (đảm bảo API `/api/v1` dùng chung không gãy hợp đồng Mobile!).
4. **An ninh & Tải nền:**
   - `scripts/ops_security_scan.py` -> `PASSED` (`0` bí mật/lỗ hổng).
   - `scripts/ops_verify_release.py` -> `PASSED` (`0` rò rỉ `.env`).
   - `scripts/ops_load_baseline.py` -> `0` lỗi `5xx`, `P95` trong ngưỡng.
5. **Data Oracle Đối Soát Độc Lập (`0 ₫` chênh lệch):**
   - Đối soát `PostgreSQL (sales_orders + sales_order_items)` ↔ `DuckDB Gold (branch_summary + sales_summary)` ↔ `API (/dashboard/branch-overview + /reports/preview?report_type=multi_branch_consolidated + /health-analytics/overview)` cho cả Toàn chuỗi và từng chi nhánh riêng lẻ.

#### 8.2. Kịch Bản Kiểm Thử Trình Duyệt Thật & Red-Team 5 Vai Trò (`http://127.0.0.1:3000`)
Tạo 4 tài khoản QA tạm trong phiên kiểm thử (`qa_bm_anbinh`, `qa_bm_binhminh`, `qa_staff_anbinh`, `qa_viewer`) — **và thu hồi sạch 100% sau khi kiểm xong** (`active_admins == ["admin"]`):

1. **Hành trình Admin (`admin`):**
   - Vào `/dashboard` (Chế độ Toàn chuỗi): kiểm tra đủ 6 KPI (Doanh thu, Giá vốn, Lợi nhuận gộp + Biên %, Đơn hàng, Sức khỏe 0–100, Dự báo), bảng & biểu đồ so sánh tất cả chi nhánh.
   - Bấm vào `Cửa hàng An Bình` → chuyển mượt sang Chế độ 1 Chi nhánh, mọi số liệu/biểu đồ/top sản phẩm cập nhật đúng theo `Cửa hàng An Bình`.
   - Vào `/products`: kiểm tra tách cột `Giá gốc`, `Giá bán`, `Lãi gộp/SP`, `Biên lãi %`; thử lọc `Biên mỏng` / `Biên cao`; mở modal sửa sản phẩm nhập giá bán < giá gốc thấy cảnh báo lỗ live.
   - Vào `/settings`: tạo tài khoản Quản lý chi nhánh + gán chi nhánh trong 1 bước.
   - Vào `/reports`: mở `Báo cáo tổng hợp các chi nhánh`, xuất thật `.xlsx` & `.csv`, bấm nút **AI Phân tích xu hướng đa chi nhánh** (Live `9router :20128`) -> xác nhận `VERIFIED_GROUNDED` + thử mở Print Preview PDF có khối nhận định AI.
   - Vào **Sức khỏe Doanh nghiệp**: kiểm tra biểu đồ Radar 6 trụ cột, bảng điểm sức khỏe các chi nhánh, chạy **AI Chẩn đoán Sức khỏe** (Live `9router :20128`) -> xác nhận `VERIFIED_GROUNDED`.
2. **Hành trình Quản lý Chi nhánh (`qa_bm_anbinh` — CN An Bình):**
   - Đăng nhập → kiểm tra Sidebar **không có** `/organization`, `/ops`, `/audit`.
   - Vào `/dashboard`: tự động khóa cứng ở `Cửa hàng An Bình`, **không có nút Toàn chuỗi**, không thấy số liệu `Cửa hàng Bình Minh`.
   - Thực hiện nghiệp vụ đặc thù chi nhánh: **Chốt sổ cuối ngày** CN An Bình, **gửi Đề xuất nhập hàng**, tạo 1 nhân viên thử thuộc CN An Bình.
   - **Red-Team chéo chi nhánh:** Cố tình mở URL `/dashboard?location_id=<CN_BinhMinh>`, gọi API trực tiếp lấy báo cáo/sức khỏe/Contextual AI của `CN Bình Minh` hoặc `/api/v1/auth/users` → bắt buộc nhận **`403`** và không lộ bất kỳ con số nào!
3. **Hành trình Nhân viên Chi nhánh (`qa_staff_anbinh` — CN An Bình):**
   - Đăng nhập → kiểm tra `/products` & `/dashboard` **tuyệt đối ẩn Giá gốc & Lợi nhuận gộp** cả trên UI lẫn Network Response JSON; ẩn các nút gọi AI quản trị.
4. **Kiểm thử Contextual Embedded AI Live (trên `9router :20128`):**
   - Kiểm tra `PageAiInsightBar` + `ContextualAiDrawer` (`Alt+A`) hoạt động live và đạt `VERIFIED_GROUNDED` trên tối thiểu 6 trang: `/dashboard`, `/products`, `/sales`, `/analytics`, `/reports`, `/decisions`.
   - Kiểm tra `passivePaidAiCalls == 0` khi tải lại toàn bộ trang mà chưa bấm nút AI!
   - Kiểm tra lọc một điều kiện rỗng (0 bản ghi) -> AI bar tự báo không có dữ liệu và không gọi LLM.
5. **Kiểm tra Responsive & Trợ năng:** `0px` tràn ngang trên `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812` và zoom `200%` (`720×450`); phím `Escape` đóng mọi modal/drawer.

#### 8.3. Bàn giao & Báo cáo Hoàn thành
- Triển khai bản production `next build && next start` trên `http://127.0.0.1:3000` (FastAPI `:8000`, bảo toàn nguyên trạng `9router :20128`).
- Cập nhật `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/DATA_DICTIONARY.md`.
- Lưu trọn bộ bằng chứng kiểm thử (`FINAL_REPORT.md`, `TEST_RESULTS.json`, ảnh chụp trước–sau) tại `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/<RUN_ID>/`.

---

## PHẦN 3 — LUỒNG PHỤ THUỘC, QUẢN TRỊ RỦI RO & CỔNG KIỂM CHỨNG BẮT BUỘC

### 3.1. Biểu đồ Thứ tự Thực thi & Phụ thuộc Giữa Các Giai đoạn

```mermaid
flowchart LR
    G0["GĐ 0\nSao lưu & ADR"] --> G1["GĐ 1\nDữ liệu Đa Chi nhánh\n& Gold Lakehouse"]
    G1 --> G2["GĐ 2\nGiá gốc · Giá bán\n& Lợi nhuận Sản phẩm"]
    G1 --> G3["GĐ 3\nPhân quyền Chi nhánh\n& Nghiệp vụ Đặc thù"]
    G2 --> G4["GĐ 4\nBáo cáo Đa Chi nhánh\n& AI Xu hướng"]
    G3 --> G4
    G2 --> G5["GĐ 5\nBusiness Health\n6 Trụ cột + AI"]
    G3 --> G5
    G4 --> G6["GĐ 6\nContextual AI\n11 Trang Dữ Liệu"]
    G5 --> G6
    G4 --> G7["GĐ 7\nRedesign Dashboard\n& Smart Filters"]
    G5 --> G7
    G6 --> G7
    G7 --> G8["GĐ 8\nQA 5 Vai Trò · Red-Team\nAI Live · Deploy :3000"]
```

### 3.2. Bảng Quản Trị Rủi Ro Kỹ Thuật & Nghiệp Vụ

| Rủi ro tiềm ẩn | Mức độ | Biện pháp phòng ngừa bắt buộc trong thiết kế |
|---|---|---|
| **Rò rỉ dữ liệu chéo chi nhánh** qua query param, cache AI, hoặc export báo cáo | **P0 (Nghiêm trọng)** | Mọi query DB/DuckDB/AI/Export đều đi qua hàm duy nhất `resolve_user_location_scope` + `assert_location_id_permitted`; khóa cache AI (`SHA-256`) luôn băm kèm `user_location_scope_key`; tự động thu hồi phiên khi Admin đổi chi nhánh của user; kiểm Red-Team bắt buộc ở GĐ 3 & GĐ 8. |
| **Lộ giá gốc (`cost_price`) cho thu ngân / nhân viên không đủ quyền** | **P1 (Cao)** | Lọc tước trường `cost_price`, `unit_profit`, `gross_margin_pct`, `cogs`, `gross_profit` ngay tại tầng serializer Backend dựa trên quyền `finance:view_cost`, không chỉ ẩn ở UI. |
| **Đánh đồng lợi nhuận gộp ước tính với lợi nhuận ròng kế toán** | **P1 (Cao)** | Lưu và hiển thị tường minh `cost_basis_source` (`Giá vốn bình quân thực tế` vs `Giá gốc danh mục tham chiếu`), hiển thị `% độ phủ giá gốc`, tuyệt đối không gán `NULL -> 0`, và giữ chú thích "Lợi nhuận gộp trước chi phí vận hành" ở UI, PDF và AI prompt. |
| **Gọi LLM thụ động gây chậm trang, tốn hạn mức hoặc lỗi 429 trên `9router`** | **P1 (Cao)** | Kiến trúc bắt buộc `0` LLM call khi mở trang; mọi điểm chạm AI dùng 2 tầng (tín hiệu 0-LLM trước → LLM on-demand khi user bấm) + SHA-256 Response Cache + `LocalAiRateLimiter` + LLMOps daily quota. |
| **AI bịa số liệu lợi nhuận hoặc bị `verifier.py` chặn nhầm** | **P1 (Cao)** | Mở khóa có kiểm soát từ khóa giá vốn/lợi nhuận gộp trong `verifier.py` CHỈ KHI turn đã đăng ký chứng cứ trong `EvidenceLedger`; mọi số liệu trong phản hồi AI đều phải đối chiếu qua `EvidenceLedger` để gán `VERIFIED_GROUNDED`. |
| **Vỡ `390` bài `pytest` hoặc gãy hợp đồng `apps/mobile/` đang ổn định** | **P1 (Cao)** | Mọi cột mới đều nullable hoặc có default an toàn; giữ nguyên các endpoint & role cũ (`admin`, `manager`, `analyst`, `viewer`), chỉ bổ sung trường mở rộng tương thích ngược và chạy regression test ngay sau từng giai đoạn. |
| **Làm gián đoạn `9router :20128` hoặc lệch cổng `:3000/:8000`** | **P0 (Nghiêm trọng)** | Không chạy lệnh kill tiến trình `node`/`python` đại trà; luôn kiểm tra PID đích trước khi restart `:3000/:8000` và xác nhận `http://localhost:20128/` sống sau mỗi mốc triển khai. |

### 3.3. Quy Trình Điều Phối Chạy Từng Giai Đoạn (Stage Gate Protocol)

Khi bắt đầu thực thi kế hoạch này, thực hiện **tuần tự từng giai đoạn một** theo đúng vòng lặp 4 bước chuẩn:

1. **Khởi động giai đoạn (`Plan -> Code`):** Đọc lại đúng mục của giai đoạn đó trong file này, kiểm tra `git status` sạch và `9router :20128` đang sống.
2. **Triển khai lát cắt dọc đầy đủ:** Migration/Model → Service/Business Logic → API `/api/v1` + Pydantic Schema → BFF Allowlist → Frontend UI (`DESIGN.md`) → Unit/Integration Tests.
3. **Chạy Gate kiểm chứng thực tế:** Chạy đủ lệnh kiểm thử của giai đoạn (`pytest`, `npm run test:unit`, `npm run lint`, `npm run typecheck`, `npm run build` khi chạm UI) và **chỉ chuyển giai đoạn tiếp theo khi 100% Gate báo `PASS` sau lần sửa cuối**.
4. **Báo cáo ngắn gọn cuối giai đoạn:** Ghi nhận rõ đã làm gì, file đã tạo/sửa, kết quả test thực tế, và đề xuất chuyển sang giai đoạn kế tiếp.

### 3.4. Bộ Prompt Thực Thi Chi Tiết Theo Từng Giai Đoạn (`docs/orchestration/prompts/v5/`)

Toàn bộ 9 prompt thực thi độc lập, sẵn sàng copy/chạy tuần tự kèm cổng kiểm chứng Gate và tệp bàn giao (`handovers/V5-P0..P8.md`) được lưu tại [prompts/v5/README.md](prompts/v5/README.md):

| Giai đoạn | Mã Prompt | Tệp Prompt |
|---|---|---|
| **GĐ 0** | `V5-P0` | [V5-P0-baseline-backup-and-adr.md](prompts/v5/V5-P0-baseline-backup-and-adr.md) |
| **GĐ 1** | `V5-P1` | [V5-P1-branch-first-data-and-gold-lakehouse.md](prompts/v5/V5-P1-branch-first-data-and-gold-lakehouse.md) |
| **GĐ 2** | `V5-P2` | [V5-P2-product-cost-price-and-profitability.md](prompts/v5/V5-P2-product-cost-price-and-profitability.md) |
| **GĐ 3** | `V5-P3` | [V5-P3-branch-rbac-and-operations.md](prompts/v5/V5-P3-branch-rbac-and-operations.md) |
| **GĐ 4** | `V5-P4` | [V5-P4-multi-branch-reports-and-embedded-ai-trend.md](prompts/v5/V5-P4-multi-branch-reports-and-embedded-ai-trend.md) |
| **GĐ 5** | `V5-P5` | [V5-P5-business-health-engine-and-ai-diagnosis.md](prompts/v5/V5-P5-business-health-engine-and-ai-diagnosis.md) |
| **GĐ 6** | `V5-P6` | [V5-P6-pervasive-contextual-embedded-ai.md](prompts/v5/V5-P6-pervasive-contextual-embedded-ai.md) |
| **GĐ 7** | `V5-P7` | [V5-P7-dashboard-redesign-and-smart-filters.md](prompts/v5/V5-P7-dashboard-redesign-and-smart-filters.md) |
| **GĐ 8** | `V5-P8` | [V5-P8-full-qa-redteam-ai-live-and-deploy.md](prompts/v5/V5-P8-full-qa-redteam-ai-live-and-deploy.md) |

---

> **Gợi ý bước tiếp theo:** Bạn có thể mở [prompts/v5/README.md](prompts/v5/README.md) để chọn chạy từng prompt một (ví dụ nhắn *"Thực thi `V5-P0` và `V5-P1`"*), hoặc góp ý chỉnh sửa chi tiết trước khi bắt đầu triển khai!
