# Bản đồ tham chiếu Odoo 20.0

Mã phát hiện (ON, PR, POS, INV, DATA, UI) được giải thích trong [báo cáo kiểm toán](ODOO_GAP_AUDIT.md). Thứ tự làm nằm trong [kế hoạch triển khai](ODOO_ADOPTION_PLAN.md).

## 1. Nguồn và giấy phép

| Hạng mục | Giá trị |
| --- | --- |
| Kho mã | `github.com/odoo/odoo`, nhánh `20.0` |
| Commit | [`5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`](https://github.com/odoo/odoo/tree/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9), ngày 2026-12-21 |
| Truy cập | 2026-12-22, giờ Việt Nam |
| Tài liệu | [Odoo 20.0](https://www.odoo.com/documentation/20.0/) |
| Cách dùng | Chỉ đọc. Không cài, không chạy, không chép mã |

Module đã đọc: `sale`, `sale_stock`, `stock`, `purchase`, `purchase_stock`, `product`, `uom`, `point_of_sale`, `stock_account`, `payment`, `product_expiry`, và phần tồn khả dụng của `website_sale_stock`. Với `account` và `website_sale` chỉ kiểm tra giấy phép; báo cáo không dựa vào hành vi nào của hai module này.

**Giấy phép.** Cả 14 module trên khai `LGPL-3` trong `__manifest__.py`, và [LICENSE](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/LICENSE) của kho là LGPLv3. Kế hoạch **viết lại theo kiến trúc Retail**, không chép mã. Nếu sau này có người muốn chép một đoạn, phải giữ thông báo bản quyền, ghi nguồn và commit, và xem xét nghĩa vụ LGPL cho phần chép trước khi gộp. Không suy ra giấy phép này cho bản Enterprise hay addon của bên thứ ba.

## 2. Ma trận đối chiếu

### Bán hàng, thanh toán, hoàn trả

| Nghiệp vụ | Retail hiện tại | Odoo tham khảo | Khác biệt | Phương án áp dụng | Ưu tiên |
| --- | --- | --- | --- | --- | --- |
| Số đã trả của đơn | Cộng dồn vào `paid_amount_vnd` | [`_compute_amount_paid`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L930-L935): tổng giao dịch thành công | Odoo không thể cộng trùng vì không có ô cộng dồn | Tính từ tổng sự kiện chuyển khoản, bảng này đã có chỉ mục duy nhất theo mã (ON-01) | P1 |
| Đủ tiền thì xác nhận | Xét từng khoản, bù thêm vẫn kẹt | [`_check_amount_and_confirm_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/payment_transaction.py#L119-L140): xét tổng | Odoo cho trả nhiều lần | Xét đủ tiền theo tổng; ngoại lệ có trạng thái đích (ON-07) | P2 |
| Hoàn tiền | Gọi cổng rồi mới lưu | [`_refund`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L828-L850): tạo bản ghi con trước, giữ khi lỗi | Retail mất dấu khi hết thời gian chờ | Commit trước khi gọi, tra cứu thay vì gửi lại (ON-06) | P1 |
| Chuyển trạng thái giao dịch | Đã có kiểm trạng thái ở IPN | [`_update_state`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L1210): khai rõ trạng thái nguồn được phép | Màn nhân viên của Retail chưa có bảng tương tự | Một bảng chuyển trạng thái dùng chung cho nhân viên, webhook và IPN | P2 |
| Hủy đơn | Tạo yêu cầu hoàn, đơn vẫn mở | [`_action_cancel`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale_stock/models/sale_order.py#L247-L262): hủy phiếu giao chưa xong | Retail vẫn giao được sau khi hủy | Khóa bước giao, chuyển đơn sang `CANCELLED` khi duyệt (ON-02) | P1 |
| Trả hàng | Yêu cầu trả, không giới hạn số lần | [`action_return_all`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_picking.py#L853-L866): trừ phần đã trả | Retail chỉ cập nhật số đã trả khi nhập lại hàng tốt | Tăng số đã trả cho mọi dòng đã nhận (ON-02, ON-08) | P1 |
| Trả hàng tại quầy | Có trần số lượng và số tiền | [`refunded_qty`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_order.py#L432-L436) theo từng dòng | Tương đương, Retail tốt | Giữ, dùng làm mẫu cho đơn online | Giữ |
| Thời hạn trả hàng | Không thấy giới hạn số ngày trong module `commerce` | [`_is_portal_return_allowed`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale_stock/models/sale_order.py#L274-L284): số ngày cấu hình | Odoo cần bật cấu hình công ty | Thêm số ngày cho phép trả vào chính sách cửa hàng | P3 |
| Trả nợ sau | Không có | [`add_payment`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_order.py#L1035-L1039) và phương thức [ghi nợ](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_config.py#L1239-L1252) | Odoo gắn với kế toán | Phiếu thu chỉ ghi thêm, không dựng kế toán (POS-02) | P2 |
| Ngày đơn | Người dùng nhập, chấp nhận 2099 | [`_prepare_confirmation_values`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L1681-L1690): lấy giờ máy chủ | Retail cần ghi lùi ngày hợp lệ | Chặn tương lai, ghi lùi cần quyền (POS-01) | P2 |
| Báo giá | Tính trực tiếp, không lưu | [`action_quotation_send`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L1531) và hạn báo giá | Odoo phục vụ bán hàng có thương lượng | Không làm, trừ khi có khách mua sỉ cần báo giá | Không làm |

### Kho và mua hàng

| Nghiệp vụ | Retail hiện tại | Odoo tham khảo | Khác biệt | Phương án áp dụng | Ưu tiên |
| --- | --- | --- | --- | --- | --- |
| Lô khi chuyển kho | Mất lô và hạn tại nơi nhận | [Lô trên dòng dịch chuyển](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move_line.py#L50) | Phụ thuộc cấu hình theo dõi lô của sản phẩm | Bảng nối dòng chuyển với lô (INV-01) | P1 |
| Hàng quá hạn | Quy tắc khác nhau giữa các màn | [Khả dụng bằng 0 sau `removal_date`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product_expiry/models/stock_quant.py#L30-L36) | Odoo có mốc ngừng bán trước hạn dùng | Một hàm tính số bán được cho mọi nơi (INV-04) | P2 |
| Xuất theo hạn | Có FEFO | [`_get_removal_strategy_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product_expiry/models/stock_quant.py#L24-L28) | Tương đương | Giữ | Giữ |
| Kiểm kê khi sổ đã đổi | Cờ đối chiếu lại ghi đè số đếm | [Hộp xung đột hai lựa chọn](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/wizard/stock_inventory_conflict.py#L16-L24) | Retail thiếu lựa chọn giữ chênh lệch | Thêm `KEEP_DIFFERENCE` và `KEEP_COUNT` (INV-02) | P2 |
| Hủy phiếu kho | Không có API hủy | [`action_cancel`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_picking.py#L832) khi chưa xong, [`_create_return`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_picking.py#L1009) khi đã xong | Bản 20.0 dùng phiếu kho thường, nối về phiếu gốc | Hủy nháp, trả về nơi gửi (INV-05) | P2 |
| Giao thiếu | Chặn nhận vượt, cho nhận từng phần | [`_create_backorder`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_picking.py#L1432) | Retail giữ một phiếu với số còn lại, đơn giản hơn | Giữ | Giữ |
| Nguồn số tồn | `StockBalance` và hai bảng chiếu cũ | [`_update_available_quantity`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1078): một nơi | Bảng chiếu có thể lệch | Khóa theo sản phẩm, rồi bỏ dần bảng chiếu (INV-03) | P2 |
| Hàng hỏng | Đơn online không ghi gì | [Dịch chuyển `is_scrap`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L139) | Odoo có vị trí phế phẩm | Nhập vào lô cách ly (ON-08) | P2 |
| Hủy đơn mua đã nhận một phần | Chặn hủy, phải dùng thao tác đóng đơn | [`button_cancel`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/purchase_stock/models/purchase_order.py#L221-L232): giữ phiếu đã nhận, hủy phần còn lại | Retail chặt hơn, rõ hơn | Giữ | Giữ |
| Duyệt đơn mua | Chỉ duyệt đơn chờ | [`_approval_allowed`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/purchase/models/purchase_order.py#L1339-L1346): ngưỡng số tiền cho duyệt hai cấp | Retail chưa có ngưỡng | Chỉ làm khi doanh nghiệp xác nhận cần | P3 |
| Tồn cho cửa hàng online | Theo cửa hàng, có giữ hàng 15 phút | [`_get_free_qty`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/website_sale_stock/models/product_product.py#L9): tồn trừ phần đã giữ | Tương đương | Giữ, thêm quy tắc lô thống nhất | Giữ |

### Sản phẩm, đơn vị, giá vốn

| Nghiệp vụ | Retail hiện tại | Odoo tham khảo | Khác biệt | Phương án áp dụng | Ưu tiên |
| --- | --- | --- | --- | --- | --- |
| Giá theo quy cách | Giá gốc áp cho cả thùng | [`_is_applicable_for`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L509-L511) giới hạn đơn vị, [`_compute_price`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L569) đổi đơn vị | Retail bỏ qua hệ số | Dòng giá không có biến thể chỉ áp cho đơn vị gốc (PR-01) | P1 |
| Hiệu lực giá | Không đóng được giá đang mở | [`date_start`, `date_end`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L35-L41) | Odoo cho sửa tự do; Retail nên giữ lịch sử | "Thay giá từ ngày" tự đóng giá cũ (PR-02) | P2 |
| Thứ tự ưu tiên giá | Chi nhánh, chuỗi, biến thể, danh mục | [`_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L12): phạm vi hẹp trước, số lượng tối thiểu lớn trước | Retail chưa có giá theo số lượng | Giữ thứ tự; giá sỉ theo số lượng là năng lực mới | P3 |
| Đổi đơn vị | Hệ số thập phân; quầy đòi số nguyên, online làm tròn | [`_compute_quantity`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/uom/models/uom_uom.py#L142-L172): số thực, mặc định làm tròn **lên** | Làm tròn khác nhau giữa hai kênh Retail | Online cũng đòi hệ số nguyên (RISK-04), không thêm module đơn vị | P3 |
| Sửa đơn vị gốc | Luôn cho phép | [`_update_uom`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/product.py#L779-L802): chặn nếu lẫn đơn vị, còn lại đổi 1:1 và cảnh báo | Odoo cũng không chặn tuyệt đối | Đổi 1:1 cần xác nhận khi đã có sổ kho (PR-03) | P2 |
| Mã vạch | Không duy nhất, không có cho thùng | [Mã vạch quy cách](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_uom.py#L15-L27) | Odoo kiểm chéo với sản phẩm | Chỉ mục duy nhất và mã vạch cho biến thể (PR-04) | P3 |
| Định giá khi xuất | Chỉ kênh quầy trừ quỹ giá vốn | [`_action_done`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L247-L256): mọi dịch chuyển | Online bỏ sót | Một hàm định giá xuất kho dùng chung (DATA-01) | P1 |
| Bình quân gia quyền | Quỹ tiền chia số lượng đã xác minh | [`_run_avco`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product.py#L378): tính lại theo chuỗi giao dịch | Retail cập nhật tức thời, nhanh hơn nhưng có thể còn dư | Giữ cách hiện tại, thêm bất biến quỹ về 0 (INV-06) | P2 |
| Giá vốn hàng trả | Quầy hoàn đúng giá lúc bán | [`_get_value_from_returns`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L704): lấy từ dịch chuyển gốc | Tương đương ở quầy | Áp cùng cách cho online (DATA-01) | P1 |
| Khai giá vốn đầu kỳ | Không có đường ra | [`product.value`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product_value.py#L4-L30): giá đặt tay có lịch sử | Retail cố ý không đoán giá | Khai có chứng từ và người duyệt (DATA-04) | P2 |

### Giao diện, quyền và phân tích

| Nghiệp vụ | Retail hiện tại | Odoo tham khảo | Khác biệt | Phương án áp dụng | Ưu tiên |
| --- | --- | --- | --- | --- | --- |
| Biết đơn đang ở đâu | Nhãn trạng thái | [Thanh trạng thái](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/views/sale_order_views.xml#L408) | Odoo hiện cả các bước còn lại | Thanh bước theo từng hình thức nhận (UI-01) | P3 |
| Mở chứng từ liên quan | Đơn quầy có; đơn online chưa đủ | [Nút đếm](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/views/stock_picking_views.xml#L204) | | Nút đếm phiếu chuyển, tiền, trả hàng (UI-01) | P3 |
| Phân quyền | Tenant, phạm vi chi nhánh, vai trò | Quy tắc theo công ty | "Công ty" của Odoo không phải tenant, cũng không phải chi nhánh | **Không áp dụng.** Giữ mô hình Retail | Không làm |
| Báo cáo và dự báo | Gold có phiên bản, DuckDB và Parquet | Đọc dữ liệu vận hành | Kiến trúc khác nhau | **Không áp dụng.** Sửa đường công bố của Retail (DATA-02) | Không làm |

## 3. Những gì không nên mang về

- **Khung ORM, mô hình module và cách kế thừa của Odoo.** Retail đã có service, schema và kiểm thử riêng.
- **Vị trí ảo cho nhà cung cấp, khách, phế phẩm.** Sổ kho Retail đã phân loại bằng `movement_type`.
- **Kế toán kép đầy đủ.** Chưa có nhu cầu được xác nhận. Phiếu thu và lịch sử giá vốn đủ cho các lỗi hiện có.
- **Chuỗi phiếu kho nhiều bước** (lấy, đóng gói, giao). Cửa hàng nhỏ không cần; việc gộp xác nhận với xuất kho tại quầy là hợp lý.

## 4. Giới hạn đối chiếu

- Hành vi Odoo được suy từ mã, không từ chạy thử. Nhiều điểm phụ thuộc cấu hình (theo dõi lô, hạn dùng, phương thức giá vốn, cổng thanh toán).
- Chưa đọc hết các module kế thừa; một addon khác có thể thay đổi hành vi nêu ở đây.
- Với `_refund`, đã xác minh bản ghi con được tạo trước khi gọi cổng. **Chưa** xác minh có commit cơ sở dữ liệu ở thời điểm đó hay không.
- Không tìm thấy tương đương trực tiếp cho: hạn mức chiết khấu theo vai trò, đối soát kho hằng ngày, công bố Gold có phiên bản.
