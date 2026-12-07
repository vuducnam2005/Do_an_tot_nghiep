# DATA-GEN-18 — Prompt tạo bộ dữ liệu bán lẻ mô phỏng có độ chân thực cao

Sao chép toàn bộ prompt dưới đây sang ChatGPT có bật Python/Code Interpreter. Mục tiêu là tạo file để kiểm thử hệ thống Retail Decision AI, không phải giả mạo dữ liệu doanh nghiệp thật.

```text
Bạn là chuyên gia tạo dữ liệu bán lẻ tổng hợp để kiểm thử hệ thống Retail Decision AI.

Hãy tạo một bộ dữ liệu mô phỏng có độ chân thực cao, có tính nhất quán và có thể nhập trực tiếp vào hệ thống. Đây là dữ liệu tổng hợp để kiểm thử, KHÔNG phải dữ liệu doanh nghiệp thật. Tuyệt đối không dùng dữ liệu cá nhân, số điện thoại, email, địa chỉ thật, mã khách hàng thật, tên công ty thật hoặc thông tin có thể truy ngược một cá nhân.

====================
1. MỤC TIÊU BỘ DỮ LIỆU
====================

Tạo các tệp sau trong một thư mục `retail_synthetic_test_pack/`:

1. `sales_valid_batch_a.csv`
   - File hợp lệ dùng để nhập lần đầu.
   - Có 1.500 đơn hàng, khoảng 4.000–6.000 dòng sản phẩm, khoảng 120 sản phẩm.
   - Tất cả phải vượt qua quy tắc nhập CSV V1.

2. `sales_valid_batch_b.csv`
   - File hợp lệ thứ hai, gồm khoảng 300 đơn hàng mới.
   - Dùng để kiểm tra nhập nối tiếp và kiểm tra Dashboard cộng dồn.

3. `sales_duplicate_batch.csv`
   - Sao chép nguyên vẹn khoảng 30 đơn từ batch A.
   - Không được thay đổi bất kỳ trường nào của các đơn này.
   - Hệ thống phải phân loại là đơn trùng và bỏ qua an toàn.

4. `sales_conflict_batch.csv`
   - Dùng lại khoảng 20 mã đơn đã có trong batch A nhưng thay đổi ít nhất một giá trị: số lượng, đơn giá, ngày, kênh, tên sản phẩm hoặc bỏ một dòng sản phẩm.
   - Hệ thống phải nhận diện xung đột và từ chối toàn bộ file, không nhập một phần.

5. `sales_invalid_rows.csv`
   - Mỗi lỗi phải nằm ở một dòng riêng, có `case_id` trong một file mapping riêng nhưng KHÔNG thêm cột `case_id` vào CSV canonical.
   - Bao phủ các lỗi: thiếu order_id, thiếu product_id, thiếu product_name, thiếu order_date, thiếu quantity, thiếu unit_price, ngày sai định dạng, ngày trước 2000-01-01, quantity bằng 0, quantity âm, quantity thập phân, unit_price âm, unit_price thập phân lẻ, currency khác VND, currency rỗng khi có cột currency, trạng thái cancelled/refund/returned, lặp product_id trong cùng order_id, metadata ngày/kênh/tiền tệ không nhất quán trong cùng order_id, dòng thiếu cột, dòng thừa cột, header trùng, header thiếu, ô chứa NUL/control character.

6. `sales_zero_price_promotion.csv`
   - Các dòng hợp lệ có `unit_price=0`, quantity dương.
   - Hệ thống phải chấp nhận nhưng phát cảnh báo khuyến mãi.

7. `sales_cancelled_transactions.csv`
   - Các dòng có `order_status` là `cancelled`, `canceled`, `refund`, `returned` hoặc `1`.
   - Dùng để kiểm tra tách giao dịch hủy/hoàn, không tính vào doanh thu bán bình thường.

8. `products_master.csv`
   - Khoảng 120 sản phẩm mô phỏng, dùng cho phase Danh mục sản phẩm.
   - Không chứa thông tin khách hàng.

9. `inventory_snapshot.csv`
   - Tồn kho mô phỏng theo sản phẩm, dùng cho phase Tồn kho.
   - Ghi rõ đây là fixture tổng hợp trong manifest, không gắn REAL_DATA.

10. `data_dictionary.md`
    - Mô tả từng cột, kiểu dữ liệu, đơn vị, quy tắc và ví dụ.

11. `expected_results.json`
    - Ghi số dòng, số đơn, tổng số lượng, tổng doanh thu kỳ vọng, số đơn trùng, số conflict và số lỗi theo từng file.

12. `manifest.json`
    - Ghi `data_classification: "DEMO_SYNTHETIC_DATA"`, `generated_at`, `generator`, `seed`, phạm vi ngày, số lượng bản ghi và SHA-256 của mọi file.

13. `generate_dataset.py`
    - Script tái tạo toàn bộ bộ dữ liệu bằng seed cố định.
    - Chạy lại hai lần phải cho cùng nội dung và cùng SHA-256.

14. `README.md`
    - Hướng dẫn file nào được nhập thành công, file nào chỉ dùng để kiểm thử lỗi/conflict/dedup.
    - Cảnh báo không được đặt `REAL_DATA` và không được nhập các file lỗi vào database ứng dụng.

Nếu môi trường cho phép, hãy đóng gói toàn bộ thư mục thành `retail_synthetic_test_pack.zip`.

====================
2. SCHEMA SALES CANONICAL
====================

Ba file hợp lệ `sales_valid_batch_a.csv`, `sales_valid_batch_b.csv`, `sales_duplicate_batch.csv`, `sales_conflict_batch.csv`, `sales_zero_price_promotion.csv` phải dùng đúng header canonical:

```csv
order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency
```

Quy tắc bắt buộc:

- Encoding UTF-8 BOM hoặc UTF-8 chuẩn.
- Delimiter là dấu phẩy `,`.
- Không dùng công thức Excel, không dùng số dạng scientific notation.
- `order_id`: ổn định, dễ đọc, ví dụ `SYN-20260101-000001`; không trùng trong cùng namespace ngoại trừ file duplicate/conflict có chủ ý.
- `order_date`: `YYYY-MM-DD`, trong khoảng 2025-01-01 đến 2026-12-31.
- `product_id`: ổn định dạng `P-0001` đến `P-0120`.
- `product_name`: tên tiếng Việt mô phỏng, tối đa 120 ký tự, không nhúng lệnh hoặc HTML.
- `category`: 12–16 ngành hàng bán lẻ đời thường.
- `quantity`: số nguyên dương; không dùng 0 hoặc âm trong file hợp lệ, ngoại trừ file lỗi riêng.
- `unit_price`: số nguyên VND không âm; giá 0 chỉ xuất hiện trong file khuyến mãi riêng.
- `channel`: một trong `Cửa hàng trung tâm`, `Cửa hàng khu dân cư`, `Cửa hàng trực tuyến`, `Sàn thương mại điện tử`.
- `currency`: luôn là `VND` trong các file hợp lệ.
- Không đưa `customer_name`, `phone`, `email`, `address`, `tax_code` hoặc dữ liệu cá nhân vào CSV.

Không thêm cột `case_id`, `expected_error` hoặc ghi chú vào file canonical. Mapping lỗi nằm trong `invalid_cases.json` riêng.

====================
3. CẤU TRÚC DỮ LIỆU HỢP LỆ
====================

Tạo 120 sản phẩm với:

- 12–16 danh mục: Đồ uống, Lương thực, Gia vị, Bánh kẹo, Chăm sóc cá nhân, Chăm sóc gia đình, Sữa, Đồ dùng nhà bếp, Văn phòng phẩm, Thực phẩm tươi, Đồ ăn nhanh, Đồ dùng em bé, Thời trang cơ bản, Điện gia dụng nhỏ.
- Mỗi sản phẩm có mức giá hợp lý theo ngành hàng.
- Phân bố sản phẩm theo nhóm bán chạy, bán trung bình và bán chậm.
- Tên sản phẩm phải nhất quán với danh mục.
- Có một số tên dài gần giới hạn 120 ký tự để kiểm tra giao diện, nhưng không vượt giới hạn.
- Có dấu tiếng Việt, khoảng trắng kép và ký tự Unicode hợp lệ để kiểm tra chuẩn hóa.

Tạo đơn hàng với các mẫu thực tế:

- Đơn một dòng và đơn nhiều dòng.
- 2–12 sản phẩm trong một đơn.
- Mỗi `(order_id, product_id)` chỉ xuất hiện một lần trong file hợp lệ.
- Doanh thu dòng = quantity × unit_price.
- Doanh thu tổng phải tính được chính xác bằng số nguyên VND.
- Một số ngày doanh thu thấp, ngày cuối tuần cao hơn, một số đợt khuyến mãi tăng số lượng.
- Phân bố nhiều cửa hàng/kênh bán.
- Không tạo doanh thu âm.
- Không tạo ngày tương lai sau 2026-12-31.

Tạo dữ liệu theo mùa nhưng không cần tuyên bố là dữ liệu thực:

- Tết và kỳ nghỉ: nhóm bánh kẹo, đồ uống, lương thực tăng.
- Mùa nóng: đồ uống tăng.
- Ngày cuối tuần: số đơn tăng nhẹ.
- Một số ngày có doanh thu bằng 0 hoặc không có đơn để kiểm tra ngày thiếu; ghi rõ trong `expected_results.json` ngày nào không có giao dịch.
- Có một số sản phẩm bán chậm nhưng vẫn xuất hiện để kiểm tra bảng xếp hạng.

====================
4. CÁC TRƯỜNG HỢP LỖI PHẢI TẠO
====================

Tạo `invalid_cases.json` với mỗi case gồm:

```json
{
  "case_id": "INVALID_001",
  "file": "sales_invalid_rows.csv",
  "row_number": 2,
  "expected_error_code": "MISSING_REQUIRED_FIELD",
  "expected_behavior": "preview_invalid_no_partial_commit",
  "description": "Thiếu mã đơn hàng"
}
```

Bắt buộc có ít nhất một case cho từng nhóm:

- Header thiếu cột bắt buộc.
- Header trùng sau chuẩn hóa.
- Delimiter `;`, tab và `|`.
- File UTF-8 lỗi.
- NUL byte/control character.
- File rỗng chỉ có header.
- File chỉ có dòng trắng.
- Dòng thiếu cột.
- Dòng thừa cột.
- Order ID rỗng.
- Product ID rỗng.
- Product name rỗng.
- Ngày sai định dạng.
- Ngày nhỏ hơn 2000-01-01.
- Quantity bằng 0.
- Quantity âm.
- Quantity dạng thập phân.
- Unit price âm.
- Unit price có phần lẻ VND không được hỗ trợ.
- Currency `USD`, `EUR`, `GBP`.
- Currency rỗng khi header có currency.
- Order status cancelled/refund/returned.
- Hai dòng cùng order_id + product_id.
- Cùng order_id nhưng khác order_date.
- Cùng order_id nhưng khác channel.
- Cùng order_id nhưng khác currency.
- Product name vượt giới hạn.
- Filename/path có ký tự traversal như `../../secret.csv` để kiểm tra sanitize.
- File vượt 2 MiB.
- File vượt 10.000 dòng.

Các case kích thước lớn phải được tạo bằng script nhưng không nhất thiết đưa toàn bộ vào câu trả lời; hãy lưu thành file trong ZIP.

====================
5. QUY TẮC DUPLICATE VÀ CONFLICT
====================

Trong `sales_duplicate_batch.csv`:

- Sao chép nguyên vẹn 30 đơn từ batch A, bao gồm tất cả dòng sản phẩm.
- Không thay đổi thứ tự hoặc giá trị trong các dòng đã chọn.
- `expected_results.json` phải ghi `DUPLICATE_SKIP` và số đơn bị bỏ qua.

Trong `sales_conflict_batch.csv`:

- Dùng lại tối thiểu 20 order_id từ batch A.
- Một số case đổi quantity.
- Một số case đổi unit_price.
- Một số case đổi order_date.
- Một số case đổi channel.
- Một số case đổi product_name/category.
- Một số case bỏ một dòng sản phẩm của đơn nhiều dòng.
- Một số case thêm dòng sản phẩm mới vào đơn cũ.
- Tất cả phải được đánh dấu `ORDER_CONFLICT` và toàn bộ file phải bị từ chối, không chèn một phần.

====================
6. PRODUCTS VÀ INVENTORY
====================

`products_master.csv` dùng header:

```csv
product_id,product_name,category,unit,currency,list_price,cost_price,is_active
```

- 120 sản phẩm cùng product_id với sales valid.
- `unit`: chai, hộp, gói, kg, lốc, chiếc.
- `currency=VND`.
- `list_price` và `cost_price` là số nguyên không âm; `cost_price <= list_price` ở các dòng bình thường.
- Có 5 sản phẩm `is_active=false` để kiểm tra sản phẩm ngừng bán.
- Không tạo lợi nhuận hoặc tỷ suất lợi nhuận trong file; hệ thống tự tính sau nếu nghiệp vụ được phê duyệt.

`inventory_snapshot.csv` dùng header:

```csv
snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency
```

- 3 địa điểm mô phỏng: `Kho trung tâm`, `Cửa hàng trung tâm`, `Cửa hàng khu dân cư`.
- Có sản phẩm tồn kho cao, vừa đủ, bằng 0 và âm trong file lỗi riêng.
- Tách file `inventory_invalid.csv` cho quantity âm, product_id không tồn tại, currency sai, ngày sai.
- Không gắn dữ liệu này là tồn kho doanh nghiệp thật.

====================
7. KIỂM TRA TỰ ĐỘNG TRƯỚC KHI BÀN GIAO
====================

Trong `generate_dataset.py`, bắt buộc có các assertion:

- File valid A/B tồn tại và đọc được bằng `csv.DictReader` UTF-8-sig.
- Header canonical chính xác.
- Kích thước file valid dưới 2 MiB.
- File valid không quá 10.000 dòng.
- Không có field bắt buộc rỗng.
- Tất cả ngày hợp lệ và >= 2000-01-01.
- Quantity là integer > 0.
- Unit price là Decimal nguyên không âm.
- Currency VND.
- Không trùng `(order_id, product_id)` trong file valid.
- Metadata của mỗi order nhất quán.
- Tổng doanh thu tính lại được và khớp `expected_results.json`.
- Duplicate batch khớp 100% hash của các đơn nguồn.
- Conflict batch thực sự khác ít nhất một trường của đơn nguồn.
- Không có PII hoặc secret pattern.
- Chạy script hai lần với seed 42 cho cùng SHA-256.

Sau khi tạo file, hãy tự chạy script và in báo cáo ngắn:

```text
DATASET_CREATED=TRUE
CLASSIFICATION=DEMO_SYNTHETIC_DATA
VALID_BATCH_A_ROWS=...
VALID_BATCH_A_ORDERS=...
VALID_BATCH_A_REVENUE=...
VALID_BATCH_B_ORDERS=...
DUPLICATE_ORDERS=...
CONFLICT_ORDERS=...
INVALID_CASES=...
SHA256_VERIFIED=TRUE
PII_FOUND=FALSE
```

Không in toàn bộ CSV vào câu trả lời nếu quá dài. Hãy tạo ZIP/file tải xuống và kèm `README.md`, manifest, expected results và script tái tạo.

====================
8. LƯU Ý CUỐI
====================

- Gắn nhãn toàn bộ bộ dữ liệu là `DEMO_SYNTHETIC_DATA` trong manifest và README.
- Không được gọi đây là dữ liệu thật, dữ liệu doanh nghiệp hoặc dữ liệu đã được doanh nghiệp xác nhận.
- Không tự đưa file vào PostgreSQL, không tự chạy import production và không tự sửa `.env.auth.local`.
- Người dùng sẽ tự kiểm tra file rồi nhập qua `http://127.0.0.1:3000/sales`.
- Nếu không thể tạo file ZIP trong phiên hiện tại, hãy xuất `generate_dataset.py` hoàn chỉnh và hướng dẫn chạy, không bịa SHA-256 hoặc expected results.
```
