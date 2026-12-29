# ODOO-W2-02: tiền thiếu, thừa, muộn hoặc hoàn một phần

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** ON-07 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W2-02 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo đơn, thanh toán hay hoàn tiền nào trên máy chủ thật.

## 1. Lỗi và cách xử lý

| Trường hợp | Trước đây | Bây giờ |
| --- | --- | --- |
| Chuyển 100.000 rồi 20.000 cho đơn 120.000 | Đủ tiền mà vẫn chờ đối soát | Đơn tự xác nhận khi tổng đã nhận vừa đủ |
| Chuyển thiếu rồi hết giờ | Đơn thành "hết hạn" dù đã nhận tiền | Đơn vào danh sách cần quyết định; hàng được nhả, tiền vẫn được theo dõi |
| Chuyển thừa | Đóng ngoại lệ không đổi đơn, hàng bị giữ mãi | Nhân viên nhận đơn hoặc hủy; khoản thừa nằm trong danh sách cần hoàn |
| Trả hai lần cho đơn đã xác nhận | Đơn dừng lại | Đơn đi tiếp, chỉ hoàn khoản thừa |
| Hoàn một phần trước khi giao | Không giao được | Phần còn lại giao bình thường |
| Hoàn hết trước khi giao | Không có bước tiếp theo rõ ràng | Dừng giao, lập yêu cầu hủy để đưa hàng về kho |

## 2. Ba quyết định

Nằm ở **Quản trị Website → Thanh toán & Đối soát → Tiền cần quyết định**. Mỗi quyết định bắt buộc có lý do, ghi người làm và nhật ký kiểm toán.

| Quyết định | Khi nào được chọn | Kết quả |
| --- | --- | --- |
| Nhận đơn và giao | Đã nhận đủ hoặc thừa, còn hàng, khách chưa hủy, tiền khớp chứng từ | Đơn đã xác nhận; hàng xuất hoặc giữ như đơn trả đủ; khoản thừa chờ hoàn |
| Chờ khách chuyển bù | Còn thiếu và còn trong giờ giữ hàng | Giữ hàng thêm 120 phút kể từ lúc quyết định |
| Hủy đơn, hoàn tiền | Đơn chưa xác nhận | Đơn đã hủy, hàng nhả ra, toàn bộ tiền đã nhận chờ hoàn |

Đơn đã xác nhận thì hủy bằng nút **Hủy đơn đã thu tiền** ở màn Đơn hàng. Nút này lập yêu cầu hủy; hàng được kiểm trước khi hoàn tiền, theo luồng W1-01.

## 3. Quy tắc

1. Mọi màn hỏi cùng một nơi (`commerce/order_money.py`) xem đơn còn thiếu bao nhiêu, phải trả lại bao nhiêu, hàng có được đi tiếp không.
2. Đơn chỉ rời danh sách khi tiền đã được xử lý. Không đóng được bằng ghi chú.
3. Khoản thiếu đầu tiên tự giữ hàng thêm 120 phút, một lần. Sau đó chỉ nhân viên gia hạn được.
4. Đơn khách đã hủy không mở lại, dù tiền đến đủ.
5. Khoản tiền không có chứng từ ngân hàng khớp thì không dùng để xác nhận đơn.
6. Hai người quyết định cùng lúc thì chỉ một quyết định có hiệu lực. Gửi lại cùng quyết định không tạo tác động lần hai.
7. Hoàn tiền vẫn cần quyền duyệt hoàn và nhập lại mật khẩu. Quyết định ở đây không tự chuyển tiền.
8. Doanh thu của đơn hoàn một phần tính theo số tiền cửa hàng còn giữ, không vượt giá trị đơn.

Bảng trạng thái đầy đủ: [STATE_MACHINES.md](../../commerce/STATE_MACHINES.md), mục "Tiền thiếu, thừa, muộn".

## 4. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** [`_check_amount_and_confirm_order`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/payment_transaction.py#L119-L140) xét **tổng** các khoản đã trả, không xét từng khoản.
- **Khác:** Odoo tự xác nhận khi tổng đạt mức yêu cầu, kể cả trả thừa. Ở đây trả thừa thì chờ nhân viên, vì khoản thừa phải trả lại khách.

## 5. Phía khách hàng

- Đơn thiếu ghi rõ "Bạn cần chuyển thêm …", mã QR và hướng dẫn hiện đúng số còn thiếu, có nút báo đã chuyển phần còn thiếu.
- Đơn thừa hoặc đã đóng ghi rõ số tiền cửa hàng sẽ trả lại, và không còn mời chuyển khoản.

## 6. Kiểm thử

**API:** 886 test chạy cùng lúc, 869 đạt, 17 trượt; bộ `test_synthetic_commerce_dataset.py` chạy riêng, đạt. Trong 17 test trượt:

- 15 test là lỗi cũ đã ghi từ các gói trước.
- `test_orders_waiting_for_the_store_are_counted_for_staff` so khớp chính xác danh sách nút của nhân viên. Gói này thêm nút hủy đơn đã thu tiền, nên danh sách mong đợi được thêm đúng nút đó; vẫn so khớp chính xác và đã đạt.
- `test_last_admin_invariant…` chập chờn có sẵn. Chạy riêng 4 lần: 2 đạt, 2 trượt. Khi hai quản trị viên hạ quyền nhau cùng lúc, người thua có lúc nhận 401 thay cho 403 hoặc 409; hệ thống vẫn còn đúng một quản trị viên. Chưa sửa vì ngoài phạm vi.

**Chạy lại trên mã cuối cùng**, sau khi sửa câu chữ và màn hình: 306/306 test thương mại, thông báo và VNPAY đạt.

| Yêu cầu | Kết quả |
| --- | --- |
| Thiếu, bù đủ thì tự xác nhận và xuất kho một lần | Đạt |
| Thiếu, hết giờ thì không ghi "hết hạn"; tiền vẫn được theo dõi | Đạt |
| Tiền bù đến muộn cần người quyết định và cần còn hàng | Đạt |
| Thừa: giao bình thường, chỉ hoàn khoản thừa, doanh thu bằng giá bán | Đạt |
| Trả hai lần không làm dừng đơn đã xác nhận | Đạt |
| Hoàn một phần rồi giao; hoàn hết thì dừng giao | Đạt |
| Khách hủy sau khi chuyển thiếu; tiền đến sau khi hủy chỉ được hoàn | Đạt |
| Thiếu quyền hoặc khác chi nhánh bị từ chối ở API | Đạt |
| Hai người quyết định cùng lúc chỉ có một kết quả | Đạt |
| Tiền không có chứng từ, giao dịch cổng đáng ngờ không xác nhận đơn | Đạt |
| Điều chuyển và đặt trước theo cùng quy tắc | Đạt |

**Giao diện:** kiểm tra kiểu, lint (không lỗi) và dựng bản chạy đều đạt cho cả hai ứng dụng. Test cửa hàng 35/35. Test quản trị 176/177; test trượt là `validateProductFormValues`, đã trượt từ W1-01.

**Trình duyệt, trên dữ liệu cô lập:** ba đơn thừa, thiếu rồi bù, thiếu rồi hết giờ đi hết luồng; cửa hàng ở khổ điện thoại, quản trị ở khổ máy tính và điện thoại. Không tràn ngang. Lỗi duy nhất ghi nhận là 503 của dự báo, vì môi trường thử chưa có mô hình.

| Màn | Ảnh |
| --- | --- |
| Danh sách cần quyết định | [máy tính](../../screenshots/odoo-w2-02/01-can-quyet-dinh.png), [điện thoại](../../screenshots/odoo-w2-02/09-quan-tri-dien-thoai.png) |
| Nhận đơn và giao | [ảnh](../../screenshots/odoo-w2-02/02-nhan-don.png) |
| Hoàn khoản thừa | [ảnh](../../screenshots/odoo-w2-02/06-hoan-khoan-thua.png) |
| Nút hủy đơn đã thu tiền | [ảnh](../../screenshots/odoo-w2-02/08-nhan-vien-huy.png) |
| Khách chuyển thiếu | [cần chuyển thêm](../../screenshots/odoo-w2-02/03-khach-thieu.png), [đã báo chuyển thêm](../../screenshots/odoo-w2-02/04-khach-bao-chuyen-them.png), [hết giờ](../../screenshots/odoo-w2-02/07-khach-het-gio.png) |
| Khách chuyển thừa | [ảnh](../../screenshots/odoo-w2-02/05-khach-thua.png) |

**Trên bản sao dữ liệu máy chủ:** ba đơn 11.000 ₫. Thiếu 1.000 rồi bù thì xuất kho một lần. Thừa 5.000 thì bàn giao được, doanh thu ghi 11.000 và còn 5.000 phải trả. Thiếu rồi hết giờ thì hủy được, còn 10.000 phải trả, kho không đổi. Đối soát không có mục nào lệch.

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`. API, web và cửa hàng đều là bản `20261225-odoo-w2-02`. Gói này không có migration; Alembic vẫn là `20270104_0068`.
- **Sao lưu:** `D:\RetailBackups\pre_20261225-odoo-w2-02\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** các trang công khai trả 200; trang quản trị chưa đăng nhập bị chuyển về đăng nhập; hai API mới trả 401 khi chưa đăng nhập. Danh sách tiền cần quyết định đang trống và đối soát không có mục nào cần xử lý.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.
- **Chỉ nghiệm thu trên dữ liệu cô lập và bản sao:** chuyển thiếu, thừa, quyết định và hoàn tiền. Không làm các bước này trên máy chủ thật, và chưa xem màn sau đăng nhập trên máy chủ thật.
- **Sự cố khi chuẩn bị:** lúc 17:20, tệp `current-release.json` bị ghi nhầm sang bản chưa phát hành do chạy nhầm script. Đã sửa ngay về `20261224-odoo-w2-01` và đối chiếu mã ảnh của ba dịch vụ đang chạy, đều khớp. Không dịch vụ nào bị ảnh hưởng.

### Quay lui

Không cần hạ migration.

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261224-odoo-w2-01\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261224-odoo-w2-01\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web storefront
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`. Xử lý hết danh sách "Tiền cần quyết định" trước khi quay lui, vì bản cũ không có màn này. Không khôi phục bản sao lưu đè lên giao dịch mới.

## 8. Còn lại

- Đơn đủ tiền nhưng sai nội dung chuyển khoản được giữ hàng tới khi cửa hàng quyết định. Đơn luôn hiện trong danh sách và số báo ở menu, nhưng chưa giao cho một người cụ thể.
- Quy tắc chưa được doanh nghiệp xác nhận: mục 44 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).
