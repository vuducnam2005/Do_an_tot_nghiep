# Đối Soát Nghiệp Vụ, Kế Toán & Toàn Vẹn Dữ Liệu Sau Khắc Phục (`BUSINESS_RECONCILIATION.md`)

- **Mã đợt kiểm toán:** `QA46_20261128_1548` — Giai đoạn 2 (`QA-46B`)
- **Thời điểm đối soát cuối:** `2026-11-29T10:22:00+07:00`
- **Cơ sở dữ liệu vận hành chuẩn:** PostgreSQL 18 `retail_decision_ai` (`alembic_version = 20261128_0044`, `208` bảng `public`)
- **Kho phân tích chuẩn:** DuckDB + Apache Parquet (`Gold` snapshot đang hoạt động `suite_20261125_015345_081834_325dda`, nguồn `student_retail_v2_1`, phân loại nội bộ `DEMO_SYNTHETIC_DATA`)

---

## 1. Đối Soát Chéo 3 Tầng: DuckDB Gold ↔ PostgreSQL ↔ Giao Diện Trình Duyệt Antigravity (`:3000`)

| Chỉ số / Bất biến nghiệp vụ | Giá trị gốc (SQL / DuckDB Oracle) | Trước khi sửa (`QA-46A`) | Sau khi sửa (`QA-46B` trên `:3000`) | Kết quả |
| --- | --- | --- | --- | --- |
| Tổng doanh thu thuần (`student_retail_v2_1`, kỳ chuẩn) | **`4.618.756.400 ₫`** | `/dashboard`: `4.618.756.400 ₫`; `/analytics`: **liệt khung xương** | `/dashboard`, `/analytics` & `SnapshotModal` khớp **`4.618.756.400 ₫`** | **KHỚP 100%** |
| Tổng số đơn hàng phân tích (`student_retail_v2_1`) | **`41.136`** đơn (`181.756` đơn vị) | `/analytics` không hiển thị được | `/dashboard` & `/analytics` khớp **`41.136`** đơn / **`181.756`** đơn vị | **KHỚP 100%** |
| Tồn kho khả dụng (`student_retail_v2_1`, `360` dòng `stock_balances`) | **`4.039`** khả dụng == **`4.039`** sở hữu (`0` giữ chỗ, `0` đi đường) | `DashboardSnapshotModal` báo sai **`Khả dụng: 0`** (`QA46-0008`) | `/dashboard` (`D10`), `/inventory` và `DashboardSnapshotModal` đều khớp **`4.039`** | **KHỚP 100%** |
| Tổng tồn toàn bảng `stock_balances` (`student_retail_v2_1` + `default_retail`) | `4.039 + 8.537` = **`12.576`** đơn vị | `12.576` đơn vị | `12.576` đơn vị (bảo toàn nguyên vẹn sau toàn bộ retest) | **BẢO TOÀN 100%** |
| Tổng sự kiện bất thường hoạt động (`student_retail_v2_1`) | **`49`** sự kiện (`scope_type IS NULL`) | `DashboardSnapshotModal` báo sai **`0`** sự kiện (`QA46-0008`) | `/dashboard` và `DashboardSnapshotModal` đều khớp **`49`** sự kiện | **KHỚP 100%** |
| Drill-down danh mục `/sales?q=Bánh%20kẹo` | **`14.708`** đơn — **`1.770.252.600 ₫`** (`38,3%` tổng doanh thu) | Trả về **`0` dòng** do bỏ qua cột `category` (`QA46-0033`) + cắt chữ số tiền | Trả đúng **`14.708`** đơn, thẻ KPI hiển thị trọn vẹn **`1.770.252.600 ₫`** (`retest_10b`) | **KHỚP 100%** |
| Chặn ô công thức độc hại CSV (`=CMD|' /C calc'!A0`) trên `/sales` | Phải từ chối 100% ô tiền tố `=`, `+`, `-`, `@` | Bỏ lọt `1` dòng hợp lệ, cho bấm nhập (`QA46-0002`) | Báo **`Dòng lỗi: 2`**, **`Dòng hợp lệ: 0`**, khóa nút **`Xác nhận nhập dữ liệu`** (`retest_10`) | **ĐẠT AN TOÀN** |

---

## 2. Kiểm Định Hạch Toán Bể Giá Vốn Bình Quân Gia Quyền (`QA46-0001` — `P0`)

- **Quy tắc bất biến:**
  1. Khi xuất điều chuyển (`StockTransfer` `DISPATCHED` -> `RECEIVED`) $q$ đơn vị có giá vốn bình quân đơn vị $c_{\text{src}}$ từ Kho nguồn $A$ sang Kho đích $B$:
     $$\Delta V_A = -q \cdot c_{\text{src}}, \quad \Delta V_B = +q \cdot c_{\text{src}} \implies \Delta V_{\text{toàn chuỗi}} = 0$$
     Giá vốn bình quân mới tại Kho $B$ được cập nhật nguyên tử theo bình quân gia quyền lượng tồn trước nhận và lượng thực nhận.
  2. Khi chốt kiểm kê (`Stocktake`) hoặc điều chỉnh tồn kho (`StockAdjustment`) chênh lệch $\Delta q \neq 0$: bể giá vốn tại điểm kho cập nhật nguyên tử $\Delta V = \Delta q \cdot c_{\text{unit}}$ trong cùng giao dịch CSDL với `StockBalance` và `StockLedgerEntry`.
- **Bằng chứng kiểm thử tự động:** `services/api/tests/test_qa46b_remediation.py::test_qa46_0001_transfer_stocktake_cost_pool_conservation` xác nhận chuyển `2` đơn vị giá vốn `70.000 ₫` từ Kho 1 sang Kho 2 bảo toàn tuyệt đối tổng giá trị vốn tồn kho toàn chuỗi và cập nhật chính xác đơn giá vốn bình quân tại Kho 2 (`PASSED`).

---

## 3. Kiểm Định Tồn Dư Điều Chuyển & Phiên Chụp Mô Phỏng (`QA46-0016` — `P1`)

- **Monte Carlo đa điểm (`SIMULATION-66`):** Lượng điều chuyển nội bộ từ kho cho sang kho nhận được khấu trừ một-đối-một khỏi tồn dư kho cho trong từng lượt mô phỏng (`_evaluate_policy_trials`), triệt tiêu hoàn toàn lỗi nhân đôi tồn dư ảo.
- **Ghim phiên chụp Gold (`SIMULATION-66`):** Khi phiên chụp Gold hoạt động thay đổi so với `pinned_snapshot_id` của nghiên cứu mô phỏng, thao tác chuyển thành đề xuất quyết định bị chặn `409 SIMULATION_SNAPSHOT_STALE`.
- **Trần tồn dư khi chỉnh tay (`REPLENISH-34`):** Tổng lượng điều chuyển gộp theo cặp `(donor_location_id, product_id)` vượt tồn dư khả dụng của kho nguồn bị chặn `422/409 TRANSFER_EXCEEDS_DONOR_SURPLUS` (`test_qa46_0016_simulation_stale_snapshot_and_donor_surplus_cap` `PASSED`).

---

## 4. Nhật Ký Dọn Dẹp Tài Khoản QA & Toàn Vẹn Chuỗi Kiểm Toán (`AUDIT-67`)

- Trong quá trình kiểm thử lại trên trình duyệt Antigravity (`78a6145b`), đội kiểm thử sử dụng tài khoản tạm có tiền tố rõ ràng `qa46b_retest_admin` để xác minh đăng nhập, RBAC, chụp phiên xem Dashboard và kiểm tra `/audit`, `/settings`, `/analytics`.
- Sau khi hoàn tất kiểm thử:
  - Đã xóa sạch phiên đăng nhập (`auth_sessions`) và bản chụp thử nghiệm (`dashboard_snapshots`) do `qa46b_retest_admin` tạo.
  - Do trigger bất biến `prevent_central_audit_mutation()` của `AUDIT-67` bảo vệ tuyệt đối bảng `central_audit_events` chống sửa/xóa lịch sử kiểm toán, tài khoản `qa46b_retest_admin` được thu hồi vĩnh viễn bằng cách đặt `is_active = False`, `is_admin = False`, `role = 'viewer'` và khóa mật khẩu ngẫu nhiên 32 byte (tương tự quy trình chuẩn của `VERIFY-45` và `QA-46A`).
  - **Đối soát trạng thái cuối cùng trên `retail_decision_ai`:**
    - Quản trị viên đang hoạt động: **`["admin"]`** (`admin1=admin:active=True`, mật khẩu gốc không đổi).
    - Số tài khoản `qa46*` đang hoạt động: **`0`** (`qa_active=0`).
    - Chuỗi băm `SHA-256` của `central_audit_events`, hiện vật Gold `suite_20261125_015345_081834_325dda` và mô hình dự báo hoạt động: **nguyên vẹn 100%**.
