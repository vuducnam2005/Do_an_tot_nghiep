# Tiến độ thực thi — Prompt 32 (`MARKETING-62`)

- **Mã công việc:** `MARKETING-62` (`32/45`, Đợt H — Khách hàng & nghiên cứu sâu)
- **Mục ánh xạ:** `F15-01`, `F15-02`, `F15-03`, `F15-04`, `F15-05`
- **Khối Tổng quan liên quan:** `D02` (chiều chiến dịch/khuyến mãi khi có dữ liệu), `D09` (liên kết chi nhánh/sản phẩm) + khối thẻ tổng hợp chiến dịch `marketing_campaigns` (`16` widget hợp lệ) trên `/dashboard` (`0` lượt gọi AI thụ động khi mở/làm mới)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, chưa `USER_APPROVED`/commit/push)

## Nhật ký mốc thực thi (M0–M6)

| Mốc | Nội dung | Trạng thái | Ghi chú kiểm chứng |
|---|---|---|---|
| **M0** | Đọc đặc tả `32-MARKETING-62`, `PROMPT_RULES`, `FEATURE_BACKLOG_V3` §15, `DASHBOARD_OVERVIEW_SPEC_V4`, `DESIGN.md`, skills và rà soát baseline | `DONE` | Đã kiểm tra `OperationalSaleOrder.external_campaign_code`, `ProductPriceList`/`ProductPriceAudit`, `SaleLineCostSnapshot`/`SalesCustomerReturn`, `CustomerOrderLink`, `alembic_version = 20261126_0031`. |
| **M1** | Ghi nhận giả định `UNCONFIRMED_REQUIREMENTS.md` (§3.14), thiết kế 6 bảng 3NF `marketing_*`, migration `20261126_0032`, RBAC `marketing:view`/`marketing:manage` và mã lỗi | `DONE` | Đã hoàn thành `models.py`, `20261126_0032`, `migrations/env.py`, `auth/schemas.py`, `core/errors.py`. |
| **M2** | Động cơ tính chiết khấu/xung đột không âm, phân tích trước–trong–sau có biên gộp/hoàn trả/nhóm khách, dữ liệu lịch sử giá – phân bổ, công cụ đọc AI, bộ tạo dữ liệu nghiên cứu & pytest | `DONE` | Đã hoàn thành `/api/v1/marketing/*` (`10` paths / `11` operations), nối `confirm_operational_sale`, `dashboard_service.py` (`16` widgets), `ai/tools.py` (`9` tools), `generate_marketing_research_pack.py`; `tests/marketing` `4/4` PASS. |
| **M3** | Giao diện tiếng Việt `/marketing` (4 phân mục + ngăn chi tiết chiến dịch + biểu đồ Recharts) + unit test Web | `DONE` | `112/112` Web unit tests PASS, `eslint` 0 lỗi/0 cảnh báo, `tsc --noEmit` 0 lỗi. |
| **M4** | Tích hợp `/dashboard` (`MarketingOverviewCard`), `/sales` (`?campaign_code=...` + liên kết mô phỏng), sidebar & BFF | `DONE` | Đã nối đầy đủ `redirect.ts`, `bff.ts`, `nav-items.ts`, `dashboard-view.tsx`, `dashboard-snapshot-modal.tsx`, `sales-view.tsx`, `sales-operational-panel.tsx`. |
| **M5** | Kiểm tra `next build`, kiểm thử trình duyệt Playwright 6 khung hình + zoom 200% và `scripts/check.ps1` | `DONE` | Playwright Chrome cô lập đạt `24/24` checks (`10` ảnh tại `docs/orchestration/evidence/marketing_62/`, `0px` tràn ngang, `0` lỗi console/page/HTTP 5xx, `0` lượt LLM thụ động); `scripts/check.ps1` đạt toàn bộ (`331` pytest trong `616,29s`, `112` Web unit, ESLint `0`, TypeScript `0`, `next build` `32` routes). |
| **M6** | Nâng cấp PostgreSQL chính lên `20261126_0032`, khởi động lại `:3000`/`:8000` (bảo toàn `:20128`), cập nhật `ADR-042`, `ARCHITECTURE.md` §23 và hồ sơ bàn giao | `DONE` | Canonical DB `retail_decision_ai` nâng lên `20261126_0032`, bảo toàn 100% `student_retail_v2_1` (`41.136` đơn, `360` balances `4.039 == 4.039`, `0` chiến dịch giả) & `4/4` SHA-256 baseline; `:3000`, `:8000` và `:20128` hoạt động bình thường. |
