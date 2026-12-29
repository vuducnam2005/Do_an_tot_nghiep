# ODOO-W1-07: chặn ngày bán tương lai và kiểm soát ghi lùi ngày

- **Ngày:** 2026-12-22 (Asia/Ho_Chi_Minh)
- **Phạm vi:** POS-01 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-07 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md). Chỉ áp dụng cho đơn bán tại quầy.
- **Trạng thái:** đã triển khai, bản `20261222-odoo-w1-07`, cơ sở dữ liệu giữ `20270103_0067`. Chưa commit, chưa `git push`.
- **Nguồn quy tắc:** Odoo Community 20.0 [`_prepare_confirmation_values`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale/models/sale_order.py#L1681-L1690): ngày đơn lấy theo máy chủ lúc xác nhận. Không cài Odoo, không chép mã hay giao diện.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo đơn bán nào trên máy chủ thật.

## 1. Lỗi đã sửa

Trước đây mọi nhân viên xác nhận được đơn ngày 2099. Đơn đó trừ kho, ghi doanh thu, đẩy mốc dữ liệu tới 2099 và không sửa lại được.

## 2. Quy tắc

| Ngày bán so với hôm nay | Nhân viên quầy | Quản lý, quản lý chi nhánh, quản trị |
| --- | --- | --- |
| Hôm nay | Xác nhận được | Xác nhận được |
| Tương lai | 422 | 422, có lý do cũng không được |
| Quá khứ | 403, có lý do cũng không được | Bắt buộc có lý do, thiếu thì 422 |

- **"Hôm nay"** là ngày của máy chủ theo giờ `Asia/Ho_Chi_Minh`. Ngày trên máy tính của người bán không được dùng.
- **Kiểm tra hai lần khi xác nhận:** một lần trước khi làm gì khác, một lần sau khi đã khóa tồn kho và ngay trước khi ghi sổ. Đơn chờ khóa qua nửa đêm vẫn bị xét theo ngày mới.
- **Đơn nháp** vẫn lưu được với ngày bất kỳ nhưng không động tới kho, doanh thu, giá vốn hay báo cáo.
- **Đơn đã xác nhận** không đổi ngày được. Gửi lại đúng yêu cầu xác nhận cũ thì nhận lại kết quả cũ, không bán lần hai.
- **Không áp dụng** cho đơn online, nhập dữ liệu lịch sử và đơn đã xác nhận trước đó.
- **Không giới hạn số ngày ghi lùi**, vì chưa có chính sách. Câu hỏi ở mục 40 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 3. Quyền và nhật ký

Dùng lại quyền `sales:import` (nạp dữ liệu bán hàng quá khứ) cộng với quyền lập đơn quầy. Không tạo vai trò hay quyền mới. Phạm vi chi nhánh vẫn được kiểm tra như trước.

Mỗi lần ghi lùi để lại hai dấu vết:

- Lịch sử của đơn: ngày bán và lý do, xem được trong ngăn chi tiết.
- Nhật ký kiểm toán trung tâm, sự kiện `SALE_BACKDATED`: ngày bán, giờ xác nhận thật, người, chi nhánh, lý do, múi giờ, trạng thái trước và sau. Nhật ký này nối chuỗi mã băm nên sửa lén sẽ bị phát hiện.

Lý do tối đa 200 ký tự và được che số điện thoại, email, khóa bí mật trước khi lưu. Lý do không được ghi vào log kỹ thuật.

Lỗi tìm thêm khi viết test: bộ che số điện thoại che nhầm một phần mã đơn dạng `HDB-20261222-712882`. Đã sửa. Ngày trong mã đơn giờ cũng theo ngày Việt Nam.

## 4. Giao diện

- Dưới ô ngày bán luôn có một dòng: hôm nay, bị từ chối vì sao, hoặc cảnh báo ghi lùi.
- Ô lý do chỉ hiện với người có quyền. Thiếu lý do thì báo ngay tại ô và đưa con trỏ tới đó.
- Khi máy chủ từ chối, giỏ hàng và các ô đã nhập được giữ nguyên.
- Tổng tiền và hai nút lưu, xác nhận nằm trên một thanh luôn nhìn thấy khi form đang mở.
- Ngăn chi tiết của đơn nháp có cùng quy tắc.

Lỗi tìm thêm khi thử trình duyệt: ngăn chi tiết tự tải lại và xóa phần đang nhập mỗi khi báo cáo vừa cập nhật. Đã sửa.

## 5. File và migration

Không có migration. Cơ sở dữ liệu giữ `20270103_0067`.

| Nhóm | File |
| --- | --- |
| API | `sales/operational_service.py`, `sales/operational_schemas.py`, `audit/redaction.py`, `core/errors.py` |
| Web | `sales/sale-date-notice.tsx` (mới), `sales/{sales-operational-panel,operational-sale-drawer,sales-view}.tsx`, `sales/sales-helpers.ts`, `audit/audit-helpers.ts`, `types/sales.ts`, `(protected)/sales/page.tsx` |
| Test | `tests/sales/test_sale_date_policy.py` (mới), `tests/unit/sales-helpers.test.mjs` |

API chỉ thêm trường: `backdate_reason` (tùy chọn) khi xác nhận, `business_date` trong câu trả lời. Client cũ vẫn bán được đơn hôm nay.

Năm file test cũ xác nhận đơn có ngày cũ nên được thêm lý do hoặc dùng ngày Việt Nam. Không bỏ hay nới điều kiện nào.

## 6. Kiểm thử

| Bộ | Kết quả |
| --- | --- |
| Test ngày bán, chạy trên mã cũ | 25/27 trượt. Mã cũ không từ chối ngày tương lai hay ghi lùi, và chưa biết trường lý do |
| Test ngày bán, mã mới | 28/28 đạt trên PostgreSQL thật (thêm 1 ca về mã đơn) |
| Toàn bộ API | 717/733 đạt sau khi chạy lại 4 ca, 16 trượt |
| Web | Kiểu dữ liệu và bản dựng đạt; lint 0 lỗi, 7 cảnh báo cũ; unit 167/168, trượt 1 ca cũ |
| Cửa hàng trực tuyến | Không chạy vì không đổi mã |

Test ngày bán gồm: hôm nay, ngày mai, 2099, 00:30 và 23:59 giờ Việt Nam, giao thừa, nửa đêm trôi qua khi đang chờ khóa kho, ba vai trò, thiếu lý do, bấm xác nhận hai lần cùng lúc, khác chi nhánh, khác doanh nghiệp, đơn nháp, giá vốn, lô và đơn online.

Lượt chạy đầu có 19 ca trượt:

- 15 ca đã có từ trước, đúng danh sách ở mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md).
- 1 ca tài chính xác nhận đơn tháng 4 mà chưa gửi lý do. Đã thêm lý do vào test, đạt.
- 2 ca trượt vì máy quá tải (`test_ops_39_alembic_0038…`, `test_postgres_integration_suite…`). Chạy riêng thì đạt.
- 1 ca chập chờn có sẵn (`test_last_admin_invariant…`): mã trước W1-07 cũng trượt; mã mới chạy một mình thì đạt, chạy cùng cả file thì trượt. Vẫn tính là trượt.

Ca web trượt là `validateProductFormValues`, có từ trước.

**Trình duyệt, dữ liệu cô lập, máy tính 1366 px và điện thoại 390 px, hai vai trò.** Máy thử đặt múi giờ sớm hơn Việt Nam một ngày:

- Form vẫn mặc định đúng ngày Việt Nam.
- Ngày mai và hôm qua thiếu quyền: báo ngay tại ô, không gửi lệnh nào, kho và doanh thu không đổi.
- Form mở trước nửa đêm: máy chủ từ chối, giỏ hàng còn nguyên, đổi về hôm nay thì bán được.
- Ghi lùi bằng bàn phím và ghi lùi từ đơn nháp đều chạy, lý do hiện trong lịch sử đơn.
- Không tràn ngang, không nút nào bị cắt chữ, nút xác nhận luôn trong màn hình.

Chưa thử với bàn phím ảo trên điện thoại thật.

**Ảnh:** [nhân viên, ngày tương lai](../evidence/odoo_w1_07/nhanvien_tuonglai.png) ([điện thoại](../evidence/odoo_w1_07/nhanvien_tuonglai_m.png)) · [nhân viên, ngày cũ](../evidence/odoo_w1_07/nhanvien_quakhu.png) · [quản lý thiếu lý do](../evidence/odoo_w1_07/quanly_quakhu_m.png) · [quản lý đã nhập lý do](../evidence/odoo_w1_07/quanly_lydo.png) · [đơn nháp](../evidence/odoo_w1_07/quanly_ngan.png) · [lịch sử đơn](../evidence/odoo_w1_07/quanly_nhatky.png)

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`, chỉ thay API và web. Cửa hàng `https://shop.ducnamdev.site` giữ bản `20261222-odoo-w1-02`.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-07\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được.
- **Chạy thử trên bản sao:** đủ bốn vai trò với hôm nay, ngày mai, hôm qua có và không có lý do. Kết quả đúng bảng ở mục 2; mọi lần bị từ chối đều không đổi kho và doanh thu. Bản cũ đọc được dữ liệu do bản mới ghi. Bản sao đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** quy tắc trả đúng kết quả cho quyền quản trị và quyền nhân viên. Xem và xác nhận đơn quầy khi chưa đăng nhập đều trả 401. Các trang nội bộ về `/login`; cửa hàng trả 200.
- **Sức khỏe:** `READY`, nhật ký không có lỗi 5xx, không có khóa bí mật. Không dịch vụ nào khác bị khởi động lại; 9router vẫn chạy. VNPAY vẫn tắt.
- **Dữ liệu cũ:** máy chủ chưa có đơn quầy đã xác nhận nào, không có doanh thu hay mốc dữ liệu nào ở tương lai.
- **Chưa làm trên máy chủ thật:** xác nhận đơn sau đăng nhập, vì sẽ tạo giao dịch bán thật.

### Quay lui

Không có migration nên chỉ cần chạy lại bản cũ. Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch mới.

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-06\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-06\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 8. Giới hạn còn lại

- Chưa có giới hạn số ngày ghi lùi.
- Ghi lùi vào ngày chi nhánh đã chốt sổ chưa bị chặn. Số đã chốt không tự đổi theo.
- Ghi lùi chỉ đổi ngày ghi doanh thu. Hàng vẫn xuất kho và tính giá vốn theo lúc xác nhận.
- Ngày khách trả hàng tại quầy vẫn nhận được ngày tương lai. Việc này nằm ngoài phạm vi POS-01.
- Lý do ghi lùi có dãy số giống số điện thoại sẽ bị che một phần.
