# DECISIONS-18 — Hỗ trợ quyết định dựa trên doanh thu, dự báo và tồn kho

## A. Metadata

- Task **DECISIONS-18**, priority **P1**, ngày **2026-11-23**, giao một agent duy nhất, làm M0–M6.
- Nền đã có: Sales-11/DATA-15, Products-17, Auth-16 RBAC, Gemini live và UI-14.
- Web `http://127.0.0.1:3000`, FastAPI `127.0.0.1:8000`, PostgreSQL `5433`.
- Không triển khai đặt hàng tự động, không tự thay đổi tồn kho, không tự gửi thông báo hoặc giao dịch.

## B. Mục tiêu

Sau khi người dùng nhập danh mục và tồn kho, trang `Hỗ trợ quyết định` phải giúp quản lý hiểu:

- sản phẩm nào bán tốt nhưng tồn kho thấp;
- mức tồn hiện tại so với ngưỡng đã cấu hình;
- xu hướng bán gần đây và khoảng thời gian dự báo;
- cảnh báo nào cần người quản lý xem xét;
- căn cứ số liệu và giới hạn của từng cảnh báo.

Mọi đề xuất chỉ là hỗ trợ tham khảo, luôn cần người quản lý duyệt thủ công.

## C. Quy tắc nghiệp vụ

- Không tự suy tồn kho từ doanh thu nếu không có snapshot tồn kho.
- Không gọi thống kê đơn giản là AI; tách rõ số liệu, dự báo ML và diễn giải Gemini.
- `cost_price`, `reorder_point`, `safety_stock`, `lead_time` là giả định chưa xác nhận; ghi rõ trong tài liệu, không bịa giá trị doanh nghiệp.
- Không sinh số lượng nhập hàng nếu thiếu các dữ liệu cần thiết; hiển thị `Chưa đủ thông tin để đề xuất`.
- Không dùng model cũ nếu provenance/currency/source snapshot không khớp; giữ guard `SOURCE_MISMATCH`.
- Không tự động ghi lại quyết định; nếu thêm lưu ghi chú, cần endpoint và quyền thật.

## D. Phạm vi

- Backend endpoint đọc dữ liệu Products/Inventory/Sales/Forecast hiện hành, trả cảnh báo có căn cứ và giới hạn.
- Cập nhật `/decisions` từ placeholder/logic cũ thành giao diện thật nếu cần; UI tiếng Việt đời thường, không hiển thị API/model/Parquet/mã rule.
- Bộ lọc sản phẩm/danh mục/khoảng thời gian; loading/empty/error/retry.
- AI chỉ giải thích context tổng hợp qua `/api/v1/ai/insights`, không tự ra quyết định và không nhận raw transactions.
- RBAC: analyst/manager/admin xem; chỉ manager/admin được thao tác xác nhận nội bộ nếu feature đó được phê duyệt.

## E. M0–M6

### M0 — Kiểm tra dữ liệu

Xác minh Products-17 đã migrate, trạng thái counts, provenance và snapshot đang active. Nếu products/inventory chưa được nhập, ghi `PENDING_USER_ACTION`, không tạo dữ liệu giả trong DB app; vẫn tiếp tục test schema cô lập.

### M1 — Chốt contract

Ghi rõ công thức cảnh báo, số ngày quan sát, cách xử lý ngày thiếu/quantity 0, currency và giới hạn dữ liệu trong `DECISION_SUPPORT.md`, `DATA_DICTIONARY.md`, `UNCONFIRMED_REQUIREMENTS.md`.

### M2 — Backend

Tạo service/repository/router/schema với SQL parameterized, snapshot nhất quán, provenance checks, quyền RBAC và error envelope. Không chạy pipeline nặng trong HTTP request.

### M3 — Tích hợp Forecast/AI

Đọc forecast hiện có chỉ khi source fingerprint khớp; build context AI giới hạn KPI/tồn kho/tóm tắt sản phẩm, không raw order. Timeout/rate limit/error phải fail-closed.

### M4 — UI

Thiết kế `/decisions` thành màn hình cảnh báo dễ hiểu: thẻ tổng quan, bảng sản phẩm cần xem xét, căn cứ, giới hạn, trạng thái đã xem. Không có nút duyệt/đặt hàng giả.

### M5 — Kiểm thử

PostgreSQL schema test: empty inventory, zero stock, high stock, missing product, source mismatch, date gaps, permissions, concurrent read, no mutation. Browser thật 1440/768/375 với products/inventory fixtures cô lập và Gemini live tối đa 3 calls.

Chạy:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

### M6 — Bàn giao

Cập nhật `docs/orchestration/progress/DECISIONS-18.md`, `handovers/DECISIONS-18.md`, `evidence/DECISIONS_18_RESULTS.json`, tài liệu nghiệp vụ và trạng thái dự án. Không commit/push/deploy/USER_APPROVED.

## F. Definition of Done

1. Cảnh báo dựa trên Sales + Products + Inventory thật, không hardcode.
2. Có provenance, source mismatch và thiếu dữ liệu rõ ràng.
3. UI dễ hiểu, không thuật ngữ kỹ thuật, responsive và accessible.
4. Không tự thay đổi tồn kho/đặt hàng/ra quyết định thay người quản lý.
5. Full gate và browser E2E đạt sau lần sửa cuối.

**Bắt đầu M0 sau khi người dùng nhập `products_master.csv` và `inventory_snapshot.csv` trong `/products`.**
