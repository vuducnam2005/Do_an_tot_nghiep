# Báo Cáo Kỹ Thuật Agent A6 — AI Gateway, Numeric Verifier, BFF Session & Deployment (`SR_20261204_1750`)

- **Agent thực thi:** A6 (AI Gateway & Deployment Specialist)
- **Mốc thực thi:** Giai đoạn III (`M3`)
- **Trạng thái hoàn thành:** `COMPLETED` — Toàn bộ kiểm thử Backend AI (`127/127`), kiểm thử chuyên biệt 9router/Verifier/Deploy (`12/12`), BFF unit tests (`37/37`), Offline SDK/Gateway check và `ops_security_scan` đạt `100% PASS`.
- **Tuân thủ hàng rào an toàn:**
  - Tuyệt đối không dừng, không khởi động lại và không thay đổi cấu hình tiến trình `9router` (`localhost:20128`), FastAPI (`127.0.0.1:8000`, PID `3684`) và Next.js (`127.0.0.1:3000`, PID `23776`).
  - Không ghi, không in và không để lộ bất kỳ giá trị khóa bí mật, mật khẩu, chuỗi kết nối hay phiên đăng nhập nào trong mã nguồn, nhật ký hoặc tài liệu (`ops_security_scan`: `secret_findings_count = 0`).

---

## 1. Chẩn Đoán Gốc Rễ & Các Bản Sửa Kỹ Thuật Đã Triển Khai

### 1.1. BFF Session Cookie `Secure`, Reverse Proxy Origin & Timeout Hội Thoại AI
- **Nguyên nhân gốc rễ:**
  1. `shouldUseSecureCookie` trong `apps/web/src/lib/auth/bff.ts` trước đây ưu tiên kiểm tra `APP_ORIGIN` trước `requestOrigin`. Khi triển khai song song đường hầm công khai Cloudflare (`APP_ORIGIN="https://*.trycloudflare.com,http://127.0.0.1:3000,http://localhost:3000"`), yêu cầu đăng nhập cục bộ tại `http://127.0.0.1:3000` vẫn bị gắn cờ `Secure=true`, khiến trình duyệt từ chối lưu/gửi lại cookie qua HTTP nội bộ.
  2. Khi đi qua Cloudflare Tunnel / reverse proxy với các yêu cầu thiếu `Origin` header, `route.ts` chưa đối chiếu `x-forwarded-proto` + `x-forwarded-host`/`host` với danh sách `getAllowedOrigins()`.
  3. Các lượt hội thoại AI nhiều vòng gọi qua cổng `9router` có thể vượt ngưỡng `60s` mặc định của BFF.
- **Giải pháp đã triển khai:**
  - Cập nhật `shouldUseSecureCookie` (`apps/web/src/lib/auth/bff.ts`): Kiểm tra `options?.requestOrigin` **trước tiên** — trả `true` cho `https://...`, trả `false` cho `isLocalHttpOrigin` (`http://127.0.0.1:...`, `http://localhost:...`) ngay cả khi `APP_ORIGIN` chứa thêm tên miền HTTPS công khai, giữ `true` (fail-closed) cho HTTP ngoài loopback, và chỉ fallback sang `APP_ORIGIN` -> `NODE_ENV` khi không có `requestOrigin`.
  - Bổ sung `resolveEffectiveRequestOrigin` và `getUpstreamTimeoutMsForPath` trong `bff.ts` và tích hợp vào `apps/web/src/app/api/v1/[...path]/route.ts`:
    - Ưu tiên `Origin` hợp lệ thuộc `getAllowedOrigins()`; khi thiếu `Origin`, tái tạo `https://<host>` từ `x-forwarded-proto=https` + `x-forwarded-host`/`host` và chỉ chấp nhận nếu khớp `getAllowedOrigins()`, ngược lại dùng `request.nextUrl.origin`.
    - Nâng `AbortSignal.timeout(...)` cho toàn bộ nhánh `/api/v1/ai/*` lên `90_000` ms (`AI_BFF_UPSTREAM_TIMEOUT_MS`), giữ nguyên `60_000` ms cho các route nghiệp vụ còn lại.

### 1.2. Chuẩn Hóa URL `9router`, Cầu Nối Docker `host.docker.internal`, Ngân Sách Token & Chặn Gửi Nhầm Khóa (`gemini.py`)
- **Nguyên nhân gốc rễ:**
  1. Người vận hành cấu hình `GEMINI_BASE_URL=http://localhost:20128` hoặc `http://127.0.0.1:20128/` (thiếu `/v1`) khiến lời gọi ghép thành `/chat/completions` trả `404 HTML` trên `9router`, hoặc cấu hình dư `/v1/chat/completions` sinh `/v1/chat/completions/chat/completions`.
  2. Khi chạy trong Docker container (`compose.deploy.yml`), Backend cần gọi `http://host.docker.internal:20128/v1` mà không bị đẩy qua `HTTP_PROXY` môi trường.
  3. Nếu quên đặt `GEMINI_BASE_URL` trong khi `GEMINI_API_KEY` mang khóa tổng hợp của `9router` (không bắt đầu bằng `AIza`), hệ thống sẽ gửi nhầm khóa nội bộ sang Google SDK trực tiếp và nhận lỗi xác thực.
  4. Trần mặc định `DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS = 600` dễ cắt cụt chuỗi JSON tiếng Việt có dẫn chứng hoặc mô hình có `reasoning_tokens`.
- **Giải pháp đã triển khai (`services/api/app/ai/providers/gemini.py`, `llmops_service.py`, `config.py`):**
  - Mở rộng `_LOOPBACK_HOSTS` thành `{"127.0.0.1", "localhost", "::1", "host.docker.internal"}` cho cả `_normalize_gateway_base_url` và `_is_loopback_gateway` (bảo toàn `follow_redirects=False`, `trust_env=False` cho mọi kết nối nội bộ/host-bridge, từ chối hoàn toàn HTTP từ xa, userinfo, query, fragment, params và ký tự điều khiển).
  - Chuẩn hóa đường dẫn gốc thông minh: tự động cắt dấu `/` cuối, cắt hậu tố `/chat/completions` nếu cấu hình dư, tự động gắn `/v1` khi đường dẫn gốc rỗng (`""` hoặc `"/"`), và giữ nguyên các đường dẫn tường minh hợp lệ (`/v1`, `/api/v1`, `/openai/v1`).
  - Bổ sung chốt chặn `_requires_gateway_url_for_key`: khi `bool(self._api_key)` và `not self._base_url` nhưng khóa không bắt đầu bằng `"AIza"`, đặt `is_configured = False` (`status = "NOT_CONFIGURED"`) kèm hướng dẫn tiếng Việt rõ ràng cần cấu hình `GEMINI_BASE_URL` (không bao giờ lộ khóa hay URL nội bộ).
  - Nâng `DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS` lên `1200` (giữ `600` cho nhánh SDK trực tiếp) và đồng bộ mặc định snapshot cấu hình trong `llmops_service.py` cũng như bóc dấu nháy bao ngoài biến môi trường trong `config.py`.

### 1.3. Khắc Phục Chặn Nhầm `NUMERIC_MISMATCH_BLOCKED` (`verifier.py` & `tools.py`)
- **Nguyên nhân gốc rễ:**
  1. Trong câu trả lời có tên mặt hàng/đơn vị thật như `"Bánh quy bơ 120g"`, `"Sữa tắm chai 250ml"`, `"Dầu gội chai 180ml"`, `"Nước suối 500ml"`, `"Gạo thơm túi 5kg"` hoặc `"Cửa hàng 125 Nguyễn Huệ"`, bộ biểu thức `_NUMERIC_CLAIM_RE` tách các con số quy cách/tên gọi (`120`, `250`, `180`, `500`, `125`) thành số độc lập `>= 100` và chặn nhầm vì không tìm thấy trong `ledger.facts`.
  2. Các công cụ đọc (`query_semantic_metrics`, `preview_business_report`, `query_scoped_forecast`, `query_deep_analytics_breakdown`, v.v.) đưa chuỗi ngày gần nhất/cao nhất/thấp nhất, các dòng báo cáo xem trước và giá trị trung bình/bước dự báo vào `<GROUNDED_TOOL_FACTS_JSON>` cho LLM đọc nhưng chưa đăng ký đủ các số đó vào `EvidenceLedger`.
- **Giải pháp đã triển khai:**
  - Trong `services/api/app/ai/verifier.py`:
    - Mở rộng `EvidenceLedger` với `entity_labels`, `add_entity_label` và `add_supporting_value`; tự động tách biến thể tên thực thể từ `ledger.citations` (`cite.label_vi`) và che (mask) các tên thực thể có chứa chữ số trước khi quét số học (kèm negative lookahead không bao giờ che nếu ngay sau đó là đơn vị tiền tệ/phần trăm `%|₫|đồng|vnd|đ`).
    - Bổ sung `_PACKAGING_SPEC_RE` (`\b\d+(?:[.,]\d+)?(?:mg|kg|gr|g|ml|l|cm|mm|oz)\b`) để che quy cách đóng gói vật lý dính liền số, đồng thời **giữ nguyên kiểm tra nghiêm ngặt 100%** đối với mọi con số tiền tệ, phần trăm, số đơn/sản phẩm và số độc lập `>= 100` không thuộc thực thể nguồn.
    - Cho phép `json.loads(..., strict=False)` trong `extract_structured_llm_payload` để xử lý an toàn ký tự xuống dòng trực tiếp trong JSON từ các mô hình qua `9router`.
  - Trong `services/api/app/ai/tools.py`:
    - Đăng ký đầy đủ các điểm dữ liệu chuỗi thời gian (`tail_series`, `comp_tail`, `latest_bucket`, `peak_bucket`, `lowest_bucket`), dòng báo cáo mẫu (`projected_rows`), dự báo trung bình ngày và từng bước dự báo (`forecast_steps`), cùng các chỉ số phụ trợ hợp lệ của công cụ đọc vào `bundle.ledger` (tuyệt đối không đăng ký bất kỳ con số nào từ văn bản tài liệu không đáng tin `search_governed_knowledge_docs`).

### 1.4. Nạp Biến Môi Trường Kết Hợp Trong Bộ Nhớ & Công Cụ Triển Khai (`run-with-env.py`, `deploy-public.ps1`, `dev.ps1`, `compose.deploy.yml`)
- **Giải pháp đã triển khai:**
  - `scripts/run-with-env.py`: Bổ sung `build_merged_child_env` hỗ trợ `--base-env-file` (`.env` làm nền) + `--env-file` (`.env.auth.local` ghi đè `.env`), cờ `--override-parent` dọn sạch các biến `GEMINI_*`, `SALES_*`, `ANALYTICS_*` cũ bị kẹt trong PowerShell cha và `--preserve-parent` để giữ `CORS_ORIGINS` động — thực hiện hoàn toàn trong RAM (`shell=False`, không ghi tệp tạm chứa bí mật, không in biến môi trường).
  - `scripts/deploy-public.ps1` & `scripts/dev.ps1`:
    - Kết hợp tự động `.env` + `-ApiEnvFile` qua `run-with-env.py` trong `deploy-public.ps1` (và tùy chọn `-IncludeDotEnvBase` / `-OverrideParentEnv` trong `dev.ps1`).
    - Thêm `-TunnelProtocol` (mặc định `"http2"`) truyền `--protocol http2` cho `cloudflared tunnel` nhằm khắc phục lỗi timeout UDP/QUIC trên Windows.
    - Thêm `-ReplaceExisting` có rào chắn xác minh chặt đường dẫn thực thi/dòng lệnh thuộc dự án trên cổng `3000`/`8000` và khóa bảo vệ cứng cấm đụng chạm cổng/PID `20128` của `9router`.
  - `infra/compose.deploy.yml`, `infra/.env.deploy.example`, `.env.example`: Bổ sung `extra_hosts: ["host.docker.internal:host-gateway"]` cho container `api`, `--protocol ${DEPLOY_TUNNEL_PROTOCOL:-http2}` cho `cloudflared`, và hướng dẫn cấu hình kết nối `9router` rõ ràng (không chứa khóa thật).

---

## 2. Danh Sách Tệp Đã Tạo / Chỉnh Sửa (Đúng Phạm Vi Khóa Sở Hữu A6)

1. [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts)
2. [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/%5B...path%5D/route.ts)
3. [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs)
4. [gemini.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/providers/gemini.py)
5. [verifier.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/verifier.py)
6. [tools.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/tools.py)
7. [llmops_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/llmops_service.py)
8. [config.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/config.py)
9. [test_ai_insights.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/ai/test_ai_insights.py)
10. [test_ai_9router_deploy_fix.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/test_ai_9router_deploy_fix.py) *(tạo mới)*
11. [run-with-env.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/run-with-env.py)
12. [deploy-public.ps1](file:///d:/luufilecode/DoAnTotNghiep/scripts/deploy-public.ps1)
13. [dev.ps1](file:///d:/luufilecode/DoAnTotNghiep/scripts/dev.ps1)
14. [verify-gemini-sdk-offline.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/verify-gemini-sdk-offline.py)
15. [compose.deploy.yml](file:///d:/luufilecode/DoAnTotNghiep/infra/compose.deploy.yml)
16. [.env.deploy.example](file:///d:/luufilecode/DoAnTotNghiep/infra/.env.deploy.example)
17. [.env.example](file:///d:/luufilecode/DoAnTotNghiep/.env.example)

---

## 3. Lệnh Kiểm Thử Đã Chạy & Kết Quả Thực Tế

| Lệnh kiểm thử | Kết quả | Chi tiết |
| --- | --- | --- |
| `node --test apps/web/tests/unit/auth-bff.test.mjs` | **PASS** | `37/37` tests pass (`0` fail) — kiểm chứng đầy đủ mixed `APP_ORIGIN` (`https://*.trycloudflare.com` + `http://127.0.0.1:3000`), proxy headers và timeout `90_000` ms cho `/api/v1/ai/*`. |
| `.\services\api\.venv\Scripts\python.exe scripts/verify-gemini-sdk-offline.py` | **PASS** | `exit 0` — chặn socket thật 100%, xác minh `MockTransport` thành công và ánh xạ lỗi `AI_PROVIDER_TIMEOUT` (`504`) không retry. |
| `.\services\api\.venv\Scripts\python.exe -m pytest services/api/tests/test_ai_9router_deploy_fix.py -v` | **PASS** | `12/12` tests pass (`0.87s`) — chuẩn hóa URL `9router`, cầu nối `host.docker.internal` (`trust_env=False`), khóa gateway thiếu `GEMINI_BASE_URL`, mã lỗi `401/403/404/429/500/timeout/invalid JSON`, che `"Bánh quy bơ 120g"` / `"Sữa tắm chai 250ml"` đồng thời chặn số bịa đặt, đối chiếu chuỗi/báo cáo/dự báo từ `tools.py`, trộn env trong bộ nhớ và kiểm tra AST PowerShell. |
| `.\services\api\.venv\Scripts\python.exe scripts/run-with-env.py --env-file .env.auth.local -- -m pytest services/api/tests -k "ai"` | **PASS** | `127/127` tests pass (`0` fail, `0` error) — bao gồm trọn vẹn cả unit tests lẫn PostgreSQL integration tests cho `assistant_35`, `llmops_60`, `knowledge_51`, `agent_61`, `ai_insights`, `launcher_env`. *(Lưu ý: chạy `pytest -k "ai"` trần không truyền `--env-file .env.auth.local` đạt `95` unit tests pass, còn `32` bài `@postgres_integration` yêu cầu `TEST_DATABASE_URL` từ `.env.auth.local` theo cơ chế bảo vệ CSDL chuẩn của dự án).* |
| `.\services\api\.venv\Scripts\python.exe scripts/ops_security_scan.py` | **PASS** | `status = PASSED`, `files_scanned = 1138`, `secret_findings_count = 0`, `ast_findings_count = 0`, `staging_isolation_ok = true`. |

---

## 4. Trạng Thái Bàn Giao Sang M4 / M5 Cho Coordinator

- **Vấn đề tồn đọng / Blocker:** Không có (`0` blocker).
- **Đề xuất cho Coordinator ở M5:**
  - Khi thực hiện bước restart/deploy có kiểm soát ở M5, có thể dùng trực tiếp `.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -TunnelProtocol http2` (tự động giữ nguyên `9router` tại `:20128`, nạp kết hợp `.env` + `.env.auth.local` sạch trong bộ nhớ cho FastAPI `:8000` và cấu hình đồng thời HTTPS công khai + HTTP cục bộ cho Next.js `:3000`).
