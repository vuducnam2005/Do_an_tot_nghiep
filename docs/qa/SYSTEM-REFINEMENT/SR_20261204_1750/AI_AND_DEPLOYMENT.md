# AI & DEPLOYMENT — Chẩn đoán, Khắc phục `9router` & Bằng chứng Triển khai Thực Tế (`SR_20261204_1750`)

> **Quy tắc bảo mật:** Toàn bộ khóa API, mật khẩu CSDL, `SOURCE_SECRET_KEY`, chuỗi kết nối và cookie phiên đều được xử lý độc quyền phía máy chủ và che kín (`<SET>`, `<REDACTED>`) trong tài liệu này. Tiến trình **`9router` (`http://localhost:20128/`, PID `31420`)** được giữ nguyên vẹn 100% xuyên suốt toàn bộ quá trình kiểm toán, sửa mã và triển khai.

---

## 1. Sơ Đồ Đường Đi Thực Tế (Topology Đã Triển Khai)

```text
[Trình duyệt người dùng]
   ├── Local chuẩn:  http://127.0.0.1:3000  (Cookie Secure=false theo requestOrigin)
   └── Public HTTPS: https://bridal-previews-outlets-rachel.trycloudflare.com
                                    │
                                    ▼  [cloudflared --protocol http2, PID 9444]
                 [Next.js 16.4.6 Production Server :3000 (PID 27248) — Same-Origin BFF /api/v1/*]
                    • Đối chiếu Origin / X-Forwarded-Proto với Allowlist APP_ORIGIN
                    • Chuyển HttpOnly Cookie `retail_decision_session` -> Authorization: Bearer
                    • Timeout `/api/v1/ai/*`: 90.000ms (route thường: 60.000ms)
                                    │
                                    ▼
                 [FastAPI Modular Monolith :8000 (PID 14044) — services/api/app/ai/*]
                    • Nạp kết hợp `.env` + `.env.auth.local` trong RAM (`run-with-env.py --override-parent`)
                    • AllowlistedToolExecutor (11 công cụ đọc phân quyền RBAC/ABAC)
                    • GeminiProvider (OpenAI-compatible `/v1/chat/completions`, trust_env=False, max_tokens=1200)
                    • EvidenceLedger + Numeric Verifier (`verifier.py`)
                                    │
                                    ▼
                 [9router Local Gateway — http://127.0.0.1:20128/v1 (PID 31420)]
                    • Giữ nguyên trạng 100%, không dừng/khởi động lại/đổi cấu hình
                    • Model đang chạy thực tế: `gemini/gemini-3.5-flash-lite` (`103` models khả dụng)
```

*(Với triển khai container Docker trong `infra/compose.deploy.yml`, container `api` kết nối tới máy chủ chứa `9router` qua cầu nối nội bộ `http://host.docker.internal:20128/v1` nhờ `extra_hosts: ["host.docker.internal:host-gateway"]` và `_LOOPBACK_HOSTS` mở rộng có kiểm soát).*

---

## 2. Bảng Cấu Hình Đã Che Bí Mật (Trước & Sau Khắc Phục)

| Hạng mục | Local / Native Tunnel (Trước sửa) | Docker Compose (Trước sửa) | Sau khắc phục (`SR_20261204_1750`) |
| --- | --- | --- | --- |
| Nguồn nạp cấu hình | `uvicorn --env-file .env.auth.local` (`override=False`, bỏ sót `.env` nếu tách file) | `infra/compose.deploy.yml` (`DEPLOY_*`) | `run-with-env.py --base-env-file .env --env-file .env.auth.local --override-parent` (nạp sạch trong RAM) |
| Công tắc sinh AI | `GEMINI_GENERATION_ENABLED=true` (có thể bị biến môi trường cha ghi đè ngầm) | Mặc định `DEPLOY_GEMINI_ENABLED=false` (tắt ngầm) | Nạp tường minh từ tệp cấu hình đích, dọn biến cha bị kẹt |
| Khóa xác thực | `<SET len=35>` (chỉ ở Backend) | `<EMPTY>` nếu chưa truyền `.env.deploy.local` | `<SET len=35>` (chỉ ở Backend; chặn gửi nhầm sang Google SDK nếu thiếu `GEMINI_BASE_URL`) |
| Base URL tới `9router` | `http://127.0.0.1:20128/v1` *(nhưng nếu ghi `http://localhost:20128` thiếu `/v1` sẽ bị `404 HTML`)* | `http://host.docker.internal:20128/v1` **bị từ chối ngay tại `_normalize_gateway_base_url`** | Tự chuẩn hóa thêm `/v1` khi path rỗng, cắt `/chat/completions` lặp; cho phép `host.docker.internal` với `trust_env=False` |
| Model alias | `gemini/gemini-3.5-flash-lite` | Mặc định `gemini-2.5-flash` | `gemini/gemini-3.5-flash-lite` (khớp danh sách `103` model thực tế trên `/v1/models`) |
| Trần `max_tokens` Gateway | `600` | `600` | `1200` (ngăn cắt cụt chuỗi JSON tiếng Việt có dẫn chứng) |
| BFF Cookie `Secure` khi bật Tunnel | **Lỗi:** Bắt buộc `Secure=true` cả trên `http://127.0.0.1:3000` -> gây `401 AUTHENTICATION_REQUIRED` | Theo `APP_ORIGIN` | Xét `requestOrigin` trước: `false` cho `http://127.0.0.1:3000`, `true` cho `https://*.trycloudflare.com` |
| Giao thức Cloudflare Tunnel | Mặc định `quic` (timeout DNS UDP + thoát hẳn khi `429`) | Mặc định `quic` | `--protocol http2` kèm cơ chế thử lại backoff `6s/12s/20s` khi gặp `429 Tunnelstore` và tái sử dụng hầm đang sống |

---

## 3. Năm Nguyên Nhân Gốc Rễ Đã Chứng Minh Thực Nghiệm & Khắc Phục

1. **Lỗi Cookie `Secure=true` trên HTTP cục bộ khi chạy song song HTTPS Tunnel (`apps/web/src/lib/auth/bff.ts`, `route.ts`):**
   - *Chứng minh M0:* Khi `deploy-public.ps1` đặt `APP_ORIGIN="https://...trycloudflare.com,http://127.0.0.1:3000,http://localhost:3000"`, `POST /api/v1/auth/login` tại `http://127.0.0.1:3000` trả `Set-Cookie: retail_decision_session=...; Secure`, làm các yêu cầu kế tiếp tới `/api/v1/ai/status` và `/api/v1/ai/chat` trên HTTP nội bộ nhận `401 AUTHENTICATION_REQUIRED`.
   - *Khắc phục:* `shouldUseSecureCookie` kiểm tra `options?.requestOrigin` trước tiên và `route.ts` dùng `resolveEffectiveRequestOrigin` đối chiếu `Origin` / `x-forwarded-proto` với `getAllowedOrigins()`.
2. **Lỗi chặn nhầm `NUMERIC_MISMATCH_BLOCKED` với quy cách bao bì mặt hàng & điểm dữ liệu chuỗi (`verifier.py`, `tools.py`):**
   - *Chứng minh từ CSDL `ai_conversation_messages` (ID `2`, `4`):* Khi người dùng hỏi Top sản phẩm bán chạy hoặc xu hướng ngày mới nhất, LLM trích dẫn đúng `"Bánh quy bơ 120g"`, `"Sữa tắm chai 250ml"`, `"Dầu gội chai 180ml"` hoặc số liệu ngày cuối `6.584.300 ₫` từ `<GROUNDED_TOOL_FACTS_JSON>`, nhưng `verifier.py` tách `120`, `250`, `180` thành số độc lập `>= 100` chưa có trong `ledger.facts` và chặn toàn bộ câu trả lời!
   - *Khắc phục:* Che tên thực thể có trong `ledger.citations` + quy cách vật lý dính liền số (`120g`, `250ml`, `5kg`), đồng thời đăng ký đầy đủ các điểm chuỗi thời gian/báo cáo/dự báo từ công cụ đọc vào `EvidenceLedger` (vẫn chặn 100% mọi con số bịa đặt).
3. **Chuẩn hóa đường dẫn `/v1` tới `9router` & Cầu nối Docker `host.docker.internal` (`gemini.py`, `compose.deploy.yml`):**
   - *Chứng minh thực nghiệm:* Gọi `POST http://127.0.0.1:20128/chat/completions` (thiếu `/v1`) trả `404 text/html` (trang giao diện Next.js của `9router`), trong khi `POST http://127.0.0.1:20128/v1/chat/completions` trả `200 application/json` (`944ms`). Ngoài ra `http://host.docker.internal:20128/v1` trước đây bị `_normalize_gateway_base_url` từ chối thẳng (`None`).
   - *Khắc phục:* Tự động chuẩn hóa path rỗng thành `/v1`, cắt `/chat/completions` thừa, bổ sung `host.docker.internal` vào `_LOOPBACK_HOSTS` (`trust_env=False`) và thêm `extra_hosts` vào `compose.deploy.yml`.
4. **Chặn gửi nhầm khóa tổng hợp `9router` sang Google SDK & Nâng trần JSON/Timeout (`gemini.py`, `route.ts`):**
   - Chặn cấu hình thiếu `GEMINI_BASE_URL` khi khóa không mang tiền tố `AIza` (báo rõ `NOT_CONFIGURED` thay vì gửi khóa nội bộ ra ngoài), nâng `DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS` lên `1200` và nâng BFF timeout cho `/api/v1/ai/*` lên `90s`.
5. **Nạp biến môi trường sạch trong RAM, Retry `429` & Ổn định Tunnel HTTP/2 (`run-with-env.py`, `deploy-public.ps1`):**
   - Hợp nhất `.env` + `.env.auth.local` và ghi đè biến môi trường cũ của shell cha trong bộ nhớ; chuyển `cloudflared` sang `--protocol http2` kèm cơ chế thử lại backoff `6s/12s/20s` khi gặp giới hạn tần suất `429 Tunnelstore`.

---

## 4. Kết Quả Kiểm Thử Tự Động Nhánh AI & BFF

- `node --test apps/web/tests/unit/auth-bff.test.mjs`: **`37/37 PASSED`**
- `python scripts/verify-gemini-sdk-offline.py`: **`PASSED` (`exit 0`)**
- `pytest services/api/tests/test_ai_9router_deploy_fix.py`: **`12/12 PASSED`**
- `pytest services/api/tests -k "ai"`: **`127/127 PASSED`** (nằm trong tổng thể **`390/390` `pytest` `PASSED`**)
- `python scripts/ops_security_scan.py` & `ops_verify_release.py`: **`PASSED` (`0` rò rỉ bí mật trên `1.145` tệp)**

---

## 5. Bằng Chứng Kiểm Thử AI Thực Tế Sau Triển Khai (`AI_LIVE_DEPLOY_VERIFIED`)

### 5.1. Kiểm thử trực tiếp qua URL HTTPS công khai (`https://bridal-previews-outlets-rachel.trycloudflare.com`)
- **Hồ sơ JSON tự động:** `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/public_deploy_ai_verification.json`
- **Xác thực Cookie HTTPS:** `loginOk = true`, `secureCookiePresent = true` (`HttpOnly=true, Secure=true`), `httpErrors = []` (`0` lỗi 4xx/5xx).
- **Trạng thái `/api/v1/ai/status`:** `HTTP 200`, `status = "READY_WITH_API_KEY"`, `can_generate = true`.
- **Lượt 1 (`POST /api/v1/ai/chat` -> `HTTP 200` trong `9.215ms`, `2` tool calls, `5` dẫn chứng):**
  - *Câu hỏi:* `"Tổng doanh thu toàn kỳ hiện tại là bao nhiêu và top 3 sản phẩm dẫn đầu doanh thu gồm những mặt hàng nào?"`
  - *Dẫn chứng & đối soát số học:* `[C1]` Tổng doanh thu `4.618.756.400 ₫`, `[C2]` `41.136 đơn`, `[C5]` `Gạo thơm túi 5kg` `285.627.400 ₫`, `[C6]` **`Bánh quy bơ 120g`** `223.141.400 ₫`, `[C7]` **`Sữa tắm chai 250ml`** `199.465.000 ₫` — **vượt hậu kiểm `verifier.py` sạch sẽ, không còn lỗi chặn nhầm `120g`/`250ml`!**
  - *Ảnh chụp:* `screenshots/deploy/public_https_05_assistant_turn1_1440x900.png`
- **Lượt 2 nối tiếp cùng hội thoại (`POST /api/v1/ai/conversations/aconv_d8729321e9f0e27d019e/messages` -> `HTTP 200` trong `7.227ms`, `sameConversation = true`, huy hiệu xanh `✓ Số liệu khớp nguồn đối chiếu`):**
  - *Câu hỏi:* `"So sánh ngắn gọn đóng góp của mặt hàng đứng đầu vừa nêu và cho biết nhóm ngành hàng nào đang chiếm tỷ trọng lớn nhất?"`
  - *Nội dung trả lời:* Mặt hàng đứng đầu `Gạo thơm túi 5kg` đạt `285.627.400 ₫` `[C5]` (`6,18%` tổng doanh thu); nhóm ngành hàng lớn nhất là `Gạo và ngũ cốc đóng gói` đạt `874.855.400 ₫` (`18,94%`) `[C10]` — khớp tuyệt đối `0 ₫` so với DuckDB Gold!
  - *Ảnh chụp:* `screenshots/deploy/public_https_06_assistant_turn2_1440x900.png`

### 5.2. Kiểm thử độc lập trên trình duyệt tích hợp Antigravity (`http://127.0.0.1:3000` — `BROWSER_HOST_FACTS` Verified)
- **Subagent ID:** `db886da6-d2cb-4b53-8bda-d97c254d259d` (`visited_origins: http://127.0.0.1:3000`, `blocked_origins: none`)
- **Kết quả:** Đăng nhập thành công với `Secure=false` trên HTTP cục bộ (chứng minh song song cả HTTP `:3000` và HTTPS Tunnel hoạt động đồng thời không xung đột cookie!), thực hiện 2 lượt hỏi–đáp liên tiếp trên `/assistant`, cả 2 lượt đều đạt huy hiệu xanh `Số liệu khớp nguồn đối chiếu` với `0` lỗi console/5xx.
- **Ảnh chụp đã xác thực bởi Host:** `screenshots/deploy/antigravity_browser_turn1.png`, `screenshots/deploy/antigravity_browser_host_verified_turn2.png`.

---

## 6. Quy Trình Khởi Động Lại & Hoàn Nguyên An Toàn (Rollback Runbook)

1. **Khởi chạy lại bản triển khai hiện hành (tự động bảo vệ `9router :20128`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -TunnelProtocol http2
   ```
2. **Hoàn nguyên mã nguồn về trạng thái trước `SYSTEM-REFINEMENT` (`SHA-256: 4999292e...`) nếu cần:**
   - Giải nén bản sao lưu nguyên trạng `%TEMP%\retail-decision-ai-sr-backup\SR_20261204_1750\pre_change_source.zip` (đối chiếu với `pre_change_source_manifest.json`), sau đó chạy lại lệnh `deploy-public.ps1` kèm `-RebuildWeb`.
3. **Hoàn nguyên CSDL (chỉ khi cần — đợt này KHÔNG thay đổi migration/schema CSDL, giữ nguyên `20261128_0044` / `208` bảng):**
   - Bản sao lưu `pg_dump` trước thực thi được lưu tại `tmp/backups/retail_decision_ai_pre_sr_20261204_1750.dump` (`6,31 MB`, `sha256_prefix = 1d808e55de32876d`).
