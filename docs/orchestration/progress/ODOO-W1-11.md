# ODOO-W1-11: đơn online xin hàng qua cùng một cửa với kho

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-08 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-11 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo phiếu hay đơn nào trên máy chủ thật.

## 1. Quy tắc

Lập phiếu chuyển kho cho đơn online cần đúng các quyền như lập ở màn kho:

- có quyền điều chỉnh kho (`inventory:adjust`), nên nhân viên quầy không lập được;
- có quyền tại **cửa hàng xuất hàng**, nên quản lý cửa hàng A không tự lấy hàng của B, và ngược lại;
- có quyền tại cửa hàng xử lý đơn (đã có từ trước).

Vì vậy phiếu giữa hai cửa hàng thường do quản lý chuỗi lập. Cửa hàng xuất tự xuất hàng, cửa hàng nhận tự nhận.

## 2. Lỗi đã sửa

| Tình huống | Trước đây | Bây giờ |
| --- | --- | --- |
| Quản lý A lấy hàng của B qua đơn online | Được (màn kho trả 403) | 403 |
| Nhân viên quầy lập phiếu qua đơn online | Được | 403 |
| Bấm lập phiếu lần hai với nơi xuất khác | Đơn đổi nơi xuất, phiếu giữ nơi cũ | 409, báo mã phiếu đang có |
| Phiếu của đơn đã bị hủy | Không lập lại được | Lập được phiếu mới |
| Đơn có hai quy cách của cùng sản phẩm | Lỗi 503 | Gộp thành một dòng |
| Mở phiếu của đơn online ở màn kho | Mã `stx_…` bị từ chối (422) | Mã `trf_…` như mọi phiếu khác |

## 3. Cách sửa

`create_transfer_in_tx` trong `inventory/service.py` kiểm tra quyền và ghi phiếu nháp. Màn kho (`create_transfer`) và đơn online (`transition_order_fulfillment`) đều gọi hàm này. Đơn online ghi phiếu và trạng thái đơn trong cùng một giao dịch.

Không có migration, không đổi hợp đồng API, không đổi giao diện.

## 4. File

- API: `inventory/service.py`, `commerce/fulfillment_service.py`
- Test: `tests/commerce/test_online_order_transfer.py` (mới, 6 ca)

## 5. Kiểm thử

**Test nghiệm thu** `test_online_order_transfer.py`: quản lý A lấy của B, quản lý B lấy của A, nhân viên quầy A lấy của B đều bị 403 ở cả màn kho lẫn đơn online, và không để lại phiếu nào. Thêm một ca đi hết từ lập phiếu, xuất, nhận tới báo sẵn sàng nhận. Mã cũ trượt 6/6 ca; mã mới đạt 6/6.

**API:** 786/801 test đạt; 15 test trượt đều đã có từ trước. Ba test trượt trong lượt chạy đầy đủ nhưng đạt khi chạy riêng, đã tính là đạt:

- `test_a_stock_file_and_a_sale_at_the_same_time` và `test_ops_39_alembic_0038…`: do máy quá tải.
- `test_manual_transfer_lifecycle…`: chập chờn do một lỗi có sẵn, xem mục 7.

Không có thay đổi giao diện nên không kiểm tra lại trình duyệt sau đăng nhập.

**Trên bản sao dữ liệu máy chủ**, với hai tài khoản chi nhánh tạo riêng để thử:

| Thao tác | Bản cũ | Bản mới |
| --- | --- | --- |
| Quản lý chi nhánh lấy hàng nơi khác | 200 | 403 |
| Nhân viên quầy lấy hàng nơi khác | 200 | 403 |
| Quản lý chuỗi lập phiếu, rồi bấm lại | 200, 200 | 200, 409 |
| Xuất kho phiếu vừa lập | 422 | 200 |

## 6. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`, chỉ thay API, bản `20261223-odoo-w1-11`. Web giữ `20261223-odoo-w1-10`.
- **Sao lưu:** `D:\RetailBackups\pre_20261223-odoo-w1-11\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** danh sách phiếu chuyển, đơn online, màn kho và bổ sung hàng trả 200; chưa đăng nhập bị 401. Trang đăng nhập và cửa hàng trả 200.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.

### Quay lui

Không có migration, không cần khôi phục dữ liệu:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261223-odoo-w1-10\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261223-odoo-w1-10\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 7. Còn lại

- Hình thức "nhận qua điều chuyển" **vẫn đóng** cho đơn mới, và máy chủ không có đơn nào loại này. Gói này chưa giữ hàng cho khách khi hàng về, cũng chưa trừ kho lúc khách nhận (ON-03). Phải xong **W2-01** mới mở lại được.
- Màn đơn online vẫn bắt gõ mã chi nhánh nguồn thay vì chọn từ danh sách (W4-01).
- Cửa hàng chưa có cách "đề nghị" xin hàng chờ nơi xuất duyệt. Audit nêu như một lựa chọn, chưa được yêu cầu.
- Phiếu nháp sinh từ kế hoạch bổ sung hàng có đường ghi riêng, đã kiểm tra quyền ở nơi xuất từ trước nên giữ nguyên.
- Lỗi có sẵn ở nhật ký kiểm toán, phát hiện khi kiểm thử gói này, đã sửa ở mục 8.

**Tiếp theo:** hết Đợt 1. Gói kế là W2-01 (mở lại điều chuyển và đặt trước).

## 8. Bổ sung `20261223-odoo-w1-11b`: nhật ký kiểm toán không cắt mã nữa

**Lỗi (có từ trước):** bước che số điện thoại nhầm các dãy số trong mã là số điện thoại, nên tìm nhật ký theo mã không ra.

| Loại | Trước | Sau |
| --- | --- | --- |
| Mã đơn, mã khách (`cord_…`, `scus_…`) | 7% bị cắt | 0% |
| Mã phiếu (`trf_…`) | 9% bị cắt | 0% |
| Mã đơn `ONL-…` | 24% bị cắt | 0% |
| Mã giao dịch VNPAY | 85% bị cắt | 0% |
| Mã giao dịch `FT…` | Luôn bị cắt | Giữ nguyên |
| Số tiền dạng chữ từ 9 chữ số | Bị cắt | Giữ nguyên |

**Sửa:** `audit/redaction.py` nhận đúng dạng mã do hệ thống sinh và số tiền có đơn vị, phần còn lại vẫn che như cũ. Số điện thoại, email, khóa và mật khẩu vẫn bị che. Thử 300.000 chuỗi có số điện thoại ngẫu nhiên: không số nào lọt thêm so với bản cũ.

**Kiểm thử:** `tests/audit/test_audit_codes_stay_whole.py` (mới, 26 ca): mã cũ trượt 15, mã mới đạt 26. Chạy lại nhóm nhật ký, thương mại, bán hàng, vận hành, di động, tổ chức, khách hàng và kiểm kê: 376/376 đạt. Không chạy lại toàn bộ. `test_manual_transfer_lifecycle…` chạy lặp 21 lần đều đạt.

**Triển khai:** chỉ thay API. Dữ liệu trước và sau không đổi. Trên máy chủ, 4.500 đơn, 152 khách và 7 phiếu chuyển đều giữ nguyên mã; chuỗi nhật ký 118 dòng vẫn toàn vẹn. Sao lưu tại `D:\RetailBackups\pre_20261223-odoo-w1-11b`. Quay lui: dùng lệnh ở mục 6, thay `20261223-odoo-w1-10` trong hai đường dẫn bằng `20261223-odoo-w1-11`.

**Còn lại:** nhật ký chỉ cho ghi thêm, nên các dòng cũ đã bị cắt giữ nguyên (máy chủ có 1 dòng). Mã giao dịch của ngân hàng dùng dạng khác `FT…` vẫn có thể chỉ hiện 4 số cuối; mã đầy đủ vẫn nằm ở giao dịch của đơn.
