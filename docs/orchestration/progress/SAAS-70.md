# Tiến Độ Triển Khai — `SAAS-70` (Thuê bao, hạn mức và thương hiệu tổ chức)

- **Bước kế hoạch:** `41/45` (`Wave I` — thứ 5 trong Đợt I)
- **Phạm vi backlog:** `F29-02`, `F29-03`, `F29-05`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, chưa tự đánh dấu `USER_APPROVED`)

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- Xác minh 4 phụ thuộc (`13 REPORT-46`, `21 LLMOPS-60`, `38 OPS-39`, `40 TENANT-69`) và tái sử dụng mã hóa `CTR-HMAC-SHA256` cùng chuẩn xác thực chữ ký HMAC-SHA256 từ [sources/security.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/sources/security.py).

## M1 — Thiết kế Kiến trúc, Lược đồ 3NF & Hợp đồng API (`DONE`)

- Ghi nhận giả định tạm thời §3.23 trong [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) và lập bảng 7 thực thể 3NF + 10 endpoint mới.

## M2 — Triển khai Backend, Migration & Kiểm thử PostgreSQL (`DONE`)

- Migration `20261127_0041` (`188 -> 195` bảng `public`, nâng `EXPECTED_ALEMBIC_HEAD` ở [telemetry.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/ops/telemetry.py), kiểm thử hạ cấp/nâng cấp `20261127_0040 <-> 20261127_0041` ĐẠT).
- Cài đặt [saas_models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/saas_models.py), [saas_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/saas_schemas.py), [saas_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/saas_service.py), [saas_router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/saas_router.py), nối liên phân hệ vào [tenant/service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/tenant/service.py), [reports_governance.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/reports_governance.py), [reports_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/reports_schemas.py) và loại trừ bảng bí mật webhook trong [audit/backup.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/audit/backup.py).
- Kiểm thử tích hợp PostgreSQL thật [test_saas_70_subscriptions_billing_branding.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/organization/test_saas_70_subscriptions_billing_branding.py) (`4/4` ĐẠT) cùng hồi quy toàn kho **358 pytest ĐẠT (`0` fail, `0` skip, `918,43s`)**.

## M3–M4 — Triển khai Next.js BFF, Thương hiệu & Giao diện (`DONE`)

- Cập nhật allowlist BFF & tải bảng kê `.json` an toàn ([bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/[...path]/route.ts)), client ([client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts)), types ([saas.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/saas.ts), [reports.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/reports.ts)), helpers & bảng quản trị [saas-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/saas-helpers.ts), [saas-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/saas-governance-panel.tsx) gắn vào tab thứ 5 [organization-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/organization-view.tsx), đồng bộ không lộ bí mật sang [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx), [settings-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/settings-view.tsx) và bản in [report-preview-panels.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/reports/report-preview-panels.tsx).

## M5 — Kiểm định Toàn kho & Trình duyệt Cô lập (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **358 pytest (`0` fail/`0` skip), 130 Web unit (`saas-helpers.test.mjs`, `plain-language.test.mjs`), ESLint 0, TypeScript 0, `next build` 36 routes**.
- `scripts/ops_security_scan.py`: **`PASSED`** (`749` tệp, `276` AST, `0` phát hiện).
- Playwright Chrome cô lập (`:18081/:13081`): **24/24 checks `PASSED`**, `7` ảnh chứng cứ tại [evidence/saas_70/](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/saas_70/qa_report.json).

## M6 — Đối soát Live & Bàn giao (`DONE`)

- Nâng cấp `retail_decision_ai` lên `20261127_0041` (`195` bảng, `0` bản ghi giả ở các bảng mới, `student_retail_v2_1` / `default_retail` / `4/4` SHA-256 / `active_scoped_suite_run_id` / `:20128` bảo toàn 100%).
- Lập hồ sơ [SAAS-70 Handover](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/SAAS-70.md) và [SAAS-70 Results](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/SAAS-70_RESULTS.json).
