# Triển khai hoàn thiện Cố vấn kinh doanh và tối ưu hiệu năng ngày 15/12/2026

Trạng thái: `DEPLOYED_AND_PUBLIC_VERIFIED` (chưa tự `git push` theo quy tắc dự án).

- **Đích triển khai:** `https://retail.ducnamdev.site`
- **Release đang phục vụ:** `20261215-b5118b69` (bản trước giữ nguyên để rollback: `20261214-f635f43c`)
- **Source archive sạch:** `D:\RetailReleases\20261215-b5118b69\retail-decision-ai-source.zip` (1.311 tệp, 72.042.490 byte, SHA-256 `b5118b69c43e3a55631458360b61eea6313bc0b5593fc867b2d766b4ef7528d8`, quét secret 0 phát hiện)
- **Docker images:**
  - `retail-api:20261215-b5118b69` (`retail_ai_api`, healthy)
  - `retail-web:20261215-b5118b69` (`retail_ai_web`, healthy)
- **Con trỏ triển khai trên `server-pc`:** `C:\Deploy\retail-decision-ai\current-release.json` (bản sao lưu bản trước tại `C:\Deploy\retail-decision-ai\current-release.20261214-f635f43c.json`)
- **Compose & env tái sử dụng:**
  - `D:\RetailReleases\20261215-b5118b69\retail-decision-ai-source\infra\compose.deploy.yml`
  - `D:\RetailReleases\20261215-b5118b69\retail-decision-ai-source\infra\compose.release.override.yml`
  - `C:\Deploy\retail-decision-ai\.env.deploy.local`
  - Project Compose: `infra`, network: `infra_retail_net`
- **Bảo toàn hạ tầng và dữ liệu:** Không đổi migration DB (vẫn ở `20261216_0048`), không tạo/sửa/xóa dữ liệu kinh doanh production, không đụng volume PostgreSQL (`retail_ai_postgres` ID `ca630219...`, started `2026-12-11T07:31:11Z`), không đụng named tunnel (`retail_ai_named_cloudflared` ID `52f9638a...`) và tuyệt đối không đụng `tp-9router` (ID `1f5daac0...`, started `2026-12-11T07:31:12Z`) hay 9router cục bộ cổng `20128`.

## Phạm vi thay đổi chính

1. **Điều hướng & route riêng `/advisor`:**
   - Đưa **Cố vấn kinh doanh** lên trực tiếp thanh sidebar dưới nhóm **Dự báo & Quyết định** kèm **5 tab con trực quan** (`Tổng quan`, `Sức bán & xu hướng`, `Tồn kho & hạn dùng`, `Lãi gộp`, `Việc nên làm`) áp dụng phân quyền (`analytics:view`, `inventory:view`, `finance:view_cost`).
   - Giữ tương thích ngược toàn bộ đường dẫn `/analytics?tab=advisor` (server redirect + client redirect bảo toàn `advisor_tab` và bộ lọc), bỏ bản Cố vấn trùng lặp bên trong `analytics-view.tsx`.
   - Thêm lối vào gọn trên `/dashboard` có nút nhảy nhanh sang các mục trọng tâm của `/advisor` mà không nhồi nội dung lên Dashboard.
2. **Hoàn thiện 5 tab nghiệp vụ & AI có căn cứ:**
   - `Tổng quan`: 4 KPI bấm lọc sâu trực tiếp sang đúng tab/bộ lọc, biểu đồ xu hướng trong kỳ, nhóm đóng góp chính, mặt hàng nổi bật và việc ưu tiên.
   - `Sức bán & xu hướng`: tách bộ lọc `Chưa phát sinh bán`, tooltip đầy đủ đơn vị/kỳ/so kỳ/dự báo, giải thích ngắn cơ sở phân nhóm tương đối, cơ cấu kênh bán & chi nhánh, mẫu số tỷ trọng rõ ràng.
   - `Tồn kho & hạn dùng`: tách bộ lọc `Chưa có hạn dùng`, bổ sung mốc `14 ngày` bên cạnh `7/30 ngày`, tách rõ ngày mốc tồn/hạn với kỳ doanh số, sửa lỗi giữ `productId` cũ trong modal nhập lô.
   - `Lãi gộp`: khóa chặt quyền `finance:view_cost`, loại bỏ hoàn toàn nhóm/mặt hàng `null` giá vốn khỏi biểu đồ (không ép về `0 ₫`), bổ sung chuyển đổi biểu đồ `Theo nhóm hàng` / `Theo mặt hàng`, bảng tổng hợp nhóm hàng và cột `Giá vốn ghi nhận`.
   - `Việc nên làm`: thêm bộ lọc `Cần bổ sung dữ liệu` (`INSUFFICIENT_EVIDENCE`), hiển thị rõ chi nhánh, kỳ dữ liệu và đầy đủ mục cần bổ sung/kiểm tra, giữ cơ chế chỉ tạo bản nháp chờ duyệt.
   - `Trợ lý AI`: panel gắn cố định cạnh nội dung trên desktop (`xl:`), 7 câu hỏi gợi ý chuẩn có lọc theo quyền xem giá vốn, link dẫn chứng bấm mở trực tiếp đúng mục/mặt hàng, timeout `55s` + hủy + thử lại, khắc phục rebuild ngữ cảnh 5–6 lần ở Backend, mở rộng dữ liệu căn cứ & sửa bộ chặn tiếng Việt cho cụm `lãi gộp`/`lỗ gộp`/`biên lãi` khi thiếu quyền giá vốn.
3. **Sửa nguyên nhân tải chậm đã chứng minh:**
   - Tách `/advisor` & tab `health` khỏi bộ gọi chặn `analytics/deep-dive`, `targets`, `saved-views`.
   - Chuyển đổi tab/bộ lọc trong `/advisor` sang History API gốc của Next.js 16 (0 round-trip `_rsc`), tắt prefetch 24+ route trên sidebar và link phụ trong Cố vấn.
   - Sửa lỗi treo loading vô hạn khi bấm lại tab đang mở (`reclick_active_tab`).
   - Thêm cache bộ nhớ cô lập theo người dùng/tenant/quyền/phạm vi (`runtime-cache.ts`), khử request trùng, hủy request cũ (`AbortController` + sequence guard), debounce tìm kiếm `320ms`, tải tách chunk `next/dynamic`.
   - Tối ưu Backend: quét 1 lượt PG kết hợp kỳ hiện tại + đối chiếu (hoặc `TEMP TABLE` 1 lượt DuckDB), cache watermark theo DB (`45s` ngữ cảnh, `60s` sức khỏe), cache probe Silver `location_id`.

## Kết quả đo trước / sau

### Cục bộ (`http://127.0.0.1:3000`, Next.js production `next start`, tài khoản `admin`, kỳ 30 ngày)

| Chỉ số | Trước tối ưu | Sau tối ưu | Ghi chú |
| --- | ---: | ---: | --- |
| Mount workspace khi mở lạnh | `1.974 ms` | `465 ms` | Giảm 76%, không còn tải `deep-dive`/`targets`/`saved-views` |
| Hiện `Tổng quan` khi mở lạnh | `2.792 ms` | `1.790 ms` | Bỏ toàn bộ waterfall phân tích không liên quan |
| API `sales-trend` / `inventory` / `profit` / `actions` (lần đầu) | `266–478 ms` | `49–68 ms` | Hưởng lợi cache ngữ cảnh có watermark trên Backend |
| Quay lại tab ấm (`overview` / `sales` / `overview2`) | `892 / 376 / 883 ms` | `66 / 72 / 78 ms` | **0 request API** (hit cache bộ nhớ theo phạm vi) |
| Phản hồi trạng thái chọn tab | `43–76 ms` | `42–75 ms` | Đạt mục tiêu `< 100–200 ms` |
| Bấm lại tab đang mở | Treo loading vô hạn (`stuckLoading: true`) | Không treo (`stuckLoading: false`) | Sửa dứt điểm |
| Chuyển tab nhanh (`sales -> profit` 60ms) | `956 ms` | `188 ms` | Hủy request cũ sạch, không đè trạng thái |
| Request `_rsc` khi chuyển tab | 1 mỗi lần chuyển + 24 prefetch sidebar | `0` | Khử hoàn toàn |
| Tràn ngang responsive (`1440 / 768 / 375px`) | Chưa đo đầy đủ | `0 px` cả 3 mức | Đã sửa tràn ngang `375px` do `sr-only` trong bảng cuộn |

### Public HTTPS (`https://retail.ducnamdev.site`, kiểm chứng trực tiếp ngày 15/12/2026)

- HTTPS `/login`: `200`; `/dashboard` và `/advisor` khi chưa đăng nhập đều chuyển hướng về `/login`.
- Đăng nhập tài khoản quản trị & đăng xuất thành công, 0 lỗi console, 0 request phân tích thừa, 0 request `_rsc` khi chuyển tab.
- Phản hồi trạng thái chọn tab: `39–80 ms`; quay lại tab ấm: `79–151 ms` (0 API call); bấm lại tab không treo; legacy redirect `/analytics?tab=advisor&advisor_tab=profit&period_days=90` về `/advisor?advisor_tab=profit&period_days=90` thành công; AI trả lời có đối chiếu số liệu (`POST /api/v1/advisor/ai-explain` `200`).
- Đo trực tiếp trong container `retail_ai_api` trên `server-pc`: lạnh `overview` `1.786,9 ms`; `sales` `39,6 ms`, `inventory` `60,6 ms`, `profit` `48,4 ms`, `actions` `31,4 ms`, ấm `overview` `75,6 ms`. Lần mở lạnh đầu tiên ngay sau khi khởi động lại container qua Cloudflare Tunnel trên máy chủ dùng chung đạt `15,5s` do cold buffer cache + độ trễ tunnel; các lượt sau ổn định nhanh.

## Kiểm thử đã chạy

- Backend: `pytest tests/test_business_advisor_and_lots.py tests/test_ai_9router_deploy_fix.py -v` -> **17/17 PASS** (`24,00s`).
- Frontend (`apps/web`): `npm run test:unit` -> **144/144 PASS**; `npm run lint` -> **0 lỗi/0 cảnh báo**; `npm run typecheck` -> **0 lỗi**; `npm run build` -> **PASS** (`35/35` static pages + `/advisor`, `/advisor/[tab]`).
- Trình duyệt thật (`playwright-cli`): kiểm tra đầy đủ cục bộ (`http://127.0.0.1:3000`) và công khai (`https://retail.ducnamdev.site`).

## Dữ liệu thực tế còn thiếu (giữ trung thực, không tạo giả)

- Trên máy chủ production (`student_retail_v2_1`): có `41.136` đơn hàng, `126.465` dòng chi tiết, `120` mặt hàng, nhưng **`stock_balances = 0`**, **`inventory_lots = 0`**, và chưa có điều khoản giao hàng nhà cung cấp (lead time / MOQ) hay file Silver Parquet. Giao diện trình bày trung thực trạng thái thiếu dữ liệu tồn kho/hạn dùng và gợi ý bổ sung dữ liệu thật.

## Rollback nhanh nếu cần

Trên `server-pc`, chạy lại Compose với 2 tệp trong `C:\Deploy\retail-decision-ai\current-release.20261214-f635f43c.json` (`--no-deps --no-build --pull never --force-recreate api web`) — cả 2 image cũ `retail-api:20261214-f635f43c-p2` và `retail-web:20261214-f635f43c-p1` đều được giữ nguyên trên máy chủ.

---

# Đợt triển khai 2 ngày 15/12/2026: Quy hoạch Dashboard Tổng quan, Bộ lọc & Báo cáo Excel Quản trị

Trạng thái: `DEPLOYED_AND_PUBLIC_VERIFIED` · `EXCEL_COM_VERIFIED` (chưa tự `git push` theo quy tắc dự án).

- **Đích triển khai:** `https://retail.ducnamdev.site`
- **Release đang phục vụ:** `20261215-c4ef81c1` (bản trước giữ nguyên để rollback: `20261215-b5118b69`)
- **Source archive sạch:** `D:\RetailReleases\20261215-c4ef81c1\retail-decision-ai-source.zip` (`1.317` tệp, `72.108.333` byte, SHA-256 `c4ef81c13b2a4b148acd3c4d280a5ab7ef216449e7d0730e63f799d1752e1c62`, quét secret `0` phát hiện)
- **Docker images:**
  - `retail-api:20261215-c4ef81c1` (`retail_ai_api`, healthy, xác minh `XlsxWriter==3.2.2` trong container)
  - `retail-web:20261215-c4ef81c1` (`retail_ai_web`, healthy)
- **Con trỏ triển khai trên `server-pc`:** `C:\Deploy\retail-decision-ai\current-release.json` (sao lưu bản trước tại `C:\Deploy\retail-decision-ai\current-release.20261215-b5118b69.json`)
- **Bảo toàn hạ tầng & dữ liệu:** Không đổi migration DB (vẫn ở `20261216_0048`), không tạo/sửa/xóa dữ liệu kinh doanh production, bảo toàn nguyên vẹn `retail_ai_postgres` (`ca630219...`, started `2026-12-11T07:31:11Z`), `retail_ai_named_cloudflared` (`52f9638a...`, started `2026-12-14T13:07:26Z`), `tp-9router` (`1f5daac0...`, started `2026-12-11T07:31:12Z`) và 9router cục bộ cổng `20128`.

## Phạm vi thay đổi chính (Đợt 2)

1. **Quy hoạch lại Dashboard Tổng quan (`/dashboard`) theo thứ tự đọc A–G:**
   - Đầu trang gọn 1 hàng desktop (`Tổng quan kinh doanh`, phạm vi/kỳ/thời điểm cập nhật, `Làm mới`, `Xuất báo cáo`, `Cố vấn kinh doanh`, menu phụ `Tùy chỉnh`).
   - Dải 4–6 KPI chính có phân quyền giá vốn (`Doanh thu thuần`, `Số đơn hàng`, `Số lượng bán`, `Giá trị đơn TB`, `Lãi gộp`, `Biên lãi gộp` — ẩn hoàn toàn với vai trò không có `finance:view_cost` ở cả Backend `GET /api/v1/analytics/overview` lẫn Frontend).
   - Xu hướng & Cơ cấu: biểu đồ xu hướng (Doanh thu/Đơn hàng/Sản lượng + kỳ đối chiếu + dự báo khi hợp lệ) cạnh thẻ Cơ cấu chuyển góc nhìn `Nhóm hàng` / `Kênh bán` (thanh ngang mặc định khi `>5` nhóm, đối soát 100% gồm `Khác`).
   - Động lực kinh doanh (`Đóng góp cao` / `Giảm & Bán chậm`, tỷ trọng tính trên tổng toàn phạm vi sau lọc + `Chi nhánh đóng góp chính`), Rủi ro & Việc ưu tiên hợp nhất không lặp cảnh báo (tách rõ mốc `Tồn & hạn tại DD/MM/YYYY`), và thanh kích hoạt AI theo yêu cầu (`Giải thích tình hình kinh doanh`, `0` lượt LLM thụ động).
2. **Hoàn thiện bộ lọc tách nháp – áp dụng & sửa chậm Dashboard:**
   - Tách `draftFilters` và `appliedFilters`: chỉnh sửa trong form không gọi API (`0` request), hiện cảnh báo chưa áp dụng + chip bộ lọc đang hiệu lực (`×` xóa từng chip, `Xóa tất cả lọc`, `Đặt lại`), phân biệt rõ kỳ theo ngày cuối có dữ liệu (`7/30/90/Toàn bộ`) với kỳ lịch thật (`Tháng này`/`Tháng trước` kèm cảnh báo khi ngoài vùng dữ liệu), tự đối chiếu sản phẩm khi đổi nhóm hàng, drawer lọc mobile đóng bằng `Escape`.
   - Khử gọi trùng `workspace`/`org` khi mount, thay `router.push`/`replace` bằng History API + `popstate` (khử `100%` `_rsc` reload khi đổi bộ lọc), thêm cache bộ nhớ cô lập theo user/quyền/phạm vi, nạp tách chunk các drawer/modal nặng.
3. **Nâng cấp xuất Excel thành Báo cáo tổng quan quản trị đa trang (`executive_overview`):**
   - Bổ sung `services/api/app/modules/analytics/executive_xlsx_builder.py` (`XlsxWriter==3.2.2`), modal xác nhận phạm vi + kiểm tra `snapshot_token` (`409 REPORT_SNAPSHOT_CHANGED`) + lưu lịch sử xuất (`record_history=true`), hỗ trợ đầy đủ cả từ `/dashboard` và `/reports`.
   - Tối đa 8 sheet theo quyền (`Tổng quan`, `Xu hướng`, `Sản phẩm`, `Nhóm hàng`, `Chi nhánh`, `Tồn kho & hạn dùng`, `Việc ưu tiên`, `Thông tin báo cáo`), 4 biểu đồ gốc chỉnh sửa được, ngày Excel thực, số VND numeric, phần trăm dạng tỷ lệ thập phân, mã SP số `0` đầu dạng text, chống formula injection, ô trống cho dữ liệu thiếu (không thay bằng `0`), tổng biên lãi dùng tỷ số tổng, `Không cộng dồn` cho cột số đơn theo SP/nhóm.

## Kết quả đo trước / sau & Kiểm chứng

### Cục bộ (`http://127.0.0.1:3000`, `next start`, `admin`, `1440×900`)

| Chỉ số | Trước tối ưu | Sau tối ưu | Ghi chú |
| --- | ---: | ---: | --- |
| Hiện KPI khi mở lạnh | `2.941 ms` | `1.432 ms` | Giảm `51%` (`2,1×` nhanh hơn) |
| Hiện biểu đồ chính khi mở lạnh | `2.968 ms` | `1.440 ms` | Giảm `51%` |
| Tổng request API + `_rsc` khi mở lạnh | `40` | `15` (`0` `_rsc`) | Giảm `62,5%` |
| Request khi chỉnh bộ lọc nháp (trước bấm Áp dụng) | Gọi ngay | `0` | Có banner báo chưa áp dụng |
| Thời gian bấm **Áp dụng** đổi kỳ (`30N → 90N`) | `3.505–3.841 ms` | `287 ms` (`0` `_rsc`) | Nhanh hơn `12×` |
| Tạo tệp Excel quản trị (`export.xlsx` API / toàn luồng modal) | `3.415 ms` (2 sheet phẳng, `4,5 KB`) | `399 ms` API / `1.802 ms` tổng (`63 KB`, 8 sheet, 4 chart) | Đối soát khớp `100%` từng đồng |
| Tràn ngang responsive (`1440 / 768 / 375 px`) | Chưa chuẩn hóa | `0 px` cả 3 khung hình | Drawer mobile đóng bằng `Escape` |

### Kiểm chứng thực tế bằng Microsoft Excel COM & Public HTTPS (`https://retail.ducnamdev.site`)

- **Kiểm thử tự động:** Backend `pytest` **14/14 PASS** (`test_executive_dashboard_excel.py` 4/4, `test_report_46_xlsx_and_types.py` 2/2, `test_multi_branch_reports_and_ai_trend_v5.py` 3/3, `test_business_advisor_and_lots.py` 5/5); Frontend `npm run test:unit` **145/145 PASS**, `typecheck` `0`, `lint` `0`, `next build` `35/35` routes PASS.
- **Public HTTPS (`https://retail.ducnamdev.site`, ngày 15/12/2026):** `/login` `200`, `/dashboard` & `/advisor` khi chưa đăng nhập đều chuyển về `/login`; đăng nhập thành công (`0` lỗi console, `0` lỗi API), mở lạnh Dashboard `3.750 ms` (`11` request qua Cloudflare Tunnel), chỉnh nháp `0` request, áp dụng lọc 90 ngày `3.412 ms` (`0` `_rsc`), xuất trực tiếp workbook `bao-cao-tong-quan-quan-tri-20261215.xlsx` (`62.207 B`) và đăng xuất về `/login`.
- **Mở trực tiếp bằng Microsoft Excel (`Excel.Application` COM) & đọc PDF xuất từ Excel:** Cả 3 file (`dashboard_after_export.xlsx`, `fixture_edge_cases_executive.xlsx`, `public_retail_executive_export.xlsx`) đều mở sạch không cảnh báo sửa file, **`0` lỗi công thức**, **`0` ô `####`**, đủ `4` biểu đồ gốc, và khớp `100%` với Dashboard 90 ngày (`609.605.600 ₫`, `5.502` đơn, `24.164` sản lượng, AOV `110.797 ₫`, Lãi gộp `149.570.900 ₫`, Biên lãi gộp `24,5%`).

## Rollback nhanh cho Đợt 2

Trên `server-pc`, chạy lại Compose với 2 tệp trong `C:\Deploy\retail-decision-ai\current-release.20261215-b5118b69.json` (`--no-deps --no-build --pull never --force-recreate api web`) — cả 2 image cũ `retail-api:20261215-b5118b69` và `retail-web:20261215-b5118b69` đều được giữ nguyên trên máy chủ.

---

# Đợt triển khai 3 ngày 15/12/2026: Không gian Quản lý Cửa hàng, Chuẩn hóa Chốt sổ/Đề xuất & Kênh Trao đổi Nội bộ (`/messages`)

Trạng thái: `DEPLOYED_AND_PUBLIC_VERIFIED` · `LOCAL_4_SESSION_E2E_VERIFIED` (chưa tự `git push` theo quy tắc dự án).

- **Đích triển khai:** `https://retail.ducnamdev.site`
- **Release đang phục vụ:** `20261215-525af821` (bản trước giữ nguyên để rollback: `20261215-c4ef81c1`)
- **Source archive sạch:** `D:\RetailReleases\20261215-525af821\retail-decision-ai-source.zip` (`1.342` tệp, `72.261.041` byte, SHA-256 `525af821081de60dd9942a357ebaa7f2b4788e8362af8dec5cc8a7adee48c83e`, quét secret `0` phát hiện)
- **Sao lưu PostgreSQL trước migration `20261217_0049`:**
  - Tệp trên `server-pc`: `C:\ProgramData\RetailDecisionAI\backups\retail_decision_ai_pre_0049_20261215.dump`
  - Dung lượng: `6.082.809` byte, SHA-256 `591a46c0e29743966b413c4e912511de84cac16cdebdbe4e38de8df27dd33190`, `pg_restore --list` xác minh đọc được `2.535` mục TOC.
- **Docker images:**
  - `retail-api:20261215-525af821` (`retail_ai_api`, ID `74004fbc0534`, healthy; đã xác minh `Pillow==11.1.0`, `python-multipart==0.0.20`, `XlsxWriter==3.2.2`, Alembic `20261217_0049 (head)`)
  - `retail-web:20261215-525af821` (`retail_ai_web`, ID `15f63c140d32`, healthy)
- **Lưu trữ tệp đính kèm bền vững & sao lưu:**
  - `MESSAGING_STORAGE_DIR=/app/data/messaging` nằm trên Docker volume `infra_retail_deploy_data` (`drwxr-xr-x appusr:appgrp`), tồn tại qua deploy/restart, tách ngoài thư mục public web và đã được tích hợp vào bộ sao lưu `audit/backup.py`.
- **Con trỏ triển khai trên `server-pc`:** `C:\Deploy\retail-decision-ai\current-release.json` (bản sao lưu trước đó tại `C:\Deploy\retail-decision-ai\current-release.20261215-c4ef81c1.json`).
- **Bảo toàn hạ tầng & dịch vụ ngoài phạm vi:** Không đụng `retail_ai_postgres` (ID `ca6302192399`, started `2026-12-11T07:31:11Z`), `retail_ai_named_cloudflared` (ID `52f9638aab0d`, started `2026-12-14T13:07:26Z`), `tp-9router` (ID `1f5daac0b2c0`, started `2026-12-11T07:31:12Z`) và 9router cục bộ cổng `20128` (`HTTP 200`); không sửa dữ liệu kinh doanh hay mật khẩu tài khoản production.

## Phạm vi thay đổi chính (Đợt 3)

1. **Không gian làm việc thích ứng vai trò trên `/dashboard` & chuẩn hóa `/branch-ops`:**
   - Endpoint `GET /api/v1/branch-ops/manager-workspace` + `POST /api/v1/branch-ops/requests/{id}/execution`, migration PostgreSQL `20261217_0049` (thêm `branch_daily_closing_events`, mở rộng phạm vi chốt sổ `REVENUE_DECLARATION_ONLY`/`POS_PAYMENT_BREAKDOWN_REFERENCE`, bổ sung đề xuất `EXPIRY_DAMAGE_HANDLING` và vòng đời tách bạch phê duyệt vs thực hiện `execution_status`, chặn tự đối soát chốt sổ & tự phê duyệt đề xuất, bất biến phiếu đã `VERIFIED`, không tự thay đổi `stock_balances` khi duyệt).
   - Chủ doanh nghiệp thấy khối **Tình hình vận hành từng cửa hàng hôm nay** có nút `Nhắn quản lý` và `Xem vận hành`; Quản lý cửa hàng thấy ngay cửa hàng phụ trách (không fallback toàn chuỗi nếu chưa gán cửa hàng) kèm 4 thao tác nhanh (`Chốt sổ`, `Tạo đề xuất`, `Nhắn chủ doanh nghiệp`, `Xuất báo cáo`), `Việc cần làm hôm nay`, `Tồn kho & Hạn dùng` (ghi rõ ngày mốc riêng biệt với kỳ doanh thu) và `Đề xuất & Trao đổi gần đây`; Nhân viên chỉ thấy tác vụ theo quyền, ẩn sạch giá vốn/lãi gộp và `0` lỗi `403`.
2. **Kênh Trao đổi Nội bộ (`/messages` & `/api/v1/messages/*`):**
   - Bổ sung 9 bảng PostgreSQL (`msg_*`), 3 quyền RBAC (`messages:use`, `messages:manage_groups`, `messages:broadcast`), 5 loại hội thoại (`DIRECT`, `STORE_GROUP`, `EXEC_GROUP`, `WORK_THREAD`, `ANNOUNCEMENT` kèm theo dõi xác nhận đã đọc ACK).
   - Luồng SSE dùng chung một kết nối toàn phiên (`/api/v1/messages/stream` qua cookie `HttpOnly`, cursor PostgreSQL, kiểm chứng lại phiên sống & quyền thành viên ngay trên stream đang mở), chống trùng `client_message_id`, giữ vị trí cuộn, bản nháp theo tài khoản/hội thoại, an toàn bộ gõ tiếng Việt (`Enter`/`Shift+Enter`).
   - Ảnh & tệp đính kèm an toàn (`JPG/PNG/WebP/PDF/XLSX/CSV/DOCX`, `10 MB`/tệp, `5` tệp / `25 MB`/lượt, kiểm magic bytes + Pillow `<= 25MP`, xóa EXIF, thumbnail `480px`, chặn `415` SVG/HTML/thực thi, tải có kiểm quyền tức thì `403` khi bị gỡ khỏi nhóm, dọn tệp mồ côi an toàn).
   - Thẻ nghiệp vụ kiểm quyền trực tiếp (`PRODUCT`, `INVENTORY_LOT`, `BRANCH_REQUEST`, `DAILY_CLOSING`, `REPORT_EXPORT`, `ALERT_TASK`, chặn rò rỉ kể cả khi chuyển tiếp), gửi báo cáo Excel vào hội thoại, tạo việc/đề xuất từ tin nhắn, thông báo `SYSTEM_EVENT` phát đúng 1 lần sau khi DB commit, và Trợ lý AI tùy chọn theo yêu cầu (tóm tắt / trích việc / soạn nháp / giải thích thẻ).

## Kiểm thử & Xác minh thực tế (Đợt 3)

- **Backend `pytest`:** `test_branch_workspace_and_messaging.py` & `test_branch_rbac_isolation_v5.py` (**4/4 PASS**), `test_auth_contract_and_guards.py` & `test_ops_39_observability_readiness_and_packaging.py` (**11/11 PASS**), `test_audit_67_central_privacy_backup_restore.py` (**3/3 PASS**); `scripts/ops_security_scan.py` (**PASSED**, 1.342 tệp, `0` bí mật).
- **Frontend (`apps/web`):** `npm run test:unit` (**146/146 PASS**), `typecheck` (**0 lỗi**), `lint` (**0 lỗi, 0 cảnh báo**), `next build` (**38/38 routes PASS**).
- **Trình duyệt thật cục bộ 4 phiên cô lập (`http://127.0.0.1:3000`, `qa_owner_live`, `qa_bm_a_live`, `qa_bm_b_live`, `qa_staff_a_live`):** **13/13 hạng mục PASS**, SSE truyền giữa 2 phiên trong `313 ms`, tải ảnh/lightbox/chặn SVG `415`, reply/reaction/pin/edit/recall/search/thẻ nghiệp vụ, mất mạng & nối lại chống trùng, cô lập A↔B & gỡ thành viên `403`, thông báo sau commit đúng 1 lần, `0 px` tràn ngang qua `1440/768/375 px`, `0` lỗi `5xx` và đã dọn sạch dữ liệu QA.
- **Public HTTPS (`https://retail.ducnamdev.site`):** **9/9 hạng mục PASS** — HTTPS `/login` (`200`), chuyển hướng bảo vệ `/dashboard` & `/messages` khi chưa đăng nhập, đăng nhập thành công (`0` lỗi `5xx`), bảng **Tình hình vận hành từng cửa hàng hôm nay** trên `/dashboard`, `/branch-ops` hoạt động, `/messages` kết nối SSE (`Trực tuyến` trong `2.731 ms`) và tự nối lại sạch sau mô phỏng mất mạng qua Cloudflare Named Tunnel, `0 px` tràn ngang desktop `1440` & mobile `375`, đăng xuất sạch.
- **Giới hạn ghi nhận trung thực trên bản public:** Cơ sở dữ liệu production hiện mới có duy nhất 1 tài khoản `admin` hoạt động (chưa tạo tài khoản `branch_manager`/`branch_staff` thật) và `stock_balances = 0`, `inventory_lots = 0`; do đó kiểm thử đa phiên 4 vai trò + tải ảnh/chuyển tiếp chéo chi nhánh đã xác minh đầy đủ ở môi trường cục bộ cô lập, còn trên bản public chỉ xác minh an toàn không phát sinh tin nhắn giả tới người dùng thật.

## Rollback nhanh cho Đợt 3

Trên `server-pc`:
1. Nếu cần lùi ứng dụng về bản trước: chạy `docker exec retail_ai_api python -m alembic downgrade 20261216_0048` (đã kiểm chứng roundtrip downgrade/upgrade trong pytest), sau đó chạy lại Compose với 2 tệp trong `C:\Deploy\retail-decision-ai\current-release.20261215-c4ef81c1.json` (`--no-deps --no-build --pull never --force-recreate api web`).
2. Nếu cần khôi phục toàn bộ CSDL trước migration: sử dụng bản dump đã xác minh `C:\ProgramData\RetailDecisionAI\backups\retail_decision_ai_pre_0049_20261215.dump`.

---

## Cập nhật giao diện Sidebar (Release `20261215-fa88f6a4`)

- **Web image mới:** `retail-web:20261215-fa88f6a4` (`retail_ai_web` ID `f46ce843e0de`, healthy), giữ nguyên `retail-api:20261215-525af821`, PostgreSQL, named tunnel và `tp-9router`.
- **Archive sạch:** `D:\RetailReleases\20261215-fa88f6a4\retail-decision-ai-source.zip` (`1.344` tệp, SHA-256 `fa88f6a49e18a398dc99686875573e13356e9a481e7cc82dd293c0e05c4bc2b7`, `0` bí mật).
- **Thay đổi:** Thiết kế lại phân cấp 3 tầng cho thanh sidebar (neo `Tổng quan` đầu trang không lặp tiêu đề nhóm, nhóm cấp 1 in hoa sắc độ dịu có đường phân tách rõ, mục cấp 2 nổi bật, tab con cấp 3 thụt lề theo đường trục kèm điểm tròn nổi bật), cố định **Trao đổi nội bộ** ở cuối sidebar (khối *Kết nối nội bộ* sắc teal), và bổ sung hiệu ứng CSS Grid Accordion (`grid-template-rows` + `opacity` + trượt nhẹ + hiện dần `24 ms` + xoay mũi tên, tôn trọng `prefers-reduced-motion`) cho cả nhóm cấp 1 và tab con của **Cố vấn kinh doanh**.
- **Xác minh trực tiếp trên `https://retail.ducnamdev.site`:** HTTPS `/login` `200`, bảo vệ `/dashboard`, `/messages` neo dưới `<nav>` (`729 >= 702 px`), hiệu ứng mở/đóng tab con `158 → 0 → 158 px` (`grid-template-rows, opacity`), `0 px` tràn ngang. Rollback về `20261215-525af821` lưu tại `C:\Deploy\retail-decision-ai\current-release.20261215-525af821.json`.
