# AI-QA-05 — Hoàn thiện cách chạy local và xử lý lỗi Gemini

## A. Task Metadata

- **Task ID: AI-QA-05. Priority P1.** Một agent duy nhất nhận prompt này: Claude Code **hoặc** Antigravity. Làm tuần tự, không yêu cầu người dùng gửi prompt thứ hai.
- Workspace `D:/luufilecode/DoAnTotNghiep`. Ngày tạo **2026-11-22, Asia/Saigon**. Status **READY_FOR_HANDOFF**; chưa triển khai bằng prompt này.
- Branch `main`, HEAD **UNBORN**, mọi file chưa tracked. Không dùng Git diff trống để kết luận sạch, không commit/push.
- Baseline `docs/orchestration/evidence/AI_QA_05_BASELINE.json`. Review bắt buộc: `docs/orchestration/evidence/AI_04_CODEX_REVIEW.md` và `AI_05_REVIEW_PROBES.json` cùng thư mục.
- Phụ thuộc: AI-04 đã có API/UI và offline tests; giữ nguyên BE-01/FE-01/ML-QA-03. Task này sửa hai lỗi cụ thể, không xây lại assistant.

## B. Business Context

Hiện hệ thống đã có Dashboard, phân tích kinh doanh, chất lượng dữ liệu, pipeline Bronze/Silver/Gold, nghiên cứu dự báo ML và trợ lý phân tích tại `/assistant`. Tất cả dữ liệu minh họa vẫn là giả lập. Gemini thật chưa được gọi/kiểm chứng.

Trước khi người dùng tự cấu hình Gemini, cần bảo đảm **hướng dẫn chạy thực sự nạp được cấu hình** và **mọi nhánh lỗi SDK trả đúng trạng thái**, kể cả khi cleanup thất bại. Hoàn thành bằng kiểm thử offline, không cần key thật hoặc billing.

## C. Current System Context

Đọc trước khi sửa:

1. `AGENTS.md`, `apps/web/AGENTS.md` nếu chạm Web, instructions lồng nhau; `docs/REPOSITORY_STRUCTURE.md`.
2. `docs/orchestration/PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `HANDOFF_PROTOCOL.md`; `handovers/AI-04.md`, `progress/AI-04.md` và review AI-04 nêu trên.
3. `services/api/app/ai/providers/gemini.py`, `guardrails/validator.py`, `service.py`, `router.py`, `rate_limiter.py`, `schemas.py`; `app/core/config.py`, `errors.py`, `main.py`.
4. `services/api/tests/ai/test_ai_insights.py`, `tests/conftest.py`, requirements thường/optional, pytest.ini; đọc callers trước thay shared code.
5. `scripts/dev.ps1`, `scripts/check.ps1`, `.env.example`, `README.md`, `docs/AI_ASSISTANT.md`; Web error mapping và browser test AI hiện tại để xác nhận tác động.

Skills `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-api-development`, `retail-quality-assurance`; `playwright-cli` khi kiểm tra browser. `graphify` chỉ hỗ trợ định hướng nếu dùng, graph cũ phải xác minh bằng source. Không nạp tất cả skills hay rebuild semantic trả phí.

Baseline Codex đã chạy: **89 pytest, 12 Node unit tests, lint/typecheck/build đạt**, 12 static pages. Source/docs snapshot AI-04 khớp122/122, data/model26/26. Browser33 checks thuộc bàn giao agent, Codex chưa chạy lại. Hai probe ngoài suite hiện vẫn lỗi; không xem suite xanh là R1/R2 đã xong.

## D. Objective

Sửa R1/R2 có regression độc lập; chứng minh adapter dùng được với **SDK đã pin qua transport offline**, cập nhật cách chạy local và bàn giao bằng chứng. Mặc định generation tiếp tục tắt; không gọi Gemini thật.

## E. In Scope

- Cách nạp env tại launcher local và tài liệu, xác định rõ đường dẫn/precedence; kiểm tra bằng env giả ở thư mục tạm.
- Boundary lỗi SDK: import/config/constructor/generation/đọc response/close, an toàn và không che lỗi gốc.
- Giữ mã lỗi API/UI hiện hành, thêm regression cho nhánh chưa bao phủ.
- Kiểm tra SDK thật đã pin nhưng không network; toàn suite và smoke API/browser phần liên quan.

## F. Out of Scope

- Không triển khai Decision Support, PostgreSQL/Auth, Mobile, import CSV qua Web, chat history, streaming hoặc provider mới.
- Không retrain/promote model, đổi KPI/currency/classification, chạy lại pipeline vào Gold active hoặc sửa ML.
- Không gọi Gemini thật, đọc/sửa `.env` thật, tạo key, đổi billing/deploy/commit/push. Không tăng rate limit/output budget hoặc thêm auto-retry.

## G. Implementation Requirements

### M0 — Baseline và tái hiện

- Kiểm tra Git và source hiện tại với baseline; đọc mọi thay đổi phát sinh, không ghi đè công việc khác. Không tạo worktree từ HEAD chưa có commit.
- Tạo `docs/orchestration/progress/AI-QA-05.md`, source snapshot đầu task và hash dữ liệu/model.
- Tái hiện R1 bằng env marker trong subprocess ở thư mục tạm; tái hiện R2 bằng fake SDK/TestClient. Không mở `.env` của người dùng; không print biến môi trường.
- Mô tả mapping file thực tế, những caller/test ảnh hưởng. Không sửa source ngoài phạm vi chỉ vì tiện refactor.

### M1 — R1: đường khởi chạy local nhận đúng env

- Nạp env ở **entrypoint chạy Backend**, ví dụ Uvicorn `--env-file`; core `get_settings()` tiếp tục đọc môi trường process, không tự dò `.env` khi import hoặc trong pytest.
- Chốt đường dẫn mặc định là `<repository>/.env` nếu tồn tại. Cho phép tham số launcher **`-ApiEnvFile`** trỏ file khác để kiểm thử/cấu hình rõ ràng; đường dẫn tương đối phải resolve theo repository, không phụ thuộc cwd ngẫu nhiên. Tham số tường minh không tồn tại phải báo lỗi rõ trước khởi chạy. Mặc định không có `.env` thì vẫn chạy được với env process/defaults.
- Chỉ một file env được chọn; không tự hợp nhất root `.env` và `services/api/.env`. Web tiếp tục cơ chế `.env.local` của Next.js, không nhận secret Backend.
- Precedence: biến đã export trong process cha **ưu tiên hơn** dotenv; dotenv cung cấp các biến còn thiếu; defaults áp dụng cuối. Test minh chứng đúng cơ chế thực, không giả định.
- Không tự parser/eval dotenv bằng PowerShell, `Invoke-Expression` hay shell interpolation. Tái sử dụng hỗ trợ Uvicorn/python-dotenv trong dependency hiện có; xác minh dependency thực.
- Xử lý đường dẫn Windows có khoảng trắng/ký tự Unicode bằng quoting đúng cho `Start-Process`, không nối nội dung env thành command. Không in key, dòng dotenv hay giá trị biến; chỉ có thể báo đường dẫn file được chọn, không chứa secret.
- Khi sửa các lệnh `Start-Process`, dùng **`-WindowStyle Hidden`** cho background helpers. Không dựng process manager mới hoặc đổi global shell/config.
- Cập nhật README/AI_ASSISTANT và `.env.example`: vị trí file, lệnh chạy, precedence, SDK optional, trạng thái khi thiếu key/SDK/tắt generation. Không chỉ hướng dẫn tạo file rồi ngầm giả định nó được nạp.
- Test dùng **file giả trong tmp**, môi trường con đã lọc các biến GEMINI/Google liên quan và generation=false. Không chạy launcher mặc định vào `.env` thật. Không ghi/ghi đè file secret hiện có dù để test.

### M2 — R2: bao trọn lifecycle SDK và giữ lỗi gốc

- Đọc kỹ adapter/callers rồi sửa tại một boundary nhỏ, dễ hiểu. Mục tiêu: không để lỗi SDK thô thoát adapter và không để cleanup che lỗi chính.
- Tạo client, cấu hình SDK và gọi generation nằm trong boundary map lỗi; client chỉ được close nếu tạo thành công, đúng một lần.
- Timeout lúc tạo/gọi/đọc response → `AiProviderTimeoutError` (HTTP504); lỗi upstream/config/constructor khác → `AiProviderError` (HTTP502); thiếu module SDK thật → `AiSdkMissingError` (HTTP503).
- Lỗi khi đọc/parse `response.text` không phải timeout, text rỗng/sai kiểu/quá dài → `AiInvalidResponseError` (HTTP502). Giữ nguyên validation output và budget600 tokens/6000 ký tự.
- Nếu generation/đọc output đã thất bại, `close()` lỗi **không được che** exception đã map. Nếu chỉ close thất bại sau kết quả hợp lệ, trả `AiProviderError`502 theo policy task này, không phát success và không đưa exception cleanup ra client.
- Không log raw exception SDK, key/prompt/context hoặc đường dẫn. Error message cố định an toàn; `raise ... from None` hoặc cơ chế tương đương cho exception chaining. Giữ domain error đã chuẩn hóa đúng loại, không gom504/invalidresponse thành502 chung.
- Không sửa global handler để che lỗi thay adapter. Global500 hiện đã không lộ sentinel trong probe; đây là sửa error contract/lifecycle, không báo sai rằng đã quan sát secret leak.
- Kill switch vẫn chặn mọi network ở direct provider call. Một submit chỉ một generation, timeout15s, retry attempts1, rate limiter1 concurrent và5 attempts/60s giữ nguyên; slot được release cả khi constructor/response/cleanup lỗi.

### M3 — Kiểm chứng optional SDK thật hoàn toàn offline

- Ngoài fake SDK regressions, cài **phiên bản đã pin ở `requirements-ai.txt`** trong venv tạm dưới `tmp/ai-qa-05/`, tránh đổi bộ dependencies mặc định nếu không cần. Chỉ được tải packages, không dùng tài khoản/key thật hoặc chạy Google API.
- Viết kiểm tra contract offline tái chạy được, ví dụ `scripts/verify-gemini-sdk-offline.py`; nếu đặt file khác phải ghi trách nhiệm. Tận dụng `httpx.MockTransport` hoặc transport local tương đương với **SDK thật**, key/model giả có nhãn `MOCK_FOR_TEST_ONLY`.
- Có chặn network/socket làm kiểm tra fail nếu SDK cố kết nối internet. Không chỉ patch lại toàn bộ `genai.Client` thành fake rồi gọi đó là test SDK thật. Có thể wrap factory thật trong test để inject transport mà giữ serialization/parsing SDK thật.
- Kiểm chứng ít nhất: config timeout/retry/output được SDK chấp nhận, một response Gemini JSON hợp lệ được parse, timeout và lỗi upstream được map, blocked/empty response không biến thành success. Không cần sleep15 giây.
- Ghi rõ version Python/SDK/Pydantic/httpx thực dùng, lệnh/cwd/exit và số request transport nhận. Nếu pin hiện tại không tương thích, báo bằng chứng và chọn thay đổi tối thiểu có lý do; không đoán version/API.
- Base application vẫn chạy/test khi chưa cài optional SDK. Kiểm tra optional thực được chạy bằng lệnh riêng trong venv tạm; không thêm test skip để báo pass hoặc biến SDK thành dependency bắt buộc của toàn app.
- Kiểm tra SDK qua transport chỉ chứng minh tương thích kỹ thuật offline. Gemini thật tiếp tục **NOT_RUN / NOT_VERIFIED**.

### M4 — Regression Backend, launcher và full check

- Thêm các tests mục K, tái chạy probes ban đầu để thấy behavior đổi thật. Không giảm assertion/skip test cũ.
- Chạy `.\scripts\check.ps1` sau lần sửa cuối; test mới phải được discover/chạy thực. Không báo89 tests nếu chỉ chạy riêng tests mới.
- Kiểm thử launcher với env file giả: mặc định không file, explicit path có khoảng trắng/Unicode, explicit path không tồn tại, process env thắng dotenv và generation=false. Kiểm tra settings của **process con thực**; test kiểm tra chuỗi source không đủ chứng minh env đã vào Backend.
- Không đặt fake `.env` vào root người dùng. Chạy probe Uvicorn/subprocess với đường dẫn tạm rõ ràng; chặn network Google, không tự gọi POST generation thật.

### M5 — API/browser smoke và tài liệu

- TestClient xác nhận constructor lỗi →502, generation timeout+close lỗi →504, response.text lỗi →502 AI_INVALID_RESPONSE; output không chứa sentinel/key/path. Request kế tiếp vẫn lấy được limiter slot.
- Khởi chạy API/Web cô lập với env giả đã chỉ định và generation=false; kiểm tra `/health`, `/ai/status`, `/assistant`, `/dashboard`, `/forecasting` giữ trạng thái đúng. Không dùng `.env` thật hoặc thay model active để làm smoke xanh.
- Browser Playwright kiểm tra `/assistant` 1440/768/375, thiếu cấu hình/disabled và fixture502/504 có nhãn mock; retry chỉ do user click, không auto POST. Chạy lại script AI hiện có nếu ảnh hưởng behavior; không sửa UI nếu mapping hiện tại đã đúng.
- Ghi page errors thực, network errors có chủ đích; dọn đúng PID/browser của task. Không kill toàn bộ Python/Node.
- Cập nhật docs hiện hành và trạng thái R1/R2; giữ snapshot/handover AI-04 lịch sử. Không tự sửa tài liệu Codex review hoặc trạng thái USER_APPROVED.

### M6 — Bàn giao

- Hoàn tất progress, `docs/orchestration/handovers/AI-QA-05.md`, evidence và snapshot sau cùng.
- So hash source/data trước/sau;26 file data/model phải được bảo toàn. Không copy secret, venv, logs/build artifacts vào docs hoặc Git.
- Kết quả **READY_FOR_REVIEW**; không tự nghiệm thu toàn Phase. Ghi rõ chưa gọi Google Gemini thật.

**Tiến độ bắt buộc:** Sau **mỗi mốc M0–M6**, cập nhật cả chat và `docs/orchestration/progress/AI-QA-05.md`: thời gian Asia/Saigon, đã làm, file chạm, lệnh/cwd/exit và kết quả thật, blocker, bước kế tiếp. Mốc dài có cập nhật ngắn khi có thay đổi đáng kể. Không bịa phần trăm, không chờ cuối mới báo, không dừng sau kế hoạch để xin tiếp tục công việc đã giao.

## H. Data & API Contract

Giữ request/response thành công POST `/api/v1/ai/insights`, GET `/api/v1/ai/status`, schema Web và analytics/forecast APIs. Không đổi KPI/provenance/currency, nhãn `DEMO_SYNTHETIC_DATA` hoặc `UNVERIFIED_LLM_OUTPUT`.

| Tình huống | HTTP / error_code sau sửa |
|---|---|
| Thiếu key/model | 503 AI_NOT_CONFIGURED |
| Thiếu SDK | 503 AI_SDK_MISSING |
| Kill switch tắt | 503 AI_GENERATION_DISABLED |
| SDK constructor/config/upstream lỗi, không timeout | 502 AI_PROVIDER_ERROR |
| Timeout; kể cả cleanup cũng lỗi | 504 AI_PROVIDER_TIMEOUT |
| Đọc/parse text lỗi, output rỗng/sai kiểu/quá dài | 502 AI_INVALID_RESPONSE |
| Kết quả hợp lệ nhưng chỉ close lỗi | 502 AI_PROVIDER_ERROR |

Giữ các mã validation/data/empty/busy/rate-limit hiện có. Error envelope vẫn `error_code`, `message`, `details`; không có raw SDK message, nội dung prompt hoặc env. GET status không network và không generation.

## I. File Ownership & Directory Structure

```text
apps/web/                                      # Frontend, giữ nguyên nếu không cần sửa
  src/components/assistant/                    # Error UI hiện có, chỉ chạm khi có lỗi cụ thể
  tests/e2e/ai-assistant.playwright.txt          # Browser regression hiện có
services/api/                                  # Backend Python duy nhất
  app/ai/providers/gemini.py                    # Sửa lifecycle/error boundary
  app/core/{config,errors}.py                   # Chỉ sửa khi cần; không auto-discover dotenv
  tests/ai/                                    # Regression API/provider, không chạm model thật
  requirements-ai.txt                          # Optional SDK, thay pin chỉ có chứng cứ
scripts/
  dev.ps1                                      # Entrypoint nạp env rõ ràng
  verify-gemini-sdk-offline.py                  # Kiểm tra SDK thật qua transport offline
  check.ps1                                    # Chỉ sửa khi cần discovery
docs/AI_ASSISTANT.md                            # Hướng dẫn đúng với launcher
docs/orchestration/progress/AI-QA-05.md          # Cập nhật M0–M6
docs/orchestration/handovers/AI-QA-05.md         # Bàn giao
docs/orchestration/evidence/AI_QA_05_*          # Baseline/results/snapshot
tmp/ai-qa-05/                                  # Venv và fixture giả tạm, không commit
data/                                         # Được bảo toàn
```

Allowlist thêm: README, `.env.example`, docs architecture/decisions/project status khi có thay đổi thực, test launcher bổ sung có trách nhiệm rõ. Không tạo root `frontend/`/`backend/`, không chuyển application packages, không tạo module rỗng. Backend vẫn `services/api`, Frontend vẫn `apps/web`; CI/agent tooling tách riêng.

Codex giữ prompt, review, `PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`; agent ghi progress/handover/evidence của task. File ngoài allowlist cần lý do cụ thể trong progress trước khi sửa, không xin phép lại cho chỉnh sửa nhỏ cần thiết trong task.

## J. Quality Requirements

- Thay đổi nhỏ nhất xử lý đủ lỗi gốc và caller/test/docs; không thêm config framework, generic provider factory, orchestration engine hoặc backend Node.
- Python/FastAPI/Pydantic hiện có; TypeScript strict nếu sửa Web. Không `any`, tắt lint hoặc bỏ test.
- Không broad catch rồi nuốt mọi lỗi; map rõ timeout/invalid response/provider, cleanup không che primary exception.
- Không truy cập secret thật trong test. Dependency overrides/monkeypatch/limiter được phục hồi sau từng test, độc lập thứ tự.

## K. Testing Plan

1. Fake SDK: constructor lỗi trước khi client tồn tại; config/import lỗi; call timeout; đọc response.text lỗi/timeout; text rỗng/quá dài; close lỗi đơn lẻ; generation timeout đồng thời close lỗi; invalid response đồng thời close lỗi. Assert close đúng số lần và error class/code.
2. HTTP TestClient cho ba probe review và các nhánh cleanup quan trọng, sentinel không xuất hiện ở response/log mặc định; rate limiter slot được release và hạn mức không bị vô hiệu hóa.
3. Launcher/subprocess env giả: precedence, đường dẫn relative/absolute có space/Unicode, không file mặc định, explicit missing path, generation=false; không dò env khi import settings trong pytest.
4. SDK thật + transport offline trong venv tạm: chạy verification script thực, có network guard và output JSON/evidence rõ.
5. Root `.\scripts\check.ps1` sau sửa cuối: pytest toàn bộ,12+ unit tests nếu có thêm, lint/typecheck/build. Không báo PASS trước khi quan sát exit/output.
6. API/browser smoke mục M5, ghi rõ unmocked local và fixture mock; Gemini thật **NOT_RUN**. Data/model hash khớp baseline.

Nếu thực sự cần credentials cho một bước bên ngoài, ghi `PENDING_USER_ACTION` cho riêng bước đó; các mục offline đã giao vẫn phải hoàn thành. Không cài SDK thật được vì package/network thì báo chính xác điều kiện và chưa kiểm chứng; không giả mạo kết quả SDK thật bằng fake.

## L. Definition of Done

- R1 có đường chạy env local rõ, docs đúng, regression bằng process thực và không đọc `.env` người dùng.
- R2 trả đúng502/504/503, output invalid rõ; cleanup không che lỗi gốc, không raw exception/secret tới client.
- SDK pin được kiểm chứng bằng transport offline; base app/test vẫn hoạt động không optional SDK.
- Full check, probes và smoke sau sửa cuối có evidence; hash data/model giữ nguyên; generation thật tắt.
- Progress M0–M6 + handover + source snapshot đầy đủ, trạng thái **READY_FOR_REVIEW**.

## M. Handover Format

Trong handover và cuối chat báo:

1. Đã sửa gì, behavior trước/sau của R1/R2.
2. File tạo/sửa theo Backend, Frontend, scripts/tests/docs, đường dẫn cụ thể.
3. Lệnh/cwd/exit, số tests thực, probes trước/sau, SDK thật offline khác fake SDK và Gemini network thật.
4. Cách chạy local mới với env file, precedence, mặc định tắt; không đưa key ví dụ thật hoặc yêu cầu dán key vào chat.
5. Hash dữ liệu/model và source snapshot khi HEAD UNBORN; phần chưa chạy/blocker.
6. Bước kế tiếp: Codex review; sau ổn định có thể giao MVP Hỗ trợ quyết định chỉ dựa trên bằng chứng, chưa tự bật Gemini hoặc mở rộng scope.

## N. Prohibited Actions

- Không gọi Gemini thật, mở/sửa/in `.env` thật, key, credentials, billing hoặc thay model của coding agent.
- Không commit/push/merge/deploy/reset/clean, thay global shell/config/hook, cài packages global hoặc ghi đè công việc khác.
- Không sửa active data/model, promote model, thêm auto-retry/fallback fake answer hoặc hạ chuẩn kiểm thử.
- Không báo verified live Gemini từ kiểm thử transport/mock. Không sửa lịch sử bàn giao để hash khớp.
- **Hãy thực hiện code, chạy kiểm thử, cập nhật tiến độ sau mỗi mốc và bàn giao; không chỉ trả thêm kế hoạch.**
