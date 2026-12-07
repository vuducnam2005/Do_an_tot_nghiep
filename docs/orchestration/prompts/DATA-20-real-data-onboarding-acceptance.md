# DATA-20 — Tiếp nhận dữ liệu doanh nghiệp thật và nghiệm thu toàn hệ thống

> **Cập nhật phạm vi 2026-11-24:** Người dùng xác nhận là sinh viên làm đồ án, chưa có dữ liệu doanh nghiệp và muốn tiếp tục bằng dữ liệu tổng hợp có cấu trúc. DATA-20 chỉ dành cho nhánh tiếp nhận nguồn doanh nghiệp trong tương lai, không phải điều kiện bắt buộc để phát triển/nghiệm thu kỹ thuật đồ án hiện tại. Hướng đang chuẩn bị là [DATA-GEN-22](DATA-GEN-22-student-realistic-retail-pack.md); không chạy lại M0 DATA-20 để chặn các phần độc lập.

Bạn là coding agent duy nhất làm việc trong `D:\luufilecode\DoAnTotNghiep`. Thực hiện liên tục M0–M6, cập nhật tiến độ sau từng mốc và chỉ bàn giao khi có bằng chứng thực tế. Đọc `AGENTS.md` và các `AGENTS.md` trong thư mục sửa trước khi làm.

## Bối cảnh

FORECAST-19 đã hoàn tất với snapshot hiện tại và trạng thái `READY_FOR_REVIEW`. Dự báo 7 ngày, màn hình `/forecasting`, `/decisions` và `/assistant` đã đồng bộ. Nguồn hiện tại vẫn là `DEMO_SYNTHETIC_DATA`, nên chưa được coi là dữ liệu doanh nghiệp đã xác nhận.

Mục tiêu task này là tiếp nhận **tệp dữ liệu doanh nghiệp thật do người dùng cung cấp**, kiểm tra an toàn, nhập đúng quy trình, xuất snapshot mới, cập nhật dự báo và nghiệm thu toàn hệ thống.

## Quy tắc bắt buộc

1. Nếu người dùng chưa cung cấp tệp doanh nghiệp thật trong workspace, ghi `PENDING_USER_ACTION` và dừng phần nhập dữ liệu; không dùng lại `retail_synthetic_test_pack`, không tạo số liệu thay thế, không gắn `REAL_DATA` cho dữ liệu tổng hợp.
2. Không đọc, in, ghi log, chụp ảnh hoặc đưa vào prompt/API bất kỳ API key, mật khẩu, DSN, token, cookie hay nội dung `.env` nào. Không commit/push/deploy.
3. Web bàn giao duy nhất `http://127.0.0.1:3000`; FastAPI `127.0.0.1:8000`. Không tự đổi cổng hoặc dừng tiến trình ngoài dự án.
4. Không xóa dữ liệu cũ, reset admin, sửa tồn kho thủ công hoặc ghi đè snapshot đang hoạt động. Mọi lần nhập phải qua preview/confirm, có backup/hash, idempotency và rollback rõ ràng.
5. Chỉ gán `REAL_DATA` khi người dùng xác nhận nguồn là dữ liệu doanh nghiệp thật. Nếu chưa xác nhận, giữ classification hiện tại và ghi rõ blocker.
6. UI phải dùng tiếng Việt đời thường, không hiển thị `demo`, `giả lập`, `synthetic`, `mock`, API, Backend, model, mã lỗi hoặc ghi chú kỹ thuật. Metadata provenance vẫn phải đúng trong API/docs/evidence.

## M0 — Kiểm tra đầu vào

- Kiểm tra `git status`/diff và trạng thái các cổng.
- Tìm tệp người dùng cung cấp; không tự suy đoán tệp nào là dữ liệu thật.
- Lập manifest/hash cục bộ không chứa dữ liệu nhạy cảm; ghi tên tệp, schema, phạm vi ngày, tiền tệ, nguồn và người xác nhận.
- Nếu không có tệp hoặc thiếu xác nhận nguồn, cập nhật progress rồi kết thúc `PENDING_USER_ACTION` với hướng dẫn chính xác cho người dùng.

## M1 — Preview và kiểm tra chất lượng

- Dùng đúng luồng preview hiện có cho Sales, Products và Inventory khi các tệp tương ứng được cung cấp.
- Kiểm tra header, encoding, kiểu ngày, tiền tệ, số lượng/đơn giá, mã sản phẩm, đơn trùng/conflict, giao dịch hủy/hoàn, ngày thiếu, dòng lỗi, tồn âm và dữ liệu nhạy cảm.
- Không sửa âm thầm tệp gốc; dòng lỗi phải được cách ly và có báo cáo.
- Không cho nhập nếu currency/scope/schema không khớp hoặc nguồn có dấu hiệu trộn dữ liệu.

## M2 — Nhập an toàn

- Chỉ commit sau khi người dùng xác nhận preview và nguồn. Dùng transaction/all-or-nothing, idempotency và guard quyền hiện có.
- Giữ nguyên lịch sử đơn hàng, snapshot giá bán, tồn kho và audit log. Không nhập file conflict/invalid vào database ứng dụng.
- Ghi provenance, source namespace, source fingerprint/checksum và người xác nhận vào metadata; không sửa classification để làm đẹp giao diện.

## M3 — Publish snapshot và cập nhật dự báo

- Chạy pipeline publish snapshot mới ngoài HTTP request; không ghi đè Gold đang hoạt động nếu validation thất bại.
- Đối chiếu tổng doanh thu/đơn hàng/sản phẩm giữa dữ liệu đã nhập và snapshot mới.
- Chỉ huấn luyện lại khi đủ ngày liên tục theo `target-aware-h7-v1`; kiểm tra ngày thiếu, leakage, Train/Validation/Calibration/Test, baseline, MAE/RMSE/WAPE và khoảng dự báo.
- Chỉ kích hoạt artifact mới sau khi metadata, checksum, fingerprint, forecast và evaluation cùng nguồn; giữ rollback pointer cũ.
- Nếu dữ liệu chưa đủ, giữ `INSUFFICIENT_DATA`, không tạo forecast giả.

## M4 — Đồng bộ toàn bộ màn hình

- Kiểm tra `/sales`, `/dashboard`, `/analytics`, `/data-quality`, `/products`, `/forecasting`, `/decisions`, `/assistant` dùng cùng snapshot và currency.
- Ẩn forecast khi bộ lọc không cùng phạm vi; không trình bày dự báo tổng thể như dự báo sản phẩm.
- Gemini chỉ nhận context tổng hợp đã kiểm tra, không nhận raw transactions/PII/secret/path; timeout phải hiển thị lỗi thử lại, không fallback giả.
- Giữ RBAC và trạng thái Loading/Empty/Error/Retry, responsive 1440/768/375, keyboard/focus/accessibility.

## M5 — Kiểm thử sau lần sửa cuối

- Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` và ghi exit code/counts thực tế.
- Chạy pytest cho preview/import/provenance/rollback/idempotency, migration và forecast; không skip/hạ chuẩn.
- Chạy browser E2E bằng schema cô lập ở 1440×900, 768×1024, 375×812; kiểm tra viewer/analyst/manager/admin, empty/error/retry, nguồn lệch, không mất dữ liệu và không lộ secret.
- Sau test, đối chiếu hash/counts DB, admin, dữ liệu cũ, snapshot pointer và artifact; dọn fixture/schema tạm.

## M6 — Bàn giao

Cập nhật:

- `docs/orchestration/progress/DATA-20.md`
- `docs/orchestration/handovers/DATA-20.md`
- `docs/orchestration/evidence/DATA_20_RESULTS.json`
- `docs/PROJECT_STATUS.md`, `docs/orchestration/CURRENT_STATE.md`, `docs/orchestration/TASK_BOARD.md`
- data dictionary/assumptions nếu contract thay đổi

Báo cáo rõ: file tạo/sửa, lệnh đã chạy, số liệu trước/sau, kết quả test thực tế, provenance, blocker và URL dùng thử. Chỉ ghi `READY_FOR_REVIEW` khi đã kiểm chứng; nếu chưa có tệp thật ghi `PENDING_USER_ACTION`. Không tự gán `USER_APPROVED`, không commit/push/deploy.

**Bắt đầu M0 ngay; nếu thiếu dữ liệu thật thì dừng đúng tại M0 và báo người dùng cần cung cấp tệp nào.**
