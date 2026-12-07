# DS-06 — Triển khai Hỗ trợ quyết định có căn cứ

## A. Task Metadata

- **Task ID: DS-06. Priority P1.** Giao **một agent duy nhất**, Claude Code **hoặc** Antigravity, làm tuần tự Backend → Frontend → tests → bàn giao.
- Workspace: `D:/luufilecode/DoAnTotNghiep`. Ngày tạo: **2026-11-22, Asia/Saigon**. Status **READY_FOR_HANDOFF**; chưa triển khai DS-06.
- Branch `main`, HEAD **UNBORN**, mọi file chưa tracked. Baseline: `docs/orchestration/evidence/DS_06_BASELINE.json`; kiểm chứng: `DS_06_PRECHECK.json` cùng thư mục. Không dùng Git diff trống để kết luận workspace sạch.
- Bảo toàn Dashboard/Analytics/Data Quality/Forecast/Assistant và kết quả AI-QA-05. Không xây lại các module đã có.

## B. Business Context

Người dùng đã xem demo và muốn phát triển tiếp phần **Hỗ trợ quyết định**. Hiện `/decisions` là placeholder. Đợt này biến nó thành màn hình thật: nêu dấu hiệu cần xem xét, số liệu làm căn cứ và gợi ý kiểm tra tiếp theo.

Đây là **quy tắc thống kê tham khảo**, không phải mô hình AI, không phải nguyên nhân đã được chứng minh và không tự đưa ra quyết định vận hành. Không có tồn kho, giá vốn hoặc lead time nên chưa tính số lượng nhập hàng/lợi nhuận. Người quản lý tự xem xét hành động; task không có lưu/duyệt quyết định giả.

## C. Current System Context

Đọc trước, chỉ nạp phần liên quan:

1. `AGENTS.md`, `apps/web/AGENTS.md`, instructions lồng nhau; `docs/REPOSITORY_STRUCTURE.md`, `DESIGN_SYSTEM.md`, `UNCONFIRMED_REQUIREMENTS.md`.
2. `docs/orchestration/PROJECT_CONTEXT.md`, `TASK_BOARD.md`, `CURRENT_STATE.md`, `HANDOFF_PROTOCOL.md`; bàn giao `handovers/AI-QA-05.md` và precheck DS-06.
3. `services/api/app/modules/analytics/{repository,schemas,router,service}.py`; `core/{config,errors}.py`, `app/main.py`. Tìm mọi caller khi đổi shared code.
4. `apps/web/src/app/decisions/page.tsx`, `components/layout/nav-items.ts`, màn hình analytics/assistant, UI primitives, `lib/api/client.ts`, `lib/formatters/retail.ts`, `types/dashboard.ts`.
5. `services/api/tests/conftest.py`, tests analytics/AI; `apps/web/tests/{unit,e2e}/`, `apps/web/package.json`, `scripts/check.ps1`, `.github/workflows/ci.yml`. Đọc Next.js guide liên quan trong `apps/web/node_modules/next/dist/docs/` trước sửa Web.

Skills tại `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-domain-analysis`, `retail-api-development`, `retail-analytics-engineering`, `retail-frontend-design`, `retail-dashboard-builder`, `retail-quality-assurance`; React/performance và Playwright khi áp dụng. Graphify cũ chỉ hỗ trợ định hướng, xác minh bằng source; không rebuild semantic trả phí.

Codex vừa chạy lại **95 pytest passed, 2 warnings**, kiểm tra **SDK thật offline5/5** với socket bị chặn; source/docs AI-QA-05 khớp119/119, data/model26/26. Lượt chuẩn bị này **chưa chạy lại** Web unit/lint/typecheck/build/browser; kết quả12 unit và33 browser checks thuộc bàn giao AI-QA-05. Gemini network thật chưa gọi.

Demo đang có14 ngày `2026-11-01..14`, tổng doanh thu19.126.000 VND. Theo dữ liệu hiện tại,7 ngày cuối10.178.000 so7 ngày trước8.948.000, tăng khoảng13,75%: **không được dựng cảnh báo giảm doanh thu cho demo này**. Đây là ví dụ đối chiếu, tuyệt đối không hardcode số này vào implementation/test của sản phẩm.

## D. Objective

Triển khai GET FastAPI `/api/v1/recommendations/overview` và trang Web `/decisions` với **ba quy tắc có thể giải thích**. Mọi nhận xét có scope, số liệu căn cứ, công thức/ngưỡng và hành động kiểm tra phù hợp; không đủ dữ liệu thì nói rõ.

Làm code thực, kiểm thử và cập nhật tiến độ; không chỉ thiết kế sơ đồ hoặc trả thêm kế hoạch.

## E. In Scope

- Module thật `services/api/app/modules/recommendations/`, tái sử dụng analytics repository hiện có.
- Ba quy tắc: doanh thu giảm, tỷ trọng doanh thu sản phẩm đứng đầu, tỷ trọng doanh thu danh mục đứng đầu.
- Bộ lọc cửa sổ7/14/30 ngày, ngày kết thúc và danh mục; mặc định7 ngày tính đến ngày cuối nguồn dữ liệu.
- Trang `/decisions` với kết quả, căn cứ, trạng thái không kích hoạt/không đủ dữ liệu/không áp dụng, responsive và lỗi đầy đủ.
- Unit/API/browser tests, docs quy tắc và ghi các ngưỡng vào giả định chưa được doanh nghiệp xác nhận.

## F. Out of Scope

- Không gọi Gemini, ghép forecast vào context, retrain/promote model, dự báo tồn kho hoặc lượng nhập hàng.
- Không thêm PostgreSQL/Auth/Mobile, workflow approve/reject, ghi nhận phản hồi bền vững, lịch chạy nền hoặc notification.
- Không thay KPI, tiền tệ, Silver/Gold/pipeline hiện có; không thêm Backend Node, rule-engine framework hoặc module rỗng.
- Không commit/push/merge/deploy, đọc/sửa `.env` thật hoặc thực hiện thao tác tài khoản/billing.

## G. Implementation Requirements

### M0 — Khảo sát, baseline và hợp đồng

- Kiểm tra Git/source so baseline, instructions và mọi caller liên quan. Đọc thay đổi mới trước sửa; không reset/clean/stash hay ghi đè công việc khác.
- Tạo `docs/orchestration/progress/DS-06.md`, snapshot đầu task và hash dữ liệu/model. Ghi mapping thư mục và schema mục H trước implementation.
- Kiểm tra server demo đang chạy trước khi dùng cổng/build output. Không kill process của người dùng hoặc ghi đè build đang serve mà không quản lý việc khởi chạy lại; ưu tiên môi trường/cổng kiểm thử riêng, ghi rõ cách thực hiện.

### M1 — Nguồn dữ liệu, scope và độ phủ ngày

- Dùng `resolve_analytics_repository(settings)`; không HTTP vòng về chính API, không đọc Parquet ở browser và không nhận số KPI từ client.
- Lấy metadata nguồn qua analytics repository: available date range/categories. `as_of_date` mặc định **ngày cuối dữ liệu**, không dùng ngày máy. Cùng một `window_days=W`, kỳ hiện tại `[E-W+1,E]`, kỳ trước `[E-2W+1,E-W]`, biên inclusive, không overlap. Category áp dụng giống nhau cho cả hai kỳ.
- Tái dùng `get_business_analytics` để lấy hai kỳ và metadata, tối đa ba lần gọi đơn giản; không dựng tầng repository/factory mới nếu không cần. Không tính lại order count bằng cộng số đơn ngày.
- Không âm thầm clamp ngày request vào ngày có dữ liệu. Request ngoài nguồn vẫn giữ scope đã hỏi; trả EMPTY/thiếu độ phủ tương ứng. Validate date arithmetic trước để không underflow/overflow ngày Python.
- Kiểm tra sự nhất quán classification/currency/source layer và `updated_at` nếu có giữa các kết quả đọc. Nếu phát hiện nguồn đổi hoặc số liệu mâu thuẫn, trả503 `DECISION_CONTEXT_INVALID`, không trộn hai nguồn để ra gợi ý. Không tuyên bố kiểm tra này là transaction/atomic publish đầy đủ.
- Độ phủ = **số ngày distinct thực có điểm dữ liệu trong đúng kỳ/phạm vi**. Đủ độ phủ chỉ nghĩa có quan sát mỗi ngày; không chứng minh dữ liệu nghiệp vụ đầy đủ. Không tự điền ngày vắng thành0. Với category không bán ngày nào đó, vẫn không tự kết luận ngày thiếu là0 hoặc dữ liệu bị mất.
- Nếu daily series trùng ngày hoặc tổng daily/product/category breakdown không khớp total của cùng analytics result, xử lý fail-closed503 DECISION_CONTEXT_INVALID; không âm thầm sửa KPI. Giữ mức precision hiện có, không đổi schema tiền tệ của analytics trong task.

### M2 — Ba quy tắc thuần Python, có căn cứ

Ngưỡng dưới đây là **DEMO_CONVENTION**, chưa được doanh nghiệp phê duyệt. Khai báo constants/rule version ở Backend, trả về API và hiển thị UI; không thêm màn hình chỉnh ngưỡng hoặc config framework.

**R1 — `REVENUE_DECLINE`:**

- Chỉ đánh giá khi **cả hai kỳ đều có đủ W ngày distinct**, cùng currency/provenance và doanh thu kỳ trước >0.
- `change_percent = (current_revenue - previous_revenue) / previous_revenue * 100`.
- Kích hoạt khi **giảm từ10% trở lên**, tức `change_percent <= -10`. Không so sánh trên số đã làm tròn để hiển thị.
- Kỳ trước=0 → phần trăm **null**, trạng thái INSUFFICIENT_DATA, lý do ZERO_PREVIOUS_REVENUE; không trả0%, inf hoặc nói tăng vô hạn. Kỳ hiện tại có bản ghi doanh thu0, kỳ trước>0 và đủ ngày → giảm100%, xử lý đúng.
- Thiếu ngày/kỳ → INSUFFICIENT_DATA và số ngày quan sát/thời gian cần thêm. Gợi ý kiểm tra độ phủ, chương trình bán hàng, kênh/danh mục; không khẳng định nguyên nhân hoặc tự đề nghị giảm giá.

**R2 — `PRODUCT_REVENUE_CONCENTRATION`:**

- Trong kỳ hiện tại, chọn sản phẩm doanh thu cao nhất; denominator là **tổng doanh thu của toàn scope hiện tại**, không phải tổng top5.
- `share_percent = product_revenue / current_revenue * 100`; kích hoạt **>=40%**. Revenue denominator=0 → share null, INSUFFICIENT_DATA.
- Tie-break xác định, ví dụ `(-revenue, product_id, product_name, category)`, không phụ thuộc thứ tự rows đầu vào. Trả đúng product id/name, doanh thu, tổng scope và tỷ trọng.
- Nhãn là “Doanh thu tập trung vào một sản phẩm”, chưa phải chứng minh rủi ro kinh doanh hay lợi nhuận cao. Gợi ý xem thêm đóng góp sản phẩm khác/chất lượng dữ liệu, không tính số lượng nhập.

**R3 — `CATEGORY_REVENUE_CONCENTRATION`:**

- Tương tự R2 trên category breakdown, kích hoạt **>=60%**; tie-break tên category ổn định.
- Khi user đã lọc một category, rule này **NOT_APPLICABLE**, lý do CATEGORY_FILTER_ACTIVE; không phát gợi ý giả vì scope tự nhiên có100% một danh mục.
- Không lọc category và nguồn thực chỉ có một category thì có thể hiện tỷ trọng100% như quan sát, kèm giới hạn; không khẳng định doanh nghiệp đang gặp rủi ro đã xác nhận.

Quy tắc chung:

- Ba rule có trạng thái `TRIGGERED | NOT_TRIGGERED | INSUFFICIENT_DATA | NOT_APPLICABLE`. Tối đa một nhận xét kích hoạt mỗi rule, tổng tối đa ba; thứ tự rule cố định R1→R2→R3.
- R2/R3 có thể mô tả tỷ trọng **trên doanh thu quan sát được trong kỳ** dù kỳ chưa đủ ngày; phải hiện độ phủ và giới hạn. Không được trình bày như toàn kỳ đã đầy đủ.
- Kỳ hiện tại không có bản ghi → response EMPTY, cả ba rule INSUFFICIENT_DATA/CURRENT_PERIOD_EMPTY, không có nhận xét kích hoạt. Bản ghi hợp lệ có giá0 không tự coi là empty.
- Kỳ hiện tại có bản ghi, rule chỉ rõ không áp dụng/thiếu dữ liệu không phải lỗi hệ thống. Không có rule kích hoạt **không đồng nghĩa kinh doanh khỏe mạnh hoặc không có rủi ro**.
- Dùng Decimal hoặc so sánh nguyên tương đương ở ngưỡng; chỉ round tỷ lệ để hiển thị (hai chữ số). Các con số là output thống kê, không có “độ tin cậy AI”, confidence score hoặc nguyên nhân bịa.
- Service thuần nhận analytics/models và trả evaluation, dễ test; router chỉ validate/resolve service/return schema. Không dựng generic plugin engine.

### M3 — API schema và tích hợp

- Triển khai mục H bằng Pydantic trước, đăng ký router trong `app/main.py`; OpenAPI có query/schemas/error descriptions rõ.
- Payload chỉ gồm aggregate và rule results; không chứa raw invoice/customer rows, secret, đường dẫn nội bộ `source_name` hoặc stack trace. Giữ mã lỗi data repository hiện có.
- Giữ classification REAL_DATA/DEMO_SYNTHETIC_DATA/EXTERNAL_RESEARCH_DATA, currency và source label chính xác; không đổi EXTERNAL thành dữ liệu thật. `is_demo` giữ semantics hiện hành của repository, không dùng bool này để ghi đè classification.
- Không làm thay API/consumer analytics, forecast hoặc assistant. Recommendations mới độc lập với Gemini readiness; không có key vẫn chạy được.

### M4 — Frontend `/decisions`

- Thay placeholder bằng trang thật; metadata/shell ở server component, state/fetch ở client. Cập nhật nav implemented=true và description đúng scope “Nhận xét có căn cứ và gợi ý kiểm tra”, bỏ mô tả đã có lượng nhập/tồn kho an toàn.
- Bộ lọc cửa sổ7/14/30 ngày, ngày kết thúc và danh mục. Hiện ngày bắt đầu hai kỳ do Backend xác định, không tự tính quy tắc/kết quả trên UI. Metadata option lấy từ API, không danh mục giả.
- Màn hình gồm: provenance và nhãn “Quy tắc tham khảo”; tóm tắt hai kỳ; các nhận xét được kích hoạt với căn cứ, công thức/ngưỡng, hành động kiểm tra; phần trạng thái ba quy tắc để biết cái nào không đủ dữ liệu/không áp dụng.
- Nếu không kích hoạt rule, ghi “Không có quy tắc nào kích hoạt trong phạm vi này”, không badge “An toàn” hay kết luận doanh nghiệp tốt. EMPTY có hướng dẫn đổi bộ lọc; PARTIAL chỉ rõ rule/độ phủ bị thiếu.
- Tái sử dụng tokens, cards, badges, formatCurrency(currency), formatter ngày/số; không hardcode VND. Phân biệt0 với null/không xác định; tỷ lệ% không nhân100 lần nữa.
- Loading/refreshing/empty/error/retry đủ; Backend outage/data error không giả thành EMPTY. Abort/sequence guard để response cũ không ghi đè scope mới, kể cả retry metadata. Không hiện kết quả cũ như bộ lọc mới.
- Link xem analytics theo scope là tùy chọn: chỉ thêm nếu đích thực áp dụng được params; không làm nút/dropdown giả. Không nút “Duyệt/Áp dụng/Lưu” khi chưa có backend hành vi.
- Tiếng Việt đúng chính tả, keyboard/focus-visible, icon Lucide16/20, responsive1440/768/375, không overflow. Tên sản phẩm/danh mục render text an toàn; không chèn HTML hoặc script.

### M5 — Tests, browser và docs

- Chạy mục K sau lần sửa cuối; sửa lỗi trong scope rồi chạy lại phần ảnh hưởng. Không dùng fixture thay source demo để tạo cảnh báo cho đẹp.
- Tạo `docs/DECISION_SUPPORT.md`: công thức/ngưỡng/version, period/coverage/zero policies, API/schema, source/provenance, examples từ fixture có nhãn, giới hạn.
- Thêm quy ước10%/40%/60%, cửa sổ so sánh và xử lý thiếu ngày vào `docs/UNCONFIRMED_REQUIREMENTS.md` với trạng thái DEMO_CONVENTION/UNCONFIRMED, không đóng các câu hỏi nghiệp vụ cũ.
- Cập nhật README, REPOSITORY_STRUCTURE, ARCHITECTURE, DECISIONS và PROJECT_STATUS theo thay đổi thực. Không tự công bố doanh nghiệp đã xác nhận, AI accuracy hoặc production-ready.

### M6 — Bàn giao

- Hoàn tất progress, `docs/orchestration/handovers/DS-06.md`, evidence, snapshot và so hash dữ liệu/model26 file.
- Ghi demo thực đã kích hoạt rule nào và rule nào không; nếu không có cảnh báo thì giữ đúng kết quả. Ghi rõ fixtures dùng cho trigger/edge cases.
- Kết quả **READY_FOR_REVIEW**, không tự USER_APPROVED/INTEGRATED/CLOSED. Bảo toàn dữ liệu/model, Gemini vẫn tắt.

**Cập nhật tiến độ bắt buộc:** Sau **mỗi mốc M0–M6**, cập nhật cả chat và `docs/orchestration/progress/DS-06.md`: thời gian Asia/Saigon, đã làm, file chạm, lệnh/cwd/exit và kết quả thực, blocker, bước kế tiếp. Mốc dài báo thêm khi có thay đổi đáng kể; không bịa phần trăm và không im lặng đến cuối. Không dừng sau kế hoạch để xin tiếp tục các bước đã giao.

## H. Data & API Contract

**GET `/api/v1/recommendations/overview`**

Query:

- `window_days`: Literal7/14/30, mặc định7.
- `as_of_date`: ISO date hoặc bỏ trống; bỏ trống lấy max date của nguồn, không ngày máy.
- `category`: optional, trim, blank→null, tối đa120 ký tự. Category không có bản ghi → EMPTY, không tự đổi thành tất cả.
- Invalid window/date/category hoặc date arithmetic không hợp lệ →422 `VALIDATION_ERROR` theo handler chung.

Response200 Pydantic/TypeScript phải có:

| Nhóm | Fields tối thiểu |
|---|---|
| Trạng thái | `status: READY | PARTIAL | EMPTY`, `generated_at`, `rule_set_version="ds-06-v1"`, `method="RULE_BASED"`, disclaimer |
| Nguồn | `data_mode`, `is_demo`, `source_label`, `source_layer`, `currency`, `updated_at`; không source_name |
| Metadata/filter | `available_date_range`, `available_categories`, `applied_filters` chứa window_days/as_of_date/category đã resolve; chỉ khi không truyền as_of_date và nguồn rỗng mới resolve as_of_date=null |
| Hai kỳ | `current_period`, `previous_period`: start_date/end_date (nullable khi nguồn rỗng), expected_days, observed_days, total_records, total_revenue, total_orders, total_units_sold |
| Đánh giá | `rule_evaluations`: luôn ba phần tử theo thứ tự cố định, schema rule/evidence có kiểu rõ |

Mỗi evaluation: `rule_id`, `status`, `reason_code` (nullable), `title`, `explanation`, `threshold_percent`, `evidence`, `suggested_action` (nullable khi không kích hoạt), `limitations`. Evidence có schema riêng cho revenue change và concentration; dùng discriminated union nhỏ nếu cần, không dict `any`/generic JSON.

Revenue evidence gồm current/previous revenue, change_percent nullable, ngày và độ phủ tham chiếu hai kỳ. Concentration evidence gồm entity id/name thích hợp, entity_revenue, scope_revenue, share_percent nullable. Số tiền kiểu hiện có; không FX và không tự đổi độ chính xác.

- `EMPTY` iff current_period.total_records=0. Nếu nguồn hoàn toàn rỗng và request không có as_of_date, period dates và resolved as_of_date null, totals/observed_days=0, evaluations thiếu dữ liệu. Nếu có as_of_date tường minh thì vẫn tính/giữ hai kỳ đã hỏi dù không có bản ghi.
- Có bản ghi và bất kỳ rule INSUFFICIENT_DATA → `PARTIAL`; nếu không → `READY`. NOT_APPLICABLE không tự làm PARTIAL. READY chỉ là đánh giá được các rule áp dụng, không chứng nhận dữ liệu đầy đủ hay doanh nghiệp an toàn.
- Lỗi nguồn giữ mã hiện hành, lỗi detected context inconsistency →503 `DECISION_CONTEXT_INVALID`. Envelope `error_code`, `message`, `details` hiện có; không raw exception/path/secret.
- Endpoint chỉ đọc; không ghi Gold/models/database, không chạy batch trong HTTP và không gọi Gemini.

## I. File Ownership & Directory Structure

```text
apps/web/                                      # Frontend duy nhất
  src/app/decisions/page.tsx                    # Thay placeholder, metadata/shell
  src/components/decisions/                    # View, cards/helpers khi có trách nhiệm
  src/components/layout/nav-items.ts           # Menu/scope đúng thực tế
  src/lib/api/client.ts                        # Thêm fetchRecommendationsOverview
  src/types/recommendations.ts                 # Contract Web
  tests/unit/                                  # Helpers nếu có logic thuần
  tests/e2e/decision-support.playwright.txt     # Browser regression
services/api/                                  # Backend Python duy nhất
  app/modules/recommendations/
    schemas.py                                 # Response/evidence/query models
    service.py                                 # Periods, đánh giá ba rule
    router.py                                  # API thin layer
    __init__.py                                # Package thực, không module rỗng dự phòng
  app/main.py                                  # Register router
  app/core/errors.py                           # Chỉ error mới nếu cần
  tests/recommendations/                       # Unit/service/API fixtures tạm
docs/DECISION_SUPPORT.md                        # Contract/quy tắc/giới hạn
docs/UNCONFIRMED_REQUIREMENTS.md                # Quy ước chưa xác nhận
docs/orchestration/progress/DS-06.md             # M0–M6
docs/orchestration/handovers/DS-06.md            # Bàn giao
docs/orchestration/evidence/DS_06_*             # Baseline/results/snapshot
data/                                         # Được bảo toàn
scripts/check.ps1                             # Verification hiện có
.github/workflows/ci.yml                       # CI/test discovery nếu chịu tác động
.agents/skills/, .ai/workflows/                # Agent tooling, không app runtime
```

Allowlist thêm: package test scripts/lockfile khi thật cần, docs hiện hành ở M5 và tests browser chịu ảnh hưởng. Không thêm dependency nếu công cụ hiện có giải quyết được; không tạo root frontend/backend thứ hai hoặc mass-move files.

Codex giữ prompt, review, PROJECT_CONTEXT/CURRENT_STATE/TASK_BOARD; agent viết progress/handover/evidence task riêng. File ngoài allowlist phải có lý do cụ thể ghi progress trước sửa; nếu phải phá contract ngoài mục H thì báo đề xuất trước, vẫn tiếp tục phần độc lập.

## J. Quality Requirements

- Backend Python/FastAPI/Pydantic Modular Monolith, endpoint /api/v1 dùng chung Web/Mobile tương lai. TypeScript strict và Server Components khi phù hợp.
- Tính toán/threshold ở Python; UI chỉ format và tương tác. Không hardcode demo stats trong component.
- KISS: ba rule thuần, evidence models rõ, không generic engine/factory/event bus. Không `any`, `@ts-ignore`, test skip hoặc tắt lint.
- Không suy diễn bán ít là thiếu hàng, doanh thu cao là lợi nhuận cao hoặc tập trung là rủi ro đã xác nhận.

## K. Testing Plan

Backend pytest phải có tính tay/fixture nhỏ kiểm tra độc lập:

1. Period7/14/30 ngày, inclusive boundaries không overlap, mặc định max source date, không dùng ngày máy; ngày ngoài nguồn và biên date arithmetic.
2. R1:100→90 giảm10% trigger;10000→9001 giảm9,99% không trigger; tăng không trigger; prior0→null/insufficient; current0 hợp lệ→-100%; cả hai0; thiếu1 ngày mỗi phía dù tổng gần nhau không đánh giá.
3. R2/R3: dưới/đúng/trên40/60%, tie rows đảo thứ tự vẫn cùng entity, denominator tổng scope chứ không topN; ratio gần ngưỡng round hiển thị không làm đổi status; total0→null.
4. Category filter giữ scope hai kỳ và R3 NOT_APPLICABLE, unknown category→EMPTY; current có bản ghi nhưng0 revenue không EMPTY; tất cả thiếu dữ liệu có reason rõ, không câu “an toàn”.
5. Trùng ngày/tổng mâu thuẫn/provenance mismatch→503 an toàn. GBP/EXTERNAL fixture giữ currency/classification; không dùng currency hardcode và không ghi active data/model.
6. API/schema query invalid→422, missing Gold/data errors giữ loại, đọc không có side effect; monkeypatch provider để fail nếu bất kỳ Gemini call xảy ra.
7. Fixture CSV và pipeline Gold trong tmp có cùng scope → KPI/rules nhất quán; dùng conventions hiện có, không sửa data/demo_sales.csv.

Frontend/browser:

- Unit helpers mới nếu có; đồng bộ test:unit/CI khi đang liệt kê file cố định.
- `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`; Backend pytest toàn bộ và Web unit toàn bộ qua `.\scripts\check.ps1` hoặc các lệnh tương đương với cwd/exit rõ nếu phải quản lý server demo đang chạy.
- Playwright1440/768/375: route/menu/form, keyboard, loading, EMPTY, PARTIAL, READY/no-trigger, fixture có trigger, category NOT_APPLICABLE, tỷ lệ null/0, GBP,503/backend outage/retry và response đến sai thứ tự khi đổi filters. Fixtures phải ghi MOCK_FOR_TEST_ONLY trong evidence.
- Demo live unmocked thể hiện rule thật tính từ API, không dùng route mock làm bằng chứng demo thực. Smoke Dashboard/Analytics/Quality/Forecast/Assistant để phát hiện regression.
- Không có tràn ngang, raw HTML/script trong label không thực thi, page errors ghi thực; phân biệt network errors có chủ đích khi fault injection. Dọn đúng server/browser của task, không kill hàng loạt.

Chỉ báo PASS sau khi thực sự chạy sau sửa cuối. Không đổi fixture/test để demo luôn có cảnh báo và không bật Gemini để kiểm thử recommendations.

## L. Definition of Done

- API mới và `/decisions` hoạt động bằng analytics thật của source cấu hình; ba rule đúng công thức/scope/evidence/edge cases, mặc định không có key vẫn dùng được.
- Nhãn quy tắc tham khảo, provenance/currency và giới hạn dữ liệu rõ; không còn placeholder/nút giả hoặc kết luận AI/nghiệp vụ vượt bằng chứng.
- Tests Backend/Web, lint/typecheck/build/browser sau sửa cuối có kết quả và evidence; source/data/model hashes được đối chiếu.
- Docs/assumptions cập nhật, M0–M6 và handover đủ, **READY_FOR_REVIEW**.

## M. Handover Format

Trong `docs/orchestration/handovers/DS-06.md` và cuối chat, báo:

1. Đã làm gì, luồng trước/sau, URL `/decisions` và quy tắc thực kích hoạt trên demo.
2. File tạo/sửa theo Backend/Frontend/tests/docs/tooling, cây thực tế và trách nhiệm.
3. Request/response/error contract, rule constants/version, cách xử lý period/coverage/zero/category.
4. Lệnh/cwd/exit và số tests từ output, browser viewports/scenarios; phần mock khác live local. Link evidence, không bịa commit khi HEAD UNBORN.
5. Hash dữ liệu/model trước/sau, phần chưa chạy, blocker và giới hạn nghiệp vụ.
6. Bước tiếp theo để Codex review; dữ liệu thật/nghiên cứu và Auth/PostgreSQL vẫn việc riêng, không tự triển khai thêm.

## N. Prohibited Actions

- Không gọi Gemini thật, đọc/sửa/in env/key, billing/tài khoản, global config/security hook hoặc model coding agent.
- Không push/commit/merge/deploy/reset/clean, ghi đè dữ liệu/model/người dùng hoặc tạo worktree từ HEAD chưa có commit.
- Không chạy batch nặng trong HTTP, giả dữ liệu thành công, đổi định nghĩa KPI hay dùng test set ML để ra gợi ý mới.
- Không gọi rules là AI, tạo score/confidence/risk đã xác nhận hoặc lượng nhập hàng khi thiếu thông tin.
- Không bịa PASS/VERIFIED/USER_APPROVED; bước cần tài khoản riêng ghi PENDING_USER_ACTION mà vẫn hoàn thành phần offline đã giao.
- **Triển khai code, kiểm thử, cập nhật tiến độ từng mốc và bàn giao bằng chứng; không chỉ trả một kế hoạch nữa.**
