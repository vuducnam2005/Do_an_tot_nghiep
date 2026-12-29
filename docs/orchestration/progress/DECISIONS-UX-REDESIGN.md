# Tiến độ thiết kế lại UX/UI — Hỗ trợ quyết định (`/decisions`)

- **Ngày thực hiện:** 2026-12-19
- **Trạng thái tổng thể:** `COMPLETED` (Đã hoàn thành Backend, Frontend, kiểm thử tự động, kiểm thử trình duyệt thật trên desktop & mobile, chụp đầy đủ bằng chứng BEFORE/AFTER và cập nhật chạy thực tế cục bộ).
- **Phạm vi:** Tái cấu trúc hoàn chỉnh màn hình Hỗ trợ quyết định (`apps/web/src/components/decisions/`, `apps/web/src/components/alerts/alerts-view.tsx`, `apps/web/src/app/(protected)/decisions/page.tsx`) và mở rộng tương thích ngược API `/api/v1/recommendations/overview`, `/api/v1/decisions/workspace`, giữ nguyên toàn bộ kiểm soát phân quyền, audit, đề xuất, phê duyệt, công việc và theo dõi kết quả.
- **Bảo vệ hạ tầng:** Giữ nguyên tiến trình `9router` tại `http://localhost:20128/`, không thay đổi dữ liệu bán hàng/tồn kho/giá thực tế, không đặt lại mật khẩu quản trị, dùng schema cô lập trên `TEST_DATABASE_URL` (`sales_test_d500a2026121901a` — đã teardown sạch sau kiểm thử).

---

## 1. Khảo sát hiện trạng & Bằng chứng trước khi sửa (`DONE`)

### Phát hiện từ mã nguồn & dữ liệu thực tế
- Tuyến thực tế đang dùng: `apps/web/src/app/(protected)/decisions/page.tsx` (trong route group `(protected)`).
- Dữ liệu live cục bộ (`student_retail_v2_1`): 4.833 sản phẩm có tồn kho theo sổ kho chi nhánh (5 cơ sở Hà Nội + Kho trung tâm), 0 lô hạn dùng (`inventory_lots = 0`), 0 giao dịch bán trong kỳ hiện hành (`status = EMPTY`), 1 công việc vận hành.
- Toàn bộ 4.833 mặt hàng trước đây bị trả thẳng trong 1 response JSON của `GET /api/v1/recommendations/overview` (không có `limit`) và bị gắn nhãn `SLOW_MOVING_HIGH_STOCK` dù kỳ hiện tại chưa có giao dịch bán.
- Backend `GET /api/v1/recommendations/overview` đã hỗ trợ `location_id` nhưng Frontend chưa có bộ lọc chi nhánh và chưa liên kết hai chiều giữa cảnh báo mặt hàng với đề xuất quyết định đang mở.
- Các liên kết từ trang khác trỏ về `/decisions` được bảo toàn 100%: `/decisions`, `?tab=alerts`, `?tab=anomalies&event_id=...`, `?tab=inbox&alert_id=...&source_domain=...`, `?tab=inbox&subtab=tasks&task_id=...&location_id=...`, `?tab=proposals&proposal_id=...`, `?tab=outcomes&proposal_id=...`.

### Nhược điểm ghi nhận trực tiếp trên trình duyệt (ảnh `before/`)
Lưu tại `docs/orchestration/evidence/decisions_ux_redesign/before/` (`01-desktop-alerts-top.png` .. `10-mobile-proposals.png`):
1. **Thiếu điểm bắt đầu rõ ràng:** 4 thẻ KPI cũ không lọc được danh sách; *Tổng tồn kho* cộng gộp nhiều đơn vị không đồng nhất (`hộp`/`chai`/`lốc`/`gói`/`túi`) và chiếm chỗ nổi bật hơn công việc cấp bách / chờ phê duyệt.
2. **Quá nhiều phân mục ngang hàng & nặng trên mobile:** 5 tab ngang hàng + bộ lọc mở rộng kín màn hình `375×812`.
3. **Bảng 8 cột dày đặc, thiếu hàng đợi Ưu tiên xử lý:** Chen 4 nút mỗi dòng, dễ tạo trùng đề xuất cho cảnh báo đã có đề xuất chờ duyệt.
4. **Dễ nhầm “Đã xem” với “Đã xử lý”:** Nút `Đánh dấu đã xem` đặt ngang hàng hành động chính và chuỗi gợi ý gây hiểu nhầm tiến trình duyệt.
5. **Câu chữ kỹ thuật lọt lên giao diện:** `Cửa sổ so sánh`, `Ngày mốc kỳ`, `Cửa sổ căn cứ`, `decision-rank-v1.0`, `snap_*`, `PENDING_APPROVAL`, `PARTIAL_WINDOW_OBSERVED`, `CAUSAL-64`.
6. **Thiếu biểu đồ giải thích quyết định:** Chưa có biểu đồ tồn kho theo từng đơn vị, chưa có diễn biến bán hàng đối chiếu 2 kỳ hiển thị đúng ngày thiếu dữ liệu, chưa có biểu đồ so sánh trước–sau.
7. **Lỗi cắt thanh tab phụ của `AlertsView` (`06-desktop-inbox.png`):** Chữ `Quy tắc & kênh nhận` bị che cạnh bộ chọn `Chi nhánh:`.

---

## 2. Những thay đổi đã triển khai (`DONE`)

### A. Backend FastAPI (`/api/v1` — tương thích ngược 100%)
- `services/api/app/modules/recommendations/schemas.py`: Bổ sung `DecisionLocationOption`, `DecisionDailyTrendPoint`, `ProductBranchStockItem`, `LinkedDecisionProposalBrief`, `ExpiringLotDecisionItem`, `DecisionExpiryContext`, `DecisionProfitabilityContext`, `DecisionWorkSummary`, `RecommendedActionType`, và các trường mở rộng tương thích ngược trên `ProductDecisionAlertItem` / `RecommendationsOverviewResponse` (giữ nguyên hợp đồng `applied_filters`).
- `services/api/app/modules/recommendations/repository.py`: Lọc bỏ chi nhánh `ARCHIVED`; tổng hợp tồn kho chi tiết từng chi nhánh & gợi ý nguồn điều chuyển nội bộ; liên kết hai chiều cảnh báo mặt hàng với `DecisionProposal` đang mở theo đúng phạm vi quyền/chi nhánh; đọc dữ liệu lô sắp hết hạn thực tế từ `inventory_lots` (trả trung thực `has_lot_data=false` khi chưa có dữ liệu lô); tính `work_summary` đã chống đếm trùng (không cộng đôi cảnh báo đã có đề xuất hoặc đề xuất đã duyệt có công việc liên kết).
- `services/api/app/modules/recommendations/service.py` & `router.py`: Hỗ trợ `limit` phân trang sau khi tính tổng hợp chính xác; kiểm tra `can_view_cost` từ RBAC để ẩn giá vốn/biên lợi nhuận gộp với tài khoản không có quyền `finance:view_cost`; kiểm tra `has_sales_in_period` để không gắn nhãn bán chậm sai khi kỳ chưa phát sinh giao dịch; sinh chuỗi ngày đối chiếu 2 kỳ thực tế và gợi ý hành động cụ thể.
- `services/api/app/modules/recommendations/decision_schemas.py`, `decision_router.py`, `decision_service.py`: Hỗ trợ lọc `location_id` trên `GET /api/v1/decisions/workspace` kèm kiểm tra `assert_location_id_permitted`; bổ sung ngữ cảnh hiển thị bằng tên (`linked_scenario_name`, `linked_target_title`, `linked_task_title`, `source_alert_target_key`, `execution_status`); chuẩn hóa câu chữ tiếng Việt hiển thị (giữ nguyên mã trường hợp đồng `causal_design_status == "DEFERRED_TO_CAUSAL_64"`).
- `services/api/tests/recommendations/test_decisions_ux_redesign.py`: Kiểm thử tích hợp PostgreSQL thật cho RBAC chi nhánh/giá vốn, chống đếm trùng, liên kết cảnh báo↔đề xuất, phân trang `limit`, lô sắp hết hạn và từ chối truy cập chéo chi nhánh.

### B. Frontend Next.js (`/decisions`)
- `apps/web/src/components/decisions/decisions-view.tsx`:
  - **Phần đầu trang điều hành:** Tiêu đề `Hỗ trợ quyết định`, mô tả ngắn, phạm vi chi nhánh theo quyền, thời gian cập nhật, nút `Làm mới`, lối tắt `Nhập hàng`, `Thử phương án`, `Lập đề xuất`.
  - **4 thẻ KPI công việc bấm lọc được (đã chống đếm trùng):** `Cần ưu tiên`, `Chờ phê duyệt`, `Đang thực hiện`, `Đã hoàn tất trong kỳ` có trạng thái `Đang lọc` và bấm lại để trở về toàn bộ.
  - **3 khu vực điều hướng tiến trình:** `1. Cần xử lý` (`Ưu tiên & Tồn kho`, `Biến động bất thường`, `Hộp thư cảnh báo`), `2. Đang thực hiện` (`Đề xuất & Phê duyệt` kèm huy hiệu nổi bật `Chờ phê duyệt`, `Công việc vận hành`), `3. Kết quả` (`Theo dõi kết quả`). Toàn bộ trạng thái đồng bộ URL (`router.push`/`replace`), bảo toàn tương thích mọi deep-link cũ và nút Back/Forward.
  - **Bộ lọc gọn + “Bộ lọc thêm” + chip lọc đang áp dụng:** `Khoảng thời gian` (7/14/30 ngày), `Chi nhánh` theo quyền (tự hủy state cũ khi đổi chi nhánh để tránh lộ dữ liệu chéo), `Tìm sản phẩm hoặc mã hàng` (debounce 300ms), `Bộ lọc thêm` (`Tính đến ngày`, `Danh mục`), và panel bộ lọc thu gọn trên mobile.
  - **Nhóm vấn đề kinh doanh có đếm số:** `Tất cả`, `Cần bổ sung hàng`, `Bán chậm`, `Sắp hết hạn` (chỉ hiển thị lô khi `has_lot_data=true`, báo rõ khi chưa có dữ liệu lô), `Hiệu quả kinh doanh giảm` (biên lợi nhuận gộp ước tính theo quyền giá vốn, ghi rõ không phải lợi nhuận ròng), `Thiếu dữ liệu đánh giá`, `Biến động cần kiểm tra`.
  - **Khu vực trọng tâm “Ưu tiên xử lý”:** Top 4 thẻ ưu tiên cao nhất với thứ tự, mức ưu tiên, chi nhánh, câu tóm tắt tình huống, số liệu có đơn vị rõ ràng, đề nghị hành động cụ thể, liên kết đề xuất/người phụ trách/hạn xử lý, tách riêng trạng thái `Đã xem`/`Chưa xem` với tiến độ duyệt, và nút hành động cụ thể theo ngữ cảnh.
  - **Bảng đầy đủ gọn 6 cột trên desktop & thẻ dễ chạm trên mobile** có sắp xếp (`Ưu tiên cao nhất`, `Tồn kho thấp nhất`, `Số ngày đủ bán ít nhất`, `Bán nhiều nhất`, `Tên A–Z`) và phân trang `Xem thêm sản phẩm`.
- `apps/web/src/components/decisions/decision-charts.tsx`: 3 biểu đồ Recharts phục vụ quyết định:
  - **Tồn kho so với ngưỡng bổ sung:** Thanh ngang tách riêng từng nhóm đơn vị (`hộp`, `chai`, `gói`, `lốc`, `túi`...), tuyệt đối không cộng gộp đơn vị khác nhau; bấm thanh mở thẳng drawer căn cứ.
  - **Diễn biến bán hàng 2 kỳ:** Biểu đồ đường chọn `Doanh thu (₫)` / `Số lượng bán`, giữ khoảng trống `null` cho ngày thiếu giao dịch thay vì tự điền 0, có hộp số liệu tóm tắt đọc được không cần hover.
  - **Kết quả trước và sau áp dụng:** Biểu đồ cột đôi chọn `Doanh thu (₫)` / `Số đơn` / `Số lượng`, hiển thị ngày duyệt, số ngày đánh giá, mức tuân thủ và ghi chú trung thực không kết luận nhân quả.
- `apps/web/src/components/decisions/decision-drawers.tsx`, `decision-proposals-tab.tsx`, `decision-outcomes-tab.tsx`:
  - Drawer `AlertEvidenceDrawer` (căn cứ số liệu, tồn kho từng chi nhánh, tách biệt rõ khung `Tiến độ đề xuất & xử lý` với `Trạng thái đọc cảnh báo`).
  - Drawer `ProposalCreateDrawer` (tự điền từ cảnh báo, cảnh báo chống tạo trùng nếu đã có đề xuất đang mở, chọn người phụ trách bằng tên có ô tìm kiếm, gom tùy chọn nâng cao vào vùng mở rộng).
  - Chi tiết đề xuất 6 mục đúng thứ tự nghiệp vụ + dòng thời gian dọc (`Lịch sử xử lý`) chỉ ghi các sự kiện thực tế đã xảy ra.
  - Tự động chọn quyết định đã phê duyệt có kết quả khi mở tab `3. Kết quả`.
- `apps/web/src/components/alerts/alerts-view.tsx`: Sửa layout thanh sub-tab xuống dòng gọn (`flex-wrap`), hỗ trợ `defaultSubtab` & `externalLocationId`, hết hẳn lỗi cắt chữ `Quy tắc & kênh nhận`.
- `apps/web/src/components/decisions/decision-helpers.ts`, `apps/web/src/types/recommendations.ts`, `apps/web/src/types/decisions-governance.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/app/(protected)/decisions/page.tsx`, `apps/web/tests/unit/decision-helpers.test.mjs`.

---

## 3. Kết quả kiểm thử sau lần chỉnh sửa cuối cùng

| Hạng mục kiểm thử | Lệnh đã chạy | Kết quả |
|---|---|---|
| Backend Recommendations & Governance `pytest` | `pytest -v tests/recommendations/test_decisions_ux_redesign.py tests/recommendations/test_decision_50_approval_and_outcomes.py` (với `TEST_DATABASE_URL`) | **PASS (4/4)** |
| Frontend Unit Tests | `npm.cmd run test:unit` | **PASS (152/152)** |
| Frontend TypeScript Strict | `npm.cmd run typecheck` | **PASS (0 lỗi)** |
| Frontend ESLint | `npm.cmd run lint` | **PASS (0 lỗi; 7 warning có sẵn ở `website-admin/`, 0 warning ở file sửa)** |
| Frontend Production Build | `npm.cmd run build` | **PASS (47/47 routes)** |
| Trình duyệt thật Playwright (Desktop `1440×900`, Mobile `375×812`, RBAC, Error/Empty, Deep-link/Back-Forward) | `playwright-cli run-code --filename ...\audit_after.js` trên bản `next start` cô lập (`127.0.0.1:13000` -> `127.0.0.1:18000`) | **PASS (25/25 tiêu chí, 0 console error, 0 failed API request, 0 tràn ngang mobile `375/375`)** |

### Ghi nhận minh bạch về kiểm thử legacy ngoài phạm vi
- Khi chạy rộng `pytest tests/recommendations`, có 6 bài test cũ fail từ thay đổi chưa commit có sẵn trước phiên làm việc này (4 bài trong `test_recommendations.py` gặp `NameError: name 'snapshot' is not defined` trong `services/api/app/modules/analytics/repository.py`; 2 bài trong `test_recommendations_postgres_integration.py` bị 403 `LOCATION_ACCESS_DENIED` ở bước setup `POST /api/v1/products` do thay đổi phân quyền chi nhánh trước đó). Giữ nguyên toàn bộ thay đổi sẵn có của workspace và không đụng vào hai file ngoài phạm vi này.

### Bằng chứng ảnh chụp AFTER (`docs/orchestration/evidence/decisions_ux_redesign/after/`)
- Desktop (`1440×900`): `01-desktop-overview-top.png`, `02-desktop-overview-full.png`, `03-desktop-expiring-lots.png`, `04-desktop-evidence-drawer.png`, `05-desktop-create-proposal-drawer.png`, `06-desktop-proposals.png`, `07-desktop-tasks.png`, `08-desktop-outcomes.png`, `09-desktop-inbox.png`.
- Mobile (`375×812`): `10-mobile-overview-top.png`, `11-mobile-overview-full.png`, `12-mobile-evidence-drawer.png`, `13-mobile-proposals.png`, `14-mobile-outcomes.png`.
- Tất cả ảnh đã được kiểm tra trực quan; trong quá trình đối chiếu đã phát hiện & sửa triệt để 4 lỗi hiển thị (`bg-navy` -> `bg-navy-900`, rút gọn nhãn nút hành động chống tràn, tự chọn quyết định đã duyệt ở tab Kết quả, định dạng `Ngày duyệt` & bỏ chữ `cửa sổ`/mã kỹ thuật) rồi build + chạy lại kiểm thử trình duyệt xác nhận sạch 100%.

---

## 4. Dọn dẹp & Trạng thái triển khai
- Đã tắt toàn bộ tiến trình QA tạm (`:18000`, `:13000`), chạy `teardown` xóa schema kiểm thử cô lập `sales_test_d500a2026121901a`, xóa thư mục tạm `.playwright-cli/`.
- Đã rebuild và khởi chạy lại sạch 2 container `retail_local_api` (`127.0.0.1:8000`, **healthy**, `/health` HTTP 200) và `retail_local_web` (`127.0.0.1:3000`, **healthy**, `/login` HTTP 200) trong stack `retail-local`, đồng thời giữ nguyên `retail_local_storefront`, `quality-hub-*` và `9router` (`http://localhost:20128/`, HTTP 200).
- **Triển khai công khai (`https://retail.ducnamdev.site` trên `server-pc` — release `20261219-decisions-ux-redesign`):**
  - Đã đóng gói & dựng image `retail-api:20261219-decisions-ux-redesign` (trên nền sạch `20261219-synthetic-150-4500` + chèn đúng 7 file `recommendations/` để tránh ảnh hưởng thay đổi chưa commit ở `products/models.py` trên máy phát triển) và `retail-web:20261219-decisions-ux-redesign`.
  - Đã cập nhật riêng 2 container `retail_ai_api` (`healthy`, `NanoCpus=1250000000`, `Init=true`) và `retail_ai_web` (`healthy`) trong project `infra`, cập nhật `C:\Deploy\retail-decision-ai\current-release.json`; giữ nguyên hoàn toàn `retail_ai_postgres`, `retail_ai_storefront` (`https://shop.ducnamdev.site/` HTTP 200), `retail_ai_named_cloudflared` và `tp-9router` (`127.0.0.1:20128` HTTP 200, `StartedAt` không đổi).
  - Xác minh HTTPS công khai trực tiếp: `https://retail.ducnamdev.site/login` (HTTP 200, 0 lỗi console), `/health` (HTTP 200), `/api/v1/auth/me` chưa đăng nhập (HTTP 401), `/dashboard` và `/decisions` chưa đăng nhập tự chuyển hướng về `https://retail.ducnamdev.site/login` trên trình duyệt thật. Xác minh luồng sau đăng nhập trực tiếp trên tên miền công khai chờ bạn đăng nhập bằng tài khoản quản trị hiện hành.
  - Chưa thực hiện `git push`.


---

## Cập nhật vòng 2 (2026-12-19 — Admin ban hành trực tiếp, nhấn mạnh Đề nghị hành động & ML/AI, tối ưu tốc độ và sửa lỗi treo tải toàn hệ thống)

### 1. Những cải tiến đã triển khai
1. **Admin / tài khoản có quyền phê duyệt (`decisions:approve`) không cần gửi chờ phê duyệt trung gian:**
   - Backend (`services/api/app/modules/recommendations/decision_schemas.py`, `decision_service.py`): bổ sung `approve_immediately` và `create_operational_task` cho `POST /api/v1/decisions/proposals`. Kiểm tra bắt buộc `"decisions:approve" in current_user.permissions` tại Backend (tài khoản không có quyền gửi `approve_immediately=True` bị từ chối `403`). Khi hợp lệ, hệ thống tạo quyết định thẳng ở trạng thái `APPROVED`, ghi đủ nhật ký audit (`CREATED`, `APPROVED`, `ACTION_EXECUTED`, central audit) và tùy chọn tạo luôn công việc vận hành.
   - Frontend (`decision-drawers.tsx`, `decisions-view.tsx`, `decision-proposals-tab.tsx`, `decision-helpers.ts`): tài khoản có quyền duyệt thấy tiêu đề **"Ban hành quyết định xử lý"**, chọn mặc định **"Ban hành & phê duyệt ngay (không qua bước chờ duyệt)"**, nút **"Ban hành & áp dụng ngay"** (và nút **"Ban hành quyết định" / "Ban hành nhập hàng" / "Triển khai giảm giá"**); tài khoản nhân viên / `branch_manager` không có quyền duyệt vẫn giữ nguyên quy trình 2 bước **"Gửi chờ phê duyệt"**.
2. **Làm nổi bật khối "Đề nghị hành động" và đưa Mô hình Học máy (ML) + Trợ lý AI lên vị trí trọng tâm:**
   - Trong mỗi thẻ `Ưu tiên xử lý` (`PriorityActionCard`), dòng `Đề nghị hành động` được nâng thành **khối nổi bật có màu theo mức độ ưu tiên, biểu tượng bóng đèn, nhãn nguồn gốc trung thực** (`Phân tích tồn kho & sức bán` / `Phân tích vòng quay tồn kho`, không gắn nhầm thành AI/ML) kèm giải thích định lượng từ số liệu thực tế.
   - Đưa khối **"Góc nhìn Mô hình Học máy (ML) & Trợ lý AI"** (2 cột song song: `Dự báo doanh thu bằng Học máy (ML)` kèm so sánh % với kỳ hiện tại + gợi ý điều hành, và `Tóm tắt & gợi ý từ Trợ lý AI` mở sẵn với 3 câu hỏi 1 chạm) lên ngay dưới phần `Ưu tiên xử lý`, trên bảng chi tiết.
3. **Tối ưu tốc độ & khắc phục triệt để lỗi "tải cực lâu nhưng bấm F5 lại vào được" trên toàn bộ Retail:**
   - **Backend SQL (`repository.py`):** thay các truy vấn ORM nặng (hydrate ~35.000 đối tượng `Product`, `StockBalance`, `InventoryLocationStock`, `SupplierProductTerm`) sang SQL column-tuple thuần + cache `_TABLE_EXISTS_TRUE_CACHE` cho `_has_table()`.
   - **Khắc phục lỗi đứt keep-alive / treo request (`compose.deploy.yml`, `compose.local.yml`, `server.ts`, `route.ts`, `client.ts`, `app-shell.tsx`):**
     - Tăng `uvicorn --timeout-keep-alive 65` (tránh uvicorn cắt kết nối nhàn rỗi sau 5 giây gây xung đột với pool `undici` của Node 24).
     - Forward `AbortSignal.any([request.signal, AbortSignal.timeout(...)])` tại Next.js BFF `/api/v1/[...path]` để hủy ngay truy vấn cũ khi đổi trang/tab + tự retry 1 lần (120ms) cho `GET` bị reset socket keep-alive cũ.
     - Bọc `getServerAuthState` trong React `cache()` (giảm một nửa số lần gọi `/api/v1/auth/me` mỗi lần SSR) kèm timeout 5s + 1 lần retry.
     - Bổ sung giới hạn timeout an toàn phía trình duyệt (`22s` thường / `95s` AI-export-import), tự động retry 1 lần với lỗi mạng tạm thời hoặc `502`/`503`/`504`, tự loại bỏ entry in-flight bị treo quá `15s`, và cache bộ nhớ tạm `15s` cho các `GET` đọc an toàn (tự động xóa ngay khi có thao tác ghi `POST`/`PUT`/`PATCH`/`DELETE`, khi đăng xuất/đổi doanh nghiệp hoặc khi bấm nút `Làm mới`).

### 2. Kiểm thử đã thực sự chạy & kết quả
- **Backend `pytest`:** `4 passed` (`test_decisions_ux_redesign.py` gồm kiểm thử `branch_manager` bị `403` khi gửi `approve_immediately=True` và `admin` tạo thẳng `APPROVED` + công việc vận hành + đủ audit events; `test_decision_50_approval_and_outcomes.py` 3/3 PASS).
- **Frontend Unit Tests (`decision-helpers`, `auth-bff`, `plain-language`):** `51/51 PASS`. (Lưu ý: chạy toàn bộ `npm run test:unit` có 1 lỗi sẵn từ chỉnh sửa song song không liên quan ở `product-helpers.test.mjs`, không đụng tới file đó.)
- **ESLint 9 file frontend đã sửa:** `0 errors, 0 warnings`.
- **Next.js production build & TypeScript:** biên dịch sạch thành công trong Docker image `retail-web:20261219-decisions-ux-perf-v2` (Compiled in `12.8s`, TypeScript check passed, 47/47 routes generated). (Trong cây làm việc laptop tạm thời có lỗi WIP của agent khác ở `apps/web/src/components/advisor/advisor-overview-tab.tsx` nên release production được đóng gói sạch theo dạng overlay từ bản chuẩn đã xác minh.)
- **Playwright Browser QA cô lập (`1440×900` và `375×812`):** `consoleErrors=[]`, `failedRequests=[]`, xác minh đầy đủ Admin ban hành trực tiếp -> `APPROVED`, `branch_manager` vẫn giữ 2 bước `Gửi chờ phê duyệt`, `viewer` ẩn toàn bộ nút ghi/giá vốn, Action Callout & ML/AI Spotlight hiển thị rõ, tự phục hồi sau 1 lỗi `503` tạm thời và hiển thị màn hình lỗi + nút `Thử lại` khi `503` kéo dài, Mobile `375px` không tràn ngang (`scrollWidth=375`).

### 3. Triển khai & đo tốc độ thực tế trên `server-pc` (`https://retail.ducnamdev.site`)
- Release đang chạy:
  - API: `retail-api:20261219-decisions-ux-perf-v2-merged` (gộp sạch bản `20261219-checkout-media-specs` mới nhất với 7 file `recommendations/*.py` và `--timeout-keep-alive 65`)
  - Web: `retail-web:20261219-decisions-ux-perf-v2`
  - Storefront: `retail-storefront:20261219-checkout-media-specs` (giữ nguyên không khởi động lại)
  - `tp-9router` & `retail_ai_postgres`: giữ nguyên không khởi động lại.
- **Kết quả đo tốc độ thực tế trực tiếp trong `retail_ai_api` (4.833 sản phẩm, 29.226 dòng tồn kho):**
  - `load_inventory_decision_context`: **2.382,5 ms → 683,1 ms (cold) / 198,3 ms (warm)** (nhanh hơn **12×**, giảm 91,7%).
  - `GET /api/v1/recommendations/overview?limit=100`: **2.001,3 ms → 978,2 ms (cold) / 763,3 ms (warm)** (nhanh hơn **2,6×**, giảm 61,9%).
  - `GET /api/v1/decisions/workspace`: **715,1 ms → 329,7 ms (cold) / 134,1 ms (warm)** (nhanh hơn **5,3×**, giảm 81,2%).
- **Xác minh HTTPS công khai (`https://retail.ducnamdev.site`):**
  - `/login`: HTTP `200`, tiêu đề `Đăng nhập | Bán Lẻ Thông Minh`, `0` lỗi console.
  - `/health`: HTTP `200`; `/api/v1/auth/me`: HTTP `401`.
  - `/dashboard` và `/decisions` khi chưa đăng nhập tự chuyển hướng về `/login`.
  - `https://shop.ducnamdev.site/`: HTTP `200`; `9router` tại `http://127.0.0.1:20128/` và `tp-9router` đều giữ nguyên hoạt động.
  - Chưa chạy kiểm tra sau đăng nhập bằng tài khoản admin trực tiếp trên môi trường production công khai (đã kiểm thử đầy đủ sau đăng nhập trên môi trường QA cô lập).
