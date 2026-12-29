# ODOO-W1-03: giá vốn đúng cho mọi lần nhập, xuất kho

- **Ngày:** 2026-12-22 (Asia/Saigon)
- **Phạm vi:** DATA-01 và INV-06 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), cùng các luồng trả hàng liên quan. Mục W1-03 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Nguồn quy tắc:** Odoo Community 20.0, commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Chỉ đọc mã; không cài Odoo, không chép mã, không dùng giao diện Odoo.
- **Phương pháp giá vốn:** vẫn là bình quân gia quyền như trước, không chuyển sang FIFO.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`.

## 1. Lỗi đã sửa

Cả hai lỗi đều được tái hiện bằng test trên mã cũ trước khi sửa (5 test: 4 trượt, 1 đạt).

| Trước | Sau |
| --- | --- |
| **DATA-01.** Nhận 5 gói giá 10.000 ₫, bán online cả 5, nhận tiếp 5 gói giá 20.000 ₫. Bán tại quầy lúc này ra giá vốn **15.000 ₫/gói** | **20.000 ₫/gói** |
| Bán online không để lại giá vốn nào trên đơn | Mỗi dòng đơn lưu giá vốn lúc xuất kho, như đơn tại quầy |
| **INV-06.** Hai phiếu nhận khác giá, trả nhà cung cấp phiếu rẻ rồi bán hết: kho còn 0 gói nhưng vẫn còn **50.000 ₫** | Kho 0 gói, 0 ₫. Chênh lệch 50.000 ₫ ghi trên phiếu trả và sổ kho |
| Hàng chưa có giá vốn có thể làm lãi gộp trông cao | Dòng bán ghi "Chưa đủ dữ liệu giá vốn", không tính là 0 ₫ |
| Vai trò `viewer` và `branch_staff` nhận được giá vốn trong API tài chính, mua hàng, bổ sung hàng và đơn quầy | API không trả giá vốn khi thiếu quyền `finance:view_cost` |
| Hai đơn của cùng một khách được xác nhận thanh toán cùng lúc: một đơn báo lỗi 503 | Cả hai đều thành công; giỏ hàng được khóa khi xóa dòng đã mua |

Lỗi cuối có từ trước, được tìm thấy khi viết test chạy đồng thời cho gói này.

## 2. Quy tắc giá vốn

Các phép tính nằm trong `services/api/app/modules/inventory/valuation.py`. Chỉ hàm ghi sổ kho `_append_ledger_and_apply_balance` được đổi quỹ giá vốn, cùng lúc với số lượng.

| Nghiệp vụ | Giá vốn |
| --- | --- |
| Nhận hàng | Cộng đúng giá trị phiếu nhận |
| Bán tại quầy, bán online | Theo giá bình quân tại lúc xuất. Bán hết phần có giá thì lấy hết số tiền còn lại |
| Hàng chưa có giá vốn | Xuất trước hàng có giá. Đơn ghi "chưa đủ dữ liệu", không đoán giá |
| Bán theo thùng, lốc | Tính theo đơn vị gốc, dùng hệ số đã lưu trên đơn |
| Khách trả, hàng tốt | Nhập lại đúng giá vốn đã xuất. Trả nhiều lần thì cộng lại bằng đúng tổng ban đầu |
| Khách trả, hàng hỏng | Không vào tồn bán được; giá vốn giữ là phần lỗ |
| Hủy đơn trước khi giao | Hoàn lại đúng giá vốn đã xuất |
| Trả nhà cung cấp | Rời kho theo giá bình quân; nhà cung cấp hoàn theo giá phiếu nhận; phần chênh được ghi riêng |
| Chuyển kho, kiểm kê | Theo tỷ lệ số lượng, không mất đồng lẻ |

**Làm tròn:** giá vốn hàng bán làm tròn tới đồng, đơn giá giữ 4 số lẻ, quỹ giữ 2 số lẻ. Phần lẻ nằm lại trong quỹ và ra hết ở lần xuất cuối.

**Ràng buộc trong cơ sở dữ liệu:** số lượng có giá không vượt tồn; hết hàng có giá thì tiền phải bằng 0; mỗi dòng đơn có tối đa một bản ghi giá vốn; giá trị sau = trước + thay đổi.

### Đối chiếu với Odoo

| Quy tắc Odoo | Cách áp dụng |
| --- | --- |
| [`_action_done`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L247-L256): mọi lần xuất nhập hoàn tất đều được định giá, không phân biệt kênh | Áp dụng cho quầy và online |
| [`_set_value`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L429): hàng xuất, kể cả trả nhà cung cấp, tính theo giá chuẩn hiện tại | Áp dụng cho INV-06 |
| [`_run_avco`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/product.py#L378): bình quân gia quyền | Cùng phương pháp, giữ mã hiện có |
| [`_get_value_from_returns`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock_account/models/stock_move.py#L704): hàng trả tính theo giá trị lần xuất gốc | Áp dụng cho hàng khách trả |

Khác Odoo ở hai điểm: hàng chưa có chứng từ giá được theo dõi riêng thay vì dùng giá chuẩn, và chênh lệch trả nhà cung cấp chỉ ghi nhận, chưa hạch toán.

## 3. Thay đổi API và giao diện

Đường dẫn `/api/v1` giữ nguyên.

- **Đơn online (quản trị):** mỗi dòng có thêm `recorded_cost`, chỉ khi tài khoản được xem giá vốn. Cửa hàng trực tuyến không nhận trường này.
- **Phiếu trả nhà cung cấp:** thêm giá trị hàng rời kho và chênh lệch giá.
- **Trường giá vốn có thể rỗng:** tài khoản thiếu `finance:view_cost` nhận `null` trong API tài chính, mua hàng, bổ sung hàng và đơn quầy. Doanh thu và số lượng vẫn hiện.
- **Màn đơn online:** hiện "Giá vốn đã ghi nhận" hoặc "Chưa đủ dữ liệu giá vốn" dưới từng sản phẩm.
- **Màn tài chính và mua hàng:** báo rõ khi giá vốn bị ẩn do quyền, thay vì hiện 0 ₫.

## 4. Migration

`20261231_0064_cost_every_stock_issue.py`, nối sau `20261230_0063`. Chỉ thêm cột và ràng buộc:

- `stock_ledger_entries`: giá trị trước, thay đổi, sau, chênh lệch và số lượng có giá.
- `sale_line_cost_snapshots`: nối được với dòng đơn online và dòng sổ kho.
- `purchase_vendor_return_lines`: giá trị rời kho và chênh lệch.

Dòng cũ để trống. Không điền lại bằng giá hiện tại. Nếu có số dư sai, migration dừng và liệt kê chúng thay vì tự sửa.

Hạ migration chỉ gỡ hai ràng buộc trên bảng tồn; mọi cột và dữ liệu giá vốn đã ghi được giữ lại.

## 5. Đối soát dữ liệu cũ

`scripts/list_stock_cost_reconciliation.py` chỉ đọc, tìm 10 loại sai lệch và không sửa gì. Mã thoát là 1 khi có sai lệch.

**Kết quả trên máy chủ (22/12/2026, sau khi triển khai): 0 sai lệch ở cả 10 loại.** Máy chủ chưa có phiếu nhận hàng nào nên chưa phát sinh giá vốn; 4.500 đơn online cũ đều có từ trước và không trừ kho qua sổ này. Vì vậy hai lỗi trên **chưa từng làm sai số liệu của máy chủ**.

## 6. File đã tạo hoặc sửa

- **Backend** (`services/api/app/modules/`)
  - Mới: `inventory/valuation.py`, `finance/cost_snapshots.py`.
  - Sửa: `inventory/`, `finance/`, `purchasing/`, `replenishment/` (`models`, `schemas`, `service` tùy phân hệ), `sales/operational_service.py`, `commerce/` (`reservation_service`, `fulfillment_service`, `cart_checkout_service`, `admin_router`), `products/profitability.py`, `ops/telemetry.py`.
- **Quản trị** (`apps/web/src/`): `components/finance/` (mới: `cost-hidden-notice.tsx`), `components/purchasing/`, `components/replenishment/`, `components/website-admin/orders-panel.tsx`, hai trang tài chính và mua hàng, `lib/formatters/retail.ts`, `types/`.
- **Script:** `scripts/list_stock_cost_reconciliation.py`.
- **Test:** `services/api/tests/commerce/test_issue_costing.py` (mới), thêm một test unit web.
- **Cửa hàng trực tuyến:** không đổi mã.

Bốn test cũ được sửa:

| Test | Lý do |
| --- | --- |
| `test_finance_31_returns_costing_and_gross_profit.py` | 9 chỗ đọc giá vốn bằng tài khoản `viewer`. Nay `viewer` không được xem nên chuyển sang `analyst`, **số tiền chờ giữ nguyên**, và thêm kiểm tra `viewer` không nhận giá vốn |
| `test_replenish_34_plans_allocation_and_drafts.py` | Sửa dữ liệu dựng sẵn cho đúng ràng buộc mới (mục 7), không đổi điều kiện kiểm tra |
| `finance-helpers.test.mjs` | Đổi chữ "Chưa xác định giá vốn" thành "Chưa đủ dữ liệu giá vốn" theo yêu cầu |
| `test_ui_audit_phase_c_backend_fixes.py` | Chỉ cập nhật mã phiên bản cơ sở dữ liệu |

## 7. Kết quả kiểm thử

Backend chạy trên PostgreSQL 18 cô lập, sau lần sửa mã backend cuối cùng.

| Kiểm tra | Kết quả |
| --- | --- |
| Test tái hiện trên mã cũ | 4 trượt, 1 đạt |
| `test_issue_costing.py` (mới) | 28/28 đạt |
| **Toàn bộ backend** | 622 test: 607 đạt, 15 trượt (đều có từ trước) |
| `apps/web`: lint, typecheck, build | Đạt (0 lỗi, 7 cảnh báo có sẵn) |
| `apps/web`: test unit | 163 test: 162 đạt, 1 trượt (có từ trước) |
| Trình duyệt, dữ liệu cô lập: quản trị, nhân viên chi nhánh, người xem | Đạt trên máy tính và điện thoại; không lỗi JavaScript, không tràn ngang |
| Migration trên bản sao dữ liệu máy chủ: lên, xuống, lên | Đạt; 29.226 dòng tồn và 32.578 dòng sổ kho không đổi (so bằng mã băm) |
| `apps/storefront` | Không chạy lại vì không đổi mã |

28 test mới bao gồm: bán online và tại quầy ra cùng giá vốn; nhiều lần nhận khác giá; thùng 24 gói; thiếu một phần giá; trả hàng nhiều lần sau khi giá đổi; hàng hỏng; hủy trước khi giao; làm tròn; chuyển kho từng phần; hai người thao tác cùng lúc; lỗi giữa chừng phải hoàn lại hết; quyền theo vai trò, chi nhánh và doanh nghiệp; đối soát; migration.

**Ba ca trượt trong lần chạy song song nhưng nay đạt:**

| Test | Nguyên nhân |
| --- | --- |
| `test_replenishment_end_to_end…` | Test ghi thẳng một dòng kho còn 1 đơn vị nhưng có 25 đơn vị "đã có giá". Ràng buộc mới chặn. Đã sửa dữ liệu dựng sẵn, giữ nguyên điều kiện kiểm tra |
| `test_postgres_integration_suite_fails_loudly…` | Hết giờ do máy quá tải; đạt khi chạy riêng, như ở W1-02 |
| `test_manual_transfer_lifecycle…` | Trượt ngẫu nhiên do lỗi che mã đơn trong nhật ký (mục 9). Đạt khi chạy lại |

### 16 lỗi có từ trước, chưa sửa

Không ca nào cho phép vượt quyền hoặc làm sai tiền, kho.

| Nhóm | Test | Nguyên nhân |
| --- | --- | --- |
| Test cũ hơn quy định quyền hiện tại (7) | `test_products_rbac_crud…`, `test_controlled_product_repair…`, `test_catalog_csv_export…`, `test_empty_inventory_never_infers…`, `test_inventory_cases_source_mismatch…`, `test_inventory_report_multi_namespace…`, `test_rbac_user_provisioning…` | Hệ thống nay từ chối tài khoản chi nhánh sửa danh mục toàn chuỗi, và tài khoản chưa được gán chi nhánh. Test vẫn chờ 200 |
| Test hạ về phiên bản cơ sở dữ liệu cũ rồi chạy mã mới (3) | `test_alembic_0033…`, `test_stock_28_alembic_0026…`, `test_identity_68_end_to_end…` | Thiếu các cột được thêm sau này |
| Dữ liệu dựng sẵn chưa đủ (2) | `test_product_profitability…`, `test_executive_overview_pg…` | Chỉ một phần sản phẩm có trong sổ kho; chi nhánh chưa nối với kênh bán |
| Lỗi trong mã test (2) | `test_check_ps1_gate…`, `validateProductFormValues…` (web) | Đọc nhầm kết quả rỗng; chờ câu chữ cũ |
| **Lỗi sản phẩm nhẹ (2)** | `test_all_protected_endpoints…`, `test_must_change_password…` | Khi mất kết nối cơ sở dữ liệu, `/api/v1/anomalies/overview` trả 503 trước khi kiểm tra đăng nhập, thay vì 401 hoặc 403. Không trả dữ liệu; trên máy chủ, chưa đăng nhập vẫn nhận 401 |

### Ảnh minh chứng

Dữ liệu cô lập.

- [Đơn online có trả hàng](../evidence/odoo_w1_03/don-online-tra-hang.jpg) và [trên điện thoại](../evidence/odoo_w1_03/don-online-dien-thoai.jpg)
- [Đơn online thiếu giá vốn](../evidence/odoo_w1_03/don-online-thieu-gia-von.jpg)
- Trả nhà cung cấp: [quản trị](../evidence/odoo_w1_03/tra-nha-cung-cap-quan-tri.jpg), [nhân viên chi nhánh](../evidence/odoo_w1_03/tra-nha-cung-cap-nhan-vien.jpg)
- Lợi nhuận: [quản trị](../evidence/odoo_w1_03/loi-nhuan-quan-tri.jpg), [người xem](../evidence/odoo_w1_03/loi-nhuan-nguoi-xem.jpg)
- [Đơn quầy, nhân viên chi nhánh](../evidence/odoo_w1_03/don-quay-nhan-vien.jpg)

## 8. Triển khai

**Đã triển khai ngày 2026-12-22** lên `https://retail.ducnamdev.site`, bản phát hành `20261222-odoo-w1-03`, cơ sở dữ liệu ở `20261231_0064`. API và web dùng bản mới; `https://shop.ducnamdev.site` giữ bản `20261222-odoo-w1-02` vì không đổi mã, nhưng dùng chung API mới.

- **Phạm vi đưa lên:** 41 file, tất cả thuộc gói này, khớp mã băm trên máy chủ.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-03\retail_decision_ai.dump` (7,71 MB). Khớp mã băm và khôi phục thử thành công.
- **Dữ liệu trước và sau:** 4.500 đơn, 20.806 dòng đơn, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho không đổi.
- **Trạng thái:** ba dịch vụ khỏe sau 34 giây; nhật ký 15 phút đầu không có lỗi.
- **Truy cập khi chưa đăng nhập:** `/dashboard`, `/finance`, `/purchasing`, `/replenishment`, `/website-admin` đều về `/login`; 7 API giá vốn, đơn hàng và bất thường trả 401.
- **Quyền xem giá vốn, đọc thử trong API đang chạy:** màn mua hàng trả 4.833 giá cho `admin` và 0 cho `viewer`. Trước bản này `viewer` đọc được các giá đó.
- **Cửa hàng trực tuyến:** mở bình thường trên máy tính và điện thoại; phản hồi API không có trường giá vốn.
- **Dịch vụ khác:** không dịch vụ nào bị khởi động lại, gồm cơ sở dữ liệu, tunnel và 9router.
- **Chưa kiểm tra trên máy chủ:** thao tác sau đăng nhập và việc ghi giá vốn cho một đơn online thật, vì sẽ tạo giao dịch thật. Các luồng này đã kiểm tra trên dữ liệu cô lập.

### Quay lui

Hạ migration **trước**, vì bản cũ không biết phiên bản `0064`. Bước này **giữ lại** toàn bộ giá vốn đã ghi. Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch phát sinh sau đó.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20261230_0063
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-02\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-02\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web storefront
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`. Trong thời gian chạy bản cũ, đơn online lại không ghi giá vốn; chạy script đối soát sau khi đưa bản mới lên lại.

## 9. Giới hạn và việc còn lại

- **Đơn online trước bản này** không có giá vốn gốc nên hiện "Chưa đủ dữ liệu giá vốn".
- **Báo cáo và tầng phân tích:** gói này **không** đưa doanh thu online vào báo cáo, dự báo hoặc Gold. Việc đó thuộc W1-04.
- **Màn mô phỏng:** đã ẩn giá vốn và lợi nhuận với tài khoản thiếu quyền, xem mục 10.
- **`/api/v1/dashboard/summary`** trả lỗi 500 cho tài khoản bị giới hạn theo chi nhánh, vì mã đọc trường `effective_date_range` không tồn tại. Có từ trước; không màn web nào đang gọi API này. Chưa sửa.
- **Báo cáo lợi nhuận** chưa đọc giá vốn đã ghi của đơn online, nên vẫn xếp doanh thu online vào phần "chưa rõ giá vốn". Lãi gộp vì vậy không bị thổi phồng.
- **Nhật ký hệ thống** che nhầm khoảng 7–13% mã đơn vì trông giống số điện thoại. Dòng nhật ký và số tiền vẫn đủ, nhưng khó tra theo mã đơn. Lỗi có từ trước, chưa sửa.
- **Mặt hàng có tồn mở sổ** luôn bị ghi "chưa đủ dữ liệu", kể cả khi số tồn đó đã bán hết. Đây là quy tắc có từ trước, cần chủ doanh nghiệp xác nhận.
- **Chênh lệch khi trả nhà cung cấp** được ghi nhận nhưng chưa có trong báo cáo lợi nhuận.

### Phần đã chuẩn bị cho W1-04

- Giá vốn từng dòng đơn online nằm cùng bảng với đơn quầy, nên báo cáo lợi nhuận đọc được từ một nơi.
- Khi đơn online hoàn tất, bản ghi doanh thu đồng bộ (`sales_order_items`) đã mang giá vốn và lãi gộp thật, nguồn `VERIFIED_LEDGER_WAC`.
- Còn phải làm: báo cáo lợi nhuận đọc giá vốn của đơn online; đơn online tăng phiên bản dữ liệu, xếp hàng công bố và ghi đúng ngày Việt Nam.

## 10. Bổ sung: ẩn giá vốn ở màn mô phỏng (`20261222-odoo-w1-03b`)

Chỉ vai trò `viewer` bị ảnh hưởng: mở được màn mô phỏng nhưng không có `finance:view_cost`.

| Nơi còn lộ | Cách xử lý ở API |
| --- | --- |
| Giá vốn trong danh sách sản phẩm và số liệu nền của mô phỏng | Trả `null` |
| Phương án tính theo lợi nhuận, gồm mọi phương án tối ưu ngân sách | Không trả về; mở trực tiếp hoặc đem so sánh thì nhận 403. Mọi con số trong đó đều suy ngược ra giá vốn |
| Phiên bản cũ tính theo lợi nhuận của một phương án nay tính theo doanh thu | Bỏ khỏi lịch sử phiên bản |
| Số tiền trong câu chữ của đề xuất và của tác vụ chép từ đề xuất | Đặt trong ngoặc "[Số liệu giá vốn: …]", thay bằng "không có quyền xem" |
| Màn bổ sung hàng: đơn giá hợp đồng, tổng tiền đơn mua, ngân sách còn lại, câu "ước tính … VND" | Trả `null` hoặc thay như trên |

Phương án tính theo doanh thu vẫn xem đủ. Màn hình báo số phương án bị ẩn. Vai trò có quyền xem giá vốn không thấy gì thay đổi, trừ cách viết số tiền trong đề xuất.

**Kiểm thử:** test được viết trước, trượt vì lộ giá, rồi đạt sau khi sửa. Toàn bộ backend: 605/622 đạt. 15 test trượt là lỗi có từ trước ở mục 7. Hai test còn lại trượt không ổn định: `test_last_admin_invariant_concurrency…` đạt khi chạy riêng; `test_nam_and_linh_scenarios…` lúc đạt lúc trượt do lỗi che mã đơn trong nhật ký ở mục 9. Web: kiểm tra kiểu và ESLint đạt trên phần đã sửa, build đạt, test đơn vị chỉ trượt một test cũ. Quét các API đọc không cần tham số bằng `viewer` (94 API đọc được) và nhân viên chi nhánh (70 API): không còn số tiền vốn hoặc lợi nhuận.

**Ảnh trên dữ liệu cô lập:** [người xem](../evidence/odoo_w1_03/mo-phong-nguoi-xem.jpg), [quản trị](../evidence/odoo_w1_03/mo-phong-quan-tri.jpg).

**Triển khai ngày 2026-12-22:** 13 file, không có migration. Sao lưu tại `D:\RetailBackups\pre_20261222-odoo-w1-03b`: khớp mã băm và đọc được, chưa khôi phục thử. Đơn, tiền và tồn kho trước và sau không đổi; ba dịch vụ khỏe sau 36 giây; không dịch vụ nào khác bị khởi động lại; nhật ký API không có lỗi trong lần kiểm tra ngay sau khi chuyển. Trên máy chủ chưa có phương án mô phỏng, giá vốn đã xác thực hay tài khoản `viewer` hoạt động, nên việc ẩn giá chỉ mới được chứng minh trên dữ liệu cô lập.

**Quay lui:** dùng lệnh `docker compose` ở mục 8 với thư mục `20261222-odoo-w1-03`, chỉ cho `api web`, không cần hạ migration. Bản cũ sẽ lộ lại giá vốn cho `viewer`.
