# Kiểm tra dự án theo bản đồ chức năng người dùng — v3

> Ngày: **2026-11-24**, Asia/Saigon. Kết luận: **đã có nền tảng và nhiều chức năng thực tế, chưa có đầy đủ bản đồ chức năng đã gửi**. Đây là kiểm tra hiện trạng và lập kế hoạch, chưa triển khai phần thiếu.

## 1. Phạm vi và bằng chứng mới

Đã đọc toàn bộ tài liệu người dùng (876 dòng), đối chiếu source FastAPI/Next.js, schemas/models/routers/services, ML/data pipeline/AI, tests và cấu hình CI. Tra graphify trước; graph chỉ có 325 nodes từ giai đoạn cũ nên dùng source hiện tại làm căn cứ chính. Không nhận hướng dẫn tự xưng trong tài liệu dán là bằng chứng tính năng đã tồn tại; các nhãn nguồn như “DuckDB+1”, “ScienceDirect+1” chưa phải citation nghiên cứu đã kiểm chứng.

Kiểm HTTP chỉ đọc trong lượt này:

| Địa chỉ | Quan sát |
|---|---|
| `http://127.0.0.1:3000/login` | HTTP 200 |
| `http://127.0.0.1:8000/health` | HTTP 200 |
| `http://127.0.0.1:8000/openapi.json` | HTTP 200, **46 paths / 49 operations** |

HTTP 200 không xác minh đăng nhập thật, phân quyền, truy vấn dữ liệu hay mọi luồng nghiệp vụ. Không đăng nhập/reset admin, không gọi Gemini, không truy vấn/ghi DB, import/retrain hoặc chạy lại pytest/lint/typecheck/build/browser trong lượt này. Kết quả full suite gần nhất trong [RELEASE-26](handovers/RELEASE-26.md) là evidence cũ; không cộng với probe mới thành bộ nghiệm thu mới.

- [Nguồn tài liệu người dùng đã lưu nguyên văn](evidence/feature_map_20261124/SOURCE_FEATURE_MAP.txt).
- SHA-256 nguồn: `74251e39eff6ae015a47acd47fc4d5df523aa4983893a1685c630659388e0e1d`.
- [Quan sát HTTP, inventory OpenAPI và phạm vi kiểm tra](evidence/feature_map_20261124/OBSERVATIONS.json).
- [Kết quả kiểm cấu trúc backlog/tài liệu](evidence/feature_map_20261124/AUDIT_VALIDATION.json): 206 ID duy nhất, đủ §2–§31, số đếm khớp JSON/Markdown, dependency không chu trình và không có liên kết tương đối thiếu. Đây là kiểm tài liệu, không phải test ứng dụng.
- [Backlog chi tiết](FEATURE_BACKLOG_V3.md) và [JSON có ID, ưu tiên, dependency, API đề xuất, acceptance và vai trò phụ trách](FEATURE_BACKLOG_V3.json).
- [PRD rút gọn và kế hoạch triển khai](PRODUCT_PLAN_V3.md).

## 2. Cách đọc trạng thái

206 mục đối chiếu được **gom theo chức năng gần nhau** từ 30 nhóm §2–§31, không phải số bullet nguyên tử và không dùng để tính phần trăm hoàn thành:

| Trạng thái từng mục | Số mục | Ý nghĩa |
|---|---:|---|
| `CODE_PRESENT` — Có mã triển khai | 40 | Tìm được source/bề mặt tính năng; cần giữ và kiểm hồi quy khi sửa, không gọi là vừa nghiệm thu runtime |
| `PARTIAL` — Có một phần | 69 | Có nền hoặc một phần flow, còn thiếu năng lực được mô tả trong bản đồ |
| `NOT_FOUND_IN_REVIEW` — Chưa thấy triển khai | 97 | Không tìm thấy module/schema/API/UI tương ứng trong phạm vi source đã kiểm |

Mỗi nhóm lớn trong bảng dưới có nhiều cấp P0–P3. Một nhóm ghi “một phần” có thể chứa những tính năng cụ thể đã hoàn chỉnh trong phạm vi hiện tại; không suy “mọi chức năng đều đang dở”. Không gán ưu tiên chỉ theo chữ “Cơ bản” trong tài liệu: tự đăng ký có thể không cần cho mô hình quản trị nội bộ, còn kiểm quyền theo cửa hàng là bắt buộc trước khi mở dữ liệu đa chi nhánh.

## 3. Đối chiếu đầy đủ 30 nhóm

| Mục nguồn | Nhóm chức năng | Trạng thái nhóm | Đã tìm thấy / giới hạn chính | Chặng bổ sung |
|---|---|---|---|---|
| §2 | Tài khoản, tổ chức, quyền | Một phần | Login/logout/change-password, quản trị user, 4 vai trò, sessions; chưa self-register/forgot/MFA/SSO/ABAC/store scope | G9/G10 |
| §3 | Doanh nghiệp/cửa hàng | Chưa có phân hệ | Chuỗi location trong inventory chưa phải danh mục cửa hàng/chi nhánh/membership/lịch kinh doanh | G1/G9 |
| §4 | Sản phẩm/danh mục | Một phần | CRUD/import, giá hiện tại/category phẳng; chưa variants, price history/channel, category tree, ABC/XYZ | G3/G9 |
| §5 | Sales/giao dịch | Một phần | List/detail/search/CSV/dedup; chưa lifecycle hủy/return, XLSX, connectors, CDC, fraud/order forecast | G2/G3/G9 |
| §6 | Kho/nhập hàng | Một phần | Snapshot/tồn tối thiểu/adjust/history/days cover; chưa ledger đầy đủ, supplier/PO/receipts, smart replenishment | G9/G4/G7 |
| §7 | Khách hàng | Chưa có phân hệ | Không thấy customer_id/customer models; chưa RFM/cohort/CLV/churn; basket có thể làm riêng từ các dòng cùng đơn | G9/G10 |
| §8 | Ingestion/đồng bộ | Một phần | CSV, aliases, preview/errors/history/lease/retry; chưa UI mapping/XLSX/source registry/connectors/schedules/CDC | G1/G2 |
| §9 | Lakehouse | Một phần | Bronze/Silver/Gold, DuckDB/Parquet, metadata/lineage/versioned snapshot; chưa catalog/time travel UI/schema evolution/retention/Iceberg | G1/G2/G10 |
| §10 | DQ/Governance | Một phần | Validation/quarantine/quality dashboard/lineage; chưa profiling/score/freshness SLA/drift/impact/AI repair approval | G1/G8 |
| §11 | Semantic KPI Engine | Một phần nền | Có công thức/DTO/repository và đối chiếu tổng; chưa registry/versioned Metric Query API/metric ACL/definition lifecycle | G1 |
| §12 | Dashboard | Một phần | KPI/trend/Top/filter/states; chưa builder/saved views/sharing/drill-down/cross-filter/dashboard theo cửa hàng | G3 |
| §13 | Phân tích sâu | Một phần | Trend/category contribution/product ranking; chưa Pareto/price-volume/waterfall/decomposition/cohort/basket engine | G3/G9 |
| §14 | Báo cáo thông minh | Một phần | 4 loại report, CSV BOM, browser print PDF, AI tóm tắt; chưa native XLSX/templates/scheduling/email/version history | G3/G8/G10 |
| §15 | Marketing/khuyến mãi | Chưa có phân hệ | Chưa campaign/coupon/customer exposure/cost; không có uplift/elasticity/marketing budget engine | G9/G10 |
| §16 | Alerts/giám sát | Một phần | Doanh thu giảm/tồn chậm/rule evidence/severity/ack; chưa event inbox/assignee/resolve/dedupe/schedule/drift alerts | G5 |
| §17 | Forecast nâng cao | Một phần | H=7 tổng doanh thu, 5 ứng viên/baseline, split/embargo, holdout metrics/intervals/runs; chưa H30/segment/multi-fold refit/monitoring/hierarchy | G4/G10 |
| §18 | AI anomaly | Chưa có engine | Ngưỡng doanh thu/tồn và validation hiện có không thay robust/seasonal/ML anomaly detection | G5/G10 |
| §19 | Decision intelligence | Một phần | Rule-based actions/evidence/severity/missing-data guards/ack; chưa proposal approval/outcomes/impact/constraint optimization | G7 |
| §20 | What-if | Chưa có | Không có Scenario entity/service/API/UI; scenarios trong bộ test không phải tính năng sản phẩm | G6/G10 |
| §21 | Gemini analyst | Một phần | Context tổng hợp từ Gold/reports/decisions, tiếng Việt và giới hạn; chưa multi-turn/tool calls/numeric verifier/citations/query planner | G8 |
| §22 | RAG/product Agents | Chưa có | Không document chunks/index/retriever/ACL/tools/run state; coding agents không tính là product agents | G8/G10 |
| §23 | Product recommendation | Chưa có engine | Module recommendations hiện là business alerts, không phải collaborative/content/basket/personalized recommender | G9/G10 |
| §24 | Causal/experimentation | Chưa có | Không experiment assignment/exposure/causal estimators; forecast intervals không phải confidence intervals của tác động can thiệp | G7/G10 |
| §25 | API/integration platform | Một phần | Versioned REST/OpenAPI/validation/filter/pagination/import jobs/idempotency theo flow; chưa integration keys/webhooks/signature/connectors/tracing | G2/G10 |
| §26 | Security/Privacy/Audit | Một phần | Auth/RBAC/session/PII-free AI context/local limits; chưa per-row scope/full audit/MFA/SSO/backup restore/enterprise encryption | G8/G9/G10 |
| §27 | MLOps/LLMOps | Một phần | File runs/checksum/version/source identity, eval/active pointer/config; chưa registry UI/drift/retrain schedule/usage-cost/eval dashboard/prompt version lifecycle | G4/G8 |
| §28 | DevOps/reliability | Một phần | Local checks/migrations/health/release reproduction/CI config/PG compose; chưa chứng minh remote CI/CD/full deployment/telemetry/load/DR | G2/G10 |
| §29 | SaaS/multi-tenant | Chưa có nền SaaS | Không tenant/workspace/billing/plan/entitlement; source_namespace không phải tenant isolation | G10 |
| §30 | Mobile App | Chưa có ứng dụng | Web responsive và API dùng chung có nền; chưa React Native/Expo/native auth/push/offline/biometric | G10 |
| §31 | Nghiên cứu/nghiệm thu | Một phần | Provenance/dictionary/artifacts/metrics/leakage checks/reproduce/docs; chưa decision effectiveness/LLM business eval/load/coverage report đầy đủ | Xuyên G1–G10 |

## 4. Năng lực đáng giữ và phát triển tiếp

Không cần viết lại hệ thống từ đầu. Đã có Web/BFF/FastAPI/PostgreSQL, Medallion nhẹ, CSV hai bước và durable worker, danh mục/tồn kho hiện tại, báo cáo xuất/in, dự báo H=7 có baseline/validation/holdout, Gemini nhận context tổng hợp, RBAC và bộ test/source guards. Đây là nền cho các chặng bổ sung, không phải chỉ một giao diện biểu đồ rỗng.

Các API runtime `/api/v1/forecast/models` hiện trả bảng so sánh mô hình của lần đánh giá, không phải registry lịch sử mọi phiên bản. `/api/v1/recommendations/reviews` ghi nhận ACK, không phải approval đặt hàng. `/api/v1/reports/export.csv` tạo CSV, không phải XLSX chỉ vì Excel mở được.

## 5. Những khoảng trống và thông tin cần sửa trước

| ID | Quan sát có căn cứ | Tác động / việc đề xuất |
|---|---|---|
| A01 | `LakehouseStatusResponse.operational_db_status` còn `Literal["NOT_IMPLEMENTED"]`; phần mở đầu AGENTS mô tả Phase 01–02 chưa có Auth/PG/ML | Dữ liệu trạng thái có thể trái module đang chạy. G0 kiểm caller/API compatibility và cập nhật source-of-truth/metadata tối thiểu; không viết lại quy tắc AGENTS tùy tiện |
| A02 | `validate_provider_answer()` chỉ kiểm chuỗi không rỗng/giới hạn độ dài; prompt yêu cầu không bịa số | Chưa có kiểm số/tuyên bố dựa trên metric references. G1/G8 bổ sung metric contract, structured citations và eval/numeric verification; không coi prompt là bảo đảm đúng |
| A03 | `training.py` gọi calibration trên `X_cal`, sau đó `evaluate_interval_coverage()` trên `X_test`; một số docs gọi 85,71% là coverage trên Calibration | Khi diễn giải phải đối chiếu run artifact: khoảng được hiệu chuẩn ở Calibration, coverage được đo trên Holdout Test theo source hiện tại; 98 ô gối đầu không phải 98 ngày độc lập. Không sửa evidence gốc để xóa dấu vết |
| A04 | `InventoryItem` tồn tổng và `InventoryLocationStock` snapshot theo nơi; adjustment và snapshot import có đường ghi riêng | G9/STOCK-28 cần test/query đối chiếu trước khi kết luận bug; chọn một nguồn ghi/đọc nhất quán, có cutover, không trừ lại sales lịch sử |
| A05 | Aliases `channel` nhận cả cột tên store/branch; `SalesOrder` chưa có FK cửa hàng | Không dùng channel để suy định danh cửa hàng hoặc áp quyền row-level khi chưa mapping. G9a chuẩn hóa và giữ unknown scope |
| A06 | `ci.yml` có pytest/unit/lint/typecheck/build; dự án chưa có bằng chứng remote CI/CD live trong audit | Cấu hình CI không là run PASS. G10 thêm executable browser suite/coverage/load/scanning và ghi môi trường/lệnh/kết quả thật |

## 6. Chỉ mục căn cứ dùng trong backlog

| Evidence ID | Tệp / điểm neo đã đọc |
|---|---|
| E00 | [Main router registrations](../../services/api/app/main.py), [live route inventory](evidence/feature_map_20261124/OBSERVATIONS.json), cây source hiện tại |
| E01 | [Auth router](../../services/api/app/modules/auth/router.py), [models](../../services/api/app/modules/auth/models.py), [ROLE_PERMISSIONS/schemas](../../services/api/app/modules/auth/schemas.py), [service](../../services/api/app/modules/auth/service.py), [BFF](../../apps/web/src/lib/auth/bff.ts) |
| E02 | [InventoryLocationStock/Product models](../../services/api/app/modules/products/models.py), [SalesOrder fields](../../services/api/app/modules/sales/models.py), absence of organization/store module in E00 |
| E03 | [Product router](../../services/api/app/modules/products/router.py), [product schemas](../../services/api/app/modules/products/schemas.py), [Products view](../../apps/web/src/components/products/products-view.tsx) |
| E04 | [Sales model](../../services/api/app/modules/sales/models.py), [query/detail repository](../../services/api/app/modules/sales/repository.py), [parser](../../services/api/app/modules/sales/parser.py), [Sales UI](../../apps/web/src/components/sales/sales-view.tsx) |
| E05 | [Inventory models](../../services/api/app/modules/products/models.py), [adjust_inventory/commit_inventory_import_preview](../../services/api/app/modules/products/service.py), [inventory report](../../services/api/app/modules/analytics/reports_service.py) |
| E06 | [Sales import router](../../services/api/app/modules/sales/router.py), [worker](../../services/api/app/modules/sales/worker.py), [models/jobs/checkpoints](../../services/api/app/modules/sales/models.py) |
| E07 | [Bronze/Silver/Gold schemas](../../services/api/app/data_pipeline/schemas.py), [pipeline](../../services/api/app/data_pipeline/pipeline.py), [gold_manifest](../../services/api/app/data_pipeline/gold_manifest.py), [lakehouse API](../../services/api/app/modules/analytics/lakehouse_router.py) |
| E08 | [CANONICAL_FIELD_ALIASES/validation rules](../../services/api/app/data_pipeline/validation/rules.py), [Silver transformation](../../services/api/app/data_pipeline/transformation/silver.py), [quality view](../../apps/web/src/components/quality/data-quality-view.tsx) |
| E09 | [Business metrics schemas](../../services/api/app/modules/analytics/schemas.py), [repository](../../services/api/app/modules/analytics/repository.py), [service](../../services/api/app/modules/analytics/service.py) |
| E10 | [Dashboard view](../../apps/web/src/components/dashboard/dashboard-view.tsx), [trend chart](../../apps/web/src/components/dashboard/revenue-trend-chart.tsx), [Analytics view](../../apps/web/src/components/analytics/analytics-view.tsx) |
| E11 | [Reports router](../../services/api/app/modules/analytics/reports_router.py), [schemas](../../services/api/app/modules/analytics/reports_schemas.py), [service](../../services/api/app/modules/analytics/reports_service.py), [Reports UI](../../apps/web/src/components/reports/reports-view.tsx) |
| E12 | [training](../../services/api/app/ml/training.py), [split](../../services/api/app/ml/split.py), [features](../../services/api/app/ml/features.py), [evaluation](../../services/api/app/ml/evaluation.py), [artifacts](../../services/api/app/ml/artifacts.py), [forecast router](../../services/api/app/ml/router.py) |
| E13 | [DecisionAlertReview](../../services/api/app/modules/recommendations/models.py), [rules/evidence schemas](../../services/api/app/modules/recommendations/schemas.py), [service](../../services/api/app/modules/recommendations/service.py) |
| E14 | [AI context builder](../../services/api/app/ai/context_builder.py), [schemas](../../services/api/app/ai/schemas.py), [service](../../services/api/app/ai/service.py), [provider](../../services/api/app/ai/providers/gemini.py), [prompt](../../services/api/app/ai/prompts/retail_assistant.py), [answer validator](../../services/api/app/ai/guardrails/validator.py), [Assistant view](../../apps/web/src/components/assistant/assistant-view.tsx) |
| E15 | [CI config](../../.github/workflows/ci.yml), [check.ps1](../../scripts/check.ps1), [web package/scripts](../../apps/web/package.json), [PostgreSQL compose](../../infra/compose.postgres.yml), [core config](../../services/api/app/core/config.py) |
| E16 | [Release handover](handovers/RELEASE-26.md), [release results](evidence/RELEASE_26_RESULTS.json), [acceptance matrix](../acceptance/ACCEPTANCE_MATRIX.md), [limitations](../acceptance/RESEARCH_LIMITATIONS.md), [reproduction](../acceptance/REPRODUCE.md) |

## 7. Lệnh, giới hạn và đầu ra

Đã dùng `git status --short`, `Get-Content`, `rg`/`rg --files`, `graphify query`, `Get-FileHash`, `Invoke-WebRequest`; tạo bản sao nguyên văn nguồn và `OBSERVATIONS.json`. Các lần dò nhầm đường dẫn/brace expansion trong PowerShell đã được sửa bằng inventory/đường dẫn thực tế; không xem một lệnh tìm kiếm lỗi là căn cứ vắng tính năng. Không chạy mã từ tài liệu đính kèm.

Các công cụ tạo subagent không khả dụng do model kế thừa không được hỗ trợ; audit do agent chính thực hiện, không có second-agent review độc lập. Không có blocker cho việc lập kế hoạch. Những chặng có dữ liệu/tài khoản dịch vụ còn thiếu cần thiết kế riêng trước khi triển khai; không lấy thiếu `REAL_DATA` làm blocker toàn dự án.

Tệp tạo/sửa được liệt kê bằng đường dẫn repository trong `affected_documents` của [OBSERVATIONS.json](evidence/feature_map_20261124/OBSERVATIONS.json). Ngoài audit/backlog/kế hoạch/evidence mới, đã cập nhật `docs/PROJECT_STATUS.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`, `ROADMAP.md`, ghi v2 là lịch sử và bổ sung giả định ở `docs/UNCONFIRMED_REQUIREMENTS.md`. Chỉ sửa câu hướng dẫn coverage trong prompt THESIS-27 chưa thực thi để khớp Calibration-vs-Test; không sửa artifact/evidence thực nghiệm gốc. 30 tệp source đã đọc có SHA-256 trong observations để nhận diện trạng thái được audit; không hash hoặc sao chép secret/env.

Tham khảo [kế hoạch v3](PRODUCT_PLAN_V3.md) cho thứ tự, dependency, ticket, vai trò và tiêu chí hoàn thành; không giao 206 mục cho một prompt duy nhất.
