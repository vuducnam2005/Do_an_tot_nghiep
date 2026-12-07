# Handover — ANALYTICS-32: Phân Tích Chuyên Sâu Và Drill-Down

- **Mã tác vụ:** `ANALYTICS-32` (Prompt 12/45 — Đợt C, Kế hoạch v4)
- **Ngày hoàn thành:** `2026-11-25` (Asia/Saigon)
- **Trạng thái bàn giao:** **`READY_FOR_REVIEW`** (chưa tự gán `USER_APPROVED`, không `git commit` / `git push`)
- **Phụ thuộc đã kiểm chứng:** `04 OVERVIEW-56`, `05 ORG-45`, `06 PRODUCT-57`, `11 QUALITY-42`

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Quản trị Quyền RBAC, Mục Tiêu Kinh Doanh & Bộ Lọc Lưu (`20261125_0014`):**
   - Bổ sung quyền `"analytics:manage_targets"` cho `admin` và `manager` (`analyst` & `viewer` chỉ đọc tiến độ chỉ tiêu; mọi tài khoản có `"analytics:view"` được lưu bộ lọc cá nhân và xem bộ lọc chia sẻ trong phạm vi đơn vị được cấp).
   - Triển khai bảng PostgreSQL `business_targets` (`btgt_...`, partial unique index `uq_business_targets_active_scope` chống trùng chỉ tiêu đang hoạt động trên cùng `(source_namespace, period_type, period_start, period_end, COALESCE(location_id, ''), COALESCE(category, ''))`) và `analytics_saved_views` (`avw_...`).
2. **Engine Phân Tích Chuyên Sâu Đa Chiều (`GET /api/v1/analytics/deep-dive`):**
   - **Mức gộp thời gian & Chống so sánh kỳ chưa trọn:** Hỗ trợ `grain = day | week | month | year` và `compare_mode = none | previous_period | same_period_last_year`. Mọi ô thời gian thiếu ngày lịch (`in_scope_days < expected_calendar_days`) được gắn `completeness_status = "PARTIAL_BUCKET"` và `bucket_comparison_status = "INCOMPLETE_CURRENT_BUCKET"` (`comparison_pct_change = None`), tuyệt đối không đem tháng/tuần/năm dở dang so phần trăm như kỳ trọn vẹn.
   - **Đối chiếu 100% & Chống đếm trùng đơn hàng:** Tổng doanh thu các nhóm danh mục, kênh bán và chi nhánh (`mapped_revenue_vnd + unmapped_revenue_vnd == total_revenue`) khớp 100% với tổng phạm vi; số đơn duy nhất luôn tính bằng tập `COUNT(DISTINCT order_id)` thay vì cộng gộp qua dòng sản phẩm/danh mục chồng lấn.
   - **Phân nhóm Pareto A/B/C – X/Y/Z có phiên bản (`abc-xyz-v1.0`):** Công khai ngưỡng chuẩn (`A ≤ 80%`, `B 80–95%`, `C > 95%`; `XYZ` tối thiểu `14` ngày lịch: `X` khi `CV ≤ 0,50` & `≥ 50%` ngày phát sinh đơn, `Y` khi `CV ≤ 1,00`, `Z` khi `CV > 1,00`), làm giàu tồn kho vận hành hiện tại khi người dùng có quyền xem tồn kho và giữ nguyên cảnh báo bắt buộc: *ngày không phát sinh đơn chỉ phản ánh 0 giao dịch bán ra, không tự suy diễn là hết hàng tồn kho*.
   - **Cầu nối Giá – Sản lượng – Cơ cấu mặt hàng khớp chính xác từng đồng (`ARITHMETIC_ACCOUNTING_BRIDGE`):** Phân rã Marshall-Edgeworth midpoint bằng `Decimal` cho mặt hàng tiếp diễn kết hợp mặt hàng mới và mặt hàng ngừng phát sinh, bảo đảm hằng đẳng thức số học `previous_revenue_vnd + volume_effect_vnd + price_effect_vnd + new_items_effect_vnd + dropped_items_effect_vnd == current_revenue_vnd` chính xác tới `1 VND`, kèm tuyên bố rõ đây là đối chiếu số học chứ không phải suy diễn nhân quả.
   - **Mùa vụ tuần, Phân rã cộng tính & Chuẩn lịch sử nội bộ:** Tính hồ sơ 7 thứ trong tuần (`seasonal_index`), chuỗi tách thành phần `actual = trend_7d + seasonal_dow + residual` và chuẩn đối chiếu nội bộ từ chính phân phối lịch sử của tập dữ liệu đang lọc (trung bình, trung vị, phân vị 75% ngày/mặt hàng và trung bình chi nhánh đã ánh xạ — không bịa chuẩn trung bình ngành bên ngoài).
3. **Giao Diện `/analytics` 5 Tab, Khoan Sâu `/sales` & Tích Hợp `/dashboard` (`D07`, `D08`, `D09`, `D20`):**
   - Nâng cấp `/analytics` thành không gian BI 5 tab tiếng Việt đời thường không chứa thuật ngữ kỹ thuật hay nhãn demo/giả lập, có dải lưu/áp dụng/xóa bộ lọc và liên kết khoan thẳng sang `/sales?q=...&date_from=...&date_to=...&channel=...`.
   - Đồng bộ `useSearchParams()` trên `sales-orders-panel.tsx` để mở thẳng tập đơn hàng khớp phạm vi phân tích.
   - Tích hợp thẻ **Tiến độ mục tiêu doanh thu (`D20`)**, thẻ **Giải thích chênh lệch doanh thu / Cấu trúc Pareto**, và hoàn thiện liên kết khoan sâu trên `TopProductsTable` (`D07`), `CategoryBreakdownCard` (`D08`), `BranchPerformanceCard` (`D09`) tại `/dashboard`.

---

## 2. Danh Sách Tệp Tạo Mới / Chỉnh Sửa

### Backend & Database
- `services/api/app/modules/auth/schemas.py`
- `services/api/app/core/errors.py`
- `services/api/app/modules/analytics/models.py` *(mới)*
- `services/api/app/modules/analytics/deep_schemas.py` *(mới)*
- `services/api/app/modules/analytics/deep_service.py` *(mới)*
- `services/api/app/modules/analytics/router.py`
- `services/api/migrations/env.py`
- `services/api/migrations/versions/20261125_0014_create_analytics_targets_and_saved_views.py` *(mới)*
- `services/api/tests/analytics/test_deep_analytics_unit.py` *(mới)*
- `services/api/tests/analytics/test_targets_and_saved_views_postgres.py` *(mới)*

### Frontend & Tests
- `apps/web/src/lib/auth/bff.ts`
- `apps/web/src/types/analytics-deep.ts` *(mới)*
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/app/analytics/page.tsx`
- `apps/web/src/components/analytics/analytics-view.tsx`
- `apps/web/src/components/sales/sales-orders-panel.tsx`
- `apps/web/src/app/dashboard/page.tsx`
- `apps/web/src/components/dashboard/dashboard-helpers.ts`
- `apps/web/src/components/dashboard/dashboard-target-variance-cards.tsx` *(mới)*
- `apps/web/src/components/dashboard/dashboard-view.tsx`
- `apps/web/src/components/dashboard/top-products-table.tsx`
- `apps/web/src/components/dashboard/category-breakdown-card.tsx`
- `apps/web/src/components/dashboard/branch-performance-card.tsx`
- `apps/web/tests/unit/auth-bff.test.mjs`
- `apps/web/tests/unit/plain-language.test.mjs`
- `apps/web/tests/unit/dashboard-helpers.test.mjs`

### Tài Liệu & Hồ Sơ Điều Phối
- `docs/DECISIONS.md`
- `docs/PROJECT_STATUS.md`
- `docs/orchestration/progress/ANALYTICS-32.md`
- `docs/orchestration/handovers/ANALYTICS-32.md`
- `docs/orchestration/evidence/ANALYTICS-32_RESULTS.json`
- `docs/orchestration/evidence/analytics_32/` (`browser_qa_report.json` + `7` ảnh PNG)
- `docs/orchestration/TASK_BOARD.md`
- `docs/orchestration/PROGRESS_SUMMARY.md`
- `docs/orchestration/PROMPT_CATALOG_V4.md`
- `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết Quả Kiểm Thử Thực Tế (Sau Lần Sửa Cuối Cùng)

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit_code = 0`)**
  - `[1/5]` Backend `pytest`: **`260 passed`** (`0` failed, `0` skipped)
  - `[2/5]` Web unit tests (`node --test`): **`58 passed`** (`0` failed)
  - `[3/5]` Frontend ESLint: **`0` errors, `0` warnings**
  - `[4/5]` Frontend TypeScript (`tsc --noEmit`): **`0` errors**
  - `[5/5]` Production `next build`: **`22/22` routes compiled & prerendered**
- **Real-Browser Playwright QA Cô Lập (`docs/orchestration/evidence/analytics_32/browser_qa_report.json`):** **PASS (`18/18` checks, `7` screenshots)**
  - Kiểm chứng cảnh báo tháng thiếu ngày (`Tháng 11/2026` `10/30 ngày — không so %`), đối chiếu khớp 100%, lưu & khôi phục bộ lọc chia sẻ, phân nhóm `abc-xyz-v1.0` & mặt hàng `0` đơn có tồn kho `25` (`không tự suy diễn là hết hàng tồn kho`), cầu nối Giá – Lượng khớp chính xác từng đồng + miễn trừ nhân quả, mùa vụ thứ & chuẩn nội bộ, tạo mục tiêu doanh thu thật, khoan thẳng `/analytics` -> `/sales?q=SP-NEW-05`, thẻ `D20` & `Giải thích chênh lệch doanh thu` trên `/dashboard`, responsive `0px` tràn ngang qua `1920`, `1440`, `1280`, `768`, `375`, `720`, RBAC `admin`/`analyst`/`viewer`, `0` từ cấm, `0` console/page/HTTP 5xx errors.
- **Canonical Runtime & Invariants:**
  - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`113` paths / `127` operations), `http://127.0.0.1:3000/login` (`200`), `http://127.0.0.1:3000/analytics` (`200`), `http://127.0.0.1:3000/dashboard` (`200`).
  - `retail_decision_ai` ở Alembic `20261125_0014`, `0` dòng test trong `business_targets`/`analytics_saved_views`, `42.936` đơn, `240` sản phẩm, `admin` hoạt động, `0` schema test còn sót ở `retail_decision_ai_test`, và nguyên vẹn `4/4` SHA-256 baseline Gold/model.

---

## 4. Giới Hạn Nghiệp Vụ & Bước Tiếp Theo Được Mở Khóa

- **Giới hạn trung thực:**
  - Chưa có bảng giao dịch xuất – nhập – tồn theo từng ngày lịch sử (`STOCK-28`), nên cột tồn kho trong bảng ABC/XYZ là ảnh chụp tồn kho vận hành hiện tại và không dùng để kết luận lịch sử hết hàng theo ngày.
  - Chưa có giá vốn theo lô/trả hàng (`FINANCE-31`), nên phân tích hiện tập trung vào doanh thu gộp hợp lệ, sản lượng, số đơn duy nhất và đơn giá bán thực tế bình quân.
  - Cầu nối Giá – Sản lượng – Cơ cấu mặt hàng là đối chiếu kế toán số học giữa hai kỳ, không thay thế mô hình kinh tế lượng/thử nghiệm nhân quả (`CAUSAL-64`).
- **Mở khóa bước tiếp theo trong lộ trình v4:**
  - **Prompt 13 — `REPORT-46`: Báo cáo Excel/PDF, mẫu và lịch sử** (phụ thuộc `09 JOBS-58`, `12 ANALYTICS-32` — cả hai đã `READY_FOR_REVIEW`).
  - Hoặc các nhánh song song đủ điều kiện: **Prompt 15 — `FORECAST-33A`** (`03`, `11`, `12`) và **Prompt 20 — `ASSISTANT-35`** (`03`, `12`).
