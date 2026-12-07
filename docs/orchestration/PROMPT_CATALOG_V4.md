# Thứ tự gửi prompt cho coding agent — v4

> **Sau khi chạy chuỗi45 — cập nhật2026-11-28:** Người dùng yêu cầu thêm [VERIFY-45](prompts/VERIFY-45-MASTER-before-QA46.md) để kiểm chứng tổng thể trước hai prompt QA-46A/B chưa chạy. Đây là đợt kiểm mới độc lập, không thêm tính năng hoặc thay trạng thái45 task từ việc soạn prompt. Thứ tự: [VERIFY-45 → audit browser/UI QA-46A → sửa/retest QA-46B](VERIFY45_BEFORE_QA46_README.md).

> Ngày 2026-11-28. **Prompt 01 (`BASE-40`) đến Prompt 45 (`OVERVIEW-73`) đều đã đạt `READY_FOR_REVIEW` theo phạm vi từng đợt (Đợt A–J); chưa tự gắn `USER_APPROVED` và các hạng mục cần dữ liệu doanh nghiệp thật (`REAL_DATA`), cấu hình nhà cung cấp/hạ tầng ngoài hoặc thiết bị di động vật lý được ghi trung thực trong [Ma trận nghiệm thu v4](ACCEPTANCE_MATRIX_V4.md)**. Kế hoạch mục tiêu gồm toàn bộ 30 nhóm/206 mục audit và 20 khối Dashboard; không có tính năng mới nào hoàn thành do viết các tệp này.

Đọc [kế hoạch v4](PRODUCT_PLAN_V4.md), [đặc tả Dashboard theo ảnh](DASHBOARD_OVERVIEW_SPEC_V4.md), [quy tắc chung](prompts/v4/PROMPT_RULES.md) và [manifest/mapping](PROMPT_BACKLOG_V4.json).

## Cách sử dụng

1. Mở tệp Prompt01 bên dưới, copy toàn bộ nội dung gửi **một coding agent có quyền đọc workspace này**. Prompt yêu cầu agent đọc quy tắc chung ngay trong repo, không cần gửi 45 prompt cùng lúc.
2. Agent làm M0–M6, cập nhật progress/handover/results và báo các kiểm thử thật. Kiểm đầu ra trước khi gửi prompt tiếp; tên READY trong một file chưa đủ.
3. Prompt02 nâng ngay giao diện dashboard bằng nguồn có sẵn. Prompt03–05 bổ sung metric/filters/chi nhánh; các module sau nối dần vào overview. Chưa cần chạy hết bộ prompt mới có UI để xem.
4. Có thể theo thứ tự số hoặc chạy song song nhánh độc lập **sau khi xác minh dependencies và file ownership**; một writer cho migrations/shared contracts/docs trạng thái.
5. Gửi prompt không có nghĩa chấp nhận mọi endpoint/provider/data/chi phí ngoài. Những phần đó cần cấu hình/điều kiện riêng; không mock hoặc báo đã live nếu chưa có.
6. Không tự nhận task đã hoàn tất hoặc chạy bước tiếp từ catalog. Catalog ban đầu là kế hoạch, mỗi trạng thái sau phải kèm evidence.

## Danh sách prompt

| Bước | Đợt | Task | Prompt có thể copy | Điều kiện trước | Trạng thái cập nhật |
|---|---|---|---|---|---|
| 01 | A | BASE-40 | [Sửa lệch hiện trạng và chốt hợp đồng phát triển](prompts/v4/01-BASE-40-baseline-contracts.md) | Source/evidence hiện có | **`READY_FOR_REVIEW`** ([handover](handovers/BASE-40.md), [results](evidence/BASE-40_RESULTS.json)) |
| 02 | A | OVERVIEW-55 | [Nâng AppShell và Tổng quan theo ảnh — bản đầu](prompts/v4/02-OVERVIEW-55-dashboard-wave-a.md) | 01 | **`READY_FOR_REVIEW`** ([handover](handovers/OVERVIEW-55.md), [results](evidence/OVERVIEW-55_RESULTS.json)) |
| 03 | A | METRIC-41 | [Tầng chỉ số dùng chung và so kỳ có định nghĩa](prompts/v4/03-METRIC-41-semantic-metrics.md) | 01 | **`READY_FOR_REVIEW`** ([handover](handovers/METRIC-41.md), [results](evidence/METRIC-41_RESULTS.json)) |
| 04 | A | OVERVIEW-56 | [Dashboard bộ lọc chung và biểu đồ so sánh](prompts/v4/04-OVERVIEW-56-filters-and-comparison.md) | 02, 03 | **`READY_FOR_REVIEW`** ([handover](handovers/OVERVIEW-56.md), [results](evidence/OVERVIEW-56_RESULTS.json)) |
| 05 | B | ORG-45 | [Đơn vị, cửa hàng, lịch và quyền dữ liệu](prompts/v4/05-ORG-45-locations-and-data-access.md) | 03 | **`READY_FOR_REVIEW`** ([handover](handovers/ORG-45.md), [results](evidence/ORG-45_RESULTS.json)) |
| 06 | B | PRODUCT-57 | [Danh mục nâng cao, biến thể và lịch sử giá](prompts/v4/06-PRODUCT-57-catalog-pricing.md) | 05 | **`READY_FOR_REVIEW`** ([handover](handovers/PRODUCT-57.md), [results](evidence/PRODUCT-57_RESULTS.json)) |
| 07 | B | IMPORT-43 | [Nhập Excel/CSV và mapping cột](prompts/v4/07-IMPORT-43-xlsx-mapping.md) | 03 | **`READY_FOR_REVIEW`** ([handover](handovers/IMPORT-43.md), [results](evidence/IMPORT-43_RESULTS.json)) |
| 08 | B | SOURCE-44 | [Quản lý nguồn và connector đầu tiên](prompts/v4/08-SOURCE-44-source-connectors.md) | 05, 07 | **`READY_FOR_REVIEW`** ([handover](handovers/SOURCE-44.md), [results](evidence/SOURCE-44_RESULTS.json)) |
| 09 | B | JOBS-58 | [Lịch xử lý và trung tâm tác vụ](prompts/v4/09-JOBS-58-schedules-and-recovery.md) | 08 | **`READY_FOR_REVIEW`** ([handover](handovers/JOBS-58.md), [results](evidence/JOBS-58_RESULTS.json)) |
| 10 | B | LAKE-59 | [Kho dữ liệu, snapshot và từ điển](prompts/v4/10-LAKE-59-catalog-and-snapshots.md) | 03, 09 | **`READY_FOR_REVIEW`** ([handover](handovers/LAKE-59.md), [results](evidence/LAKE-59_RESULTS.json)) |
| 11 | B | QUALITY-42 | [Chất lượng, profiling, freshness và hợp đồng dữ liệu](prompts/v4/11-QUALITY-42-profiling-contracts.md) | 03, 09, 10 | **`READY_FOR_REVIEW`** ([handover](handovers/QUALITY-42.md), [results](evidence/QUALITY-42_RESULTS.json)) |
| 12 | C | ANALYTICS-32 | [Phân tích chuyên sâu và drill-down](prompts/v4/12-ANALYTICS-32-advanced-bi.md) | 04, 05, 06, 11 | **`READY_FOR_REVIEW`** ([handover](handovers/ANALYTICS-32.md), [results](evidence/ANALYTICS-32_RESULTS.json)) |
| 13 | C | REPORT-46 | [Báo cáo Excel/PDF, mẫu và lịch sử](prompts/v4/13-REPORT-46-reports-and-exports.md) | 09, 12 | **`READY_FOR_REVIEW`** ([handover](handovers/REPORT-46.md), [results](evidence/REPORT-46_RESULTS.json)) |
| 14 | C | DASH-47 | [Dashboard cá nhân, widget và chia sẻ](prompts/v4/14-DASH-47-dashboard-builder.md) | 04, 12, 13 | **`READY_FOR_REVIEW`** ([handover](handovers/DASH-47.md), [results](evidence/DASH-47_RESULTS.json)) |
| 15 | D | FORECAST-33A | [Backtest nhiều cửa sổ và dự báo danh mục](prompts/v4/15-FORECAST-33A-backtest-and-category.md) | 03, 11, 12 | **`READY_FOR_REVIEW`** ([handover](handovers/FORECAST-33A.md), [results](evidence/FORECAST-33A_RESULTS.json)) |
| 16 | D | FORECAST-33B | [Dự báo sản phẩm/cửa hàng và 30 ngày](prompts/v4/16-FORECAST-33B-sku-store-horizons.md) | 05, 15 | **`READY_FOR_REVIEW`** ([handover](handovers/FORECAST-33B.md), [results](evidence/FORECAST-33B_RESULTS.json)) |
| 17 | D | MODEL-48 | [Quản lý mô hình, promote/rollback và theo dõi sai số](prompts/v4/17-MODEL-48-registry-monitoring.md) | 09, 15 | **`READY_FOR_REVIEW`** ([handover](handovers/MODEL-48.md), [results](evidence/MODEL-48_RESULTS.json)) |
| 18 | D | ANOMALY-49 | [Phát hiện bất thường có đánh giá](prompts/v4/18-ANOMALY-49-anomaly-detection.md) | 11, 12, 17 | **`READY_FOR_REVIEW`** ([handover](handovers/ANOMALY-49.md), [results](evidence/ANOMALY-49_RESULTS.json)) |
| 19 | D | ALERTS-36 | [Cảnh báo, thông báo và giao việc](prompts/v4/19-ALERTS-36-inbox-and-tasks.md) | 09, 18 | **`READY_FOR_REVIEW`** ([handover](handovers/ALERTS-36.md), [results](evidence/ALERTS-36_RESULTS.json)) |
| 20 | E | ASSISTANT-35 | [Gemini hội thoại, truy vấn và dẫn chứng](prompts/v4/20-ASSISTANT-35-conversational-bi.md) | 03, 12 | **`READY_FOR_REVIEW`** ([handover](handovers/ASSISTANT-35.md), [results](evidence/ASSISTANT-35_RESULTS.json)) |
| 21 | E | LLMOPS-60 | [Đánh giá AI, prompt versions và chi phí](prompts/v4/21-LLMOPS-60-ai-evaluation-usage.md) | 20 | **`READY_FOR_REVIEW`** ([handover](handovers/LLMOPS-60.md), [results](evidence/LLMOPS-60_RESULTS.json)) |
| 22 | E | KNOWLEDGE-51 | [RAG tài liệu có quyền và trích dẫn](prompts/v4/22-KNOWLEDGE-51-rag-knowledge.md) | 10, 20, 21 | **`READY_FOR_REVIEW`** ([handover](handovers/KNOWLEDGE-51.md), [results](evidence/KNOWLEDGE-51_RESULTS.json)) |
| 23 | E | AGENT-61 | [AI Agent có công cụ, phê duyệt và hủy](prompts/v4/23-AGENT-61-product-agent-workflows.md) | 19, 20, 21, 22 | **`READY_FOR_REVIEW`** ([handover](handovers/AGENT-61.md), [results](evidence/AGENT-61_RESULTS.json)) |
| 24 | F | SCENARIO-37 | [Mô phỏng giá, lượng bán và phương án](prompts/v4/24-SCENARIO-37-what-if-scenarios.md) | 03, 12, 20 | **`READY_FOR_REVIEW`** ([handover](handovers/SCENARIO-37.md), [results](evidence/SCENARIO-37_RESULTS.json)) |
| 25 | F | DECISION-50 | [Quyết định có duyệt và theo dõi kết quả](prompts/v4/25-DECISION-50-approval-and-outcomes.md) | 17, 19, 20, 24 | **`READY_FOR_REVIEW`** ([handover](handovers/DECISION-50.md), [results](evidence/DECISION-50_RESULTS.json)) |
| 26 | G | STOCK-28 | [Sổ kho, kiểm kê và chuyển kho](prompts/v4/26-STOCK-28-stock-ledger-transfers.md) | 05, 06, 09 | **`READY_FOR_REVIEW`** ([handover](handovers/STOCK-28.md), [results](evidence/STOCK-28_RESULTS.json)) |
| 27 | G | PURCHASE-29 | [Nhà cung cấp, mua và nhận hàng](prompts/v4/27-PURCHASE-29-suppliers-and-receipts.md) | 26 | **`READY_FOR_REVIEW`** ([handover](handovers/PURCHASE-29.md), [results](evidence/PURCHASE-29_RESULTS.json)) |
| 28 | G | SALES-30 | [Đơn bán mới và xuất kho](prompts/v4/28-SALES-30-operational-sales.md) | 06, 26, 27 | **`READY_FOR_REVIEW`** ([handover](handovers/SALES-30.md), [results](evidence/SALES-30_RESULTS.json)) |
| 29 | G | FINANCE-31 | [Trả hàng, giá vốn và lợi nhuận](prompts/v4/29-FINANCE-31-returns-and-costing.md) | 27, 28 | **`READY_FOR_REVIEW`** ([handover](handovers/FINANCE-31.md), [results](evidence/FINANCE-31_RESULTS.json)) |
| 30 | G | REPLENISH-34 | [Đề xuất bổ sung và phân bổ hàng](prompts/v4/30-REPLENISH-34-replenishment-plans.md) | 16, 25, 26, 27, 29 | **`READY_FOR_REVIEW`** ([handover](handovers/REPLENISH-34.md), [results](evidence/REPLENISH-34_RESULTS.json)) |
| 31 | H | CUSTOMER-38 | [Khách hàng, RFM và cohort](prompts/v4/31-CUSTOMER-38-customer-analytics.md) | 05, 28, 29 | **`READY_FOR_REVIEW`** ([handover](handovers/CUSTOMER-38.md), [results](evidence/CUSTOMER-38_RESULTS.json)) |
| 32 | H | MARKETING-62 | [Khuyến mãi, chiến dịch và phân tích](prompts/v4/32-MARKETING-62-campaign-analytics.md) | 06, 29, 31 | **`READY_FOR_REVIEW`** ([handover](handovers/MARKETING-62.md), [results](evidence/MARKETING-62_RESULTS.json)) |
| 33 | H | RECOMMEND-63 | [Mua kèm và gợi ý sản phẩm](prompts/v4/33-RECOMMEND-63-basket-and-personalization.md) | 06, 28, 31, 32 | **`READY_FOR_REVIEW`** ([handover](handovers/RECOMMEND-63.md), [results](evidence/RECOMMEND-63_RESULTS.json)) |
| 34 | H | CAUSAL-64 | [Thử nghiệm và đánh giá tác động](prompts/v4/34-CAUSAL-64-experiments-and-impact.md) | 25, 29, 31, 32 | **`READY_FOR_REVIEW`** ([handover](handovers/CAUSAL-64.md), [results](evidence/CAUSAL-64_RESULTS.json)) |
| 35 | H | FORECAST-65 | [Dự báo đa cấp và phương pháp nâng cao](prompts/v4/35-FORECAST-65-advanced-forecast-research.md) | 15, 16, 17 | **`READY_FOR_REVIEW`** ([handover](handovers/FORECAST-65.md), [results](evidence/FORECAST-65_RESULTS.json)) |
| 36 | H | SIMULATION-66 | [Monte Carlo, ngân sách và tối ưu phương án](prompts/v4/36-SIMULATION-66-optimization-and-risk.md) | 24, 25, 29, 30, 34 | **`READY_FOR_REVIEW`** ([handover](handovers/SIMULATION-66.md), [results](evidence/SIMULATION-66_RESULTS.json)) |
| 37 | I | AUDIT-67 | [Audit tập trung, riêng tư và khôi phục](prompts/v4/37-AUDIT-67-audit-backup-security.md) | 05, 09 | **`READY_FOR_REVIEW`** ([handover](handovers/AUDIT-67.md), [results](evidence/AUDIT-67_RESULTS.json)) |
| 38 | I | OPS-39 | [CI/CD, đóng gói và vận hành có đo lường](prompts/v4/38-OPS-39-deployment-observability.md) | 09, 17, 21, 37 | **`READY_FOR_REVIEW`** ([handover](handovers/OPS-39.md), [results](evidence/OPS-39_RESULTS.json)) |
| 39 | I | IDENTITY-68 | [Hồ sơ, khôi phục tài khoản, SSO và MFA](prompts/v4/39-IDENTITY-68-account-recovery-sso-mfa.md) | 05, 37 | READY_FOR_REVIEW |
| 40 | I | TENANT-69 | [Tổ chức, workspace và tenant isolation](prompts/v4/40-TENANT-69-tenant-isolation.md) | 05, 37, 39 | READY_FOR_REVIEW |
| 41 | I | SAAS-70 | [Thuê bao, hạn mức và thương hiệu tổ chức](prompts/v4/41-SAAS-70-subscription-white-label.md) | 13, 21, 38, 40 | READY_FOR_REVIEW |
| 42 | I | CONNECT-71 | [Connector CSDL, POS/ERP và CDC](prompts/v4/42-CONNECT-71-database-cdc-integrations.md) | 08, 09, 10, 37, 40 | **`READY_FOR_REVIEW`** ([handover](handovers/CONNECT-71.md), [results](evidence/CONNECT-71_RESULTS.json)) |
| 43 | I | LAKE-72 | [Lakehouse nâng cao và quản trị vòng đời](prompts/v4/43-LAKE-72-distributed-lakehouse.md) | 10, 11, 37, 38, 42 | **`READY_FOR_REVIEW`** ([handover](handovers/LAKE-72.md), [results](evidence/LAKE-72_RESULTS.json)) |
| 44 | J | MOBILE-54 | [Ứng dụng Mobile dùng chung Backend](prompts/v4/44-MOBILE-54-mobile-shared-api.md) | 13, 17, 19, 20, 25, 39 | **`READY_FOR_REVIEW`** ([handover](handovers/MOBILE-54.md), [results](evidence/MOBILE-54_RESULTS.json)) |
| 45 | J | OVERVIEW-73 | [Dashboard điều hành đầy đủ và nghiệm thu tích hợp](prompts/v4/45-OVERVIEW-73-final-integration.md) | 02–44 theo phạm vi nghiệm thu | **`READY_FOR_REVIEW`** ([handover](handovers/OVERVIEW-73.md), [results](evidence/OVERVIEW-73_RESULTS.json)) |

## Các đợt giao sản phẩm

- **A, 01–04:** factual baseline + dashboard mới ngay + metric dùng chung + bộ lọc/so sánh.
- **B, 05–11:** chi nhánh/quyền dữ liệu, product/pricing, import/mapping/connectors/jobs/catalog/DQ.
- **C, 12–14:** BI chuyên sâu, reports Excel/PDF/templates và dashboard builder.
- **D, 15–19:** forecast nhiều cấp/mốc thời gian, registry/monitoring, anomaly và thông báo/công việc.
- **E, 20–23:** conversational BI, numeric verification/LLMOps, RAG và product Agent có quyền.
- **F, 24–25:** What-if và proposal/approval/outcome.
- **G, 26–30:** sổ kho, cung ứng, bán/trả/giá vốn và replenishment.
- **H, 31–36:** customer/campaign/recommender, causal, forecast nghiên cứu và simulation/optimization.
- **I, 37–43:** audit/backup/DevOps/identity/tenant/SaaS/connectors/advanced lakehouse.
- **J, 44–45:** native Mobile và dashboard/tích hợp cuối theo mọi capability hoàn tất.

Bảo mật/quyền/backup cần thiết đi cùng từng module, không chờ đến đợt I. Các prompt I gom phần nền nâng cao và nghiệm thu riêng. Phần nâng cao cần dữ liệu/nhà cung cấp/thử nghiệm không được báo PASS chỉ vì code đã được viết.

## Tính đầy đủ và nguồn gốc

206 mục gộp giữ trạng thái audit ban đầu; mapping trong manifest chỉ quy định task chịu trách nhiệm tái dùng/mở rộng/kiểm hồi quy. Không đổi CODE_PRESENT/PARTIAL/NOT_FOUND thành đã hoàn thành tương lai. Các mục P3 vẫn trong chuỗi kế hoạch, không bị xóa vì đây là đồ án. Mỗi prompt rộng phải tách sub-deliverables lúc M1 và ghi rõ việc còn lại khi thiếu điều kiện.

Tài liệu [v3 audit](FEATURE_AUDIT_V3.md) vẫn là bằng chứng lịch sử. Kế hoạch v4 thêm dashboard theo ảnh và thứ tự thực thi; không chạy lại audit runtime hoặc bộ kiểm thử ứng dụng trong lượt soạn prompt.

