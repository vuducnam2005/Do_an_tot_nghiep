# Kế hoạch sản phẩm đầy đủ và Dashboard điều hành — v4

> **Trạng thái ưu tiên (`SUPERSEDED_BY_THESIS_FOCUS`, 2026-12-06/07):** Kế hoạch mở rộng 45 prompt và ma trận `D01–D20` ngang hàng bên dưới được **giữ nguyên làm hồ sơ lịch sử và bản đồ phụ thuộc**, nhưng **ưu tiên sản phẩm hiện hành đã được thu gọn đúng trọng tâm đề tài** theo đợt `THESIS-FOCUS-CLEANUP` ([SCOPE_AND_PROGRESS.md](../qa/THESIS-FOCUS-CLEANUP/TFC_20261206_2216/SCOPE_AND_PROGRESS.md)): giữ vững chuỗi cốt lõi *Nhập dữ liệu → Kiểm tra/chuẩn hóa → Phân tích → Dự báo → Đề xuất quyết định → Giải thích bằng AI → Xuất báo cáo*, thanh điều hướng **6 nhóm** với tên hiển thị **Bán Lẻ Thông Minh**, hợp nhất luồng trùng và đưa các phân hệ mở rộng/hạ tầng về đúng vị trí phụ/quản trị.

> **2026-11-24 — PLAN_AND_PROMPTS_READY, NOT_IMPLEMENTED.** Cập nhật theo yêu cầu mới nhất: xây hệ thống đầy đủ theo bản đồ chức năng, có dashboard siêu tổng quan theo ảnh và chia từng bước để giao coding agent.

## 1. Các tài liệu dùng để triển khai

- [Đặc tả Dashboard, 20 khối và nguồn dữ liệu](DASHBOARD_OVERVIEW_SPEC_V4.md).
- [45 prompt đã soạn, đúng thứ tự và phụ thuộc](PROMPT_CATALOG_V4.md).
- [Manifest task/dependency/mapping 206 mục](PROMPT_BACKLOG_V4.json).
- [Quy tắc chung cho coding agent](prompts/v4/PROMPT_RULES.md).
- [Audit source hiện tại](FEATURE_AUDIT_V3.md), [206 mục gộp từ 30 nhóm](FEATURE_BACKLOG_V3.md), [tài liệu gốc](evidence/feature_map_20261124/SOURCE_FEATURE_MAP.txt).
- [Ảnh tham chiếu được lưu trong repo](evidence/dashboard_reference_20261124/user-dashboard-reference.png).

V4 thay **thứ tự triển khai** v3 và thêm đặc tả overview/prompt cụ thể. Kết luận audit v3 vẫn là bằng chứng tại thời điểm đã kiểm; việc thêm plan/prompt không chuyển feature sang “đã hoàn thành”. Không bắt đầu THESIS-27 hoặc đóng sản phẩm chỉ vì RELEASE-26 có gói ZIP.

## 2. Phạm vi người dùng đã yêu cầu

Mục tiêu dài hạn bao gồm toàn bộ bản đồ chức năng: quản trị/tổ chức/quyền; danh mục; giao dịch; kho/cung ứng; khách hàng; Data Platform/ingestion/lakehouse/quality/semantic metrics; dashboard/BI/reports; marketing; cảnh báo; predictive ML/anomaly; decision/What-if; Gemini/RAG/product agents; recommendation/causal; API/security/MLOps/LLMOps/DevOps; SaaS và Mobile.

Các nhánh nâng cao đều có vị trí trong chuỗi, không bị xóa khỏi kế hoạch vì đây là đồ án. Mỗi nhánh có dữ liệu/phương pháp/provider/infrastructure riêng cần xác minh, không hứa tất cả chạy ngay trong một prompt. Yêu cầu xây chức năng không đồng nghĩa tự mua dịch vụ, gửi email cho khách, đặt hàng, charge tiền hoặc deploy hạ tầng khi chưa có cấu hình/ủy quyền tương ứng.

Chưa có dữ liệu doanh nghiệp không ngăn phát triển. Dùng dữ liệu tổng hợp có seed/quan hệ/expected results, giữ provenance chính xác và phân biệt hiệu quả nghiên cứu với hiệu quả doanh nghiệp thật. Không ghi dữ liệu thật giả vào UI hoặc sinh số liệu hardcode để lấp widget.

## 3. Dashboard là màn hình trung tâm, phải nâng sớm

Dashboard hoàn chỉnh theo ảnh gồm:

1. Shell/sidebar/header và quyền điều hướng toàn hệ thống.
2. Bộ lọc kỳ/cửa hàng/danh mục/sản phẩm/kênh, so kỳ, refresh/export.
3. Dải trạng thái dữ liệu: kỳ/số ngày, nguồn, quy mô, cập nhật cuối và đủ điều kiện dự báo.
4. Sáu cards có phân cấp: doanh thu, số đơn, sản lượng, giá trị đơn trung bình, tăng trưởng và chỉ số dự báo đúng định nghĩa.
5. Trend actual/comparison/forecast/interval, lựa chọn metric và ngày/tuần/tháng có API.
6. Top sản phẩm; cơ cấu danh mục; hiệu suất cửa hàng; đề xuất/việc ưu tiên; chất lượng; dự báo; cảnh báo; mục tiêu và kết quả quyết định.
7. Drill-down xuyên module, saved views/builder theo quyền và các layout đọc được trên mobile.

**Không chờ 45 bước mới có giao diện đẹp.** Prompt02 nâng ngay phiên bản overview dùng nguồn hiện tại; prompt03–05 hoàn thiện metric/filters/branch; mỗi module sau bổ sung widget, và Prompt45 kiểm tích hợp cuối. Những khối chưa đủ Backend/data không được đặt số mẫu hoặc menu placeholder. “Chưa có dữ liệu” chỉ cho capability đã được thực hiện thật.

Ảnh không có thẩm quyền định nghĩa số liệu: accuracy97,4%, confidence98%, interval95%, horizon30, 1.240 sản phẩm hoặc sync15phút đều cần implementation/evidence riêng. Quy tắc chi tiết và hợp đồng từng D01–D20 nằm trong [spec](DASHBOARD_OVERVIEW_SPEC_V4.md).

## 4. Mười đợt giao sản phẩm

| Đợt | Prompt | Phần hoàn thiện | Kết quả nhìn thấy |
|---|---|---|---|
| **A — Nền và giao diện ngay** | 01–04 | Baseline/status đúng; overview theo ảnh; KPI dùng chung; filters/so kỳ/biểu đồ | Tổng quan mới tại cổng3000, chưa cần chờ toàn bộ phân hệ |
| **B — Tổ chức và nền dữ liệu** | 05–11 | Địa điểm/quyền; catalog/pricing; XLSX/mapping; connectors/jobs; catalog/snapshots/DQ | Branch scope đúng, nhập linh hoạt, tiến độ và chất lượng có căn cứ |
| **C — BI và cá nhân hóa** | 12–14 | So sánh/đóng góp/Pareto/price-volume/targets; Excel/PDF/templates; dashboard builder | Từ tổng quan mở được phân tích/đơn/báo cáo đúng filter và lưu layout |
| **D — Predictive AI** | 15–19 | Multi-fold forecasts/category/SKU/store/horizons; model registry/monitoring; anomaly/alerts/tasks | Dự báo/sai số/cảnh báo có đánh giá, notification và việc cần làm thật |
| **E — Gemini BI/RAG/Agent** | 20–23 | Hội thoại/tools/citations; prompt/eval/usage; RAG ACL; product runs/approval/cancel | Hỏi từ widget và nhận câu trả lời có căn cứ/quyền/budget |
| **F — Phương án và quyết định** | 24–25 | What-if/save/compare; proposal/approve/reject/outcomes | So phương án, chọn và theo dõi quyết định có lịch sử |
| **G — Vòng nghiệp vụ cung ứng** | 26–30 | Sổ kho/chuyển/kiểm kê; nhà cung cấp/mua/nhận; bán; trả/giá vốn; replenish | Dashboard tồn/lợi nhuận/nhập hàng và lượng gợi ý có căn cứ |
| **H — Khách hàng và nghiên cứu sâu** | 31–36 | RFM/cohort/marketing/recommender; causal; hierarchical/probabilistic ML; optimization | Các góc nhìn khách hàng/chiến dịch/phương án nâng cao, có kiểm nghiệm |
| **I — Enterprise và vận hành** | 37–43 | Audit/restore/telemetry/CI; account recovery/SSO/MFA; tenant/SaaS; database/CDC; advanced lakehouse | Quản trị tổ chức/hệ thống đầy đủ theo điều kiện provider/infra thực tế |
| **J — Đa nền tảng và tích hợp** | 44–45 | Native Mobile dùng shared API và nghiệm thu dashboard/toàn hệ thống | Web/Mobile dùng cùng định nghĩa/quyền, hệ thống được kiểm theo từng mục |

Đây là các đợt theo mục đích giao sản phẩm, không có nghĩa mọi task phải chờ cả đợt trước. Ví dụ Assistant20 có thể làm sau Metric03/Analytics12; Purchase27 cần Stock26, không bắt chờ toàn bộ What-if engine. Native Mobile44 chỉ cần API liên quan ổn định, không phụ thuộc đã có thuê bao trả tiền hoặc Iceberg.

**Bảo mật/backup/quyền không đợi đợt I.** Mọi module phải có kiểm soát cần thiết ngay khi mở chức năng; 37–43 gom phần nền sâu và nghiệm thu chuyên biệt. Có thể làm OPS/Audit song song từ đầu sau contract khi phù hợp.

## 5. Thứ tự gửi prompt

Gửi **một tệp prompt mỗi lần** cho agent có workspace. Mỗi prompt yêu cầu đọc bộ rule chung trong repo; không cần dán 45 prompt cùng lúc hoặc tự tạo 45 chat. Đọc [catalog](PROMPT_CATALOG_V4.md) để biết prerequisite và file.

Ba bước đầu đã soạn sẵn:

1. [Prompt01 BASE-40 — metadata/baseline/contracts](prompts/v4/01-BASE-40-baseline-contracts.md).
2. [Prompt02 OVERVIEW-55 — dashboard mới theo ảnh](prompts/v4/02-OVERVIEW-55-dashboard-wave-a.md).
3. [Prompt03 METRIC-41 — chỉ số thống nhất](prompts/v4/03-METRIC-41-semantic-metrics.md).

Handover của prompt trước cần có source/checks/evidence thực tế. Nếu một dependency đã có ở code mới, agent xác minh và tái dùng, không buộc làm lại chỉ vì chưa mang đúng task name. Nếu chưa có, ghi rõ prerequisite còn thiếu, không dùng mock để lách. Chỉ đánh trạng thái hoàn thành khi đúng scope prompt đã kiểm.

Mỗi prompt làm M0–M6: baseline → domain/contracts/design → Backend/test → UI → integration/dashboard/AI → checks → handover. Progress cập nhật từng mốc, không tick xong từ kế hoạch. Ghi rõ `NOT_RUN`, `NOT_LIVE_VERIFIED`, `NOT_VALIDATED` cho phần chưa có bằng chứng.

## 6. Theo dõi đủ 206 mục và 20 khối

`PROMPT_BACKLOG_V4.json` giữ 45 task, dependencies, input sections, scope, acceptance, dashboard integration và trạng thái ban đầu. `feature_mapping` ánh xạ mỗi ID audit v3 tới một prompt chịu trách nhiệm chính và các prompt hỗ trợ. `dashboard_mapping` ánh xạ D01–D20 tới các prompt tạo/nối khối đó.

Mapping là traceability của kế hoạch, không là chứng nhận mỗi bullet ở bản gốc đã code. 206 là các mục gộp từ 30 nhóm; cùng một ID có thể cần nhiều sub-deliverables. Trạng thái `CODE_PRESENT/PARTIAL/NOT_FOUND_IN_REVIEW` là audit ngày2026-11-24, không đổi khi chỉ viết prompt. Prompt45 đối chiếu lại từng mục với implementation/evidence mới và ghi rõ những capability còn thiếu hoặc chưa đủ điều kiện.

Các prompt rộng như35/36/41/42/43 cần chốt sub-scope ở M1, thực hiện theo capability/provider/phương pháp và ghi phần chưa hoàn thành. Không đặt một interface rỗng cho mọi connector/algorithm rồi báo tính năng đủ.

## 7. Cấu trúc mã nguồn cần giữ

```text
apps/web/                  Web Next.js, trang/module/component/typed client
services/api/app/modules/  Nghiệp vụ FastAPI theo module khi triển khai
services/api/app/ml/       Feature/training/evaluation/forecast/artifacts
services/api/app/ai/       Context/provider/guardrails, mở tools/RAG theo đợt
services/api/app/data_pipeline/  Bronze/Silver/Gold và contracts/lineage
services/api/tests/        Pytest theo module, môi trường DB có guard
scripts/                  Dev/check/migration helpers/generator/tools nhỏ
data/                     Nguồn và artifacts có classification/version
infra/                    Cấu hình hạ tầng được triển khai thật
docs/orchestration/       Plan/prompt/progress/handover/evidence
```

Không scaffold sẵn tất cả module trống; thêm `metrics`, `sources`, `organizations`, `notifications`, `scenarios`… khi task đó thực hiện và đúng cách tổ chức hiện hành. Không tạo Backend thứ hai hoặc truy DB từ browser. Mobile sau này dùng cùng FastAPI.

## 8. Dữ liệu và nghiệm thu

- Giữ nguồn/namespace hiện có, admin, Bronze/Gold/model pointers và ZIP phát hành; mọi cutover/migration dữ liệu có staging/reconcile/rollback đúng phạm vi. Không trừ lại 730 ngày Sales từ tồn snapshot.
- Giao diện dễ hiểu, tiếng Việt đúng, logo/tokens đồng bộ; không chú thích demo/giả lập/API/model/Parquet hoặc hardcode con số. Provenance/schema/context AI/docs vẫn trung thực. Không tuyên bố số nghiên cứu synthetic là hiệu quả doanh nghiệp thật.
- Cash/discount/tax/cost/returns/inventory có policies/Decimal/atomicity/idempotency/concurrency tests. KPI cùng definition/version/snapshot/filter; forecast không vượt source scope; model/LLM/causal/optimizer có baseline/evaluation phù hợp.
- Phần nhận cấu hình nhà cung cấp ngoài phải phân biệt code-tested và live-verified. Không gửi thông điệp/đặt hàng/charge dịch vụ tự động do một yêu cầu xây tính năng.
- Backend thay đổi có pytest; UI quan trọng lint/typecheck/build và browser sau sửa cuối; test data/job/model paths cô lập. Screenshot thực 1920/1440/1280/768/375 và zoom200; keyboard/reduced motion/error/fault/race/snapshot/RBAC tests theo module.
- Web bàn giao giữ `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`. Không đổi3001/3002, reset admin, lộ key hoặc tự push/deploy. Cổng tạm chỉ để test cô lập, không giao người dùng như một bản sản phẩm thứ hai.

## 9. Trạng thái lượt chuẩn bị

Đã đọc ảnh và source/design docs hiện hành, tra skill thiết kế có lọc kết quả không phù hợp, lưu ảnh tham chiếu bền vững và soạn toàn bộ bộ prompt. **Chưa chạy Prompt01 hoặc sửa UI/Backend/DB/runtime trong lượt này.** Không dùng 3 probe HTTP của audit v3 như kiểm chứng dashboard mới.

Các file nội dung đã chuẩn bị được kiểm cấu trúc/link/mapping/dependency và ghi tại [PROMPT_VALIDATION.json](evidence/dashboard_reference_20261124/PROMPT_VALIDATION.json), kèm danh sách61 tệp tạo/sửa và các lệnh đã dùng. Có45 prompt thực thi, README/rule dùng chung, plan/spec/catalog/manifest, ảnh/evidence và các tài liệu trạng thái. Đây là kiểm tài liệu, không thay pytest/build/browser của tính năng chưa được code. Công cụ subagent không khả dụng do model kế thừa không được hỗ trợ, nên không có second-agent review độc lập.

Bắt đầu bằng Prompt01, sau đó Prompt02 để có giao diện mới sớm. Người dùng có thể theo dõi từng mốc/ticket trong catalog và các progress file; phần còn thiếu tiếp tục nằm trong kế hoạch thay vì bị coi là kết thúc đồ án.
