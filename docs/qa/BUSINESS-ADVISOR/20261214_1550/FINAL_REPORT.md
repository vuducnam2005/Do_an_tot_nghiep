# Báo cáo Bàn giao `BUSINESS-ADVISOR` — Cố vấn kinh doanh trực quan (Run ID `20261214_1550`)

> **Trạng thái:** `READY_FOR_USER_REVIEW` · `LOCAL_PRODUCTION_VERIFIED` (`http://127.0.0.1:3000`) · `AI_LIVE_9ROUTER_VERIFIED` · chưa tự gán `USER_APPROVED`
> **Ngày hoàn thành:** 2026-12-14 · **Bảo toàn môi trường:** `9router :20128` nguyên vẹn `HTTP 200`, `admin` duy nhất hoạt động, `0` lô giả chèn vào CSDL chính, sao lưu trước migration tại `tmp/backups/retail_decision_ai_pre_0048_20261214.dump`.

---

## 1. Tóm tắt năng lực đã tái sử dụng & phần bổ sung mới

### Đã tái sử dụng và nâng cấp trực tiếp (không tạo engine trùng lặp)
- **Tầng phân tích & chỉ số V5:** Tái sử dụng trực tiếp dữ liệu bán hàng đa chi nhánh (`sales_orders` + Silver Parquet), hoàn trả khách hàng (`FINANCE-31`), quy tắc giá vốn/biên lợi nhuận (`products/profitability.py`, `CATALOG_REFERENCE_COST` vs `VERIFIED_LEDGER_WAC`, quyền `finance:view_cost`), điểm sức khỏe 6 trụ cột (`modules/health`, không tạo điểm tổng quát mới), sổ tồn kho `STOCK-28` (`StockBalance`, `StockLedgerEntry`) và luồng phê duyệt `DECISION-50` (`DecisionProposal` bản nháp `DRAFT`).
- **Tầng AI có kiểm chứng:** Tái sử dụng `EvidenceLedger`, `verify_grounded_assistant_output`, `llmops_service` (quota, trace, cache gắn tenant/quyền/chi nhánh/phiên chụp/vân tay lô tồn) và cổng `9router` tại server (`0` lượt LLM thụ động).
- **Cải tổ giao diện Phân tích (`/analytics`) & lối vào ngữ cảnh:** Thu gọn thanh tab cấp cao thành 3 tab chính (`Cố vấn kinh doanh`, `Sức khỏe doanh nghiệp`, `Đa chiều & kỳ`) + menu `Công cụ chuyên sâu…` (giữ nguyên toàn bộ 6 nhóm sidebar đã thu gọn và mọi deep link cũ); sửa lỗi rớt 3 dòng `/ 100 điểm` ở tab Sức khỏe; thêm lối vào gọn trên `/dashboard` giữ nguyên phạm vi bộ lọc và lối tắt `Lô & hạn dùng` trên `/inventory`.

### Đã bổ sung mới cho phần thực sự thiếu
1. **Theo dõi Lô hàng & Hạn sử dụng (Alembic `20261216_0048`):**
   - Thêm 2 bảng chuẩn hóa `inventory_lots` và `inventory_lot_movements` (`services/api/app/modules/inventory/lot_models.py`, `lot_schemas.py`, `lot_service.py`), nâng `EXPECTED_ALEMBIC_HEAD = "20261216_0048"`.
   - Phân nhóm hạn dùng loại trừ nhau theo múi giờ Việt Nam (`EXPIRED`, `EXPIRING_TODAY`, `EXPIRING_7D`, `EXPIRING_30D`, `HEALTHY`, `NO_EXPIRY`), phân biệt rõ số lô / mặt hàng / đơn vị tồn; cưỡng bức trần đối soát `SUM(lô) <= tồn hiện có` (phần chưa gắn nằm ở `Chưa gắn lô`, không nhân đôi tồn cũ).
   - Nối đối soát FEFO nguyên tử vào `_append_ledger_and_apply_balance` (`services/api/app/modules/inventory/service.py`) không trừ tồn hay giá vốn hai lần.
   - Luồng nhập liệu thực tế: form gắn từng lô + nhập hàng loạt CSV 2 bước (kiểm tra trước / xác nhận có `idempotency_key`), thao tác cách ly / kiểm tra / mở bán lại (chặn mở bán lô đã quá hạn), 5 routes `/api/v1/inventory/lots*`.
2. **Không gian Cố vấn kinh doanh 5 tab (`/analytics?tab=advisor` & 9 routes `/api/v1/advisor/*`):**
   - **Tab 1 — Tổng quan:** Tóm tắt kỳ thực tế (`25/10/2026 – 23/11/2026`), độ phủ danh mục, lãi gộp (theo quyền), tồn/hạn dùng theo ngày hiện tại (`14/12/2026`), sức khỏe doanh nghiệp và 5 việc ưu tiên.
   - **Tab 2 — Sức bán & xu hướng:** Xếp hạng toàn tập 120 mặt hàng (gồm mặt hàng 0 đơn, hết hàng, mới bán, ngừng kinh doanh) trước khi phân trang; cảnh báo đơn vị hỗn hợp (`MIXED_UNITS`), tỷ trọng doanh thu đối soát 100%, tỷ lệ đơn có sản phẩm đúng mẫu số (`>100%` tổng hợp tự nhiên trên đơn nhiều mặt hàng), so kỳ không sinh `Infinity`/`NaN`, xuất CSV UTF-8 BOM chống Formula Injection, và Ngăn kéo chi tiết mặt hàng.
   - **Tab 3 — Tồn kho & hạn dùng:** Báo trung thực `Chưa có thông tin hạn dùng` (`4.039` đơn vị chưa gắn lô) kèm nút nhập lô/CSV thật, tách mốc tồn hiện tại khỏi kỳ bán lịch sử.
   - **Tab 4 — Lãi gộp:** Tỷ số tổng `SUM(GP)/SUM(Rev_covered)` (`24,84%`), biến động điểm phần trăm (`+0,27 điểm %`), giữ `NULL` cho dòng thiếu giá vốn, biểu đồ thanh có dấu, công bố rõ KHÔNG phải lợi nhuận ròng, khóa cứng `403` + ẩn sạch với người thiếu quyền `finance:view_cost`.
   - **Tab 5 — Việc nên làm:** Bộ quy tắc `advisor-rules-v1.0` giải xung đột (không khuyên nhập thêm khi còn lô cận/quá hạn, không quy chụp bán chậm khi hết hàng, không tự sinh số lượng đặt khi thiếu điều khoản NCC, không gợi ý bán hàng quá hạn), chuyển đề xuất sang bản nháp `DecisionProposal` qua hộp xác nhận idempotent.
   - **Trợ lý AI ngữ cảnh:** Bật chủ động khi người dùng bấm, hỗ trợ câu hỏi tiếp nối, trích dẫn `[C1]..[C6]`, hậu kiểm số liệu, tự phát hiện stale khi đổi bộ lọc và vô hiệu hóa cache khi lô/tồn/quyền thay đổi.

---

## 2. Kết quả kiểm thử sau lần chỉnh sửa cuối

| Hạng mục kiểm thử | Lệnh thực thi | Kết quả thực tế |
| --- | --- | --- |
| **Migration 0048 roundtrip (cô lập)** | `alembic upgrade head -> downgrade 20261216_0047 -> upgrade head` | **PASS** (`UPGRADE_HEAD_OK`, `DOWNGRADE_0047_OK`, `REUPGRADE_HEAD_OK`) |
| **Backend Oracle suite (7 nhóm oracle)** | `pytest tests/test_business_advisor_and_lots.py -v` | **5 / 5 PASS** (`30,07s`, 0 fail, 0 skip) |
| **Backend Hồi quy mở rộng (8 bộ PG)** | `pytest` (advisor + `stock_28` + `finance_31` + profitability V5 + branch RBAC V5 + reports V5 + health V5 + `decision_50`) | **29 / 29 PASS** (`172,22s`, 0 fail, 0 skip) |
| **Web Unit Tests** | `npm.cmd run test:unit` (tại `apps/web`) | **144 / 144 PASS** (gồm `advisor-helpers.test.mjs` 6/6 và `plain-language.test.mjs` 0 chuỗi cấm) |
| **Web Lint & TypeScript** | `npm.cmd run lint` & `npm.cmd run typecheck` | **0 lỗi ESLint / 0 lỗi TypeScript** |
| **Web Production Build** | `npm.cmd run build` (Next.js 16 Turbopack) | **PASS — 33 / 33 routes** |
| **Trình duyệt thật & Responsive** | Antigravity Browser (`BROWSER_HOST_FACTS: http://127.0.0.1:3000`) | **PASS** — `0` console error, `0` page error, `0` HTTP >=400 ngoài ý muốn, `0px` tràn ngang trên `1440`, `1280`, `768`, `375`, zoom `200%`; tải CSV thật (`co_van_suc_ban_2026-12-14.csv`); kiểm Back/Forward; kiểm tài khoản `viewer` ẩn sạch giá vốn (`0` rò rỉ). |
| **AI Live qua `9router :20128`** | 2 lượt hỏi thật trên UI (`/api/v1/advisor/ai-explain`) | **PASS (2/2 HTTP 200)** — **`0` lượt thụ động** trước khi bấm hỏi và khi đổi bộ lọc; Lượt 1 kích hoạt hậu kiểm chặn 2 số lệch và hiển thị `Đã hậu kiểm an toàn` (5 trích dẫn); Lượt 2 đạt `Đã kiểm khớp số liệu` (3 trích dẫn khớp `206.799.600 ₫`, `1.863 đơn`, `4.039` tồn, `6` hết hàng, `34` sắp thiếu, `21` biên mỏng). |

---

## 3. Dữ liệu cần người dùng bổ sung thêm & giới hạn hiện hành

1. **Dữ liệu lô & hạn sử dụng trên CSDL chính đang bằng `0` (`4.039` đơn vị chưa gắn lô):** Chủ cửa hàng/quản lý có thể mở `/analytics?tab=advisor&advisor_tab=inventory` → bấm **`Nhập lô / hạn dùng`** (nhập từng lô hoặc dán/nhập CSV hàng loạt) để kích hoạt cảnh báo cận hạn 7/30 ngày và đối soát FEFO ngay trên dữ liệu thật.
2. **Điều khoản nhà cung cấp (`supplier_product_terms` = 0 bản ghi):** Do chưa có thời gian giao hàng và lượng đặt tối thiểu, Cố vấn chỉ gợi ý mức ưu tiên bổ sung và chủ động để trống số lượng đặt thay vì bịa số.
3. **Giá vốn trên dữ liệu lịch sử đang ở mức `Theo giá gốc tham chiếu` (`CATALOG_REFERENCE_COST`):** Chỉ số lãi gộp là lợi nhuận gộp trước chi phí vận hành/mặt bằng/nhân sự/thuế (không phải lợi nhuận ròng).
4. **Dữ liệu hiện hành vẫn là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`, kỳ dữ liệu bán hàng tới `23/11/2026`):** Chưa có nguồn doanh nghiệp thật (`REAL_DATA`) và chưa có định danh khách hàng để tính tỷ lệ mua lại cá nhân.
5. **Triển khai công khai ngoài local:** Phiên này không tự tạo tunnel hay hạ tầng đám mây mới; ứng dụng đã build production và chạy ổn định tại `http://127.0.0.1:3000` (API `127.0.0.1:8000`).

---

## 4. Danh mục hồ sơ trong lượt chạy `20261214_1550`

- [PLAN_AND_CAPABILITY_MATRIX.md](PLAN_AND_CAPABILITY_MATRIX.md)
- [METRIC_AND_DECISION_CONTRACTS.md](METRIC_AND_DECISION_CONTRACTS.md)
- [UI_BEFORE_AFTER.md](UI_BEFORE_AFTER.md)
- [TEST_RESULTS.json](TEST_RESULTS.json)
- Thư mục ảnh chụp đối chiếu `screenshots/` (5 ảnh BEFORE + 11 ảnh AFTER).
