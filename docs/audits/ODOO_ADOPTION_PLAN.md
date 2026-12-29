# Kế hoạch triển khai sau kiểm toán

Căn cứ: [báo cáo kiểm toán](ODOO_GAP_AUDIT.md) và [bản đồ tham chiếu Odoo](ODOO_REFERENCE_MAP.md), ngày 2026-12-22. Tài liệu này là đề xuất. Đã thực hiện: [W1-01](../orchestration/progress/ODOO-W1-01.md) và [W1-02](../orchestration/progress/ODOO-W1-02.md), ngày 2026-12-22.

## 1. Nguyên tắc chung

- Sửa bằng thành phần đang có trước. Chỉ thêm bảng khi không thể biểu diễn bằng bảng hiện tại.
- Mỗi lỗi bắt đầu bằng một test **thất bại** mô phỏng đúng kịch bản trong báo cáo, sau đó mới sửa.
- Không tự sửa số tiền, tồn hay giá vốn của dữ liệu cũ. Lập danh sách lệch để người phụ trách duyệt.
- Không đổi đường dẫn `/api/v1` đang dùng. Trường mới là tùy chọn.
- Mốc quay lui là phiên bản trước, cộng bản sao lưu cơ sở dữ liệu trước mỗi migration.

Quy mô ghi trong backlog: **N** (nhỏ, một module, không migration), **V** (vừa, nhiều module hoặc có migration), **L** (lớn, đổi luồng hoặc dữ liệu).

## 2. Các đợt

```mermaid
flowchart LR
  G1[Đợt 1: Sửa lỗi đã xác nhận] --> G2[Đợt 2: Chuẩn hóa luồng và chứng từ]
  G2 --> G3[Đợt 3: Ngoại lệ, đối soát, kiểm toán]
  G2 --> G4[Đợt 4: Giao diện theo công việc]
  G3 --> G5[Đợt 5: Năng lực mới]
```

| Đợt | Kết quả mong muốn | Điều kiện qua đợt |
| --- | --- | --- |
| 1 | Tiền, tồn, giá và doanh thu đúng ở mọi kênh | Mọi mục P1 có test hồi quy đạt |
| 2 | Mỗi thao tác có một chứng từ, một trạng thái, một đường quay lại | Không còn đơn hoặc phiếu bị kẹt |
| 3 | Sai lệch được phát hiện trong ngày | Bốn phép đối soát chạy tự động |
| 4 | Người dùng biết bước kế tiếp | Kiểm thử giao diện cho năm luồng chính |
| 5 | Chỉ làm khi chủ nghiệp vụ xác nhận nhu cầu | Có quy tắc được phê duyệt |

## 3. Backlog

### Đợt 1. Sửa lỗi đã xác nhận

| Mã | Phát hiện | Việc cần làm | Cách | Quy mô | Phụ thuộc | Ảnh hưởng | Ưu tiên |
| --- | --- | --- | --- | --- | --- | --- | --- |
| W1-01 | ON-01, 02, 05, 08 và chặn tạm ON-03, 04 | Khép kín tiền và hàng của đơn online (mục 4) | Sửa bằng mã hiện có, một chỉ mục | V | Không | API, quản trị, cửa hàng | P1 |
| W1-02 (**xong**) | PR-01, PR-05, hệ số nguyên của RISK-04 | Dòng giá không có biến thể chỉ áp cho đơn vị gốc; một hàm giá cho mọi kênh | Hàm dùng chung, một migration thêm cột | V | Không | Quầy, bảng giá | P1 |
| W1-03 (**xong**) | DATA-01, INV-06 | Một hàm định giá xuất kho cho quầy, online và trả nhà cung cấp | Tách hàm dùng chung | V | W1-01 | Lợi nhuận | P1 |
| W1-04 (**xong**) | DATA-02 | Đơn online tăng phiên bản dữ liệu, xếp hàng công bố, đúng ngày Việt Nam | Dùng lại đoạn của quầy | N | Không | Tổng quan, báo cáo, dự báo | P1 |
| W1-05 (**xong**) | INV-01 | Giữ lô và hạn khi chuyển kho, khi nhận hàng | Thêm bảng nối và hai cột tùy chọn | V | Không | Kho, mua hàng | P1 |
| W1-06 (**xong**) | ON-06 | Lưu yêu cầu hoàn trước khi gọi cổng | Đổi ranh giới giao dịch | V | W1-01 | Hoàn tiền | P1, bắt buộc trước khi bật VNPAY |
| W1-07 (**xong**) | POS-01 | Chặn ngày bán tương lai, ghi lùi cần quyền | Thêm quy tắc | N | Không | Quầy | P2 |
| W1-08 (**xong**) | INV-02 | Kiểm kê chọn giữ chênh lệch hoặc giữ số đếm | Thêm quy tắc và hộp thoại | N | Không | Kho | P2 |
| W1-09 (**xong**) | INV-03 | Khóa theo sản phẩm khi đồng bộ bảng tổng hợp | Sửa hàm chung | N | Không | Cảnh báo, báo cáo | P2 |
| W1-10 (**xong**) | INV-04 | Một hàm "bán được" cho mọi nơi, theo ngày Việt Nam (bổ sung hàng và Cố vấn đã xong ở W1-05) | Sửa nơi gọi | N | W1-05 | Quầy, kho, bổ sung hàng | P2 |
| W1-11 (**xong**) | INV-08 | Đơn online gọi `create_transfer` để dùng chung kiểm quyền | Bỏ đoạn trùng | N | W1-01 | Quyền chi nhánh | P2 |

### Đợt 2. Chuẩn hóa luồng và liên kết chứng từ

| Mã | Phát hiện | Việc cần làm | Cách | Quy mô | Phụ thuộc | Ưu tiên |
| --- | --- | --- | --- | --- | --- | --- |
| W2-01 (**xong**) | ON-03, ON-04, RISK-05 | Mở lại điều chuyển và đặt trước với đủ bước giữ, trừ kho và xử lý từ chối lịch | Thêm quy tắc, dùng phiếu kho sẵn có | L | W1-01, W1-05, W1-11 | P1 trước khi mở |
| W2-02 (**xong**) | ON-07 | Quyết định cho tiền thừa, thiếu, hoàn một phần | Thêm quy tắc và trạng thái | V | W1-01 | P2 |
| W2-03 (**xong**) | POS-02 | Phiếu thu cho đơn chưa trả | Thêm chứng từ | V | Không | P2 |
| W2-04 (**xong ở W1-05**) | INV-05 | Hủy phiếu chuyển nháp, trả hàng đang chuyển về nơi gửi | Thêm thao tác | V | W1-05 | P2 |
| W2-05 (**xong**) | PR-02 | Kết thúc giá, thay giá từ ngày | Thêm thao tác | N | W1-02 | P2 |
| W2-06 (**xong**) | PR-03, RISK-04 | Đổi đơn vị gốc cần xác nhận (hệ số nguyên đã xong ở W1-02) | Thêm quy tắc | N | Không | P2 |

### Đợt 3. Ngoại lệ, đối soát, kiểm toán

| Mã | Phát hiện | Việc cần làm | Cách | Quy mô | Phụ thuộc | Ưu tiên |
| --- | --- | --- | --- | --- | --- | --- |
| W3-01 (**xong**) | INV-07 | Tác vụ đối soát hằng ngày với bốn phép kiểm | Dùng worker sẵn có | V | Đợt 1 | P2 |
| W3-02 (**xong**) | RISK-01, RISK-02 | Test cho nhập ảnh chụp tồn; lỗi truy vấn thì từ chối thay vì mở | Test rồi sửa | N | Không | P2 |
| W3-03 (**xong**) | DATA-03, DATA-04, POS-03 | Chốt chính sách, rồi thêm doanh thu thuần, giá vốn đầu kỳ (nguồn giá online đã xong ở W1-02) | Cần quyết định trước | V | Quyết định nghiệp vụ | P2 |
| W3-04 | RISK-03 | Đo tải nhiều quầy, sau đó mới quyết định bỏ khóa toàn chuỗi | Đo trước, sửa sau | N | Không | P3 |
| W3-05 | DOC-01 và test cũ | Cập nhật tài liệu và 13 test có nguyên nhân đã rõ; kết luận 2 test còn lại | Cập nhật | N | Không | P3 |

### Đợt 4. Giao diện

| Mã | Phát hiện | Việc cần làm | Quy mô | Phụ thuộc | Ưu tiên |
| --- | --- | --- | --- | --- | --- |
| W4-01 | UI-01 | Màn đơn online: thanh bước, một nút chính, câu tác động, chọn cửa hàng từ danh sách | V | W2-01, W2-02 | P3 |
| W4-02 | UI-01 | Nút đếm chứng từ ở đơn, phiếu chuyển, đơn mua | N | Đợt 2 | P3 |
| W4-03 (**xong trong W1-04**) | DATA-02 | Từ thẻ số Tổng quan mở danh sách đơn cùng bộ lọc; hiện "có thay đổi chưa công bố" | V | W1-04 | P3 |

### Đợt 5. Năng lực mới

Chỉ làm khi có xác nhận nhu cầu.

| Mã | Năng lực | Giá trị | Cần xác nhận |
| --- | --- | --- | --- |
| W5-01 | Mã vạch cho từng quy cách (PR-04) | Quét nhanh, giảm chọn nhầm thùng và gói | Cửa hàng có dùng máy quét không |
| W5-02 | Giá sỉ theo số lượng | Tự động giá mua nhiều | Có bán sỉ không |
| W5-03 | Mốc ngừng bán trước hạn dùng | Giảm bán hàng cận hạn | Số ngày cho từng nhóm hàng |
| W5-04 | Số ngày cho phép trả hàng | Quy tắc rõ cho khách online | Chính sách đổi trả |
| W5-05 | Duyệt đơn mua theo ngưỡng tiền | Kiểm soát chi | Ngưỡng và người duyệt |

## 4. Gói đầu tiên: W1-01, khép kín tiền và hàng của đơn online

> **Đã thực hiện ngày 2026-12-22.** Kết quả, bằng chứng kiểm thử và phần chưa làm: [ODOO-W1-01](../orchestration/progress/ODOO-W1-01.md).
> Thay đổi so với kế hoạch bên dưới:
>
> - Chỉ mục duy nhất áp dụng cho cả yêu cầu hủy `REQUESTED` và `APPROVED_AWAITING_RETURN`.
> - Migration `20261229_0062` cho phép ghi kết quả `REJECTED` cho từng dòng hàng trả.
> - Không chỉ ẩn hai lựa chọn ở trang thanh toán: API danh mục, giỏ hàng và báo phí giao cũng không còn mời đặt trước hoặc điều chuyển. Công tắc duy nhất là `OPEN_FULFILLMENT_MODES` trong `state_machine.py`; W2-01 đã mở lại tại đó.
> - Sửa thêm hai lỗi tìm thấy khi viết test: giao dịch đến muộn lần thứ hai làm đơn đã hủy mở lại, và giao dịch sai tài khoản nhận làm API báo lỗi 503.
> - Danh sách đối soát dữ liệu cũ: `scripts/list_commerce_reconciliation.py` (chỉ đọc).

### Vì sao làm trước

- Cả bốn lỗi đều xảy ra qua thao tác thông thường: khách bấm hủy hai lần, nhân viên xác nhận lại giao dịch, duyệt trả hàng.
- Hậu quả là tiền hoàn sai và tồn kho ảo, hai thứ khó sửa ngược khi có đơn thật.
- Chúng dùng chung ba hàm, nên sửa cùng lúc ít rủi ro hơn sửa rời.
- Các mục W1-03, W1-06, W2-01 và W2-02 dựa trên kết quả của gói này.

### Phạm vi

| Trong gói | Ngoài gói |
| --- | --- |
| Tổng tiền đã nhận tính từ sự kiện, không cộng trùng (ON-01) | Xử lý tiền thừa, thiếu (W2-02) |
| Một yêu cầu hủy mở cho mỗi đơn, chặn giao khi đang hủy, kết thúc đơn khi duyệt (ON-02) | Gọi cổng VNPAY (W1-06) |
| Số tiền được duyệt đúng, nút hoàn tiền hoạt động, không hoàn vượt số duyệt (ON-05) | Trừ giá vốn online (W1-03) |
| Tính số đã trả cho cả hàng hỏng (ON-08), phần chặn trả trùng | Nhập hàng hỏng vào lô cách ly (đã làm trong W1-05) |
| Ẩn hai lựa chọn điều chuyển và đặt trước, API từ chối tạo đơn mới (ON-03, ON-04) | Sửa hai luồng đó (W2-01) |

### File và module

| File | Thay đổi |
| --- | --- |
| `services/api/app/modules/commerce/bank_transfer_service.py` | Xác nhận của nhân viên ghi `CommerceBankTransferEvent`; hàm tính lại `paid_amount_vnd` từ tổng sự kiện; dùng chung với webhook |
| `services/api/app/modules/commerce/public_router.py` | `cancel_my_order_endpoint`: trả lại yêu cầu đang mở, chặn `HANDED_TO_CARRIER`, hủy ngay đơn `NOT_PAYABLE_YET` |
| `services/api/app/modules/commerce/fulfillment_service.py` | `review_return_qc`: đọc `refundable_amount_vnd`, trần nhập lại, cập nhật trạng thái đơn; `transition_order_fulfillment` và `verify_one_time_pickup_code`: chặn khi có yêu cầu hủy mở |
| `services/api/app/modules/commerce/payment_service.py` | `execute_commerce_refund`: trần theo số duyệt trừ số đã hoàn |
| `services/api/app/modules/commerce/cart_checkout_service.py` | Từ chối hai hình thức đang tạm đóng bằng thông báo rõ ràng |
| `services/api/app/modules/commerce/models.py` và một migration sau `0061` | Chỉ mục duy nhất một phần: mỗi đơn một yêu cầu `CANCEL_BEFORE_SHIP` đang `REQUESTED` |
| `apps/web/src/components/website-admin/payments-returns-panel.tsx` | Điều kiện nút dùng `QC_COMPLETED` và số còn được hoàn; khóa chống trùng giữ nguyên cho tới khi có kết quả |
| `apps/storefront/src/app/checkout/page.tsx` | Ẩn hai lựa chọn |
| `services/api/tests/commerce/test_order_money_stock_closure.py` | Test mới |

Các file này **đang có thay đổi chưa commit**. Trước khi bắt đầu, người đang sửa cần commit hoặc xác nhận trạng thái của chúng.

### Phụ thuộc và rủi ro

| Rủi ro | Giảm thiểu |
| --- | --- |
| Đơn cũ có `paid_amount_vnd` khác tổng sự kiện, vì xác nhận tay trước đây không ghi sự kiện | Không tính lại đơn cũ. Chỉ áp cách mới cho đơn chưa đủ tiền; xuất danh sách lệch để duyệt |
| Dữ liệu cũ có hai yêu cầu hủy mở nên không tạo được chỉ mục | Migration kiểm tra trước và dừng với danh sách mã đơn |
| Đơn điều chuyển hoặc đặt trước đang mở | Đếm trước khi phát hành, xử lý từng đơn bằng tay |
| Nhân viên quen bấm xác nhận nhiều lần | API trả lại kết quả cũ, không báo lỗi khó hiểu |

Quay lui: hạ migration về `20261228_0061` **trước**, rồi mới phát hành lại phiên bản trước; bản cũ tự chạy `alembic upgrade head` khi khởi động và sẽ không lên được nếu cơ sở dữ liệu còn ở `0062`. Các sự kiện đã ghi vẫn đọc được bằng mã cũ.

### Tiêu chí nghiệm thu

| Tình huống | Kết quả phải đạt |
| --- | --- |
| Xác nhận cùng mã giao dịch hai lần, 100.000 ₫ | `paid_amount = 100.000` |
| Nhân viên nhập 60.000 (A) và 10.000 (B), webhook gửi lại A | `paid_amount = 70.000` |
| Hai người cùng xác nhận một mã, song song | Một lần cộng |
| Mua 2, tồn 5, hủy hai lần, duyệt | Một yêu cầu; tồn đúng 5; đơn `CANCELLED` |
| Giao đơn đang có yêu cầu hủy | 409, thông báo tiếng Việt |
| Hủy đơn đã bàn giao vận chuyển | 409 |
| Hủy đơn chưa đến bước thanh toán | Đơn hủy ngay, không có yêu cầu hoàn |
| Duyệt trả 1 trong 2 sản phẩm, đơn 240.000 ₫ | Số duyệt 120.000 ₫; hoàn 120.001 ₫ trả 422 |
| Trả sản phẩm hỏng rồi trả lần hai | Lần hai trả 409 |
| Tạo đơn đặt trước mới | 409, trang thanh toán không còn lựa chọn này |

### Kiểm thử bắt buộc

1. Test mới ở trên, chạy trên PostgreSQL thật, gồm hai ca song song dùng hai phiên riêng.
2. Toàn bộ `services/api/tests/commerce`, `inventory`, `finance` và `sales`.
3. `lint`, `typecheck`, `build`, `test:unit` của `apps/web` và `apps/storefront`.
4. Trên trình duyệt: khách hủy đơn; nhân viên duyệt trả và thấy đúng số tiền hoàn. Dùng dữ liệu cô lập, hoàn tiền ở chế độ ghi nhận thủ công.
5. Nâng và hạ migration trên bản sao dữ liệu.

### Điều kiện triển khai lên `https://retail.ducnamdev.site`

- Có yêu cầu phát hành của người dùng. Gói này không tự phát hành.
- Đã sao lưu cơ sở dữ liệu và thử khôi phục.
- Đã xử lý danh sách đơn lệch và đơn điều chuyển, đặt trước đang mở.
- Sau phát hành: kiểm tra `/login`, chuyển hướng `/dashboard`, trạng thái web và API, một đơn thử từ đặt tới hủy, và nhật ký lỗi trong 24 giờ.
- Không tắt 9router và không đụng dịch vụ khác trên máy chủ.

## 5. Quyết định cần chủ nghiệp vụ

| Câu hỏi | Liên quan | Mặc định đề xuất |
| --- | --- | --- |
| Báo cáo hiện doanh thu gộp hay sau trả hàng? | DATA-03 | Hiện cả hai, thẻ chính là doanh thu thuần (**đã xác nhận 2026-12-24**) |
| Giá online có theo bảng giá không? | PR-05 | Đã áp dụng mặc định "có" ở W1-02 theo yêu cầu ngày 2026-12-22 |
| Giá riêng của chi nhánh từ đề xuất đã duyệt đứng trước hay sau bảng giá chi nhánh? | `branch_price_overrides` | Chưa áp dụng vì chưa có quy định; hiện bảng này trống |
| Giới hạn giảm giá của nhân viên là 10% mỗi loại hay tổng cộng? | POS-03 | Tổng cộng 10% (**đã xác nhận 2026-12-24**) |
| Hàng còn bán được trong ngày hết hạn không? | INV-04 | Còn bán tới hết ngày, theo giờ Việt Nam (**đã xác nhận 2026-12-23**) |
| Chênh lệch kiểm kê bao nhiêu thì cần người thứ hai duyệt? | INV-02 | Chưa đề xuất số; cần dữ liệu thực tế |
