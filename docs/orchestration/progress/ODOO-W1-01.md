# ODOO-W1-01: khép kín tiền, hủy đơn, hoàn trả và tồn kho của đơn online

- **Ngày:** 2026-12-22 (Asia/Saigon)
- **Phạm vi:** mục 4 của [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md) (ON-01, ON-02, ON-05, ON-08; tạm đóng ON-03, ON-04).
- **Nguồn quy tắc:** đối chiếu Odoo Community 20.0 trong [ODOO_REFERENCE_MAP.md](../../audits/ODOO_REFERENCE_MAP.md). Chỉ áp dụng quy tắc nghiệp vụ; không cài Odoo, không chép mã và không dùng giao diện Odoo.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không gọi cổng thanh toán thật và không hoàn tiền thật.

## 1. Lỗi đã sửa

### Ghi nhận tiền chuyển khoản

| Trước | Sau |
| --- | --- |
| Nhân viên xác nhận cùng mã giao dịch hai lần thì cộng tiền hai lần | Lần sau trả lại kết quả cũ, `idempotent_replay = true`, không cộng |
| Xác nhận tay không lưu biên nhận nên webhook gửi lại cùng mã vẫn cộng | Mỗi khoản nhận là một dòng `commerce_bank_transfer_events` không sửa được; nhân viên, sao kê và webhook dùng chung `_apply_bank_receipt_in_tx` |
| So từng giao dịch với số cần thu, nên chuyển hai lần đủ tiền vẫn báo thiếu | So **tổng** đã nhận với số cần thu |
| Giao dịch đến muộn lần thứ hai làm đơn đã hủy mở lại và thành đã thanh toán | Luôn chuyển đối soát, không mở lại đơn, không trừ kho |
| Giao dịch sai tài khoản nhận hoặc sai loại tiền làm API báo 503, vì tên loại lỗi dài hơn cột | Ghi nhận là giao dịch bị loại và đưa vào đối soát |
| Có thể bấm Từ chối khi đơn đã nhận tiền | Bị chặn, 409 |

Cùng một mã nhưng khác số tiền hoặc khác đơn thì bị từ chối 409. Riêng webhook còn tạo một mục đối soát, không tạo lặp.

### Hủy đơn và nhập lại kho

- Mỗi đơn chỉ có một yêu cầu hủy đang mở, bảo đảm bằng chỉ mục duy nhất trong cơ sở dữ liệu. Khách bấm lại thì nhận trạng thái hiện tại.
- Đơn chưa nhận tiền được hủy ngay và không có yêu cầu hoàn. Đơn đã rời cửa hàng thì không hủy được (409).
- Đơn đang có yêu cầu hủy không thể chuẩn bị, đóng gói, bàn giao hay nhận tại quầy (409 `CANCEL_REQUEST_PENDING`).
- Duyệt hủy khóa đơn trước, nhập lại đúng phần chưa nhập qua sổ kho, chuyển đơn sang `CANCELLED` và thu hồi mã nhận hàng. Duyệt lần hai trả kết quả cũ.
- Tổng số nhập lại không vượt số đã bán.

### Trả hàng và hoàn tiền

- Số tiền được duyệt lấy từ `refundable_amount_vnd` của từng dòng đạt; trước đây luôn là 0.
- Hoàn không vượt số được duyệt trừ số đã hoàn hoặc đang chi. Hết khoản thì 409, vượt thì 422.
- Gửi lại cùng mã thao tác thì trả phiếu cũ; dùng lại mã đó cho số tiền hoặc đơn khác thì 409.
- Hàng hỏng được tính là đã trả nên không trả trùng, và không vào tồn bán được.
- Mỗi sản phẩm phải có kết quả kiểm hàng trước khi duyệt.
- Màn quản trị: nút Phê duyệt hoàn tiền hiện sau khi kiểm hàng, có số được duyệt, đã hoàn và còn lại; nút bị khóa khi hoàn đủ.

## 2. Luồng tạm đóng

Đặt trước (`PREORDER_PICKUP`) và nhận qua điều chuyển (`TRANSFER_PICKUP`) **không nhận đơn mới**. API trả 409 `FULFILLMENT_MODE_CLOSED`; cửa hàng trực tuyến không còn hiển thị hai lựa chọn.

Đơn đã có không bị thay đổi và vẫn xử lý được. **W2-01** sẽ mở lại, tại `OPEN_FULFILLMENT_MODES` trong `services/api/app/modules/commerce/state_machine.py`.

## 3. Migration

`20261229_0062_single_open_cancel_request.py`, nối sau `20261228_0061`:

- Kiểm tra đơn có nhiều yêu cầu hủy đang mở. Nếu có, dừng và nêu mã đơn, không sửa hay xóa dòng nào.
- Tạo chỉ mục duy nhất một phần `uq_com_ret_open_cancel_order`.
- Cho phép kết quả `REJECTED` ở từng dòng trả.

## 4. File đã tạo hoặc sửa

- **Backend** (`services/api/app/modules/`): `commerce/bank_transfer_service.py`, `fulfillment_service.py`, `payment_service.py`, `public_router.py`, `admin_router.py`, `cart_checkout_service.py`, `catalog_service.py`, `state_machine.py`, `models.py`, `schemas.py`; `ops/telemetry.py` (phiên bản cơ sở dữ liệu mong đợi).
- **Quản trị** (`apps/web/src/components/website-admin/`): `payments-returns-panel.tsx`, `labels.ts`.
- **Cửa hàng** (`apps/storefront/src/`): trang thanh toán, giỏ hàng, chi tiết sản phẩm, chi tiết đơn, `lib/api.ts`.
- **Mới:** migration ở mục 3, `scripts/list_commerce_reconciliation.py`, `services/api/tests/commerce/test_order_money_stock_closure.py`, tài liệu này.

Ba test cũ được sửa vì yêu cầu mới đổi hợp đồng, không phải để hạ chuẩn:

| Test | Thay đổi |
| --- | --- |
| `test_bank_transfer_manual_qr.py`, `test_enterprise_concurrency_and_reconciliation.py` | Gửi lại **cùng** mã giao dịch: từ 409 thành 200 trả kết quả cũ, kèm kiểm tra tiền không đổi và chỉ một biên nhận |
| `test_fulfillment_and_retail_sync.py` | Mở tạm điều chuyển trong test để tạo một đơn "đã tồn tại" |

`test_ui_audit_phase_c_backend_fixes.py` chỉ cập nhật mã phiên bản cơ sở dữ liệu.

## 5. Kết quả kiểm thử

Chạy trên PostgreSQL 18 cô lập, mỗi test một schema riêng.

| Kiểm tra | Kết quả |
| --- | --- |
| Test mới trên mã cũ (trước khi sửa) | 22 trượt, 1 đạt |
| Toàn bộ `tests/commerce` sau khi sửa | 60/60 đạt |
| Ba file tiền và hủy đơn, chạy lại trên đúng mã phát hành | 38/38 đạt |
| `sales`, `inventory`, `purchasing`, `ops` | 50 đạt, 1 trượt |
| `finance`, `products`, `customers`, tổ chức và test ở thư mục gốc | 159 đạt, 5 trượt |
| `apps/web`: lint, typecheck, build | Đạt (0 lỗi, 7 cảnh báo ảnh có sẵn) |
| `apps/web`: test unit | 155 đạt, 1 trượt |
| `apps/storefront`: lint, typecheck, build, test unit | Đạt, 27/27 |
| Trình duyệt, dữ liệu cô lập | 15/15 bước đạt, không có lỗi JavaScript hoặc 5xx |

Ca song song dùng nhiều phiên riêng: hai nhân viên, nhân viên cùng webhook, và bốn lần hủy cùng lúc.

**Bảy test trượt không thuộc gói này.** Sáu test backend đã trượt giống hệt ở lần đo trước khi sửa:

- `test_stock_28_alembic_0026_roundtrip…`
- `test_products_rbac_crud_decimal_and_not_found`, `test_controlled_product_repair_and_inventory_snapshot_import_e2e`, `test_catalog_csv_export_and_roundtrip_reimport`
- `test_product_profitability_v5`, `test_executive_dashboard_excel` (phạm vi chi nhánh)

Test unit web còn lại, `validateProductFormValues`, chờ chữ "Mã sản phẩm" trong khi mã nguồn hiện ghi "Mã tham chiếu". Hai file đó không bị sửa trong gói này.

## 6. Dữ liệu cũ cần người có quyền xử lý

Script chỉ đọc, dùng khi cần: `python scripts/run-with-env.py python scripts/list_commerce_reconciliation.py`. Script liệt kê tiền không có biên nhận, yêu cầu hủy trùng, đơn đã duyệt hủy nhưng chưa đóng, yêu cầu trả đã duyệt mà số tiền bằng 0 và số nhập lại vượt số bán.

Kết quả trên máy chủ ở mục 7.

## 7. Triển khai

**Đã triển khai ngày 2026-12-22** lên `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`, bản phát hành `20261222-odoo-w1-01`, cơ sở dữ liệu ở `20261229_0062`.

- **Đối chiếu trước khi đưa lên:** mã của bản đang chạy (`20261221-free-shipping-3km`) giống hệt cây làm việc, trừ các file của gói này. Không có phần dở dang nào khác đi kèm.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-01\retail_decision_ai.dump` trên máy chủ (7,68 MB, 3.171 mục). Đã đọc lại toàn bộ file và khớp mã băm; chưa khôi phục thử bản này vào một cơ sở dữ liệu khác.
- **Dữ liệu trước và sau:** 4.500 đơn, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, không đổi.
- **Danh sách đối soát trên máy chủ:** cả năm mục đều bằng 0. Không có đơn đặt trước hay điều chuyển nào đang mở. 4.500 đơn lịch sử tổng hợp được bỏ qua vì được nạp sẵn là đã thanh toán.
- **Sau phát hành:** ba dịch vụ khỏe; `/login` 200; `/dashboard` chưa đăng nhập chuyển về `/login`; API quản trị chưa đăng nhập trả 401; tám lượt mở trang bằng trình duyệt (máy tính và điện thoại) không có lỗi, không tràn ngang.
- **Dịch vụ khác:** cơ sở dữ liệu, các tunnel, 9router và các ứng dụng khác trên máy chủ không bị khởi động lại.
- **Chưa kiểm tra trên máy chủ:** các luồng sau đăng nhập (hủy đơn, duyệt trả, hoàn tiền). Chúng đã được kiểm tra trên dữ liệu cô lập; trên máy chủ cần tài khoản thật và sẽ tạo đơn thật.

### Quay lui

Phải hạ migration **trước** khi chạy lại bản cũ, vì bản cũ tự nâng cơ sở dữ liệu khi khởi động và không biết phiên bản `0062`. Nếu đã có dòng trả ghi `REJECTED` thì bước hạ sẽ dừng; khi đó cần người có quyền xử lý các dòng này trước.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20261228_0061
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261221-free-shipping-3km\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261221-free-shipping-3km\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web storefront
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

## 8. Rủi ro và phần chưa làm

- Giao dịch có nội dung chuyển khoản không nhận ra mã đơn vẫn nằm ở danh sách đối soát. Nhân viên chưa gán được cho đơn (W2-02).
- Hoàn tiền không gắn với yêu cầu trả chỉ bị giới hạn bởi số tiền thực nhận.
- Màn quản trị ghi một kết quả kiểm hàng cho cả yêu cầu; API đã hỗ trợ từng dòng.
- Cửa hàng trực tuyến chưa có màn để khách tự tạo yêu cầu trả hàng.
- Hủy đơn điều chuyển cũ chưa tự đóng phiếu điều chuyển nháp đi kèm (W2-01).
- Hoàn qua VNPAY bị ngắt giữa chừng (W1-06), giá vốn đơn online (W1-03) và lô cách ly hàng hỏng (sau W1-05) chưa làm.
