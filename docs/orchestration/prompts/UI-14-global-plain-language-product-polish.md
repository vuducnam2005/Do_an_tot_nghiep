# UI-14 — Làm sạch toàn bộ UI, dùng ngôn ngữ đời thường và hoàn thiện giao diện để xem trực tiếp

## A. Metadata

- Task **UI-14**, priority **P1**, ngày **2026-11-23**, giao cho **một agent duy nhất**, làm tuần tự M0–M6.
- Workspace `D:/luufilecode/DoAnTotNghiep`; Web `apps/web`; cổng người dùng duy nhất `http://127.0.0.1:3000`.
- Sau mỗi mốc phải cập nhật chat và `docs/orchestration/progress/UI-14.md` bằng tiếng Việt: đã làm, file, lệnh/test, screenshot, vấn đề còn lại và bước kế tiếp.
- Đọc `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` trước khi sửa.

## B. Vấn đề cần giải quyết

Người dùng muốn mở website và hiểu ngay nội dung. Hiện UI còn giống giao diện dành cho kỹ sư: có API, Backend, model, SDK, Gateway, DuckDB, Parquet, Gold, KPI, SKU, pipeline, classification, source layer, mã lỗi và các banner giải thích dài.

Người dùng cuối không cần biết hệ thống được xây bằng gì. UI phải giống sản phẩm hoàn chỉnh dành cho quản lý cửa hàng: rõ ràng, trực quan, ít chữ, hành động thật và không có ghi chú triển khai.

## C. Quy tắc ngôn ngữ mới

Rà toàn bộ `apps/web/src`, gồm text, badge, tooltip, placeholder, `title`, `aria-label`, empty/loading/error, footer, mobile drawer và thông báo.

### Tuyệt đối không hiển thị

- API, Backend, FastAPI, Python, Node, Next.js, SDK, Gateway, model, prompt, JSON, schema, endpoint, route, request, response.
- DuckDB, Parquet, Bronze, Silver, Gold, Lakehouse, pipeline, manifest, lineage, source layer, classification, namespace.
- KPI, SKU, AOV, `order_id`, `product_id`, `DEMO_SYNTHETIC_DATA`, `REAL_DATA`, `EXTERNAL_RESEARCH_DATA`.
- Grounded AI, AI status, API status, công tắc sinh, khóa API, tên model, tên biến môi trường.
- `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, tên phase/task, tên fixture và tên file nội bộ.
- Các banner kiểu “Minh bạch dữ liệu gửi đi”, “chưa đủ dữ liệu để kết luận...” đặt cố định trên đầu trang.
- Mã lỗi kỹ thuật như `503`, `AI_PROVIDER_ERROR`, `SOURCE_MISMATCH`, `AUTHENTICATION_REQUIRED`.

### Từ thay thế dễ hiểu

| Không dùng | Dùng |
|---|---|
| KPI | Chỉ số chính |
| SKU | Mã sản phẩm |
| AOV | Giá trị trung bình mỗi đơn |
| order_id | Mã đơn hàng |
| Gold/Parquet/DuckDB | Dữ liệu phân tích |
| API trực tuyến | Đang hoạt động |
| AI status | Trạng thái trợ lý |
| Backend unavailable | Không thể tải dữ liệu, thử lại |
| Source/data classification | Nguồn dữ liệu |
| Grounded AI | Trợ lý phân tích |
| Model/SDK/Gateway | Xoá khỏi UI |

Nếu một nhãn không giúp người dùng hoàn thành công việc, xoá nó thay vì viết thêm giải thích.

## D. Phạm vi màn hình phải rà

- `/login`, `/change-password`.
- `/dashboard`.
- `/analytics`.
- `/data-quality`.
- `/sales`.
- `/forecasting`.
- `/assistant`.
- `/decisions`.
- `/settings`.
- AppShell, sidebar, header, footer, mobile drawer, trạng thái kết nối.

Không được chỉ sửa `/assistant` rồi báo hoàn thành. Phải tìm và làm sạch toàn bộ user-facing UI.

## E. Quy tắc thiết kế trực quan

- Dùng Retail Signal hiện có: navy `#102A43`, cobalt `#2457D6`, teal `#0F766E`, amber tiết chế, nền `#F4F7FB`, surface trắng, Be Vietnam Pro.
- Bố cục gọn, có phân cấp thị giác rõ, không card lồng card vô hạn, không khối giải thích dài, không khoảng trắng chết.
- Header trang chỉ gồm breadcrumb ngắn, tiêu đề rõ và một mô tả tối đa một câu.
- Mỗi trang có một hành động chính dễ nhận ra.
- Card chỉ dùng để hiển thị dữ liệu hoặc hành động; không dùng card làm tài liệu kỹ thuật.
- Tất cả số tiền, số lượng và phần trăm dùng định dạng dễ đọc, không thuật ngữ viết tắt.
- Icon Lucide 16/20px, nhãn tiếng Việt, focus-visible, keyboard navigation.
- Responsive tại 375×812, 768×1024, 1440×900; không tràn ngang.

## F. Copy mong muốn theo từng khu vực

### AppShell

- Tên menu: `Tổng quan`, `Phân tích`, `Chất lượng dữ liệu`, `Dữ liệu bán hàng`, `Dự báo`, `Trợ lý phân tích`, `Hỗ trợ quyết định`, `Cài đặt`.
- Bỏ badge `Sớm có` nếu route đã có màn hình; nếu tính năng thật sự chưa có, dùng `Chưa sẵn sàng` và nút không được giả hoạt động.
- Bỏ `API trực tuyến`; nếu cần giữ trạng thái, chỉ dùng chấm xanh `Đang hoạt động`.
- Footer chỉ giữ tên sản phẩm và slogan, không giữ endpoint hoặc tên công nghệ.

### Dashboard/Analytics

- `Tổng doanh thu`, `Số đơn hàng`, `Số lượng đã bán`, `Giá trị trung bình mỗi đơn`.
- `Xu hướng doanh thu`, `Sản phẩm bán chạy`, `Phân bổ theo danh mục`.
- Không hiển thị `KPI`, `SKU`, `Gold Parquet`, `DuckDB`, tên file hoặc nguồn kỹ thuật.

### Sales

- Dùng `Đơn hàng`, `Mã đơn hàng`, `Sản phẩm`, `Số lượng`, `Đơn giá`, `Thành tiền`, `Lịch sử nhập dữ liệu`.
- Giữ wizard nhập CSV hoạt động thật nhưng copy chỉ hướng dẫn người dùng chọn file, kiểm tra lỗi và xác nhận.
- Không hiển thị checksum, namespace, batch ID, manifest, Bronze/Silver/Gold.

### Forecasting/Decisions

- Dùng `Dự báo`, `Mức dự kiến`, `Khoảng thời gian`, `Cảnh báo`, `Căn cứ`, `Giới hạn thông tin`.
- Không hiển thị tên model, MAE/RMSE/MAPE, artifact, baseline, data split hoặc thuật ngữ nghiên cứu trên màn hình chính.
- Những thông tin khoa học vẫn giữ trong tài liệu kỹ thuật/evidence.

### Assistant

- Tiêu đề `Trợ lý phân tích`.
- Subtitle tối đa một câu: `Hỏi về doanh thu, đơn hàng và sản phẩm trong kỳ phân tích.`
- Layout desktop hai cột: phạm vi phân tích bên trái, đặt câu hỏi bên phải; kết quả nằm bên dưới.
- Textarea rỗng khi mở, không đặt câu hỏi kiểm thử mặc định.
- Dùng `Gợi ý câu hỏi`, `Gửi câu hỏi`, `Kết quả phân tích`, `Thử lại`.
- Xoá toàn bộ card trạng thái model/API/SDK/Gateway và khối “Minh bạch dữ liệu gửi đi”.
- Câu trả lời hiển thị text thật từ Backend; chỉ thêm dòng ngắn `Kết quả AI mang tính tham khảo.`.

### Settings/Auth/Error

- Xoá chú thích Argon2id, Backend, PostgreSQL, API và tên công nghệ khỏi UI.
- Lỗi người dùng thấy: `Không thể tải dữ liệu. Vui lòng thử lại.` hoặc câu tương ứng ngắn gọn.
- Mã lỗi và chi tiết kỹ thuật chỉ ghi log/evidence, không render.

## G. Hành vi không được giả lập

- Không đổi API/backend để che chữ; chỉ đổi UI copy và presentation, giữ metadata thật trong API.
- Không hardcode số liệu, không fake loading/success, không tự gửi form.
- Các nút `Thử lại`, `Tải lại`, `Đặt lại bộ lọc`, `Gửi câu hỏi`, `Retry` phải có hành vi thật.
- Không đổi `DEMO_SYNTHETIC_DATA` thành `REAL_DATA` chỉ để giấu nguồn trên UI.
- Không render raw response HTML/Markdown từ AI.

## H. M0–M6

### M0 — Audit

Đọc source, screenshot, design system và tìm toàn bộ chuỗi kỹ thuật trong user-facing UI. Kiểm tra git status/diff trước sửa. Lưu baseline trong `tmp/ui-14`.

### M1 — Chốt copy

Lập bảng thay thế copy theo mục C/F. Xác định string nào là UI, string nào là metadata kỹ thuật được phép giữ.

### M2 — Làm sạch toàn bộ UI

Sửa AppShell, header, footer, login, dashboard, analytics, sales, forecasting, decisions, assistant, settings và error states. Không bỏ sót mobile/ARIA/tooltip.

### M3 — Thiết kế lại Assistant

Thiết kế lại `/assistant` thành workspace hai cột đẹp, gọn, không ghi chú kỹ thuật, textarea rỗng và kết quả AI thật.

### M4 — Visual QA

Mở website thật tại `http://127.0.0.1:3000`, kiểm tra từng route bằng Playwright và chụp ảnh 375/768/1440. Dùng mắt kiểm tra hierarchy, spacing, contrast và lỗi copy.

### M5 — Kiểm thử

Chạy full gate:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Chạy lint/typecheck/build/unit và browser E2E thật. Kiểm tra không có chuỗi cấm trong body, accessibility tree, tooltip hoặc screenshot.

### M6 — Bàn giao

Cập nhật:

- `docs/orchestration/progress/UI-14.md`.
- `docs/orchestration/handovers/UI-14.md`.
- `docs/orchestration/evidence/UI_14_RESULTS.json`.
- `docs/PROJECT_STATUS.md` và các file trạng thái orchestration.

Ghi rõ file thay đổi, lệnh đã chạy, test counts, route/viewport đã kiểm tra và screenshot. Không tự commit/push/deploy hoặc gán `USER_APPROVED`.

## I. Definition of Done

1. Người dùng mở `http://127.0.0.1:3000` và hiểu nội dung mà không cần biết API, model, Backend hay kiến trúc hệ thống.
2. Không còn chú thích kỹ thuật hoặc thuật ngữ chuyên môn khó hiểu trên bất kỳ user-facing surface nào.
3. Toàn bộ UI dùng tiếng Việt đời thường, ngắn và rõ.
4. `/assistant` được thiết kế lại đẹp, gọn, responsive và dùng AI thật.
5. Mọi nút/bộ lọc/retry hoạt động thật.
6. Full gate và browser QA đạt sau lần sửa cuối.
7. Metadata/provenance/security vẫn chính xác trong Backend/API/docs.

**Bắt đầu M0 ngay. Làm đến đâu cập nhật đến đó và luôn mở cổng 3000 để người dùng xem trực tiếp.**
