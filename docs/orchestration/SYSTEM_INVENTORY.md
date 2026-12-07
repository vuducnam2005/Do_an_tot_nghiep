# Danh mục hệ thống thực tế

Audit 2026-11-22, `main`, HEAD `UNBORN`. Tình trạng hoạt động xem [CURRENT_STATE](CURRENT_STATE.md); liệt kê file không tự chứng minh hoàn tất tính năng.

| Khu vực | Mã nguồn / bằng chứng | Nội dung |
|---|---|---|
| App factory, cấu hình, lỗi | [main.py](../../services/api/app/main.py), [config.py](../../services/api/app/core/config.py), [errors.py](../../services/api/app/core/errors.py) | CORS local, settings từ environment, error envelope chung |
| Analytics | [router](../../services/api/app/modules/analytics/router.py), [repository](../../services/api/app/modules/analytics/repository.py), [service](../../services/api/app/modules/analytics/service.py), [schemas](../../services/api/app/modules/analytics/schemas.py) | CSV/Gold repository, KPI, chuỗi ngày, lọc ngày/danh mục |
| Lakehouse | [pipeline](../../services/api/app/data_pipeline/pipeline.py), [Bronze](../../services/api/app/data_pipeline/ingestion/bronze.py), [Silver](../../services/api/app/data_pipeline/transformation/silver.py), [Gold](../../services/api/app/data_pipeline/aggregation/gold.py) | Batch CLI, raw bất biến, checksum, rejected records, quality gate, staging + lineage |
| Lakehouse API | [lakehouse_router](../../services/api/app/modules/analytics/lakehouse_router.py) | Status, daily revenue, products, latest quality; không gọi ETL trong HTTP |
| ML | [thư mục ML](../../services/api/app/ml), [training](../../services/api/app/ml/training.py) | Dataset, features, split, 3 baseline, Ridge/HGB direct 7 bước, metrics, artifact, forecast, router/CLI |
| Gemini | [thư mục AI](../../services/api/app/ai), [provider](../../services/api/app/ai/providers/gemini.py), [service](../../services/api/app/ai/service.py) | Context tổng hợp, prompt, sanitize câu hỏi, provider có code gọi SDK; chỉ expose GET status |
| Web | [app routes](../../apps/web/src/app), [client](../../apps/web/src/lib/api/client.ts), [types](../../apps/web/src/types) | `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`; `/` redirect dashboard |
| Placeholders | [sales](../../apps/web/src/app/sales/page.tsx), [decisions](../../apps/web/src/app/decisions/page.tsx), [settings](../../apps/web/src/app/settings/page.tsx) | Chưa có workflow nghiệp vụ |
| UI state | [dashboard](../../apps/web/src/components/dashboard/dashboard-view.tsx), [analytics](../../apps/web/src/components/analytics/analytics-view.tsx), [quality](../../apps/web/src/components/quality/data-quality-view.tsx), [forecasting](../../apps/web/src/components/forecasting/forecasting-view.tsx) | Loading/error/retry; analytics có empty; forecasting không phân biệt tốt unavailable/no model |
| Kiểm thử | [tests](../../services/api/tests), [CI](../../.github/workflows/ci.yml), [check.ps1](../../scripts/check.ps1) | 24 test tại cuối audit; CI có pytest/lint/typecheck/build, chưa có browser job |
| Quy tắc | [AGENTS](../../AGENTS.md), [Web AGENTS](../../apps/web/AGENTS.md), [skills](../../.agents/skills), [workflows](../../.ai/workflows) | 25 skill, 14 workflow tại cuối audit |

## Lưu trữ và nguồn dữ liệu

- `data/demo_sales.csv`: 38 dòng, 24 đơn, 177 đơn vị, 10 sản phẩm, **6 danh mục**, 14 ngày `2026-11-01..2026-11-14`, tổng 19.126.000 VND. SHA-256 trong snapshot.
- Gold đang hoạt động: daily 14 dòng, product 10, category 6, summary 1; forecasting dataset bị bỏ qua vì thiếu lịch sử. Manifest `gold_20261117T093909237577Z_962e45b6`.
- `data/sources/benchmark_retail_120d.csv`: 1.211 dòng / 120 ngày `2026-08-01..2026-11-28`, dữ liệu sinh từ [benchmark_generator](../../services/api/app/ml/benchmark_generator.py). Có ngày sau ngày audit; chỉ là lịch giả lập.
- `data/models/`: có pointer, hai artifact Ridge, metadata và forecast/evaluation cache cục bộ. Không được coi là artifact khoa học đã nghiệm thu. `.gitignore` hiện **chưa loại `data/models/`**.
- PostgreSQL/SQLAlchemy/Alembic, auth/RBAC, module recommendations, mobile: **NOT_IMPLEMENTED**; không có migrations hoặc kết nối PostgreSQL thực tế trong source được kiểm tra.

Xem toàn bộ endpoint và schema tại [API_CONTRACTS](API_CONTRACTS.md), [OpenAPI snapshot](evidence/OPENAPI_SNAPSHOT.json). Generated lake data bị ignore; bản clone mới không có sẵn Gold/model, phải có bootstrap tái lập được.
