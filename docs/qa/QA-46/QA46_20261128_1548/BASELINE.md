# Baseline Hạ Tầng, Phiên Bản Nguồn & Khả Năng Khôi Phục — `QA-46A` (`QA46_20261128_1548`)

## 1. Kế Thừa Từ Đợt Kiểm Chứng Tổng Thể `VERIFY-45`

- **Lượt chạy kế thừa:** `V45_20261128_1320` ([LATEST_RUN.json](../../VERIFY-45/LATEST_RUN.json), [QA46_HANDOFF.md](../../VERIFY-45/V45_20261128_1320/QA46_HANDOFF.md)).
- **Số phát hiện gốc kế thừa (`origin_issue_refs`):** `24` (`V45-0001` .. `V45-0024`: `1 P0`, `12 P1`, `8 P2`, `3 P3`). Mọi phát hiện tại `QA-46A` liên quan tới lỗi gốc từ `VERIFY-45` đều bảo toàn tham chiếu `origin_issue_refs`.

## 2. Dấu Vân Tay Nguồn & CSDL Trước Khi Bắt Đầu `QA-46A`

- **Git state:** Nhánh `main` chưa có commit lịch sử (`UNBORN_MAIN_NO_COMMITS`).
- **Dấu vân tay mã nguồn & cấu hình ứng dụng (`app_code_sha256`, `763` tệp ngoài `docs/`):**
  `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`
- **Alembic migration head:** `20261128_0044` (`208` bảng trong `public` của `retail_decision_ai`).
- **Nguồn dữ liệu phân tích đang hoạt động (`source_namespace`):** `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`, `snapshot_id = snap_ace19adddebb442dca41`, `snapshot_version = 27`, kỳ `2024-11-24` .. `2026-11-23`, `730` ngày).
- **Mô hình dự báo đang hoạt động:**
  - Legacy root H=7: `model_ridge_20261123_203921_168508_afaa92`
  - Scoped suite Champion: `suite_20261125_015345_081834_325dda`
- **Số liệu chuẩn bất biến của CSDL chính trước khi thao tác UI:**
  - `auth_users` quản trị đang hoạt động: `["admin"]` (`id = 1` — bất khả xâm phạm).
  - `sales_orders`: `student_retail_v2_1 = 41.136`, `default_retail = 1.800`.
  - `stock_balances`: `student_retail_v2_1 = 360` dòng (`SUM(on_hand_quantity) = 4.039`), `default_retail = 360` dòng (`SUM(on_hand_quantity) = 8.537`).
- **Các tiến trình đang chạy:**
  - `9router`: `http://localhost:20128/` (`PID 11268` — **BẢO VỆ TUYỆT ĐỐI**)
  - Web Next.js: `http://127.0.0.1:3000` (`PID 30700`)
  - FastAPI Backend: `http://127.0.0.1:8000` (`PID 35972`)
  - PostgreSQL 18: `127.0.0.1:5433` (`PID 8360`, CSDL chính `retail_decision_ai`, CSDL kiểm thử cô lập `retail_decision_ai_test`).

## 3. Chiến Lược An Toàn & Khôi Phục Khi Thao Tác CRUD Qua Giao Diện

1. **Tách biệt phạm vi kiểm thử UI:**
   - Khi thử tạo/sửa/lưu trữ/xóa qua giao diện thật trên `:3000` (ví dụ: bố cục Dashboard cá nhân, mẫu báo cáo, kịch bản What-if/Monte Carlo, cuộc hội thoại AI, tài liệu nội bộ `KNOWLEDGE-51`, quy tắc cảnh báo/giao việc thử, sản phẩm/nhà cung cấp/đơn nháp mang mã `QA46-*` hoặc trong tổ chức kiểm thử riêng `ten_qa46_audit`), mọi bản ghi đều mang tiền tố `QA46` rõ ràng, không chạm vào `41.136` đơn lịch sử, không xuất kho/nhận hàng làm lệch `SUM(stock_balances) = 4.039` của `student_retail_v2_1` (các thao tác xuất/nhập/trả hàng làm đổi tồn kho được kiểm chứng trên phạm vi tổ chức/kho QA riêng hoặc hoàn nguyên đối xứng và đối chiếu lại `4.039` cuối đợt).
2. **Sổ cái theo dõi (`TEST_DATA_LEDGER.csv`):** Ghi nhận đầy đủ mọi thực thể đã tạo/sửa/xóa trên UI và trạng thái dọn dẹp/khôi phục sau khi kết thúc Giai đoạn 1.
