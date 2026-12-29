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

---

## Cập Nhật Release `20261215-catalog-light` (`2026-12-15` — Thiết Kế Lại Sáng Toàn Bộ Storefront & Website Admin, Catalog 80 SKU, Tìm Kiếm Tức Thì)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (đã xác minh live Storefront công khai, API `/health`, `/login`, ảnh WebP sau restart container, và toàn bộ luồng E2E sau đăng nhập trên môi trường cục bộ; **chưa** đăng nhập `/website-admin` trực tiếp trên production trong lượt QA này và chưa đặt đơn thử trên production).

- **URL Retail & Quản trị website chính thức:** `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/website-admin`, `/account`)
- **URL Storefront chính thức (named tunnel `retail`, gắn ngày `2026-12-15`):** `https://shop.ducnamdev.site` (route `shop.ducnamdev.site -> http://storefront:3000`; Quick Tunnel dự phòng `https://lite-controls-hip-decisions.trycloudflare.com` vẫn giữ nguyên làm đường dự phòng/hoàn tác; backup `.env.deploy.local` tại `C:\ProgramData\RetailDecisionAI\cloudflared\env-before-shop-domain-20261215_215614.backup`)
- **Source archive sạch:** `D:\RetailReleases\20261215-catalog-light\retail-decision-ai-source.zip` (`1,482` tệp, `73,731,957` bytes, SHA-256 `0e013dbd1aedffeb1e797e459e52277a7a020aba92739458d9c6a1de2545c84d`)
- **Catalog assets archive:** `D:\RetailReleases\20261215-catalog-light\commerce-catalog-assets.zip` (`81` tệp: `manifest.json` + `80` WebP `800×800`, `1,522,921` bytes, SHA-256 `03f357eb0e4ec703af1b204f79190891307e1f88e1600516acc314330dd380f0`)
- **Sao lưu DB trước migration `0054`:** `D:\RetailBackups\retail_decision_ai_pre_0054_20261215_205938.dump` (`6,515,834` bytes, `3,080` dòng TOC `pg_restore --list`)
- **Sao lưu con trỏ phát hành cũ:** `C:\Deploy\retail-decision-ai\current-release.json.bak-20261215_205938` (`previous_release: 20261215-84308c1b`)
- **Migration DB:** `20261220_0053 -> 20261221_0054 (head)`; `/health/ready`: `READY`, `schema_alignment=HEALTHY` (`EXPECTED_ALEMBIC_HEAD = "20261221_0054"`)
- **Xuất bản catalog (`scripts/publish_storefront_catalog.py`):**
  - Cutover tồn kho đầu kỳ: `APPLIED` từ `360` dòng `inventory_location_stocks` (`Cửa hàng An Bình`, `Cửa hàng Bình Minh`; `Kho trung tâm` tắt online)
  - `80` SKU / `10` danh mục / `12` nổi bật / `160` niêm yết chi nhánh / `80` ảnh WebP SHA-256 duy nhất
  - Chạy lại lần 2 xác nhận idempotent: `products_backfilled=0`, `profiles_created=0`, `media_inserted=0`, `media_skipped_existing=80`, `homepage_published=false`
  - Kiểm chứng persistence sau `docker restart retail_ai_api`: ảnh thumbnail trả `200 image/webp` (`14,354` bytes)
- **QR thanh toán MB:** giữ nguyên `SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd` trong container `retail_ai_api`.
- **Giới hạn tài nguyên & dịch vụ khác:** `retail_ai_api` giữ `NanoCpus=1250000000`, `Init=True` (`compose.performance.override.yml` cuối chuỗi); `retail_ai_postgres`, `retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`, `tp-9router`, các container TPONE và `9router` laptop `:20128` giữ nguyên hoạt động.
- **Báo cáo ERD & 80 SKU:** xem [CATALOG_ERD_AND_REDESIGN_2026-12-15.md](commerce/CATALOG_ERD_AND_REDESIGN_2026-12-15.md).

### Hoàn Tác Release `20261215-catalog-light` Về `20261215-84308c1b`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261215-84308c1b\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261215-84308c1b\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build api web storefront
```

Nếu cần khôi phục cả lược đồ/dữ liệu DB trước `20261221_0054` và trước cutover tồn kho đầu kỳ, khôi phục từ `D:\RetailBackups\retail_decision_ai_pre_0054_20261215_205938.dump`.

---

## Cập Nhật Release `20261216-notif-badges` (`2026-12-16` — Huy Hiệu Đếm Thông Báo Đỏ & Hiệu Ứng Nháy Cảnh Báo Toàn Hệ Thống)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (đã xác minh live `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`, API `/health/ready`, trạng thái từ chối `401` cho endpoint tóm tắt chưa đăng nhập, toàn vẹn `80` SKU + QR MB; chưa đăng nhập tài khoản production trực tiếp trên tên miền công khai, toàn bộ kịch bản sau đăng nhập đã kiểm chứng E2E trên môi trường cục bộ với dữ liệu QA cô lập đã dọn sạch).

- **URL bàn giao chính thức:**
  - Retail & Quản trị website: `https://retail.ducnamdev.site`
  - Storefront khách hàng: `https://shop.ducnamdev.site`
- **Source archive sạch:** `D:\RetailReleases\20261216-notif-badges\retail-decision-ai-source.zip` (`1,513` tệp, `74,050,807` bytes, SHA-256 `d66df48e051232de695c6d69965999b3416e121d3589bd1a56efb55ff4f7774a`, quét bảo mật `0` secret).
- **Sao lưu trước triển khai:**
  - DB PostgreSQL: `D:\RetailBackups\retail_decision_ai_pre_notif_badges_20261216_095445.dump` (`6,557,083` bytes, `3,085` dòng TOC `pg_restore --list` đạt).
  - Con trỏ phát hành cũ: `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216_095445` (`previous_release: 20261215-catalog-light`).
- **Migration DB:** Không thêm migration mới; giữ nguyên `alembic_version = 20261221_0054 (head)`, `readiness_status = READY`, `schema_alignment = HEALTHY`.
- **Container & giới hạn tài nguyên:** Build tuần tự `api` (`34ce4d26cab7`) → `web` (`b15e3478126d`) → `storefront` (`080ce2f9a856`); recreate chỉ `api`, `web`, `storefront` kèm `C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml` cuối chuỗi (`retail_ai_api` `NanoCpus=1250000000`, `Init=True`); `retail_ai_postgres`, `retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`, `retail_ai_cloudflared`, `tp-9router` (`200`), các container TPONE và `9router` laptop (`:20128`, `307`) giữ nguyên không bị ảnh hưởng.
- **QR thanh toán MB:** giữ nguyên `860,856` bytes, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`.

### Hoàn Tác Release `20261216-notif-badges` Về `20261215-catalog-light`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261215-catalog-light\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261215-catalog-light\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build api web storefront
```

---

## Cập Nhật Release `20261216-storefront-redesign-v2` (`2026-12-16` — Thiết Kế Lại Giao Diện Trắng–Xanh Lá Theo Tham Chiếu Ảnh 2 Trên Desktop & Mobile, CMS v2, Wishlist)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (đã xác minh live `https://shop.ducnamdev.site`, `https://retail.ducnamdev.site`, API `homepage-feed`, ảnh banner WebP, MB QR SHA-256, CSRF `403`, chuyển hướng bảo vệ `/dashboard` & `/website-admin`, và ảnh chụp trình duyệt live `1440×900` / `390×844`; **chưa** đăng nhập trực tiếp `/website-admin` trên production và chưa tạo đơn thật trên production; giữ nguyên không `git push`).

- **URL Storefront:** `https://shop.ducnamdev.site` (tunnel route hiện có, không tạo hostname mới)
- **URL Retail & Website Admin:** `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/website-admin`)
- **Source archive sạch:** `D:\RetailReleases\20261216-storefront-redesign-v2\retail-decision-ai-source.zip` (`1,513` tệp, `74,050,320` bytes, SHA-256 `4f773c28474ff9c518e213f3cd65cb7c8cae50f0ee98eba6447423d38fb3db72`, chứa đủ 7 ảnh banner WebP trong `apps/storefront/public/images/banners/` và `apps/web/public/images/banners/`, `0` bí mật `.env`)
- **Images mới đã build tuần tự trên `server-pc` (`DOCKER_BUILDKIT=0` + temporary `DOCKER_CONFIG`):**
  - `retail-api:20261216-storefront-redesign-v2` (`1d83f5979127`, `NanoCpus=1250000000`, `Init=true`)
  - `retail-web:20261216-storefront-redesign-v2` (`9edf3f0377b5`)
  - `retail-storefront:20261216-storefront-redesign-v2` (`080ce2f9a856`)
- **Xuất bản CMS v2 & dữ liệu (`publish_storefront_catalog.py --apply --publish-homepage-v2`):** `80` SKU, `media_skipped_existing=80`, `160` niêm yết chi nhánh, `homepage_v2_published=true` (`2` slide Hero tách ảnh Desktop/Mobile + `3` banner nhóm hàng phụ + `4` kệ danh mục mặc định).
- **Kiểm chứng live HTTPS & trình duyệt sau triển khai:**
  - `https://shop.ducnamdev.site/` (`200`), `/wishlist` (`200`), `/products` (`200`), `/images/banners/hero-desktop-1.webp` (`200`, `40,380` B), `/images/banners/hero-mobile-1.webp` (`200`, `23,052` B), `/api/storefront/homepage-feed` (`200`, `10` danh mục, `5` nổi bật, `4` kệ danh mục, `2` slide, `3` promo_banners).
  - CSRF `POST /api/storefront/funnel-events` với `Origin: https://evil.example` → `403` (`REQUEST_ORIGIN_REJECTED`).
  - `/api/storefront/payments/bank-transfer-qr` → `200`, `860,856` B, SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd` (nguyên vẹn).
  - `https://retail.ducnamdev.site/login` (`200`), `/website-admin` và `/dashboard` khi chưa đăng nhập chuyển hướng bảo vệ tới `/login`.
  - `playwright-cli` trực tiếp trên `https://shop.ducnamdev.site/`: `30/30` ảnh tải thành công (`broken=[]`), `0` pageErrors, `0 px` tràn ngang ở `1440×900` và `390×844`.
  - `tp-9router` (`Up 4 days (healthy)`, `http://127.0.0.1:20128/` → `307`), `9router` laptop `:20128` (`307`), `retail_ai_postgres`, TPONE và 2 Cloudflare tunnel giữ nguyên trạng thái.
- **Sao lưu hoàn tác:** `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216` (`previous_release: 20261215-catalog-light`).

### Hoàn Tác Release `20261216-storefront-redesign-v2` Về `20261215-catalog-light`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261215-catalog-light\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261215-catalog-light\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build api web storefront
```

---

## Cập Nhật Release `20261216-hanoi-vietmap-300sku` (`2026-12-16` — Quy Hoạch 5 Cơ Sở Hà Nội, Tích Hợp VietMap v4, Phí Giao Hàng & Mở Rộng 300 SKU Đồng Nhất Tồn Kho)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (đã xác minh live `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`, `alembic = 20261222_0055 (head)`, `/health/ready = READY`, `5` cơ sở `HN01..HN05`, `280` sản phẩm online / `300` SKU hoạt động / `12` danh mục, `30/30` ảnh trang chủ & ảnh WebP sản phẩm mới trả `200 image/webp`, QR MB SHA-256 nguyên vẹn, CSRF `403`, và `reconcile_inventory.py` đạt `ok: true` / `0` sai lệch; **chờ người dùng nạp khóa VietMap thật** vào `C:\Deploy\retail-decision-ai\.env.deploy.local` nên 5 cơ sở giữ trạng thái `PENDING_VIETMAP_VERIFICATION` với tọa độ `NULL`; chưa đăng nhập trực tiếp `/website-admin` trên production và chưa `git push`).

- **URL bàn giao chính thức:**
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/website-admin`)
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/stores`, `/products`, `/checkout`)
- **Source archive sạch:** `D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-decision-ai-source.zip` (`1,525` tệp, `74,158,784` bytes, SHA-256 `712666f163c03f5c0d27933d28bbeaf5cc4541dda6df6c6d6c697f9327e55f84`, quét bảo mật `0` secret).
- **300-SKU assets archive:** `D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-catalog-assets-300.zip` (`302` mục: `manifest.json` + `300` WebP + `catalog_300_plan.json`, `5,592,400` bytes, SHA-256 `8eae1b6f12de5d332ab40d93e56885b6c9fc21cb83b82c714c23b4a2e66fd5bb`).
- **Sao lưu trước triển khai:**
  - DB PostgreSQL: `D:\RetailBackups\retail_decision_ai_pre_0055_20261216_112352.dump` (`6,558,998` bytes, `3,085` dòng TOC `pg_restore --list` đạt).
  - Con trỏ phát hành cũ: `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216_112352` (`previous_release: 20261216-notif-badges`).
- **Container & giới hạn tài nguyên:**
  - Build tuần tự `api` (`1d1916da3dff`) → `web` → `storefront` (`fb2d0e051f03`); container đang chạy (`healthy`): `retail_ai_api` (`eebe0c8cefc6`, `NanoCpus=1250000000`, `Init=True`), `retail_ai_web` (`d61bbb547f6d`), `retail_ai_storefront` (`b9ab598935d9`).
  - `retail_ai_postgres`, `retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`, `retail_ai_cloudflared`, `tp-9router` (`200`), TPONE (`tp-prod-odoo`, `tp-dev-odoo`, `tp-postgres`, `tp-dev-postgres`), `memreduct` (`PID 3420`) và `9router` laptop (`:20128`, `307`) nguyên vẹn. Dung lượng đĩa còn trống: `C: 34.2 GB`, `D: 32.7 GB`.
- **Dữ liệu & đối soát production:**
  - Migration `20261221_0054 -> 20261222_0055 (head)`, `/health/ready`: `READY`, `schema_alignment: HEALTHY`.
  - `setup_hanoi_stores.py --apply` (RUN 1 + RUN 2 idempotent): lưu trữ `Cửa hàng An Bình` (`873` → `0`, `ARCHIVED`) & `Cửa hàng Bình Minh` (`855` → `0`, `ARCHIVED`), mở `5` cơ sở `HN01..HN05`, bảo toàn tồn kho chính xác `4,039 → 4,039` qua `7` phiếu `StockTransfer`.
  - `expand_catalog_300.py --apply --seed-project-opening-stock` (RUN 1 + RUN 2 idempotent): `306` tổng SKU / `300` hoạt động / `280` xuất bản online / `20` nội bộ Retail / `300` ảnh WebP xác minh / `12` danh mục / `12` phiếu `StockAdjustmentDoc` định mức cấu hình dự án.
  - `reconcile_inventory.py`: **`ok = true`**, `0` vi phạm trên cả 7 bất biến, tổng tồn sở hữu toàn chuỗi **`17,572`** đơn vị.
- **Chi tiết nghiệp vụ & kích hoạt khóa VietMap:** xem [HANOI_STORES_VIETMAP_AND_INVENTORY_2026-12-16.md](HANOI_STORES_VIETMAP_AND_INVENTORY_2026-12-16.md).

### Hoàn Tác Release `20261216-hanoi-vietmap-300sku` Về `20261216-notif-badges`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261216-notif-badges\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261216-notif-badges\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build api web storefront
```

Nếu cần hoàn tác cả lược đồ `20261222_0055`, 5 cơ sở Hà Nội và danh mục 300 SKU về trạng thái trước triển khai, khôi phục từ `D:\RetailBackups\retail_decision_ai_pre_0055_20261216_112352.dump` và phục hồi `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216_112352`.

---

## Cập Nhật Release `20261216-sf-home-snow-fix2` (`2026-12-16` — Sửa Lỗi CSP/SSE/Thông Báo/VietMap UX, Khôi Phục Nút Trang Chủ, Tính Giờ Nhận Hàng, Nâng Cấp Thẻ Sản Phẩm & Banner Giáng Sinh Tuyết Rơi)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai riêng container `storefront`, giữ nguyên `retail-api:20261216-hanoi-fix-shop-url` và `retail-web:20261216-hanoi-vietmap-300sku`; đã xác minh live `35/35 PASS` bằng `playwright-cli` trên `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site` với `0` lỗi Console / `0` Page Error / `0` HTTP `>=400` trên Storefront, dọn sạch `5/5` tài khoản QA tạm, bảo toàn `sales_orders = 41,136`, `commerce_orders = 0`; **chờ người dùng nạp khóa VietMap** `DEPLOY_VIETMAP_SERVICES_API_KEY` & `DEPLOY_VIETMAP_TILEMAP_API_KEY` trên `server-pc`, chưa đăng nhập nhân viên trực tiếp trên production và chưa `git push`).

- **URL bàn giao chính thức:**
  - Storefront khách hàng: `https://shop.ducnamdev.site`
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/website-admin`)
- **Chuỗi release Storefront:**
  - `20261216-sf-home-snow-fix` (`retail-storefront:20261216-sf-home-snow-fix`, `15398fe91863`, SHA-256 `d9d88fb4a29dd28efac6644dc64d6c899bbf397a9239677bf5a62c650cdf6d1e`, backup con trỏ `current-release.json.bak-20261216_142358`, `previous_release: 20261216-hanoi-fix-shop-url`).
  - `20261216-sf-home-snow-fix2` (**hiện hành**, `retail-storefront:20261216-sf-home-snow-fix2`, `ca57cc734d6f`, source archive `D:\RetailReleases\20261216-sf-home-snow-fix2\retail-decision-ai-source.zip` `1,538` tệp / `74,322,750` B / SHA-256 `c5090f2d98f73fc8a65a1c4f291913f9b79d9efcb94447adfeae2a2a43755168`, backup con trỏ `current-release.json.bak-20261216_151915`, `previous_release: 20261216-sf-home-snow-fix`, build tận dụng cache `npm ci` trong `06:56`).
- **Thay đổi kỹ thuật & giao diện đã kiểm chứng live:**
  1. **Chặn chèn tự động Cloudflare Web Analytics beacon trên Storefront mà không hạ CSP:** thêm Next.js 16 Proxy (`apps/storefront/src/proxy.ts`) gắn `Cache-Control: private, no-cache, no-transform` cho phản hồi HTML -> `0` lỗi CSP `static.cloudflareinsights.com` trên `https://shop.ducnamdev.site` (ghi nhận: `retail.ducnamdev.site` chưa rebuild `apps/web` nên vẫn thấy cảnh báo beacon Cloudflare riêng trên miền Retail).
  2. **Gia cố SSE CSKH & Thông báo:** đọc phiên ban đầu qua `/api/storefront/session` (`200`), truyền trực tiếp `ReadableStream` SSE kèm `X-Request-ID`/`Retry-After`/`504 UPSTREAM_TIMEOUT`, exponential backoff có jitter giới hạn 8 lần, dừng kết nối khi phiên hết hạn (`401`/`session_revoked`), và xác minh live `notifications/summary` `200`, `cskh/stream` `200 text/event-stream` (`event: ready`).
  3. **Phân loại lỗi VietMap & chuẩn hóa form địa chỉ checkout:** phân biệt rõ mã `VIETMAP_NOT_CONFIGURED`/`AUTH_FAILED`/`QUOTA_EXCEEDED`/`TIMEOUT`/`ADDRESS_NOT_FOUND`/`BACKEND_UNREACHABLE`; kiểm tra `maps/config` trước khi gõ hoặc định vị để không bắn request `503` vô ích; sửa nút đóng/mở form thành `✕ Đóng form địa chỉ` / `+ Thêm địa chỉ mới`; không gán phí giao `0 ₫` giả và không mở khóa đặt đơn giao hàng khi chưa xác minh tọa độ.
  4. **Khôi phục nút "Trang chủ" & Breadcrumb:** nút `Trang chủ` có icon ngôi nhà trên desktop (chỉ active ở `/`), nút icon `40×40` trên header mobile cho các trang ẩn thanh đáy (`/cart`, `/checkout`, `/products/[slug]`, `0 px` tràn ngang ở `390px`), mục `Trang chủ` trong thanh đáy + menu drawer, logo bấm về `/`, và breadcrumb bắt đầu từ `Trang chủ` trên toàn bộ trang con; điều hướng SPA bằng `next/link` giữ nguyên giỏ hàng và chi nhánh.
  5. **Tính toán thời gian chuẩn bị / giờ nhận dự kiến theo từng cơ sở (`apps/storefront/src/lib/pickup-time.ts`):** tính theo giờ mở cửa, giờ đóng cửa, giờ chốt đơn, `prep_time_minutes` (làm tròn lên bội số 5 phút, múi giờ `Asia/Ho_Chi_Minh`) và trạng thái nhận đơn trên thanh trên cùng, dải dịch vụ trang chủ, `/stores` và `/products/[slug]`.
  6. **Nâng cấp thẻ sản phẩm & Banner Giáng sinh có tuyết rơi:** thẻ sản phẩm nền studio chuyển sắc hòa nền mượt `mix-blend-multiply`, nhãn quy cách, chấm trạng thái tồn từng cơ sở, CTA chạm `>= 44px`; banner Giáng sinh tạo bằng AI không chữ (`xmas-desktop-1344.webp`, `xmas-desktop-960.webp`, `xmas-mobile-760.webp`) kèm hiệu ứng tuyết rơi CSS nhẹ, dải chữ chạy, tôn trọng `prefers-reduced-motion` và luôn cố định ở đầu trang chủ (`y = 166px` desktop / `171px` mobile) sau khi tải `homepage-feed`.
  7. **Xử lý đủ 3 trạng thái Loading/Empty/Error cho `/stores`:** tránh chớp thông báo trống trước khi danh sách 5 cơ sở Hà Nội kịp tải.
- **Tài nguyên & dịch vụ giữ nguyên vẹn:** `retail_ai_api` (`NanoCpus=1250000000`, `Init=true`), `retail_ai_web`, `retail_ai_postgres` (`sales_orders=41,136`, `commerce_orders=0`), QR MB (`SHA-256: aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`), CSRF `403`, `tp-9router` (`200`), `9router` laptop (`:20128` -> `307`), `memreduct` (`PID 3420`), TPONE (`tp-prod-odoo`, `tp-dev-odoo`, `tp-postgres`, `tp-dev-postgres`), và 2 Cloudflare tunnel.

### Hoàn Tác Riêng Storefront Từ `20261216-sf-home-snow-fix2` Về `20261216-hanoi-vietmap-300sku`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261216-hanoi-vietmap-300sku\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate storefront
```

(Nếu cần khôi phục luôn con trỏ `current-release.json`, sao chép lại từ `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216_142358`. Không có thay đổi lược đồ CSDL hay dữ liệu tồn kho trong release này.)

---

## Cập Nhật Release `20261216-open-maps-final` (`2026-12-16` — Chuyển Sang OpenFreeMap + OpenStreetMap + OSRM Miễn Phí 100%, Xóa Sạch VietMap, Xác Minh 5 Cơ Sở Hà Nội & Hợp Nhất `noel-tree-hero`)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai trên `server-pc` cho đủ 3 dịch vụ `retail-api:20261216-open-maps-osm`, `retail-web:20261216-open-maps-final`, `retail-storefront:20261216-open-maps-final`; giữ nguyên phần việc `noel-tree-hero` & `cms-panel.tsx` đang chạy song song; `alembic = 20261223_0056`; **`40/40 PASS`** kiểm thử trình duyệt trực tiếp trên `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site` với **`0` lỗi Console / `0` lỗi CSP / `0` Page Error / `0` HTTP `>= 400`** trên cả hai tên miền; đã dọn sạch tài khoản QA tạm, `sales_orders = 41,136`, `commerce_orders = 0`; chưa đăng nhập nhân viên trực tiếp trên production và chưa `git push`).

- **URL bàn giao chính thức:**
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/stores`, `/checkout`, `/products`)
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/website-admin`)
- **Archive & sao lưu:**
  - Source archive sạch: `D:\RetailReleases\20261216-open-maps-final\retail-decision-ai-source.zip` (`1,550` tệp, `76,882,864` B, SHA-256 `3481dba1515ac0f0990d82c7fb8979bdfe4189a8539c376891841fc1ff080425`).
  - Pre-0056 PostgreSQL backup: `D:\RetailBackups\retail_decision_ai_pre_0056_20261216_163302.dump` (`6,761,577` B, `3,118` dòng TOC `pg_restore --list` đạt).
  - Con trỏ trước đó được sao lưu tại `C:\Deploy\retail-decision-ai\current-release.json.bak-20261216_*`.
- **Thay đổi kỹ thuật & kiểm chứng live:**
  1. **Thay hoàn toàn VietMap bằng OpenFreeMap + OpenStreetMap (Photon + Nominatim) + OSRM (0đ, không API key):** xóa sạch `vietmap_service.py`, `vietmap-canvas.tsx`, `vietmap-address-picker.tsx`, `vietmap-errors.ts`, `vietmap-preview.tsx` và các biến môi trường `VIETMAP_*`; bổ sung `map_service.py`, `store-map-canvas.tsx`, `address-picker.tsx`, `map-errors.ts`, `store-map-preview.tsx`, chọn/kéo ghim trực tiếp trên bản đồ ở `/stores`, `/checkout`, `/account`, `/website-admin`; đổi route admin `/stores/{location_id}/verify-geo`.
  2. **Khắc phục MapLibre GL Web Worker cho Next.js 16 Turbopack + CSP nghiêm ngặt:** tự phục vụ `/vendor/maplibre-gl-worker.mjs` cùng miền qua `setWorkerUrl(...)` trong cả `apps/storefront` và `apps/web` (`worker-src 'self' blob:`, không mở `unsafe-eval` hay wildcard); mở rộng CSP chỉ cho duy nhất nguồn `https://tiles.openfreemap.org`.
  3. **Khắc phục triệt để cảnh báo Cloudflare Beacon CSP trên cả `retail.ducnamdev.site`:** bổ sung `apps/web/src/proxy.ts` gắn `Cache-Control: private, no-cache, no-transform` cho HTML -> `0` lỗi Console trên `https://retail.ducnamdev.site/login`.
  4. **Xác minh 5 cơ sở Hà Nội sống bằng OpenStreetMap (`setup_hanoi_stores.py --apply --verify-osm`) & đối soát kho (`reconcile_inventory.py`):** cả 5 cơ sở `HN01..HN05` đạt `geo_verification_status = VERIFIED` với tọa độ OSM thật (`osm:W:973215954`, `600619943`, `601455441`, `1325575768`, `685980639`); bảo toàn chính xác `17,572` tồn sở hữu (`0` sai lệch).
  5. **Kiểm chứng trình duyệt thực tế (`40/40 PASS`):** OpenFreeMap vẽ canvas `708×458` + `15` vector tile `200` trên desktop & mobile `390×844` (`0 px` tràn ngang); gợi ý địa chỉ OSM trả `16` kết quả cho `"Hồ Hoàn Kiếm, Hà Nội"`; lộ trình OSRM `5.9 km (~8 phút)` hiển thị tách bạch với khoảng cách tính phí `3.8 km`; `/checkout` mở bản đồ chọn ghim trực tiếp, tính phí giao `HN01 Phố Xốm` (`13.3 km`) = **`45.000 ₫`** → tổng **`124.500 ₫`** (`79.500 + 45.000`), đổi sang cơ sở gần `≤ 5 km` = **`0 ₫`** → **`79.500 ₫`**; `/notifications/summary` `200`, `/cskh/stream` SSE `200`, QR MB tĩnh nguyên SHA-256 `aff33a7e...`, CSRF `403`, `/dashboard` & `/website-admin` chuyển hướng `/login`.
  6. **Tài nguyên & dịch vụ giữ nguyên vẹn:** `retail_ai_api` (`NanoCpus=1250000000`, `Init=true`), `retail_ai_postgres`, `tp-9router` (`200`), `9router` laptop `:20128` (`307`), `memreduct` (`PID 3420`), TPONE (`tp-prod-odoo`, `tp-dev-odoo`, `tp-postgres`, `tp-dev-postgres`) và 2 Cloudflare tunnel.

### Hoàn Tác Release `20261216-open-maps-final` Về `20261216-noel-tree-hero` / `20261216-sf-home-snow-fix2`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261216-noel-tree-hero\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261216-noel-tree-hero\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api web storefront
```

(Nếu cần hoàn tác cả migration `20261223_0056` và tọa độ OSM của 5 cơ sở, khôi phục từ `D:\RetailBackups\retail_decision_ai_pre_0056_20261216_163302.dump`.)

---

## Cập Nhật Release `20261217-branded-300-ai` (`2026-12-17` — Chuẩn Hóa 306/306 SKU Thương Hiệu Việt Thật, Giá Bán Lẻ 2026, Thay Toàn Bộ 300 Ảnh AI Studio Photorealistic, Đồng Bộ Doanh Thu PG/Gold/ML & Ảnh Thumbnail Trên Retail `/products`)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai `retail-api:20261217-branded-300-ai` và `retail-web:20261217-branded-300-ai`, giữ nguyên `retail-storefront:20261216-noel-tree-top-v2`; giữ nguyên `alembic = 20261223_0056`, `5` cơ sở Hà Nội `HN01..HN05`, tồn kho sở hữu chính xác `17,572`, `commerce_orders = 1`, QR MB tĩnh nguyên SHA-256; đã xác minh live trình duyệt `1440×900`, `768×1024`, `390×844` trên `https://shop.ducnamdev.site` và `https://retail.ducnamdev.site` với `186/186` lượt kiểm tra ảnh tải thành công / `0` ảnh lỗi / `0` lỗi Console / `0 px` tràn ngang; **chưa** đăng nhập tài khoản nhân viên hay khách hàng production trực tiếp trên tên miền công khai và **chưa** đặt đơn thử trên production; không `git push`).

- **URL bàn giao chính thức:**
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/products`, `/products/[slug]`, `/cart`, `/checkout`, `/stores`)
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/products`, `/website-admin`)
- **Archive & sao lưu trước thay đổi (có thể khôi phục hoàn toàn):**
  - Source archive sạch: `D:\RetailReleases\20261217-branded-300-ai\retail-decision-ai-source.zip` (`1,553` tệp, `76,902,003` B, SHA-256 `e5f3a0ef04d45f973fec7ca0c7b84adffe176b78b015c95b45718e108693b4cd`, `0` secret).
  - Gói 300 ảnh WebP AI & manifest: `D:\RetailReleases\20261217-branded-300-ai\branded_300_bundle.zip` (`12.61 MB`, SHA-256 `a1c30d71968ce21f09c1fb50c2116a199e42a10a495f47ce1d2c503f83b17854`).
  - Sao lưu vật lý toàn bộ 1.040 tệp ảnh cũ trên `server-pc` (ngoài `public`): `D:\RetailBackups\commerce_media_backup_20261216_225640\products` (`11,751,042` B) và manifest chi tiết 300 bản ghi cũ đã archive tại `D:\RetailBackups\archive_old_media_manifest_20261217.json`.
  - Sao lưu DB PostgreSQL trước cutover: `D:\RetailBackups\retail_decision_ai_pre_branded300_cutover_20261217_014754.dump` (`6,765,251` B, `3,118` dòng TOC `pg_restore --list` đạt; giữ thêm bản `D:\RetailBackups\retail_decision_ai_pre_branded300_20261216_233941.dump`).
  - Sao lưu con trỏ release: `C:\Deploy\retail-decision-ai\current-release.json.bak-20261217_014754` (`previous_release: 20261216-noel-tree-top-v2`).
- **Model Google AI Studio đã sử dụng (chính xác theo từng SKU trong manifest & `commerce_product_media.license_note`):**
  - `gemini-3-pro-image` (Nano Banana Pro): **`89`** SKU
  - `gemini-nano-banana-3` (Nano Banana 3): **`79`** SKU
  - `gemini-nano-banana-2.1` (Nano Banana 2.1): **`74`** SKU
  - `gemini-3.1-flash-image` (Nano Banana 2): **`58`** SKU
  - Tổng cộng **`300/300` SKU hoạt động đạt `VALIDATED`** (`800×800` WebP, nền `#FFFFFF`, `300/300` SHA-256 duy nhất, gắn nội bộ `AI_GENERATED_REVIEW_REQUIRED` & `DEMO_SYNTHETIC_DATA` trong metadata/audit, không hiển thị nhãn demo/giả lập trên UI).
- **Thanh lọc danh mục, giá thị trường 2026 & đồng bộ doanh thu toàn hệ thống:**
  - Chuẩn hóa **`300/300`** SKU hoạt động sang **`199`** thương hiệu bán lẻ Việt Nam rõ ràng (Kokomi, Hảo Hảo, Aquafina, Fanta, Ajinomoto, Hải Châu, Vinamilk, Nam Ngư, Ông Cua ST25, Sunlight, OMO, G7, v.v.), sửa 16 lỗi quy cách/đơn vị, cập nhật toàn bộ giá bán & giá vốn theo mặt bằng siêu thị Việt Nam 2026 (biên lãi 14%–32%, ghi đầy đủ `ProductPriceAudit`).
  - Chuẩn hóa luôn **`6/6`** SKU lịch sử ngừng bán (`INACTIVE`, không mở bán online) để 100% **`306/306`** SKU trong PostgreSQL và Top sản phẩm Gold đều có thương hiệu rõ ràng (`unbranded_products_remaining = 0`).
  - Chạy lại `replace_catalog_brands_and_media.py --apply` lần 2 xác nhận **idempotent tuyệt đối** (`names_updated=0`, `prices_updated=0`, `media_replaced=0`, `media_skipped_idempotent=300`, `sales_orders_updated=0`).
  - Đồng bộ `sales_order_items` & `sales_orders` (`41,136` đơn, tính lại `content_hash_sha256`), tái xuất bản Gold Lakehouse **`v29`** (`gold_20261216T191505464005Z_bdbcf8d6` / `snap_6bab41c385666b9efa28`): đối chiếu tuyệt đối **`PG sales_orders = PG sales_order_items = Gold daily_revenue = 5.295.453.000 ₫`** (`4.618.756.400 ₫ → 5.295.453.000 ₫`).
  - Huấn luyện lại ML Forecast từ active Gold snapshot `v29`: **`model_ridge_20261216_191527_150382_361e36`** (`Ridge Regression`, `WAPE = 12.80%` vượt tất cả baseline, `empirical_coverage = 82.65%`, dự báo 7 ngày = `50.269.548 ₫`).
  - `reconcile_inventory.py`: **`ok: true`**, `0` vi phạm trên cả 9 bất biến, tổng tồn sở hữu giữ nguyên **`17,572`** đơn vị; `commerce_orders = 1` không đổi.
- **Hiển thị ảnh sản phẩm trên Retail `/products` & bảo mật media:**
  - Bổ sung `GET /api/v1/products/media/{media_id}/{variant}` (`require_permission("products:view")`, `Cache-Control: private, max-age=300`, `X-Content-Type-Options: nosniff`), proxy BFF `apps/web/src/app/api/v1/products/media/[mediaId]/[variant]/route.ts`, và hiển thị thumbnail 44×44/56×56 + tên thương hiệu trên bảng desktop, thẻ mobile và drawer chi tiết của Retail `/products`.
  - Xác minh live bảo mật: ảnh SKU xuất bản qua `/api/storefront/media/.../thumb` → **`200 image/webp`**; ảnh SKU nội bộ Retail qua `/api/storefront/media/.../main` → **`404`** (không lộ công khai); `/api/v1/products/media/.../thumb` chưa đăng nhập → **`401`**; QR MB tĩnh → **`200`**, `860,856 B`, SHA-256 `aff33a7e...` khớp 100%.
- **Container & dịch vụ giữ nguyên vẹn:** `retail_ai_api` (`retail-api:20261217-branded-300-ai`, `1625b9b3c596`, `NanoCpus=1250000000`, `Init=true`, `healthy` sau restart), `retail_ai_web` (`retail-web:20261217-branded-300-ai`, `ff369c222542`, `healthy`), `retail_ai_storefront` (`retail-storefront:20261216-noel-tree-top-v2`, giữ nguyên), `retail_ai_postgres`, TPONE, `memreduct` (`PID 3420`), `tp-9router` (`307`), laptop `9router` `:20128` (`307`) và 3 container Cloudflare tunnel. Dung lượng đĩa còn trống: `C: 31.94 GB`, `D: 31.65 GB`.

### Hoàn Tác Release `20261217-branded-300-ai` Về `20261216-noel-tree-top-v2`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261216-noel-tree-top-v2\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261216-noel-tree-top-v2\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api web
```

Nếu cần khôi phục cả DB & 1.040 tệp ảnh cũ trước đợt thanh lọc 300 SKU: khôi phục DB từ `D:\RetailBackups\retail_decision_ai_pre_branded300_cutover_20261217_014754.dump`, sao chép lại ảnh từ `D:\RetailBackups\commerce_media_backup_20261216_225640\products` và con trỏ từ `C:\Deploy\retail-decision-ai\current-release.json.bak-20261217_014754`.

---

## Cập Nhật Release `20261217-pack-spec-media-fix` (`2026-12-17` — Khắc Phục Toàn Bộ Lỗi Ảnh Trùng/Sai Quy Cách SKU, Tạo 24 Ảnh Đa Quy Cách Thương Hiệu Thật Nano Banana 3 & Nâng Cấp Thẻ Sản Phẩm Storefront)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai `retail-storefront:20261217-pack-spec-media-fix` và recreate `retail_ai_api` dùng lại `retail-api:20261217-full-sync` để làm mới cache catalog; giữ nguyên `retail-web:20261217-full-sync`, `alembic = 20261224_0057`, `5` cơ sở Hà Nội `HN01..HN05`, tồn kho `3.671.875` đơn vị đối soát `0` sai lệch, QR MB tĩnh nguyên SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, CSRF `403`, `/dashboard`/`/products`/`/website-admin` chuyển hướng `/login`, và kiểm chứng trực tiếp bằng trình duyệt trên `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site` ở cả Desktop `1440×900` & Mobile `390×844` với `0` ảnh lỗi, `0` lỗi Console, `0` HTTP `>= 400`, `0 px` tràn ngang; không `git push`).

- **URL bàn giao chính thức:**
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/products`, `/products/[slug]`, `/sale`, `/cart`, `/checkout`)
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, `/dashboard`, `/products`, `/website-admin`)
- **Archive & sao lưu trước triển khai:**
  - Source archive sạch: `D:\RetailReleases\20261217-pack-spec-media-fix\retail-decision-ai-source.zip` (`1,598` tệp, `79,870,135` B, SHA-256 `56be9f23ed1fa5753ba2c5833bc0fcd5514a08f1169dd0893ada5a05c3c4d417`, `0` secret).
  - Gói 24 ảnh WebP `800×800` & manifest: `D:\RetailReleases\20261217-pack-spec-media-fix\pack_spec_24_bundle.zip` (`1,437,098` B, SHA-256 `c769a26cc5fea257108d8a2d6ec8cfc01ff917f2ebea834c36317e84640e599e`, manifest trong source tại `data/commerce/pack_spec_24_manifest.json`).
  - Sao lưu DB PostgreSQL trước thay đổi: `D:\RetailBackups\retail_decision_ai_pre_pack_spec_fix_20261217_225830.dump` (`9,806,590` B, `pg_restore --list` exit `0` / `3,122` dòng TOC).
  - Sao lưu vật lý media trước thay đổi: `D:\RetailBackups\commerce_media_pre_pack_spec_fix_20261217_225830.tar.gz` (`23,261,774` B).
  - Manifest archive bản ghi media cũ của 24 SKU đã thay: `D:\RetailBackups\old_pack_media_backup_prod_20261217.json` (và báo cáo kiểm định sau deploy `D:\RetailBackups\post_fix_media_audit_prod_20261217.json`).
  - Sao lưu con trỏ release & `.env.deploy.local`: `C:\Deploy\retail-decision-ai\current-release.json.bak-20261217_225830` và `C:\ProgramData\RetailDecisionAI\cloudflared\env-before-pack-spec-fix-20261217_225830.backup`.
- **Thay đổi dữ liệu ảnh & kiểm định (`scripts/fix_sku_pack_media_and_publish.py` + `scripts/audit_commerce_media.py`):**
  - Model tạo ảnh: **Google Nano Banana 3 (`gemini-nano-banana-3`)**, tạo `25` ảnh (loại `1` ảnh `DA22-P-0038-V04` do render 4 gói thay vì 5 gói và tạo lại đạt chuẩn 5 gói có nhãn `LỐC 5 GÓI · 80g x 5`), đạt **`24/24` VALIDATED** (`800×800` WebP + thumbnail `480px`, nền `#FFFFFF`, thương hiệu thật & logo rõ nét).
  - Tạm gỡ xuất bản (`is_published_online = false`, giữ nguyên bản ghi DB & sổ kho) `4,309` SKU biến thể nhân bản `-Vxx` chưa có ảnh riêng -> Storefront còn **`524/524` SKU xuất bản** (`409` SKU đơn + `115` SKU đa quy cách gồm `91` lốc/thùng/bộ gốc + `24` SKU đa quy cách mới tạo).
  - Chạy lại lần 2 xác nhận idempotent tuyệt đối (`media_replaced=0`, `media_skipped_idempotent=24`, `profiles_unpublished_variants=0`).
  - `audit_commerce_media.py --strict --phash`: **`ok: true`**, `distinct_primary_hashes = 524/524`, `missing_media_count = 0`, `broken_files_count = 0`, `duplicate_hash_groups_count = 0`, `single_image_for_multipack_count = 0`.
  - `reconcile_inventory.py`: **`ok: true`**, `0` sai lệch trên cả 9 bất biến, tổng tồn sở hữu giữ nguyên `3,671,875`.
- **Thay đổi giao diện Storefront (`apps/storefront`):**
  - Thêm `apps/storefront/src/lib/pack-spec.ts` + unit test `apps/storefront/tests/unit/pack-spec.test.mjs`, cập nhật `product-card.tsx`, `products/[slug]/page.tsx`, `instant-search-bar.tsx`: hiển thị tên đầy đủ 3 dòng (`line-clamp-3`), badge quy cách & dung tích/trọng lượng tách bạch (`Chiếc 750ml`, `Bộ 4 chiếc · 750ml`, `Combo 10 chiếc · 750ml`, `Lốc 6 chai · 500ml`, `Lốc 8 chai · 500ml`, `Thùng 24 lon · 330ml`) tương phản cao cả Light/Dark Mode, và đơn vị giá bán đầy đủ (`/ chiếc`, `/ bộ 4 chiếc`, `/ combo 10 chiếc`, `/ lốc 6 chai`, `/ lốc 8 chai`, `/ thùng 24 lon`).
- **Container & dịch vụ giữ nguyên vẹn:** `retail_ai_storefront` (`retail-storefront:20261217-pack-spec-media-fix`, `72f48439bbe6`, `healthy`), `retail_ai_api` (`retail-api:20261217-full-sync`, `bac97ea8273d`, `NanoCpus=1250000000`, `Init=true`, `healthy`), `retail_ai_web` (`healthy`), `retail_ai_postgres` (`healthy`, không khởi động lại), `tp-9router` (`healthy`, `started=2026-12-17T11:27:25.64560776Z`, HTTP `307`), laptop `9router :20128` (`307`), `memreduct` (`PID 10728`), TPONE (`tp-prod-odoo`, `tp-dev-odoo`, `tp-postgres`, `tp-dev-postgres`) và 3 container Cloudflare tunnel.

### Hoàn Tác Release `20261217-pack-spec-media-fix` Về `20261217-full-sync`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261217-full-sync\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261217-full-sync\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api storefront
```

Nếu cần khôi phục cả CSDL/media về trạng thái trước cập nhật ảnh: khôi phục DB từ `D:\RetailBackups\retail_decision_ai_pre_pack_spec_fix_20261217_225830.dump`, media từ `D:\RetailBackups\commerce_media_pre_pack_spec_fix_20261217_225830.tar.gz` (hoặc khôi phục riêng từng SKU bằng `D:\RetailBackups\old_pack_media_backup_prod_20261217.json`) và con trỏ từ `C:\Deploy\retail-decision-ai\current-release.json.bak-20261217_225830`.

---

## Cập Nhật Release `20261218-pack-spec-601-brand-logos` (`2026-12-18` — Mở Rộng +77 SKU Đa Quy Cách Phủ 19/19 Danh Mục Lên 601 SKU & Bổ Sung 24 Logo Thương Hiệu Trang Chủ)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai thành công trên `server-pc` lúc `2026-12-18 10:47+07:00`: build & triển khai `retail-storefront:20261218-pack-spec-601-brand-logos` (`3cac570e607f`), recreate `retail_ai_api` dùng lại `retail-api:20261217-full-sync` (`bac97ea8273d`, `NanoCpus=1250000000`, `Init=true`) để làm mới cache catalog; giữ nguyên `retail-web:20261217-full-sync`, `retail_ai_postgres`, `alembic = 20261224_0057`, `5` cơ sở Hà Nội `HN01..HN05`, tồn kho sở hữu `3.671.875` đơn vị đối soát `0` sai lệch, QR MB tĩnh nguyên SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, `tp-9router` nguyên `StartedAt=2026-12-18T03:39:51.842868898Z` (`healthy`), laptop `9router :20128` HTTP `200`, TPONE & 3 container Cloudflare tunnel đều nguyên vẹn; đã kiểm thử trực tiếp bằng trình duyệt thật trên `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site` ở cả Desktop `1440×900` Light/Dark & Mobile `390×844` với **`0` lỗi Console**, **`0` lỗi ảnh/API `>= 400`**, **`0 px` tràn ngang**; chưa đăng nhập nhân viên/khách hàng thật hay đặt đơn thử trên production; không `git push`).

- **URL bàn giao chính thức đã xác minh trực tiếp:**
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/products`, `/products/[slug]`, `/sale`, `/cart`, `/checkout`, `/images/brands/*.webp`)
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login`, chuyển hướng bảo vệ `/dashboard` -> `/login`)
- **Archive & sao lưu trước triển khai trên `server-pc`:**
  - Source archive sạch: `D:\RetailReleases\20261218-pack-spec-601-brand-logos\retail-decision-ai-source.zip` (`80,052,408` B, `1,623` tệp, SHA-256 `f7fbdd9aa97c479915271271a2b99e808b39b21cbb8396b88a4ee845d1ddc832`, đã xác minh đủ `24` logo `/images/brands/*.webp`, `0` secret).
  - Gói 77 ảnh đa quy cách `800×800` WebP & manifest: `D:\RetailReleases\20261218-pack-spec-601-brand-logos\pack_spec_77_bundle.zip` (`5.03 MB`, SHA-256 `68b12c93eebed69543274a887f635147a408d4cf25f6ac873227dd27a9fc3927`, manifest nguồn `data/commerce/pack_spec_84_manifest.json`).
  - Sao lưu DB PostgreSQL trước cutover: `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\retail_decision_ai.dump` (`9,810,294` B, `pg_restore --list` đạt `3,122` dòng TOC).
  - Sao lưu vật lý media trước cutover: `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\products_media_pre.tar.gz` (`25,032,820` B).
  - Manifest archive bản ghi media cũ của 77 SKU & báo cáo đối soát sau cutover: `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\old_pack_media_backup_prod_77.json`, `media_audit_post.json`, `reconcile_post.json`.
  - Sao lưu con trỏ release & `.env.deploy.local`: `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\current-release.pre.json` và `.env.deploy.local.bak`.
- **Kết quả cập nhật dữ liệu ảnh & giao diện trên production:**
  - Áp dụng 77 SKU mới (model `gemini-nano-banana-3`, `800×800` WebP + thumbnail `480px`): Lần 1 `media_replaced=77`, `profiles_published=77`, `old_media_records_archived=77`; Lần 2 xác nhận idempotent tuyệt đối (`media_replaced=0`, `media_skipped_idempotent=77`).
  - `audit_commerce_media.py --namespace student_retail_v2_1 --phash --strict`: **`ok: true`**, `total_skus = 601` (`409` đơn + `192` đa quy cách, phủ đủ `19/19` danh mục), **`distinct_primary_hashes = 601`**, `0` thiếu ảnh, `0` vỡ file, `0` trùng hash, `0` ảnh đơn dùng cho đa quy cách.
  - `reconcile_inventory.py --namespace student_retail_v2_1`: **`RECONCILE_OK`** (`0` sai lệch tồn kho).
  - `7` SKU tạm hoãn trong kế hoạch 84 SKU do chạm quota `HTTP 429 RESOURCE_EXHAUSTED` (`DA22-P-0098-V02`, `DA22-P-0099-V01`, `DA22-P-0351-V01`, `DA22-P-0355-V01`, `DA22-P-0074-V01`, `DA22-P-0075-V03`, `DA22-P-0005-V01`) giữ nguyên trạng thái an toàn `is_published_online = false`.
  - Bổ sung **24 logo thương hiệu** (`400×200` WebP nền `#FFFFFF`) tại `apps/storefront/public/images/brands/*.webp` + `apps/storefront/src/components/brand-logos.tsx` gắn vào trang chủ `apps/storefront/src/app/page.tsx` (`12/12` thẻ logo trang chủ hiển thị sắc nét ở Light/Dark/Mobile) và sửa lỗi regex biên từ Unicode trong `apps/storefront/src/lib/pack-spec.ts` (`Combo 2 gói · 180g`, `Lốc 5 gói · 80g`).

### Hoàn Tác Release `20261218-pack-spec-601-brand-logos` Về `20261217-pack-spec-media-fix`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261217-pack-spec-media-fix\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261217-pack-spec-media-fix\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api storefront
```

Nếu cần khôi phục cả DB & media về trạng thái 524 SKU trước đợt 2: khôi phục PostgreSQL từ `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\retail_decision_ai.dump`, khôi phục media từ `D:\RetailBackups\pre_20261218-pack-spec-601-brand-logos\products_media_pre.tar.gz` (hoặc khôi phục riêng từng SKU bằng `old_pack_media_backup_prod_77.json`) và sao chép lại `current-release.pre.json` về `C:\Deploy\retail-decision-ai\current-release.json`.

---

## Cập Nhật Release `20261218-concurrency-reconcile` (`2026-12-18` — Tồn Kho Đồng Thời, Giữ Hàng Theo TTL, Chống Thanh Toán Trùng & Đối Soát Chuyển Khoản Đa Người Dùng)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai thành công trên `server-pc` lúc `2026-12-18 21:10+07:00`: build tuần tự `retail-api:20261218-concurrency-reconcile` (`93f007b2cc4a`), `retail-web:20261218-concurrency-reconcile`, `retail-storefront:20261218-concurrency-reconcile` (`e6891e844f58`), rollover chỉ `api`, `web`, `storefront` giữ `compose.performance.override.yml` cuối chuỗi với `NanoCpus=1250000000`, `Init=true`; `alembic = 20261227_0060 (head)` bao gồm migration `20261226_0059`; không đưa dữ liệu QA lên production `PROD_QA_ROWS = 0`; `tp-9router` HTTP `307`, laptop `9router :20128` HTTP `200`, `memreduct` `PID 13664`, `retail_ai_postgres`, TPONE & Cloudflare tunnels giữ nguyên; chưa đăng nhập tài khoản production trực tiếp trên tên miền công khai sau deploy; không `git push`).

- **URL bàn giao chính thức đã xác minh HTTPS:**
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/health` `200`, `/login` `200`, `/dashboard` chuyển hướng bảo vệ về `/login`)
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/` `200`, `/products` `200`, `/cart` `200`, `/checkout` `200`, `/orders/[id]` bảo vệ `401` khi chưa đăng nhập, `/api/storefront/catalog` trả `Cache-Control: no-cache, no-store, must-revalidate`, `/api/storefront/payments/bank-transfer-qr` nguyên SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`)
- **Archive & sao lưu trước triển khai:**
  - Source archive sạch: `D:\RetailReleases\20261218-concurrency-reconcile\retail-decision-ai-source.zip` (`1,872` tệp, `136,833,862` B, SHA-256 `dc696d5f52f442e6977d9f84d52ca14f1a3b0804cd71da9d7215fcea56ea6790`, `0` secret).
  - Sao lưu DB PostgreSQL trước rollover: `D:\RetailBackups\pre_20261218-concurrency-reconcile\retail_decision_ai.dump` (`4,721,059` B, `pg_restore --list` đạt `3,148` dòng TOC).
  - Sao lưu con trỏ release & `.env.deploy.local`: `D:\RetailBackups\pre_20261218-concurrency-reconcile\current-release.pre.json` (`previous_release: 20261218-perf-opt`) và `.env.deploy.local.bak`.

### Hoàn Tác Release `20261218-concurrency-reconcile` Về `20261218-perf-opt`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261218-perf-opt\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261218-perf-opt\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api web storefront
```

---

## Cập Nhật Release `20261219-catalog-buynow-608` (`2026-12-19` — Đồng Bộ Số Đếm Danh Mục, Sửa Lỗi Chuyển Tab Trắng, Nút Mua Ngay Toàn Hệ Thống, Tải Nối 48+24 & Hoàn Thiện 608 SKU Ảnh Chuẩn Quy Cách)

Trạng thái: **`DEPLOYED_AND_PUBLIC_VERIFIED`** (triển khai thành công trên `server-pc` lúc `2026-12-19 11:20+07:00`: build tuần tự classic `docker build` cho `retail-api:20261219-catalog-buynow-608` (`1ba5a6acf346`) và `retail-storefront:20261219-catalog-buynow-608` (`c377ea752a44`), chỉ recreate `api` và `storefront` giữ nguyên `retail-web:20261218-concurrency-reconcile`, `compose.performance.override.yml` cuối chuỗi với `NanoCpus=1250000000`, `Init=true`, `alembic = 20261227_0060 (head)`, `5` cơ sở Hà Nội `HN01..HN05`, tồn kho sở hữu `3.671.875` đơn vị đối soát `0` sai lệch, QR MB tĩnh nguyên SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`, `tp-9router` giữ nguyên `StartedAt=2026-12-18T03:39:51.842868898Z` (`healthy`), laptop `9router :20128` HTTP `200`, `memreduct` `PID 13664`, TPONE & 3 Cloudflare tunnel đều nguyên vẹn; đã kiểm thử trực tiếp bằng Playwright trên `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site` ở `1440×900`, `1280×800`, `768×1024`, `390×844`, `375×812` với `19/19` danh mục khớp `608/608` SKU, `0` lỗi Console/Page/HTTP `>= 400`, `0 px` tràn ngang; chưa đăng nhập tài khoản khách/nhân viên thật để đặt đơn trực tiếp trên production; không `git push`).

- **URL bàn giao chính thức đã xác minh HTTPS:**
  - Storefront khách hàng: `https://shop.ducnamdev.site` (`/`, `/products`, `/products/[slug]`, `/sale`, `/cart`, `/checkout`, `/login`)
  - Retail & Quản trị website: `https://retail.ducnamdev.site` (`/login` `200`, `/dashboard` chưa đăng nhập chuyển hướng trình duyệt về `/login`)
- **Archive & sao lưu trước triển khai trên `server-pc`:**
  - Source archive sạch: `D:\RetailReleases\20261219-catalog-buynow-608\retail-decision-ai-source.zip` (`702` tệp, `7,700,723` B, SHA-256 `1667ad930ec7f9a37949b52205729ecb27fcb145a9225214cee384b50f1cbec2`, `0` secret).
  - Gói 9 ảnh WebP `800×800` & manifest: `D:\RetailReleases\20261219-catalog-buynow-608\pack_spec_9_bundle.zip` (`728,799` B, SHA-256 `2b64c1b433aa230a28f46d87ba82f495aaccf50c48575fce742505e3c0286883`, manifest nguồn `data/commerce/pack_spec_9_completion_manifest.json`).
  - Sao lưu DB PostgreSQL trước triển khai: `D:\RetailBackups\pre_20261219-catalog-buynow-608\retail_decision_ai.dump` (`4,721,193` B, `pg_restore --list` đạt `3,148` dòng TOC).
  - Sao lưu vật lý media trước triển khai: `D:\RetailBackups\pre_20261219-catalog-buynow-608\products_media_pre.tar.gz` (`31,600,430` B).
  - Manifest archive bản ghi media cũ 9 SKU & báo cáo đối soát sau cutover: `D:\RetailBackups\pre_20261219-catalog-buynow-608\old_pack_media_backup_prod_9.json`, `media_audit_post_608.json`, `reconcile_post_608.json`.
  - Sao lưu con trỏ release & `.env.deploy.local`: `D:\RetailBackups\pre_20261219-catalog-buynow-608\current-release.pre.json` (`previous_release: 20261218-concurrency-reconcile`) và `.env.deploy.local.bak`.
- **Cập nhật dữ liệu ảnh & đối soát (`601 → 608` SKU xuất bản):**
  - Hoàn thiện `7` SKU đa quy cách từng tạm hoãn (`DA22-P-0005-V01`, `DA22-P-0074-V01`, `DA22-P-0075-V03`, `DA22-P-0098-V02`, `DA22-P-0099-V01`, `DA22-P-0351-V01`, `DA22-P-0355-V01`) và nâng cấp độ nét/sửa chữ `2` SKU đang xuất bản (`DA22-P-0372-V08` Strongbow 24x330ml, `DA22-P-0077-V01` Hạ Long Canfoco 2 hộp 200g) bằng **Google Nano Banana 3 (`gemini-nano-banana-3`)**, đạt `9/9 VALIDATED`.
  - Chạy lại lần 2 xác nhận idempotent tuyệt đối (`media_replaced=0`, `media_skipped_idempotent=9`, `profiles_published=0`, `profiles_unpublished_variants=0`).
  - `audit_commerce_media.py --namespace student_retail_v2_1 --phash --strict`: **`ok: true`**, `total_skus = 608` (`409` đơn + `199` đa quy cách), `distinct_primary_hashes = 608`, `0` thiếu/vỡ/trùng/sai quy cách.
  - `reconcile_inventory.py --namespace student_retail_v2_1`: **`ok: true`**, `0` sai lệch trên cả 9 bất biến, tổng tồn giữ nguyên `3,671,875`.
  - `4,225` biến thể `-Vxx` tổng hợp còn lại giữ nguyên `is_published_online = false` vì đang dùng chung 500 hash ảnh đơn của SKU gốc.
- **Thay đổi Backend & Storefront đã triển khai:**
  - **Backend (`services/api/app/modules/commerce/`):** Hỗ trợ phân trang `offset`, `has_more`, `next_offset`, nâng `page_size` tối đa `72`, khóa phụ `product_id` cho mọi kiểu sort; tính `category_counts` và `chain_category_counts` theo đúng phạm vi lọc/chi nhánh đang chọn; chỉ hydrate media/biến thể trên lát cắt trang cuối; cache `sold_counts` & `review_stats` kèm invalidation tự động; trả `pack_spec`/`unit_label` trong checkout preview.
  - **Storefront (`apps/storefront/`):** Sửa triệt để lỗi chuyển danh mục bị trắng (cuộn tức thì về đầu vùng kết quả `resultsAnchorRef`, sidebar desktop cuộn độc lập `lg:overflow-y-auto`, `router.push` khôi phục Back/Forward, `requestSeqRef` + `AbortController` kép, xóa lỗi cũ và có nút Thử lại, không coi abort/lỗi là danh sách rỗng); mặc định tải `48` SKU đầu (`24/48/72`) + tải nối `24` SKU/lô qua `IntersectionObserver` & nút `Xem thêm sản phẩm`, khôi phục từ PDP qua `sessionStorage`; bổ sung nút chính `Mua ngay` (`#15803D`) bên cạnh nút phụ `Thêm vào giỏ` trên toàn bộ `ProductCard` (`grid` & `list`) ở Trang chủ, Danh mục, Sale, Tìm kiếm, Yêu thích và Sản phẩm liên quan, bảo toàn giỏ hàng hiện có và giữ `next` qua cả `/login` lẫn `/register`.
- **Hiệu năng trước/sau (URL công khai `https://shop.ducnamdev.site`):**
  - `GET /api/storefront/catalog?page_size=48`: `349.3ms → 212.5ms` (warm, **`-39.2%`**)
  - `GET /api/storefront/homepage-feed`: `354.6ms → 249.5ms` (warm, **`-29.6%`**)
  - `GET /api/storefront/sale?page_size=48`: `395.0ms → 274.3ms` (warm, **`-30.6%`**)
  - Tải nối `offset=48&page_size=24`: `257.4ms` (`24.2 KB`), duyệt hết 25 lô = `608/608` SKU duy nhất.
- **Ảnh bằng chứng Desktop/Tablet/Mobile:** `docs/evidence/CATALOG_BUYNOW_608_20261219/`.

### Hoàn Tác Release `20261219-catalog-buynow-608` Về `20261218-concurrency-reconcile`

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
  -f D:\RetailReleases\20261218-concurrency-reconcile\retail-decision-ai-source\infra\compose.deploy.yml `
  -f D:\RetailReleases\20261218-concurrency-reconcile\retail-decision-ai-source\infra\compose.release.override.yml `
  -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
  up -d --no-deps --no-build --force-recreate api storefront
```

Nếu cần khôi phục cả DB & 9 tệp ảnh về trạng thái `601` SKU trước đợt này: khôi phục PostgreSQL từ `D:\RetailBackups\pre_20261219-catalog-buynow-608\retail_decision_ai.dump`, media từ `D:\RetailBackups\pre_20261219-catalog-buynow-608\products_media_pre.tar.gz` (hoặc khôi phục riêng 9 SKU từ `old_pack_media_backup_prod_9.json`) và sao chép `current-release.pre.json` về `C:\Deploy\retail-decision-ai\current-release.json`.

---

## Cập Nhật Release `20261219-synthetic-150-4500` (`2026-12-19` — Bộ Dữ Liệu Tổng Hợp Đồ Án 150 Khách Hàng, 4.500 Đơn Hàng 180 Ngày, Đồng Bộ Gold/ML Forecast & Trợ Lý AI Có Dẫn Chứng)

Trạng thái: **`DEPLOYED_AND_VERIFIED`** (triển khai thành công trên `server-pc` lúc `2026-12-19 12:21+07:00`: chỉ build & recreate `retail-api:20261219-synthetic-150-4500` (`sha256:0adc442014b961478c8877ea6fb9ea2e2724dc6f0e59cb312c2ae6329c500cff`), giữ nguyên `retail-web:20261218-concurrency-reconcile`, `retail-storefront:20261219-catalog-buynow-608`, `retail_ai_postgres`, TPONE, 3 Cloudflare tunnels, `tp-9router` (`StartedAt=2026-12-18T03:39:51.842868898Z`, `healthy`), laptop `9router :20128` (`HTTP 307`) và `memreduct` (`PID 13664`); giữ `compose.performance.override.yml` cuối chuỗi với `NanoCpus=1250000000`, `Init=true`; `alembic = 20261227_0060 (head)` không thêm migration mới; đã xác minh công khai HTTPS `https://retail.ducnamdev.site` (`/health`, `/login`, chuyển hướng bảo vệ `/dashboard`), `https://shop.ducnamdev.site` (`/`, `/products` 608 SKU, `/sale`, QR MB tĩnh nguyên SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`), đối soát đầy đủ toàn bộ dịch vụ phân tích/khách hàng/khuyến mãi/gợi ý sản phẩm/dự báo ML và `6/6` câu trả lời Trợ lý AI có dẫn chứng (`83/83` con số khớp `VERIFIED_GROUNDED`) trên `server-pc`; chưa đăng nhập tài khoản quản trị thật trực tiếp trên trình duyệt công khai; không `git push`).

- **URL bàn giao chính thức:**
  - Retail & Quản trị website: `https://retail.ducnamdev.site`
  - Storefront khách hàng: `https://shop.ducnamdev.site`
- **Archive & sao lưu trước triển khai trên `server-pc`:**
  - Source archive sạch: `D:\RetailReleases\20261219-synthetic-150-4500\retail-decision-ai-source.zip` (`575` tệp, `3,961,028` B, SHA-256 `fc4e249a4ecb1d430cd4f64c8139ed25f09935e7720f419d6886c39ecd0e82f4`, `0` secret).
  - Sao lưu PostgreSQL trước nạp dữ liệu: `D:\RetailBackups\pre_20261219-synthetic-150-4500\retail_decision_ai.dump` (`4,723,225` B, `pg_restore --list` đạt `3,148` dòng TOC).
  - Sao lưu vật lý `data/lake` & `data/models`: `D:\RetailBackups\pre_20261219-synthetic-150-4500\data_lake_models_pre.tar.gz` (`86,059,194` B).
  - Sao lưu con trỏ release & `.env.deploy.local`: `D:\RetailBackups\pre_20261219-synthetic-150-4500\current-release.pre.json` (`previous_release: 20261219-catalog-buynow-608`) và `.env.deploy.local.bak`.
  - Manifest tái tạo bộ dữ liệu: `data/commerce/synthetic_thesis_150_4500_manifest.json` (và bản lưu máy chủ `D:\RetailBackups\pre_20261219-synthetic-150-4500\synthetic_thesis_150_4500_manifest.json`).
- **Quy mô & nguồn gốc bộ dữ liệu đồ án (`THESIS150_4500_V1`, `run_id = synrun_20261219_v2`, `seed = 20261219`):**
  - Phân loại bắt buộc: **`DEMO_SYNTHETIC_DATA`**, `environment_mode = SANDBOX_TEST`, nguồn thanh toán `SYNTHETIC_THESIS_FIXTURE` (`4.500` sự kiện `SYNTHETIC_PAYMENT_RECORDED`); **`0`** bản ghi giả mạo trong `commerce_payment_attempts` (VNPAY) và `commerce_bank_transfer_requests` (sao kê MB).
  - `150` khách hàng duy nhất (`kh001..kh150.thesis150_4500_v1@example.test`, gồm `15` khách mua 1 lần và `135` khách mua lặp lại — tỷ lệ quay lại `90,00%`), giữ nguyên `1` tài khoản khách thật hiện hữu (`id = 1`).
  - `4.500` đơn hàng hợp lệ trên đúng `180/180` ngày (`2026-06-22` → `2026-12-18`, `Asia/Ho_Chi_Minh`), `20.806` dòng hàng (`1–10` SKU khác nhau/đơn, trung bình `4,62` dòng/đơn), `33.280` đơn vị bán, phủ `607/608` SKU xuất bản, `19/19` danh mục và `5/5` cơ sở Hà Nội (`HN01..HN05`).
  - Doanh thu hàng hóa thuần (Retail/Gold): **`2.430.692.960 ₫`** (`AOV = 540.154 ₫`), phí giao hàng (`2.734` đơn giao / `1.766` nhận tại quầy): **`23.120.000 ₫`**, tổng tiền ghi nhận đã thanh toán kịch bản: **`2.453.812.960 ₫`**, chiết khấu khuyến mãi thực tế trong kỳ hiệu lực `2026-12-17..18`: **`1.119.040 ₫`** (`52` đơn / `71` lượt gán chiến dịch `SALE-GAO-10`, `SALE-SUA-12`, `SALE-TIEC-15`, không áp ngược quá khứ), giá vốn tham chiếu (`CATALOG_REFERENCE_COST`): **`1.920.161.300 ₫`**, lãi gộp ước tính: **`510.531.660 ₫`** (`21,00%`).
  - Bảo toàn tồn kho vận hành `100%`: `stock_deducted = false` cho cả `4.500` đơn lịch sử tổng hợp; `reconcile_inventory.py` đạt `ok: true` (`0` sai lệch trên 9 bất biến, tổng tồn sở hữu giữ nguyên `3.671.875` đơn vị); `audit_commerce_media.py --strict` đạt `ok: true` (`608/608` SKU).
  - Gold Snapshot đã xuất bản qua `SalesImportWorker` (Bronze → Silver → Data Contract → Gold): **`snap_d4f120536d2374dabcf6`** (version `33`, `gold_run_id = gold_20261219T045637022963Z_f19c83ca`), khớp tuyệt đối `100%` với PostgreSQL.
  - Mô hình dự báo ML 7 ngày (`target-aware-h7-v1`, `19/12/2026 → 25/12/2026`): **`model_hist_gradient_boosting_20261219_045637_869729_5524d6`** (`RELEASED`, tổng dự báo 7 ngày `89.629.691 ₫`; `HistGradientBoosting WAPE = 31,98%` vs `Moving Average 7 ngày = 28,95%`, `Seasonal Naive = 35,23%`, `Naive = 37,90%`, `Ridge = 38,26%`).
- **Sửa lỗi nền tảng phát hiện trong quá trình kiểm chứng:**
  - `services/api/app/ai/tools.py`: sửa lỗi `self._current_user -> self._user` ở `query_semantic_metrics` và bổ sung Top bán chạy theo số lượng, sản phẩm bán chậm, Top khách hàng ẩn danh (`customer_code`, `pii_included: false`).
  - `services/api/app/modules/marketing/schemas.py`: bổ sung `ONLINE_STOREFRONT` và `OMNICHANNEL` vào `ExposureChannel` khớp ràng buộc DB `ck_mkt_campaigns_exposure_channel`, giúp `/marketing` và công cụ AI khuyến mãi hoạt động bình thường với 3 chiến dịch storefront.
  - `services/api/app/ai/verifier.py`: bổ sung mặt nạ mốc tháng/năm (`MM/YYYY`, `YYYY-MM`) để bộ kiểm định số liệu không chặn nhầm năm `2026` khi AI giải thích xu hướng theo tháng.
- **Ảnh bằng chứng trình duyệt công khai:** `docs/evidence/SYNTHETIC_150_4500_20261219/`.

### Chạy Lại, Xóa Riêng Bộ Dữ Liệu Hoặc Hoàn Tác Release `20261219-synthetic-150-4500`

- **Chạy lại idempotent (không tạo trùng):**
  ```powershell
  docker exec retail_ai_api python /tmp/syn_run/scripts/generate_synthetic_commerce_dataset.py `
    --apply --namespace student_retail_v2_1 --dataset-code THESIS150_4500_V1 `
    --run-id synrun_20261219_v2 --customers 150 --orders 4500 --days 180 `
    --end-date 2026-12-18 --seed 20261219 --batch-size 200 --no-publish-gold
  ```
- **Xóa riêng bộ dữ liệu `THESIS150_4500_V1` (giữ nguyên toàn bộ catalog 608 SKU, tồn kho và tài khoản thật):**
  ```powershell
  docker cp D:\RetailReleases\20261219-synthetic-150-4500\retail-decision-ai-source\scripts\generate_synthetic_commerce_dataset.py retail_ai_api:/tmp/generate_synthetic_commerce_dataset.py
  docker exec -e PYTHONPATH=/app retail_ai_api python /tmp/generate_synthetic_commerce_dataset.py `
    --rollback-dataset --namespace student_retail_v2_1 --dataset-code THESIS150_4500_V1 --batch-size 250
  ```
- **Hoàn tác toàn bộ API & DB về trước đợt nạp (`20261219-catalog-buynow-608`):**
  ```powershell
  docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local `
    -f D:\RetailReleases\20261219-catalog-buynow-608\retail-decision-ai-source\infra\compose.deploy.yml `
    -f D:\RetailReleases\20261219-catalog-buynow-608\retail-decision-ai-source\infra\compose.release.override.yml `
    -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml `
    up -d --no-deps --no-build --force-recreate api
  ```
  (Nếu cần khôi phục cả DB + Gold/ML về trước khi nạp: phục hồi PostgreSQL từ `D:\RetailBackups\pre_20261219-synthetic-150-4500\retail_decision_ai.dump`, giải nén `data_lake_models_pre.tar.gz` vào `/app/data` và khôi phục `current-release.pre.json` về `C:\Deploy\retail-decision-ai\current-release.json`.)



