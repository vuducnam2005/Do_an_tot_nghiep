# Gate review và tích hợp

Ngày 2026-11-22. Checklist dùng cho các bàn giao sắp tới; không phải kết quả tất cả gate đã pass.

## Gate 1 — Phạm vi và khả năng truy vết

- [ ] Base commit/snapshot khớp, không drift ngoài phạm vi; file untracked cũng được review.
- [ ] Yêu cầu, ownership, contract, DoD rõ; không thêm Backend/framework/dependency không cần thiết.
- [ ] Không có secret, binary model, venv, logs, build artifacts trong patch chuẩn bị commit.

## Gate 2 — Chức năng và dữ liệu

- [ ] Nghiệp vụ/KPI đúng phạm vi; nguồn REAL/DEMO/EXTERNAL và đơn vị tiền tệ rõ ràng.
- [ ] Hủy/hoàn/duplicate/currency theo quy tắc đã công bố; không mất rejected records/lineage.
- [ ] API version/schema/query validation/error khớp consumer, lỗi không lộ path/stack/validation input.
- [ ] Pipeline/training không nằm trong HTTP; failure staging giữ dữ liệu đang dùng.
- [ ] Không suy ra tồn kho/lợi nhuận/nguyên nhân từ dữ liệu không có.

## Gate 3 — ML khi có thay đổi liên quan

- [ ] Feature tại T chỉ dùng quan sát <=T; scaler/imputer fit train.
- [ ] Với H=7, nhãn cuối train không nằm sau thời điểm có thể fit tại validation origin; nhãn validation đã biết khi chọn model trước test origin. Embargo và mô hình đánh giá fixed-origin/rolling-origin được viết rõ.
- [ ] Seasonal Naive thực sự lấy 7 giá trị tuần trước; baseline có thể thắng và được báo trung thực.
- [ ] Chọn model bằng validation; test chỉ đánh giá, không tune hoặc chọn lại bằng test.
- [ ] MAE/RMSE/WAPE/MAPE đúng cả actual=0; trường hợp không xác định không trình bày thành sai số 0.
- [ ] Readiness kiểm tra đủ mẫu sau lag/horizon/embargo/split, phân biệt missing-day với zero-sales.
- [ ] Khoảng dự báo có phương pháp calibration/coverage đúng; không khẳng định 80% đã kiểm chứng từ residual tập fit.
- [ ] Cache/metadata/artifact/model id/checksum nhất quán; checksum không thay thế nguồn artifact đáng tin cậy cho joblib.

## Gate 4 — UI và kiểm thử

- [ ] Tiếng Việt, design tokens, currency thực, phân biệt actual/forecast/synthetic và nguồn benchmark.
- [ ] Loading/Empty/Unavailable/Error/Retry theo contract; không fake nút hoặc fake KPI.
- [ ] Lint/typecheck/build chạy sau lần sửa cuối; pytest đủ regression, không skip/hạ chuẩn.
- [ ] Test không cần model/Gold cache cá nhân; fixtures dùng tmp_path, CI từ môi trường sạch có thể chạy.
- [ ] Browser với API thật: desktop/tablet/mobile, không overflow; keyboard/focus và retry hoạt động.
- [ ] Mocks/fault injection được gắn nhãn; expected network errors tách khỏi lỗi ngoài dự kiến.

## Gate 5 — Quyết định

- [ ] Codex review và chạy lại kiểm tra liên quan; ghi APPROVED / APPROVED_WITH_NOTES / CHANGES_REQUESTED / BLOCKED.
- [ ] Tài liệu gốc và status phản ánh giới hạn, không dùng test shape thay bằng chứng khoa học.
- [ ] Người dùng duyệt kết quả tích hợp cụ thể; push/merge/production/data deletion cần quyền riêng như yêu cầu gốc.
- [ ] Tích hợp đúng patch, kiểm tra lại sau tích hợp, mới CLOSED; lưu command evidence và known limitations.
