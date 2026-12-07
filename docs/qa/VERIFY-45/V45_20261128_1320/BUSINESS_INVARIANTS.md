# Danh Mục Bất Biến Nghiệp Vụ & Hệ Thống (`BUSINESS_INVARIANTS.md`)

- **Run ID:** `V45_20261128_1320`
- Tài liệu này quy định các bất biến toán học, tài chính, tồn kho, bảo mật và AI được kiểm chứng độc lập trong `VERIFY-45`.

## 1. Bất biến Tiền tệ, Doanh thu & Đơn hàng

1. **INV-FIN-01 (`Decimal` VND nguyên):** Mọi phép tính tiền tệ vận hành (giá bán, chiết khấu dòng, chiết khấu toàn đơn phân bổ, thuế GTGT, hoàn tiền, ngân sách) sử dụng `Decimal` với `ROUND_HALF_UP` về đồng nguyên (`1 VND`), không dùng `float` gây lệch lẻ đồng; tổng chiết khấu phân bổ các dòng luôn bằng chính xác tổng chiết khấu toàn đơn.
2. **INV-FIN-02 (Không âm & Bất biến lịch sử):** Doanh thu thuần mỗi dòng `>= 0 VND`; sửa bảng giá sản phẩm (`PRODUCT-57`) hoặc sửa/dừng chiến dịch khuyến mãi (`MARKETING-62`) không bao giờ sửa ngược hóa đơn bán đã chốt (`CONFIRMED`) hay đơn lịch sử (`sales_orders`).
3. **INV-FIN-03 (Tính không cộng tính của số đơn duy nhất):** Một đơn hàng có $k > 1$ dòng mặt hàng chỉ tính là **1 đơn duy nhất** (`COUNT(DISTINCT order_id)`). Không cộng gộp số đơn duy nhất qua các danh mục chồng lấn (`109.737 != 41.136`) và không đối chiếu cộng gộp `order_count` theo mặt hàng/danh mục trong `FORECAST-65` (`NON_ADDITIVE_DISTINCT_ORDERS`).
4. **INV-FIN-04 (Mẫu số bằng 0 & So kỳ tương đương):** Khi doanh thu/sản lượng kỳ đối chiếu bằng `0` hoặc chưa có quan sát, tỷ lệ tăng trưởng `%` phải trả `null` (`Chưa xác định`), không trả `Infinity`, `NaN` hay `100%` giả.
5. **INV-FIN-05 (Giá vốn & Trả hàng `FINANCE-31`):**
   - Tồn mở sổ chưa có chứng từ mua giữ `verified_unit_cost = NULL` (`UNVERIFIED_OPENING_COST`), **tuyệt đối không gán giá vốn `0 VND`** làm biên lợi nhuận giả `100%`.
   - Hàng khách trả nguyên vẹn (`RESTOCKABLE`) nhập lại kho và đảo đúng đơn giá vốn gốc tại thời điểm xuất bán (`original_unit_cost_base`).
   - Hàng khách trả hỏng (`DAMAGED`) ghi đối ứng nhập lỗi & xóa sổ hao hụt để tồn khả dụng thay đổi ròng bằng `0` và không giảm giá vốn đã tiêu hao.
   - Chặn tuyệt đối trả vượt số lượng mua hoặc hoàn tiền vượt số tiền thực thu.

## 2. Bất biến Tồn kho, Mua hàng & Bổ sung hàng

6. **INV-STK-01 (Bảo toàn sổ cái kho `STOCK-28`):** Với mọi `(source_namespace, location_id, product_id)`, `on_hand_quantity == SUM(stock_ledger_entries.quantity_delta) >= 0`.
7. **INV-STK-02 (Bảo toàn hàng đang chuyển & Không tính trùng `REPLENISH-34`):** Khi xuất điều chuyển `q` đơn vị, kho xuất giảm `q` và lượng `in_transit` tăng `q` (tổng hàng sở hữu toàn chuỗi không đổi); vị thế tồn kho hiệu dụng `IP = sellable + inbound_in_transit + confirmed_open_po_inbound` chỉ cộng mỗi nguồn đang về đúng 1 lần.
8. **INV-STK-03 (Ranh giới chứng từ nháp & lịch sử):** Đơn mua `DRAFT`/`APPROVED` chưa nhận hàng và đơn bán `DRAFT` không làm thay đổi `on_hand_quantity`; nhập tệp CSV/XLSX lịch sử (`HISTORICAL_FILE_IMPORT`) không trừ lùi tồn kho mở sổ; `REPLENISH-34` và `SIMULATION-66` chỉ sinh bản nháp / đề xuất (`NO AUTO-ORDER`, `auto_execution_enabled = False`).

## 3. Bất biến Lakehouse, Chất lượng dữ liệu & Dự báo ML

9. **INV-LAKE-01 (Xuất bản nguyên tử & Bảo vệ tham chiếu):** Nếu cổng chất lượng Silver/Gold thất bại hoặc vi phạm hợp đồng `BLOCK_ON_BREAKING`, phiên chụp Gold đang hoạt động không bị ghi đè; không xóa bản ghi lỗi âm thầm (phải tách vào `rejected_records` / `DLQ`); chính sách bảo lưu không xóa các phiên chụp đang được ghim bởi kịch bản, quyết định, thí nghiệm, nén gộp hoặc bản sao lưu.
10. **INV-ML-01 (Chống rò rỉ tương lai & Chọn mô hình trên Validation):** Mọi ranh giới chia tập thỏa mãn `max(target_date_prev) < min(origin_date_next)`; chuẩn hóa/đặc trưng trễ chỉ học trong tập huấn luyện từng fold; mô hình Champion được chọn duy nhất trên `Validation` (không nhìn trộm `Holdout Test`); không kéo dài dự báo `H=7` thành `H=30`.
11. **INV-ML-02 (Định nghĩa trung thực của sai số, phân vị & nhân quả):** Không gọi `100 - WAPE` là độ chính xác; dải phân vị sau sắp xếp thỏa `0 <= q10 <= q50 <= q90` (`0` điểm cắt chéo); tổng phân cấp sau đối chiếu `MinT` lệch `0` đơn vị; đóng góp đặc trưng dự báo (`is_causal_claim = False`), so sánh trước–sau (`DECISION-50`, `MARKETING-62`) và hệ số `lift` giỏ hàng (`RECOMMEND-63`) tách biệt hoàn toàn với ước lượng nhân quả (`CAUSAL-64`, nơi `uses_forecast_band_as_effect_ci = False`).

## 4. Bất biến Bảo mật, Đa tổ chức, AI & Vận hành

12. **INV-SEC-01 (Cô lập 4 vai trò, Chi nhánh `ORG-45` & Tổ chức `TENANT-69`):** Kiểm tra quyền tại Backend cho mọi truy vấn đọc/ghi/xuất tệp/job/tool AI/RAG/cache; giả mạo `X-Tenant-ID`, `X-Workspace-ID`, `?tenant_id=` bị chặn fail-closed (`403`/`404`) và ghi nhật ký kiểm toán; `source_namespace` chỉ là provenance, không thay thế `tenant_id`.
13. **INV-SEC-02 (Chuỗi kiểm toán bất biến & Không rò rỉ bí mật):** Trigger PostgreSQL `prevent_central_audit_mutation` chặn `UPDATE`/`DELETE` trên `central_audit_events`; bản sao lưu tách riêng `auth_partition.enc` mã hóa và loại trừ khóa bí mật; phản hồi lỗi HTTP không bao giờ lộ stack trace, đường dẫn máy chủ hay chuỗi DSN; Web BFF tước bỏ `access_token` và `challenge_token` khỏi JSON trả về trình duyệt.
14. **INV-AI-01 (AI có căn cứ, 0 PII & 0 gọi LLM thụ động):** Mở `/dashboard` phát sinh đúng `0` lượt gọi LLM trả phí thụ động; công cụ đọc của trợ lý không nhận/trả PII khách hàng và không chạy SQL tự do; câu trả lời hội thoại có số liệu lệch `EvidenceLedger` bị chặn `NUMERIC_MISMATCH_BLOCKED`; chi phí LLMOps ghi nhận theo token thực tế trả về (hoặc `UNKNOWN`), không lấy `max_tokens` làm mức tiêu thụ thực.
15. **INV-EXT-01 (Fail-closed với nhà cung cấp/hạ tầng ngoài chưa cấu hình):** OIDC Google/Microsoft, cổng thanh toán SaaS, thông báo đẩy `FCM/APNs/Expo`, gửi email định kỳ, driver `pymysql`/`pyodbc` và cụm `Iceberg/MinIO` khi chưa cấu hình đều trả trạng thái trung thực (`UNCONFIGURED` / `NOT_PROVISIONED` / HTTP `503`) kèm ràng buộc `CheckConstraint` ở CSDL cấm giả mạo trạng thái đã thanh toán hoặc đã gửi live.
