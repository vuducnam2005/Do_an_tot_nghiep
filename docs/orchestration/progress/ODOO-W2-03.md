# ODOO-W2-03: phiếu thu cho đơn tại quầy chưa trả tiền

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** POS-02 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W2-03 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo đơn, phiếu thu hay hoàn tiền nào trên máy chủ thật.

## 1. Lỗi và cách xử lý

| Trường hợp | Trước đây | Bây giờ |
| --- | --- | --- |
| Khách trả nợ sau ngày mua | Không có chỗ ghi; xác nhận lại bị từ chối | Ghi phiếu thu, một hoặc nhiều lần, tới khi đủ |
| Ghi nhầm khoản thu | Không có cách sửa | Quản lý lập phiếu đảo kèm lý do; phiếu cũ vẫn còn |
| Khách trả lại hàng của đơn đang nợ | Không hoàn, nhưng khoản nợ cũng không được tính lại | Giá trị hàng trừ vào nợ, phần dư mới hoàn |
| Chốt ca có đơn chưa thu tiền | Đòi đủ tiền của cả đơn chưa thu nên luôn lệch | Đối chiếu với số tiền phải có trong ngày |
| Tìm khách còn nợ | Phải mở từng đơn | Lọc **Khách còn nợ**, có tổng số nợ |

## 2. Dùng ở đâu

- **Đơn bán & Nhập liệu → Tạo đơn bán:** mở một đơn chưa thu đủ, mục **Khách còn nợ** có sẵn số tiền, cách trả và mã tham chiếu.
- **Danh sách đơn:** lọc Thu tiền → **Khách còn nợ**; mỗi dòng ghi số còn nợ.
- **Phiếu in:** thêm dòng Đã thu và Khách còn nợ khi đơn chưa thu đủ.
- **Trả hàng:** phần tạm tính ghi rõ trừ bao nhiêu vào nợ và còn nợ bao nhiêu.
- **Vận hành chi nhánh → Chốt sổ cuối ngày:** ngày có đơn nợ hoặc có thu nợ thì hiện thêm dòng **Số tiền phải có trong ngày**.

## 3. Quy tắc

1. Đơn đã xác nhận không bị sửa. Kho, giá vốn, doanh thu và ngày bán không đổi khi thu hoặc đảo.
2. Còn nợ = tổng đơn − hàng đã trả lại − tiền đã thu + tiền đã hoàn, không nhỏ hơn 0. Chỉ tính ở `sales/sale_money.py`.
3. Không thu quá số còn nợ. Hai người thu cùng lúc thì xếp hàng trên đơn, người sau thấy số nợ mới.
4. Mỗi lần thu có mã riêng để gửi lại không ghi trùng. Gửi lại với số tiền khác thì bị từ chối.
5. Người được bán hàng ở chi nhánh thì được thu. Chỉ quản lý và quản trị được đảo phiếu.
6. Phiếu đảo có số tiền âm, đúng bằng phiếu gốc, bắt buộc lý do. Mỗi phiếu chỉ đảo một lần và phiếu đảo không đảo lại được.
7. Không đảo khi còn phiếu trả hàng chờ hoàn, hoặc khi tiền đó đã hoàn cho khách.
8. Ngày thu là hôm nay theo giờ Việt Nam, do máy chủ ghi. Tiền thu thuộc phiếu chốt ca của ngày thu, không phải ngày bán.
9. Mỗi lần thu và đảo có một dòng trong nhật ký kiểm toán.

10. Chốt đơn chưa thu tiền thì bắt buộc có tên khách (bổ sung ngày 2026-12-24, xem mục 9).

## 4. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** [`add_payment`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/point_of_sale/models/pos_order.py#L1035-L1039) thêm một dòng thanh toán vào đơn và tính lại tổng đã trả từ các dòng đó.
- **Khác:** Odoo ghi nợ qua một phương thức gắn với kế toán. Ở đây chưa có kế toán, nên chỉ giữ chứng từ thu, không có sổ công nợ.

## 5. Dữ liệu và API

- Migration `20270105_0069`: bảng `operational_sale_collections`, và năm cột mới ở `branch_daily_closings`. Phiếu chốt ca cũ giữ nguyên số đã lưu.
- `POST /api/v1/sales/operational-orders/{sale_id}/collections` và `POST …/collections/{collection_id}/reverse`.
- Danh sách đơn thêm bộ lọc `owed_only` và `total_outstanding_amount`. `payment_status` trả về là trạng thái hiện tại: đơn nợ đã thu đủ hiện là đã thu.

## 6. Kiểm thử

**API:** 916 test trên mã đã phát hành, 900 đạt, 16 trượt. Trong đó:

- 15 test là lỗi cũ đã ghi từ các gói trước.
- `test_postgres_integration_suite_fails_loudly_when_test_url_missing` quá thời gian khi bảy nhóm test chạy cùng lúc. Chạy riêng thì đạt.

Test mới: 29 trường hợp trong `tests/sales/test_sale_collections.py`. Bộ xóa doanh thu có thêm một phiếu thu và một phiếu đảo.

| Yêu cầu | Kết quả |
| --- | --- |
| Thu hai lần tới đủ | Đạt |
| Thu quá bị chặn, kể cả ba người thu cùng lúc | Đạt |
| Đảo phiếu bằng phiếu mới, rồi thu lại đúng | Đạt |
| Đơn đã trả tại quầy, đơn nháp và đơn hủy không thu được | Đạt |
| Nhân viên không đảo được; chi nhánh khác bị từ chối | Đạt |
| Trả hàng trước, giữa và sau khi thu | Đạt |
| Vừa thu vừa trả hàng cùng lúc không thu quá hoặc hoàn quá | Đạt |
| Chốt ca của ngày bán và của ngày thu | Đạt |
| Xóa doanh thu rồi khôi phục giữ đúng phiếu thu và phiếu đảo | Đạt |
| Hạ rồi nâng lại migration không mất phiếu thu | Đạt |

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đều đạt. Test quản trị: chỉ `validateProductFormValues` trượt, đã trượt từ W1-01.

**Trình duyệt, trên dữ liệu cô lập:** nhân viên thu hai lần, quản lý đảo phiếu, xem phiếu in, trả hàng và chốt ca; có kiểm tra ở khổ điện thoại. Không tràn ngang, không có lỗi trang.

| Màn | Ảnh |
| --- | --- |
| Đơn còn nợ | [chưa thu](../../screenshots/odoo-w2-03/01_don_no.png), [thu một phần](../../screenshots/odoo-w2-03/02_thu_mot_phan.png), [thu đủ](../../screenshots/odoo-w2-03/03_thu_du.png), [điện thoại](../../screenshots/odoo-w2-03/11_mobile.png) |
| Lọc khách còn nợ | [ảnh](../../screenshots/odoo-w2-03/04_loc_no.png) (cột cuối sau đó đổi tên từ "Tổng thu" thành "Tổng đơn") |
| Đảo phiếu | [nhập lý do](../../screenshots/odoo-w2-03/05_dao.png), [sau khi đảo](../../screenshots/odoo-w2-03/06_sau_dao.png) |
| Phiếu in, trả hàng, chốt ca | [phiếu in](../../screenshots/odoo-w2-03/07_phieu_in.png), [trả hàng](../../screenshots/odoo-w2-03/08_tra_hang.png), [chốt ca](../../screenshots/odoo-w2-03/09_chot_ca.png) |

**Trên bản sao dữ liệu máy chủ:** một đơn 16.500 ₫ thu 1.000 rồi 15.500, đảo khoản sau, trả một món 5.500 thì còn nợ 10.000. Chốt ca đòi đúng 1.000 đã thu. Kho, giá vốn và doanh thu không đổi khi thu và đảo. Hạ rồi nâng lại migration chạy được.

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`. API và web quản trị là bản `20261226-odoo-w2-03`, Alembic `20270105_0069`. Trang cửa hàng không đổi nên giữ bản `20261225-odoo-w2-02` và không khởi động lại.
- **Sao lưu:** `D:\RetailBackups\pre_20261226-odoo-w2-03\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho, doanh thu 2.430.692.960 ₫.
- **Trên máy chủ thật, chỉ đọc:** trang công khai trả 200; trang quản trị chưa đăng nhập bị chuyển về đăng nhập; hai API mới trả 401 khi chưa đăng nhập. Máy chủ chưa có đơn tại quầy hay phiếu chốt sổ nào.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.
- **Chỉ nghiệm thu trên dữ liệu cô lập và bản sao:** thu, đảo, trả hàng và chốt ca. Chưa xem màn sau đăng nhập trên máy chủ thật.

### Quay lui

Bản cũ không khởi động được với cơ sở dữ liệu mới, nên phải hạ migration trước. Lệnh hạ giữ lại bảng phiếu thu nếu đã có phiếu.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20270104_0068
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261225-odoo-w2-02\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261225-odoo-w2-02\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`. Bản cũ sẽ hiện các đơn đã thu nợ là "Chưa thu tiền", nhưng phiếu thu vẫn còn và hiện lại khi nâng lên. Không khôi phục bản sao lưu đè lên giao dịch mới.

## 8. Còn lại

- Chưa có hạn trả và hạn mức nợ cho đơn bán chưa thu.
- Quy tắc chưa được doanh nghiệp xác nhận: mục 45 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 9. Bổ sung: bắt buộc tên khách khi chưa thu tiền

Người dùng chốt ngày 2026-12-24.

**Quy tắc**

- Máy chủ từ chối chốt đơn "Chưa thu tiền" nếu chưa có tên khách (`422 CUSTOMER_NAME_REQUIRED`). Đơn vẫn là nháp, kho và doanh thu không đổi.
- Chữ hệ thống tự điền ("Khách lẻ tại quầy", "Khách mã …") và chuỗi không có chữ cái, như riêng số điện thoại, không được tính là tên.
- Đơn nháp vẫn lưu được khi chưa có tên. Đơn đã thu tiền không cần tên.
- Đơn chốt trước quy tắc này giữ nguyên và vẫn thu nợ được.

**Giao diện:** ô **Tên khách hàng** luôn có trong biểu mẫu tạo đơn và hiện trong chi tiết đơn nháp khi chọn "Chưa thu tiền". Thiếu tên thì báo ngay dưới ô và đưa con trỏ về ô đó: [biểu mẫu](../../screenshots/odoo-w2-03/12_thieu_ten_bieu_mau.png), [chi tiết đơn](../../screenshots/odoo-w2-03/13_thieu_ten_chi_tiet.png).

**API:** `POST …/{sale_id}/confirm` nhận thêm `customer_display_label` (tùy chọn). Không có migration.

**Kiểm thử**

- API: 926 test, 909 đạt, 17 trượt. 15 là lỗi cũ. `test_postgres_integration_suite_fails_loudly_when_test_url_missing` và `test_last_admin_invariant_concurrency_and_lock_revokes_all_sessions` trượt khi chạy cùng lúc, chạy riêng thì đạt.
- Một nhóm test bị ngắt vì Python sập trong bài mô phỏng `test_simulation_66…`. Cả nhóm đã chạy lại đầy đủ và bài đó đạt; số liệu trên lấy từ lần chạy lại.
- Có 10 trường hợp mới. Hai bài cũ bán chưa thu tiền được thêm tên khách vào dữ liệu thử; phần kiểm tra giữ nguyên.
- Web: kiểm tra kiểu, lint thư mục đơn bán và dựng bản đạt; 180/181 test đạt, còn lỗi cũ `validateProductFormValues`.
- Trình duyệt trên dữ liệu cô lập, máy tính và điện thoại: chặn khi thiếu tên, lưu nháp, chốt được khi có tên, đơn đã thu không đòi tên. Không có lỗi trang.
- Trên bản sao dữ liệu máy chủ: kết quả giống như trên; bị chặn thì kho, sổ và doanh thu không đổi.

**Triển khai:** API và web quản trị là bản `20261227-odoo-w2-03b`, Alembic vẫn `20270105_0069`; trang cửa hàng giữ nguyên. Sao lưu ở `D:\RetailBackups\pre_20261227-odoo-w2-03b\retail_decision_ai.dump`, đã khôi phục thử. Số liệu trước và sau khớp mục 7. Không có lỗi 5xx, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy. Chưa xem màn sau đăng nhập trên máy chủ thật.

**Quay lui phần này:** không cần hạ cơ sở dữ liệu. Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261226-odoo-w2-03\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261226-odoo-w2-03\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```
