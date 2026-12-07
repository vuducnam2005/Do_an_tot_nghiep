# Tiến Độ Triển Khai — `OVERVIEW-73` (Dashboard điều hành đầy đủ và nghiệm thu tích hợp)

- **Bước kế hoạch:** `45/45` (`Wave J` — bước cuối của lộ trình v4)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, ngày `2026-11-28`)

---

## M0–M1 — Khảo sát 01..44, D01–D20, 206 mục & Chốt Kế hoạch (`DONE`)

- Xác minh đủ `44/44` prompt tiền điều kiện đều đạt `READY_FOR_REVIEW` kèm hồ sơ bàn giao/bằng chứng thật trên đĩa; DB chính tại `20261128_0044` (`208` bảng `public`), OpenAPI `420` paths / `462` operations.
- Phát hiện 4 hạng mục hoàn thiện cụ thể trên `/dashboard` & `AppShell`: (1) sửa trùng lặp `/knowledge` và phân đúng 4 nhóm điều hướng `D01` + xóa mã chết `placeholder-module.tsx`; (2) thêm drill-down giữ bộ lọc trên 6 thẻ KPI `D04`; (3) thêm chip lọc kênh bán tách bạch trên `D09`; (4) allowlist đọc Mobile compatibility/devices qua BFF gắn lên `D17`.

## M2–M3 — Hoàn thiện D01 / D04 / D09 / D17 & Responsive (`DONE`)

- Cập nhật [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts), [kpi-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/kpi-card.tsx), [branch-performance-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/branch-performance-card.tsx), [source-sync-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/source-sync-card.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx), [saved-scenario-overview-card.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/saved-scenario-overview-card.tsx) (triệt tiêu tràn ngang `23px` tại `768px` & zoom `200%`), [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/%5B...path%5D/route.ts) (timeout `60s`), [mobile.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/mobile.ts), [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts); xóa `placeholder-module.tsx`; thêm [nav-items.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/nav-items.test.mjs).

## M4 — Kiểm thử Tích hợp Chuỗi Hệ thống (`DONE`)

- Viết và chạy đạt [test_overview_73_system_workflows.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_overview_73_system_workflows.py) (`ingest -> Gold -> METRIC-41 -> Web/Mobile parity -> Forecast/AI -> Scenario -> Decision Proposal -> Approval idempotency -> D20 -> 4-role RBAC & cross-tenant spoofing isolation -> honest provider guards`).

## M5 — Cổng Kiểm định Toàn diện (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`372` pytest (`0` fail/skip, `869,24s`)**, Web **`137/137` unit tests**, ESLint `0`, TypeScript `0`, `next build` **`36/36` routes**.
- `apps/mobile`: **`8/8` unit tests (`144,74ms`), TypeScript `0` lỗi**.
- `scripts/ops_load_baseline.py`: **`PASSED` (`30/30` `2xx`, `0` `5xx`, `P50=10,73ms`, `P95=16,58ms`, `21,22 rps`)**.
- `scripts/ops_verify_release.py`: **`PASSED` (`805` tệp, `3.999.631` bytes, `0` rò rỉ `.env`/bí mật)**.
- Playwright Chrome cô lập trên `/dashboard` (`4` vai trò `admin`/`manager`/`analyst`/`viewer` & `6` khung hình `1920/1440/1280/768/375` + zoom `200%`): **`18/18` checks `PASSED`**, `console=0`, `4xx=0`, `pageErr=0`, `5xx=0`, `passivePaidAiCalls=0`, `0px` tràn ngang, `9` ảnh đã kiểm duyệt trực quan tại `docs/orchestration/evidence/overview_73/`.

## M6 — Đối soát Live, Ma trận Nghiệm thu 206 mục & Bàn giao (`DONE`)

- Khởi động lại dịch vụ chuẩn `:8000/:3000`, xác minh live `alembic_version = 20261128_0044`, `208` bảng, `0` schema tạm còn sót, `4/4` SHA-256 và `9router :20128` nguyên vẹn.
- Hoàn thiện [ACCEPTANCE_MATRIX_V4.md](ACCEPTANCE_MATRIX_V4.md), ADR-055, `ARCHITECTURE.md` §36, [handovers/OVERVIEW-73.md](handovers/OVERVIEW-73.md), [evidence/OVERVIEW-73_RESULTS.json](evidence/OVERVIEW-73_RESULTS.json) và quét `ops_security_scan.py` sau lần sửa cuối.
