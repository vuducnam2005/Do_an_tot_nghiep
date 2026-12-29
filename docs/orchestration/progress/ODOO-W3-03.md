# ODOO-W3-03: doanh thu thuần, khai giá vốn hàng cũ, giới hạn giảm giá

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** DATA-03, DATA-04, POS-03 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W3-03 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, API và web `20270101-odoo-w3-03`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Đơn, phiếu và lỗi thử chỉ tạo trên cơ sở dữ liệu cô lập.

## 1. Ba quy định chủ nghiệp vụ đã chốt ngày 2026-12-24

| Câu hỏi | Quyết định |
| --- | --- |
| Thẻ doanh thu chính hiện số nào? | Doanh thu thuần. Tổng doanh thu và hàng trả nằm ngay dưới |
| Hàng cũ chưa có giá vốn thì làm sao? | Người được xem giá vốn khai giá theo chứng từ, kèm lý do |
| Nhân viên được giảm tối đa bao nhiêu? | Giảm dòng cộng giảm đơn tối đa 10% giá trị hàng. Muốn hơn thì quản lý lập đơn |

## 2. DATA-03: doanh thu thuần là số chính

- Áp dụng ở Tổng quan, Phân tích doanh thu, Cố vấn, Báo cáo và ảnh chốt số liệu.
- Tăng trưởng, dự báo, cơ cấu và bảng theo cửa hàng vẫn tính trên tổng doanh thu. Thẻ và bảng ghi rõ điều này.
- Số liệu công bố trước khi hệ thống tính hàng trả thì vẫn hiện "Tổng doanh thu", không gọi nhầm là doanh thu thuần.
- **Lỗi thấy khi xem trên trình duyệt:** thẻ Lãi gộp ở Tổng quan chưa trừ hàng trả, nên hiện 990.000 ₫ bên cạnh doanh thu thuần 960.000 ₫. Đã sửa thành 880.000 ₫, khớp Cố vấn và Báo cáo. Khi có hàng trả chưa rõ giá vốn thì thẻ ghi chưa đủ dữ liệu.

## 3. DATA-04: giá vốn của hàng cũ

**Trước:** mặt hàng từng có tồn mở sổ thì mọi đơn bán sau đó đều ghi "chưa đủ giá vốn", kể cả khi hàng cũ đã bán hết.

**Nay:**

1. Toàn bộ hàng đang tồn có giá thì đơn bán ra có giá vốn. Bán hết hàng cũ rồi nhập hàng mới có giá thì tự hết tình trạng trên.
2. **Trả hàng & Lợi nhuận gộp → Định giá tồn kho & mở sổ** có nút **Khai giá**. Phiếu cần giá, số chứng từ, ngày chứng từ, lý do và số lượng ở từng nơi.
3. Khai giá không đổi số tồn và không sửa đơn đã bán. Hệ thống không gợi ý giá từ danh mục.
4. Chỉ khai được cho số hàng đang chưa có giá. Số tồn vừa đổi thì báo tải lại.
5. Hủy được phiếu khai nhầm khi hàng đó chưa bán, nhập hoặc chuyển sau khi khai.
6. Cần quyền xem giá vốn **và** quyền điều chỉnh kho, đúng phạm vi cửa hàng. Nhật ký ghi người khai và chứng từ, không ghi giá.
7. Bấm đúp hoặc gửi lại chỉ tạo một phiếu.

API: `GET` và `POST /api/v1/finance/cost-declarations`, `POST /api/v1/finance/cost-declarations/{id}/void`.

Migration `20270107_0071` thêm bảng `stock_cost_declarations` và loại bút toán số lượng 0. Đã có phiếu khai thì migration từ chối hạ, vì hạ sẽ làm mất chứng từ của giá trị tồn.

## 4. POS-03: giảm giá của nhân viên

Trước đây giảm 10% dòng rồi 10% đơn thành 19%. Nay máy chủ chặn khi tổng vượt 10% giá trị hàng, ở cả bước báo giá và bước lưu. Quản lý không bị giới hạn này.

## 5. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** giá đặt tay phải lưu thành bản ghi riêng có người và thời điểm, như [`product.value`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product_value.py#L4-L30).
- **Khác:** ở đây bắt buộc có chứng từ, chỉ áp dụng cho hàng chưa có giá, và giá đi qua sổ kho.
- Phần đã đọc không có hạn mức giảm giá tương đương POS-03.

Quyết định đầy đủ: ADR-V5-16 trong [DECISIONS.md](../../DECISIONS.md). Điểm chờ xác nhận: mục 50 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 6. Giới hạn đã biết

- Mỗi phiếu khai cho một mặt hàng, ở một hoặc nhiều nơi. Máy chủ đang có 4.833 mặt hàng chưa có giá vốn; khai hết từng cái là không thực tế, nên đã làm thêm phần [khai bằng tệp](ODOO-W3-03-KHAI-BANG-TEP.md).
- Bảng định giá chỉ hiện 120 dòng đầu, cần tìm theo mã hoặc tên.
- Hơn 70 đường ghi cũ của API chờ khóa cơ sở dữ liệu ngay trên vòng xử lý chính, nên một yêu cầu phải chờ có thể làm chậm các yêu cầu khác. Hai đường ghi mới đã tránh việc này. Phần cũ thuộc phạm vi đo tải của W3-04, chưa sửa.

## 7. Kiểm thử

- Test viết trước. Hai test DATA-04 trượt trên mã cũ rồi đạt sau khi sửa.
- `tests/commerce/test_cost_declarations.py` và `tests/sales/test_staff_discount_ceiling.py`. Test bấm đúp ép hai yêu cầu cùng chờ khóa; nó trượt khi bỏ bước kiểm tra lại sau khóa.

**Toàn bộ test máy chủ:** 997 đạt, 20 trượt. Trong 20 test trượt:

- 15 test là lỗi cũ đã ghi ở các gói trước.
- `test_postgres_integration_suite_fails_loudly…` và `test_last_admin_invariant…` vốn không ổn định.
- `test_only_people_who_may_see_cost…` đọc sai tên cột nhật ký. Đã sửa test.
- Hai test khởi động máy chủ (`tests/ai/test_launcher_env.py`) hết giờ chờ 45 giây khi ổ đĩa chậm. Chạy lại vẫn trượt vài lần, rồi đạt 7/7 khi mã đã nạp sẵn. Mã trước W3-03 cũng khởi động chậm như vậy (10 đến 93 giây), nên không phải do gói này.

Trong lúc chạy toàn bộ, câu chữ ở màn Cố vấn và câu báo quá mức giảm giá được sửa. Sau đó chạy lại trên mã cuối: khai giá và giảm giá 29/29 đạt; Cố vấn và Excel điều hành 9/10, test trượt là lỗi cũ.

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đạt. Test web 193/194; test trượt là `validateProductFormValues`, lỗi cũ.

**Trình duyệt, trên dữ liệu cô lập:** không tràn ngang, không lỗi trang. Đã khai, bấm đúp, hủy phiếu, và kiểm tra bốn vai trò: chủ chuỗi và quản lý cửa hàng khai được, quản lý chỉ thấy cửa hàng mình; tài khoản chỉ xem không nhận số tiền vốn; nhân viên không mở được màn này. Ảnh: [tổng quan](../../screenshots/odoo-w3-03/01_tong_quan.png), [định giá tồn](../../screenshots/odoo-w3-03/02_dinh_gia_ton.png), [khai giá](../../screenshots/odoo-w3-03/03_khai_gia.png), [hủy phiếu](../../screenshots/odoo-w3-03/04_huy_phieu.png), [điện thoại](../../screenshots/odoo-w3-03/05_dien_thoai.png).

## 8. Phát hành

- API và web `20270101-odoo-w3-03`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic `20270107_0071`.
- Trước khi chuyển: sao lưu `D:\RetailBackups\pre_20270101-odoo-w3-03\`. Trên bản sao dữ liệu máy chủ đã thử nâng, hạ migration, chạy lại bản cũ, khai giá, gửi lại, hủy, và xác nhận migration từ chối hạ khi đã có phiếu. Bản sao đã xóa. Sau lượt thử này chỉ đổi cách ghi số tiền trong câu báo quá mức giảm giá.
- Số liệu trước và sau giống nhau: 4.500 đơn, 20.806 dòng hàng, tồn 3.671.875, 32.578 dòng sổ kho, doanh thu 2.430.692.960 ₫. Không có phiếu khai giá nào được tạo trên máy chủ thật.
- Máy chủ chưa có hàng trả, nên hiện doanh thu thuần bằng tổng doanh thu.
- Kiểm tra công khai: trang đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, API từ chối khi chưa đăng nhập. **Chưa xem giao diện sau đăng nhập trên máy chủ thật.**
- Quay lại: chạy `alembic downgrade 20270106_0070` trong container API trước, rồi dùng API `20261231-odoo-w3-02` và web `20261230-odoo-w3-01`. Khi đã có phiếu khai giá thì không hạ được; phải sửa tiến.
