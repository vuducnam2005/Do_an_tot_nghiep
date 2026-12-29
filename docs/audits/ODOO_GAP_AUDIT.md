# Kiểm toán nghiệp vụ Bán Lẻ Thông Minh, đối chiếu Odoo 20.0

Ngày thực hiện: 2026-12-22. Phạm vi: đọc mã nguồn, chạy thử trong môi trường cô lập, so sánh với Odoo Community 20.0. Không sửa mã ứng dụng, không đụng dữ liệu đang chạy.

Tài liệu đi kèm: [bản đồ tham chiếu Odoo](ODOO_REFERENCE_MAP.md) và [kế hoạch triển khai](ODOO_ADOPTION_PLAN.md).

## 1. Tóm tắt điều hành

Nền tảng kho và bán tại quầy của hệ thống được thiết kế tốt: sổ kho chỉ ghi thêm, khóa dòng khi xuất, xác nhận đơn một lần, không gán giá vốn bằng 0 khi thiếu dữ liệu. Phần lớn lỗi nằm ở **chỗ nối giữa cửa hàng online với kho, tiền, giá vốn và báo cáo**, và ở **bảng giá theo quy cách đóng gói**.

Năm điểm cần ưu tiên:

1. **Tiền chuyển khoản bị cộng hai lần** khi nhân viên xác nhận lại một yêu cầu đang chờ đối soát, kể cả với cùng mã giao dịch. Hạn mức hoàn tiền tăng theo (ON-01).
2. **Khách bấm hủy hai lần làm kho tăng gấp đôi số hàng trả**, và đơn đã duyệt hủy vẫn giao được (ON-02).
3. **Bán một thùng 24 gói với giá một gói** khi sản phẩm có bảng giá theo đơn vị gốc (PR-01).
4. **Bán online không trừ giá vốn và không tự lên báo cáo**, nên lợi nhuận của cả đơn tại quầy sau đó cũng sai (DATA-01, DATA-02).
5. **Chuyển kho làm mất số lô và hạn dùng**: cửa hàng nhận xem hàng cận hạn như hàng không có hạn (INV-01).

Không xếp mục nào là P0. Lý do: dữ liệu hiện hành là `DEMO_SYNTHETIC_DATA`, cổng VNPAY chưa cấu hình mặc định và chưa có bằng chứng thiệt hại thật. Nếu nhận tiền của khách thật, ON-01, ON-02, ON-03, ON-04 và ON-05 phải được sửa **trước khi mở**.

| Phân loại | Số mục |
| --- | --- |
| BUG_CONFIRMED | 18 |
| RISK_NEEDS_VERIFICATION | 5 |
| FEATURE_GAP | 7 |
| DESIGN_CHOICE | 4 |
| DOC_DRIFT | 1 nhóm, 5 điểm |

## 2. Trạng thái được đánh giá

| Hạng mục | Giá trị |
| --- | --- |
| Nhánh, commit | `main`, `220b8f073e7152a19fce3bc75f961a538860423d` (2026-12-15) |
| Thay đổi chưa commit | 440 dòng trạng thái: 231 sửa, 58 xóa, 151 mới. Backend có 89 file thay đổi so với commit |
| Đối tượng đánh giá | Cây làm việc hiện tại, tức commit **cộng** các thay đổi chưa commit |
| Migration mới nhất | `20261228_0061_standardize_product_code_sp_sequence.py` |
| Odoo | Nhánh `20.0`, commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`, truy cập 2026-12-22 |

Vì nhiều file đang được sửa dở, số dòng trích dẫn dưới đây đúng với cây làm việc ngày 2026-12-22 và có thể lệch sau khi các thay đổi đó được commit.

### Mức độ triển khai theo khu vực

"Đã chạy" nghĩa là đã chạy test có sẵn hoặc phép thử của lần kiểm toán này trên PostgreSQL tạm. Không có mục nào được kiểm tra trên máy chủ công khai.

| Khu vực | Có mã | Có API | Giao diện dùng | Có test | Đã chạy |
| --- | --- | --- | --- | --- | --- |
| Bán tại quầy | Có | Có | Có | Có | Có |
| Cửa hàng online, giữ hàng, chuyển khoản, VNPAY sandbox | Có | Có | Có | Có | Có |
| Đơn điều chuyển và đặt trước online | Có | Có, bị nghẽn (ON-04) | Có, bị khóa (ON-04) | Không thấy test đi hết luồng | Có, bằng phép thử |
| Sổ kho, chuyển kho, kiểm kê, lô | Có | Có | Có | Có | Có |
| Mua hàng, nhận hàng, trả nhà cung cấp | Có | Có | Có | Có | Có |
| Trả hàng tại quầy, lợi nhuận | Có | Có | Có | Có | Có |
| Sản phẩm, biến thể, bảng giá | Có | Có, thiếu sửa và kết thúc giá (PR-02) | Có | Có | Có |
| Gold, báo cáo, chỉ số | Có | Có | Có | Có | Có |
| Trợ lý AI, dự báo | Có | Có | Có | Có | Chỉ đọc mã |
| Giao diện web, cửa hàng, di động | Có | Không áp dụng | Không áp dụng | Có | **Chưa chạy** |

### Luồng bán hàng thực tế

```mermaid
flowchart LR
  subgraph Quầy
    A[Nháp] -->|Xác nhận: một giao dịch| B[Đã xác nhận]
    A --> X[Đã hủy]
    B --> K1[(Trừ kho và giá vốn)]
    B --> S1[SalesOrder]
    B --> J1[Xếp hàng công bố Gold]
  end
  subgraph Online
    C[Chờ thanh toán, giữ hàng 15 phút] -->|Đủ tiền| D[Đã xác nhận]
    D --> K2[(Trừ kho, KHÔNG trừ quỹ giá vốn)]
    D --> E[Chuẩn bị, giao]
    E --> F[Hoàn tất]
    F -->|Hàng đợi sự kiện| S2[SalesOrder]
    S2 -.->|Không xếp hàng công bố| J1
  end
```

- **Gộp bước có chủ đích:** tại quầy, xác nhận đồng thời là xuất kho và ghi doanh thu. Đây là lựa chọn hợp lý cho bán lẻ và nên giữ.
- **Báo giá** tại quầy là phép tính trên máy chủ, không phải chứng từ lưu lại.
- **Thanh toán tại quầy** là ghi nhận thủ công, không phải xác nhận từ cổng thanh toán.

## 3. Điểm tốt cần giữ

| Điểm mạnh | Nơi áp dụng |
| --- | --- |
| Sổ kho chỉ ghi thêm, có khóa chống trùng và ràng buộc `on_hand = opening + net` ở cơ sở dữ liệu | `inventory/service.py`, `inventory/models.py` |
| Khóa dòng tồn theo thứ tự cố định. Test 100 người tranh một sản phẩm cuối đã qua | `_ensure_and_lock_balances`, `test_enterprise_concurrency_and_reconciliation.py` |
| Xác nhận đơn quầy một lần, đơn đã xác nhận không sửa được | `confirm_operational_sale` |
| Giá, chiết khấu và thuế do máy chủ tính, lưu ảnh chụp trên dòng đơn | `sales/operational_service.py` |
| Không tin chuyển hướng của trình duyệt. IPN kiểm chữ ký, số tiền và phát lại | `commerce/payment_service.py` |
| Webhook ngân hàng chống trùng theo mã giao dịch | `reconcile_incoming_bank_transaction` |
| Thiếu giá vốn để trống, không ghi 0. Lợi nhuận gộp được phân biệt với lợi nhuận ròng | `finance/service.py` |
| Trả hàng tại quầy hoàn đúng giá vốn lúc bán, có trần số lượng và số tiền | `create_customer_return` |
| Đơn mua chỉ tăng số chờ nhận, phiếu nhận mới tăng tồn. Chặn nhận vượt | `purchasing/service.py` |
| Mã `SP…` cấp bằng thao tác nguyên tử, có bảng nối mã cũ | `products/code_allocator.py` |
| Số đơn đếm bằng `COUNT(DISTINCT order_id)`, kỳ so sánh dài bằng nhau | `metrics/service.py:282`, `:599` |
| Xuất báo cáo đối chiếu mã phiên chụp với bản xem trước, dùng cùng hàm giới hạn phạm vi | `analytics/reports_service.py:2355`, `:3442` |
| Công cụ AI kiểm tra quyền và phạm vi cửa hàng trước khi trả dữ liệu | `ai/tools.py:532`, `:544` |

## 4. Phát hiện

Quy ước đường dẫn: `M/` là `services/api/app/modules/`, `W/` là `apps/web/src/components/`. Link Odoo trỏ tới đúng commit nêu ở mục 2.

"Tái hiện" nghĩa là phép thử của lần kiểm toán này đã chạy trên PostgreSQL tạm và quan sát đúng hành vi mô tả. Số liệu gốc nằm ở mục 5.

### Nhóm A. Cửa hàng online: tiền, hủy, hoàn

#### ON-01. Xác nhận lại chuyển khoản làm cộng tiền hai lần

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện).
- **Luồng:** nhân viên đối soát chuyển khoản, sau đó hoàn tiền.
- **Điều kiện:** yêu cầu đang ở `RECONCILIATION_REQUIRED` hoặc `REJECTED`, nhân viên bấm xác nhận đã nhận tiền thêm lần nữa.
- **Mong đợi:** một mã giao dịch chỉ được cộng một lần.
- **Hiện tại:** đơn 120.000 ₫, nhập cùng mã `FT26TEST0001` với 100.000 ₫ hai lần thì `paid_amount = 200.000`. Yêu cầu hoàn 200.000 ₫ được chấp nhận ở trạng thái chờ chi. Nếu nhân viên nhập trước rồi webhook gửi lại cùng giao dịch, số thực nhận 70.000 ₫ thành 130.000 ₫.
- **Bằng chứng:** `M/commerce/bank_transfer_service.py:646` chỉ chặn `VERIFIED_PAID`. Hàm `_assert_unique_tx_ref` (`:653`) loại trừ chính yêu cầu đang xử lý. Các dòng `:821`, `:866`, `:904`, `:955` đều cộng dồn. API: `POST /api/v1/commerce/admin/bank-transfers/{id}/verify`.
- **Tác động:** sai số tiền đã thu, có thể hoàn nhiều hơn số thực nhận.
- **Tham khảo Odoo:** [`_compute_amount_paid`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L930-L935) tính số đã trả bằng tổng các giao dịch thành công, không cộng dồn vào một ô. Mã giao dịch có [ràng buộc duy nhất](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L175). Giới hạn: Odoo gắn mã do Odoo tạo, không phải mã sao kê ngân hàng.
- **Phương án:** ghi mỗi khoản nhận của nhân viên thành một `CommerceBankTransferEvent` như webhook đang làm, rồi tính `paid_amount_vnd` từ tổng sự kiện. Bảng này **đã có** chỉ mục duy nhất `uq_com_bt_evt_ns_tx_ref` theo nguồn dữ liệu và mã giao dịch, nên không cần đổi schema. Dữ liệu cũ: chạy báo cáo liệt kê đơn có `paid_amount_vnd` khác tổng sự kiện, để người phụ trách xử lý, không tự sửa số tiền. API giữ nguyên. Khôi phục: quay lại mã cũ, sự kiện đã ghi vẫn hợp lệ.
- **Nghiệm thu:** cùng mã hai lần thì số tiền không đổi; hai mã khác nhau thì cộng đúng; nhân viên rồi webhook, và ngược lại, cho cùng kết quả; hai người bấm cùng lúc chỉ có một lần cộng.

#### ON-02. Hủy đơn đã trả tiền tạo nhiều yêu cầu, nhập lại kho nhiều lần và vẫn giao được hàng

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện). Riêng việc hủy khi đã bàn giao vận chuyển mới là suy luận từ mã.
- **Luồng:** hủy trước khi giao, kiểm hàng, giao hàng.
- **Điều kiện:** khách bấm hủy hơn một lần, hoặc nhân viên giao đơn sau khi đã duyệt hủy.
- **Mong đợi:** mỗi đơn có tối đa một yêu cầu hủy mở. Số nhập lại không vượt số đã bán. Đơn đã hủy không giao được.
- **Hiện tại:** mua 2, tồn từ 5 còn 3. Hủy hai lần và duyệt cả hai thì tồn thành **7**. Sau đó đơn vẫn chuyển sang sẵn sàng nhận và hoàn tất.
- **Bằng chứng:** `M/commerce/public_router.py:1170-1240` không kiểm tra yêu cầu đang mở. Dòng `:1222` so sánh với `IN_TRANSIT`, trong khi trạng thái thật là `HANDED_TO_CARRIER` (`fulfillment_service.py:446`). Hàm `review_return_qc` (`:600-700`) không đổi trạng thái đơn, và chặn số lượng ở `returned_quantity` nhưng không chặn bút toán kho.
- **Tác động:** tồn kho ảo, bán hàng không có thật, vừa giao hàng vừa phải hoàn tiền.
- **Tham khảo Odoo:** [`_action_cancel` của sale_stock](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale_stock/models/sale_order.py#L247-L262) hủy luôn các phiếu giao chưa xong. [`action_return_all`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_picking.py#L853-L866) trừ số đã trả trước khi đề xuất số trả tiếp. Hàng đã xuất chỉ [đảo bằng phiếu trả](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L2280-L2282).
- **Phương án:** trong giao dịch đã khóa đơn, trả lại yêu cầu mở nếu có. Khi có yêu cầu hủy mở, chặn mọi bước giao hàng. Khi duyệt hủy toàn bộ, chuyển đơn sang `CANCELLED`. Khi nhập lại, kiểm tra `đã nhập + lần này ≤ đã bán` dưới khóa dòng. Thêm chỉ mục duy nhất một phần cho yêu cầu hủy đang mở; nếu dữ liệu cũ có trùng thì xử lý thủ công trước.
- **Nghiệm thu:** hủy hai lần trả về cùng một mã yêu cầu; tồn sau duyệt đúng 5; giao đơn đã hủy trả 409; hủy đơn đã bàn giao trả 409; hai yêu cầu hủy song song chỉ tạo một.

#### ON-03. Đơn điều chuyển và đặt trước không bao giờ trừ kho

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện qua API và service). Trên giao diện đang bị ON-04 che khuất.
- **Luồng:** `TRANSFER_PICKUP`, `PREORDER_PICKUP`.
- **Điều kiện:** đơn được thanh toán rồi khách nhận hàng bằng mã.
- **Mong đợi:** bàn giao thì tồn giảm và có bút toán xuất bán.
- **Hiện tại:** đặt trước 2 trong 5, đơn `COMPLETED`, tồn vẫn 5 và không có bút toán. Điều chuyển nhập 2, khách nhận 2, cửa hàng vẫn còn 2.
- **Bằng chứng:** việc trừ kho chỉ chạy cho `PICKUP_IN_STOCK` và `DELIVERY` (`payment_service.py:560`, `bank_transfer_service.py:966`, `:1582`). Hàm `verify_one_time_pickup_code` (`fulfillment_service.py:505`) không trừ. `scripts/reconcile_inventory.py:153` chỉ báo khi cờ đã trừ lệch với sổ, nên **không phát hiện** đơn hoàn tất mà chưa trừ.
- **Tác động:** tồn cao hơn thực tế, có thể bán tiếp hàng đã giao.
- **Tham khảo Odoo:** doanh số giao dựa trên phiếu kho đã hoàn tất, xem [`_prepare_qty_delivered`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale_stock/models/sale_order_line.py#L185). Odoo dùng chuỗi phiếu kho; Retail không cần chép mô hình đó.
- **Phương án:** gọi lại `commit_reservations_and_deduct_stock_in_tx` tại một điểm duy nhất trước khi hoàn tất. Điều chuyển: giữ hàng tại cửa hàng nhận ngay khi nhận phiếu. Thêm bất biến "đơn `COMPLETED` phải có `stock_deducted`" vào script đối soát. Đơn cũ bị ảnh hưởng xử lý bằng phiếu điều chỉnh có lý do.
- **Nghiệm thu:** bốn hình thức nhận đều giảm tồn đúng một lần; thiếu hàng thì không hoàn tất được; script đối soát báo đơn vi phạm.

#### ON-04. Luồng điều chuyển và đặt trước bị nghẽn trên giao diện

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao. Phần API đã tái hiện, phần giao diện suy luận từ mã, chưa mở trình duyệt.
- **Điều kiện:** khách chọn "Điều chuyển về quầy" hoặc "Đặt trước" ở trang thanh toán.
- **Mong đợi:** nhân viên gửi lịch, khách chấp nhận, thanh toán, chuyển kho, nhận hàng.
- **Hiện tại:** có bốn điểm nghẽn.
  1. Nút gửi lịch chỉ bật khi đơn đã trả tiền và đã xác nhận (`W/website-admin/orders-panel.tsx:268`). Nhưng đơn phải có lịch được chấp nhận thì mới trả tiền được. API vẫn nhận lịch trước khi trả tiền.
  2. Khung gửi lịch chỉ hiện cho đặt trước (`:430`), đơn điều chuyển không có khung này.
  3. Phiếu chuyển của đơn online có mã `stx_…` (`fulfillment_service.py:367`), còn API kho chỉ nhận `trf_…`. Xuất kho trả **422**.
  4. Khách hủy đơn chưa trả tiền lại sinh yêu cầu hoàn thay vì hủy ngay, vì `NOT_PAYABLE_YET` không nằm trong nhóm chưa trả (`public_router.py:1182`).
- **Tác động:** khách đặt được đơn mà cửa hàng không thể hoàn tất.
- **Tham khảo Odoo:** không tìm thấy luồng tương đương trong các module đã đọc. Odoo giải quyết bằng quy tắc kho và phiếu nối tiếp.
- **Phương án:** tạm ẩn hai lựa chọn ở trang thanh toán cho tới khi sửa xong ON-03. Sau đó tạo phiếu bằng `create_transfer` của module kho để dùng chung mã, quyền và khóa.
- **Rủi ro:** **không sửa ON-04 trước ON-03**, vì mở nghẽn sẽ làm lỗi không trừ kho xảy ra trên giao diện.
- **Nghiệm thu:** một test đi hết từng luồng qua API; kiểm thử giao diện cho hai luồng; đơn chưa trả tiền hủy ngay.

#### ON-05. Duyệt trả hàng nhưng không hoàn tiền được trên màn quản trị

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao. Số 0 đã tái hiện; nút không hiện là suy luận từ mã.
- **Mong đợi:** duyệt 2 sản phẩm thì số được duyệt là 240.000 ₫, nút hoàn tiền xuất hiện và chỉ hoàn tối đa số đó.
- **Hiện tại:** `approved_refund_vnd = 0` trong mọi trường hợp. Nút "Phê duyệt hoàn tiền" chỉ hiện khi yêu cầu là `APPROVED`, nhưng không có mã nào đặt trạng thái này, và ràng buộc `ck_com_ret_status` (`M/commerce/models.py:711`) cũng không cho phép nó. Sau kiểm hàng yêu cầu là `QC_COMPLETED`.
- **Bằng chứng:** `fulfillment_service.py:655` đọc `line_refund_estimate_vnd` trong khi cột là `refundable_amount_vnd`; `getattr` có giá trị mặc định nên lỗi bị nuốt. `W/website-admin/payments-returns-panel.tsx:694`. Hàm hoàn tiền (`payment_service.py:798`) không so với số đã duyệt.
- **Tác động:** khách không được hoàn qua giao diện. Nếu gọi API, số hoàn không gắn với kết quả kiểm hàng.
- **Tham khảo Odoo:** hoàn tiền là [giao dịch con](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L873-L909) gắn với giao dịch gốc, tách khỏi phiếu trả hàng.
- **Phương án:** đọc đúng cột, bỏ `getattr` có mặc định, chỉ cộng dòng được duyệt. Khi hoàn theo yêu cầu, giới hạn bằng số duyệt trừ số đã hoàn. Giao diện dùng `QC_COMPLETED` và số còn được hoàn. Không cần đổi schema.
- **Nghiệm thu:** số duyệt đúng cho trả một phần; hoàn vượt trả 422; nút hiện đúng; dòng bị từ chối không được tính.

#### ON-06. Mất dấu yêu cầu hoàn VNPAY khi cổng không trả lời

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1 trước khi bật VNPAY, cao (tái hiện bằng cổng giả lập, không gọi mạng thật).
- **Điều kiện:** cổng đã nhận lệnh hoàn nhưng phản hồi bị mất.
- **Hiện tại:** gọi hai lần cùng khóa chống trùng thì cổng nhận **hai mã yêu cầu khác nhau**, còn cơ sở dữ liệu có **0** bản ghi hoàn.
- **Bằng chứng:** `payment_service.py:938-962` chỉ `flush`, rồi gọi HTTP ở `:1048`. Lỗi làm hoàn tác toàn bộ. Màn quản trị còn sinh khóa mới mỗi lần bấm bằng `Date.now()` (`payments-returns-panel.tsx:357`).
- **Tác động:** có thể hoàn hai lần. Việc cổng có tự chặn hay không chưa được kiểm chứng.
- **Tham khảo Odoo:** [`_refund`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L828-L850) tạo bản ghi hoàn **trước**, rồi mới gọi cổng, và giữ bản ghi khi lỗi. Lưu ý: riêng việc tạo trước chưa đủ, Retail cần commit trước khi gọi mạng.
- **Phương án:** commit bản ghi `PROVIDER_PROCESSING` cùng mã yêu cầu, gọi cổng ngoài giao dịch, rồi cập nhật kết quả. Hết thời gian chờ thì giữ nguyên trạng thái và tra cứu, không gửi lại. Khóa chống trùng ở giao diện giữ nguyên cho tới khi có kết quả.
- **Nghiệm thu:** mất phản hồi vẫn còn đúng một bản ghi; thử lại dùng cùng mã; số đang xử lý được trừ khỏi hạn mức.

#### ON-07. Tiền thừa, thiếu, bù thêm hoặc hoàn một phần làm đơn kẹt

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:**
  - Chuyển 100.000 rồi 20.000 cho đơn 120.000: đủ tiền nhưng vẫn `RECONCILIATION_REQUIRED`, chưa trừ kho.
  - Chuyển thừa: đóng ngoại lệ không đổi trạng thái đơn, hàng vẫn bị giữ vô thời hạn.
  - Chuyển thiếu 100.000: hết hạn thì đơn thành `EXPIRED` dù đã nhận tiền.
  - Hoàn 20.000 trên 240.000 trước khi giao: phần còn lại bị chặn giao với `PAYMENT_REQUIRED`.
- **Bằng chứng:** `admin_router.py:2297-2340`, `reservation_service.py:558-566`, nhánh xác nhận của nhân viên ở `bank_transfer_service.py:800-960`.
- **Tác động:** đơn không có đường xử lý tiếp, hàng bị giữ oan, khách đã trả tiền thấy đơn hết hạn.
- **Tham khảo Odoo:** [`_check_amount_and_confirm_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/payment_transaction.py#L119-L140) xác nhận khi **tổng** các khoản đã trả đạt mức yêu cầu. Giới hạn: Odoo chỉ hỗ trợ một báo giá cho mỗi giao dịch.
- **Phương án:** sau ON-01, xét đủ tiền theo tổng khoản đã nhận. Thêm ba quyết định khi đóng ngoại lệ: chấp nhận và giao, chờ bù, hoàn toàn bộ. Mỗi quyết định gắn với một trạng thái đích và người thực hiện.
- **Nghiệm thu:** mỗi trường hợp có đường ra; không đơn nào giữ hàng quá hạn mà không có người phụ trách.

#### ON-08. Hàng trả bị hỏng không để lại dấu vết kho

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:** trả 1/1 sản phẩm hỏng, hệ thống không ghi sổ kho, không tăng `returned_quantity`, nên khách tạo được yêu cầu trả thứ hai cho cùng món hàng. Dòng còn `PENDING_QC` khi duyệt cũng không thể kiểm lại.
- **Bằng chứng:** `fulfillment_service.py:660-696`, chỉ nhánh `RESTOCK_SELLABLE` có bút toán.
- **Tác động:** không biết có bao nhiêu hàng hỏng, dễ hoàn trùng.
- **Tham khảo Odoo:** hàng hỏng là dịch chuyển có cờ [`is_scrap`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L139) tới vị trí phế phẩm, gắn [lô](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_lot.py#L409) và [lý do](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L203).
- **Phương án:** tăng `returned_quantity` cho mọi dòng đã nhận lại. Ghi nhập vào lô cách ly bằng `InventoryLot` sẵn có, không tính vào số bán được. Chỉ đặt `QC_COMPLETED` khi mọi dòng có kết luận.
- **Nghiệm thu:** không trả được lần hai; số bán được không đổi; số cách ly tăng 1.

### Nhóm B. Giá, sản phẩm, đơn vị

#### PR-01. Bảng giá theo đơn vị gốc áp cho cả thùng

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện đến bước xác nhận đơn).
- **Điều kiện:** sản phẩm có biến thể quy đổi và có dòng bảng giá không chỉ định biến thể.
- **Hiện tại:** thùng 24 gói giá 2.700.000 ₫. Thêm giá toàn chuỗi 110.000 ₫ một gói thì bán một thùng còn **110.000 ₫**, kho trừ 24 gói.
- **Bằng chứng:** `M/products/repository.py:2519-2525` nhận cả dòng `variant_id IS NULL` cho biến thể mà không nhân hệ số. `sales/operational_service.py:430` dùng thẳng giá này.
- **Tác động:** thất thu trực tiếp. Giá thấp bất thường không có cảnh báo.
- **Tham khảo Odoo:** quy tắc giá có thể [giới hạn theo đơn vị](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L509-L511), và giá cố định được [đổi sang đơn vị đang bán](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L569).
- **Phương án:** dòng giá không có biến thể **chỉ áp cho đơn vị gốc**. Biến thể không có giá riêng thì dùng giá của chính biến thể. Đây là thay đổi nhỏ nhất và an toàn hơn nhân hệ số, vì thùng thường có giá riêng. Không cần migration. Trước khi phát hành, liệt kê các biến thể sẽ đổi giá để người phụ trách xem.
- **Nghiệm thu:** thùng giữ 2.700.000 ₫; gói lấy 110.000 ₫; giá riêng cho thùng được ưu tiên; đơn cũ không đổi.

#### PR-02. Không kết thúc hoặc thay được giá đang mở

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P2, cao (đã tái hiện).
- **Hiện tại:** thêm giá mới từ 2027-01-01 khi giá cũ không có ngày kết thúc trả 409. API chỉ có tạo, không có sửa, kết thúc hay tắt bảng giá (`products/service.py:2057-2150`).
- **Tác động:** giá nhập một lần tồn tại mãi. PR-01 vì thế không gỡ được bằng thao tác.
- **Tham khảo Odoo:** [`date_start`, `date_end`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L35-L41) là trường sửa được.
- **Phương án:** thêm thao tác "kết thúc từ ngày" và "thay giá từ ngày", trong đó hệ thống tự đóng giá cũ vào hôm trước. Không cho sửa giá đã có hiệu lực. Ghi lịch sử giá sẵn có.
- **Nghiệm thu:** thay giá không chồng ngày; giá quá khứ vẫn tra được; có người sửa và lý do.

#### PR-03. Đổi đơn vị gốc khi đã có tồn và giao dịch

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P2, cao về hành vi (đã tái hiện).
- **Hiện tại:** đổi "Gói" thành "Thung" khi còn 99 gói vẫn thành công, tồn vẫn 99 (`products/service.py:400-405`). Ảnh chụp trên đơn cũ không đổi.
- **Tác động:** 99 gói được hiểu là 99 thùng; định mức nhập, giá vốn và báo cáo lệch.
- **Tham khảo Odoo:** [`_update_uom`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/product.py#L779-L802) chặn khi giao dịch đã dùng đơn vị khác. Trường hợp còn lại, Odoo **cho đổi tên 1:1 và cảnh báo**, tức không chặn tuyệt đối.
- **Phương án:** khi đã có dòng sổ kho, chỉ cho sửa lỗi chính tả với xác nhận "1 cũ = 1 mới" và lý do. Muốn đổi quy cách thì tạo sản phẩm hoặc biến thể mới.
- **Nghiệm thu:** đổi không xác nhận trả 409; sản phẩm chưa có giao dịch đổi tự do.

#### PR-04. Mã vạch dùng chung cho nhiều sản phẩm

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P3, cao (đã tái hiện: hai sản phẩm cùng mã `8930000000017`). Cột ở `products/models.py:260` không có ràng buộc, và biến thể không có mã vạch.
- **Tác động:** quét mã có thể ra sai hàng. Chưa kiểm tra màn quầy có dùng mã vạch để thêm hàng hay không.
- **Tham khảo Odoo:** mã vạch quy cách là [duy nhất](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_uom.py#L19-L27) và được kiểm tra chéo với mã vạch sản phẩm.
- **Phương án:** chỉ mục duy nhất một phần theo nguồn dữ liệu, thêm mã vạch cho biến thể. Quét dữ liệu trùng trước khi thêm.
- **Nghiệm thu:** trùng mã trả 409; thùng và gói có mã khác nhau.

#### PR-05. Giá online không dùng bảng giá

- **Phân loại, ưu tiên, độ chắc chắn:** DESIGN_CHOICE, P2, cao về hành vi (quầy 110.000 ₫, online 120.000 ₫ cho cùng cửa hàng).
- **Phương án:** cần chủ nghiệp vụ quyết định. Nếu muốn thống nhất, gọi cùng `resolve_effective_price` với kênh online và ghi nguồn giá vào dòng đơn. Nếu muốn tách, ghi rõ chính sách trong `UNCONFIRMED_REQUIREMENTS.md` và hiện nguồn giá trên màn sản phẩm.
- **Tham khảo Odoo:** cùng cơ chế bảng giá cho nhiều kênh, chọn bằng cấu hình.

### Nhóm C. Bán tại quầy

#### POS-01. Nhân viên xác nhận được đơn ngày 2099

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:** đơn ngày `2099-01-01` được xác nhận, ghi doanh thu và đẩy mốc dữ liệu tới 2099. `operational_schemas.py:184-189` chỉ chặn trước năm 2000.
- **Tác động:** một lần gõ sai kéo dài kỳ dữ liệu. Ảnh hưởng cụ thể lên dự báo và so sánh kỳ là suy luận, chưa đo. Đơn đã xác nhận không sửa được.
- **Tham khảo Odoo:** khi xác nhận, ngày đơn được [đặt theo thời điểm máy chủ](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L1681-L1689).
- **Phương án:** chặn ngày sau hôm nay theo giờ Việt Nam. Ghi lùi ngày cần quyền quản lý và lý do. Kiểm tra lại khi xác nhận, không chỉ khi lưu nháp.
- **Nghiệm thu:** ngày mai trả 422; hôm nay lúc 00:30 giờ Việt Nam hợp lệ; nhân viên lùi ngày trả 403.

#### POS-02. Không ghi nhận được khách trả nợ sau

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P2, cao (đã tái hiện; việc khóa đơn là chủ đích).
- **Hiện tại:** đơn xác nhận với `UNPAID_MANUAL` không có đường ghi thu sau. Xác nhận lại trả `OPERATIONAL_SALE_IMMUTABLE`.
- **Tác động:** công nợ không đóng được, đối soát ca thiếu tiền.
- **Tham khảo Odoo:** đơn quầy nhận [nhiều dòng thanh toán](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_order.py#L1035-L1039), và có phương thức [ghi nợ khách](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_config.py#L1239-L1252). Odoo dựa trên kế toán; Retail chỉ cần phiếu thu.
- **Phương án:** thêm phiếu thu chỉ ghi thêm (đơn, số tiền, phương thức, người thu, thời điểm). Đơn vẫn bất biến, trạng thái thu tính từ tổng phiếu.
- **Nghiệm thu:** thu hai lần đủ tiền; thu vượt bị chặn; đảo phiếu thu bằng phiếu mới.

#### POS-03. Chiết khấu nhân viên cộng dồn 19%

- **Phân loại, ưu tiên, độ chắc chắn:** DESIGN_CHOICE, P3, cao về hành vi. Nhân viên giảm 10% dòng cộng 10% đơn: 120.000 còn 97.200 ₫, tức 19%. Giảm 11% một dòng thì bị chặn đúng.
- **Phương án:** xác nhận quy định là 10% mỗi loại hay 10% tổng. Nếu là tổng, kiểm tra thêm ở bước tính cuối.
- **Tham khảo Odoo:** không tìm thấy hạn mức tương đương trong các module đã đọc.

### Nhóm D. Kho, lô, mua hàng

#### INV-01. Chuyển kho làm mất lô và hạn dùng

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao với chuyển kho (đã tái hiện). Nhận hàng và trả hàng không tạo lô là suy luận từ mã.
- **Điều kiện:** chuyển hàng có lô giữa hai cửa hàng.
- **Hiện tại:** lô `LO-CANDATE` 5 đơn vị, hạn 2026-12-24, chuyển từ B sang A. Lô ở B về 0, A nhận 5 đơn vị **không có lô**, và cả 5 được tính là bán được.
- **Bằng chứng:** `inventory/service.py:444-457` chỉ xử lý lô khi xuất. `receive_transfer` (`:2817`) không tạo lô. `post_goods_receipt` (`purchasing/service.py:1831`) không có trường lô.
- **Tác động:** sau ngày hết hạn, hàng tại A vẫn bán được vì hệ thống không biết hạn. Với thực phẩm, đây là rủi ro an toàn và uy tín.
- **Tham khảo Odoo:** lô nằm trên [dòng dịch chuyển](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move_line.py#L50) và trên [tồn tại từng vị trí](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1078). Lô quá hạn bán thì [số khả dụng bằng 0](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product_expiry/models/stock_quant.py#L30-L36). Điều kiện: phải bật theo dõi lô và hạn dùng cho sản phẩm.
- **Phương án:** `reconcile_lots_on_outbound_in_tx` đã chọn lô khi xuất. Lưu phân bổ này vào bảng nối (dòng chuyển, lô, số lượng), rồi khi nhận thì tạo hoặc cộng lô cùng mã và hạn tại nơi nhận. Phiếu nhận mua thêm mã lô và hạn (tùy chọn). Sản phẩm bật "bắt buộc hạn dùng" thì không nhận khi thiếu. Hàng cũ không có lô giữ nguyên và gắn nhãn chưa rõ hạn.
- **Nghiệm thu:** chuyển rồi nhận một phần vẫn giữ mã lô và hạn; tổng lô không vượt tồn; hàng quá hạn tại nơi nhận không bán được.

#### INV-02. Chốt kiểm kê xóa mất các đơn bán sau lúc đếm

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:** đếm 10 khớp sổ 10, bán 3 còn 7. Chốt lần đầu bị chặn đúng với `STOCKTAKE_BOOK_CHANGED`. Bấm "đối chiếu lại" thì tồn quay về **10**, kèm bút toán thừa +3.
- **Bằng chứng:** `inventory/service.py:2303-2311` tính lại chênh lệch theo sổ mới nhưng giữ số đếm cũ.
- **Tác động:** cách duy nhất được đưa ra lại làm sai tồn trong tình huống thường gặp nhất.
- **Tham khảo Odoo:** khi số lượng đã đổi, Odoo mở hộp xung đột với **hai lựa chọn**: [giữ số đếm hoặc giữ chênh lệch](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/wizard/stock_inventory_conflict.py#L16-L24). Xem thêm [tài liệu đếm hàng](https://www.odoo.com/documentation/20.0/applications/inventory_and_mrp/inventory/warehouses_storage/inventory_management/count_products.html).
- **Phương án:** thêm `conflict_resolution`: `KEEP_DIFFERENCE` (mặc định đề xuất, cho trường hợp đã đếm rồi mới bán) và `KEEP_COUNT` (vừa đếm lại). Màn hình hiện số đếm, số sổ lúc đếm, số hiện tại và các giao dịch ở giữa. Giữ cờ cũ cho client cũ trong một phiên bản. Chênh lệch lớn cần người thứ hai duyệt; ngưỡng cần chủ nghiệp vụ chốt.
- **Nghiệm thu:** giữ chênh lệch cho tồn 7; giữ số đếm cho 10; không chọn thì 409.

#### INV-03. Số tồn tổng hợp cũ sai khi hai giao dịch chạy cùng lúc

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện giữa bán tại quầy và phiếu điều chỉnh).
- **Hiện tại:** `StockBalance` đúng 85 nhưng `InventoryItem` là 95. Hai đơn quầy cùng lúc **không** gây lỗi, vì cùng chờ một khóa của mốc dữ liệu.
- **Bằng chứng:** `inventory/service.py:460-495` đọc tồn các cửa hàng mà không khóa rồi ghi đè tổng. Nơi đọc số này: `alerts/service.py:729`, `analytics/deep_service.py:415`, `analytics/product_catalog_xlsx.py:191`, `analytics/reports_service.py:1316`.
- **Tác động:** cảnh báo và báo cáo lệch cho tới giao dịch kế tiếp của cùng sản phẩm. Tồn thật không sai.
- **Tham khảo Odoo:** một nguồn số lượng duy nhất, được [khóa khi cập nhật](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1119-L1131).
- **Phương án:** ngắn hạn, khóa theo sản phẩm bằng `pg_advisory_xact_lock` trong hàm đồng bộ, theo thứ tự mã để tránh khóa chéo. Dài hạn, chuyển các nơi đọc sang `StockBalance`, rồi bỏ bảng chiếu.
- **Nghiệm thu:** phép thử song song cho hai số bằng nhau; không có khóa chéo giữa chuyển kho hai chiều.

#### INV-04. Mỗi nơi hiểu "bán được" một kiểu

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện hai cặp).
- **Hiện tại:** lô hết hạn hôm nay: màn tồn báo bán được **5**, quầy báo **0**. Lô đã hết hạn 20 đơn vị: màn tồn báo **0**, gợi ý nhập hàng tính **20**, nên gợi ý thiếu.
- **Bằng chứng:** `inventory/lot_service.py:641` dùng `<` hôm nay. `replenishment/service.py:998-1000`, `:1023-1025` tính `on_hand - reserved`, bỏ qua lô. `sales/operational_service.py:1983` lấy ngày theo UTC, nên từ 0 đến 7 giờ sáng Việt Nam vẫn là hôm qua.
- **Tham khảo Odoo:** mốc `removal_date` riêng cho từng sản phẩm, xem [tài liệu hạn dùng](https://www.odoo.com/documentation/20.0/applications/inventory_and_mrp/inventory/product_management/product_tracking/expiration_dates.html).
- **Phương án:** mọi nơi gọi `compute_sellable_qty_from_balance_and_lots` với `business_today_vn()`. Chốt một quy tắc cho ngày cuối cùng.
- **Nghiệm thu:** một test tham số hóa so năm nơi hiển thị trên cùng dữ liệu, gồm mốc 00:30 giờ Việt Nam.

#### INV-05. Không hủy được phiếu chuyển và phiên kiểm kê

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P2, cao (đã kiểm tra danh sách API). Cơ sở dữ liệu có trạng thái `CANCELLED`, nhưng không API nào đặt.
- **Tác động:** phiếu tạo nhầm nằm mãi. Hàng đã xuất mà không giao tới thì không có đường quay về rõ ràng.
- **Tham khảo Odoo:** hủy khi chưa hoàn tất, còn đã hoàn tất thì [phải tạo phiếu trả](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L2280-L2282).
- **Phương án:** nháp thì hủy có lý do. Đang chuyển thì "trả về nơi gửi", ghi nhập ngược bằng bút toán mới và giữ lô.
- **Nghiệm thu:** hủy nháp không đổi sổ kho; trả về khôi phục đúng tồn, giá vốn và lô.

#### INV-06. Trả hàng nhà cung cấp để lại giá vốn thừa

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:** nhập 10 × 10.000 và 10 × 20.000, bán 10, trả lô 10.000. Tồn về 0 nhưng quỹ giá vốn còn **50.000**. Nhập lại 10 × 10.000 thì giá bình quân thành 15.000.
- **Bằng chứng:** `purchasing/service.py:2412-2417` không đưa quỹ về 0 khi số lượng về 0. Nhánh bán tại quầy có làm việc này (`operational_service.py:2022-2024`).
- **Tác động:** lợi nhuận gộp các đơn sau thấp hơn thực tế.
- **Tham khảo Odoo:** bình quân được [tính lại theo chuỗi giao dịch](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product.py#L378).
- **Phương án:** khi số lượng về 0, đưa quỹ về 0 và ghi phần dư thành dòng "chênh lệch giá vốn trả hàng" để không mất dấu.
- **Nghiệm thu:** bất biến "số lượng có giá = 0 thì quỹ = 0", nên đặt thành ràng buộc sau khi làm sạch dữ liệu.

#### INV-07. Đối soát kho chưa thấy các lỗi quan trọng

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P2, cao (đọc mã).
- **Hiện tại:** API đối soát (`inventory/service.py:1066`) chỉ kiểm tra `opening + net = on_hand` trên cùng một dòng, điều cơ sở dữ liệu đã bảo đảm. Script `scripts/reconcile_inventory.py` có cộng sổ nhưng chạy tay và không thấy ON-03.
- **Phương án:** đưa bốn phép kiểm vào tác vụ nền hằng ngày: tổng sổ với tồn, `InventoryItem` với tổng tồn, đơn hoàn tất với bút toán, tổng lô với tồn. Kết quả hiện ở màn Vận hành, không tự sửa.
- **Tham khảo Odoo:** không có báo cáo tương đương trực tiếp trong phần đã đọc.
- **Nghiệm thu:** cài lỗi mẫu cho từng phép kiểm và thấy cảnh báo.

#### INV-08. Quản lý cửa hàng tự tạo phiếu lấy hàng của cửa hàng khác

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P2, cao (đã tái hiện).
- **Hiện tại:** quản lý A tạo phiếu lấy hàng từ B qua API kho bị **403**, nhưng qua đơn online được **200**. `transition_order_fulfillment` chỉ kiểm tra nơi nhận.
- **Tác động:** vượt quyền ở bước lập phiếu. Hàng chưa rời kho cho tới khi có người xuất, và bước đó đang bị ON-04 chặn.
- **Phương án:** gọi `create_transfer`. Nếu muốn cho cửa hàng xin hàng, thêm trạng thái "đề nghị" chờ B hoặc quản lý chuỗi duyệt.
- **Tham khảo Odoo:** quyền theo công ty, **không** tương ứng với chi nhánh của Retail, nên không áp dụng.
- **Nghiệm thu:** hai đường cùng trả 403; có test cho cả hai chiều.

#### RISK. Rủi ro cần kiểm chứng

| Mã | Rủi ro | Căn cứ | Cách kiểm chứng |
| --- | --- | --- | --- |
| RISK-01 | Nhập ảnh chụp tồn đặt thẳng số lượng theo file, bỏ qua bán hàng xảy ra sau lúc chụp. P2 | Đọc `inventory/service.py:4145-4221` | Chụp, bán, rồi nhập file trên môi trường cô lập |
| RISK-02 | `_load_non_sellable_lot_qty_map` (`:1247`) nuốt mọi lỗi và trả rỗng, khi đó hàng hết hạn được xem là bán được. `organization/access.py:120` cũng nuốt lỗi lọc tenant. P2 | Đọc mã | Ép lỗi truy vấn; mong đợi từ chối thay vì mở |
| RISK-03 | Endpoint `async` gọi cơ sở dữ liệu đồng bộ (`sales/router.py:846`) và mỗi lần xác nhận chờ một khóa chung toàn chuỗi, tối đa 8 giây. P3 | Đọc mã; phép thử thấy hai lần xác nhận chạy nối tiếp | Đo tải nhiều quầy đồng thời |
| RISK-04 | Biến thể có hệ số lẻ: online làm tròn (`commerce/cart_checkout_service.py:911`), quầy đòi hệ số nguyên (`sales/operational_service.py:423`). Cùng sản phẩm có thể trừ kho khác nhau. P3 | Đọc mã | Bán biến thể hệ số 1,5 qua hai kênh |
| RISK-05 | Khách từ chối lịch hẹn thì hệ thống chỉ ghi nhật ký "yêu cầu hủy", đơn giữ nguyên trạng thái. Lịch đã bị thay thế vẫn chấp nhận được (`commerce/public_router.py:1290-1303`). P3 | Đọc mã | Gửi hai lịch, chấp nhận lịch cũ; từ chối lịch và xem đơn có kết thúc không |

### Nhóm E. Giá vốn, doanh thu, báo cáo

#### DATA-01. Bán online không trừ quỹ giá vốn

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện).
- **Hiện tại:** nhập 5 × 10.000, bán hết online, quỹ vẫn ghi 5 đơn vị và 50.000 ₫. Nhập 5 × 20.000 rồi bán tại quầy thì giá vốn là **15.000**, đúng phải là 20.000. Dòng bán online luôn là `UNVERIFIED_MISSING_COST`.
- **Bằng chứng:** `reservation_service.py:329-478` không gọi `_deduct_proportional_verified_cost_pool`. `fulfillment_service.py:235` gán cứng thiếu giá vốn.
- **Tác động:** lợi nhuận đơn online trống, lợi nhuận đơn quầy sai nhưng vẫn mang nhãn đã xác minh.
- **Tham khảo Odoo:** [`_action_done`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L247-L256) định giá **mọi** dịch chuyển hoàn tất, không phân biệt kênh.
- **Phương án:** tách đoạn định giá xuất kho của đơn quầy thành hàm dùng chung, gọi trong hàm trừ kho online và lưu `SaleLineCostSnapshot`. Khi nhập lại hàng trả, hoàn theo giá lúc bán. Dữ liệu cũ: lập báo cáo chênh lệch, điều chỉnh bằng bút toán có duyệt.
- **Nghiệm thu:** cùng chuỗi giao dịch, kênh nào cũng ra cùng quỹ giá vốn; kịch bản trên cho 20.000.

#### DATA-02. Doanh thu online chậm lên báo cáo, sai ngày, không giảm khi trả hàng

- **Phân loại, ưu tiên, độ chắc chắn:** BUG_CONFIRMED, P1, cao (đã tái hiện ba điểm).
- **Hiện tại:**
  1. Đơn online hoàn tất tạo `SalesOrder` nhưng không tăng phiên bản dữ liệu và không xếp hàng công bố. Doanh thu chỉ hiện khi có đợt công bố khác.
  2. Hoàn tất lúc 02:30 ngày 21/12 giờ Việt Nam được ghi ngày 20/12.
  3. Trả toàn bộ đơn online: doanh thu vẫn 240.000 ₫, không có bút toán giảm.
- **Bằng chứng:** `fulfillment_service.py:106-257`, `publish_status="NOT_STARTED"` (`:185`). Không nơi đọc nào so `data_version` với `published_version`, nên báo cáo có thể trông như mới.
- **Tác động:** Tổng quan, báo cáo, dự báo và quyết định dùng số thiếu.
- **Tham khảo Odoo:** không áp dụng trực tiếp; báo cáo Odoo đọc dữ liệu vận hành.
- **Phương án:** dùng lại đoạn tăng phiên bản và xếp hàng của đơn quầy (`operational_service.py:2232-2257`) trong cùng giao dịch, đổi ngày sang giờ Việt Nam, và tạo `SalesCustomerReturn` cho đơn online. Hiện "có thay đổi chưa công bố" khi hai phiên bản khác nhau.
- **Nghiệm thu:** một đơn online tạo đúng một việc công bố; chạy lại hàng đợi không nhân đôi doanh thu; ngày đúng ở mốc 00:30 và 06:59.

#### DATA-03. Doanh thu gộp và doanh thu sau trả hàng khác nhau giữa các màn

- **Phân loại, ưu tiên, độ chắc chắn:** DESIGN_CHOICE, P2, cao về hành vi.
- **Hiện tại:** bán 240.000 rồi trả hết: báo cáo lợi nhuận hiện thuần 0, nguồn của Gold vẫn 240.000. `UNCONFIRMED_REQUIREMENTS.md:46` còn để ngỏ câu hỏi này.
- **Phương án:** giữ doanh thu gộp, thêm chỉ số "trả hàng" và "doanh thu thuần" vào Gold từ `SalesCustomerReturn`, ghi rõ tên trên thẻ số liệu. Chủ nghiệp vụ chọn số mặc định.
- **Tham khảo Odoo:** không áp dụng trực tiếp.

#### DATA-04. Còn tồn đầu kỳ thì giá vốn không bao giờ được xác minh

- **Phân loại, ưu tiên, độ chắc chắn:** DESIGN_CHOICE, P2, cao về hành vi (đã tái hiện).
- **Hiện tại:** bán hết 5 đơn vị đầu kỳ, nhập 10 có giá, đơn sau vẫn là `PARTIAL_OPENING_UNVERIFIED`. Điều kiện `opening_quantity == 0` (`operational_service.py:2011`) không bao giờ đạt với sản phẩm có tồn đầu kỳ. Thận trọng là đúng, nhưng không có đường ra.
- **Phương án:** cho khai giá vốn đầu kỳ có chứng từ, hoặc xem là đã xác minh khi `verified_costed_quantity >= on_hand`. Không gán 0.
- **Tham khảo Odoo:** giá đặt tay được lưu lịch sử trong [`product.value`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product_value.py#L4-L30) kèm người và thời điểm.

### Nhóm F. Giao diện và tài liệu

#### UI-01. Màn đơn online chưa dẫn người dùng theo trạng thái

- **Phân loại, ưu tiên, độ chắc chắn:** FEATURE_GAP, P3, cao (đọc mã, chưa mở trình duyệt).
- **Hiện tại:** `orders-panel.tsx:286-337` hiện cùng lúc năm nút, bật tắt theo một điều kiện chung, không theo hình thức nhận. Người dùng phải **gõ mã** `loc_…` của cửa hàng nguồn (`:406`). Phần "Lịch sử xử lý" là nhật ký hoạt động của đơn, không nên gọi là nhật ký kiểm toán bất biến. Màn đơn quầy tốt hơn: đã có liên kết sang trả hàng và biến động kho (`operational-sale-drawer.tsx:670-686`).
- **Phương án:** theo từng công việc.

| Người dùng cần biết | Đề xuất trong thiết kế hiện tại |
| --- | --- |
| Đơn đang ở bước nào | Thanh trạng thái ngang: Chờ thanh toán, Đã xác nhận, Chuẩn bị, Sẵn sàng, Hoàn tất |
| Làm gì tiếp theo, ai làm | Một nút chính theo trạng thái và hình thức; thao tác hiếm nằm trong menu |
| Bấm thì tồn và tiền đổi ra sao | Một dòng tác động ngay trên nút, ví dụ "Trừ 2 gói tại Cầu Giấy" |
| Chứng từ liên quan | Nút có số đếm: Phiếu chuyển (1), Giao dịch tiền (2), Trả hàng (1) |
| Quay về nguồn số liệu | Bấm thẻ số trên Tổng quan mở danh sách đơn với đúng bộ lọc và kỳ |

- **Tham khảo Odoo:** [thanh trạng thái](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/views/sale_order_views.xml#L408) và [nút đếm chứng từ](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/views/stock_picking_views.xml#L204). Chỉ học cách tổ chức, giữ `DESIGN.md`.
- **Nghiệm thu:** mỗi trạng thái có tối đa một nút chính; không phải gõ mã; dùng được bằng bàn phím và ở bề rộng 375px.

#### DOC-01. Tài liệu không khớp mã

| Tài liệu | Nói | Thực tế |
| --- | --- | --- |
| `AGENTS.md:15`, `:20` | Migration tới `0006`, 46 đường dẫn | Migration tới `0061` |
| `AGENTS.md:22-24` | Di động, chi nhánh, sổ kho, mua hàng, hoàn trả, đa tenant chưa có | Đều đã có mã |
| `docs/security/COMMERCE_FINDINGS.md:11-14` | Bảng ghi `OPEN (M0)` | Phần sau của cùng tài liệu ghi đã gia cố |
| `docs/commerce/STATE_MACHINES.md:12-13` | Khách chấp nhận lịch thì đơn đi tiếp | Bị nghẽn, xem ON-04 |
| `docs/UNCONFIRMED_REQUIREMENTS.md:377-399` | Cửa hàng online mới là đề xuất | Đã có `apps/storefront` |

## 5. Kiểm chứng đã chạy

Môi trường: cụm PostgreSQL 18.1 riêng tại `127.0.0.1:55439` trong thư mục tạm, không dùng cơ sở dữ liệu đang có. VNPAY dùng khóa test và cổng giả lập. Không tạo giao dịch thật.

### Phép thử tái hiện

| Mã | Quan sát |
| --- | --- |
| ON-01 | Cùng mã hai lần: `paid = 200000`, hoàn 200.000 trả 201. Nhân viên rồi webhook: `paid = 130000`, thực nhận 70.000 |
| ON-02 | Tồn 3 thành 7; đơn đã duyệt hủy vẫn `COMPLETED` |
| ON-03 | Đặt trước: tồn 5 trước và sau, sổ kho rỗng. Điều chuyển: chỉ có `TRANSFER_IN +2` |
| ON-04 | Xuất phiếu `stx_…`: 422. Hủy đơn `NOT_PAYABLE_YET`: tạo yêu cầu `CANCEL_BEFORE_SHIP` |
| ON-05 | `approved_refund_vnd = 0` cho đơn 240.000 |
| ON-06 | Hai lần gọi: 0 bản ghi, hai mã yêu cầu khác nhau |
| ON-07 | Đủ 120.000 vẫn chờ đối soát; hoàn một phần rồi giao: 409 `PAYMENT_REQUIRED` |
| ON-08 | Yêu cầu trả thứ hai: 201 |
| PR-01 | Giá thùng 2.700.000 thành 110.000, kho trừ 24 |
| PR-02, PR-03, PR-04 | 409 khi thay giá; đổi đơn vị 200; trùng mã vạch 201 và 200 |
| POS-01, POS-02, POS-03 | Mốc dữ liệu 2099-01-01; 409 khi thu sau; 120.000 còn 97.200 |
| INV-01 | Lô ở B còn 0, A không có lô, bán được 5 |
| INV-02 | 7 thành 10, bút toán `STOCKTAKE_GAIN +3` |
| INV-03 | Tổng tồn 85, `InventoryItem` 95 |
| INV-04 | Màn tồn 5, quầy 0; màn tồn 0, gợi ý nhập 20 |
| INV-06 | Số lượng 0, quỹ 50.000 |
| INV-08 | API kho 403, đơn online 200 |
| DATA-01 | Giá vốn đơn quầy 15.000 thay vì 20.000 |
| DATA-02 | 0 việc công bố; ngày 2026-12-20; 0 bút toán trả |
| DATA-04 | Dòng sau vẫn `PARTIAL_OPENING_UNVERIFIED` |

Hai giả thuyết ban đầu **không** đúng và đã bị loại: hai đơn quầy đồng thời không làm lệch số tổng hợp, và màn quản trị gửi `DAMAGED_QUARANTINE` vẫn được API hiểu đúng.

### Test có sẵn

Tổng 288 test đã chạy: **273 đạt, 15 không đạt**. Lần chạy đầu có thêm lỗi do cụm PostgreSQL tạm thiếu khóa (`max_locks_per_transaction`); đã tăng giới hạn và chạy lại, kết quả dưới đây là của lần chạy lại.

| Nhóm | Đạt | Không đạt |
| --- | --- | --- |
| Online, bán hàng, tài chính, kho, mua hàng, sản phẩm | 95 | 4 |
| Đăng nhập, tổ chức, bổ sung hàng, tác vụ, cảnh báo, báo cáo chi nhánh, VNPAY | 111 | 8 |
| Phân tích, chất lượng, gợi ý, lakehouse, bất thường | 67 | 3 |

Phân loại 15 test không đạt, theo thông báo lỗi. Chưa sửa test nào:

| Số | Test | Nguyên nhân nhận định |
| --- | --- | --- |
| 6 | 3 test sản phẩm, 2 test gợi ý, 1 test báo cáo kho | Quản lý bị giới hạn chi nhánh nhận 403. Thông báo lỗi của nhóm gợi ý xác nhận luật mới cấm sửa danh mục toàn chuỗi; test chưa cập nhật theo |
| 1 | Test migration `0026` của kho | Dùng model mới trên schema cũ, thiếu cột `normalized_address` |
| 2 | Hai test hợp đồng đăng nhập | `/anomalies/overview` trả 503 thay vì 401 và 403 khi chưa có cơ sở dữ liệu. Không lộ dữ liệu, nhưng thứ tự kiểm tra nên sửa |
| 2 | Test RBAC và test khóa quản trị cuối | Kỳ vọng cũ: người xem nhận 403 ở Tổng quan; kết quả tranh chấp là 401 thay vì 403 hoặc 409 |
| 1 | Test SSO và MFA | Dữ liệu mẫu vi phạm ràng buộc `ck_auth_users_branch_roles_scoped` |
| 1 | Test `check.ps1` | Lỗi giải mã UTF-8 trên Windows |
| 2 | Lợi nhuận sản phẩm (3.000.000 so với 9.400.000) và báo cáo điều hành (422) | **Chưa kết luận.** Nằm trong các file đang sửa dở. Cần người đang sửa xác nhận |

## 6. Giới hạn kiểm toán

- Chưa mở trình duyệt. Ứng dụng web và API không chạy trên máy lúc kiểm tra. Các nhận định giao diện dựa trên mã.
- Chưa kiểm tra máy chủ công khai, dữ liệu đang chạy, webhook ngân hàng hay VNPAY thật.
- Chưa chạy `lint`, `typecheck`, `build` và test của ba ứng dụng giao diện; chưa chạy test AI, học máy, marketing, khách hàng, di động, vận hành, nguồn dữ liệu.
- Chưa đo tải nhiều quầy (RISK-03).
- Phần cách ly tenant chủ yếu là đọc mã; các test phạm vi chi nhánh có sẵn đã đạt, trừ các mục nêu ở mục 5.
- Odoo chỉ được **đọc**, không cài và không chạy. Các nhận định về Odoo dựa trên mã Community tại commit đã ghi, không nói về bản Enterprise.
- Các phép thử được viết trong thư mục tạm và chưa đưa vào kho mã. Kế hoạch yêu cầu viết lại chúng thành test chính thức khi sửa từng lỗi.
