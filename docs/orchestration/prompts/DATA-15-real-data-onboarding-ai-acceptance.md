# DATA-15 — Tiếp nhận dữ liệu bán hàng thực tế và nghiệm thu AI end-to-end

## A. Metadata

- Task **DATA-15**, priority **P1**, ngày **2026-11-23**, giao một agent duy nhất, làm M0–M6.
- Nền tảng đã có: Auth PostgreSQL thật, Sales-11, Gemini live gateway và UI-14. Đọc các handover/evidence mới nhất trước khi sửa.
- Người dùng xem tại `http://127.0.0.1:3000`; API nội bộ `127.0.0.1:8000`; PostgreSQL `5433`.
- Không tự gán `USER_APPROVED`, không commit/push/deploy.

## B. Mục tiêu

Đưa một file CSV bán hàng do người dùng cung cấp vào hệ thống theo quy trình an toàn:

`Chọn tệp → kiểm tra → xem trước → xác nhận → lưu giao dịch → cập nhật báo cáo → hỏi Trợ lý phân tích`.

Sau khi người dùng nạp dữ liệu, Dashboard, Sales, Analytics và Assistant phải đọc cùng một phiên dữ liệu. AI phải trả lời dựa trên dữ liệu vừa được cập nhật, không còn dùng snapshot cũ.

## C. Quy tắc dữ liệu bắt buộc

- Không tự tạo dữ liệu doanh nghiệp, không biến dữ liệu mẫu thành dữ liệu thực tế.
- Chỉ gắn `REAL_DATA` khi người dùng xác nhận nguồn và agent ghi rõ người xác nhận/thời điểm trong provenance.
- Nếu người dùng chưa cung cấp file thật, hoàn thiện code/test bằng fixture cô lập và ghi `PENDING_USER_ACTION`; không báo đã nghiệm thu dữ liệu thật.
- Giữ raw file bất biến, checksum, thời gian nhập, nguồn, người xác nhận và lịch sử batch.
- File lỗi/conflict không được nhập một phần; bản ghi lỗi phải hiển thị dễ hiểu bằng tiếng Việt.
- Không mất dữ liệu cũ, không nhân đôi khi nhập lại, không overwrite đơn đã có.
- Không gửi raw CSV, dòng hóa đơn, thông tin cá nhân, đường dẫn máy hoặc secret tới Gemini.

## D. Phạm vi

- Hoàn thiện onboarding tại `/sales` nếu còn thiếu: chọn nguồn, xác nhận nguồn, preview, lỗi, import history và retry thật.
- Kiểm tra Gold snapshot sau import và bảo đảm toàn bộ Dashboard/Analytics/Assistant dùng cùng phiên dữ liệu.
- Hiển thị UI bằng tiếng Việt đời thường theo UI-14; không đưa API, Backend, model, DuckDB, Parquet, mã batch hoặc classification lên giao diện.
- Thêm một trạng thái rõ ràng cho “đã lưu giao dịch” và “đã cập nhật báo cáo”, không dùng toast giả.
- Kiểm chứng live AI sau khi import bằng account kiểm thử riêng; không đổi admin/password để test.

## E. Ngoài phạm vi

Không làm POS, sửa/xóa đơn thủ công, kho, giá vốn, VAT, Mobile, RBAC mới, forecasting retrain, recommendation tự động, Gemini tool-calling hoặc microservice.

## F. M0–M6

### M0 — Baseline và kiểm tra nguồn

Đọc `AGENTS.md`, handover AUTH-QA-10, SALES-11, AI-12, UI-14; kiểm tra git/diff/runtime/DB counts và hash 26 file dữ liệu/model. Không đọc/in secret. Xác định file thật người dùng đã đặt ở đâu; nếu chưa có, ghi blocker cụ thể và tiếp tục phần code độc lập.

### M1 — Chốt provenance và contract

Ghi rõ trong `docs/DATA_DICTIONARY.md`, `docs/UNCONFIRMED_REQUIREMENTS.md` và tài liệu import: cột bắt buộc, currency, date, quantity, unit price, namespace nguồn, người xác nhận, classification. Không tự suy diễn quy tắc kế toán.

### M2 — Preview/confirm thật

Kiểm tra encoding, header, giới hạn file, dữ liệu thiếu/sai/trùng/conflict; hiển thị lỗi theo dòng bằng câu dễ hiểu. Preview không ghi order. Confirm chỉ nhận preview ID hợp lệ, chống double-click/concurrent/retry.

### M3 — Commit và publish

Lưu PostgreSQL trong transaction all-or-nothing. Worker bền vững cập nhật Gold snapshot versioned và pointer nguyên tử. Nếu publish lỗi, giữ Gold cũ, giữ giao dịch mới và cho retry; không fallback im lặng sang dữ liệu cũ.

### M4 — Đồng bộ các màn hình

Kiểm tra `/sales`, `/dashboard`, `/analytics`, `/data-quality`, `/assistant`. Tất cả phải đọc cùng snapshot mới. UI chỉ dùng ngôn ngữ đời thường, không render thông tin kỹ thuật. Dữ liệu rỗng/lỗi/loading phải có trạng thái thật.

### M5 — Nghiệm thu AI live

Sau khi import thành công, gọi `POST /api/v1/ai/insights` tối đa 3 lần qua UI/API canonical. Kiểm tra `grounded_metrics` khớp dữ liệu mới, câu trả lời không chứa số liệu ngoài context, không gửi raw transaction/PII/secret. Ghi status/latency/error đã lọc, không lưu key hoặc raw response nhạy cảm.

### M6 — Kiểm thử và bàn giao

Chạy sau lần sửa cuối:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Chạy Playwright thật tại 1440×900, 768×1024, 375×812: import file, preview, lỗi, confirm, theo dõi publish, mở Dashboard, hỏi Assistant, logout/login lại. Cập nhật:

- `docs/orchestration/progress/DATA-15.md`.
- `docs/orchestration/handovers/DATA-15.md`.
- `docs/orchestration/evidence/DATA_15_RESULTS.json`.
- `docs/PROJECT_STATUS.md` và các trạng thái orchestration.

## G. Definition of Done

1. Người dùng có thể nạp file CSV của mình qua `/sales` bằng luồng thật.
2. Dữ liệu hợp lệ được lưu, chống trùng và cập nhật báo cáo bằng một snapshot nhất quán.
3. Lỗi/conflict không ghi một phần và hiển thị dễ hiểu.
4. Dashboard/Analytics/Assistant đọc đúng dữ liệu mới.
5. Gemini live được kiểm chứng sau import hoặc blocker được ghi `PENDING_USER_ACTION` nếu chưa có file thật.
6. UI không lộ technical jargon/chú thích triển khai, giữ nguyên provenance ở tầng kỹ thuật.
7. Full gate, browser E2E và integrity checks đạt sau lần sửa cuối.

**Bắt đầu M0 ngay, cập nhật tiến độ sau từng mốc và luôn để người dùng xem runtime tại cổng 3000.**
