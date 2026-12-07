# Handover DECISIONS-18 — Hỗ Trợ Quyết Định Dựa Trên Doanh Thu, Dự Báo & Tồn Kho

- **Trạng thái:** `READY_FOR_REVIEW`
- **Ngày hoàn thành:** 2026-11-23
- **Đặc tả nguồn:** [DECISIONS-18-inventory-aware-decision-support.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/DECISIONS-18-inventory-aware-decision-support.md)
- **Tiến độ chi tiết:** [DECISIONS-18.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/DECISIONS-18.md)

---

## 1. Tóm tắt triển khai

1. **Contract & Quy tắc nghiệp vụ (`M1`):**
   - Chuẩn hóa công thức và giới hạn tại [DECISION_SUPPORT.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISION_SUPPORT.md), [DATA_DICTIONARY.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DATA_DICTIONARY.md) (§7) và [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.4).
   - Bảo đảm nguyên tắc: không suy tồn kho từ doanh thu khi thiếu snapshot (`NO_INVENTORY_SNAPSHOT`), không tự sinh số lượng đặt hàng khi thiếu `safety_stock` và `lead_time` (`Chưa đủ thông tin để đề xuất`), tách rạch ròi thống kê tất định – dự báo ML – diễn giải Gemini.
2. **Backend Modular Monolith & PostgreSQL (`M2`):**
   - Migration [20261123_0006_create_decision_alert_reviews.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0006_create_decision_alert_reviews.py) tạo bảng `decision_alert_reviews` lưu trạng thái rà soát nội bộ thủ công (không chạm `products`, `inventory_items`, `sales_orders`).
   - Bổ sung quyền `decisions:acknowledge` cho `admin`/`manager` trong [auth/schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py); giữ `decisions:view` cho `admin`/`manager`/`analyst`/`viewer`.
   - [recommendations/repository.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/recommendations/repository.py), [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/recommendations/schemas.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/recommendations/service.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/recommendations/router.py):
     - `GET /api/v1/recommendations/overview` hỗ trợ `window_days`, `as_of_date`, `category`, `q`, `alert_filter`, tổng hợp 4 nhóm dữ liệu: 2 kỳ doanh thu + `R1–R3`, tóm tắt tồn kho, cảnh báo từng sản phẩm có căn cứ/giới hạn (`OUT_OF_STOCK_WITH_DEMAND`, `OUT_OF_STOCK`, `HIGH_DEMAND_LOW_STOCK`, `BELOW_REORDER_POINT`, `MISSING_PRODUCT_DATA`, `SLOW_MOVING_HIGH_STOCK`, `HEALTHY`), tóm tắt dự báo (chỉ khi khớp nguồn) và trạng thái đã xem mới nhất (read-only).
     - `POST /api/v1/recommendations/reviews` lưu trạng thái `ACKNOWLEDGED` + ghi chú nội bộ dưới khóa `FOR UPDATE` (`admin`/`manager` only).
3. **Tích hợp Forecast `SOURCE_MISMATCH` & Gemini AI (`M3`):**
   - `build_forecast_context_summary` kiểm tra `ForecastRepository.get_status()`, `data_classification`, `currency` và `source_checksum_sha256`/`data_fingerprint` Gold manifest; trả `SOURCE_MISMATCH` khi không khớp.
   - Mở rộng `POST /api/v1/ai/insights` ([ai/schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/schemas.py), [context_builder.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/context_builder.py), [retail_assistant.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/prompts/retail_assistant.py), [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/service.py), [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/router.py)) với `context_scope="decisions"`, gửi tối đa 5 sản phẩm cần chú ý tổng hợp + KPI + tóm tắt dự báo (nếu `READY`), không gửi `order_id`/PII/đường dẫn và fail-closed khi timeout/rate-limit.
4. **Giao diện `/decisions` & BFF (`M4`):**
   - Cập nhật [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts), [types/recommendations.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/recommendations.ts), [types/ai.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/ai.ts), [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts), [plain-language.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/plain-language.ts), [decisions/page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/decisions/page.tsx), [decision-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/decisions/decision-helpers.ts), [decisions-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/decisions/decisions-view.tsx).
   - 100% tiếng Việt đời thường, responsive `1440`/`768`/`375`, đầy đủ loading/empty/error/retry, không có nút đặt hàng/duyệt giả, ẩn đánh dấu đã xem & AI đối với `viewer`.

---

## 2. File đã tạo / cập nhật

- **Backend, Migration & Tests:**
  - `services/api/migrations/env.py`
  - `services/api/migrations/versions/20261123_0006_create_decision_alert_reviews.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/modules/recommendations/{models.py,repository.py,schemas.py,service.py,router.py}`
  - `services/api/app/ai/{schemas.py,context_builder.py,service.py,router.py,prompts/retail_assistant.py}`
  - `services/api/tests/recommendations/{test_recommendations.py,test_recommendations_postgres_integration.py}`
- **Web App & Tests:**
  - `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/lib/plain-language.ts`
  - `apps/web/src/types/{recommendations.ts,ai.ts}`, `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/app/decisions/page.tsx`, `apps/web/src/components/decisions/{decision-helpers.ts,decisions-view.tsx}`
  - `apps/web/tests/unit/{decision-helpers.test.mjs,auth-bff.test.mjs,plain-language.test.mjs}`
  - `apps/web/tests/e2e/decisions-18-e2e.playwright.txt`
- **Tài liệu & Bằng chứng:**
  - `docs/{DECISION_SUPPORT.md,DATA_DICTIONARY.md,UNCONFIRMED_REQUIREMENTS.md,DECISIONS.md,PROJECT_STATUS.md}`
  - `docs/orchestration/{CURRENT_STATE.md,TASK_BOARD.md,PROGRESS_SUMMARY.md}`
  - `docs/orchestration/progress/DECISIONS-18.md`, `docs/orchestration/handovers/DECISIONS-18.md`
  - `docs/orchestration/evidence/DECISIONS_18_RESULTS.json`, `docs/orchestration/evidence/decisions_18/*.png` (7 ảnh)

---

## 3. Kết quả kiểm thử & Trạng thái hệ thống

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
  - `[1/5]` Backend pytest: **175/175 PASSED** (`0` failed, `0` skipped — bao gồm `test_recommendations_postgres_integration.py`).
  - `[2/5]` Web unit tests: **43/43 PASSED**.
  - `[3/5]` `eslint`: **0 errors**.
  - `[4/5]` `tsc --noEmit`: **0 errors**.
  - `[5/5]` `next build`: **17/17 routes built**.
- **Playwright Real-Browser E2E (`1440×900`, `768×1024`, `375×812`):**
  - **32/32 checks PASSED** trên schema PostgreSQL cô lập: trạng thái trước khi nhập danh mục, nhập `products_master.csv` & `inventory_snapshot.csv` qua `/products`, hiển thị `8.537` tổng tồn & `Chưa đủ thông tin để đề xuất`, bộ lọc `OUT_OF_STOCK`/`LOW_STOCK`/`14 ngày`/reset, lưu trạng thái `Đã xem` qua reload, gọi Gemini live (`200 OK`, `1` call `<= 3`), kiểm tra responsive `768`/`375`, `viewer` read-only, `0` console/page/5xx, `0` tràn ngang, `0` từ ngữ kỹ thuật bị cấm.
- **Database `retail_decision_ai` & Dịch vụ Local:**
  - Alembic revision: `20261123_0006 (head)`.
  - Giữ nguyên toàn vẹn `120` sản phẩm (`DEMO_SYNTHETIC_DATA`), `8.537` tổng tồn kho, `1.800` đơn Sales (`667.340.000 đ`), `1` `admin`, `0` bản ghi `decision_alert_reviews` thử nghiệm.
  - Web `http://127.0.0.1:3000` và FastAPI `http://127.0.0.1:8000` chạy sẵn sàng. Chưa tự `commit`/`push`/`deploy`/`USER_APPROVED`.
