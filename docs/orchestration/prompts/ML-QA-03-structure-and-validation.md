# ML-QA-03 — Sửa lỗi review và chuẩn hóa cấu trúc dự án

## A. Task Metadata

- Task ID: **ML-QA-03**. Priority P0 cho tính đúng dữ liệu/calibration, P1 cho tổ chức repository và khả năng bảo trì.
- Assigned Agent: **một agent duy nhất nhận prompt này**, Claude Code hoặc Antigravity. Thực hiện tuần tự toàn bộ task; không yêu cầu người dùng gửi prompt khác cho agent thứ hai.
- Created: 2026-11-22, Asia/Saigon. Status **READY_FOR_HANDOFF**, chưa triển khai bằng prompt này.
- Workspace: `D:/luufilecode/DoAnTotNghiep`; lúc review branch `main`, HEAD **UNBORN**. Mọi file chưa tracked; diff Git trống không bảo đảm workspace sạch.
- Baseline: `docs/orchestration/evidence/ML_QA_03_BASELINE.json`; đối chiếu file/hash hiện tại trước sửa, không ghi đè thay đổi phát sinh.
- Dependencies: đọc bàn giao ML-FE-02; BE-01, FE-01 và phần ML/UI đã làm phải được bảo toàn. Không triển khai lại từ đầu.

## B. Business Context

Dự án Retail Decision AI đã có pipeline và Web phân tích/dự báo chạy trên dữ liệu giả lập. Mục tiêu đợt này là chốt tính đúng của những nhánh chưa được test, đồng thời khiến người đọc repository nhìn rõ **Frontend ở đâu, Backend ở đâu, dữ liệu/tests/docs/scripts dùng làm gì**.

Người dùng yêu cầu rõ: **thiết kế cấu trúc thư mục rõ ràng cho Backend, Frontend và những phần còn lại; làm đến đâu cập nhật tiến độ đến đó**. Đây là yêu cầu đã xác nhận trong phiên, không phải gợi ý tùy chọn. Thực hiện code, kiểm thử và bàn giao, không chỉ trả một sơ đồ hoặc lời khuyên.

## C. Current System Context

Đọc trước:

1. `AGENTS.md`, `apps/web/AGENTS.md`, instructions lồng nhau; `docs/orchestration/PROJECT_CONTEXT.md`, `TASK_BOARD.md`, `CURRENT_STATE.md`.
2. `docs/orchestration/handovers/ML-FE-02.md`, `progress/ML-FE-02.md`, `evidence/ML_FE_02_RESULTS.json`.
3. **`docs/orchestration/evidence/ML_QA_03_REVIEW.md`** và `ML_QA_03_REVIEW_PROBES.json`: ba lỗi đã tái hiện, không suy đoán.
4. Source ML `dataset.py`, `evaluation.py`, `split.py`, `training.py`, `forecast.py`, `artifacts.py`, `repository.py`, `schemas.py`, `cli.py` và tất cả callers/tests liên quan.
5. `services/api/pytest.ini`, `tests/conftest.py`; frontend forecast/types/helpers/tests; `apps/web/package.json`, `.github/workflows/ci.yml`, `scripts/dev.ps1`, `scripts/check.ps1`, `.gitignore`, `.graphifyignore`.
6. `docs/ARCHITECTURE.md`, `DECISIONS.md`, docs ML, root README và README Web nếu có. Đọc guide Next.js đi kèm `apps/web/node_modules/next/dist/docs/` nếu sửa UI.

Skills tại `.agents/skills/<name>/SKILL.md`: `ponytail`, `graphify` (graph cũ chỉ hỗ trợ tìm đường, xác minh file thật), `retail-lakehouse-architecture`, `retail-data-engineering`, `retail-analytics-engineering`, `retail-ml-engineering`, `retail-ml-evaluation`, `retail-forecast-validation`, `retail-quality-assurance`, `retail-api-development`, `playwright-cli`. Dùng React/frontend skills nếu sửa UI. Không nạp hoặc thực thi tất cả skill không liên quan.

Baseline Codex vừa chạy: **65 pytest pass**, lint/typecheck/build pass, **8 Node tests pass**. Browser26+15 checks thuộc bàn giao trước, phải chạy lại phần chịu tác động khi cần. Số liệu scientific/coverage cũ không được mặc nhiên coi còn đúng sau sửa phân vị.

## D. Objective

1. Sửa R1–R3 có regression độc lập và xử lý fail-closed.
2. Tạo tài liệu cấu trúc repository có sơ đồ/ranh giới rõ; tổ chức tests và cập nhật tooling thực tế ở phạm vi cần thiết, không chỉ ghi kế hoạch rồi để đường dẫn hỏng.
3. Chạy lại kiểm định offline trong output riêng, kiểm tra hệ thống và bàn giao kết quả **READY_FOR_REVIEW** với progress từng mốc.

## E. In Scope

Calibration quantile, provenance/currency/classification và validation missing-day policy; tests nhánh biên; cập nhật báo cáo thực nghiệm bị ảnh hưởng; thiết kế/tổ chức cấu trúc rõ ràng, phân loại tests unit/browser/backend ML; cập nhật imports/scripts/CI/docs khi có di chuyển; kiểm tra regression API/Web.

## F. Out of Scope

Không thêm Gemini/LLM feature, Auth/RBAC, PostgreSQL/migrations, Mobile, Decision Support, POS/ERP hoặc dependency/runtime mới. Không thay active model/dataset, không retrain/tune để ép model thắng baseline, không redesign các trang không liên quan. Không tạo Backend Node hoặc framework orchestration.

## G. Implementation Requirements và checkpoint

### Quy tắc tiến độ bắt buộc

Tạo `docs/orchestration/progress/ML-QA-03.md` ở M0. Sau mỗi mốc, gửi cập nhật tiếng Việt trong chat **và** ghi file: thời điểm/timezone, mốc, trạng thái, việc đã làm, file sửa/di chuyển, lệnh+cwd+exit code, tests thực tế, vấn đề mở, bước kế tiếp.

Dùng `IN_PROGRESS`, `IMPLEMENTED`, `TESTED`, `BLOCKED`, `READY_FOR_REVIEW`; không % ước đoán, không báo PASS khi chưa chạy. Khi đang làm lâu phải cập nhật phát hiện/bước tiến đáng kể; không im lặng đến cuối. Không yêu cầu người dùng duyệt lại từng bước local đã giao. Nếu ngắt phiên, lưu checkpoint đủ để tiếp tục; không hứa tự chạy/nhắn ngoài phiên.

### M0 — Baseline và xác nhận phạm vi

- Kiểm tra Git/source, nested rules, file đang có người khác sửa. Lưu backup và hash dữ liệu/model gốc vào thư mục `tmp/ml-qa-03-before/` bị ignore; không tự tạo commit/worktree.
- Chạy baseline phù hợp; ghi số pass/fail thật, đọc connected code trước thay đổi.
- Tái hiện R1–R3 và tạo regression phải fail trước sửa. Không sửa assertion chỉ để khớp behavior đang sai.
- Ghi sơ đồ hiện tại, danh sách file cần chạm và mapping di chuyển đề xuất. Lựa chọn tổ chức trong phạm vi prompt được phép làm; không dừng chỉ để xin xác nhận cách đặt tên test folder.

### M1 — Thiết kế cấu trúc rõ ràng và có thể dùng được

Giữ hai runtime root **`apps/web/` = Frontend**, **`services/api/` = Backend FastAPI**. Không tạo thêm bản sao `frontend/`, `backend/` ở root rồi để song song hai source of truth. Cấu trúc mục tiêu tối thiểu:

```text
Retail Decision AI/
├── apps/
│   └── web/                    # Frontend Next.js
│       ├── src/
│       │   ├── app/            # routes, layouts, metadata
│       │   ├── components/     # ui/layout và từng màn hình nghiệp vụ
│       │   ├── lib/            # API client, formatter, utilities
│       │   └── types/          # hợp đồng TypeScript phía Web
│       ├── public/             # tài nguyên tĩnh
│       └── tests/
│           ├── unit/           # Node helper/formatter tests
│           └── e2e/            # input Playwright CLI / browser checks
├── services/
│   └── api/                    # Backend Python duy nhất
│       ├── app/
│       │   ├── main.py         # app factory/router registration
│       │   ├── core/           # settings/error/config dùng chung
│       │   ├── modules/        # domain modules đã có, ví dụ analytics
│       │   ├── data_pipeline/  # batch Bronze/Silver/Gold
│       │   ├── ml/             # Predictive ML, offline training/evaluation
│       │   └── ai/             # khung Generative AI hiện có
│       └── tests/
│           ├── conftest.py     # fixture/isolation dùng chung
│           ├── ml/             # tests forecast/methodology/repository
│           └── ...             # nhóm khác theo domain khi thực sự có nhu cầu
├── data/                       # nguồn và artifact dữ liệu, tách khỏi source
│   ├── demo_sales.csv
│   ├── sources/
│   ├── lake/                   # Bronze/Silver/Gold hiện có
│   ├── metadata/
│   ├── quality/
│   └── models/
├── docs/                       # kiến trúc, nghiệp vụ, phương pháp, hướng dẫn
│   └── orchestration/
│       ├── prompts/
│       ├── progress/
│       ├── handovers/
│       └── evidence/
├── scripts/                    # lệnh dev/check cho toàn repository
├── .github/workflows/          # CI
├── .agents/skills/             # kỹ năng agent phát triển
├── .ai/workflows/              # quy trình Markdown, không phải runtime
├── tmp/                        # thử nghiệm tạm, bị ignore
└── AGENTS.md, README.md, ...
```

Yêu cầu triển khai:

- Tạo **`docs/REPOSITORY_STRUCTURE.md`**: tree thực tế sau sửa, trách nhiệm từng thư mục, quy tắc file mới đặt ở đâu, hướng phụ thuộc, nơi chạy lệnh. Gắn nhãn rõ phần tồn tại và phần chưa triển khai; không tạo thư mục rỗng cho auth/mobile/recommendations chỉ để sơ đồ đẹp.
- Tổ chức các frontend helper `.test.mjs` vào `apps/web/tests/unit/`, browser `.playwright.txt` vào `apps/web/tests/e2e/`; tổ chức tests ML vào `services/api/tests/ml/` khi có file tương ứng hiện tại. Giữ fixture chung ở root `tests/conftest.py` để pytest kế thừa đúng. Không cắt toàn bộ test Phase03 hỗn hợp thành nhiều tầng ngoài phạm vi.
- Cập nhật relative imports, `--filename` trong Playwright scripts, lệnh README/scripts/CI/test discovery và mọi executable reference chịu ảnh hưởng. Không để code chạy dựa vào working directory ngẫu nhiên hoặc import path tình cờ.
- Tận dụng `modules/analytics`, `ai`, `ml`, `data_pipeline` hiện có; giải thích ranh giới domain/cross-cutting/offline. Không chuyển hàng loạt application packages sang cấu trúc khác nếu không giải quyết lỗi cụ thể; không tạo service/repository/interface rỗng theo mẫu.
- Giữ code Frontend không đọc database/Parquet; Backend không import UI; ML/pipeline chạy Python offline, HTTP chỉ đọc kết quả đã publish.
- Không di chuyển/xóa `data/`, active artifact, `.venv`, node_modules, `.next` hoặc secret. Điều chỉnh ignore patterns cho artifact phát sinh khi cần (ví dụ `data/models/`), không ignore source/test để che lỗi.
- Liệt kê mapping `đường dẫn cũ → mới`, caller bị ảnh hưởng và lý do; xác nhận path sau move nằm trong repository. Với Windows dùng thao tác native/Path rõ ràng, không string-built destructive shell hoặc reset/clean.
- Snapshot/handover lịch sử giữ nguyên nội dung; không mass-replace đường dẫn lịch sử làm sai bằng chứng cũ. Tài liệu hướng dẫn **hiện hành** phải trỏ đúng đường dẫn mới.

### M2 — Sửa R1: finite-sample quantile đúng order statistic

- Với `n` residual calibration hữu hạn, nominal `p`, tính `k=ceil((n+1)*p)`. Khi `1<=k<=n`, lấy **phần tử thứ k trong thứ tự tăng dần**, tương ứng index `k-1`; không áp dụng nhầm `np.quantile(q=k/n, method="higher")` vì NumPy index theo `n-1`.
- Regression quan trọng: `n=14`, residual `[1..14]`, `p=.8` → half-width12, không13; kiểm tra từng horizon, n5, duplicate residual, order random, p biên.
- Khi k>n hoặc calibration không đủ: không clamp thành max residual rồi tự nhận finite-sample calibrated; trả unavailable an toàn theo schema hiện có hoặc mô tả policy phù hợp không đưa inf vào JSON.
- Không fit/calibrate/tune bằng test set. Chạy lại coverage do interval đã đổi; không dùng số88,78% cũ làm kết quả mới. Giữ validation-selected model; không tự chuyển sang Seasonal Naive vì thấy MAE test thấp hơn.
- Không tái dùng test làm “holdout mới” để công bố kết luận tổng quát; đây là kết quả hiệu chỉnh thực nghiệm cũ trên benchmark giả lập.

### M3 — Sửa R2/R3: provenance và runtime policy fail-closed

- Parquet loader phải đọc/kiểm tra currency và classification trên **chính rows nếu có**, metadata manifest/sibling summary phù hợp dataset và tham số tường minh được phép. Không bỏ qua cột `currency=GBP` rồi fallback VND.
- Kiểm tra tất cả giá trị distinct và enum classification `REAL_DATA|DEMO_SYNTHETIC_DATA|EXTERNAL_RESEARCH_DATA`; phát hiện row-level mixed currency/classification, null/invalid và metadata mâu thuẫn. Không ưu tiên một nguồn rồi bỏ qua bằng chứng xung đột.
- Currency ML hiện chỉ VND: GBP/mixed/unknown phải bị reject với lỗi rõ ràng và không tạo model/forecast. Không tự FX, không đổi nhãn EXTERNAL/REAL thành DEMO. Nếu thiếu provenance, yêu cầu metadata/explicit input đủ điều kiện hoặc báo not-ready; mặc định demo chỉ áp dụng nguồn demo/fixture được chỉ định rõ, không toàn bộ Parquet tùy ý.
- Manifest phải thuộc dataset đang đọc; metadata hỏng hoặc mâu thuẫn không được bị swallow để fallback “an toàn giả”. `load_configured_source`, CLI và training phải truyền/preserve provenance đúng. Không phá Gold demo14 ngày đang có manifest hợp lệ.
- Validate `missing_day_policy` ở runtime tại các entrypoint dùng chung; chỉ chấp nhận `reject` và `explicit_zero_fill`. `TYPO`, None hoặc giá trị ngoài policy phải báo lỗi, kể cả dataset không có gap/rỗng; không chỉ dựa type hint Literal hoặc argparse.
- Explicit fill0 phải được caller chọn hợp lệ và ghi vào validation report; mặc định reject. Không pad lịch để vượt gate93 ngày.
- Thêm tests độc lập có input tính tay: Parquet GBP+EXTERNAL không manifest, row/manifest conflict, mixed classification, thiếu/hỏng metadata, VND/demo đúng, source real/external, CSV thiếu currency ngoài demo, unknown policy ở CSV/Parquet/helpers.
- Error ra API giữ envelope sạch, không raw input/path/stack; failure không thay dữ liệu/model gốc hoặc active pointer.

### M4 — Tích hợp, thực nghiệm lại và kiểm tra cấu trúc

- Chạy thí nghiệm mới chỉ vào `tmp/ml-qa-03/models/` hoặc thư mục tạm riêng, dùng source/classification/seed/config tường minh. Không train mặc định vào `data/models/`, không thay active model thật.
- Lưu source hash, split origins/targets, validation selection và calibration/coverage mới. So sánh trước/sau phân vị, nói rõ metric MAE có/không đổi và vì sao; không chỉnh tham số để có số đẹp.
- Kiểm tra API/Web với model thử nghiệm và legacy: đúng source label/currency, interval và coverage, null/unavailable, retry; Dashboard/Analytics/Quality không regression. Không tự bật Gemini.
- Kiểm tra lệnh từ root và cwd được tài liệu hướng dẫn; unit/e2e/backend test paths mới đều hoạt động. Sửa `scripts/check.ps1`/CI tối thiểu nếu cần để kiểm tra cả helper tests đang có; không bypass validation.
- Cập nhật docs ML bị ảnh hưởng, `docs/REPOSITORY_STRUCTURE.md`, root README, `docs/ARCHITECTURE.md` phần tổ chức, và ADR nếu có quyết định tổ chức thực sự mới. Bảo toàn lịch sử, bổ sung correction có ngày.

### M5 — Nghiệm thu local và bàn giao

- Chạy checks sau sửa cuối; đối chiếu file mới/di chuyển và hash dữ liệu/model gốc. Dừng đúng server/browser do task mở.
- Cập nhật progress, task board và status theo kết quả thật; tạo `docs/orchestration/handovers/ML-QA-03.md`. Không tự USER_APPROVED/INTEGRATED/CLOSED hoặc tuyên bố production-ready.

## H. Data & API Contract

Giữ4 endpoint forecast hiện có và toàn bộ dashboard/analytics contract. Sử dụng schema nullable/legacy/calibration từ ML-FE-02, không tạo version/path mới hoặc schema thay thế vì đổi folder.

- WAPE ratio/null, bounds nullable, interval/status/protocol marker giữ đúng ý nghĩa.
- Loader/config/helper có thể đổi signature để thêm provenance tường minh, nhưng phải rà **mọi caller** và tests; tránh default gán nhãn sai. Không biến dữ liệu sai thành empty200.
- Nguồn thiếu/không tin cậy → controlled unavailable/not-ready; API không lộ raw error. Lỗi thao tác local/CLI cần exit code không0 khi đầu vào không hợp lệ và message có thể hiểu được.
- Nếu cần thay response ngoài phạm vi để biểu diễn provenance, trước tiên viết rõ proposal/consumer impact vào progress; không sửa âm thầm. Tiếp tục phần độc lập đã được giao.

## I. File Ownership

Có thể sửa `services/api/app/ml/{dataset,evaluation,training,schemas,forecast,repository,cli}.py` khi root cause yêu cầu; chỉ sửa artifact publishing nếu cần để giữ failure safety, không redesign storage.

Có thể sửa/di chuyển tests ML hiện có vào `services/api/tests/ml/`, giữ conftest/shared fixtures; frontend tests hiện có vào `tests/unit`/`tests/e2e` và cập nhật import/header. Frontend source chỉ sửa tối thiểu nếu behavior interval/provenance mới gây tác động thật, không làm lại UI.

Cấu hình/tooling: pytest.ini, scripts/dev/check, CI, package scripts/config và ignore patterns chỉ khi path/test discovery yêu cầu; không thêm dependency/global config. Giữ Next App Router placement và `services/api/app/main.py` entrypoint.

Docs: `docs/REPOSITORY_STRUCTURE.md` mới; root/Backend/Web README nếu có; ARCHITECTURE/DECISIONS phần liên quan, docs phương pháp/evaluation/experiments; orchestration progress/handover/task board/current state; evidence mới prefix `ML_QA_03_`. Không sửa snapshot/evidence lịch sử để che regression.

Mọi di chuyển ngoài test/layout đã nêu cần lý do tác động và test coverage; không đổi code ngoài phạm vi chỉ để “đồng nhất” hoặc tạo thư mục rỗng.

## J. Quality Requirements

KISS/YAGNI, FastAPI/Python duy nhất, TypeScript strict, không any/ts-ignore hoặc disabled lint/test. Quy tắc provenance/calendar phải runtime-safe, không chỉ lời hứa trong doc. Không số liệu giả/độ chính xác giả, không suy ra năng lực dữ liệu doanh nghiệp từ benchmark giả lập. Cấu trúc rõ nghĩa và chỉ một source of truth cho mỗi runtime.

## K. Testing

Baseline commands (sau khi move phải chạy đúng path mới):

```powershell
# services/api
.\.venv\Scripts\python.exe -m pytest -v

# apps/web
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
node --test tests/unit/retail-formatters.test.mjs tests/unit/forecast-helpers.test.mjs

# root, với server local được thiết lập cho output thử nghiệm
playwright-cli -s=ml-qa-03 run-code --filename=apps/web/tests/e2e/forecasting-ui.playwright.txt
playwright-cli -s=ml-qa-03 run-code --filename=apps/web/tests/e2e/dashboard-currency.playwright.txt
```

Chạy regression R1–R3 trước/sau sửa, full pytest không cần model máy cá nhân; helper tests và lint/typecheck/build sau sửa cuối; browser ready/legacy/unavailable/error/null và responsive1440/768/375, lỗi network do fault injection ghi rõ. Chạy root check script sau cập nhật; CI remote chưa chạy thì ghi NOT_VERIFIED, không suy ra từ YAML/local.

Test path integrity: không còn executable reference tới tests cũ; pytest vẫn nhận fixture root; module imports/resolved repo root đúng; scripts không đọc/ghi data theo cwd sai. Không di chuyển production data để mô phỏng clean environment.

## L. Definition of Done

- [ ] R1 đúng order statistic và unavailable khi không đủ mẫu; coverage/báo cáo bị ảnh hưởng được tính lại.
- [ ] R2 giữ/validate provenance, không GBP→VND hoặc EXTERNAL→DEMO ngầm; metadata xung đột/thiếu không bị bỏ qua.
- [ ] R3 unknown policy bị reject runtime; explicit fill0 có bằng chứng.
- [ ] Có tree thực tế + trách nhiệm + quy tắc đặt file + mapping paths trong REPOSITORY_STRUCTURE, frontend/backend/data/docs/scripts/agent tools rõ ràng.
- [ ] Test folders và các import/script/CI references mới chạy được; không source trùng/empty modules/broken paths.
- [ ] Các kiểm tra sau sửa cuối đạt hoặc blocker cụ thể; không skip/hạ chuẩn để đạt.
- [ ] Dữ liệu/model gốc nguyên hash; không tự release/commit/push/merge/deploy.
- [ ] M0–M5 có progress thực; bàn giao READY_FOR_REVIEW để Codex/người dùng đánh giá.

## M. Handover Format

`docs/orchestration/handovers/ML-QA-03.md`: tóm tắt kết quả từng mốc; file tạo/sửa/**mapping di chuyển**; snapshot/branch/HEAD; input/expected/actual R1–R3 trước/sau; lệnh/cwd/exit/test counts; source hash/protocol/config/model selection; số đo hiệu chỉnh và giới hạn; API/consumer impact; screenshot/log/mock hay thật; dữ liệu/model hash trước/sau; known issues, breaking changes và đề xuất bước tiếp.

Gửi chat cuối ngắn gọn nhưng tự đủ thông tin. **Trong quá trình phải cập nhật từng mốc**, không chỉ báo cáo cuối. Không chọn model theo test để gọi đó là mô hình được validation phê chuẩn.

## N. Prohibited Actions

Không push/merge/deploy/reset/clean, xóa/move data hoặc model active, đọc/ghi secrets, đổi endpoint/provider/global config, gọi Gemini/API trả phí, thêm dependency không cần, fake results hoặc chia prompt sang agent thứ hai. Không tạo `frontend/`/`backend/` duplicate hoặc di chuyển runtime roots để đổi tên cho đẹp.

Quyền sửa local trong scope đã được giao; chỉ dừng thao tác cần quyền riêng thật sự, tiếp tục các phần độc lập. Nhận prompt này thì bắt đầu M0, báo tiến độ đầu tiên và làm đến READY_FOR_REVIEW.
