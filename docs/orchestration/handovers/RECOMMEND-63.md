# Hồ Sơ Bàn Giao Nghiệm Thu — Prompt 33 (`RECOMMEND-63`: Mua kèm và gợi ý sản phẩm)

- **Mã công việc:** `RECOMMEND-63` (`33/45` trong lộ trình v4, Đợt H — Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Ngày hoàn tất kỹ thuật:** `2026-11-26`
- **Trạng thái bàn giao:** `READY_FOR_REVIEW` (tuyệt đối chưa gán `USER_APPROVED`, chưa chạy `git commit` / `git push`, chưa tự chạy sang `34 CAUSAL-64`)
- **Mục kiểm toán đáp ứng:** `F7-05`, `F7-06`, `F13-03`, `F23-01`, `F23-02`, `F23-03`, `F23-04` (`docs/orchestration/FEATURE_BACKLOG_V3.md` §7, §13, §23)
- **Tích hợp Bàn điều hành Tổng quan:** Khối `product_recommendations` (`ProductRecommendationOverviewCard`, nâng `VALID_DASHBOARD_WIDGET_IDS` từ `16 -> 17`, lọc theo `location_id` và `end_date`, `0` lượt gọi AI trả phí thụ động khi tải/làm mới, chỉ gợi ý tham khảo chưa tự động mua/bán)

---

## 1. Tóm Tắt Thực Thi Kỹ Thuật

1. **Cơ sở dữ liệu vận hành chuẩn hóa 3NF, Migration `20261126_0033` & Tách biệt hoàn toàn khỏi `DS-06`:**
   - Giữ nguyên 100% module cảnh báo vận hành theo quy tắc `services/api/app/modules/recommendations/` (`/api/v1/recommendations/overview`, `/api/v1/recommendations/reviews`, `rule_set_version = "ds-06-v1"`).
   - Khởi tạo độc lập `services/api/app/modules/product_recommender/` và migration hai chiều `services/api/migrations/versions/20261126_0033_create_product_recommender_tables.py` với `4` bảng chuẩn hóa 3NF:
     - `recommender_policies` (`rpol_...`): ngưỡng số đơn xuất hiện chung tối thiểu (`min_pair_support_count`), độ chụm mua kèm (`min_confidence`), hệ số đồng xuất hiện (`min_lift`), khung tỷ lệ giá nâng cấp (`upsell_min_price_ratio`, `upsell_max_price_ratio`), số lượng gợi ý mặc định (`default_top_k`), trọng số đa dạng hóa ngành hàng (`mmr_diversity_lambda`), lọc hết hàng (`exclude_out_of_stock`) và cửa sổ lịch sử (`lookback_days`).
     - `recommender_merchandising_rules` (`rmrl_...`): quy tắc trưng bày thủ công của quản lý (`BOOST_PAIR | BLOCK_PAIR`) gắn khóa chống tự ghép chính mặt hàng (`anchor_product_id <> target_product_id`).
     - `recommender_feedback_events` (`rfbk_...`): nhật ký phản hồi thực tế của nhân sự (`HELPFUL | NOT_RELEVANT | DO_NOT_PAIR`, không lưu PII khách hàng).
     - `recommender_eval_runs` (`revl_...`): biên bản kiểm định ngoại tuyến tách mốc thời gian lưu trữ các chỉ số `Top-K` để đối chiếu về sau.
   - Không sửa đổi bất kỳ cột nào của các bảng giao dịch hay danh mục lịch sử, bảo đảm tương thích 100% với mọi kiểm thử hạ cấp Alembic (`0006`..`0032`).

2. **Luật mua kèm giỏ hàng ẩn danh (`customer_id_required = False`), Nâng cấp cùng ngành hàng, Đa dạng hóa `MMR` & Khởi đầu lạnh:**
   - Hợp nhất giỏ hàng từ `SalesOrder` và `OperationalSaleOrder(CONFIRMED)` có khử trùng lặp `linked_sales_order_id` và khấu trừ toàn bộ số lượng dòng khách trả hàng hoàn tất (`SalesCustomerReturn` từ `FINANCE-31`), vận hành trên 100% hóa đơn ẩn danh không cần mã khách hàng.
   - Tính chính xác tần suất xuất hiện chung (`support`), độ chụm mua kèm (`confidence`) và hệ số đồng xuất hiện (`lift`); chọn lọc theo `Maximal Marginal Relevance (MMR)` để cân bằng mức liên quan và độ đa dạng danh mục ngành hàng.
   - Tự động kiểm tra tồn kho khả dụng (`StockBalance` khi `StockCutoverRun` ở `APPLIED`) để loại trừ mặt hàng hết tồn (`OUT_OF_STOCK`), đính kèm huy hiệu chương trình ưu đãi đang chạy chỉ đọc từ `MARKETING-62`, đề xuất phiên bản cao hơn cùng danh mục trong khung `[upsell_min_price_ratio, upsell_max_price_ratio]`, và tự động kích hoạt bổ sung khởi đầu lạnh đa dạng ngành hàng (`COLD_START_FALLBACK`) cho sản phẩm mới chưa đủ lịch sử ghép cặp.

3. **Gợi ý cá nhân hóa có đồng thuận (`customer_id` bắt buộc, `0` PII) & Kiểm định tách mốc thời gian `Top-K`:**
   - Cung cấp 4 bộ tạo ứng viên cá nhân hóa (`HYBRID_MMR`, `COLLABORATIVE_ITEM_KNN`, `CONTENT_AFFINITY`, `POPULARITY_BASELINE`) kèm xử lý khách hàng mới chưa phát sinh đơn (`COLD_START_POPULAR_DIVERSIFIED`).
   - **Khóa cứng định danh & đồng thuận:** thiếu hoặc rỗng `customer_id` trả `422 PERSONALIZED_REQUIRES_CUSTOMER_ID`; khách từ chối phân tích (`consent_status == 'OPTED_OUT'`), hồ sơ đã ẩn danh (`privacy_status != 'ACTIVE'`) hoặc không gian dữ liệu tắt phân nhóm trả `409 PERSONALIZATION_CONSENT_BLOCKED`. Bộ xếp hạng tuyệt đối không đọc bảng `CustomerPiiIdentity` (`pii_exposed_to_ranker = False`).
   - **Kiểm định ngoại tuyến tách mốc thời gian (`TEMPORAL_CHRONOLOGICAL_SPLIT_V1`):** chia nghiêm ngặt `train_end_date <= cutoff_date < test_start_date` (`leakage_check_passed = True`), đối sánh `popularity_baseline` và `category_complement_baseline` với `association_lift_confidence` và `hybrid_basket_mmr` (cùng 4 chiến lược cá nhân hóa khi đủ `>= 5` khách đồng thuận ở cả hai kỳ; báo trung thực `INSUFFICIENT_DATA` khi chưa đủ) theo `Precision@K`, `Recall@K`, `HitRate@K`, `NDCG@K`, `CatalogCoveragePct` và `AvgCategoryDiversityPct`.
   - Khóa cứng không bịa đặt tỷ lệ nhấp chuột hay chuyển đổi trực tuyến (`NOT_TRACKED_NO_STOREFRONT_TELEMETRY`, `NOT_CLAIMED_OFFLINE_EVAL_ONLY`, `is_causal_lift = False`) và không tự động giao dịch (`SUGGESTION_ONLY_NO_AUTO_TRANSACTION`). Cung cấp bộ sinh gói nghiên cứu tái lập `scripts/datasets/generate_recommender_research_pack.py` (`--seed 42`, `DEMO_SYNTHETIC_DATA`, từ chối ghi đè thư mục khác rỗng và khóa cứng bảo vệ `student_retail_v2_1` & `default_retail`).

4. **Phân quyền RBAC, Cô lập chi nhánh `ORG-45`, Công cụ đọc AI thứ `10` & Giao diện tiếng Việt:**
   - Quyền `recommender:view` cấp cho `admin`, `manager`, `analyst`; `recommender:manage` cấp cho `admin`, `manager`; `viewer` bị chặn `403` trên API và hiển thị thẻ từ chối quyền lịch sự trên Web. Tài khoản `SCOPED` bị chặn `403` khi truy cập điểm bán hoặc hồ sơ khách thuộc chi nhánh ngoài phạm vi.
   - Mở công cụ chỉ đọc thứ `10` `query_product_recommendations_overview` trong `app/ai/tools.py` (`0` PII, kiểm tra `recommender:view` + `ORG-45`).
   - Xây dựng trang `/product-recommendations` 4 phân mục tiếng Việt đời thường, thẻ `ProductRecommendationOverviewCard` trên `/dashboard` và liên kết `Gợi ý mua kèm cho giỏ này` ngay trên trình lập đơn POS `/sales?tab=operational`.

---

## 2. Danh Sách Tệp Tạo Mới & Cập Nhật

### Tệp tạo mới
- [__init__.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/product_recommender/__init__.py)
- [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/product_recommender/models.py)
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/product_recommender/schemas.py)
- [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/product_recommender/service.py)
- [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/product_recommender/router.py)
- [20261126_0033_create_product_recommender_tables.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261126_0033_create_product_recommender_tables.py)
- [generate_recommender_research_pack.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/generate_recommender_research_pack.py)
- [test_recommend_63_basket_personalization_and_eval.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/product_recommender/test_recommend_63_basket_personalization_and_eval.py)
- [product-recommender.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/product-recommender.ts)
- [product-recommender-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/product-recommender/product-recommender-helpers.ts)
- [product-recommender-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/product-recommender/product-recommender-view.tsx)
- [layout.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/product-recommendations/layout.tsx)
- [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/product-recommendations/page.tsx)
- [product-recommendation-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/product-recommendation-overview-card.tsx)
- [product-recommender-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/product-recommender-helpers.test.mjs)
- [RECOMMEND-63.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/RECOMMEND-63.md)
- [RECOMMEND-63.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/RECOMMEND-63.md)
- [RECOMMEND-63_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/RECOMMEND-63_RESULTS.json)

### Tệp cập nhật
- [env.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/env.py)
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py)
- [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py)
- [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py)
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
- [sales-operational-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-operational-panel.tsx)
- [package.json](file:///d:/luufilecode/DoAnTotNghiep/apps/web/package.json)
- [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs)
- [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs)
- [dashboard-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/dashboard-helpers.test.mjs)
- [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.15)
- [DECISIONS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISIONS.md) (`ADR-043`)
- [ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/ARCHITECTURE.md) (§24)
- [PROJECT_STATUS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/PROJECT_STATUS.md)
- [PROGRESS_SUMMARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROGRESS_SUMMARY.md)
- [TASK_BOARD.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/TASK_BOARD.md)
- [PROMPT_CATALOG_V4.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROMPT_CATALOG_V4.md)
- [PROMPT_BACKLOG_V4.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/PROMPT_BACKLOG_V4.json)

---

## 3. Kết Quả Kiểm Chứng Thực Tế

1. **Cổng kiểm tra toàn dự án (`scripts/check.ps1 -EnvFile .env.auth.local`) — `PASS` (`exit 0`):**
   - Backend `pytest`: **`334 passed in 686.11s`** (`0 failed`, `0 skipped`), bao gồm bộ kiểm thử chuyên sâu `tests/product_recommender/test_recommend_63_basket_personalization_and_eval.py` (`3/3` PASS: vòng khứ hồi Alembic `0033 <-> 0032`, tính tất định gói dữ liệu `--seed 42` & khóa bảo vệ `student_retail_v2_1`/`default_retail`, giỏ hàng ẩn danh không cần `customer_id`, loại trừ mặt hàng hết tồn `StockBalance`, khấu trừ dòng hoàn trả `FINANCE-31`, bổ sung khởi đầu lạnh mặt hàng mới, chặn thiếu `customer_id` `422` & khách từ chối `409` & `0` PII trên gợi ý cá nhân hóa, quy tắc trưng bày `BOOST_PAIR`/`BLOCK_PAIR` & phản hồi `DO_NOT_PAIR`, kiểm định tách mốc thời gian không rò rỉ dữ liệu tương lai, bảo toàn `DS-06`, RBAC + `ORG-45` và công cụ đọc AI thứ `10`).
   - Web unit tests (`npm run test:unit`): **`115/115 passed`** (`0 failed`).
   - Web ESLint (`npm run lint`): **`0` lỗi, `0` cảnh báo**.
   - Web TypeScript (`npm run typecheck`): **`0` lỗi**.
   - Web Production Build (`npm run build`): **`33/33` route thành công** (bổ sung `/product-recommendations`).

2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`docs/orchestration/evidence/recommend_63/qa_summary.json`) — `PASSED` (`22/22` checks):**
   - Xác minh trên schema PostgreSQL tạm tự dọn sạch (`127.0.0.1:18073` & `127.0.0.1:13073`): `ProductRecommendationOverviewCard` trên `/dashboard` hiển thị số liệu thật với **`0` lượt gọi AI trả phí thụ động**, tạo quy tắc trưng bày `BOOST_PAIR` trên phân mục 1, mô phỏng giỏ hàng ẩn danh mua kèm + nâng cấp + loại trừ mặt hàng hết tồn + thử mặt hàng mới khởi đầu lạnh trên phân mục 2, chặn thiếu mã khách hàng (`422`) & khách từ chối (`409`) & hiển thị cá nhân hóa không lộ PII trên phân mục 3, biểu đồ Recharts kiểm định tách mốc thời gian & lưu biên bản trên phân mục 4, liên kết giỏ bán tại quầy trên `/sales?tab=operational`, bảo toàn `GET /api/v1/recommendations/overview` (`ds-06-v1`), cô lập chi nhánh `ORG-45` (`403` cho quản lý Quận 1), chỉ đọc với `analyst` và chặn sạch với `viewer`.
   - Độ tràn ngang `0px` trên toàn bộ 7 kích thước khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và mức thu phóng `200%` tại `1280x800`; `0` lỗi console, `0` lỗi trang, `0` lỗi HTTP 5xx; lưu `12` ảnh chụp màn hình tại `docs/orchestration/evidence/recommend_63/`.

3. **Cơ sở dữ liệu chuẩn & Tiến trình bàn giao (`:3000`, `:8000`, bảo toàn `:20128`):**
   - `retail_decision_ai` ở `alembic_version = 20261126_0033` (`143` bảng public, `4` bảng `recommender_*`), `0` schema kiểm thử còn sót trên `retail_decision_ai_test`.
   - `student_retail_v2_1`: `41.136` `sales_orders`, `0` `operational_sale_orders`, `0` `customer_profiles`, `0` `marketing_campaigns`, `0` `recommender_merchandising_rules`, `360` `stock_balances` (`sum = 4.039 == inventory_items 4.039`).
   - Nguyên vẹn `4/4` mã băm SHA-256 của Gold manifests & active ML pointers cùng `suite_20261125_015345_081834_325dda`.
   - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`304` paths / `344` operations), `http://127.0.0.1:3000/login` (`200`), `http://127.0.0.1:3000/product-recommendations` (`200` streamed SSR chuyển hướng về `/login` khi chưa đăng nhập) và `http://localhost:20128/` (`9router`, `200`) giữ nguyên hoạt động.

---

## 4. Giới Hạn Trung Thực & Bước Tiếp Theo Đề Xuất

- **Giới hạn hiện tại theo đúng phạm vi thiết kế:**
  - Hệ số đồng xuất hiện (`lift`) và kết quả kiểm định tách mốc thời gian `Top-K` là **chỉ số tương quan & xếp hạng ngoại tuyến** (`is_causal_lift = False`, `NOT_TRACKED_NO_STOREFRONT_TELEMETRY`); ước lượng tác động nhân quả và thử nghiệm có đối chứng A/B, DiD thuộc **Prompt 34 — `CAUSAL-64`**.
  - Trên không gian chuẩn `student_retail_v2_1` (chưa có hồ sơ khách định danh xác thực từ doanh nghiệp), gợi ý mua kèm & nâng cấp theo giỏ hàng vận hành đầy đủ trên `41.136` đơn ẩn danh, còn gợi ý cá nhân hóa báo trung thực yêu cầu mã khách hàng đã đồng thuận (có sẵn gói dữ liệu nghiên cứu `--seed 42` để kiểm nghiệm ngoại tuyến).
  - Mọi gợi ý dừng ở chế độ `SUGGESTION_ONLY_NO_AUTO_TRANSACTION` (nhân viên xem tham khảo, không tự động thêm dòng bán hay tự đặt hàng).
- **Bước tiếp theo được đề xuất:** Chuyển sang **Prompt 34 — `CAUSAL-64`: Thử nghiệm và đánh giá tác động** (`docs/orchestration/prompts/v4/34-CAUSAL-64-experiments-and-impact.md`).
