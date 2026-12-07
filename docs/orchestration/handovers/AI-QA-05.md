# Bàn Giao Task AI-QA-05 (`READY_FOR_REVIEW`)

- **Task ID:** `AI-QA-05` — Hoàn thiện cách chạy local và xử lý lỗi Gemini
- **Ngày hoàn thành bàn giao:** 2026-11-22 (Asia/Saigon)
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Baseline đối chiếu:** `docs/orchestration/evidence/AI_QA_05_BASELINE.json`
- **Snapshot đầu / cuối:** `docs/orchestration/evidence/AI_QA_05_START_SNAPSHOT.json`, `docs/orchestration/evidence/AI_QA_05_SOURCE_SNAPSHOT.json`
- **Trạng thái cuối:** **`READY_FOR_REVIEW`** (offline tested; gọi mạng Google Gemini thật **`NOT_RUN` / `NOT_VERIFIED` / `PENDING_USER_ACTION`**)

---

## 1. Đã Sửa Gì & Behavior Trước / Sau (R1 & R2)

1. **R1 — Đường khởi chạy local nạp env rõ ràng:**
   - **Trước:** `scripts/dev.ps1` chạy `uvicorn` không có `--env-file`; làm theo hướng dẫn tạo `<repo>/.env` nhưng Backend không đọc được cấu hình (`get_settings().gemini_model == ""`).
   - **Sau:** `scripts/dev.ps1` tự kiểm tra `<repo>/.env` (nếu tồn tại thì truyền `--env-file` cho `uvicorn`), hỗ trợ `-ApiEnvFile <đường_dẫn>` (resolve tương đối theo thư mục gốc repository, báo lỗi rõ trước khởi chạy nếu không tồn tại), xử lý đúng đường dẫn khoảng trắng/Unicode tiếng Việt trên Windows, dùng `-WindowStyle Hidden` cho các process nền. `get_settings()` vẫn chỉ đọc biến môi trường process (không tự quét `.env` khi import hay trong `pytest`). Thứ tự ưu tiên thực tế: **`Biến môi trường process cha > file .env (--env-file) > giá trị mặc định`** (`python-dotenv` `override=False`).
2. **R2 — Boundary lifecycle & lỗi SDK trong `GeminiProvider.generate_insight`:**
   - **Trước:** `genai.Client(...)` và `response.text` nằm ngoài `try/except`, còn `close_fn()` trong `finally` có thể ném lỗi che mất `AiProviderTimeoutError` (khiến các probe trả HTTP `500 INTERNAL_SERVER_ERROR` thay vì `502`/`504`).
   - **Sau:**
     - Lazy import `google.genai`: `ModuleNotFoundError` → `503 AI_SDK_MISSING`; lỗi import khác → `502 AI_PROVIDER_ERROR`.
     - Tạo `HttpOptions`, `GenerateContentConfig`, `genai.Client(...)` và gọi `generate_content(...)` nằm trọn trong `try/except`: timeout → `504 AI_PROVIDER_TIMEOUT`, lỗi khác → `502 AI_PROVIDER_ERROR`; chỉ gọi `close()` nếu `client` được tạo thành công (đúng 1 lần).
     - Truy cập/validate `response.text`: timeout → `504 AI_PROVIDER_TIMEOUT`; lỗi đọc/parse không phải timeout, rỗng, sai kiểu hoặc > 6.000 ký tự → `502 AI_INVALID_RESPONSE`.
     - Cleanup `close()` trong `finally`: nếu đã có `primary_error` (ví dụ timeout hoặc invalid response), lỗi trong `close()` **không** che mất `primary_error`; nếu output hợp lệ nhưng chỉ `close()` lỗi → trả `502 AI_PROVIDER_ERROR` (không trả success). Mọi lỗi dùng `raise ... from None`, không lộ raw exception/key/prompt/path.

---

## 2. File Tạo / Sửa Theo Lớp

- **Backend (`services/api/`):**
  - Sửa: [services/api/app/ai/providers/gemini.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/providers/gemini.py)
  - Sửa: [services/api/tests/ai/test_ai_insights.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ai/test_ai_insights.py) (`test_r2_gemini_provider_full_sdk_lifecycle_and_http_error_contract`)
  - Tạo mới: [services/api/tests/ai/test_launcher_env.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ai/test_launcher_env.py) (`5` tests)
- **Frontend (`apps/web/`):** Không sửa mã nguồn UI/API client vì error mapping trong `assistant-helpers.ts` đã khớp đầy đủ `502`/`503`/`504`/`AI_INVALID_RESPONSE`/`AI_PROVIDER_ERROR`/`AI_PROVIDER_TIMEOUT`.
- **Scripts & Docs:**
  - Sửa: [scripts/dev.ps1](file:///d:/luufilecode/DoAnTotNghiep/scripts/dev.ps1), [.env.example](file:///d:/luufilecode/DoAnTotNghiep/.env.example), [README.md](file:///d:/luufilecode/DoAnTotNghiep/README.md), [docs/AI_ASSISTANT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/AI_ASSISTANT.md), [docs/REPOSITORY_STRUCTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPOSITORY_STRUCTURE.md), [docs/DECISIONS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISIONS.md), [docs/PROJECT_STATUS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/PROJECT_STATUS.md)
  - Tạo mới: [scripts/verify-gemini-sdk-offline.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/verify-gemini-sdk-offline.py)
- **Bằng chứng & Venv tạm:** `docs/orchestration/progress/AI-QA-05.md`, `docs/orchestration/handovers/AI-QA-05.md`, `docs/orchestration/evidence/AI_QA_05_{START_SNAPSHOT,SDK_OFFLINE_EVIDENCE,BROWSER_EVIDENCE,RESULTS,SOURCE_SNAPSHOT}.json`; venv tạm cài `requirements-ai.txt` nằm tại `tmp/ai-qa-05/.venv` (gitignored, không đổi `services/api/.venv`).

---

## 3. Lệnh, Kết Quả & Phân Biệt Kiểm Thử (Fake SDK vs Offline Real SDK vs Live Gemini)

| Hạng mục | Lệnh / CWD | Exit | Kết quả thực tế | Bản chất kiểm thử |
|---|---|---|---|---|
| Suite toàn repo sau sửa cuối | `.\scripts\check.ps1` (`D:\luufilecode\DoAnTotNghiep`) | `0` | **95 pytest passed** (0 fail, 0 skip, 2 warnings), **12 Web unit passed**, `lint` PASS, `typecheck` PASS, `build` PASS (`12` static pages) | **Fake SDK + Subprocess launcher thật** (trong `services/api/.venv` không cài `google-genai`) |
| Kiểm chứng SDK thật offline | `tmp\ai-qa-05\.venv\Scripts\python.exe scripts\verify-gemini-sdk-offline.py` (`D:\luufilecode\DoAnTotNghiep`) | `0` | **5/5 kịch bản pass** (`total_transport_requests: 5`), chứng minh `google-genai==2.8.0` thật (`pydantic==2.10.3`, `httpx==0.28.1`, Python `3.12.6`) serialize/parse/no-retry (`attempts=1`) đúng; [AI_QA_05_SDK_OFFLINE_EVIDENCE.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/AI_QA_05_SDK_OFFLINE_EVIDENCE.json) | **SDK thật qua `httpx.MockTransport`** (chặn socket mạng, `MOCK_FOR_TEST_ONLY`) |
| Smoke API + Web + Playwright | `scripts/dev.ps1 -ApiEnvFile tmp/ai-qa-05/smoke_disabled.env` + `next start` + `playwright-cli -s=ai-qa-05 run-code --filename=apps/web/tests/e2e/ai-assistant.playwright.txt` | `0` | `/health` 200, `/api/v1/ai/status` báo `SDK_MISSING` + `can_generate: false`, **33/33 Playwright checks pass**, `pageErrors: []`; [AI_QA_05_BROWSER_EVIDENCE.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/AI_QA_05_BROWSER_EVIDENCE.json) | **Live local unmocked** (default/status/smoke) + **`MOCK_FOR_TEST_ONLY`** (faults/answers) |
| Gọi mạng Google Gemini thật | — | — | Chưa chạy (`GEMINI_GENERATION_ENABLED=false`) | **CHƯA CHẠY (`NOT_RUN / NOT_VERIFIED / PENDING_USER_ACTION`)** |

---

## 4. Cách Chạy Local Mới & Mặc Định An Toàn

- **Mặc định (không cần `.env` hay API key):** chạy `.\scripts\dev.ps1` — nếu không có `<repo>/.env`, hệ thống chạy với biến process và mặc định (`GEMINI_GENERATION_ENABLED=false`, nút gửi bị khóa an toàn).
- **Với file env tại `<repo>/.env` hoặc `-ApiEnvFile`:**
  - `.\scripts\dev.ps1` tự nạp `<repo>\.env` nếu tồn tại qua `uvicorn --env-file`.
  - Hoặc chỉ định file riêng: `.\scripts\dev.ps1 -ApiEnvFile path\to\custom.env`.
  - Precedence: `Biến môi trường đã export trong process cha > file env > mặc định`. `GEMINI_GENERATION_ENABLED` chỉ bật khi nhận `true`/`1`/`yes`.

---

## 5. Hash Dữ Liệu/Model, Snapshot & Bước Tiếp Theo

- **HEAD:** `UNBORN` (nhánh `main`, chưa commit/push).
- **26/26 file dữ liệu/model (`data/`, `data/models/`):** khớp 100% trước/sau (`DATA_DIFFS: []`), xem [AI_QA_05_SOURCE_SNAPSHOT.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/AI_QA_05_SOURCE_SNAPSHOT.json).
- **Tổng hợp kết quả:** [AI_QA_05_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/AI_QA_05_RESULTS.json).
- **Chưa chạy / Giới hạn:** Cuộc gọi Google Gemini thật qua internet chưa thực hiện (`PENDING_USER_ACTION`).
- **Bước tiếp theo:**
  1. Codex rà soát bàn giao `AI-QA-05` và xác nhận R1/R2 đã khắc phục.
  2. Sau khi ổn định, có thể giao task MVP **Hỗ trợ quyết định** chỉ dựa trên bằng chứng; không tự bật Gemini thật hoặc mở rộng scope ngoài phê duyệt của người dùng.
