# ODOO-W1-08: chốt kiểm kê không xóa mất hàng đã bán sau lúc đếm

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-02 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-08 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** đã triển khai, bản `20261223-odoo-w1-08`, cơ sở dữ liệu giữ `20270103_0067`. Chưa commit, chưa `git push`.
- **Nguồn quy tắc:** Odoo Community 20.0 [`stock_inventory_conflict`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/wizard/stock_inventory_conflict.py#L16-L24): khi tồn đã đổi, người dùng chọn giữ số đếm hoặc giữ chênh lệch. Không cài Odoo, không chép mã hay giao diện.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo phiếu kiểm kê nào trên máy chủ thật.

## 1. Lỗi đã sửa

Sổ có 10, đếm được 10, sau đó bán 3 còn 7. Chốt phiếu bị chặn đúng, nhưng nút "Làm mới tồn & chốt lại" đưa tồn về 10 kèm bút toán thừa +3. Ba sản phẩm đã bán coi như chưa bán.

## 2. Quy tắc

Khi tồn hiện tại khác số sổ sách lúc lưu phiếu, người chốt phải chọn một trong hai cách:

| Cách chốt | Dùng khi | Ví dụ trên |
| --- | --- | --- |
| Giữ chênh lệch lúc đếm (chọn sẵn) | Đếm xong rồi hàng mới bán hoặc nhập | Tồn 7 |
| Lấy theo số đếm | Vừa đếm lại và trên kệ đúng bằng số đếm | Tồn 10 |

- **Không chọn** thì bị từ chối (409), không gì thay đổi.
- **Lấy theo số đếm** chỉ được nhận khi người dùng đã xem đúng số tồn hiện tại. Có thêm đơn bán sau lúc xem thì bị từ chối và phải xem lại.
- **Giữ chênh lệch** không cần xem lại, vì đơn bán thêm vẫn được trừ đúng.
- **Không đủ tồn để trừ chênh lệch** (ví dụ thiếu 9 nhưng chỉ còn 8, hoặc phạm vào hàng đang giữ cho đơn online) thì từ chối, yêu cầu đếm lại.
- **Tồn đổi rồi trở về đúng số cũ** thì không có gì phải chọn, vì hai cách cho cùng kết quả.
- Một phiếu có nhiều mặt hàng thì một lựa chọn áp dụng cho cả phiếu.

## 3. Quyền và nhật ký

Quyền giữ nguyên: `inventory:adjust` và đúng chi nhánh. Nhân viên quầy không tạo và không chốt được phiếu.

Mỗi lần chốt khi tồn đã đổi có một sự kiện `STOCKTAKE_CONFLICT_RESOLVED` trong nhật ký kiểm toán: cách chọn, giờ đếm, và từng mặt hàng với số đếm, số sổ lúc đếm, tồn trước và sau. Dòng sổ kho cũng ghi rõ cách chọn.

Sửa kèm: bộ che số điện thoại có thể che nhầm mã phiếu dạng `KK-20261223-123456`.

## 4. Giao diện

- Bảng chọn mở ngay trong thẻ phiếu, hiện: số sổ lúc đếm, số đếm, tồn hiện tại và **tồn sau khi chốt**, đổi theo lựa chọn.
- Liệt kê tối đa 5 giao dịch mới nhất sau lúc đếm, kèm mã chứng từ. Phần thay đổi không có giao dịch giải thích được báo riêng.
- Bảng này không hiện giá vốn hay thông tin khách.
- Form tạo phiếu nhắc lưu ngay khi đếm xong.

## 5. File và migration

Không có migration. Cơ sở dữ liệu giữ `20270103_0067`.

| Nhóm | File |
| --- | --- |
| API | `inventory/service.py`, `inventory/schemas.py`, `audit/redaction.py` |
| Web | `inventory/stocktake-conflict-panel.tsx` (mới), `inventory/inventory-stocktakes-docs-tab.tsx`, `inventory/inventory-helpers.ts`, `audit/audit-helpers.ts`, `lib/api/client.ts`, `types/inventory.ts` |
| Test | `tests/inventory/test_stocktake_conflict.py` (mới), `tests/unit/inventory-helpers.test.mjs`, `tests/unit/plain-language.test.mjs` |

API chỉ thêm trường: `conflict_resolution`, `conflict_token` khi chốt; `conflict` trong chi tiết phiếu nháp. Cờ cũ `refresh_book_if_changed` vẫn chạy như trước trong một bản phát hành để trang đang mở không hỏng, có ghi nhật ký. Cờ này đã được gỡ ở [W1-09](ODOO-W1-09.md).

## 6. Kiểm thử

| Bộ | Kết quả |
| --- | --- |
| Test kiểm kê, mã cũ | 15/19 trượt. Mã cũ chưa có lựa chọn và chưa biết các trường mới |
| Test kiểm kê, mã mới | 19/19 đạt trên PostgreSQL thật |
| Toàn bộ API | 736/752 đạt sau khi chạy lại 1 ca, 16 trượt |
| Web | Kiểu dữ liệu và bản dựng đạt; lint 0 lỗi, 7 cảnh báo cũ; unit 168/169, trượt 1 ca cũ (`validateProductFormValues`) |
| Cửa hàng trực tuyến | Không chạy vì không đổi mã |

Test kiểm kê gồm: đếm khớp, thiếu, thừa; bán thêm sau lúc xem; chốt và bán cùng lúc; không đủ tồn; gửi lại yêu cầu cũ; chốt hai lần; cờ cũ; giá vốn; nhật ký; khác chi nhánh; nhân viên thiếu quyền.

Lượt chạy đầu có 17 ca trượt, không ca nào do W1-08:

- 15 ca đã có từ trước, đúng danh sách ở mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md).
- 1 ca chập chờn có sẵn (`test_last_admin_invariant…`). Chạy một mình thì đạt; vẫn tính là trượt.
- 1 ca hết giờ do máy quá tải (`test_postgres_integration_suite…`). Chạy riêng thì đạt.

**Trình duyệt, dữ liệu cô lập, 1366 px và 390 px, ba vai trò:** cả hai cách chốt, bán thêm sau lúc xem, không đủ tồn, để sau, chốt bình thường, chọn bằng bàn phím đều đúng. Không tràn ngang, không nút nào bị cắt chữ, không lỗi trang.

**Ảnh:** [giữ chênh lệch](../evidence/odoo_w1_08/giuchenh.png) ([điện thoại](../evidence/odoo_w1_08/giuchenh_m.png)) · [lấy theo số đếm](../evidence/odoo_w1_08/sodem_m.png) · [có đơn bán thêm](../evidence/odoo_w1_08/doithem_m.png) · [không đủ tồn](../evidence/odoo_w1_08/khongdu.png) · [form tạo phiếu](../evidence/odoo_w1_08/tao.png)

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`, chỉ thay API và web. Cửa hàng `https://shop.ducnamdev.site` giữ bản `20261222-odoo-w1-02`.
- **Sao lưu:** `D:\RetailBackups\pre_20261223-odoo-w1-08\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được.
- **Chạy thử trên bản sao dữ liệu máy chủ:** quản trị, quản lý và quản lý chi nhánh chốt được cả hai cách với số tồn đúng; không chọn thì 409; nhân viên quầy bị từ chối 403. Sổ kho khớp tồn, chuỗi nhật ký nguyên vẹn. Bản cũ đọc được dữ liệu do bản mới ghi. Bản sao đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** chưa đăng nhập thì xem và chốt phiếu đều 401; quyền nhân viên quầy chốt phiếu bị 403; lựa chọn lạ bị 422. Các trang nội bộ về `/login`; cửa hàng trả 200.
- **Sức khỏe:** `READY`, không có lỗi 5xx, nhật ký không có khóa bí mật. Không dịch vụ nào khác bị khởi động lại; 9router vẫn chạy. VNPAY vẫn tắt.
- **Dữ liệu cũ:** máy chủ chưa có phiếu kiểm kê nào, nên lỗi này chưa làm sai tồn ở đó.
- **Chưa làm trên máy chủ thật:** chốt một phiếu sau đăng nhập, vì sẽ thay đổi tồn kho thật.

### Quay lui

Không có migration nên chỉ cần chạy lại bản cũ. Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch mới.

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-07\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-07\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 8. Giới hạn còn lại

- Số sổ sách được lấy lúc **lưu phiếu**, không phải lúc bắt đầu đếm. Đếm xong, bán hàng, rồi mới lưu phiếu thì hệ thống không biết được.
- Chênh lệch lớn chưa cần người thứ hai duyệt vì chưa có ngưỡng (mục 41 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md)).
- Chưa sửa được số đếm trên phiếu nháp và chưa hủy được phiếu nháp. Đếm lại ra số khác thì phải lập phiếu mới.
- Màn hình tạo phiếu một mặt hàng mỗi lần, như trước.
- INV-03 (bảng tồn tổng hợp sai khi hai giao dịch chạy cùng lúc) đã sửa ở [W1-09](ODOO-W1-09.md).
