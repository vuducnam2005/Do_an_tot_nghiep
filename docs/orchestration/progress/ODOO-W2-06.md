# ODOO-W2-06: đổi đơn vị gốc cần xác nhận

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** PR-03 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W2-06 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md). Phần hệ số nguyên của RISK-04 đã xong ở [ODOO-W1-02](ODOO-W1-02.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, bản `20261229-odoo-w2-06`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không đổi đơn vị của sản phẩm nào trên máy chủ thật.

## 1. Lỗi và cách xử lý

Đổi đơn vị từ "Gói" sang "Thùng" khi còn 99 gói vẫn thành công. Số 99 giữ nguyên, nên 99 gói được hiểu thành 99 thùng.

Nay sản phẩm đã có tồn kho hoặc giao dịch chỉ được **đổi tên** đơn vị. Khi lưu, biểu mẫu sản phẩm hỏi lại, và người dùng phải:

1. Xác nhận 1 đơn vị cũ bằng đúng 1 đơn vị mới.
2. Ghi lý do.

Muốn bán theo thùng thì thêm quy cách bán, không đổi đơn vị gốc.

## 2. Quy tắc

1. Số tồn, giá bán, giá vốn không được quy đổi.
2. Đơn bán, phiếu nhập, phiếu trả đã lập giữ tên đơn vị cũ.
3. Quy cách bán 1:1, điều khoản nhà cung cấp và tồn hiện tại theo cửa hàng đổi tên theo trong cùng một lần lưu.
4. Không được đổi sang tên của một quy cách lớn hơn đang bán, và không được bỏ trống đơn vị.
5. Nếu người khác vừa đổi đơn vị trước, xác nhận cũ không còn hiệu lực và phải xem lại.
6. Không hỏi khi sản phẩm chưa dùng, khi điền đơn vị đang trống, hoặc khi chỉ sửa chữ hoa và khoảng trắng.
7. Mỗi lần đổi có nhật ký gồm tên cũ, tên mới, lý do và người đổi.
8. API sản phẩm và API quản trị website cùng dùng một quy tắc.

Mã lỗi: `UNIT_CHANGE_NEEDS_CONFIRMATION` (409), `UNIT_CHANGE_REASON_REQUIRED` (422). Hai trường mới `confirmed_old_unit` và `unit_change_reason` là tùy chọn. Không có migration.

## 3. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** [`_onchange_uom_id`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_template.py#L698-L708) coi đổi đơn vị là đổi tên một-một, và [`_update_uom`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/product.py#L779-L802) chặn khi có đơn vị khác đang được dùng.
- **Khác:** Odoo chỉ cảnh báo và đổi cả chứng từ cũ. Ở đây chứng từ cũ giữ nguyên, và phải có xác nhận cùng lý do.

Quyết định đầy đủ: ADR-V5-13 trong [DECISIONS.md](../../DECISIONS.md). Điểm chờ xác nhận: mục 47 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 4. Kiểm thử

**API:** 938/955 test đạt. 17 test trượt gồm 15 lỗi cũ đã ghi từ các gói trước và hai test không ổn định: `test_postgres_integration_suite_fails_loudly_when_test_url_missing` chạy riêng thì đạt; `test_last_admin_invariant_concurrency_and_lock_revokes_all_sessions` trượt ngẫu nhiên ở cả mã trước W2-06 (1/4 lần chạy riêng) và mã W2-06 (1/5 lần chạy riêng). 8 test mới trong `tests/products/test_base_unit_change.py` đều đạt.

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đạt. Test web 183/184; test trượt là `validateProductFormValues`, lỗi cũ.

**Trình duyệt, trên dữ liệu cô lập:** không tràn ngang, không lỗi trang. Ảnh: [hỏi lại](../../screenshots/odoo-w2-06/01_hoi_lai.png), [đã xác nhận](../../screenshots/odoo-w2-06/02_da_xac_nhan.png), [điện thoại](../../screenshots/odoo-w2-06/03_dien_thoai.png).

## 5. Phát hành

- API và web `20261229-odoo-w2-06`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic giữ `20270105_0069`.
- Trước khi chuyển: sao lưu `D:\RetailBackups\pre_20261229-odoo-w2-06\`, đổi thử một đơn vị trên bản sao dữ liệu máy chủ. Kho, sổ kho, doanh thu và đơn cũ không đổi. Bản sao đã xóa.
- Số liệu trước và sau giống nhau: 4.500 đơn, 20.806 dòng hàng, tồn 3.671.875, 32.578 dòng sổ kho, doanh thu 2.430.692.960 ₫.
- Kiểm tra công khai: trang đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, API từ chối khi chưa đăng nhập. **Chưa xem biểu mẫu sản phẩm sau đăng nhập trên máy chủ thật.**
- Quay lại: dùng bản `20261228-odoo-w2-05`. Không cần hạ migration.
