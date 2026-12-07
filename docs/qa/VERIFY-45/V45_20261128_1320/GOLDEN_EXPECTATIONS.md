# Kỳ Vọng Chuẩn Độc Lập (`GOLDEN_EXPECTATIONS.md`)

- **Run ID:** `V45_20261128_1320`
- **Dấu vân tay mã nguồn (`app_code_sha256`):** `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`
- **Nguyên tắc Oracle độc lập:** Mọi số liệu chuẩn dưới đây được tính trực tiếp từ tệp Parquet gốc / bảng PostgreSQL cơ sở bằng truy vấn DuckDB SQL và số học `Decimal` Python độc lập (`scratch/v45_independent_oracle_and_negative_probes.py`), **tuyệt đối không lấy kết quả từ API/service đang được kiểm thử làm kỳ vọng**.

---

## 1. Bộ dữ liệu chuẩn đang hoạt động (`student_retail_v2_1`)

- **Phân loại nguồn (`data_classification`):** `DEMO_SYNTHETIC_DATA` (`is_demo = true`; không đổi thành `REAL_DATA`, đồng thời không hiển thị nhãn "demo/giả lập" trên UI sản phẩm).
- **Phiên chụp Gold hoạt động:**
  - `snapshot_id`: `snap_ace19adddebb442dca41` (`snapshot_version = 27`)
  - `gold_run_id`: `gold_20261123T203819603477Z_43ea0e64`
  - `data_fingerprint`: `2e9c05e9840295041c1868b92bebc8534c4729d6fbdcd7d4169f7d36ee0cd486`
  - `period_start .. period_end`: `2024-11-24` .. `2026-11-23` (`730` ngày quan sát liên tục).
- **Các tổng bất biến toàn kỳ (đối chiếu khớp 100% giữa Silver Parquet, 5 bảng Gold Parquet và PostgreSQL `sales_orders`):**
  - **Số dòng giao dịch hợp lệ (`silver_valid_lines`):** `126.465` dòng
  - **Số đơn hàng duy nhất (`COUNT(DISTINCT order_id)`):** `41.136` đơn
  - **Tổng cộng đơn duy nhất từng danh mục (`SUM(category.order_count)` — chứng minh tính không cộng tính):** `109.737` (`> 41.136` do một đơn hàng có nhiều ngành hàng; hệ thống bắt buộc hiển thị `41.136` đơn, không cộng nhầm thành `109.737`).
  - **Tổng sản lượng bán (`SUM(quantity)`):** `181.756` đơn vị
  - **Tổng doanh thu gộp (`SUM(quantity * unit_price)`):** `4.618.756.400` VND
  - **Giá trị đơn trung bình (`AOV = 4.618.756.400 / 41.136`):** `112.280,15` VND (`ROUND_HALF_UP` đồng nguyên: `112.280` VND)
  - **Tổng tỷ trọng doanh thu 10 danh mục (`SUM(revenue_share_pct)`):** `100,0%`
  - **Ánh xạ chi nhánh vật lý lịch sử (`D09`):** `0,0%` (`status = NOT_APPLICABLE` — không lấy kho tồn làm doanh thu chi nhánh).
- **Đối chiếu kỳ 30 ngày cuối (`2026-10-25..2026-11-23`) so với 30 ngày liền trước (`2026-09-25..2026-10-24`):**
  - Doanh thu 30 ngày hiện tại: `206.799.600` VND (`8.276` đơn vị)
  - Doanh thu 30 ngày liền trước: `206.530.300` VND (`8.206` đơn vị)
  - Tỷ lệ thay đổi doanh thu: `+0,13%` (`(206.799.600 - 206.530.300) / 206.530.300 * 100`)
- **Top 5 sản phẩm toàn kỳ (xếp theo `revenue DESC, units DESC, product_id ASC`):**
  1. `DA22-P-0052` — *Gạo thơm túi 5kg*: `285.627.400` VND (`1.976` đơn vị)
  2. `DA22-P-0025` — *Bánh quy bơ 120g*: `223.141.400` VND (`8.625` đơn vị)
  3. `DA22-P-0087` — *Sữa tắm chai 250ml*: `199.465.000` VND (`2.550` đơn vị)
  4. `DA22-P-0050` — *Gạo trắng túi 5kg*: `195.039.300` VND (`2.399` đơn vị)
  5. `DA22-P-0085` — *Dầu gội chai 180ml*: `193.562.400` VND (`3.391` đơn vị)

---

## 2. Kỳ vọng Sổ Kho & Dự báo Chuẩn (`retail_decision_ai` & `data/models/`)

- **Đối soát Sổ cái Tồn kho (`stock_balances` vs `SUM(stock_ledger_entries.quantity_delta)`):**
  - `student_retail_v2_1`: `360` dòng cân đối, tổng tồn thực tế `4.039 == 4.039`, `0` dòng âm tồn.
  - `default_retail`: `360` dòng cân đối, tổng tồn thực tế `8.537 == 8.537`, `0` dòng âm tồn (`1.800` đơn / `667.340.000` VND / `12.621` đơn vị).
- **Mô hình dự báo tổng doanh thu hoạt động (`active_model.json`):**
  - `active_model_id`: `model_ridge_20261123_203921_168508_afaa92` (`protocol_version = "target-aware-h7-v1"`, `9/9` tệp khớp SHA-256).
  - Ngày cắt nguồn (`cutoff_date`): `2026-11-23`; cửa sổ dự báo `H=7`: `2026-11-24` .. `2026-11-30` (`total_forecast_revenue = 44.407.062` VND).
  - Mức tin cậy danh nghĩa (`nominal_confidence_level`): `0,80` (`80%`, `SPLIT_CONFORMAL`), `0 <= lower_bound <= predicted_revenue <= upper_bound` tại cả 7 bước.
  - Sai số kiểm định độc lập (`wape_holdout`): `0,1204` (`12,04%`, hoặc theo gói đa phạm vi `suite_20261125_015345_081834_325dda`) — **bắt buộc hiển thị là sai số dự báo, tuyệt đối không tính `100 - WAPE = 87,96%` hay chép `97,4%` gọi là "độ chính xác"**.

---

## 3. Kỳ vọng Fixture Nghiệp Vụ Chuẩn A/B (Kiểm thử Vòng Khép Kín Tiền – Tồn – Giá Vốn)

Dùng trong kiểm thử chuỗi tích hợp cô lập (`CHAIN-02` trên `TEST_DATABASE_URL`):
- **Khởi tạo:**
  - `Store 1` (`CN-Q1`): Mặt hàng `A` mở sổ `0` đơn vị (để kiểm chứng độ phủ giá vốn `FULL_VERIFIED` `100%`) hoặc tách riêng mặt hàng `C` mở sổ `10` đơn vị (`UNVERIFIED_OPENING_COST` -> giá vốn giữ `NULL`, không gán `0 VND`); mặt hàng `B` nhập mua xác thực `20` đơn vị @ giá vốn `20.000` VND.
  - Giá bán niêm yết: `A = 100.000` VND, `B = 50.000` VND.
- **Bước 1 — Đơn mua hàng (`PO`) & Nhập kho từng phần (`PURCHASE-29`):**
  - Tạo & duyệt `PO` cho `Store 1` mua `20` đơn vị `A` @ `70.000` VND -> `on_hand(A)` giữ nguyên `0`, `pending_po_inbound(A) = 20`.
  - Ghi sổ phiếu nhận hàng từng phần (`GoodsReceipt`) `20` đơn vị `A`: batch 1 nhận `10` @ `60.000` VND, batch 2 nhận `10` @ `80.000` VND (hoặc 2 PO/phiếu nhận) -> `on_hand(A) = 20`, quỹ giá vốn xác thực `1.400.000` VND -> **đơn giá vốn bình quân gia quyền = `70.000` VND/đơn vị**.
- **Bước 2 — Đơn bán vận hành nhiều dòng (`SALES-30`):**
  - Lưu nháp (`DRAFT`) đơn bán `A × 3 + B × 2`: `on_hand` chưa trừ (`A=20, B=20`).
  - Xác nhận (`CONFIRMED`): xuất kho nguyên tử `SALE_ISSUE` -> `on_hand(A) = 17`, `on_hand(B) = 18`; **số đơn = `1`**, sản lượng = `5`, doanh thu thuần = `3 × 100.000 + 2 × 50.000 = 400.000` VND; giá vốn ghi nhận tại lúc xuất = `3 × 70.000 + 2 × 20.000 = 250.000` VND; **lợi nhuận gộp trước trả hàng = `150.000` VND**.
  - Sửa giá bán danh mục `A` lên `120.000` VND sau khi chốt đơn: hóa đơn đã chốt giữ bất biến `400.000` VND.
- **Bước 3 — Khách trả hàng từng phần (`FINANCE-31`):**
  - Trả `1` đơn vị `A` tình trạng nguyên vẹn (`RESTOCKABLE`), hoàn tiền `100.000` VND:
    - `on_hand(A)` tăng lên `18`; đảo đúng giá vốn lịch sử lúc xuất `70.000` VND (dù có nhập lô mới giá khác!).
    - Doanh thu thuần sau hoàn trả = `300.000` VND; giá vốn thuần xác thực = `250.000 - 70.000 = 180.000` VND; **lợi nhuận gộp sau hoàn trả = `120.000` VND**.
  - Trả vượt số lượng còn lại (`> 2` đơn vị `A`) hoặc hoàn tiền vượt mức đã thu (`> 300.000` VND): bị chặn `409`/`422`.
- **Bước 4 — Điều chuyển nội bộ (`STOCK-28`):**
  - Xuất chuyển `2` đơn vị `A` từ `Store 1` sang `Store 2`:
    - Lúc đang đi đường (`IN_TRANSIT`): `Store 1 on_hand(A) = 16`, `in_transit = 2`, `Store 2 on_hand(A) = 0`; tổng hàng sở hữu = `16 + 2 + 0 = 18` (bảo toàn tuyệt đối, không tự sinh thêm tồn).
    - Lúc `Store 2` nhận đủ (`RECEIVED`): `Store 1 on_hand(A) = 16`, `in_transit = 0`, `Store 2 on_hand(A) = 2`; tổng sở hữu = `18`.
