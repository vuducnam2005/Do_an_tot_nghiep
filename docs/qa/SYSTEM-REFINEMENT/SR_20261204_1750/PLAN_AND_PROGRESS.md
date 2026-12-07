# PLAN & PROGRESS — SYSTEM-REFINEMENT (`SR_20261204_1750`)

- **Dự án:** Retail Decision AI (`D:\luufilecode\DoAnTotNghiep`)
- **Mã đợt thực thi:** `SR_20261204_1750`
- **Thời điểm khởi tạo (M0):** `2026-12-04T17:50:00+07:00`
- **Thời điểm hoàn tất (M6):** `2026-12-04T20:58:00+07:00`
- **Source baseline (`pre_change_source_manifest.json`):** `666` tệp · `SHA-256 = 4999292e29c6c9fcb15d31d7fb5717cbbfdd2f67e5dd728a19795548101ed091`
- **Source sau tinh chỉnh (`post_change_source_manifest.json`):** `667` tệp (`119` sửa, `1` thêm mới, `0` xóa) · `SHA-256 = 9e7865e423cbedf8c2e68a08b9fad2683838555f07d05ae80608cb85890735d6`
- **Bản sao lưu nguồn ngoài Git:** `%TEMP%\retail-decision-ai-sr-backup\SR_20261204_1750\pre_change_source.zip`
- **Bản sao lưu PostgreSQL trước sửa:** `tmp/backups/retail_decision_ai_pre_sr_20261204_1750.dump` (`6.312.322` bytes, `sha256_prefix = 1d808e55de32876d`)

---

## 1. Hiện trạng Runtime & Hàng rào an toàn (M0 → M6 Verified)

1. **`9router` Gateway (`http://localhost:20128/`, PID `31420`):** Giữ nguyên vẹn 100% xuyên suốt nhiệm vụ (`HTTP 200`, `103` model aliases trên `/v1/models`, model cấu hình `gemini/gemini-3.5-flash-lite`). **Tuyệt đối không dừng, không khởi động lại, không sửa cấu hình.**
2. **Backend FastAPI (`http://127.0.0.1:8000`, PID `14044`):** Nạp kết hợp `.env` + `.env.auth.local` sạch trong RAM qua `scripts/run-with-env.py --override-parent` (`/health` & `/health/ready` trả `200 READY` cho cả 4 thành phần).
3. **Web Production Local (`http://127.0.0.1:3000`, PID `27248`):** Next.js 16.4.6 production `next start` (`36/36` routes biên dịch sạch, `0` lỗi ESLint/TypeScript).
4. **Cloudflare HTTPS Quick Tunnel đang mở (`PID 9444`, giao thức `http2`):** `https://bridal-previews-outlets-rachel.trycloudflare.com` (`HTTP 200`, cookie `Secure=true` trên HTTPS & `Secure=false` trên HTTP cục bộ).
5. **Tài khoản QA cô lập (`qa_sr_admin`, `qa_sr_manager`, `qa_sr_analyst`, `qa_sr_viewer`):** Đã sử dụng để kiểm thử đa vai trò ở `M1`–`M5` (không chạm `admin` chuẩn) và **đã thu hồi toàn bộ phiên + vô hiệu hóa sạch ở `M6`** (`qaActiveAccountsRemaining = 0`, `canonicalActiveAdmins = ["admin"]`, xóa sạch tệp thông tin đăng nhập tạm).

---

## 2. Phân công Đội 7 Agent Chuyên Trách & Kết Quả Thực Thi

| Agent | Conversation ID | Vai trò chuyên trách | Quyền sở hữu file (Write Lock) | Kết quả bàn giao |
| --- | --- | --- | --- | --- |
| **A1** | `31d5da50-3f1f-48f3-bcac-906224bb1689` | Design System & Navigation | `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `design-tokens.generated.css`, `globals.css`, `app-shell.tsx`, `nav-items.ts`, `app-section-layout.tsx`, `nav-items.test.mjs` | Sidebar `240px`/`68px`, chữ mục `13px`/`20px`, 5 nhóm nghiệp vụ chữ thường không cắt chữ, bỏ slogan chân trang & badge đếm, xóa chớp trắng khi chuyển trang (`agents/A1_REPORT.md`). |
| **A2** | `750c44fc-1c0f-428c-9d86-9d94d0fd40b6` | Dashboard & Charts | `apps/web/src/components/dashboard/*`, `dashboard-helpers.test.mjs` | Bố cục 6 dải điều hành, 3-tier fetch waterfall (`kpiRenderFromMountMs = 835ms`), 2 biểu đồ chính hiển thị trọn vẹn trên vùng nhìn đầu `1440x900`, `0` lỗi `403` cho `viewer` (`agents/A2_REPORT.md`). |
| **A3** | `7eadeac6-2bc0-45ec-aa32-77890acbdda8` | Business Workflows | `sales`, `products`, `inventory`, `purchasing`, `finance`, `replenishment` (`25` tệp) | Bỏ card tiêu đề lặp, chuẩn hóa Toolbar 1 dòng + `Quy tắc nghiệp vụ ▾`, sửa `<select>` cao `80px` trên `/products`, chống gãy dòng badge/tiền tệ, Việt hóa `Mức phục vụ 80%/90%/95%` (`agents/A3_REPORT.md`). |
| **A4** | `ae4a0adc-ab65-41c9-862d-22b77a7dad6e` | Analytics & Decisions | `analytics`, `reports`, `forecasting`, `anomalies`, `decisions`, `scenarios`, `customers`, `marketing`, `product-recommendations`, `experiments`, `alerts` (`35` tệp) | Sửa gãy ký tự `₫` & thanh 5 tab 1 dòng trên `/forecasting`, gộp 3 card đầu trên `/decisions`, xóa 20 mã `snap_...` trên `/scenarios`, bỏ câu lặp trên `/customers`, ẩn thuật ngữ ML sâu vào `<details>` (`agents/A4_REPORT.md`). |
| **A5** | `a7b502de-1ff0-434d-8295-a552f0b0103e` | Data & Administration UX | `login`, `change-password`, `assistant`, `data-quality`, `lakehouse`, `sources`, `jobs`, `knowledge`, `organization`, `settings`, `audit`, `ops` | Sửa tràn dọc `/login` vừa khít `100vh` (`1280x800` & `1440x900`), hợp nhất khung hội thoại `/assistant` kèm composer đáy cố định & cổng quyền `viewer` (`0` `403`), đồng bộ 9 trang dữ liệu/quản trị (`agents/A5_REPORT.md`). |
| **A6** | `d3f57ffa-558f-4b0a-aa18-018cbfa03a6a` | AI Gateway & Deployment | `services/api/app/ai/**`, `bff.ts`, `route.ts`, `run-with-env.py`, `deploy-public.ps1`, `dev.ps1`, `compose.deploy.yml`, `test_ai_9router_deploy_fix.py` | Khắc phục dứt điểm 5 nguyên nhân lỗi AI `9router` & BFF sau deploy (cookie `Secure` hỗn hợp, chặn nhầm `120g`/`250ml` trong `verifier.py`, chuẩn hóa `/v1` & `host.docker.internal`, nạp env sạch, retry `429` + `http2` tunnel) (`agents/A6_REPORT.md`). |
| **A7** | `e903fb0d-...` (M1) & `db886da6-...` (M5) | Browser QA & Release Verifier | `screenshots/{before,after,deploy}/`, kiểm thử trình duyệt Antigravity (`BROWSER_HOST_FACTS`) & Playwright CLI | `82` ảnh `before/` + `26` ảnh tương tác M1 + `60` ảnh `after/` + `9` ảnh `deploy/`, kiểm chứng trực tiếp tải `.csv`/`.xlsx` thật và hội thoại AI 2 lượt qua cả HTTPS công khai lẫn `http://127.0.0.1:3000`. |

---

## 3. Lộ trình Mốc M0 → M6 (Hoàn tất 100%)

- [x] **M0:** Khảo sát hiện trạng, tạo manifest `SHA-256` & sao lưu nguồn/CSDL, xác minh tiến trình, tạo tài khoản QA cô lập, khóa quyền sở hữu 7 agent.
- [x] **M1:** Chụp baseline toàn bộ `31/31` route (`82` ảnh chuẩn + `26` ảnh tương tác), đo thông số computed UI, lập ma trận `KEEP / COMBINE / MOVE / REMOVE`, chẩn đoán thực nghiệm 5 nguyên nhân gốc lỗi AI sau deploy.
- [x] **M2:** Thiết kế lại `AppShell`, `Sidebar` (`240px`/`68px`, `13px`/`20px`, 5 nhóm nghiệp vụ), `Header` và bố cục điều hành 6 dải mới cho `/dashboard` + biểu đồ.
- [x] **M3:** Thanh lọc & đồng bộ toàn bộ 28 trang còn lại (`A3`, `A4`, `A5`) song song với tích hợp trọn bộ bản sửa AI `9router` / BFF / Deploy (`A6`).
- [x] **M4:** Vượt qua toàn bộ cổng kiểm thử (`390/390` Backend `pytest`, `144/144` Web unit, `9/9` Mobile unit, `0` lỗi ESLint/TypeScript, `next build` `36/36` routes, `ops_security_scan` & `ops_verify_release` `0` rò rỉ trên `1.145` tệp, đối soát DuckDB Gold ↔ API ↔ PostgreSQL `diff = 0 ₫`).
- [x] **M5:** Triển khai bản hoàn thiện lên production local (`http://127.0.0.1:3000` + `:8000`) và Cloudflare HTTPS Tunnel (`https://bridal-previews-outlets-rachel.trycloudflare.com`), chụp `60` ảnh `after/` + `9` ảnh `deploy/`, sửa triệt để 2 điểm tinh chỉnh cuối (`SR-014`, `SR-015`) và kiểm chứng **hội thoại AI thực tế 2 lượt có dẫn chứng qua `9router`** trên cả URL HTTPS công khai lẫn trình duyệt Antigravity (`BROWSER_HOST_FACTS`).
- [x] **M6:** Hoàn thiện trọn bộ hồ sơ `SR_20261204_1750`, cập nhật tài liệu trạng thái dự án, thu hồi sạch tài khoản/phiên/hội thoại QA tạm (`qaActiveAccountsRemaining = 0`, `canonicalActiveAdmins = ["admin"]`), bàn giao trung thực.
