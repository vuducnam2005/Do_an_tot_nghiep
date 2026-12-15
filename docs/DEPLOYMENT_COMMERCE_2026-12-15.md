# Triển Khai Toàn Bộ Nền Tảng Bán Hàng, CSKH, Chuyển Khoản QR MB & Hồ Sơ Tài Khoản (`2026-12-15`)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (chưa đối soát giao dịch sao kê ngân hàng MB thật trên production; chưa có sản phẩm mở bán trực tuyến trên DB production cho tới khi nhân viên xuất bản trong `/website-admin`).

- **Đích bàn giao Retail công khai chính thức (named tunnel `retail`):** `https://retail.ducnamdev.site` (quản trị website tại `/website-admin`, hồ sơ cá nhân tại `/account`).
- **Storefront khách mua hàng (link công khai tạm qua Cloudflare Quick Tunnel):** `https://lite-controls-hip-decisions.trycloudflare.com` (cổng nội bộ `http://127.0.0.1:13200`; lưu ý Quick Tunnel sẽ đổi URL nếu container `retail_ai_storefront_cloudflared` khởi động lại cho tới khi gắn tên miền riêng và named tunnel).
- **Release đang phục vụ:** `20261215-84308c1b` (bản trước giữ nguyên để rollback: `20261215-1a21bacb`, `20261215-fa88f6a4` web / `20261215-525af821` api).
- **Source archive sạch:** `D:\RetailReleases\20261215-84308c1b\retail-decision-ai-source.zip` (`1,468` tệp, `73,549,422` bytes, SHA-256 `84308c1b5fecec6b62dad3e27c8a7f31cf7e8d54ec3d60bc13538612f04cdd10`, quét bảo mật `0` secret / `0` AST issue).
- **Ảnh QR MB tích hợp trong release & Docker image:** `services/api/app/modules/commerce/assets/mb-bank-transfer-qr.png` (`872×1136` RGB PNG, `860,856` bytes, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, BIN `970422`, STK `023620059999`, `VU DUC NAM`, QR tĩnh không chứa Tag `54`/`62`).
- **Sao lưu DB trước migration `0053`:** `D:\RetailBackups\retail_decision_ai_pre_0053_20261215_191849.dump` (`6,333,159` bytes, `pg_restore --list` exit `0`). Bản sao lưu trước `0052` vẫn giữ tại `D:\RetailBackups\retail_decision_ai_pre_0052_20261215_170029.dump`.
- **Migration DB:** `20261219_0052 -> 20261220_0053` (bổ sung bảng `identity_user_avatars` cho hồ sơ cá nhân & ảnh đại diện kiểm chứng phía máy chủ).
- **Giới hạn hiệu năng API đã áp dụng runtime:** `compose.performance.override.yml` ở cuối chuỗi compose (`HostConfig.NanoCpus = 1250000000` tương đương `1.25` CPU, `HostConfig.Init = true`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `OMP_WAIT_POLICY=PASSIVE`).
- **Sao lưu `.env.deploy.local` trước khi gắn origin Storefront Quick Tunnel:** `C:\ProgramData\RetailDecisionAI\cloudflared\env-before-storefront-tunnel-20261215-192745.backup`.
- **Con trỏ triển khai:** `C:\Deploy\retail-decision-ai\current-release.json` (bản trước lưu tại `C:\Deploy\retail-decision-ai\current-release.20261215-1a21bacb.json`).
- **Chuỗi Compose files:**
  1. `D:\RetailReleases\20261215-84308c1b\retail-decision-ai-source\infra\compose.deploy.yml`
  2. `D:\RetailReleases\20261215-84308c1b\retail-decision-ai-source\infra\compose.release.override.yml`
  3. `C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml`
- **Dung lượng đĩa sau build & rollover:** `C:` trống `34.7 GB`, `D:` trống `33.36 GB`.

## Danh Sách Container Trên `server-pc`

| Container | ID | Image | Trạng thái | Ghi chú |
| --- | --- | --- | --- | --- |
| `retail_ai_web` | `f90d3c602839` | `retail-web:20261215-84308c1b` | `running` (`healthy`) | Cổng `127.0.0.1:13100->3000` |
| `retail_ai_storefront` | `89b8f3b21036` | `retail-storefront:20261215-84308c1b` | `running` (`healthy`) | Cổng `127.0.0.1:13200->3000` |
| `retail_ai_api` | `4700c0635bdb` | `retail-api:20261215-84308c1b` | `running` (`healthy`) | Cổng `127.0.0.1:18100->8000`, `alembic=20261220_0053`, `1.25 CPU`, `init=true` |
| `retail_ai_storefront_cloudflared` | `2a1ccb0d0ada` | `cloudflare/cloudflared:latest` | `running` | Quick Tunnel tạm -> `http://storefront:3000` |
| `retail_ai_postgres` | `ca6302192399` | `postgres:17-alpine` | `running` (`healthy`) | **Không đụng** (từ `2026-12-11T07:31:11Z`), `sales_orders=41,136` |
| `retail_ai_named_cloudflared` | `52f9638aab0d` | `cloudflare/cloudflared:latest` | `running` | **Không đụng** (từ `2026-12-14T13:07:26Z`) |
| `retail_ai_cloudflared` | — | `cloudflare/cloudflared:latest` | `running` | **Không đụng** (4 ngày trước) |
| `tp-9router` | `1f5daac0b2c0` | `decolua/9router:latest` | `running` (`healthy`) | **Không đụng** (từ `2026-12-11T07:31:12Z`) |
| `tp-prod-odoo` / `tp-dev-odoo` / `tp-postgres` / `tp-dev-postgres` | — | — | `running` (`healthy`) | **Không đụng** |

## Kết Quả Kiểm Chứng Sau Triển Khai

### Công khai Retail HTTPS (`https://retail.ducnamdev.site`)
- `GET /login` → **`200`** (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy` bật).
- `GET /dashboard`, `GET /website-admin`, `GET /account` → **`200`** (Next.js 16 Partial Prerender stream `NEXT_REDIRECT` về `/login`).
- `GET /api/v1/identity/me/avatar` → **`401`** (`AUTH_REQUIRED`).
- `GET /health` → **`200`** (`environment: production`, `data_mode: DEMO_SYNTHETIC_DATA`).
- `GET /api/v1/storefront/payments/bank-transfer-qr` → **`200`**, `image/png`, `860,856` bytes, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`.

### Công khai Storefront Quick Tunnel (`https://lite-controls-hip-decisions.trycloudflare.com`)
- `GET /` → **`200`** (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy` bật, tiêu đề `Cửa Hàng Trực Tuyến`, không còn mô tả tĩnh chỉ nhắc VNPAY ở hero/thẻ tính năng/footer).
- `GET /api/storefront/catalog?page=1&page_size=4` → **`200`** (`total: 0` vì chưa có sản phẩm xuất bản trên production).
- `GET /api/storefront/payment-methods` → **`200`** (`default_method: "BANK_TRANSFER_MANUAL"`, MB `970422`, STK `023620059999`, `VU DUC NAM`, `qr_is_static: true`, `has_fixed_amount: false`, `has_fixed_memo: false`).
- `GET /api/storefront/payments/bank-transfer-qr` → **`200`**, `image/png`, `860,856` bytes, SHA-256 khớp 100%.
- `POST /api/storefront/funnel-events` với `Origin: https://evil.trycloudflare.com` → **`403`** (`REQUEST_ORIGIN_REJECTED`).
- `POST /api/storefront/auth/logout` với `Origin: https://lite-controls-hip-decisions.trycloudflare.com` → **`200`** (`{"logged_out":true}`).

### Nội bộ `server-pc` & Laptop
- `http://127.0.0.1:18100/health`, `http://127.0.0.1:13100/health`, `http://127.0.0.1:13200/health` → **`200`**.
- `tp-9router` (`http://127.0.0.1:20128/` trên `server-pc`) → **`200`**; `9router` cục bộ trên laptop (`http://127.0.0.1:20128/`) → **`307`** (không bị dừng).
- `sales_orders` giữ nguyên **`41,136`**; bảng `identity_user_avatars` tồn tại; `alembic_version = 20261220_0053`.

## Lưu Ý Kỹ Thuật Khi Build Trên SSH Windows

- Phiên SSH không truy cập được Windows Credential Manager của `docker-credential-desktop`. Đã build tuần tự `api`, `web`, `storefront` bằng classic `docker build` với biến môi trường theo tiến trình (`DOCKER_BUILDKIT=0`, `COMPOSE_DOCKER_CLI_BUILD=0`, thư mục `DOCKER_CONFIG` tạm chỉ copy `contexts` và giữ `currentContext: desktop-linux`, **không** sửa `~/.docker/config.json` toàn cục, xóa ngay trong `finally`). Thời gian build có cache layer là **`6m30s`**.

## Hoàn Tác Nhanh

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261215-1a21bacb\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261215-1a21bacb\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build api web storefront
```

Nếu cần khôi phục schema về trước `20261220_0053`, sử dụng `D:\RetailBackups\retail_decision_ai_pre_0053_20261215_191849.dump`.
