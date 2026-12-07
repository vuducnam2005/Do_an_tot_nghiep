# Tiến Độ Triển Khai — `FORECAST-65` (Dự báo đa cấp và phương pháp nâng cao)

- **Bước kế hoạch:** `35/45` (`Wave H`)
- **Phạm vi backlog:** `F17-10`, `F17-11`, `F17-12` + nối `D05`, `D06`, `D12` trên `/dashboard`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, `2026-11-26`)

---

## M0–M1 — Khảo sát Baseline, Giả định Nghiệp vụ & Lược đồ 3NF (`DONE`)
- Bổ sung mục `§3.17` trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Tạo mô hình ORM 3NF `services/api/app/ml/research_models.py` (`8` bảng mới kèm `CheckConstraint` `ck_ml_hrec_coherent_gap`, `ck_ml_adv_cand_no_crossing`, `ck_ml_fattr_non_causal`) và migration Alembic `20261126_0035_create_advanced_forecast_research_tables.py` (`down_revision = "20261126_0034"`).

## M2 — Động cơ Đối chiếu Đa cấp, 4 Thực nghiệm Nâng cao, Giải thích Phi nhân quả & Độ lệch 5 chiều (`DONE`)
- Triển khai `services/api/app/ml/research_schemas.py`, `services/api/app/ml/research_service.py` và mở `3` endpoint `/api/v1/forecast/research/{overview-summary,workspace,run}` trong `services/api/app/ml/router.py` (nạp lười dịch vụ nghiên cứu để tối ưu tốc độ khởi động `app.main`).
- Viết bộ kiểm thử `services/api/tests/ml/test_forecast_65_hierarchy_probabilistic_and_attribution.py` (`3 passed`).

## M3–M4 — Giao diện `/forecasting?view=research` & Tích hợp `D05`/`D06`/`D12` (`DONE`)
- Mở allowlist BFF trong `apps/web/src/lib/auth/bff.ts`, cập nhật `forecasting.ts`, `client.ts`, `forecast-helpers.ts`, `forecast-research-panel.tsx`, `forecasting-view.tsx` và các khối `D05`/`D06`/`D12` trên `/dashboard` (`0` lượt gọi AI trả phí thụ động).
- Cập nhật kiểm thử đơn vị Web (`121/121 passed`, `0` lỗi ESLint/TypeScript, `34/34` routes `next build`).

## M5 — Kiểm thử Trình duyệt Cô lập Playwright Chrome & Cổng `check.ps1` (`DONE`)
- Playwright Chrome cô lập trên `:18075`/`:13075`: **`17/17 checks PASSED`**, `0` lỗi console/page/HTTP 5xx, `0px` tràn ngang qua `1920/1440/1280/1024/768/390/360` & `1280@zoom200%`, `13` ảnh chụp tại `docs/orchestration/evidence/forecast_65/`.
- Cổng `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`340 passed` (`0` fail/skip, `673,30s`), `121/121` Web unit, `0` ESLint, `0` TypeScript, `34/34` routes `next build`**.

## M6 — Nâng cấp CSDL Chính, Khởi chạy `:3000/:8000` & Hồ sơ Bàn giao (`DONE`)
- Nâng cấp `retail_decision_ai` lên `20261126_0035` (`156` bảng `public`), đối soát nguyên vẹn `4/4` SHA-256 Gold/model và `suite_20261125_015345_081834_325dda`, khởi chạy lại `:3000/:8000` (giữ nguyên `:20128` `9router`), cập nhật `ADR-045`, `ARCHITECTURE.md` §26, `handovers/FORECAST-65.md` và `evidence/FORECAST-65_RESULTS.json`.
