# Tiến độ thực thi — Prompt 33 (`RECOMMEND-63`)

- **Mã công việc:** `RECOMMEND-63` (`33/45`, Đợt H — Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Mục ánh xạ:** `F7-05`, `F7-06`, `F13-03`, `F23-01`, `F23-02`, `F23-03`, `F23-04`
- **Ranh giới bảo vệ:** Giữ nguyên 100% module cảnh báo hỗ trợ quyết định quy tắc `services/api/app/modules/recommendations/` (`/api/v1/recommendations/overview`, `/api/v1/recommendations/reviews` từ `DS-06`); triển khai module độc lập `services/api/app/modules/product_recommender/` dưới `/api/v1/product-recommender/*` và giao diện `/product-recommendations` (nhóm `Dự báo & Quyết định`) + khối `product_recommendations` trên `/dashboard` (`0` lượt gọi AI trả phí thụ động, chưa tự động mua/bán).
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, chưa gán `USER_APPROVED`, chưa `git commit`/`git push`)

## Nhật ký mốc thực thi (M0–M6)

| Mốc | Nội dung | Trạng thái | Ghi chú kiểm chứng |
|---|---|---|---|
| **M0** | Đọc đặc tả `33-RECOMMEND-63`, `PROMPT_RULES`, `FEATURE_BACKLOG_V3` (§7, §13, §23), `DASHBOARD_OVERVIEW_SPEC_V4`, `DESIGN.md` và rà soát baseline | `DONE` | Đã đối chiếu `recommendations/` (`DS-06`), `products/`, `sales/`, `customers/`, `marketing/`, bảo toàn `4/4` mã băm SHA-256 baseline. |
| **M1** | Ghi nhận giả định `UNCONFIRMED_REQUIREMENTS.md` (§3.15), thiết kế lược đồ 3NF `recommender_*`, migration `20261126_0033`, phân quyền RBAC & mã lỗi | `DONE` | Tạo 4 bảng 3NF `recommender_policies`, `recommender_merchandising_rules`, `recommender_feedback_events`, `recommender_eval_runs` và quyền `recommender:view`, `recommender:manage`. |
| **M2** | Động cơ luật kết hợp giỏ hàng (`support`, `confidence`, `lift`), gợi ý mua chéo/nâng cấp giá trị, cá nhân hóa cộng tác/nội dung/kết hợp (kiểm tra định danh & đồng thuận), đánh giá tách mốc thời gian `Top-K`, phản hồi người dùng, bộ dữ liệu nghiên cứu & pytest | `DONE` | `test_recommend_63_basket_personalization_and_eval.py` (`3/3`), `test_dash_47_unit.py`, `test_dash_47_postgres.py`, `test_auth_contract_and_guards.py`, `test_assistant_35_conversational_bi.py` đều `PASSED`. |
| **M3** | Giao diện tiếng Việt `/product-recommendations` (4 phân mục + trình mô phỏng giỏ hàng + cá nhân hóa + biểu đồ Recharts) + unit test Web | `DONE` | `product-recommender-helpers.test.mjs`, `auth-bff.test.mjs`, `plain-language.test.mjs`, `dashboard-helpers.test.mjs` (`115/115` Web unit tests `PASSED`). |
| **M4** | Tích hợp `/dashboard` (`ProductRecommendationOverviewCard`, `17` khối), `/sales` (gợi ý mua kèm trực tiếp trên giỏ bán tại quầy không tự động thêm), `/products` & `/customers` | `DONE` | `0` lượt gọi AI trả phí thụ động trên `/dashboard`, liên kết hai chiều với `/products` & `/sales?tab=operational`, bảo toàn `DS-06` `200 OK`. |
| **M5** | Kiểm tra `next build` (`33` routes), kiểm thử trình duyệt Playwright 7 khung hình + zoom 200% và `scripts/check.ps1` | `DONE` | `scripts/check.ps1` `exit 0` (`334` pytest, `115` Web unit, ESLint `0`, TypeScript `0`, `33` routes); Playwright Chrome `22/22 PASSED` (`12` ảnh chụp tại `docs/orchestration/evidence/recommend_63/`). |
| **M6** | Nâng cấp PostgreSQL chính lên `20261126_0033`, khởi động lại `:3000`/`:8000` (bảo toàn `:20128`), cập nhật `ADR-043`, `ARCHITECTURE.md` §24 và hồ sơ bàn giao | `DONE` | `retail_decision_ai` ở `20261126_0033`, `:8000` (`304` paths / `344` operations), `:3000` & `:20128` hoạt động bình thường, nguyên vẹn `4/4` SHA-256 baseline. |
