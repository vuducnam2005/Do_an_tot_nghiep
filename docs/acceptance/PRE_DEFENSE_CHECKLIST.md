# Checklist Kiểm Tra Trước Khi Trình Bày Đồ Án — Bán Lẻ Thông Minh

> Đọc và soát nhanh trước giờ bảo vệ **5–10 phút** trên máy trình chiếu. Mục tiêu: đường chạy **local production ổn định** tại `http://127.0.0.1:3000`, không phụ thuộc Quick Tunnel tạm thời.

---

## 1. Kiểm Tra Hạ Tầng & Dịch Vụ Cục Bộ

- [ ] PostgreSQL 18 native đang chạy (cổng `5433`) và file cấu hình cục bộ `.env.auth.local` sẵn sàng (**tuyệt đối không mở file `.env*` lên màn hình chiếu**).
- [ ] Khởi chạy bản **Production Local ổn định** bằng lệnh chuẩn (tự thay an toàn đúng tiến trình dự án trên cổng `3000`/`8000`, không đụng cổng `20128` của `9router` hay ứng dụng khác):
  ```powershell
  .\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly
  ```
- [ ] Kiểm tra nhanh:
  - `http://127.0.0.1:8000/health/ready` trả `200 OK`
  - `http://127.0.0.1:3000/login` trả `200 OK` (cố định cổng `3000`, không dùng `3001`/`3002`)
- [ ] Nếu minh họa **Trợ lý phân tích** (`/assistant`): xác nhận dịch vụ AI cục bộ `http://localhost:20128/v1/models` trả `200 OK` và trạng thái trợ lý hiển thị **Sẵn sàng**. Nếu mất mạng hoặc gateway AI tạm dừng, vẫn trình bày trọn vẹn luồng dữ liệu, phân tích, dự báo, quyết định và báo cáo độc lập với AI.

---

## 2. Kiểm Tra Dữ Liệu & Số Liệu Khớp Nhau

- [ ] Đăng nhập `admin` tại `http://127.0.0.1:3000/login` vào `/dashboard`, xác nhận:
  - Thanh điều hướng hiển thị thương hiệu **Bán Lẻ Thông Minh** với **6 nhóm nghiệp vụ** gọn gàng.
  - Mặc định mở **30 ngày dữ liệu gần nhất (`25/10/2026 – 23/11/2026`)**:
    - **Tổng doanh thu:** `206.799.600 ₫`
    - **Số đơn hàng:** `1.863`
    - **Số lượng đã bán:** `8.276`
    - Biểu đồ xu hướng nối liền đường **`Dự báo cho 24–30/11/2026`**, không có mô tả KPI bị cắt chữ `...`.
  - Thử chuyển nhanh sang **Toàn bộ** (`24/11/2024 – 23/11/2026`, `730` ngày) → khớp `4.618.756.400 ₫`, `41.136` đơn, `181.756` sản lượng; chuyển lại **30 ngày** trước khi bắt đầu trình bày.
- [ ] Mở `/products`, kiểm tra **120 sản phẩm** (`114` đang bán, `6` ngừng bán) và **4.039** tồn kho (`Kho trung tâm`: `2.311`, `An Bình`: `873`, `Bình Minh`: `855`).
- [ ] Mở `/forecasting`, kiểm tra:
  - Màn hình chính hiển thị rõ **Dữ liệu chốt đến: `23/11/2026`**, **`Dự báo cho 24–30/11/2026` = `45.388.931 ₫`**, sai số kiểm chứng `14,3%`, không còn cụm "7 ngày tới" hay thuật ngữ kỹ thuật rối mắt ở màn hình chính.
  - Bấm mở thử mục **"Chi tiết phương pháp & kiểm chứng mô hình"** để xác nhận bảng đối chứng 5 phương pháp hoạt động tốt khi hội đồng hỏi sâu.
- [ ] Mở `/reports`, kiểm tra:
  - Toàn bộ nút loại báo cáo hiển thị trọn vẹn không bị khuất (kể cả **Tồn kho hiện tại**, **Dự báo doanh thu 7 ngày**).
  - Không xuất hiện mã kỹ thuật `snap_...` ở phần xem trước.
  - Có thể giữ sẵn 1 tệp `.xlsx` / `.csv` vừa tải để mở nhanh trên Excel nếu cần.
- [ ] Mở `/assistant`, thử 1 câu hỏi ngắn kiểm tra trả về trạng thái **Số liệu khớp nguồn đối chiếu (`VERIFIED_GROUNDED`)** kèm dẫn chứng `[C1]`.

---

## 3. Lưu Ý Phản Biện & Trung Thực Khoa Học

- [ ] Nêu rõ nguồn dữ liệu là **dữ liệu tổng hợp có cấu trúc** (`DEMO_SYNTHETIC_DATA`), không nhận là dữ liệu doanh nghiệp thật.
- [ ] Giải thích rõ lý do giữ mốc `24–30/11/2026` theo ngày chốt dữ liệu `23/11/2026` (không tự dịch ngày hay sinh dữ liệu mới).
- [ ] Giải thích chính xác sự khác nhau giữa **Trợ lý đối thoại `/assistant`** (có `EvidenceLedger` + bộ hậu kiểm số học `verifier.py` → `VERIFIED_GROUNDED` / `NUMERIC_MISMATCH_BLOCKED`, chỉ bảo đảm khớp số học trích xuất, không đảm bảo suy luận định tính) và **Tóm tắt nhanh 1 lượt trên `/reports`** (`POST /api/v1/ai/insights`, hậu kiểm cơ bản `UNVERIFIED_LLM_OUTPUT`).
- [ ] Mở sẵn [DEFENSE_WALKTHROUGH.md](DEFENSE_WALKTHROUGH.md), [RESEARCH_LIMITATIONS.md](RESEARCH_LIMITATIONS.md) và [THESIS_SYSTEM_DIAGRAMS.md](../THESIS_SYSTEM_DIAGRAMS.md) ở cửa sổ phụ để đối chiếu câu hỏi hội đồng.
