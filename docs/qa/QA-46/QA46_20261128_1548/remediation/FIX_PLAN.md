# Kế Hoạch Khắc Phục Toàn Diện & Chuẩn Hóa Giao Diện — QA-46B (`remediation/FIX_PLAN.md`)

- **Run gốc kế thừa (đóng băng nguyên trạng):** `docs/qa/QA-46/QA46_20261128_1548/` (`39` phát hiện `QA46-0001..QA46-0039`, `app_code_sha256` trước sửa = `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`).
- **Bản sao lưu hoàn nguyên trước khi sửa:** `scratch/qa46b_pre_fix_source_backup.zip` (`1.705` tệp kho nguồn, không chạm dữ liệu chuẩn `retail_decision_ai` ở `20261128_0044`).
- **Tiến trình bất khả xâm phạm:** `9router` tại `http://localhost:20128/` (`PID 11268`), cổng chuẩn Web `http://127.0.0.1:3000`, FastAPI `http://127.0.0.1:8000`.

---

## 1. Phân Công Đội Kỹ Sư & Quyền Sở Hữu Tệp Độc Lập (Zero Collision)

| Vai trò | Phụ trách | Quyền sở hữu tệp độc quyền | Danh sách mã lỗi đảm nhiệm |
|---|---|---|---|
| **Lead / Design Lead (Coordinator)** | Token nền tảng, hook A11y dùng chung, điều phối tích hợp, kiểm chứng cổng cuối & điều phối retest trình duyệt | `apps/web/src/app/globals.css`, `apps/web/src/lib/a11y/use-dialog-a11y.ts`, `docs/qa/QA-46/QA46_20261128_1548/remediation/**`, `docs/orchestration/**`, `docs/PROJECT_STATUS.md` | Nền tảng `QA46-0005`, `QA46-0007`, `QA46-0027` + Tích hợp toàn cục |
| **Worker A — Backend Domain, Security & ML/AI Engineer** | Kế toán giá vốn chuyển kho/kiểm kê, bảo mật công thức CSV/XLSX, RBAC/ABAC/MFA, đa tổ chức, hạn mức SaaS, đối soát AI/ML & bộ test `pytest` | `services/api/**`, `scripts/verify-gemini-sdk-offline.py` | `QA46-0001` (`P0`), `QA46-0002`, `QA46-0010`..`QA46-0017`, `QA46-0028`..`QA46-0033`, `QA46-0035`, `QA46-0037`..`QA46-0039` (phần API/Python) |
| **Worker B — Frontend Shell, Dashboard & Analytics Engineer** | Khắc phục treo khung xương StrictMode (`/analytics`, `/dashboard`, `D12`), bổ sung `layout.tsx` cho 3 route, chuẩn hóa `AppShell` Header/Sidebar, `D08`/`D09`/`SnapshotModal`/lưới 2 cột `/dashboard`, BFF `route.ts` | `apps/web/next.config.ts`, `apps/web/src/app/{alerts,inventory,knowledge}/**`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/lib/{auth,formatters}/**`, `apps/web/src/components/{layout,ui,auth,dashboard,analytics}/**` | `QA46-0003`, `QA46-0004`, `QA46-0006`..`QA46-0008`, `QA46-0018`, `QA46-0019`, `QA46-0021`, `QA46-0023`, `QA46-0025`, `QA46-0027`, `QA46-0034`, `QA46-0039` (phần Shell/Dashboard/Analytics/BFF) |
| **Worker C — Frontend Domain Views, Charts, A11y & Mobile Engineer** | Chuẩn hóa 25 phân hệ nghiệp vụ còn lại (token, tương phản `#B45309`, cắt chữ tiếng Việt, phân trang `/replenishment`, skeleton `/jobs`, 9 nhãn OIDC/ABAC `/settings`, `Escape`/focus-trap modal, bàn phím bảng, khử trùng `<h1>`/`<main>`, copy tiếng Việt), sửa 5 lệch hợp đồng `apps/mobile` & `check.ps1`/`ci.yml` | `apps/web/src/components/{alerts..sources trừ layout,ui,auth,dashboard,analytics}/**`, `apps/mobile/**`, `scripts/check.ps1`, `.github/workflows/ci.yml` | `QA46-0003` (`/sources`), `QA46-0005`..`QA46-0007`, `QA46-0009`, `QA46-0011` (UI `/organization`), `QA46-0018`, `QA46-0020`, `QA46-0022`..`QA46-0027`, `QA46-0036`, `QA46-0037`, `QA46-0039` (phần Mobile) |
| **Browser Captain & Independent Verifier** | Điều khiển trực tiếp trình duyệt Antigravity tại `http://127.0.0.1:3000` sau khi sửa, kiểm tra lại từng ca lỗi + toàn bộ `/analytics` (vốn bị `BLOCKED` ở Phase 1), chụp ảnh `after` đối chiếu `before` | `docs/qa/QA-46/QA46_20261128_1548/remediation/evidence/**` | Retest độc lập toàn bộ `39/39` mã `QA46-0001..QA46-0039` |

---

## 2. Thứ Tự Triển Khai & Cổng Kiểm Chứng

1. **Đợt Sửa Song Song (Worker A + Worker B + Worker C):** Thực thi đồng thời trên 3 phân vùng tệp không giao nhau.
2. **Đợt Tích Hợp & Kiểm Thử Kỹ Thuật:** Chạy `pytest` (gồm bộ regression mới `test_qa46b_remediation.py` + toàn bộ suite), Web unit tests + `eslint` + `tsc` + `next build` cô lập, Mobile unit tests + `tsc`, `ops_security_scan.py` và `ops_verify_release.py`.
3. **Đợt Retest Trên Trình Duyệt Antigravity (`http://127.0.0.1:3000`):** Mở lại mọi route/tab/overlay đã sửa + kiểm tra sâu lần đầu toàn bộ màn `/analytics` sau khi gỡ `QA46-0003`, chụp ảnh đối chứng before/after trong `remediation/evidence/` và đọc trực tiếp từng ảnh bằng mắt trước khi chuyển trạng thái sang `VERIFIED_FIXED`.
