# PRODUCTS-17 — Danh mục sản phẩm và tồn kho

## A. Metadata

- Task **PRODUCTS-17**, priority **P1**, ngày **2026-11-23**, giao một agent duy nhất, làm M0–M6.
- Nền đã có: Auth/RBAC (`AUTH-16`), Sales import (`SALES-11`/`DATA-15`), AI live và UI tiếng Việt đời thường.
- Web `http://127.0.0.1:3000`, FastAPI `127.0.0.1:8000`, PostgreSQL `5433`.
- Không cần dữ liệu doanh nghiệp thật để triển khai và kiểm thử. Nếu chưa có dữ liệu thật, dùng fixture/schema cô lập; không seed database ứng dụng.

## B. Mục tiêu

Xây dựng danh mục sản phẩm và tồn kho thật để các phân tích sau này có thể trả lời được:

- Sản phẩm nào đang có trong danh mục?
- Sản phẩm thuộc nhóm nào, đang bán hay ngừng bán?
- Tồn kho hiện tại là bao nhiêu?
- Giá vốn và giá bán có được khai báo không?
- Sản phẩm nào cần người quản lý xem xét?

## C. Phạm vi V1

- PostgreSQL: danh mục sản phẩm, danh mục ngành hàng, tồn kho hiện tại, lịch sử điều chỉnh tồn kho tối thiểu.
- API `/api/v1/products/*` và `/api/v1/inventory/*`, Pydantic strict, OpenAPI, phân trang/lọc/tìm kiếm.
- Web route mới `Sản phẩm & tồn kho` hoặc khu vực phù hợp trong `/sales`, dùng tiếng Việt đời thường.
- Import CSV sản phẩm/tồn kho hai bước preview/confirm, chống trùng và ghi provenance.
- Liên kết `product_id` hiện có trong Sales nhưng không phá dữ liệu đơn hàng cũ.
- RBAC: admin/manager được thêm và điều chỉnh; analyst/viewer chỉ xem theo quyền.
- Trạng thái loading/empty/error/retry, responsive, keyboard và visual QA.

## D. Dữ liệu và tính đúng đắn

- Không tự đổi dữ liệu mẫu thành dữ liệu thật. Classification/provenance giữ ở Backend/docs, không hiển thị thuật ngữ kỹ thuật lên UI.
- Không ghi đè tên/giá tại thời điểm giao dịch trong `sales_order_items` khi cập nhật danh mục hiện tại.
- Giá tiền dùng Decimal; currency và precision phải rõ; không tự quy đổi ngoại tệ.
- Tồn kho không được suy ra từ doanh thu nếu chưa có giao dịch nhập/xuất được xác nhận.
- Điều chỉnh tồn kho phải có người thực hiện, thời điểm, lý do và số lượng trước/sau; không xóa lịch sử.
- Giá vốn, tồn kho an toàn, điểm đặt hàng lại và lead time là dữ liệu chưa xác nhận; ghi giả định vào `UNCONFIRMED_REQUIREMENTS.md`.

## E. API đề xuất

- `GET /api/v1/products`: tìm kiếm, lọc danh mục/trạng thái, phân trang.
- `GET /api/v1/products/{id}`: chi tiết sản phẩm và tồn kho hiện tại.
- `POST /api/v1/products/preview`: preview CSV sản phẩm.
- `POST /api/v1/products/preview/{id}/commit`: xác nhận nhập danh mục.
- `PATCH /api/v1/products/{id}`: admin/manager cập nhật tên, danh mục, giá bán, trạng thái.
- `GET /api/v1/inventory`: tồn kho theo sản phẩm/danh mục, lọc mức tồn.
- `POST /api/v1/inventory/adjustments`: admin/manager điều chỉnh tồn kho có lý do.
- `GET /api/v1/inventory/{product_id}/history`: lịch sử điều chỉnh phân trang.

Giữ BFF allowlist chặt, Origin/Content-Type/cookie/Bearer, giới hạn body và ID; không để browser gọi Backend trực tiếp.

## F. Giao diện

- Tên hiển thị dễ hiểu: `Sản phẩm`, `Danh mục`, `Giá bán`, `Giá vốn`, `Tồn kho`, `Trạng thái`, `Lịch sử điều chỉnh`.
- Không hiển thị API, Backend, database, Parquet, checksum, namespace, mã migration hoặc mã lỗi.
- Bảng desktop và card mobile; bộ lọc thật; drawer chi tiết; form thêm/chỉnh sửa có validation.
- Nếu chưa có bản ghi: hiển thị `Chưa có sản phẩm` và nút nhập dữ liệu thật; không tạo số liệu giả.
- Không tạo nút chỉnh sửa/xóa không có hành vi; xóa sản phẩm nên là ngừng bán/ẩn khỏi danh mục, giữ lịch sử.

## G. M0–M6

### M0 — Baseline

Đọc handover AUTH-16/DATA-15, schema Sales, kiểm tra DB app counts và hash data/model. Không seed app DB và không thay admin.

### M1 — Domain/schema/contract

Chốt ERD, khóa, trạng thái, Decimal/currency, provenance và giả định nghiệp vụ. Cập nhật architecture/decisions/unconfirmed requirements.

### M2 — Migration/backend

Tạo Alembic migration an toàn; service/repository/router/schema; permission matrix theo RBAC; transaction, constraints, idempotency và audit adjustment.

### M3 — Import và liên kết Sales

Preview/confirm CSV sản phẩm/tồn kho, chống trùng/conflict, không làm thay đổi snapshot Sales lịch sử. Kiểm tra product_id không tồn tại được báo rõ.

### M4 — Web UI/BFF

Xây màn hình danh mục/tồn kho thật theo UI-14; cập nhật nav, BFF, types/client; tất cả copy tiếng Việt đời thường.

### M5 — Kiểm thử

PostgreSQL schema cô lập: migration downgrade/upgrade, RBAC, duplicate/conflict, Decimal, adjustment audit, concurrent update, rollback và không mất dữ liệu Sales.

Chạy:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Browser E2E thật tại 1440/768/375: admin/manager thao tác, analyst/viewer chỉ xem, import preview/confirm, điều chỉnh tồn kho, reload và error/retry; không console/page/5xx.

### M6 — Bàn giao

Cập nhật `docs/orchestration/progress/PRODUCTS-17.md`, `handovers/PRODUCTS-17.md`, `evidence/PRODUCTS_17_RESULTS.json`, `DATA_DICTIONARY.md`, `PROJECT_STATUS.md` và trạng thái orchestration.

## H. Definition of Done

1. Danh mục sản phẩm và tồn kho là chức năng thật, không còn placeholder.
2. RBAC được kiểm tra ở Backend; dữ liệu Sales lịch sử không bị thay đổi.
3. Import/điều chỉnh có validation, audit và chống trùng.
4. UI đời thường, không lộ thuật ngữ kỹ thuật, responsive và accessible.
5. Full gate và browser E2E đạt sau lần sửa cuối.
6. Khi chưa có dữ liệu doanh nghiệp, app DB vẫn sạch và trạng thái chờ dữ liệu được ghi trung thực.

**Bắt đầu M0 ngay và cập nhật tiến độ sau từng mốc.**
