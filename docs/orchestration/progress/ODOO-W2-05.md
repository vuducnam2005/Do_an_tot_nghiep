# ODOO-W2-05: kết thúc giá, thay giá từ một ngày

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** PR-02 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W2-05 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, bản `20261228-odoo-w2-05`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo bảng giá nào trên máy chủ thật.

## 1. Lỗi và cách xử lý

Bảng giá trước đây chỉ có thao tác thêm. Giá cũ không có ngày kết thúc thì mọi giá mới đều bị từ chối, và không có cách nào dừng giá cũ.

Nay mỗi mức giá còn hiệu lực có hai nút, ở **Sản phẩm & Tồn kho → Giá bán**:

| Thao tác | Kết quả |
| --- | --- |
| Thay giá | Giá mới áp dụng từ ngày được chọn; giá cũ tự dừng ở hôm trước |
| Ngừng áp dụng | Giá dừng từ ngày được chọn; màn hình báo giá nào sẽ dùng thay, hoặc báo sẽ không bán được vì hết giá |

## 2. Quy tắc

1. Ngày sớm nhất được đổi là hôm nay, theo giờ Việt Nam trên máy chủ. Giá của ngày đã qua giữ nguyên, nên đơn ghi lùi ngày vẫn lấy đúng giá của ngày bán.
2. Lý do là bắt buộc. Giá cũ, giá mới, lý do và người sửa nằm trong **Lịch sử thay đổi giá** của sản phẩm.
3. Hai mức giá của cùng quy cách, cùng phạm vi không bao giờ chồng ngày. Hai người thay cùng lúc thì chỉ một người thành công.
4. Giá chưa có ngày nào đã qua mà bị thay ngay từ ngày bắt đầu thì được bỏ khỏi bảng giá, để sửa được lỗi gõ nhầm trong ngày. Lịch sử giá vẫn giữ.
5. Giá mới có ngày kết thúc thì hết ngày đó không tự quay về giá cũ.
6. Đơn đã lập giữ giá của nó.
7. Người bị giới hạn theo cửa hàng chỉ xem được giá toàn hệ thống, không có nút đổi. Máy chủ kiểm tra lại quyền này.

API: `POST /api/v1/products/price-lists/{bảng giá}/items/{mức giá}/replace` và `…/end`. Không có migration.

## 3. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** dòng giá có ngày [bắt đầu và kết thúc](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product/models/product_pricelist_item.py#L35-L41), và giá được chọn theo ngày bán.
- **Khác:** Odoo cho sửa tự do hai ngày này. Ở đây ngày đã qua bị khóa và phải có lý do.

Quyết định đầy đủ: ADR-V5-12 trong [DECISIONS.md](../../DECISIONS.md). Điểm chờ xác nhận: mục 46 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 4. Kiểm thử

**API:** 931/947 test đạt. 16 test trượt gồm 15 lỗi cũ đã ghi từ các gói trước, và `test_postgres_integration_suite_fails_loudly_when_test_url_missing` chỉ trượt khi máy nặng tải, chạy riêng thì đạt. 21 test mới trong `tests/products/test_price_list_changes.py` đều đạt.

| Yêu cầu nghiệm thu | Kết quả |
| --- | --- |
| Thay giá không chồng ngày, kể cả khi hai người thay cùng lúc | Đạt |
| Giá quá khứ vẫn tra được, đơn ghi lùi ngày lấy giá cũ | Đạt |
| Có người sửa và lý do | Đạt |
| Quầy, giỏ hàng online và trang sản phẩm cùng đổi giá | Đạt |
| Sai quyền, sai bảng giá, ngày đã qua đều bị từ chối và không đổi dữ liệu | Đạt |

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đạt. Test web 183/184; test trượt là `validateProductFormValues`, lỗi cũ.

**Trình duyệt, trên dữ liệu cô lập:** không tràn ngang, không lỗi trang.

| Màn | Ảnh |
| --- | --- |
| Thay giá | [biểu mẫu](../../screenshots/odoo-w2-05/01_thay_gia.png), [sau khi thay](../../screenshots/odoo-w2-05/02_sau_khi_thay.png), [điện thoại](../../screenshots/odoo-w2-05/06_dien_thoai.png) |
| Ngừng áp dụng | [biểu mẫu](../../screenshots/odoo-w2-05/03_ngung_gia.png), [cảnh báo hết giá](../../screenshots/odoo-w2-05/04_het_gia.png) |
| Lịch sử giá | [ảnh](../../screenshots/odoo-w2-05/05_lich_su.png) |

## 5. Phát hành

- API và web `20261228-odoo-w2-05`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic giữ `20270105_0069`.
- Trước khi chuyển: sao lưu `D:\RetailBackups\pre_20261228-odoo-w2-05\`, chạy thử đủ thao tác trên bản sao dữ liệu máy chủ. Bản sao đã xóa.
- Số liệu trước và sau giống nhau: 4.500 đơn, 20.806 dòng hàng, tồn 3.671.875, 32.578 dòng sổ kho, doanh thu 2.430.692.960 ₫.
- Kiểm tra công khai: trang đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, API từ chối khi chưa đăng nhập, không có lỗi 5xx. **Chưa xem màn Giá bán sau đăng nhập trên máy chủ thật.**
- Quay lại: dùng bản `20261227-odoo-w2-03b`. Không cần hạ migration.
