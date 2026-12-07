# Workflow: Model Release Check (Kiểm Tra Điều Kiện Release Mô Hình AI)

> Quy trình kiểm soát chất lượng MLOps trước khi đưa mô hình dự báo vào phục vụ Dashboard.

## 1. Mục tiêu & Phạm vi
- Xác minh mô hình AI đáp ứng đầy đủ tiêu chuẩn khoa học và kỹ thuật trước khi hiển thị cho người dùng cuối.
- Ngăn chặn việc release mô hình kém hơn Baseline hoặc mô hình bị lỗi checksum.

## 2. Tiêu chuẩn nghiệm thu (Quality Gates)
1. **Quality Gate 1 — Dữ liệu & Readiness:**
   - Dữ liệu huấn luyện đạt ngưỡng `SplitConfig` (mặc định $\ge 93$ ngày liên tục / 73 origins), vượt qua kiểm tra Silver (tiền tệ VND, tách đơn hủy/trùng, không tự fill 0 ngày thiếu quan sát).
   - Phân loại dữ liệu được ghi nhận minh bạch (`DEMO_SYNTHETIC_DATA` hoặc `REAL_DATA`).
2. **Quality Gate 2 — Không rò rỉ dữ liệu theo ngày nhãn (No Target-Date Leakage):**
   - Đảm bảo `max(target_dates tập trước) < min(origin_dates tập sau)` qua embargo `H=7` tại Train|Val, Val|Cal, Cal|Test.
   - Mọi biến lag (`lag_1..lag_7`, `lag_14`) và rolling window chỉ dùng dữ liệu $\le T$.
3. **Quality Gate 3 — Chọn trên Validation & Đối chứng trung thực:**
   - Chọn model dựa trên Validation (kể cả baseline nếu tốt hơn); Test chỉ đánh giá cuối cùng.
   - Nếu baseline tốt hơn ML trên Test hoặc cải thiện $\le 0$, báo cáo trung thực thay vì ép ML thắng.
4. **Quality Gate 4 — Hiệu chuẩn khoảng dự báo & Toàn vẹn Artifact:**
   - Khoảng dự báo phải hiệu chuẩn trên tập Calibration riêng (`CALIBRATED`) kèm `empirical_coverage` thực đo trên Test; nếu thiếu calibration thì đặt `UNAVAILABLE`, không dùng residual tập Train.
   - Mã băm SHA-256 của `.joblib` khớp metadata; có `protocol_version: "target-aware-h7-v1"`.
5. **Quality Gate 5 — Giao diện Web:**
   - Trang `/forecasting` phân biệt `NOT_TRAINED`, `INSUFFICIENT_DATA`, `LEGACY_UNVERIFIED`, `503`, mất kết nối và trạng thái `CALIBRATED`; hiển thị `Không xác định` khi `WAPE = null`; không có lỗi console và không tràn ngang ở `375x812`, `768x1024`, `1440x900`.

## 3. Checklist hoàn thành (Definition of Done)
- [ ] Vượt qua toàn bộ 5 Quality Gates nêu trên.
- [ ] Chạy `powershell -ExecutionPolicy Bypass -File .\scripts\check.ps1` đạt PASS tất cả các bước.
