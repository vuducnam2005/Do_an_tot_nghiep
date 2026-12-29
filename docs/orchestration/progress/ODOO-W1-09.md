# ODOO-W1-09: tổng tồn luôn bằng tồn từng cửa hàng khi hai giao dịch chạy cùng lúc

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-03 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-09 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** đã triển khai, API `20261223-odoo-w1-09`, sau đó `20261223-odoo-w1-09b` (mục 7), web giữ `20261223-odoo-w1-08`, cơ sở dữ liệu giữ `20270103_0067`. Chưa commit, chưa `git push`.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo giao dịch nào trên máy chủ thật.

## 1. Lỗi đã sửa

Tồn từng cửa hàng (`stock_balances`) luôn đúng. Hai bảng tổng hợp (`inventory_items`, `inventory_location_stocks`) thì có thể sai khi hai cửa hàng cùng ghi kho một sản phẩm: giao dịch xong sau đọc số cũ của cửa hàng kia rồi ghi đè. Cảnh báo, phân tích, báo cáo và tệp Excel danh mục đọc hai bảng này.

Trên bản sao dữ liệu máy chủ, bản cũ làm lệch **58/60** cặp điều chỉnh chạy cùng lúc.

## 2. Cách sửa

- Trước khi tính lại tổng, giao dịch phải giữ khóa của sản phẩm (`lock_stock_totals_in_tx`), rồi mới đọc tồn mới nhất. Giao dịch sau chờ giao dịch trước lưu xong.
- Khóa chia thành 256 nhóm theo mã sản phẩm. Máy chủ có 4.833 sản phẩm, PostgreSQL chỉ có khoảng 6.400 chỗ khóa, nên không khóa riêng từng mã.
- Mọi giao dịch kho lấy khóa theo một thứ tự: tồn từng cửa hàng → tổng tồn → mốc doanh thu → nhật ký kiểm toán.

Ba chỗ lấy khóa ngược thứ tự đã được sửa kèm:

| Chỗ | Hậu quả trước đây |
| --- | --- |
| Chốt kiểm kê có lựa chọn | Có thể khóa chéo với đơn bán ghi lùi ngày; một bên bị từ chối 409 |
| Gọi hàng đang chuyển về | Như trên |
| Ghi tệp chốt tồn | Khóa chéo với đơn bán cùng sản phẩm. Khóa cả bảng thay vì các sản phẩm trong tệp |

Ghi tệp chốt tồn còn tính tổng thiếu phần hàng ở nơi "chưa xác định" khi tệp không làm đổi tồn. Đã sửa; máy chủ hiện không có hàng ở nơi này.

**Đã gỡ `refresh_book_if_changed`** như W1-08 đã hẹn. Gửi cờ này bị từ chối 422. Giao diện không dùng cờ này từ W1-08.

## 3. File

Không có migration, không đổi giao diện.

- API: `inventory/service.py`, `inventory/schemas.py`, `products/service.py`
- Test: `tests/inventory/test_stock_totals_concurrency.py` (mới, 14 ca), `tests/inventory/test_stocktake_conflict.py`, `tests/inventory/test_stock_28_ledger_transfers_and_cutover.py`

Hai test của cờ cũ được thay bằng một test khẳng định cờ cũ bị từ chối và tồn không đổi.

## 4. Kiểm thử

| Bộ | Kết quả |
| --- | --- |
| Test chạy song song, mã cũ | 9/12 trượt (2 ca viết thêm sau khi sửa). Trong đó 1 ca trượt vì dữ liệu mồi của chính bài test, đã sửa bài test |
| Test chạy song song, mã mới | 14/14 đạt trên PostgreSQL thật |
| Toàn bộ API | 749/765 đạt sau khi chạy lại 1 ca, 16 trượt |
| Web, cửa hàng trực tuyến | Không chạy vì không đổi mã |

Các ca song song: bán quầy, đơn online, nhập mua, điều chỉnh, màn điều chỉnh cũ, chuyển kho hai chiều (một và nhiều sản phẩm), kiểm kê, gọi hàng về, tệp chốt tồn.

16 ca trượt không do W1-09: 15 ca có từ trước (mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md)) và 1 ca chập chờn có sẵn (`test_last_admin_invariant…`). `test_ops_39…` trượt lúc máy quá tải, chạy riêng thì đạt.

**Trên bản sao dữ liệu máy chủ, hai kết nối cùng lúc:**

| Phép thử | Bản cũ | Bản mới |
| --- | --- | --- |
| 60 cặp điều chỉnh ở hai cửa hàng | 58 sản phẩm lệch | 0 lệch |
| 30 cặp bán quầy và điều chỉnh | Vẫn còn lệch | 0 lệch |
| 16 cặp chuyển kho hai chiều | Vẫn còn lệch | 0 lệch, không khóa chéo |
| Thời gian mỗi cặp điều chỉnh | 71,6 ms | 72,5 ms |

## 5. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`, chỉ thay API.
- **Sao lưu:** `D:\RetailBackups\pre_20261223-odoo-w1-09\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Đối soát trên máy chủ:** trước và sau triển khai đều 0 sản phẩm lệch tổng, 0 dòng cửa hàng lệch. Không cần sửa dữ liệu cũ.
- **Trên máy chủ thật, chỉ đọc:** các màn kho và sản phẩm trả 200; chưa đăng nhập bị 401; nhân viên quầy chốt kiểm kê bị 403; cờ cũ bị 422. `/dashboard` về `/login`; cửa hàng trả 200.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.

### Quay lui

Không có migration. Lệnh dưới đây quay về trước W1-09. Chỉ muốn bỏ phần tệp lớn thì thay `20261223-odoo-w1-08` bằng `20261223-odoo-w1-09`. Không khôi phục từ bản sao lưu:

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261223-odoo-w1-08\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261223-odoo-w1-08\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 6. Còn lại

- Trong lúc ghi một tệp chốt tồn lớn, đơn bán các sản phẩm liên quan phải chờ. Chờ quá 8 giây thì bị từ chối và phải bấm lại. Nên ghi tệp cả danh mục ngoài giờ bán.
- Hai hóa đơn **đầu tiên** của một doanh nghiệp mới, xác nhận cùng lúc, có thể khiến một bên bị 503. Máy chủ đã có đơn nên không gặp.
- Tác vụ hủy giữ hàng quá hạn ghi nhật ký rồi mới khóa tồn của đơn kế tiếp, nên về lý thuyết vẫn khóa chéo được với đơn bán ghi lùi ngày. Chưa tái hiện.
- Về lâu dài nên cho cảnh báo và báo cáo đọc thẳng `stock_balances` rồi bỏ hai bảng tổng hợp.

## 7. Bổ sung `20261223-odoo-w1-09b`: tệp chốt tồn lớn

**Lỗi (có từ trước W1-09):** tệp trên khoảng 3.600 dòng bị 503, dù hệ thống nhận tới 10.000 dòng. Một câu lệnh mang 18 giá trị mỗi dòng nên vượt 65.535 tham số của PostgreSQL. Tệp bị từ chối trọn vẹn, không ghi dở.

**Sửa:** `_ensure_and_lock_balances` trong `inventory/service.py` ghi theo lô và gom điều kiện khóa theo cửa hàng. Các dòng bị khóa và thứ tự khóa giữ nguyên.

| Bản sao dữ liệu máy chủ, 1,25 CPU | Kết quả |
| --- | --- |
| Mã cũ, 4.833 dòng | 503 |
| Chỉ chia nhỏ câu lệnh, 4.833 dòng | Ghi được, 26,5 giây |
| Bản phát hành, 9.666 dòng (cả danh mục, hai cửa hàng) | Ghi được, 12,6 giây; 0 tổng lệch |

Lớp web cho phép tối đa 60 giây. Chưa thử tải tệp lớn qua trình duyệt.

**Kiểm thử:** test mới ghi tệp 10.000 dòng: mã cũ trượt (503), mã mới đạt. Toàn bộ API 751/766 đạt sau khi chạy lại 3 ca; 15 ca trượt đều có từ trước. Trong 3 ca chạy lại:

- 2 ca trượt do máy quá tải (`test_ops_39…`, `test_postgres_integration_suite…`).
- 1 ca (`test_recorded_cost_survives…`) hết giờ chờ khóa, vì các bài test dùng chung một cơ sở dữ liệu và bài test tệp lớn giữ khóa lâu. Đã cô lập khóa trong bài test, chạy lại 309 test bán hàng, kho, mua hàng, tài chính cùng lúc: 308 đạt, 1 ca cũ trượt.

**Triển khai:** chỉ thay API, khỏe sau 24 giây. Số đơn, tiền, tồn và sổ kho không đổi; 0 sản phẩm lệch tổng; không có lỗi 5xx; dịch vụ khác và 9router không bị động tới. Sao lưu ở `D:\RetailBackups\pre_20261223-odoo-w1-09b\`. Không ghi tệp nào trên máy chủ thật.
