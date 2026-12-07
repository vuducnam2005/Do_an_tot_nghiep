# Handover FORECAST-19 — Cập nhật dự báo theo nguồn bán hàng hiện tại

- **Trạng thái:** `READY_FOR_REVIEW`
- **Hoàn thành:** 2026-11-23 (Asia/Saigon)
- **Bàn giao:** `http://127.0.0.1:3000/forecasting` (API nội bộ `127.0.0.1:8000`)
- **Phạm vi:** dự báo **tổng doanh thu** 7 ngày; không dự báo SKU/danh mục và không suy ra số lượng nhập.

## Kết quả

- Pin snapshot Gold `snap_22a77a49e9631574ab88`, namespace `default_retail`, `VND`, `DEMO_SYNTHETIC_DATA`, period `2025-01-01..2026-11-22`.
- Đã chứng minh 6.486 dòng A+B khớp Silver, Gold daily khớp theo ngày, 63 ngày không có đơn khớp manifest/expected results. Chuỗi train dẫn xuất 691 ngày với `explicit_zero_fill` chỉ trong proof này; mặc định nguồn thiếu ngày bị từ chối.
- Run mới `model_moving_average_20261123_144931_910677_b2fe70`, protocol `target-aware-h7-v1`, champion Moving Average trên Validation. Tổng dự báo `5.757.997 VND` cho `2026-11-23..2026-11-29`; MAE Test `575.084,55 VND`, WAPE `63,96%`, coverage khoảng 80% `79,59%`/98 ô. Kết quả không phải cam kết doanh thu.
- Pointer atomic, run immutable, checksum file binary/Parquet tách khỏi fingerprint nghiệp vụ; guard `SOURCE_MISMATCH` vẫn chặn model cũ.
- `/forecasting`, `/decisions`, `/assistant` cùng nguồn và cùng tổng dự báo khi không lọc. Khi lọc danh mục/từ khóa/kỳ lịch sử, forecast bị ẩn khỏi context để không trình bày sai scope. Khi thiếu lịch, UI báo số ngày cần xác nhận; khi API tắt, có error/retry.
- AI context bị giới hạn, chỉ nhận tóm tắt tổng hợp; không gửi giao dịch thô, path, secret. Hai live call thành công và một live timeout 504 đã được kiểm tra (đủ giới hạn 3 lượt); timeout hiển thị lỗi thử lại.

## Kiểm thử thực tế

- Full gate sau sửa cuối: `196 pytest`, `43 Web unit`, ESLint, TypeScript, Next build `17/17`, 0 fail/skip.
- Browser isolated PostgreSQL/Lakehouse/model: 61 checks bình thường trước copy final; 58 checks sau copy final với evidence timeout; 3/3 copy smoke sau cùng. Đã kiểm 1440×900, 768×1024, 375×812 và 4 roles.
- Bảo toàn: 63 file data/model trước run, 62 unchanged, chỉ `data/models/active_model.json` pointer đổi hợp lệ + 9 run files mới; không mất file; DB protected tables unchanged.

## Giới hạn / blocker

- Nguồn hiện tại vẫn `DEMO_SYNTHETIC_DATA`; dữ liệu doanh nghiệp thật và xác nhận provenance vẫn `PENDING_USER_ACTION`.
- Sai số Test cao và cỡ mẫu/chuỗi có tự tương quan; không tuyên bố ML vượt baseline trên Test.
- Gemini provider có timeout 504 một lần; retry path đã kiểm chứng, không tạo fallback giả.

## File và lệnh

- Backend: `services/api/app/ml/{source,dataset,training,cli,artifacts,repository,schemas,evaluation,forecast}.py`, `app/core/config.py`; cập nhật `modules/analytics/{schemas,repository}.py`, `modules/recommendations/{schemas,service}.py`, `ai/{schemas,context_builder,service,router,prompts/retail_assistant}.py`.
- Web: `apps/web/src/components/{forecasting,decisions,assistant}/`, `src/types/{forecasting,ai}.ts`.
- Test: `services/api/tests/ml/test_snapshot_refresh.py` (21 regression cases), `apps/web/tests/unit/forecast-helpers.test.mjs`, `apps/web/tests/e2e/forecast19_harness.py`, `forecast19-browser.mjs`.
- Danh sách file chính xác và hash source trước sửa: [code_changes.json](../evidence/forecast_19/code_changes.json), [source_before.json](../evidence/forecast_19/source_before.json).
- Đã chạy: `pytest services/api/tests/ml ...`, `pytest services/api/tests/ml/test_snapshot_refresh.py`, `.\scripts\check.ps1 -EnvFile .env.auth.local`, CLI train `--active-snapshot --calendar-pack ... --models-dir tmp/forecast19-run` rồi `--models-dir data/models`, `node apps/web/tests/e2e/forecast19-browser.mjs` và `--resume-after-timeout`, `npm.cmd run lint`; API smoke + read-only DB/hash audit. Log full gate là bằng chứng gốc, không suy từ handover cũ.

Chi tiết: [FORECAST_19_RESULTS.json](../evidence/FORECAST_19_RESULTS.json), [evaluation_report.md](../evidence/forecast_19/evaluation_report.md), [tiến độ](../progress/FORECAST-19.md).
