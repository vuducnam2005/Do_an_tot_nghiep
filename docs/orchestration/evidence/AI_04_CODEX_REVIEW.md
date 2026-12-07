# Review AI-04 — MVP đã có, cần sửa cấu hình khởi chạy và lỗi SDK

Ngày **2026-11-22, Asia/Saigon**. Branch `main`, HEAD `UNBORN`. Kết luận **CHANGES_REQUESTED** cho các điểm dưới đây; không phủ nhận phần API/UI đã triển khai và kiểm thử offline. Chưa có USER_APPROVED, commit hoặc gọi Gemini thật.

## Phần đã xác minh

- Đã đọc handover/progress/source AI-04; tồn tại POST `/api/v1/ai/insights`, GET readiness, context có căn cứ, kill switch, rate limiter và trang `/assistant`.
- Codex chạy lại root `.\scripts\check.ps1`, exit **0**: **89 pytest passed, 2 warnings; 12 Web unit passed; lint/typecheck/build pass**, 12 static pages. Log local: `tmp/ai-04-codex-check.log`.
- Snapshot source/docs AI-04 khớp **122/122 file**, dữ liệu/model khớp **26/26 hash**.
- Browser **chưa chạy lại bởi Codex trong lượt review này**. 33 browser checks là bằng chứng agent AI-04 đã bàn giao, không phải kết quả chạy lại của Codex.
- `google-genai` mới được dry-run dependency theo bàn giao; adapter hiện được test với fake SDK. Không gọi mạng Google Gemini.

## R1 — P1: hướng dẫn `.env` không đủ để Backend nhận cấu hình

Tại `scripts/dev.ps1:23`, lệnh Uvicorn không có `--env-file`; `get_settings()` đọc `os.environ` và không nạp dotenv. Nhưng `docs/AI_ASSISTANT.md:137` hướng dẫn tạo `.env` rồi chạy dev script để bật Gemini.

Probe chạy subprocess tại thư mục tạm có `.env` chứa model marker giả, đã loại biến GEMINI trong môi trường con: `get_settings().gemini_model` **không nhận marker**. Đây là bằng chứng về thiếu nạp dotenv khi chạy trực tiếp; kết hợp source launcher xác nhận đường khởi chạy được tài liệu hướng dẫn cũng thiếu bước nạp. Không mở/đọc `.env` thật của người dùng. Nếu người dùng đã export biến ở process cha thì cấu hình vẫn có thể hoạt động.

Yêu cầu sửa: một cách nạp env local rõ ràng tại entrypoint, đường dẫn xác định và precedence có test; giữ core settings/test không tự dò secret. Không in key hoặc tự bật generation.

## R2 — P1: boundary SDK chưa bao trọn tạo client, cleanup và đọc output

Trong `services/api/app/ai/providers/gemini.py`:

- `genai.Client(...)` ở dòng **155** nằm ngoài try/except.
- `close_fn()` ở dòng **176** có thể ném lỗi trong finally và che lỗi timeout đang được map.
- `response.text` ở dòng **178** được truy cập ngoài try/except.

Probe fake SDK offline, cả gọi provider trực tiếp và HTTP TestClient:

| Tình huống | Quan sát hiện tại | Kết quả cần có |
|---|---|---|
| Constructor ném lỗi | Raw RuntimeError; HTTP500 INTERNAL_SERVER_ERROR | HTTP502 AI_PROVIDER_ERROR, message an toàn |
| Generation timeout, close cũng lỗi | Cleanup che timeout; HTTP500 INTERNAL_SERVER_ERROR | Giữ HTTP504 AI_PROVIDER_TIMEOUT |
| Đọc response.text ném lỗi | Raw ValueError; HTTP500 INTERNAL_SERVER_ERROR | HTTP502 AI_INVALID_RESPONSE hoặc mapping invalid response được chốt trong prompt |

**Không quan sát secret leak về HTTP client**: global handler đã làm sạch lỗi500. Vấn đề được xác nhận là sai error contract và exception lifecycle; raw exception vẫn thoát adapter, không được mô tả thành sự cố rò secret đã xảy ra.

Bằng chứng máy đọc được: [AI_05_REVIEW_PROBES.json](AI_05_REVIEW_PROBES.json). Tất cả dùng key/model giả, dependency overrides được phục hồi, limiter reset sau probe. Không gọi Google, không sửa data/models hoặc source ứng dụng.

## Việc tiếp theo

Giao **một** [prompt AI-QA-05](../prompts/AI-QA-05-gemini-reliability-and-local-setup.md) để sửa R1/R2, thêm regression và kiểm tra adapter với SDK đã pin qua transport offline. Sau khi ổn định luồng này mới mở rộng Hỗ trợ quyết định; dữ liệu thật/nghiên cứu, PostgreSQL/Auth và Mobile vẫn là các chặng riêng. Không coi việc test xanh là giấy phép tự bật Gemini thật.
