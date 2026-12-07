# Hồ Sơ Bàn Giao Nghiệm Thu — Prompt 32 (`MARKETING-62`: Khuyến mãi, chiến dịch và phân tích)

- **Mã công việc:** `MARKETING-62` (`32/45` trong lộ trình v4, Đợt H — Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Ngày hoàn tất kỹ thuật:** `2026-11-26`
- **Trạng thái bàn giao:** `READY_FOR_REVIEW` (tuyệt đối chưa gán `USER_APPROVED`, chưa chạy `git commit` / `git push`, chưa tự chạy sang `33 RECOMMEND-63`)
- **Mục kiểm toán đáp ứng:** `F15-01`, `F15-02`, `F15-03`, `F15-04`, `F15-05` (`docs/orchestration/FEATURE_BACKLOG_V3.md` §15)
- **Tích hợp Bàn điều hành Tổng quan:** Khối `marketing_campaigns` (`MarketingOverviewCard`, nâng `VALID_DASHBOARD_WIDGET_IDS` từ `15 -> 16`, lọc theo `location_id` và `end_date`, `0` lượt gọi AI trả phí thụ động khi tải/làm mới)

---

## 1. Tóm Tắt Thực Thi Kỹ Thuật

1. **Cơ sở dữ liệu vận hành chuẩn hóa 3NF & Migration `20261126_0032`:**
   - Bổ sung `6` bảng PostgreSQL trong `services/api/app/modules/marketing/models.py` và migration hai chiều `services/api/migrations/versions/20261126_0032_create_marketing_campaign_and_promotion_tables.py`:
     - `marketing_campaigns` (`mcmp_...`): thông tin chương trình, lịch áp dụng `[start_date, end_date]`, loại ưu đãi (`PERCENT_DISCOUNT | FIXED_AMOUNT_DISCOUNT | THRESHOLD_ORDER_DISCOUNT | PRICE_LIST_PROMO`), chính sách xung đột (`EXCLUSIVE_NO_STACK | BEST_DISCOUNT_WINS | STACKABLE_CAPPED`), thứ tự ưu tiên (`priority_rank`), trần cộng dồn (`max_combined_discount_pct`), hạn mức lượt dùng/khách hàng/ngân sách chiết khấu, chi phí cố định & biến đổi mỗi đơn, kênh tiếp cận và khóa cứng `delivery_execution_mode = 'NO_AUTO_CUSTOMER_DELIVERY'`.
     - `marketing_campaign_locations`: phạm vi cửa hàng áp dụng khi `location_scope_mode = 'SELECTED_LOCATIONS'`.
     - `marketing_campaign_targets`: phạm vi mặt hàng hoặc danh mục ngành hàng khi `target_scope_mode IN ('CATEGORY', 'PRODUCT')`.
     - `marketing_coupons` (`mcpn_...`): mã phiếu ưu đãi phát hành theo chiến dịch kèm trần lượt quy đổi và bộ đếm nguyên tử.
     - `marketing_order_attributions` (`matr_...`): liên kết đơn bán vận hành (`operational_sale_order_id`) hoặc đơn lịch sử nghiên cứu (`sales_order_id`, chống trùng lặp kép) với số tiền hàng gộp, chiết khấu quy thuộc, mã khớp và nguồn ghi nhận.
     - `marketing_campaign_events` (`mcev_...`): nhật ký kiểm toán bất biến cho mọi thao tác tạo, sửa, đổi trạng thái, phát hành/khóa mã và nhập dữ liệu nghiên cứu.
   - Không sửa đổi bất kỳ cột nào của các bảng lịch sử (`operational_sale_orders`, `sales_orders`, `products`, `sales_customer_returns`, `customer_profiles`), đảm bảo tương thích 100% với toàn bộ kiểm thử hạ cấp Alembic (`0006`..`0031`).

2. **Động cơ tính chiết khấu/xung đột không âm & Bất biến ảnh chụp đơn bán (`SALES-30`):**
   - Toàn bộ phép tính chiết khấu thực hiện bằng `Decimal` làm tròn đồng nguyên `VND_INTEGER_HALF_UP` tới `1 VND`:
     - Sàn không âm tuyệt đối ở cả cấp dòng hàng và toàn đơn (`discount_allocated <= gross_line_subtotal`, `net_line_subtotal >= 0 VND`, `net_subtotal_vnd >= 0 VND`). Phiếu giảm cố định lớn hơn giá trị giỏ hàng (ví dụ `500.000 ₫` trên giỏ `220.000 ₫` hoặc `170.000 ₫`) tự động dừng ở trần thành tiền gộp, trả `net_subtotal_vnd = "0"`.
     - Xử lý tường minh xung đột giữa nhiều chương trình trùng ngày: `EXCLUSIVE_NO_STACK` chọn phương án có lợi nhất giữa chiến dịch độc quyền ưu tiên nhất với nhóm chương trình khác; `BEST_DISCOUNT_WINS` chọn chương trình đơn lẻ giảm nhiều nhất; `STACKABLE_CAPPED` cho phép cộng dồn tuần tự nhưng bị khóa bởi trần `MIN(max_combined_discount_pct)`.
   - Khi xác nhận đơn bán tại quầy (`confirm_operational_sale`), nếu `external_campaign_code` thuộc chiến dịch hoặc mã phiếu quản lý trong `marketing_*`, hệ thống khóa dòng `SELECT ... FOR UPDATE`, kiểm tra hiệu lực lịch chạy, phạm vi chi nhánh `ORG-45`, trần lượt dùng chiến dịch/mã phiếu/mỗi khách định danh và trần ngân sách chiết khấu (`409` nếu vượt hoặc hết hiệu lực), rồi ghi nhận `MarketingOrderAttribution` nguyên tử cùng giao dịch.
   - Mọi chỉnh sửa mức ưu đãi, chi phí hay trạng thái chiến dịch về sau **không bao giờ sửa ngược ảnh chụp `OperationalSaleOrder` hay `SalesOrder` đã chốt**.
   - Giữ nguyên hợp đồng `SCENARIO-37` (`PROMOTION_CAMPAIGN` trên `/api/v1/scenarios/preview` vẫn giữ `DISABLED_MISSING_CONTRACT`) bằng trình mô phỏng chuyên dụng tại `POST /api/v1/marketing/preview-discount`.

3. **Đối chiếu quan sát Trước – Trong – Sau, Biên gộp (`FINANCE-31`), Hoàn trả, Nhóm khách (`CUSTOMER-38`) & Lịch sử giá – phân bổ:**
   - So sánh 3 cửa sổ có cùng độ dài `W = end_date - start_date + 1` ngày (`BEFORE`, `DURING`, `AFTER`), khử trùng lặp đơn POS đã xuất bản sang `SalesOrder` và khấu trừ hoàn trả khách hàng (`SalesCustomerReturn`).
   - Công khai rõ mẫu số tiếp cận (`exposed_scope_orders` vs `attributed_orders` -> `redemption_rate_pct`) và khóa cứng nhãn phương pháp luận `attribution_mode = 'OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY'`, `is_causal_uplift = False` (tác động nhân quả và độ co giãn cầu theo giá dành cho `34 CAUSAL-64`).
   - Giữ nguyên `NULL` (tuyệt đối không gán `= 0`) cho giá vốn, biên lợi nhuận gộp và đóng góp ròng sau chi phí chiến dịch khi dòng hàng thiếu giá vốn nhập xác thực (`UNVERIFIED_MISSING_COST` / `PARTIAL_VERIFIED`).
   - Tính tỷ lệ khách hàng định danh quay lại mua trong `30` ngày sau chiến dịch tách riêng khỏi đơn khách lẻ ẩn danh; kiểm tra điều kiện sẵn sàng dự báo nhu cầu phạm vi từ `ScopedForecastRepository` (`FORECAST-33B`).
   - Cung cấp `GET /api/v1/marketing/research-facts` xuất chuỗi sự kiện ngày – điểm bán – mặt hàng gồm giá bảng giá hiệu lực (`PRODUCT-57`, tra cứu nhân quả `effective_from <= sale_date`, không nhìn trước tương lai), lượt đổi giá, đơn giá thực thu, độ sâu chiết khấu và phân tách đơn ưu đãi/đơn tự nhiên.
   - Cung cấp bộ sinh gói nghiên cứu tái lập `scripts/datasets/generate_marketing_research_pack.py` (`--seed 42`, `DEMO_SYNTHETIC_DATA`, từ chối ghi đè thư mục khác rỗng) và khóa cứng `409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN` chặn gán lùi vào `student_retail_v2_1` và `default_retail`, cùng khóa cứng `409 OUTBOUND_CUSTOMER_MESSAGING_DISABLED` chặn mọi yêu cầu gửi email/SMS tự động ra ngoài.

4. **Phân quyền RBAC, Cô lập chi nhánh `ORG-45`, Công cụ đọc AI & Giao diện tiếng Việt:**
   - Quyền `marketing:view` cấp cho `admin`, `manager`, `analyst`; `marketing:manage` cấp cho `admin`, `manager`; `viewer` bị chặn `403` trên API và hiển thị thẻ từ chối quyền lịch sự trên Web. Tài khoản `SCOPED` chỉ xem/tạo/mô phỏng chiến dịch thuộc chi nhánh được phân quyền (`403` khi truy cập chiến dịch riêng của chi nhánh khác).
   - Mở công cụ chỉ đọc thứ `9` `query_marketing_campaigns_overview` trong `app/ai/tools.py` (`0` PII, kiểm tra `marketing:view` + `ORG-45`).
   - Xây dựng trang `/marketing` 4 phân mục tiếng Việt đời thường, ngăn kéo quản trị chiến dịch `CampaignDetailDrawer`, thẻ `MarketingOverviewCard` trên `/dashboard` và liên kết tự điền `?campaign_code=...` trên `/sales?tab=operational`.

---

## 2. Danh Sách Tệp Tạo Mới & Cập Nhật

### Tệp tạo mới
- [__init__.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/marketing/__init__.py)
- [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/marketing/models.py)
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/marketing/schemas.py)
- [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/marketing/service.py)
- [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/marketing/router.py)
- [20261126_0032_create_marketing_campaign_and_promotion_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261126_0032_create_marketing_campaign_and_promotion_tables.py)
- [generate_marketing_research_pack.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/generate_marketing_research_pack.py)
- [test_marketing_62_campaigns_discounts_and_analytics.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/marketing/test_marketing_62_campaigns_discounts_and_analytics.py)
- [marketing.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/marketing.ts)
- [marketing-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/marketing/marketing-helpers.ts)
- [campaign-detail-drawer.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/marketing/campaign-detail-drawer.tsx)
- [marketing-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/marketing/marketing-view.tsx)
- [layout.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/marketing/layout.tsx)
- [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/marketing/page.tsx)
- [marketing-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/marketing-overview-card.tsx)
- [marketing-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/marketing-helpers.test.mjs)
- [MARKETING-62.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/MARKETING-62.md)
- [MARKETING-62.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/MARKETING-62.md)
- [MARKETING-62_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/MARKETING-62_RESULTS.json)

### Tệp cập nhật
- [env.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/env.py)
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py)
- [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py)
- [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py)
- [operational_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sales/operational_service.py)
- [dashboard_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_schemas.py)
- [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py)
- [conversational_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/conversational_schemas.py)
- [tools.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/tools.py)
- [test_auth_contract_and_guards.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/auth/test_auth_contract_and_guards.py)
- [test_dash_47_unit.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_dash_47_unit.py)
- [test_dash_47_postgres.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_dash_47_postgres.py)
- [test_assistant_35_conversational_bi.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ai/test_assistant_35_conversational_bi.py)
- [redirect.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/redirect.ts)
- [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts)
- [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts)
- [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts)
- [dashboard-builder.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/dashboard-builder.ts)
- [dashboard-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-helpers.ts)
- [dashboard-snapshot-modal.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx)
- [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx)
- [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/dashboard/page.tsx)
- [sales-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-view.tsx)
- [sales-operational-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-operational-panel.tsx)
- [package.json](file:///d:/luufilecode/DoAnTotNghiep/apps/web/package.json)
- [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs)
- [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs)
- [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.14)
- [DECISIONS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISIONS.md) (`ADR-042`)
- [ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/ARCHITECTURE.md) (§23)
- [PROJECT_STATUS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/PROJECT_STATUS.md)
- [PROGRESS_SUMMARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROGRESS_SUMMARY.md)
- [TASK_BOARD.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/TASK_BOARD.md)
- [PROMPT_CATALOG_V4.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROMPT_CATALOG_V4.md)
- [PROMPT_BACKLOG_V4.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROMPT_BACKLOG_V4.json)

---

## 3. Kết Quả Kiểm Chứng Thực Tế

1. **Cổng kiểm tra toàn dự án (`scripts/check.ps1 -EnvFile .env.auth.local`) — `PASS` (`exit 0`):**
   - Backend `pytest`: **`331 passed in 616.29s`** (`0 failed`, `0 skipped`), bao gồm bộ kiểm thử chuyên sâu `tests/marketing/test_marketing_62_campaigns_discounts_and_analytics.py` (`4/4` PASS: vòng khứ hồi Alembic `0032 <-> 0031`, tính tất định gói dữ liệu `--seed 42`, 3 chính sách xung đột, phiếu `500.000 ₫` trên giỏ `170.000 ₫` dừng ở `0 ₫`, quy đổi POS + chặn vượt trần mã `409`, khấu trừ hoàn trả, bất biến ảnh chụp đơn bán sau khi sửa chiến dịch, đối chiếu 3 cửa sổ cùng độ dài ngày, tách bạch giá vốn xác thực vs chưa rõ, mua lại 30 ngày, bảng sự kiện lịch sử giá – phân bổ, chặn `student_retail_v2_1`/`default_retail` `409`, chặn gửi thông điệp tự động `409`, RBAC + `ORG-45` và công cụ đọc AI thứ `9`).
   - Web unit tests (`npm run test:unit`): **`112/112 passed`** (`0 failed`).
   - Web ESLint (`npm run lint`): **`0` lỗi, `0` cảnh báo**.
   - Web TypeScript (`npm run typecheck`): **`0` lỗi**.
   - Web Production Build (`npm run build`): **`32/32` route thành công** (bổ sung `/marketing`).

2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`docs/orchestration/evidence/marketing_62/qa_summary.json`) — `PASSED` (`24/24` checks):**
   - Xác minh trên schema PostgreSQL tạm tự dọn sạch (`127.0.0.1:18072` & `127.0.0.1:13072`): trạng thái rỗng ban đầu và trạng thái có dữ liệu của `MarketingOverviewCard` trên `/dashboard` với **`0` lượt gọi AI trả phí thụ động**, tạo chiến dịch qua biểu mẫu tiếng Việt, phát hành mã `UONG15`, mô phỏng phiếu `500.000 ₫` khóa sàn `0 ₫`, điền tự động `?campaign_code=UONG15` trên `/sales?tab=operational`, chốt đơn POS + lập phiếu hoàn trả 1 phần + sửa mức giảm chiến dịch từ `15% -> 25%` mà ảnh chụp đơn bán đã chốt giữ nguyên bất biến (`374.000 ₫`), biểu đồ Recharts đối chiếu trước–trong–sau, bảng lịch sử giá – phân bổ, cô lập chi nhánh `ORG-45` cho quản lý Quận 1, phân quyền chỉ đọc cho `analyst` và chặn sạch cho `viewer`.
   - Độ tràn ngang `0px` trên toàn bộ 6 kích thước khung hình (`1920x1080`, `1440x900`, `1280x800`, `768x1024`, `720x1024`, `375x812`) và mức thu phóng `200%` tại `1280x800`; `0` lỗi console, `0` lỗi trang, `0` lỗi HTTP 5xx; lưu `10` ảnh chụp màn hình tại `docs/orchestration/evidence/marketing_62/`.

3. **Cơ sở dữ liệu chuẩn & Tiến trình bàn giao (`:3000`, `:8000`, bảo toàn `:20128`):**
   - `retail_decision_ai` ở `alembic_version = 20261126_0032` (`139` bảng public, `6` bảng `marketing_*`), `0` schema kiểm thử còn sót trên `retail_decision_ai_test`.
   - `student_retail_v2_1`: `41.136` `sales_orders`, `0` `operational_sale_orders`, `0` `customer_profiles`, `0` `marketing_campaigns`, `360` `stock_balances` (`sum = 4.039 == inventory_items 4.039`).
   - Nguyên vẹn `4/4` mã băm SHA-256 của Gold manifests & active ML pointers cùng `suite_20261125_015345_081834_325dda`.
   - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`294` paths / `334` operations), `http://127.0.0.1:3000/login` (`200`), `http://127.0.0.1:3000/marketing` (`200` streamed SSR chuyển hướng về `/login` khi chưa đăng nhập) và `http://localhost:20128/` (`9router`, `200`) giữ nguyên hoạt động.

---

## 4. Giới Hạn Trung Thực & Bước Tiếp Theo Đề Xuất

- **Giới hạn hiện tại theo đúng phạm vi thiết kế:**
  - Phân tích Trước – Trong – Sau tại `MARKETING-62` là **đối chiếu quan sát phi nhân quả** (`OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY`, `is_causal_uplift = False`); thiết kế thử nghiệm A/B, DiD, ước lượng tác động nhân quả và độ co giãn cầu theo giá có kiểm soát nhiễu thuộc **Prompt 34 — `CAUSAL-64`**.
  - Hệ thống khóa cứng `NO_AUTO_CUSTOMER_DELIVERY` (không tự động gửi email/SMS quảng cáo ra ngoài cho khách hàng).
  - Các mặt hàng hoặc đơn lịch sử chưa có chứng từ nhập kho xác thực giữ nguyên giá vốn và đóng góp ròng ở trạng thái `NULL` (`Chưa đủ giá vốn`) thay vì gán `0 ₫`.
- **Bước tiếp theo được đề xuất:** Chuyển sang **Prompt 33 — `RECOMMEND-63`: Mua kèm và gợi ý sản phẩm** (`docs/orchestration/prompts/v4/33-RECOMMEND-63-basket-and-personalization.md`).
