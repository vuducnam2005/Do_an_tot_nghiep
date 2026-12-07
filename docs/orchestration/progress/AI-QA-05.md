# Tiến Độ Thực Hiện Task AI-QA-05

- **Task ID:** `AI-QA-05` — Hoàn thiện cách chạy local và xử lý lỗi Gemini
- **Ngày khởi tạo:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Baseline đối chiếu:** `docs/orchestration/evidence/AI_QA_05_BASELINE.json`
- **Review đầu vào:** `docs/orchestration/evidence/AI_04_CODEX_REVIEW.md`, `docs/orchestration/evidence/AI_05_REVIEW_PROBES.json`
- **Snapshot đầu task:** `docs/orchestration/evidence/AI_QA_05_START_SNAPSHOT.json` (`26/26` file dữ liệu/model khớp; `114/117` file source/config khớp, 3 file lệch là `CURRENT_STATE.md`, `PROJECT_CONTEXT.md`, `TASK_BOARD.md` do Codex cập nhật chuẩn bị task)

---

## Tổng Quan Mốc Thực Hiện (M0–M6)

| Mốc | Nội dung | Trạng thái | Thời điểm (Asia/Saigon) |
|---|---|---|---|
| **M0** | Baseline, snapshot đầu task, tái hiện R1/R2 & chốt mapping | `DONE` | 2026-11-22T14:39+07:00 |
| **M1** | R1: Launcher `scripts/dev.ps1` (`-ApiEnvFile`, `<repo>/.env`, `-WindowStyle Hidden`, precedence) & docs | `DONE` | 2026-11-22T14:41+07:00 |
| **M2** | R2: Boundary lỗi SDK trong `GeminiProvider` (constructor, config, generation, `response.text`, `close()`) | `DONE` | 2026-11-22T14:42+07:00 |
| **M3** | Kiểm chứng `google-genai==2.8.0` thật trong venv tạm `tmp/ai-qa-05/` qua `httpx.MockTransport` offline | `DONE` | 2026-11-22T14:46+07:00 |
| **M4** | Regression Backend/launcher tests & chạy `.\scripts\check.ps1` | `DONE` | 2026-11-22T14:47+07:00 |
| **M5** | Smoke API/Web cô lập, kiểm tra Playwright browser `/assistant` & rà soát tài liệu | `DONE` | 2026-11-22T14:48+07:00 |
| **M6** | Progress/handover `AI-QA-05.md`, evidence JSON & snapshot sau cùng (`READY_FOR_REVIEW`) | `DONE` | 2026-11-22T14:49+07:00 |

---

## Tái Hiện & Mapping Chốt Tại M0

### 1. Kết quả tái hiện R1 & R2 trên baseline
- **R1 (thiếu nạp dotenv ở launcher):**
  - Chạy subprocess tại thư mục tạm có `.env` giả (`GEMINI_MODEL=fake-marker-model`) với môi trường con đã lọc biến GEMINI/Google: `get_settings().gemini_model` trả `''`.
  - Xác nhận `scripts/dev.ps1:23` gọi `uvicorn app.main:app --reload ...` không truyền `--env-file`; xác nhận `uvicorn==0.32.1` (`uvicorn.config.Config`) gọi `dotenv.load_dotenv(dotenv_path=env_file)` (mặc định `override=False`, biến process cha thắng dotenv).
- **R2 (boundary SDK trong `services/api/app/ai/providers/gemini.py`):**
  - `constructor_raises` → thoát `RuntimeError: RAW_SENTINEL_CTOR` (HTTP 500 `INTERNAL_SERVER_ERROR` thay vì `502 AI_PROVIDER_ERROR`).
  - `close_masks_timeout` → `close()` ném `RuntimeError: RAW_CLOSE_MASKS_TIMEOUT` che `TimeoutError` (HTTP 500 thay vì `504 AI_PROVIDER_TIMEOUT`).
  - `response_text_raises` → đọc `response.text` ngoài `try/except` ném `ValueError: RAW_BLOCKED_RESP` (HTTP 500 thay vì `502 AI_INVALID_RESPONSE`).

### 2. Mapping file & callers ảnh hưởng
- **R1 (Launcher & Docs):**
  - `scripts/dev.ps1`: thêm tham số `-ApiEnvFile` (tùy chọn), mặc định chọn `<repo>/.env` nếu tồn tại (không gộp nhiều file env), báo lỗi rõ nếu `-ApiEnvFile` tường minh không tồn tại, resolve tương đối theo repository root, truyền `--env-file` cho `uvicorn` qua quoting an toàn, thêm `-WindowStyle Hidden` cho các process nền khởi chạy từ `Start-Process` (giữ hành vi dừng sạch ở `finally`).
  - `docs/AI_ASSISTANT.md`, `README.md`, `.env.example`: mô tả rõ đường dẫn `<repo>/.env`, `-ApiEnvFile`, thứ tự ưu tiên (`process env > dotenv > default`), optional SDK và trạng thái tắt mặc định.
- **R2 (`services/api/app/ai/providers/gemini.py` & callers):**
  - Rà soát callers: `services/api/app/ai/router.py`, `services/api/app/ai/service.py`, `services/api/tests/test_phase03_mvp.py`, `services/api/tests/ai/test_ai_insights.py`. Toàn bộ giữ nguyên chữ ký `GeminiProvider.generate_insight(system_prompt, user_prompt) -> str` và bảng lỗi `AppServiceError` hiện có (`AiSdkMissingError`, `AiProviderTimeoutError`, `AiProviderError`, `AiInvalidResponseError`).
- **M3 (`scripts/verify-gemini-sdk-offline.py` + venv tạm `tmp/ai-qa-05/`):**
  - Cài `google-genai==2.8.0` cô lập trong `tmp/ai-qa-05/.venv`, kiểm tra với `httpx.MockTransport` và socket network guard (chặn kết nối thật).
- **M4 (Tests):**
  - `services/api/tests/ai/test_ai_insights.py` (hoặc thêm `test_gemini_provider_and_launcher.py` trong `services/api/tests/ai/`): regression cho toàn bộ nhánh R2 (constructor, config, timeout+close, response.text, close lỗi sau kết quả hợp lệ, HTTP TestClient, limiter release) và regression R1 (subprocess/uvicorn env precedence, Unicode/space path, missing explicit path, default no-file, `get_settings()` không tự dò `.env`).

---

## Nhật Ký Checkpoints

### M0 — DONE (Baseline, snapshot đầu task & tái hiện R1/R2)
- **Thời điểm:** 2026-11-22T14:39+07:00 (Asia/Saigon)
- **Đã làm:**
  - Đọc `AI_QA_05_BASELINE.json`, `AI_04_CODEX_REVIEW.md`, `AI_05_REVIEW_PROBES.json`, `PROJECT_CONTEXT.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `scripts/dev.ps1`, `services/api/app/ai/*`, `core/{config,errors}.py`, `tests/ai/test_ai_insights.py`.
  - Đối chiếu SHA-256 baseline (`26/26` data/model khớp, `114/117` files khớp + 3 docs điều phối cập nhật dự kiến) và ghi `docs/orchestration/evidence/AI_QA_05_START_SNAPSHOT.json`.
  - Tái hiện thành công R1 (subprocess tmp `.env`) và R2 (3 probes fake SDK).
  - Xác minh cơ chế `uvicorn.config.Config` (`load_dotenv(dotenv_path=env_file)`, `override=False`) dùng `python-dotenv==1.2.4` hiện có.
- **File chạm:** `docs/orchestration/evidence/AI_QA_05_START_SNAPSHOT.json`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** kiểm tra baseline SHA-256 (exit `0`), probe tái hiện R1/R2 (exit `0`), inspect `uvicorn.config.Config` (exit `0`).
- **Blocker:** Không có.
- **Bước tiếp theo:** M1 — Cập nhật `scripts/dev.ps1` (`-ApiEnvFile`, `<repo>/.env`, `-WindowStyle Hidden`, quoting an toàn), `.env.example`, `README.md` và `docs/AI_ASSISTANT.md`.

### M1 — DONE (R1: Launcher nạp env qua `uvicorn --env-file` & docs)
- **Thời điểm:** 2026-11-22T14:41+07:00 (Asia/Saigon)
- **Đã làm:**
  - Cập nhật `scripts/dev.ps1` (UTF-8 BOM): thêm `-ApiEnvFile` (resolve tương đối theo repo root, báo lỗi rõ trước khởi chạy nếu không tồn tại), mặc định chọn `<repo>/.env` nếu tồn tại (chỉ một file, không gộp), quote an toàn đường dẫn có khoảng trắng/Unicode cho `Start-Process` với `--env-file` của `uvicorn`, thêm `-WindowStyle Hidden`, thêm `-ApiPort` và `-SkipWeb` hỗ trợ kiểm thử launcher cô lập, giữ cơ chế dừng sạch bằng `taskkill /T /F`.
  - Cập nhật `.env.example`, `README.md`, `docs/AI_ASSISTANT.md` mô tả đường dẫn `<repo>/.env`, `-ApiEnvFile`, precedence (`process env > dotenv > default`), `get_settings()` không tự đọc `.env`, optional SDK và trạng thái tắt mặc định.
  - Kiểm chứng nhanh thực tế với `scripts/dev.ps1 -ApiEnvFile "tmp/ai-qa-05/probe space Tiếng Việt/mẫu api.env" -SkipWeb`: `GET /api/v1/ai/status` trả `configured=True, model_configured=True, generation_enabled=False, status=SDK_MISSING`.
- **File chạm:** `scripts/dev.ps1`, `.env.example`, `README.md`, `docs/AI_ASSISTANT.md`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** subprocess test `scripts/dev.ps1` với đường dẫn khoảng trắng/Unicode (exit `0`).
- **Blocker:** Không có.
- **Bước tiếp theo:** M2 — Hoàn thiện boundary lỗi SDK trong `services/api/app/ai/providers/gemini.py` (constructor, config, generation, đọc `response.text`, `close()` không che lỗi chính).

### M2 — DONE (R2: Boundary lifecycle SDK hoàn chỉnh trong `GeminiProvider`)
- **Thời điểm:** 2026-11-22T14:42+07:00 (Asia/Saigon)
- **Đã làm:**
  - Bao trọn import SDK (`ModuleNotFoundError` → `AiSdkMissingError` 503; lỗi import khác → `AiProviderError` 502), tạo `HttpOptions` / `GenerateContentConfig` / `genai.Client(...)`, gọi `generate_content(...)`, đọc `response.text` (lỗi đọc/parse không phải timeout, rỗng/sai kiểu/quá 6.000 ký tự → `AiInvalidResponseError` 502; timeout → `AiProviderTimeoutError` 504), và `close()` trong `finally` (chỉ close nếu client đã tạo, giữ nguyên `primary_error` nếu đã thất bại, trả `AiProviderError` 502 nếu chỉ `close()` lỗi sau kết quả hợp lệ).
  - Tái chạy 3 probe R2: `PROBE1: AiProviderError 502 AI_PROVIDER_ERROR`, `PROBE2: AiProviderTimeoutError 504 AI_PROVIDER_TIMEOUT`, `PROBE3: AiInvalidResponseError 502 AI_INVALID_RESPONSE`.
- **File chạm:** `services/api/app/ai/providers/gemini.py`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** Probe tái hiện R2 sau sửa (exit `0`).
- **Blocker:** Không có.
- **Bước tiếp theo:** M3 — Tạo venv tạm `tmp/ai-qa-05/.venv`, cài `requirements.txt` + `requirements-ai.txt` (`google-genai==2.8.0`), viết và chạy `scripts/verify-gemini-sdk-offline.py` dùng `httpx.MockTransport` + chặn socket internet.

### M3 — DONE (Kiểm chứng `google-genai==2.8.0` thật qua transport offline)
- **Thời điểm:** 2026-11-22T14:46+07:00 (Asia/Saigon)
- **Đã làm:**
  - Tạo venv tạm `tmp/ai-qa-05/.venv` và cài `services/api/requirements.txt` + `services/api/requirements-ai.txt` (`google-genai==2.8.0`, `pydantic==2.10.3`, `httpx==0.28.1`, `fastapi==0.115.6` trên Python `3.12.6`); giữ nguyên `services/api/.venv` mặc định không cài optional SDK.
  - Tạo `scripts/verify-gemini-sdk-offline.py`: chặn mọi kết nối socket thật (`socket.socket.connect`, `connect_ex`, `create_connection`), bọc `genai.Client` chỉ để truyền `client_args={"transport": httpx.MockTransport(...)}` vào `HttpOptions` thật của SDK, giữ nguyên serialization/parsing/retry/timeout của `google-genai==2.8.0`.
  - Xác nhận cả 5 kịch bản (`total_transport_requests: 5`, mỗi kịch bản đúng `1` request): parse JSON hợp lệ + `maxOutputTokens=600` + `temperature=0.2` + `timeout=15000` + `retry_attempts=1`; `ReadTimeout` → `504 AI_PROVIDER_TIMEOUT` (0 retry); upstream `503`/`429` → `502 AI_PROVIDER_ERROR` (0 retry, không rò sentinel); blocked/empty candidate `{"finishReason": "SAFETY"}` → `502 AI_INVALID_RESPONSE`.
  - Lưu bằng chứng tại `docs/orchestration/evidence/AI_QA_05_SDK_OFFLINE_EVIDENCE.json`.
- **File chạm:** `scripts/verify-gemini-sdk-offline.py`, `docs/orchestration/evidence/AI_QA_05_SDK_OFFLINE_EVIDENCE.json`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** `tmp\ai-qa-05\.venv\Scripts\python.exe scripts\verify-gemini-sdk-offline.py` → exit `0`.
- **Blocker:** Không có (Gemini network thật tiếp tục `NOT_RUN / NOT_VERIFIED`).
- **Bước tiếp theo:** M4 — Cập nhật `docs/REPOSITORY_STRUCTURE.md` nếu cần cho `verify-gemini-sdk-offline.py`, chạy lại toàn bộ `.\scripts\check.ps1` (gồm R1/R2 regressions trong `tests/ai`).

### M4 — DONE (Regression Backend/launcher & full `check.ps1`)
- **Thời điểm:** 2026-11-22T14:47+07:00 (Asia/Saigon)
- **Đã làm:**
  - Bổ sung regression R2 `test_r2_gemini_provider_full_sdk_lifecycle_and_http_error_contract` vào `services/api/tests/ai/test_ai_insights.py` (bao gồm lazy import `ModuleNotFoundError`, config error, constructor non-timeout & timeout, generation timeout + close lỗi, `response.text` lỗi/timeout, invalid output + close lỗi, chỉ close lỗi sau output hợp lệ, HTTP TestClient + giải phóng slot limiter & bảo toàn hạn mức 5/60s).
  - Tạo `services/api/tests/ai/test_launcher_env.py` (`5` tests): `get_settings()` không tự đọc `.env` khi import, `-ApiEnvFile` không tồn tại báo lỗi, `scripts/dev.ps1` nạp đường dẫn có khoảng trắng/Unicode tiếng Việt, precedence `process env > dotenv > defaults` trên child process thật, `uvicorn` không file `.env` vẫn chạy bình thường.
  - Cập nhật `docs/REPOSITORY_STRUCTURE.md`, `docs/AI_ASSISTANT.md`, `docs/DECISIONS.md` (`ADR-008`), `docs/PROJECT_STATUS.md`.
  - Chạy `.\scripts\check.ps1`: exit `0` (**95 passed, 0 failed, 0 skipped, 2 warnings**; **12 Web unit tests passed**; `lint`, `typecheck`, `build` PASS với `12` static pages).
- **File chạm:** `services/api/tests/ai/test_ai_insights.py`, `services/api/tests/ai/test_launcher_env.py`, `docs/{REPOSITORY_STRUCTURE,AI_ASSISTANT,DECISIONS,PROJECT_STATUS}.md`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** `.\scripts\check.ps1` → exit `0`.
- **Blocker:** Không có.
- **Bước tiếp theo:** M5 — Khởi chạy API/Web cô lập bằng launcher + fake env (`generation=false`), kiểm tra `/health`, `/api/v1/ai/status` và chạy Playwright browser check trên `/assistant` + smoke các route chính.

### M5 — DONE (Smoke API/Web cô lập bằng launcher & Playwright browser)
- **Thời điểm:** 2026-11-22T14:48+07:00 (Asia/Saigon)
- **Đã làm:**
  - Khởi chạy Backend qua `scripts/dev.ps1 -ApiEnvFile tmp/ai-qa-05/smoke_disabled.env -ApiPort 8000 -SkipWeb` (`GEMINI_GENERATION_ENABLED=false`) và Frontend `npm.cmd run start` (`:3000`).
  - Xác nhận `/health` trả `200` (`DEMO_SYNTHETIC_DATA`), `/api/v1/ai/status` trả `configured=true, sdk_installed=false, model_configured=true, generation_enabled=false, can_generate=false, status="SDK_MISSING"`.
  - Chạy `playwright-cli -s=ai-qa-05 run-code --filename=apps/web/tests/e2e/ai-assistant.playwright.txt` → exit `0` (**33/33 checks pass**, `pageErrors: []`, 6 lỗi mạng có chủ đích khi fault injection; không sửa UI vì error mapping đã khớp).
  - Dọn sạch đúng PID API/Web, session Playwright, thư mục `.playwright-cli/` và file `smoke_disabled.env`; lưu `docs/orchestration/evidence/AI_QA_05_BROWSER_EVIDENCE.json`.
- **File chạm:** `docs/orchestration/evidence/AI_QA_05_BROWSER_EVIDENCE.json`, `docs/orchestration/progress/AI-QA-05.md`.
- **Lệnh đã chạy:** Playwright E2E + launcher smoke (exit `0`).
- **Blocker:** Không có (Gemini thật: `NOT_RUN`).
- **Bước tiếp theo:** M6 — Ghi snapshot sau cùng, `AI_QA_05_RESULTS.json` và bàn giao `docs/orchestration/handovers/AI-QA-05.md`.

### M6 — READY_FOR_REVIEW (Hoàn tất bàn giao AI-QA-05)
- **Thời điểm:** 2026-11-22T14:49+07:00 (Asia/Saigon)
- **Đã làm:**
  - Đối chiếu SHA-256 `26/26` file dữ liệu/model khớp hoàn toàn baseline (`DATA_DIFFS: []`) và ghi `docs/orchestration/evidence/AI_QA_05_SOURCE_SNAPSHOT.json`.
  - Ghi `docs/orchestration/evidence/AI_QA_05_RESULTS.json` và báo cáo bàn giao `docs/orchestration/handovers/AI-QA-05.md`.
- **Lệnh đã chạy:** Kiểm tra hash snapshot cuối (exit `0`).
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (chờ Codex review; chưa gọi Google Gemini thật).
