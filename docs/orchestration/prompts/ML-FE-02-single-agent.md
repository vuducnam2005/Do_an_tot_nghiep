# ML-FE-02 — Sửa dự báo ML và hoàn thiện giao diện, một agent thực hiện

## A. Task Metadata

- Task ID: **ML-FE-02**, bao gồm ML-01 → FE-02 theo thứ tự.
- Assigned Agent: **một agent duy nhất nhận prompt này: Claude Code hoặc Antigravity**. Bạn thực hiện xuyên suốt Backend, Frontend, tests và báo cáo; không yêu cầu người dùng chuyển thêm prompt hoặc điều phối một agent khác.
- Priority: P0 cho tính đúng ML; P1 cho UI dự báo.
- Created: 2026-11-22, Asia/Saigon. Status: **READY_FOR_HANDOFF**, chưa triển khai bằng prompt này.
- Repository: `D:/luufilecode/DoAnTotNghiep`. Khi audit cuối: branch `main`, HEAD **UNBORN**, toàn bộ mã nguồn chưa tracked. Không coi `git diff` trống là không có thay đổi.
- Baseline: `docs/orchestration/evidence/BE_FE_01_SOURCE_SNAPSHOT.json`; đối chiếu lại hash/source trước sửa. Không gán commit giả, không tự tạo Git worktree từ HEAD chưa tồn tại.
- Dependencies: BE-01/FE-01 đã triển khai local, có handover; không làm lại hai việc này.

## B. Business Context

Retail Decision AI hỗ trợ phân tích và ra quyết định bán lẻ. Đợt này làm cho dự báo doanh thu **7 ngày** có phương pháp đánh giá đúng và giao diện trung thực về mức sẵn sàng, sai số và giới hạn.

Không đặt mục tiêu làm ML thắng baseline bằng mọi giá. Nếu Naive/Seasonal Naive/Moving Average tốt hơn, phải báo kết quả đó và có thể chọn baseline. Benchmark 120 ngày là **DEMO_SYNTHETIC_DATA**, không chứng minh hiệu quả trên doanh nghiệp thực tế và không cung cấp đủ tồn kho/lead time để tính lượng nhập hàng.

**Thực hiện code, kiểm thử và cập nhật tiến độ liên tục; không chỉ trả kế hoạch hoặc lời khuyên.**

## C. Current System Context

Đọc trước khi sửa:

1. `AGENTS.md`, `apps/web/AGENTS.md` và instructions lồng nhau nếu có.
2. `docs/orchestration/PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `SOURCE_OF_TRUTH.md`, `API_CONTRACTS.md`, `TASK_BOARD.md`.
3. `docs/orchestration/handovers/BE-01.md`, `FE-01.md`, `evidence/BE_FE_01_RESULTS.json`.
4. Toàn bộ module liên quan trong `services/api/app/ml/`, các caller trong router/repository/CLI, `tests/conftest.py`, `test_phase04_forecasting.py`, `test_forecast_repository.py`.
5. `apps/web/src/components/forecasting/forecasting-view.tsx`, `src/types/forecasting.ts`, `src/lib/api/client.ts`, `src/lib/formatters/retail.ts`, `docs/DESIGN_SYSTEM.md`.
6. Tài liệu `docs/FORECASTING_METHODOLOGY.md`, `FEATURE_ENGINEERING.md`, `MODEL_EVALUATION.md`, `ML_EXPERIMENTS.md`, `ML_ARCHITECTURE.md`. Đây là mô tả cần đối chiếu, không phải bằng chứng phương pháp đã đúng.

Skills đọc từ `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-ml-engineering`, `retail-ml-evaluation`, `retail-forecast-validation`, `retail-ai-research`, `retail-api-development`, `retail-quality-assurance`, `retail-dashboard-builder`, `retail-frontend-design`, `vercel-react-best-practices`, `playwright-cli`. Chỉ nạp sâu phần liên quan. Đọc guide Next.js đi kèm `apps/web/node_modules/next/dist/docs/` trước sửa React/Next theo rule Web.

Workflow tham khảo tại `.ai/workflows/`: `bug-fix.md`, `api-change.md`, `ml-experiment.md`, `model-training.md`, `model-evaluation.md`, `model-release-check.md`, `ui-design.md`, `code-review.md`. Markdown không mặc nhiên là slash command. Khi skill/workflow chỉ kiểm tra cutoff hoặc gợi ý chọn model bằng test, yêu cầu cụ thể ở prompt này được ưu tiên: **kiểm tra thời gian nhãn và chọn bằng validation**.

Trạng thái đã kiểm tra ở đợt trước: **51 pytest pass**, **3 formatter tests pass**, lint/typecheck/build/browser đạt. Đây là kết quả lịch sử, phải chạy lại trên baseline thực tế.

Các lỗi còn mở được quan sát từ source/probe:

- Split chỉ so thời điểm origin, trong khi nhãn `T+1..T+7` của train/validation chồng qua thời điểm bắt đầu tập tiếp theo.
- Seasonal Naive nội suy giữa hai giá trị, không lấy đúng 7 ngày tuần trước.
- Readiness chỉ đếm >=30 ngày, không tính số mẫu còn lại sau lag/horizon/split/gap.
- WAPE trả0 khi tổng actual=0; có thể tạo hiểu nhầm sai số bằng0.
- Interval dùng residual của tập fit; baseline không có residual thì ngầm width0. Chưa kiểm định coverage.
- `is_champion` trong bảng test có thể đánh dấu người thắng test thay vì model đã chọn từ validation; `mean_residual` hiện lấy MAE chứ không phải phần dư có dấu.
- CSV ML bỏ qua một số quy tắc Silver và tự fill ngày thiếu=0.
- Forecasting UI dùng Promise.all nên no-model/unavailable bị gom thành lỗi chung; có câu khẳng định zero leakage và nhãn80% chưa có bằng chứng.

Giữ các sửa BE-01: error không lộ nội bộ, cache chỉ thuộc active model, checksum artifact, test dùng thư mục tạm và không inference/training trong HTTP. Giữ FE-01: tiền tệ Dashboard và regression tests đã làm.

## D. Objective

Hoàn thiện luồng **nguồn dữ liệu hợp lệ → đặc trưng quá khứ → split đúng thời gian nhãn → baseline/ML → chọn validation → calibration riêng → holdout test → artifact thử nghiệm → API → UI**, có bằng chứng tái lập, không thay model/dữ liệu đang hoạt động.

## E. In Scope

- Sửa dataset/readiness, features, splitter, baselines, metrics, selection, interval và báo cáo ML.
- Đồng bộ schema forecast, repository, CLI và consumer TypeScript khi thay đổi đã được chỉ rõ ở phần H.
- Sửa trạng thái, cách hiển thị metric/interval và lời diễn giải trang `/forecasting`.
- Regression tests, thực nghiệm offline trong thư mục output riêng, kiểm tra API/browser, cập nhật tài liệu và tiến độ.

## F. Out of Scope

Không triển khai Gemini, Auth/RBAC, PostgreSQL/migrations, Mobile, Decision Support, nhập hàng tự động hoặc module mới. Không redesign Dashboard/Analytics/app shell, không thay KPI bán lẻ đang dùng, không tải dataset ngoài hoặc thêm dependency nếu chưa có nhu cầu cụ thể. Không tự bật model mới thay active model cũ.

## G. Implementation Requirements và các mốc tiến độ

### G.1. Quy tắc cập nhật tiến độ bắt buộc

Tạo/cập nhật **`docs/orchestration/progress/ML-FE-02.md`** từ mốc M0. File tiến độ chỉ ghi sự kiện đã xảy ra, không điền sẵn kết quả tương lai.

Sau mỗi mốc M0–M6, và ngay khi có lỗi ảnh hưởng kế hoạch:

1. Gửi cập nhật ngắn bằng tiếng Việt trong chat: đã làm gì, bằng chứng/test, việc tiếp theo, blocker nếu có.
2. Ghi checkpoint vào file tiến độ: thời điểm và timezone, mốc, trạng thái, file sửa, lệnh/cwd/exit code, pass/fail/skip thực tế, quyết định và bước kế tiếp.
3. Phân biệt `IN_PROGRESS`, `IMPLEMENTED`, `TESTED`, `BLOCKED`, `READY_FOR_REVIEW`. Không dùng phần trăm ước lượng hoặc chữ Done thay bằng chứng.
4. Có thể tóm tắt số mốc đã kiểm chứng, ví dụ “M2 đã đạt; tiếp M3”; không cần người dùng xác nhận sau từng mốc local đã được giao.
5. Khi đang làm lâu, cập nhật khi có phát hiện hoặc bước tiến đáng kể; không để im lặng cả nhiệm vụ rồi chỉ báo cáo cuối. Không bịa đã sửa/test trong thời gian chỉ đang đọc hoặc chờ.
6. Nếu phiên bị gián đoạn/context đầy, lưu trạng thái đang dở và lệnh tiếp theo để tiếp tục từ checkpoint, không làm lại hoặc đánh hoàn tất giả. Không tạo automation hoặc hứa tự thông báo ngoài phiên đang chạy.

Mẫu checkpoint:

```text
Mốc: M2 — TESTED
Đã làm: ...
File thay đổi: ...
Bằng chứng: lệnh ...; cwd ...; exit ...; ... passed/... failed/... skipped
Giới hạn hoặc blocker: ...
Tiếp theo: M3 — ...
```

### M0 — Xác nhận baseline và tái hiện

- Kiểm tra Git/source/hash và các tác vụ đang ghi file. Lưu snapshot/bản sao file sắp sửa trong `tmp/` bị ignore; ghi hash dữ liệu/model trước sửa. Bảo toàn mọi thay đổi đã có.
- Chạy baseline pytest và frontend checks phù hợp; ghi kết quả thực tế. Đọc các caller trước đổi signature/feature names/schema.
- Viết regression tái hiện các lỗi phương pháp từ input tính tay được. Những assert đang sai nghiệp vụ phải được sửa theo đặc tả và kèm test biên tốt hơn, không giữ quy tắc sai chỉ để tránh thay test.
- Ghi phương pháp/split và thay đổi contract phần H trong file tiến độ trước code phụ thuộc. Đây là quyền triển khai đã giao, không xin lại xác nhận cho các lựa chọn nằm trong prompt.

### M1 — Nguồn dữ liệu, lịch và readiness

- Ưu tiên Gold `daily_revenue.parquet` đã kiểm tra; không nhầm với `forecasting_dataset.parquet` cấp ngày/SKU có schema khác.
- Với CSV benchmark, tái sử dụng quy tắc Silver hoặc kiểm tra tương đương có test: ngày/số hợp lệ, duplicate, hủy/hoàn, giá0, currency. Không âm thầm bỏ dòng lỗi, không trộn/quy đổi tiền tệ. Báo số lượng/lý do bản ghi không hợp lệ; từ chối dữ liệu chưa đủ điều kiện thay vì giả nguồn sạch.
- Chỉ hỗ trợ currency được pipeline/model xử lý đúng. Nếu ML hiện chỉ hỗ trợ VND, reject rõ ngoại tệ chưa hỗ trợ thay vì gắn VND vào số GBP.
- Phân biệt ngày thiếu quan sát và ngày đã xác nhận zero-sales. Mặc định nguồn chưa rõ không tự fill0. Policy giả lập nếu dùng phải explicit và có ghi nhận; không nội suy doanh thu hoặc pad thêm ngày để vượt gate.
- Readiness phải tính đủ số **forecast origins** sau warm-up, H=7 và toàn bộ train/validation/calibration/test cùng khoảng gap. Dùng cùng cấu hình/split logic với training, tránh hai ngưỡng lệch nhau. Không tiếp tục báo READY cho30/45 ngày nếu không đủ các tập.
- Test các trường hợp rỗng, không đủ ngay dưới ngưỡng, đủ đúng ngưỡng, ngày trùng/mất/thứ tự sai, currency/hủy/giá0 và source không khả dụng.

### M2 — Feature, baseline và split theo thời gian nhãn

- Tại origin T, feature chỉ dùng quan sát <=T; scaler/imputer chỉ fit train. Sửa một giá trị tương lai phải không làm đổi feature của origin trước nó.
- Seasonal Naive H=7 phải trả `[y(T-6), ..., y(T)]` đúng thứ tự cho T+1..T+7; bổ sung đủ lags quá khứ hoặc đầu vào baseline phù hợp, không nội suy giữa hai đầu. Naive lặp y(T), MA-7 lặp trung bình7 quan sát đã biết.
- Chia chronological **train → validation → calibration → test**. Dùng embargo/gap theo horizon, kiểm tra trên ngày nhãn chứ không chỉ index/cutoff. Chọn quy ước bảo thủ `max(target_dates của tập trước) < min(origin_dates tập sau)` tại các boundary; ghi rõ số origin bị loại.
- Cho phép origin trượt trong cùng một tập, nhưng mô tả đúng đây là rolling-origin evaluation với quan sát mới đã biết ở từng origin; không gọi mọi target chồng nhau là các quan sát độc lập.
- Với defaults: H7, warm-up14, validation14 origins, calibration14, test14, train tối thiểu10 origins; tính readiness từ cấu hình này và các gap, không hardcode “30 ngày đủ”. Có thể giảm cấu hình ở unit fixture nếu vẫn kiểm tra đủ boundary và diễn giải đúng.
- Test bằng chuỗi phi tuyến tính tính tay, nhãn sentinel ở ranh giới, H/shape không hợp lệ; ghi min/max origin/target cho từng tập và số origin. Không random split.

### M3 — Chỉ số, chọn model và interval

- MAE/RMSE theo cùng ma trận origin×H và chi tiết h1..h7; validate shape/NaN/inf/rỗng. WAPE là ratio; tổng actual=0 trả `null`/không xác định, kể cả actual/prediction cùng0. MAPE chỉ trên actual>0 và ghi rõ số lượng bỏ qua; không ép metric undefined thành0.
- Chọn model/hyperparameter bằng **validation**. Giữ identity model đã chọn khi lập bảng test; `is_champion` không được đổi theo ai tình cờ MAE thấp nhất trên test. Nếu có preferred_model, ghi lựa chọn tường minh, không giả đó là validation champion.
- Holdout test chỉ dùng đánh giá cuối, không dùng chọn lại model, fit scaler, tune interval hoặc điều chỉnh để báo cáo đẹp.
- Calibration: dùng residual ngoài train từ tập calibration riêng cho **model đã chọn**, cùng horizon/baseline. Dùng một phương pháp đơn giản có mô tả (ví dụ phân vị sai số tuyệt đối theo horizon), lưu số mẫu/cách lấy phân vị/nominal level. Không lấy residual train hoặc mặc định std0 cho baseline để tự nhận interval đáng tin.
- Chỉ báo nominal80% và **empirical coverage thực đo** trên test, kèm số điểm và giới hạn phụ thuộc thời gian/cỡ mẫu. Không bảo đảm thực tế đúng80% hoặc “100% không leakage”. Nếu calibration không đủ/không có thì interval unavailable; không vẽ bounds giả.
- `mean_residual` phải là trung bình `actual - prediction`, không phải MAE. Báo date range mục tiêu, origin count và target cells chính xác, tránh gọi origin count là số ngày độc lập.

### M4 — Artifact/API và kiểm tra tương thích

- Giữ integrity/error handling BE-01, test isolation và endpoint read-only. Không train/ETL/generate artifact trong HTTP request.
- Có cách chạy thực nghiệm với output/model directory riêng (ví dụ CLI option `--models-dir` nếu cần); mọi thí nghiệm của task chỉ ghi vào `tmp/ml-fe-02/` hoặc temp dir, không `data/models`, Gold hay pointer hiện dùng.
- Tạo và validate đủ model/metadata/forecast/evaluation của cùng một run trước khi cập nhật pointer của **output thử nghiệm**. Không gọi nhiều lần replace file là atomic toàn thế hệ nếu chưa có bảo đảm đó. Failure không được làm thay active pointer/data gốc.
- Ghi source checksum/classification, config split, khoảng ngày/cutoff, feature/protocol version, model selection, calibration và metric trong output. Legacy artifact/cache phải được nhận diện, không ngầm coi số liệu cũ là đã kiểm định theo code mới.
- Đồng bộ toàn bộ thay đổi phần H giữa Pydantic, CLI/report formatting, repository checks, TypeScript và UI trong cùng task. Xuất OpenAPI/fixture sau sửa để Codex review.

### M5 — UI `/forecasting` trung thực

- Tải status trước và xử lý từng tình huống; tránh Promise.all làm mất trạng thái NOT_TRAINED/INSUFFICIENT_DATA. Không tự dựng forecast khi Backend chưa có dữ liệu.
- Phân biệt: loading; chưa có model; dữ liệu chưa đủ; model tồn tại nhưng nguồn hiện cấu hình chưa đủ để train lại; chưa có forecast/cache; artifact/cache hỏng503; Backend mất kết nối; có forecast nhưng evaluation chưa có/không khả dụng; ready với dữ liệu hợp lệ.
- Model đã có và cache hợp lệ không đồng nghĩa nguồn demo14 ngày đủ train lại. Không đồng nhất data_readiness của nguồn hiện cấu hình với provenance benchmark của model.
- Metric null hiển thị “Không xác định”, không0%/NaN và không lỗi `.toFixed`. Số cải thiện0 hoặc âm phải hiện đúng, không bỏ qua do truthy check; không gọi mọi model không được chọn là baseline.
- Chỉ hiển thị interval khi có calibration hợp lệ; ghi nominal level và empirical coverage từ dữ liệu, không hardcode80%. Legacy chưa tái kiểm định phải có nhãn/cảnh báo; không hiển thị như model mới verified.
- Lịch sử benchmark cũng phải ghi giả lập, không dùng chữ “Thực tế” theo cách khiến người dùng hiểu là giao dịch doanh nghiệp đã xác nhận. Giữ currency/data provenance, phân biệt Actual vs Forecast theo ý nghĩa dữ liệu.
- Bỏ câu “direct forecasting bảo đảm zero data leakage” và LaTeX thô trong JSX; thay bằng mô tả ngắn dựa trên phương pháp đã test. Giữ design tokens, tiếng Việt, responsive, keyboard/focus, retry có hành vi thật. Không mở rộng sang Dashboard/Analytics.

### M6 — Kiểm chứng cuối và bàn giao

- Chạy lại toàn bộ checks sau sửa cuối. Chạy một thực nghiệm offline có seed/config xác định trong output riêng; không giả mạo metric hoặc khẳng định kết quả chưa chạy.
- Nếu benchmark hiện có thiếu trong bản sao workspace, có thể tạo dữ liệu giả lập từ generator vào output tạm với nhãn rõ ràng; không tải nguồn ngoài hoặc ghi đè dataset đang có.
- Kiểm tra API/Web dùng output thử nghiệm qua cấu hình local phù hợp rồi khôi phục/dừng server của task. Không trỏ runtime chính sang model mới hoặc tự phát hành production.
- Đối chiếu source diff/file list và hash dữ liệu/model gốc, cập nhật tài liệu/phương pháp, tiến độ và báo cáo cuối. Trạng thái cuối **READY_FOR_REVIEW**, không tự USER_APPROVED/INTEGRATED/CLOSED.

## H. Data & API Contract

Giữ các endpoint GET `/api/v1/forecast/status`, `/latest`, `/models`, `/evaluation`; không thêm backend hoặc endpoint train. Giữ envelope `{error_code,message,details}` an toàn từ BE-01. No model404, unavailable/corrupt503, malformed evaluation500; UI phân biệt bằng status/error context và stage tải.

**Các thay đổi contract dưới đây được giao trong task này, phải đồng bộ producer/consumer; không cần xin lại quyền local:**

1. WAPE overall/per-step/comparison/forecast summary cho phép `number | null`, giữ ratio khi xác định. `active_wape` vốn nullable tiếp tục đúng nghĩa. MAE/RMSE không đổi thành phần trăm.
2. `ForecastPoint.lower_bound`, `upper_bound`, `confidence_level`: nullable khi unavailable/unverified; khi có thì phải cùng có và `0 <= lower <= prediction <= upper`, confidence nằm(0,1).
3. Thêm metadata interval rõ ràng ở ForecastResponse, thống nhất tên:
   - `interval_status`: `CALIBRATED | UNAVAILABLE | LEGACY_UNVERIFIED`, default legacy khi đọc cache cũ thiếu trường.
   - `interval_method`: `string | null`.
   - Nominal level ở point là mức mục tiêu; calibration sample count và test empirical coverage overall/per-step nằm trong evaluation report (có thể mở rộng cấu trúc report hiện có, nhưng phải định nghĩa types cụ thể).
4. Ghi protocol marker **`target-aware-h7-v1`** trong model metadata, `ForecastResponse.metrics_summary` và `EvaluationDetailResponse.evaluation_window`. Thiếu marker không được suy ra verified; UI báo kết quả legacy chưa tái kiểm định.
5. Cache legacy hợp lệ về model/checksum vẫn có thể đọc theo chế độ legacy để không phá luồng hiện có, nhưng response interval phải unavailable/unverified và UI không tuyên bố coverage/độ tin cậy đã kiểm định. Không rewrite cache/model gốc để gắn marker mới.

Trong M0, ghi bảng before/after schema và consumer chịu ảnh hưởng vào progress; sau M4 lưu OpenAPI/fixture thật. Không đổi dashboard/analytics contract, path/version, đơn vị tiền hoặc error envelope. Nếu phát hiện thay đổi khác thực sự cần mà ngoài scope, báo cụ thể phần bị ảnh hưởng và tiếp tục các phần độc lập; không tự phát minh contract mới rộng hơn.

## I. File Ownership

Một agent sở hữu các phần sau cho task này:

- `services/api/app/ml/`: dataset/features/split/baselines/models/evaluation/training/forecast/schemas/repository/artifacts/cli và helper nhỏ **thực sự cần** trong module.
- `services/api/tests/conftest.py`, `test_phase04_forecasting.py`, `test_forecast_repository.py`; có thể thêm test ML/contract mục tiêu trong `services/api/tests/`.
- `apps/web/src/components/forecasting/forecasting-view.tsx` và component con có nhu cầu thực tế trong cùng thư mục.
- `apps/web/src/types/forecasting.ts`; `apps/web/src/lib/api/client.ts` **chỉ phần forecast nếu cần**.
- Tests UI/formatter forecast mới tại `apps/web/tests/`; không sửa tests Dashboard để che regression.
- Docs ML: `ML_ARCHITECTURE.md`, `FORECASTING_METHODOLOGY.md`, `FEATURE_ENGINEERING.md`, `MODEL_EVALUATION.md`, `ML_EXPERIMENTS.md`, `PHASE04_RESULTS.md` (giữ lịch sử, thêm correction/đánh giá mới có bằng chứng).
- `.ai/workflows/ml-experiment.md`, `model-training.md`, `model-evaluation.md`, `model-release-check.md` và3 skill ML có thể sửa **phần quy tắc sai đã xác minh** để không lặp lại cutoff-only/chọn bằng test/30-ngày; không cài/migrate skills.
- Tiến độ riêng `docs/orchestration/progress/ML-FE-02.md`; handover `docs/orchestration/handovers/ML-FE-02.md`; evidence mới có prefix `ML_FE_02_` trong `docs/orchestration/evidence/`.
- `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/SKILLS_REGISTRY.md` chỉ thêm cập nhật thực tế/links sau mốc tương ứng; không xóa lịch sử. Root README chỉ thêm status ngắn nếu cần khi cuối task.

Chỉ đọc/giữ nguyên: AGENTS, dữ liệu nguồn/Gold/model hiện có, core Backend không liên quan, Dashboard/Analytics/Quality/app shell, formatter đã sửa FE-01, manifests/lockfiles/global config/secrets. Scope mới phải có lý do, không mass refactor hoặc thêm abstraction dự phòng.

## J. Quality Requirements

Python/FastAPI Modular Monolith; TS strict không any/ts-ignore; tận dụng thư viện hiện có. Code ngắn, rõ, validation ở boundary, không dependency mới để giải quyết việc stdlib/NumPy/Pandas/sklearn đã làm được. Không số liệu bịa, không tắt lint/test, không tự gán provenance dữ liệu thật.

Prompt cho phép thay assertion đang mã hóa sai yêu cầu (ví dụ45 ngày luôn READY), nhưng phải giải thích quy tắc mới và bổ sung boundary tests mạnh hơn; không giảm coverage để ép xanh. Giữ regression BE-01/FE-01.

## K. Testing

Tại `services/api`:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Tại `apps/web`:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
node --test tests/retail-formatters.test.mjs
```

Thêm/chạy các tests ML/UI mới. Cần test hành vi và phép tính độc lập:

- Feature không đổi khi dữ liệu tương lai bị thay; các boundary xét target-date; readiness khớp khả năng split.
- Seasonal Naive đúng cả7 bước trên chuỗi phi tuyến; baseline tốt hơn ML được chọn trung thực.
- Metric tính tay; zero denominator=null, all-zero, NaN/shape/rỗng; WAPE ratio→UI% đúng1 lần.
- Champion chọn bằng validation không đổi khi test đổi; calibration không đọc test; mean residual có dấu; coverage tính tay và thống kê theo horizon.
- Interval unavailable/legacy không giả bounds; artifact/cache/schema/checksum/mismatch/no-model/error an toàn; tests dùng tmp_path, không cần cache máy cá nhân.
- Source/currency/missing-day/cancel/duplicate tuân thủ chính sách rõ; failure không chạm dữ liệu/pointer gốc.
- UI Playwright: ready, NOT_TRAINED, INSUFFICIENT_DATA, legacy, interval unavailable, WAPE null/0, thiếu report,503, Backend outage, retry, delayed loading; mock phải ghi MOCK_FOR_TEST_ONLY và tháo route.
- Desktop1440×900, tablet768×1024, mobile375×812; keyboard/focus, không page overflow, không lỗi console ngoài fault injection có chủ đích.
- API thật + output model thử nghiệm; smoke Dashboard/Analytics/Data Quality không regression. Có thể dùng cấu hình dependency/local server riêng để tránh đụng runtime người dùng; dừng đúng tiến trình task mở.

Không chạy CLI train mặc định vào `data/models`. Khi cần thí nghiệm dùng Python entrypoint có `models_dir` riêng hoặc CLI option đã bổ sung, kèm source/classification/seed/config rõ ràng.

## L. Definition of Done

- [ ] M0–M6 có checkpoint/bằng chứng; không tuyên bố mốc đạt khi chỉ mới viết code.
- [ ] Target-aware splits, features, baselines, readiness và metric đúng qua regression.
- [ ] Validation selection, calibration riêng và holdout test đúng phương pháp; kết quả/coverage được tính thật, giới hạn ghi rõ.
- [ ] Schema/OpenAPI/TS/CLI/fixtures/UI đồng bộ, legacy/null/unavailable được xử lý.
- [ ] BE-01/FE-01 không regression; không dùng model cache cá nhân làm fixture.
- [ ] Pytest, lint/typecheck/build và browser checks sau sửa cuối đạt; fail/blocker được báo trung thực nếu chưa đạt.
- [ ] Dataset/model đang hoạt động giữ nguyên; không đổi active pointer thật, không tự phát hành mô hình mới.
- [ ] Docs/progress/handover cập nhật; kết quả READY_FOR_REVIEW cho Codex/người dùng kiểm tra.

## M. Handover Format

Tạo `docs/orchestration/handovers/ML-FE-02.md` gồm:

1. Summary và trạng thái từng mốc; mục chưa xong/blocker.
2. Baseline branch/HEAD hoặc snapshot hashes, toàn bộ files changed/new, patch cho untracked; commit hash chỉ khi thực sự có và được cho phép.
3. Quy tắc trước/sau; split origins/targets/gaps; source/classification/checksum; config/seed và protocol version.
4. Bảng kết quả validation/test/baseline thật, model được chọn, coverage/mẫu calibration/giới hạn. Không tái sử dụng số cache cũ làm số thực nghiệm mới.
5. API schema/error/legacy migration, consumer impact và OpenAPI/fixture paths.
6. Commands+cwd+exit codes, pass/fail/skip sau sửa cuối; screenshot/log/viewport/mock hay thật.
7. Hash dữ liệu/model gốc trước/sau, output thử nghiệm ở đâu; breaking changes/known issues/đề xuất tiếp theo.

Trong chat cuối trình bày ngắn: đã làm gì, file chính, tests thực tế, vấn đề còn lại và nơi đọc handover. **Cập nhật tiến độ phải diễn ra trong quá trình, không dồn hết vào báo cáo cuối.**

## N. Prohibited Actions

Không tự push/merge/deploy/reset/clean, xóa dữ liệu, commit artifacts/secrets, cấu hình key/billing/global hook/model gateway, gọi Gemini/API trả phí, thêm source ngoài hoặc triển khai ngoài phạm vi. Không phục vụ kết quả giả, không hạ chuẩn test, không tự nhận USER_APPROVED/production-ready hoặc toàn dự án hoàn tất.

Chỉ dừng phần cần quyền riêng khi thật sự phát sinh thao tác ngoài phạm vi; hoàn thiện các phần local độc lập đã được giao. Khi nhận prompt này, **bắt đầu M0 ngay, gửi cập nhật tiến độ đầu tiên và tiếp tục làm việc theo các mốc**.
