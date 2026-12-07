# PRD rút gọn và kế hoạch phát triển theo bản đồ chức năng — v3

> **Đã có kế hoạch v4 — 2026-11-24:** Theo yêu cầu mới nhất về dashboard siêu tổng quan và hệ thống đầy đủ, dùng [PRODUCT_PLAN_V4.md](PRODUCT_PLAN_V4.md), [dashboard spec](DASHBOARD_OVERVIEW_SPEC_V4.md) và [45 prompt](PROMPT_CATALOG_V4.md) làm thứ tự hiện hành. V3 giữ bối cảnh/nhóm việc, audit206 mục vẫn là bằng chứng tại thời điểm kiểm. V4 nâng UI sớm ở Prompt02; không coi việc viết prompt là đã code.

> **2026-11-24 — PLAN_READY / NOT_IMPLEMENTED.** Thay thế thứ tự ưu tiên của kế hoạch v2 sau khi đọc tài liệu chức năng mới người dùng gửi. Không có phần mềm/tính năng mới nào được triển khai trong lượt kiểm tra và lập kế hoạch này.

Tài liệu kèm: [audit 30 nhóm](FEATURE_AUDIT_V3.md), [backlog 206 mục](FEATURE_BACKLOG_V3.md), [backlog JSON](FEATURE_BACKLOG_V3.json), [nguồn gốc](evidence/feature_map_20261124/SOURCE_FEATURE_MAP.txt), [HTTP/OpenAPI observations](evidence/feature_map_20261124/OBSERVATIONS.json).

## 1. Mục tiêu sản phẩm và phạm vi

Phát triển Retail Decision AI thành hệ thống hỗ trợ quản lý đi từ dữ liệu có nguồn gốc → chỉ số có định nghĩa thống nhất → phân tích → dự báo được kiểm định → giải thích có căn cứ → so phương án → phê duyệt và theo dõi kết quả. Đồng thời mở rộng nghiệp vụ cung ứng/kho/khách hàng khi cần dữ liệu để phục vụ chuỗi quyết định đó.

Người dùng hiện tại: quản trị viên, quản lý, phân tích viên và người xem. Khi thêm đa chi nhánh, mọi quyền dữ liệu phải có scope theo đơn vị ở Backend; trạng thái “đăng nhập được” không đủ để nhận hệ thống đa chi nhánh hoàn chỉnh. Chỉ mở vai trò mới khi thực hiện nghiệp vụ cần đến nó.

Phạm vi đã được yêu cầu: kiểm tra bản đồ chức năng và chuẩn bị các giai đoạn phát triển, không kết thúc dự án để viết báo cáo. Chi tiết tính năng/quy tắc bên dưới vẫn là **đề xuất triển khai**, không giả định mọi mục P3 đã được duyệt để lập tức code/deploy/mua dịch vụ. Không tự giới hạn toàn bộ mục tiêu về một dashboard hoặc chatbot đơn giản.

Các kết quả mong đợi đo bằng tiêu chí nghiệm thu, không gán phần trăm hoàn thành chủ quan: số liệu nhất quán cùng metric version/snapshot; forecast có baseline/holdout; phản hồi AI truy được căn cứ; scenario tái lập; đề xuất có người duyệt và lịch sử; chức năng mới dùng được end-to-end với giao diện hoàn chỉnh.

## 2. Nguyên tắc kế hoạch

- **Tái sử dụng nền hiện có.** Auth/RBAC, CSV import, worker, Gold snapshots, reports và H=7 đã có source. Không giao agent dựng lại chỉ vì thấy trong danh mục mới.
- **Phân biệt độ sâu tính năng.** CSV mở bằng Excel chưa phải XLSX; giữ file cũ chưa là time-travel query UI; ngưỡng cảnh báo chưa là anomaly model; ACK chưa là approve/reject; context Gold chưa là RAG; namespace chưa là tenant; provider config chưa là LLMOps; benchmark offline chưa là continuous champion/challenger.
- **Mỗi chặng có UI–Backend–dữ liệu–kiểm thử.** Không hoàn thành Backend rồi để màn hình placeholder hoặc nút giả trong thời gian vô hạn. AI phát triển song song theo mức sẵn sàng dữ liệu, không gắn nhãn AI cho phép cộng/trừ.
- **Không dựng framework trước nhu cầu.** FastAPI Modular Monolith, PostgreSQL, DuckDB/Parquet, Next.js giữ nguyên. Metric registry đầu tiên có thể là cấu trúc khai báo trong Python với version; chưa cần DSL tùy ý, graph database, microservices, Spark/Kafka/Iceberg hoặc vector store chỉ vì tài liệu liệt kê.
- **Nghiên cứu trung thực.** Tiếp tục bằng dữ liệu tổng hợp có quan hệ hợp lý; giữ provenance `DEMO_SYNTHETIC_DATA`. Không bịa hiệu quả doanh nghiệp, precision/accuracy, ảnh runtime, causal uplift hoặc chi phí AI chưa đo.

## 3. Các giai đoạn và đầu ra

| Giai đoạn | Mục tiêu, sản phẩm bàn giao | Điều kiện / gate ra khỏi chặng |
|---|---|---|
| **G0 — Đồng bộ hiện trạng** | Dùng audit mới làm baseline; sửa metadata/tài liệu mâu thuẫn; chốt glossary và bản đồ thiếu đủ | Kiểm caller trước sửa contract; không nhận `NOT_IMPLEMENTED` lịch sử là tình trạng hiện tại. Giữ bản RELEASE-26 để đối chiếu |
| **G1 — Semantic KPI & DQ** | Registry KPI có ID/version/đơn vị/lịch, Metric Query API, kiểm nhất quán Dashboard–Reports–AI; profiling/freshness/contracts | Ba KPI revenue/orders/units dùng chung; query scopes hợp lệ, source fingerprint và filter thống nhất; quality score/SLA có định nghĩa nếu mở |
| **G2 — Ingestion & nguồn** | XLSX, mapping cột/lưu profile, tải lỗi, source registry, nguồn REST đầu tiên, nhiều file/jobs, lịch/độ trễ; catalog/snapshot quản lý | Preview/commit chính xác, retry/checkpoint/idempotency, không mất/trùng; secret server-side; không mở generic SSRF. Connector khác triển khai từng loại |
| **G3 — BI & Reports** | So kỳ/drill-down/Pareto/ABC/XYZ/price-volume; dashboard saved view/builder theo mức; XLSX/templates/report jobs | Cùng scope khớp tổng–chi tiết; date grain/calendar rõ; phân tích theo cửa hàng/campaign chỉ khi dimension đúng; ACL lưu/chia sẻ/export |
| **G4 — Forecast & MLOps** | Multi-fold backtest, forecast category/SKU đủ dữ liệu, H14 rồi H30 có protocol, model/run registry và theo dõi actuals/sai số/drift | Selection trên Validation; test không tuning; baselines/interval coverage có kiểm định; artifact và source lineage đầy đủ; monitor có historical baseline |
| **G5 — Anomaly & Alerts** | Anomaly thống kê trước, mô hình đối chứng khi phù hợp; notifications in-app, rule config, dedupe, task assignee/lifecycle/feedback | Có evaluation phù hợp nhãn/kịch bản; phân biệt lỗi dữ liệu và biến động kinh doanh; false positives đo được; không gọi anomalous là fraud mặc định |
| **G6 — What-if** | Scenario có baseline/assumptions, giá–lượng–doanh thu, best/worst và sensitivity, lưu/so/chia sẻ/AI giải thích | Không ghi vận hành; không tự giả định elasticity; bounds/units/formula kiểm chứng và reproduce; Monte Carlo tách ticket khi có distributions |
| **G7 — Decision Intelligence** | Proposal/version/evidence, approve/reject, constraint/risk-aware ranking, action draft và outcome tracking; replenishment khi có supply data | Approval kiểm quyền/snapshot/stale và idempotency; không tự mua hàng; outcome quan sát khác tác động nhân quả; thiếu lead time/cost/MOQ thì chưa tính lượng mua |
| **G8 — Gemini BI & RAG** | Hội thoại, follow-up, semantic tool queries, câu trả lời có references, numeric verifier/eval/usage; RAG tài liệu có ACL | Tool allowlist/schema/permission/time-cost budget; source citations giải được; abstain khi thiếu data; RAG retrieval kiểm quyền; không raw SQL tùy ý |
| **G9 — Nghiệp vụ theo dữ liệu** | G9a đơn vị/quyền/lịch; G9b sổ kho; G9c cung ứng; G9d bán/trả/giá vốn; G9e khách hàng/campaign/basket | Chọn nhánh theo sản phẩm. G9a phải có trước khi rollout đa chi nhánh; tồn mở sổ và giá vốn có căn cứ; không hồi tố lịch sử thiếu sự kiện |
| **G10 — Vận hành & mở rộng** | Nhánh vận hành P0/P1: audit/backup/restore/telemetry/load/scanning/CI/CD; nhánh P3: SSO/MFA/tenant/SaaS/CDC/Iceberg/Mobile và nghiên cứu cao | Vận hành/bảo mật chạy xuyên các giai đoạn, không chờ G9. P3 có đặc tả, dữ liệu và kiểm nghiệm riêng; không giả production readiness hay offline installer |

**Không hiểu số G là một hàng chờ tuyệt đối.** G3/G4/G8 có thể làm song song sau contract G1; G9a làm sớm nếu muốn phân tích theo cửa hàng; backup/ACL/rate limit cần cho một tính năng phải hoàn thành trước khi mở tính năng đó. G6 có thể bắt đầu từ scenario doanh thu đơn giản trước forecast nâng cao; scenario tồn cần G9b/G9c. G7 có thể làm lifecycle đề xuất từ rules hiện tại trước, rồi mở tính toán/optimization sau.

## 4. Dependency map

```mermaid
flowchart TD
  G0[G0: baseline và thông tin chính xác] --> G1[G1: metric và data contracts]
  G1 --> G2[G2: nhập và nguồn]
  G1 --> G3[G3: BI và báo cáo]
  G1 --> G4[G4: forecast và model lifecycle]
  G2 --> G4
  G1 --> G8[G8: Gemini BI có công cụ và dẫn chứng]
  G3 --> G8
  G1 --> G9A[G9a: đơn vị và quyền dữ liệu]
  G9A --> G9B[G9b: sổ kho]
  G9B --> G9C[G9c/d: mua bán, trả và giá vốn]
  G3 --> G5[G5: bất thường và cảnh báo]
  G3 --> G6[G6: What-if]
  G4 --> G7[G7: đề xuất và kết quả quyết định]
  G5 --> G7
  G6 --> G7
  G9C --> SUPPLY[Đề xuất bổ sung hàng]
  G4 --> SUPPLY
  G7 --> SUPPLY
  G1 --> OPS[G10 vận hành: triển khai xuyên suốt]
  G8 --> RAG[RAG/Agent nâng cao có ACL và đánh giá]
  G9A --> TENANT[Đặc tả tenant độc lập khi mở SaaS]
```

Mũi tên cho điều kiện chức năng đầy đủ, không yêu cầu chờ mọi ticket của giai đoạn trước. SLA vận hành, security và kiểm quyền là gate của từng tính năng, không chỉ là một đỉnh phụ trong sơ đồ.

## 5. Các work package để giao một agent mỗi lần

Các ID mới từ 40 trở đi tránh nhầm với prompt THESIS-27 và đề xuất STOCK-28…OPS-39 ở v2. Các mã v2 được giữ khi scope tương ứng vẫn hữu ích; chưa mã nào dưới đây được xem là đã chạy.

| Mã | Chặng / nguồn backlog | Phạm vi có thể giao và đầu ra xem được | API hướng đề xuất, chưa mặc định đã tồn tại | Gate chính |
|---|---|---|---|---|
| **BASE-40** | G0; A01/A03/A06 | Sửa lệch source-of-truth/metadata, xác minh scope coverage/calibration và CI status; baseline contract | Hợp đồng status hiện có, không đổi ngầm | Test contract ảnh hưởng, docs cùng kết luận source/artifact; không sửa evidence cũ |
| **METRIC-41** | G1; F11-* | Revenue/orders/units registry + version/scope + API, UI danh mục định nghĩa; nối Dashboard/Reports/context AI | `/api/v1/metrics/definitions`, `/metrics/query` | Cùng metric/version/snapshot/filter cho cùng kết quả; money/null/calendar policies; không DSL tự do |
| **QUALITY-42** | G1; F10-04…09/F9-06 | Profile cột, freshness và ngưỡng rule/contract có version, UI DQ mở rộng | `/api/v1/data-quality/profiles`, `/freshness`, `/contracts` | Không sửa Bronze; profile chính xác với null/zero/outlier; score/SLA minh bạch |
| **IMPORT-43** | G2; F8-01…04/F5-03 | Nhập XLSX/CSV, preview mapping và lưu profile, tải lỗi; tái dùng commit hiện tại | Mở rộng imports hiện có; `/api/v1/import-profiles` | Excel thật, giới hạn kích thước/sheet/formula; retry/trùng/xung đột; không auto commit |
| **SOURCE-44** | G2; F8-05…10/F25-05 | Source registry + REST connector chỉ đọc đầu tiên, jobs/lịch/cursor/health | `/api/v1/data-sources`, `/source-jobs` | SSRF/secret scopes/rate bound; cursor commit đúng; no source discovery tự truy mạng |
| **ORG-45** | G9a; F2-07/F3-* | Doanh nghiệp/cửa hàng/kho/calendar, mapping legacy và membership quyền dữ liệu | `/api/v1/locations`, `/memberships`, `/business-calendars` | Scope áp Backend và export/AI; unknown location không suy; chuẩn bị migration không đổi tenant ngầm |
| **ANALYTICS-32** | G3; F12/F13 | So kỳ, grain, drill-down/Pareto/price-volume và bộ lọc lưu | Metric query + `/api/v1/saved-views` | Tổng/chi tiết reconcile, compare đủ ngày, UI tương tác/responsive |
| **REPORT-46** | G3; F14-* | Native XLSX, templates/history, report jobs; PDF server nếu scope yêu cầu | `/api/v1/report-templates`, `/report-jobs` | Đủ dòng/cột đúng snapshot; formula injection/ACL; delivery email chưa tự bật |
| **DASH-47** | G3; F12-04…08 | Widget config và dashboard cá nhân; kéo thả sau lưu layout hoạt động | `/api/v1/dashboard-configs` | Widget có dữ liệu/hành vi thật; owner/sharing ACL và mobile layout |
| **FORECAST-33** | G4; F17-* | Category/SKU đủ history, multi-fold refit, H7/H14 rồi H30 có version protocol | Mở rộng forecast scope/target, `/api/v1/training-jobs` | Baselines/time split/no leakage/intervals; không bắt model ML luôn thắng |
| **MODEL-48** | G4; F27-01…04 | Registry/run history/promote/rollback và actuals/error monitoring | `/api/v1/models`, `/model-monitoring` | Candidate và active tách; promote có quyền, snapshot pinned; drift window và threshold được đo |
| **ANOMALY-49** | G5; F18/F16 | Robust seasonal baseline → so đối chứng model nếu đủ data; score/evidence/feedback | `/api/v1/anomalies`, `/anomaly-feedback` | False positives đo theo nhãn/kịch bản; data gaps không là doanh thu 0; seasonality có đủ history |
| **ALERTS-36** | G5; F16 | Inbox/rule config/dedupe, assignee và task open/in-progress/resolved | `/api/v1/notifications`, `/alert-rules`, `/tasks` | Đã xem khác resolved; repeat job không spam; mọi scope có quyền |
| **SCENARIO-37** | G6; F20 | So phương án giá/lượng/doanh thu, sensitivity, save/share/explanation | `/api/v1/scenarios` | Baseline và assumption pinned, không ghi DB kinh doanh, không claim causal uplift |
| **DECISION-50** | G7; F19/F24-04 | Proposal version/evidence, human approve/reject và đo outcome có hạn định | `/api/v1/decisions/proposals`, `/approvals`, `/outcomes` | Stale/unauthorized/retry guards; không tự diễn giải before-after là impact nhân quả |
| **ASSISTANT-35** | G8; F21/F27 | Hội thoại + semantic query tools chỉ đọc + structured references/numeric verifier/usage | `/api/v1/conversations`, `/assistant/query` | Quyền mỗi lượt/tool, prompt injection/abstain/eval; không arbitrary SQL và không tự ghi dữ liệu |
| **KNOWLEDGE-51** | G8; F22 | RAG tài liệu có ingest/version/chunks/ACL/retrieval/citation và eval | `/api/v1/knowledge/documents`, `/knowledge/search` | ACL trước truy xuất; citation đúng trang/đoạn/version; privacy/retention/prompt injection tests |
| **STOCK-28** | G9b; F6 | Sổ kho theo địa điểm, kiểm kê/chuyển kho và thống nhất nguồn số tồn | `/api/v1/stock-movements`, `/stocktakes`, `/stock-transfers` | Tồn đầu+phát sinh=tồn cuối, hàng đang chuyển tách khả dụng, concurrent/idempotent/cutover tests |
| **PURCHASE-29** | G9c; F6 | Nhà cung cấp, đơn mua duyệt, nhận từng phần, lead time/MOQ và trả NCC | `/api/v1/suppliers`, `/purchases`, `/goods-receipts` | Chỉ nhận hàng mới tăng tồn, không nhận trùng; không đánh đồng PO với thanh toán |
| **SALES-30 / FINANCE-31** | G9d; F5/F6 | Đơn vận hành mới, hủy/trả, giá vốn theo thời điểm, doanh thu thuần/lợi nhuận gộp | Mở rộng Sales; `/returns`, `/costing`, `/profit-reports` | Không trừ lại lịch sử import; return không vượt sold; thiếu cost không coi =0; fixed money rules |
| **REPLENISH-34** | G7+G9; F6/F19 | Gợi ý lượng bổ sung theo forecast quantity, tồn khả dụng/hàng về, ràng buộc | `/api/v1/replenishment/proposals` | Lead time/safety stock/MOQ/cost đúng nguồn; human approval; tạo PO draft chống trùng |
| **CUSTOMER-38** | G9e; F7/F15/F23 | Customer tùy chọn/RFM/cohort/campaign + basket từ đơn hiện có nếu đủ | `/api/v1/customers`, `/campaigns`, `/basket-analysis` | PII/retention/quyền, anonymous sale được; basket có thể làm trước customer model |
| **OPS-39** | Xuyên G1–G10; F26/F28 | Central audit, backup/restore proof, telemetry, executable browser CI/load/scanning | `/api/v1/operations/*` chỉ khi admin UI cần | Restore trên môi trường riêng, API latency/load có số đo; no credential leakage; không claim remote CI từ config |
| **ADVANCED-52** | G10 nghiên cứu; F17/F20/F24 | Hierarchy/reconciliation/intermittent/ensemble, Monte Carlo/optimization, causal methods | Đặc tả theo nghiên cứu, không tạo endpoint rỗng | Có data/assumptions/baselines/eval độc lập; không gộp thành một “AI siêu cấp” |
| **ENTERPRISE-53** | G10 enterprise; F2/F25/F26/F29 | SSO/MFA, tenant isolation, integration API keys/webhooks/quotas, SaaS billing nếu chọn | Contract riêng theo provider và tenant model | Không namespace-as-tenant; isolation tests mọi read/write/AI/export; TLS/secret/retention/incident plans phù hợp |
| **MOBILE-54** | G10; F30 | React Native/Expo trên shared FastAPI, native auth/dashboard/forecast/push theo scope | Dùng chung `/api/v1`, device endpoints chỉ khi cần | Không tạo Backend mới; test thiết bị/offline/biometric đúng cơ chế; responsive Web không tính hoàn tất |

Các work package lớn tiếp tục tách theo acceptance trước khi giao. Đặc biệt FORECAST-33, ENTERPRISE-53 và ADVANCED-52 không được giao một agent làm toàn bộ trong một turn; chọn một target/horizon/provider/nghiên cứu cụ thể rồi nghiệm thu.

## 6. Dữ liệu cho từng nhánh

| Nhánh | Đầu vào đã có / cần thêm | Quy tắc triển khai |
|---|---|---|
| Metric/BI/basket | Order lines, ngày, sản phẩm/category và revenue hiện có | Dùng nguồn hiện tại; basket theo cùng order không cần tự tạo customer ID |
| Forecast category/SKU | Lịch sử đủ dài theo series, trạng thái active và calendar đáng tin | Xác định ngày không bán/thiếu/đóng cửa/stockout; không mặc định mọi missing=0 |
| Store BI/RLS | FK cửa hàng/kho và mapping có căn cứ | Dữ liệu legacy chỉ có channel chưa đủ; giữ unknown và báo độ phủ dimension |
| Replenishment/stockout risk | Quantity forecast, tồn ledger, lead time/safety stock/MOQ/đơn đang về và đơn vị mua | Thiếu tham số để null/chưa đủ điều kiện, không bịa quantity từ revenue share |
| Profit | Opening valuation/receipts/sales/returns và cost snapshots | Thiếu giá vốn lịch sử để unknown/coverage, không lấy current cost áp mọi đơn cũ |
| Customer/marketing | IDs được phép dùng, campaign/coupon/exposure/cost/outcomes | Generator nghiên cứu mới có provenance; không nhúng khách giả vào namespace hiện tại |
| What-if/causal | Baseline và assumptions; causal cần treatment/control/exposure phù hợp | Tách scenario giả định, thống kê mô tả và causal claim; không bịa thí nghiệm |
| RAG | Tài liệu nghiệp vụ có quyền sử dụng/ACL/version | Tài liệu dán không có citation đầy đủ chưa thành nguồn nghiên cứu đã xác minh |

Nếu cần dữ liệu bổ sung, tạo generator có seed/quan hệ/thời điểm/expected assertions và QA fixtures riêng. Giữ bản nguồn v2.1 lịch sử; tạo nguồn nghiên cứu tiếp theo/mốc cutover thay vì ghi đè. Không chặn toàn đồ án vì chưa có enterprise `REAL_DATA`.

## 7. Trách nhiệm và cách giao việc

Tên agent là vai trò đề xuất, không phải chứng nhận tool/model đã hoạt động: Codex điều phối/review contract; Backend/Data/ML có thể giao một coding agent phù hợp; Frontend/UX giao agent khác nếu người dùng dùng hai công cụ. Không tự gửi prompt sang chat/công cụ bên ngoài.

| Vai trò | Trách nhiệm |
|---|---|
| Điều phối/domain | Chọn ticket, chốt metric/policy/edge cases/dependency; quản lý source-of-truth và review evidence |
| Backend/Data | Migration, model/service, permission/transaction, pipeline/Metric API, test pytest và fixture isolation |
| ML/AI | Protocol, baselines, leakage/intervals/eval, tool/LLM/RAG controls và reproducible artifacts |
| Frontend/UX | Design tokens/UI flow, API integration, states, responsive/accessibility, biểu đồ/bảng/form và browser evidence |
| QA/integration | Kiểm contract và workflow xuyên module, regression/concurrency/migration, đối chiếu số liệu và report findings |

Một ticket có một người chịu trách nhiệm end-to-end. Chỉ chia BE/FE song song khi đã có contract và file ownership; migrations/shared schema/docs trạng thái chỉ có một writer tại một thời điểm. Không tự tạo nhiều folder/module rỗng theo danh mục.

## 8. Thiết kế UI và tiêu chí nghiệm thu chung

- Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và skill thiết kế phù hợp trước khi làm UI. Giữ logo/tokens; mỗi chặng có layout phù hợp nghiệp vụ, bảng lọc/tìm/trang thật, drill-down/breadcrumb và liên kết căn cứ.
- Tiếng Việt đúng dấu, màu/spacing/type nhất quán, biểu đồ có đơn vị và chú giải; desktop/tablet/mobile, keyboard/focus-visible; kiểm ảnh thật sau sửa cuối. Loading/Empty/Error/Success và trạng thái action pending/disabled/forbidden phải phản ánh server.
- Không nhãn demo/giả lập/mock hoặc API/model/KPI/Parquet trên sản phẩm; không KPI hardcode/mock fallback. Metadata/provenance và AI context vẫn đúng, trả lời trung thực nếu được hỏi nguồn.
- `/api/v1` có Pydantic contract/version/errors, authorization ở Backend, Decimal money, pagination/scope bounds; không secret/stack trace/path lộ ra client. Chức năng tiền/tồn có atomicity/idempotency/concurrency tests.
- Full checks theo phạm vi: Backend pytest; UI lint/typecheck/build + browser; data/ML/LLM có acceptance nghiên cứu riêng. Chỉ báo PASS sau lệnh thật và quan sát output sau lần sửa cuối; không biến list tính năng hoặc HTTP 200 thành functional acceptance.
- Mỗi ticket M0 baseline → M1 policy/contracts/design → M2 Backend/test → M3 UI → M4 integration/data/AI → M5 verification → M6 handover. Báo tiến độ theo mốc, nêu code/evidence/NOT_RUN/blocker trung thực.
- Bảo vệ admin/DB/namespace/Gold/model; chỉ migration/import/retrain vào nơi đúng scope, có snapshot/rollback phù hợp. Không reset user/secret, đổi cổng hoặc kill ứng dụng khác. Web bàn giao duy nhất `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`. Không push/deploy mặc định.

## 9. Bước tiếp theo đề xuất

**Chặng kế tiếp là G0 → METRIC-41**, mở đầu bằng sửa lệch metadata/docs có ảnh hưởng rồi tạo Semantic KPI Layer nhỏ cho revenue/orders/units. Đây là nền dùng chung cho BI, Gemini và quyết định nên ưu tiên sau bản đồ mới; khác với v2 đề xuất đi thẳng vào STOCK-28.

Đầu ra nhìn thấy: danh mục định nghĩa chỉ số bằng ngôn ngữ dễ hiểu trong vùng quản trị, API query có version/scope, Dashboard/Reports/context AI truy cùng định nghĩa; có test đối chiếu và ảnh UI. QUALITY-42/IMPORT-43 và ASSISTANT-35 có thể tiếp nối để vừa tăng tính thực dụng vừa tăng khả năng AI. Nếu ưu tiên quản lý đa cửa hàng, ORG-45 chạy sớm song song sau contract G1, trước dashboard cửa hàng hoặc per-row access.

Lượt này chỉ chuẩn bị kế hoạch; chưa soạn prompt thực thi toàn bộ 206 mục và chưa chạy các ticket. Khi triển khai, giao **một prompt cho một work package**, giữ việc học thuật THESIS-27 ở trạng thái để sau theo yêu cầu người dùng.
