# Giao diện ưu tiên quyết định: bản đưa lên từ ngày 2026-12-26 đến 28

Trạng thái: đang chạy tại `https://retail.ducnamdev.site`, API `20270118-voucher-tables`, web quản trị và gian hàng `20270119-sensory-luxury-motion` (bản của phiên khác, đã gồm phần Việt hóa), Alembic `20270118_0076`. Chưa commit, chưa `git push`.

## Bản này gồm gì

- Toàn bộ phần đã làm theo `docs/orchestration/prompts/DECISION-FIRST-TOTAL-PURGE-MASTER.md` (mục 1 đến 11), kèm việc xóa mã thừa và đóng các địa chỉ không màn hình nào gọi.
- Dựng chồng lên bản `20270109-sf-phase3-closed-loop` (gian hàng, voucher, trợ lý mua sắm) do phiên khác đưa lên cùng ngày. Container gian hàng không đổi.
- Migration `20270108_0072` (chính sách nội bộ). Đầu nhánh hiện tại là `20270110_0074` của phần gian hàng.

Khác với bản `20270110-decision-first` (28 tệp):

- Tab Chi nhánh ở màn Báo cáo từng đứng yên khi mở lần đầu, nay tự chọn cơ sở đầu tiên.
- Màn mua hàng, trả hàng, bổ sung hàng, đơn bán, thẻ chia sẻ và so sánh phương án hiện mã `SP…` thay cho mã nguồn dài.
- Dải tín hiệu cửa hàng trực tuyến ở màn Hỗ trợ quyết định thu về một dòng, bấm mới mở. Trước đó trên điện thoại dải này che mất nút Duyệt.
- Thanh tab ở màn Mua hàng, Trả hàng, So sánh phương án và hàng chọn cơ sở không còn bị cắt ở màn 1280 và 1440 px.
- Tiêu đề bất thường bỏ phần trăm khi mức lệch từ 1.000% trở lên (mức nền gần bằng 0 nên con số không có nghĩa).
- Danh sách tiền chuyển khoản lệch chỉ đọc các cột cần dùng; migration `0073` kiểm tra ràng buộc đúng schema.

## Quy tắc cho lần đưa lên tiếp theo

**Phải lấy mã từ `D:\RetailReleases\20270119-sensory-luxury-motion` hoặc từ thư mục làm việc này, đủ cả `services/api` lẫn `apps/web`.** Hai phần này phải đi cùng nhau.

Ngày 2026-12-26 đã xảy ra một lần: bản `20270109-decision-first` lên lúc 12:35, sau đó `20270109-sf-phase3-closed-loop` thay nó với web mới nhưng API dựng từ bản cũ, nên thiếu 5 địa chỉ (`dashboard/profit-overview`, `org/network`, `ops/key-data`, `messages/directives`, `forecast/scoped/choices`). Trang Tổng quan, Chi nhánh, Vận hành, Chính sách và Dự báo không lấy được số liệu cho đến khi bản `20270110-decision-first` lên lúc 13:20.

Ngày 2026-12-28 lại xảy ra: lúc 09:36:24, một phiên khác chạy `docker compose up` từ thư mục `20270109-sf-phase3-closed-loop` đè lên bản vừa đổi. API cũ không biết migration `20270117_0075` nên khởi động lại liên tục, web và gian hàng không lên; cả hai trang ngừng khoảng 2 phút, đến 09:38:34. Đã đưa lại bản đúng. Trước khi đưa lên phải đọc `C:\Deploy\retail-decision-ai\current-release.json` và ảnh đang chạy; không chạy compose từ thư mục bản cũ.

## Đã làm trên máy chủ

1. Sao lưu `D:\RetailBackups\pre_20270109-decision-first` (PostgreSQL, dữ liệu phân tích, mô hình, cấu hình bản cũ).
2. `prepare_decision_scenarios.py --apply --no-publish` trong container riêng: 9 nhà cung cấp, 4.833 điều kiện mua, 240 đơn quầy (75.824.320 đ), 140 phiếu chuyển, 6 phiếu điều chỉnh, 12 lô hạn dùng. `reconcile_inventory.py`: `ok = true`.
3. Đổi API rồi web lúc 12:35; đổi lần hai lúc 13:20, sau khi sao lưu thêm `D:\RetailBackups\pre_20270110-decision-first`.
4. `provision_branch_managers.py --apply`: 5 tài khoản quản lý, mỗi tài khoản đúng một cơ sở.
5. Dự báo tự học lại sau khi API khởi động.
6. Đổi lần ba lúc 15:06 (API) và 15:07 (web), sau khi sao lưu `D:\RetailBackups\pre_20270111-decision-first`. Sau đó bỏ phần trăm vô nghĩa khỏi 15 tiêu đề bất thường cũ.

Kiểm tra sau lần đổi ba: `/health/ready` báo `READY`; chưa đăng nhập thì các trang về `/login` và API trả 401; 63 địa chỉ của các màn đọc được bằng vai quản trị, quản lý cơ sở chỉ đọc được phần của mình; `reconcile_inventory.py` báo `ok = true`; nhật ký không có dòng lỗi; gian hàng `https://shop.ducnamdev.site` mở bình thường; `tp-9router`, PostgreSQL và container gian hàng không khởi động lại.

## Tăng tốc tải trang (26 và 27/12)

Người dùng báo hệ thống tải rất lâu. Đo trên tên miền thật, đăng nhập `admin`:

| Phần | Trước | Sau |
|---|---|---|
| Bảng Hỗ trợ quyết định (máy chủ tính) | 5,7 giây | 0,07 giây |
| Tổng quan Cố vấn (máy chủ tính) | 4 đến 7 giây | 0,04 đến 0,2 giây |
| Điểm sức khỏe kinh doanh (máy chủ tính) | 1,4 đến 4,2 giây | 0,05 giây |
| Danh sách phiếu chuyển | 1,1 giây, 6,35 MB | 0,05 giây, 38 KB |
| Mở trang Đề xuất nhập hàng | 5,0 giây | 1,4 giây |
| Mở trang Mô phỏng phương án | 4,1 giây | 1,1 giây |
| Mở trang Vận hành | 2,4 giây | 0,8 giây |
| Mở trang Sổ kho | 4,2 đến 6,7 giây | 1,5 giây |
| Quay lại một trang đã mở | tải lại từ đầu | phần lớn 0,3 đến 0,8 giây, Sản phẩm 1,0 đến 1,4 giây |

Nguyên nhân trong ứng dụng, đã sửa:

- Mỗi yêu cầu đọc trọn khoảng 30.000 dòng tồn kho thành đối tượng đầy đủ; nay chỉ đọc các cột cần dùng.
- Bộ dọn bộ nhớ của Python quét lại toàn bộ chương trình nhiều lần mỗi yêu cầu (`_settle_garbage_collector` trong `app/main.py`).
- Bảng quyết định, Cố vấn, điểm sức khỏe và Đề xuất nhập hàng tính lại từ đầu mỗi lần mở. Nay kết quả được giữ và chỉ tính lại khi tồn, đơn, phiếu, giá, nhà cung cấp, cơ sở hoặc dự báo thay đổi (`recommendations/policy_rows.py`, `advisor/service.py`, `health/ready.py`, `replenishment/ready.py`). Khóa lưu gồm phạm vi cơ sở và quyền xem giá vốn, đọc lại từ cơ sở dữ liệu ở mỗi yêu cầu. Lưu kế hoạch nhập hàng vẫn luôn tính lại.
- `recommendations/policy_warmer.py` chuẩn bị sẵn các kết quả đó cho những tài khoản đang có phiên, và chờ lúc không ai tải trang mới làm.
- Web gọi trùng, gọi nối đuôi và quên dữ liệu giữa hai lần mở trang; nay nhớ câu trả lời gần nhất rồi cập nhật ngầm.

**Nguyên nhân ngoài ứng dụng, chưa xử lý:** trên Windows của máy chủ có Mem Reduct (`D:\Mem Reduct\memreduct.exe`) đặt tự dọn RAM mỗi 1 phút (`AutoreductIntervalEnable=true`, `AutoreductIntervalValue=1`) và khi dùng quá 50% (`AutoreductValue=50`). Quan sát lúc 00:53 đến 00:55 ngày 27/12: cứ đến giây 54 của mỗi phút, `vmmemWSL` rơi từ khoảng 1.000 đến 1.360 MB xuống 107 đến 134 MB. Ngay sau đó mọi container phải nạp lại bộ nhớ: đọc 915 MB mất 2,4 đến 3,4 giây thay vì 0,2 giây, và trang nào mở đúng lúc đó mất 3 đến 4 giây thay vì khoảng 1 giây. Việc này ảnh hưởng cả PostgreSQL, 9router và Odoo. Cách xử lý là tắt lịch dọn mỗi phút trong Mem Reduct; không cần khởi động lại container. Chưa làm vì đây là chương trình của người dùng, cần họ đồng ý.

Các bản đã đưa lên cho phần này (không có migration, container khác không khởi động lại):

| Bản | Lúc | Phần đổi | Sao lưu |
|---|---|---|---|
| `20270112-fast-load` | 26/12 21:32 | API, web | `D:\RetailBackups\pre_20270112-fast-load` |
| `20270113-advisor-ready` | 26/12 22:07 | API | `D:\RetailBackups\pre_20270113-advisor-ready` |
| `20270114-advisor-instant` | 26/12 23:16 | API | `D:\RetailBackups\pre_20270114-advisor-instant` |
| `20270115-pages-ready` | 26/12 23:53 | API | `D:\RetailBackups\pre_20270115-pages-ready` |
| `20270116-preview-ready` | 27/12 00:33 | API | `D:\RetailBackups\pre_20270116-preview-ready` |

Kiểm tra sau bản cuối: `/health/ready` báo `READY`, `/login` 200, chưa đăng nhập thì `/dashboard` về `/login` và API trả 401, gian hàng 200, nhật ký 40 phút không có lỗi hay mã 5xx, `reconcile_inventory.py` không có vi phạm. Mã cũ và mã mới trả số liệu giống hệt nhau cho `admin` và `ql_phoxom` ở 44 địa chỉ mỗi vai; khác duy nhất là phiếu chuyển có thêm `line_count`.

Kiểm thử của phần này: máy chủ 1.081/1.081 bài trong bản sao sạch và 24/24 bài của hai tệp phải chạy trong thư mục thật; web 145/145, `tsc` và `eslint` 0 lỗi, `next build` đạt.

## Xóa tài khoản (28/12)

Quản trị viên mở Tài khoản & Phân quyền, bấm "Sửa" rồi "Xóa tài khoản" và xác nhận. Không khôi phục được.

- Tài khoản biến khỏi mọi danh sách, bị đăng xuất ngay và không đăng nhập lại được. Tên đăng nhập dùng lại được cho người mới.
- Dòng trong `auth_users` vẫn còn (`deleted_at`, tên đổi thành `<tên> (đã xóa #<id>)`), vì đơn hàng, phiếu và tin nhắn cũ trỏ tới nó. Các chứng từ vẫn hiện đúng họ tên.
- Chỉ quản trị viên xóa được, không tự xóa mình. Hai quản trị viên xóa nhau cùng lúc thì vẫn còn một người. Mỗi lần xóa có nhật ký `USER_DELETED`.
- API: `DELETE /api/v1/auth/users/{user_id}`. Migration `20270117_0075` thêm một cột cho phép trống.

Kiểm thử: máy chủ 1.083 bài, 1.080 bài đạt ngay; 3 bài dùng cơ sở dữ liệu cục bộ trượt vì ở đó chưa chạy migration mới, chạy lại sau khi thêm migration thì đạt. Web 145/145, `tsc` và `eslint` 0 lỗi. Trình duyệt thật trên bản sao dữ liệu: 13/13 điểm.

Đưa lên lúc 09:33 ngày 28/12, sao lưu trước ở `D:\RetailBackups\pre_20270117-delete-accounts`. Trên trang thật đã xem nút và câu hỏi xác nhận, thử xóa chính mình (409) và tài khoản không tồn tại (404). **Chưa xóa tài khoản thật nào để thử.**

Lúc 09:37 đến 09:41 phiên khác dựng lại API và gian hàng trong cùng thư mục bản này, thêm phần VietQR và SePay. Đã đối chiếu: các tệp xóa tài khoản còn nguyên, `reconcile_inventory.py` báo `ok = true`, nhật ký không có lỗi. Phần VietQR và SePay không nằm trong 1.083 bài kiểm thử ở trên; xem ghi chép của phiên đó.

Lúc 11:25 ngày 28/12, theo yêu cầu của người dùng, dựng lại riêng gian hàng để đưa lên chỉnh sửa `branch-selector.tsx` (phiên khác sửa lúc 09:41, bản đang chạy còn thiếu). API và web quản trị giữ nguyên container. Trước khi đưa lên: `eslint` và `tsc` 0 lỗi, 44/44 bài kiểm thử. Trên trang thật, khung chọn cơ sở rộng 343 px ở màn 375 px (trước đó 232 px), không tràn ngang ở 320, 375 và 1280 px; đổi sang Cầu Giấy rồi về Phố Xốm hoạt động. Ảnh cũ giữ ở thẻ `retail-storefront:pre-20261228-branch-selector`, tệp cũ ở `D:\RetailBackups\branch-selector.pre-20261228.tsx`. Để quay về: gắn lại thẻ `20270109-sf-phase3-closed-loop` cho ảnh cũ rồi `up -d --no-deps storefront`.

Lúc 11:29 ngày 28/12, theo yêu cầu của người dùng, sửa dữ liệu địa chỉ của Cơ sở Phố Xốm (HN01) trên máy chủ: `ward_name`, `district_name` và `normalized_address` đổi "Phu Luong Ward" thành "Phường Phú Lương". Tọa độ và bốn cơ sở kia không đổi. Thao tác có ghi nhật ký kiểm toán số 421 (tác nhân `system`), chuỗi mã nhật ký không đứt, `reconcile_inventory.py` báo `ok = true`. Sao lưu toàn bộ trước đó ở `D:\RetailBackups\pre_20261228-ward-name`. Trang bán hàng hiện đúng ở ô chọn cơ sở và trang Chi nhánh. Lúc 11:34, người dùng đồng ý ghim lại cơ sở này: tọa độ từ (20.93804, 105.76966, Công an phường Phú Lương Cơ sở 2) sang (20.9471435, 105.7585877, "1 Phố Xốm" theo OpenStreetMap, `osm:W:973215954`), lệch 1.532 m; `normalized_address` thành "Số 1 Phố Xốm, Phường Phú Lương, Hà Nội". Phí giao tính từ điểm mới; không có báo giá nào đang mở. Nhật ký kiểm toán số 422, sao lưu ở `D:\RetailBackups\pre_20261228-pho-xom-pin`.

## Việt hóa toàn bộ (28/12)

Theo yêu cầu của người dùng, đổi mọi chữ tiếng Anh còn hiện ra sang tiếng Việt: web quản trị, gian hàng, thông báo lỗi của API, nhãn bản đồ và chữ lưu trong dữ liệu.

- Gợi ý địa chỉ: hỏi bản đồ bằng tên gốc thay vì tên tiếng Anh, tên phường Hà Nội viết đúng dạng "Phường Phú Lương". Tỉnh, quận suy sai trước đây (lấy nhầm tên phường làm quận) cũng hết.
- Lỗi nhập liệu của API (`details` trong mã 422) có câu tiếng Việt, thử ở `tests/test_validation_messages_vi.py`.
- Trang không tìm thấy và trang lỗi của web quản trị có bản tiếng Việt.
- Giữ nguyên có chủ ý: tên thương hiệu, tên gói "Combo", Email, Excel, CSV, WebP, VietQR, NAPAS, VNPAY, AI, GPS, "voucher", tên bản quyền bản đồ, mã, tên đăng nhập và nhật ký cũ.

Diễn biến: web và gian hàng lên lúc 12:18 trên bản `20270117-delete-accounts`. Lúc 12:36 đến 12:38 phiên khác đưa lên bản `20270118-voucher-tables` (phát hành voucher, migration `20270118_0076`), gồm phần lớn chỗ đã Việt hóa nhưng dùng bản cũ của 11 tệp API. Đã so từng tệp của bản đó với thư mục làm việc rồi thêm 18 tệp (13 API, 4 web, 1 gian hàng), trong đó có chữ "Flash", "icon", "Admin" ở màn phát hành voucher. Gian hàng lên lúc 12:50:15, API 13:07:21, web 12:50:04 rồi 13:13:03 (thêm chữ "Shop" ở màn voucher). Không có migration mới. `current-release.json` trên máy chủ vẫn ghi bản `20270117-delete-accounts`, xem ảnh đang chạy thay vì tệp đó.

Sửa kèm: bản `20270118-voucher-tables` quên nâng `EXPECTED_ALEMBIC_HEAD` lên `20270118_0076`, nên `/health/ready` báo `DEGRADED` từ 12:38. Đã sửa hằng số và bài kiểm thử của nó, máy chủ báo `READY` từ 13:07.

- Dữ liệu trên máy chủ: đổi 13 chỗ chữ (tên voucher, tên và nhãn chương trình khuyến mãi, tiêu đề và một câu ở trang chủ, một địa chỉ khách) bằng một lần chạy có nhật ký kiểm toán `COMMERCE_TEXT_VIETNAMESE`. Không đổi mã, giá hay thời hạn. Cơ sở dữ liệu cục bộ đổi 8 chỗ, sao lưu `tmp/backups/retail_local_pre_viet_hoa_20261228.dump`.
- Kiểm thử: web 147/147, gian hàng 44/44, `tsc` và `eslint` 0 lỗi. API: chạy đầy đủ trên bản gộp trước đó đạt 1.126/1.134, 8 bài trượt chạy lại thì 7 bài đạt; trên mã cuối chạy lại 7 nhóm liên quan (550 bài), 546 đạt, 3 bài trượt vì số phiên bản dữ liệu nói ở trên đã đạt sau khi sửa, còn 1 bài trượt có sẵn.
- Kiểm trên trang thật lúc 13:07 đến 13:15: 4 cụm gợi ý địa chỉ, câu báo thiếu thông tin, trang chủ, trang khuyến mãi, trang không tìm thấy và màn phát hành voucher (tài khoản `ql_phoxom`) đều tiếng Việt; `reconcile_inventory.py` báo `ok = true`, chuỗi nhật ký kiểm toán không đứt, API không có lỗi 5xx.
- Bài `test_goods_of_one_order_have_to_come_from_one_place` trượt lúc đó vì giỏ hàng coi sản phẩm chỉ còn ở Kho trung tâm là hết hàng. **Người dùng quyết định ngày 28/12: vẫn báo hết hàng.** Bài kiểm thử đã viết lại theo quyết định này và thêm `test_goods_left_only_in_the_warehouse_are_sold_out_online`.
- Sửa kèm: trang sản phẩm trước đó vẫn tính tồn ở Kho trung tâm nên ghi còn hàng trong khi giỏ hàng báo hết. `catalog_service.py` giờ báo hết hàng giống giỏ hàng; khi ít nhất một cơ sở còn hàng thì cách tính như cũ. API lên lúc 13:34:30, 140 bài liên quan đạt. Quay về: thẻ `retail-api:pre-20261228-kho-het-hang`, tệp cũ ở `D:\RetailBackups\pre_20261228-kho-het-hang`.
- Lúc 13:27 phiên khác đưa web và gian hàng lên bản `20270119-sensory-luxury-motion`; đã so từng tệp, phần Việt hóa còn nguyên. API vẫn dùng thẻ `20270118-voucher-tables`, dựng từ thư mục bản mới này.
- Quay về: gắn lại thẻ `retail-api:voucher-tables-pre-viet-hoa` (tương tự với `retail-web`, `retail-storefront`) thành `20270118-voucher-tables` rồi `up -d --no-deps`. Tệp cũ và bản sao lưu cơ sở dữ liệu: `D:\RetailBackups\pre_20261228-viet-hoa`, `-2`, `-3`, `-4` (bản sao lưu ngay trước khi đổi dữ liệu nằm ở `-3`; `-4` chỉ có tệp nguồn).

## Kiểm thử trên mã cuối của bản 20270111

- Máy chủ: 1.103 bài, tất cả đều đạt. 1.100 bài đạt trong bản sao sạch (sáu nhóm song song); 3 bài còn lại trượt ở đó vì thiếu `.venv` và đạt khi chạy trong thư mục thật. 18 bài hỏng từ trước đã được sửa theo cách chạy hiện tại của sản phẩm, không bỏ qua bài nào.
- Web: `tsc` 0 lỗi, `eslint` 0 lỗi (6 cảnh báo dùng thẻ ảnh thường), 143/143 bài kiểm thử, `next build` đạt. Gian hàng 38/38.
- Trình duyệt thật trên bản sao dữ liệu máy chủ, mở mọi trang và mọi tab: 910 lượt xem màn, 5 vai trò, nền sáng và tối, bốn cỡ 375, 768, 1280 và 1440 px. Không có lỗi API, chữ cấm, tràn ngang hay nội dung bị cắt.
- `test_business_advisor_and_lots.py` phải chạy trong bản sao sạch. `test_launcher_env.py` và `test_pg_guard_and_bootstrap_policy.py` phải chạy trong thư mục thật vì cần `.venv`.

## Chưa kiểm chứng

Mục 12.4 (xem màn thật sau đăng nhập): vai `admin` đã xem ngày 26/12 sau khi người dùng tự đăng nhập. Mọi trang và tab ở 1440x900 nền sáng, 18 trang ở 375x812 nền tối: không tràn ngang, không chữ cấm, không lỗi tải. Trợ lý AI trả lời xong trong 7,8 giây; tệp Excel báo cáo tải được (493 KB, 5,4 giây). Vai `ql_phoxom` đã xem ngày 28/12 (mục dưới).

Vai `ql_phoxom` trên tên miền thật, 28/12, sau khi người dùng tự đăng nhập:

- Mở 27 địa chỉ ở 1440x900 nền sáng (gồm 5 địa chỉ cũ tự chuyển trang) và 16 trang ở 375x812 nền tối: không nhắc cơ sở khác, không chữ cấm, không tràn ngang, không lỗi tải.
- Màn Sản phẩm có cột tồn Phố Xốm và cột tồn Kho tổng. Ngoài số tồn đó không có số nào của Kho tổng.
- Màn Quản lý website hiện 335 đơn, 180.684.800 ₫: đối chiếu cơ sở dữ liệu, đúng riêng Phố Xốm.
- Hỏi thẳng số của Cầu Giấy, Trần Duy Hưng và Kho tổng ở 49 địa chỉ mỗi nơi: 47 địa chỉ không cho đọc (403 hoặc 404), danh sách chính sách trả về rỗng, địa chỉ dự báo trả 403 khi gọi đúng tham số (thử với Cầu Giấy). Mở một đơn của Cầu Giấy cũng bị chặn.
- Trao đổi nội bộ, Kế hoạch & Chính sách: thấy "Ưu tiên xử lý hàng hóa tại Cơ sở Phố Xốm" và "Nề nếp vận hành hằng ngày tại các cơ sở". Cả hai do quản trị gửi trực tiếp ngày 26/12.
- Người dùng giao tự quyết định; lúc 10:05 đã bấm "Xác nhận đã nhận & Triển khai" cho "Ưu tiên xử lý hàng hóa tại Cơ sở Phố Xốm". Thẻ chuyển thành "Đã xác nhận tiếp nhận lúc 10:05 28/12", số chưa xác nhận từ 2 còn 1. Thông báo gửi toàn chuỗi chưa xác nhận.
- Chuỗi quản trị áp dụng rồi quản lý nhận, trên trang thật: 28/12 lúc 10:33, người dùng đăng nhập `admin` và chọn đề xuất SP0361 (điều chuyển 2 lốc từ Kho trung tâm). Hệ thống tạo phiếu nháp `CK-20261228-F160D9` và chính sách `CS-20261228-9E6EA4` gửi riêng Phố Xốm. Phiếu chưa xử lý nên tồn kho không đổi, `reconcile_inventory.py` báo `ok = true`. Lúc 11:19, sau khi người dùng tự đăng nhập `ql_phoxom`, quản lý thấy đúng chính sách này cùng nút mở phiếu; đã bấm "Xác nhận đã nhận & Triển khai" cho riêng nó. Thẻ chuyển thành "Đã xác nhận tiếp nhận lúc 11:19 28/12", số chưa xác nhận từ 2 còn 1. Kiểm tra sau đó: cơ sở dữ liệu ghi đúng người xác nhận là `ql_phoxom`, phiếu chuyển vẫn là bản nháp, `reconcile_inventory.py` báo `ok = true`, nhật ký API không có lỗi hay mã 5xx kể từ lần khởi động 10:53. Màn của quản trị sau khi quản lý xác nhận mới xem trên máy phát triển, chưa xem lại trên trang thật.
- Trước đó đã chạy đủ chuỗi này trên máy phát triển. 28/12 lúc 10:09 và 10:10 đã chạy luồng này bằng trình duyệt thật trên máy phát triển, với bản sao dữ liệu cục bộ, cho hai đề xuất của Phố Xốm (nhập hàng SP0063, điều chuyển SP0788): quản trị bấm Áp dụng, `ql_phoxom` thấy thông báo sau khoảng 1,5 giây mà không tải lại trang, `ql_caugiay` không nhận được, `ql_phoxom` xác nhận, quản trị thấy "Đã xác nhận". Không có lỗi API, bản sao vẫn đối soát tồn kho đạt. Luồng này cũng đạt trong kiểm thử tự động (`tests/test_policy_directives.py`).

Đã kiểm thay cho vai `ql_phoxom` ngày 27/12, với đúng mã đang chạy:

- Trên máy phát triển, đăng nhập thật bằng `ql_phoxom` qua trình duyệt: mọi trang và tab ở 1440, 1280, 768 và 375 px, nền sáng và tối. Không lỗi tải, không tràn ngang, không chữ cấm, không nhắc cơ sở khác; ở cỡ 375 px là 85 lượt, lâu nhất 2 giây. Mục Kế hoạch & Chính sách đọc được, có nút "Xác nhận đã nhận & Triển khai" (không bấm).
- Đăng xuất rồi đăng nhập `ql_caugiay` trong cùng trình duyệt: không sót số của Phố Xốm; hỏi thẳng số của Phố Xốm ở 5 địa chỉ đều trả 403.
- Trên máy chủ, dữ liệu thật, trong container (không qua giao diện): 18 địa chỉ của `ql_phoxom` không nhắc cơ sở khác; 42 lần hỏi số của nơi khác đều bị chặn. `org/network` và dự báo toàn chuỗi trả 403 theo đúng quyền.

Trước khi có phiên đăng nhập đó, đã gọi 63 địa chỉ của các màn bằng dữ liệu thật, ngay trong máy chủ, với vai quản trị và quản lý hai cơ sở.

Kiểm thêm trong máy chủ trên dữ liệu thật lúc 15:15, không ghi gì vào cơ sở dữ liệu: báo cáo toàn chuỗi (7 trang tính) và báo cáo Phố Xốm (6 trang tính) mở được, không cụt cột, không chữ cấm, tệp của Phố Xốm không có tên cơ sở khác; Trợ lý AI trả chữ thành 6 đoạn, đoạn đầu sau 1,3 giây. Phần này gọi thẳng API và mô hình, chưa đi qua giao diện web.

## Máy phát triển

- 5 tài khoản quản lý cũng đã được tạo trên cơ sở dữ liệu cục bộ, sau khi sao lưu `tmp/backups/retail_local_pre_managers_20261226.dump`. Đã đăng nhập thử cả 5: mỗi tài khoản chỉ thấy cơ sở của mình.
- Chiều 26/12 đã thêm dữ liệu cho HN01 đến HN05, chỉ thêm chứ không ghi đè: 4.500 đơn từ 22/06 đến 18/12 bằng `generate_synthetic_commerce_dataset.py` (mã `THESIS150_4500_V1`, vẫn là `DEMO_SYNTHETIC_DATA`), rồi `prepare_decision_scenarios.py --apply` (9 nhà cung cấp, 240 đơn quầy tới 24/12, 140 phiếu chuyển, 6 phiếu điều chỉnh, 12 lô hạn dùng). Số liệu không trùng với máy chủ vì danh mục hai nơi khác nhau.
- Dự báo đã huấn luyện lại: 744 mô hình theo cơ sở, nhóm hàng, mặt hàng và một mô hình tổng (sai số thử nghiệm 38,0%). Cả 5 cơ sở có dự báo doanh thu, sản lượng và số đơn.
- Đã đi qua các màn với `ql_phoxom` (224 lượt, trước khi dự báo huấn luyện xong) và quản trị tạm trên bản sao (254 lượt, sau khi xong), máy tính nền sáng và điện thoại nền tối: 0 lỗi.
- Một lần sửa thẳng `stock_balances`, chưa hỏi trước: dòng 4885 (sản phẩm 172 ở HN01) có `reserved_quantity` 1 về 0, vì không còn phiếu giữ hay đơn mở nào trỏ tới. Có nhật ký `STALE_RESERVATION_RELEASED`; số tồn thực tế và sổ kho không đổi. Sau đó `reconcile_inventory.py` đạt `ok = true`, 0 vi phạm. Trả lại như cũ: đặt dòng đó về 1.
- Sao lưu trước khi thêm dữ liệu: `tmp/backups/retail_local_pre_history_20261226.dump` và `tmp/backups/data-{lake,metadata,models,quality}-pre-history-20261226`. Kết quả từng bước: `tmp/keep/local-data/`.
- Màn Dự báo trên máy này ghi "6 cơ sở" vì dữ liệu cũ còn "Kênh Trực tuyến & Giao hàng"; máy chủ chỉ có 5.

## Quay lại bản trước

> **Từ 17:05 ngày 2026-12-28 máy chủ chỉ còn 10 ảnh Docker của retail.** Người dùng đồng ý xóa 118 ảnh cũ vì ổ C gần đầy. Quay lại ngay được với: `storefront` các bản `20270121-no-buy-again`, `20270121-cinematic-motion`, `20270120-combo-hub-percent-voucher`, `20270120-sale-vfx-polish`; `api` các bản `20270120-combo-hub-percent-voucher`, `20270120-ultimate-visual-vouchers`, `20270118-voucher-tables`; `web` các bản `20270120-combo-hub-percent-voucher`, `20270120-ultimate-visual-vouchers`, `20270119-sensory-luxury-motion`. Bản cũ hơn phải dựng lại từ thư mục nguồn ở `D:\RetailReleases` trước, nên bỏ `--no-build` trong lệnh bên dưới.

Bản đang chạy là `20270118-voucher-tables`. Muốn về `20270117-delete-accounts` thì lùi dữ liệu trước: `alembic downgrade 20270117_0075` trong container API đang chạy; chưa thử lùi bước này. Phần dưới viết cho bản `20270117-delete-accounts`.

Bản liền trước là API `20270116-preview-ready` và web `20270112-fast-load`, dùng tệp trong `D:\RetailReleases\20270116-preview-ready`. Bản đó không biết migration mới, nên phải lùi trước khi đổi: chạy `alembic downgrade 20270110_0074` trong container API đang chạy, rồi `docker compose … up -d --no-deps api web`. Đã thử lùi và tiến lại trên bản sao. Sau khi lùi, tài khoản đã xóa sẽ hiện lại trong danh sách ở trạng thái khóa, với tên đã đổi; phần VietQR và SePay cũng mất.

Các bản từ `20270110-decision-first` đến `20270116-preview-ready` cùng đầu nhánh `20270110_0074`. Muốn về trước phần tăng tốc thì dùng `20270111-decision-first`, đổi cả `api` lẫn `web`. Không quay về `20270109-sf-phase3-closed-loop` vì bản đó thiếu phần API nói trên.
