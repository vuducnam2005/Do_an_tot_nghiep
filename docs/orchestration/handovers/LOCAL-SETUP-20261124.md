# Bàn giao thiết lập local — 2026-11-24

- **Trạng thái:** `READY_FOR_REVIEW` cho thiết lập và sử dụng dữ liệu hiện hữu; DATA-20 vẫn chờ tệp doanh nghiệp thật.
- **Giao diện:** http://127.0.0.1:3000/login; FastAPI nội bộ 127.0.0.1:8000, PostgreSQL 5433, gateway 20128.
- **Ủy quyền:** Người dùng trực tiếp cho phép dùng mật khẩu/khóa đã lưu để hoàn tất thiết lập. Secret được dùng cục bộ, không hiển thị hoặc ghi vào bằng chứng.

## Đã thực hiện

Khởi chạy lại Web/API vốn đang tắt, kết nối PostgreSQL thành công và xác nhận DB kiểm thử tách biệt. Giữ nguyên admin, 1.800 đơn hàng, 120 sản phẩm, tổng tồn 8.537, doanh thu 667.340.000 VND. Forecast và Decisions dùng cùng tổng 5.757.997 VND; 72/72 tệp dữ liệu/model khớp manifest DATA-20, không mất tệp.

Giữ bằng chứng timeout của tuyến Gemini cũ và các lượt khảo sát. Đổi duy nhất `GEMINI_MODEL` trong `.env.auth.local` sang `gemini/gemini-3.5-flash-lite` đã được gateway công bố; không đổi key, mật khẩu, DB, snapshot hoặc forecast pointer. Giảm ngân sách output mặc định gateway từ 2048 xuống 600 tokens phù hợp diễn giải ngắn và cùng mức Direct SDK. Giữ nguyên timeout gateway 25s/BFF 30s, URL guard, Bearer, rate limit, một lần thử và fail-closed. Constructor vẫn cho phép override như trước. Lượt browser sau sửa cuối nhận câu trả lời Gemini thật, đúng tổng dự báo và phạm vi nguồn.

## File đã sửa/tạo

- Sửa `services/api/app/ai/providers/gemini.py`, `services/api/tests/ai/test_ai_insights.py`: ngân sách mặc định và kiểm tra request thực của adapter.
- Sửa cấu hình ignored `.env.auth.local`: chỉ đổi model; không chép giá trị secret vào tài liệu.
- Cập nhật `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (ADR-019), trạng thái/điều phối và ghi chú phạm vi của DATA-20.
- Tạo progress/handover LOCAL-SETUP, `evidence/setup_20261124/` với log đã che secret, audit, kết quả từng lượt, báo cáo/ảnh browser. Harness khảo sát dùng bản sao trong `tmp/setup_20261124/`, không ghi đè bằng chứng FORECAST-19.

## Lệnh và kết quả sau lần sửa source cuối

- `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/dev.ps1 -ApiEnvFile .env.auth.local`: khởi chạy canonical bằng cửa sổ ẩn. Khi đổi cấu hình chỉ dừng cây launcher do đợt này tạo, có xác minh identity.
- `.\scripts\check.ps1 -EnvFile .env.auth.local`: exit 0; **196 pytest (0 failed/skipped), 43 Web unit (0 failed/skipped), ESLint, typecheck, Next build 17 routes**.
- Python harness từ `apps/web/tests/e2e/forecast19_harness.py`, bản sao cô lập tại `tmp/setup_20261124/browser_harness.py`; `node tmp/setup_20261124/final-browser-smoke.mjs`: **119/119 PASS**, **1 live Gemini call thành công**, viewport 1440×900/768×1024/375×812 và 4 vai trò.
- Browser kiểm login canonical + bảo vệ endpoint chưa đăng nhập; chín trang đăng nhập dùng schema test riêng; nguồn lệch, lịch chưa xác nhận, outage/retry, loading, tiếng Việt và overflow. Không có console/page/5xx ngoài dự kiến; ảnh Gemini và login đã được xem trực tiếp.
- Audit read-only PostgreSQL/Gold/forecast và SHA-256; health canonical trả 200. Sau cùng dọn schema test/credentials tạm và các tiến trình test, giữ Web/API canonical chạy.

Các lượt timeout trước sửa được giữ trong bằng chứng khảo sát, không tính là PASS và không thay bằng câu trả lời giả. Kết quả sau sửa nằm ở `final_browser/browser_results.json`; log full gate cuối tại `full_gate_output.txt`.

## Giới hạn

- Chưa có CSV doanh nghiệp thật; nguồn vẫn `DEMO_SYNTHETIC_DATA`. Quyền sử dụng secret không phải xác nhận nguồn dữ liệu. DATA-20 chỉ chặn nhánh nhập `REAL_DATA`, không chặn sử dụng/phát triển website.
- Không kiểm tra lại mật khẩu hiện tại của admin live: mật khẩu bootstrap đã được đổi, giữ nguyên account/hash; đăng nhập thật được kiểm chứng bằng bốn tài khoản trong DB test cô lập.
- Hai warnings thư viện khi pytest (AnyIO alias deprecated, joblib dùng logical cores trên Windows); không có test thất bại/skip. Không tắt warnings.
- Dự báo hiện hành vẫn có WAPE Test cao theo FORECAST-19; không cam kết độ chính xác kinh doanh. Câu trả lời AI có giới hạn độ dài và nhà cung cấp vẫn có thể timeout ở lượt khác.
- Không commit/push/deploy hoặc thay cấu hình coding agent toàn cục.

## Sử dụng

Mở http://127.0.0.1:3000/login, đăng nhập bằng tài khoản đang dùng. Khi cần khởi chạy lại từ repository root: `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`. Không cần cung cấp lại key/mật khẩu để tiếp tục phát triển trong phạm vi cấu hình đã có. Chỉ tiếp tục DATA-20 khi có tệp doanh nghiệp thật đã xác nhận.
