# ODOO-W3-01: đối soát tồn kho hằng ngày

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-07 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W3-01 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, bản `20261230-odoo-w3-01`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Lỗi mẫu chỉ được cài trên cơ sở dữ liệu cô lập.

## 1. Lỗi và cách xử lý

Màn đối soát cũ chỉ kiểm tra một phép cộng mà cơ sở dữ liệu đã bảo đảm sẵn, nên luôn báo khớp. Lỗi thật như đơn hoàn tất mà chưa trừ kho (ON-03) không hiện ra.

Nay hệ thống tự đối soát mỗi ngày. Kết quả nằm ở **Hệ thống & Dữ liệu nền → Giám sát dịch vụ → Đối soát kho**, và tab hiện số chỗ lệch.

| Phép kiểm | Báo lệch khi |
| --- | --- |
| Sổ kho khớp tồn từng cửa hàng | Tồn đang ghi khác tổng nhập xuất trong sổ kho, kể cả khi mất dòng tồn |
| Tổng tồn sản phẩm khớp tồn các cửa hàng | Tổng của sản phẩm khác cộng tồn các cửa hàng |
| Đơn hoàn tất đã xuất kho đủ và đúng | Đơn online hoàn tất hoặc đơn quầy đã xác nhận xuất thiếu, xuất thừa, hoặc có xuất kho mà không tìm thấy đơn |
| Số theo lô khớp tồn | Số theo lô nhiều hơn tồn, hoặc hàng bắt buộc hạn dùng còn số lượng chưa có hạn |

## 2. Quy tắc

1. Chạy một lần mỗi ngày theo giờ Việt Nam, sau 2 giờ sáng. Máy tắt ban đêm thì chạy bù khi bật lại.
2. Chỉ báo lệch, không tự sửa. Cơ sở dữ liệu từ chối mọi lệnh ghi trong lúc đối soát.
3. Mỗi phép kiểm đọc số liệu tại cùng một thời điểm, nên bán hàng đang diễn ra không gây báo nhầm.
4. Mỗi phép kiểm đếm đủ số chỗ lệch và hiện 20 chỗ lệch nhiều nhất.
5. Lần chạy hỏng, hoặc kết quả cũ hơn 36 giờ, có cảnh báo riêng.
6. Người có quyền quản lý tác vụ có thể bấm **Đối soát ngay**. Người bị giới hạn theo cửa hàng không xem và không chạy được; máy chủ kiểm tra quyền này.
7. Đơn được nạp như doanh số quá khứ chưa từng trừ kho hiện tại, nên không tính là lệch. Trên máy chủ thật có 4.500 đơn loại này.

API: `GET /api/v1/ops/stock-reconciliation`. Chạy tay dùng `POST /api/v1/jobs` với `job_type` là `STOCK_RECONCILIATION`.

Migration `20270106_0070` chỉ cho phép thêm loại tác vụ này. Khi hạ migration, chỉ kết quả đối soát bị xóa.

## 3. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** ý tưởng chạy kiểm tra tồn định kỳ. Bộ lập lịch kho gọi [`_quant_tasks`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1265-L1268), trong đó [`_clean_reservations`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1182-L1215) so số giữ hàng với phiếu kho.
- **Khác:** Odoo tự sửa số giữ hàng. Ở đây chỉ báo để người có quyền quyết định. Odoo không có báo cáo tương đương bốn phép kiểm trên trong phần đã đọc.

Quyết định đầy đủ: ADR-V5-14 trong [DECISIONS.md](../../DECISIONS.md). Điểm chờ xác nhận: mục 48 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 4. Kiểm thử

**API:** Lần chạy đầy đủ có 957/974 test đạt, 17 test trượt:
- 15 lỗi cũ đã ghi từ các gói trước.
- `test_last_admin_invariant_concurrency_and_lock_revokes_all_sessions` trượt ngẫu nhiên, đã thấy ở cả mã trước W2-06.
- `test_schedule_dispatch_concurrent_workers_crash_lease_reclaim_and_cancel` liệt kê chính xác các loại tác vụ, nên trượt vì có loại mới. Đã thêm loại mới vào danh sách mong đợi, vẫn so khớp tuyệt đối.

Sau lần sửa đó chỉ chạy lại nhóm tác vụ, cảnh báo và vận hành: 34/35 đạt. Test trượt là `test_ops_39_alembic_0038_downgrade_upgrade_and_rbac_end_to_end`, vì bước đo tải đòi 95% lượt gọi dưới 500 ms. Chạy riêng đạt 2/3 lần. Đo xen kẽ cho thấy mã cũ và mã mới nhanh như nhau, mã cũ cũng có lúc vượt ngưỡng trên máy này.
 19 test mới trong `tests/ops/test_stock_reconciliation.py` đều đạt.

| Yêu cầu nghiệm thu | Kết quả |
| --- | --- |
| Cài lỗi mẫu cho từng phép kiểm và thấy cảnh báo | Đạt |
| Nhập, bán online, bán quầy, trả hàng thật không gây báo nhầm | Đạt |
| Một lần mỗi ngày, kể cả khi khởi động lại | Đạt |
| Không số liệu nào bị sửa | Đạt |

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đạt. Test web 183/184; test trượt là `validateProductFormValues`, lỗi cũ.

**Trình duyệt, trên dữ liệu cô lập:** không tràn ngang, không lỗi trang. Ảnh: [khớp](../../screenshots/odoo-w3-01/01_khop.png), [có lệch](../../screenshots/odoo-w3-01/02_co_lech.png), [điện thoại](../../screenshots/odoo-w3-01/03_dien_thoai.png).

## 5. Phát hành

- API và web `20261230-odoo-w3-01`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic `20270106_0070`.
- Trước khi chuyển: sao lưu `D:\RetailBackups\pre_20261230-odoo-w3-01\`, thử nâng migration, đối soát, hạ migration và chạy lại bản cũ trên bản sao dữ liệu máy chủ. Bản sao đã xóa.
- Số liệu trước và sau giống nhau: 4.500 đơn, 20.806 dòng hàng, tồn 3.671.875, 32.578 dòng sổ kho, doanh thu 2.430.692.960 ₫.
- Lần đối soát thật đầu tiên chạy lúc 13:26 ngày 24/12/2026: 0 chỗ lệch ở cả bốn phép kiểm.
- Kiểm tra công khai: trang đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, API từ chối khi chưa đăng nhập. **Chưa xem màn Đối soát kho sau đăng nhập trên máy chủ thật.** Lần chạy sau 2 giờ sáng đầu tiên cũng chưa diễn ra.
- Quay lại: chạy `alembic downgrade 20270105_0069` trong container API trước, rồi dùng bản `20261229-odoo-w2-06`.
