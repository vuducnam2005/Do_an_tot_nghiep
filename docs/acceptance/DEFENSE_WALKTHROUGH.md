# Kịch Bản Trình Bày & Bảo Vệ Đồ Án (10–15 Phút) — Bán Lẻ Thông Minh

> **Tên đề tài:** *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.”*  
> **Tên sản phẩm hiển thị:** **Bán Lẻ Thông Minh** (mã gói kỹ thuật/DB nội bộ giữ ổn định `retail_decision_ai`).  
> **Địa chỉ chạy local ổn định cho buổi bảo vệ:** **`http://127.0.0.1:3000`** (Backend FastAPI nội bộ **`127.0.0.1:8000`**, không phụ thuộc Quick Tunnel tạm thời).  
> **Nguồn dữ liệu hiện hành:** Bộ dữ liệu tổng hợp có cấu trúc `student_retail_v2_1` (`DEMO_SYNTHETIC_DATA`) — **730 ngày liên tục `24/11/2024 – 23/11/2026`** (**41.136 đơn hàng duy nhất**, **126.465 dòng giao dịch**, **181.756 đơn vị bán**, **4.618.756.400 ₫**; 30 ngày gần nhất `25/10/2026 – 23/11/2026`: **206.799.600 ₫**, **1.863 đơn**, **8.276 đơn vị bán**).

---

## 1. Chuẩn Bị Trước Khi Vào Phòng Bảo Vệ (2 Phút)

1. Khởi chạy cặp dịch vụ **Production Local ổn định** (không mở Quick Tunnel tạm, tuyệt đối không ảnh hưởng cổng `20128` của gateway AI cục bộ):
   ```powershell
   .\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly
   ```
   Xác minh:
   - `http://127.0.0.1:8000/health/ready` trả `200 OK` (`4/4` thành phần sẵn sàng)
   - `http://127.0.0.1:3000/login` trả `200 OK`
   - Nếu trình diễn **Trợ lý phân tích** (`/assistant`): kiểm tra gateway cục bộ `http://localhost:20128/v1/models` trả `200 OK` và trạng thái trợ lý hiển thị **Sẵn sàng**.
2. Chuẩn bị sẵn 1 tệp CSV mẫu nhỏ (1–2 dòng đúng chuẩn `order_id,order_date,product_id,...`) nếu hội đồng muốn xem quy trình kiểm tra 2 bước trên màn hình **Dữ liệu bán hàng** (chỉ bấm *Xem trước kiểm tra*, không cần ghi dữ liệu thử vào DB chính khi đang trình bày).
3. Mở sẵn trình duyệt ở `http://127.0.0.1:3000/login`, đảm bảo không mở tệp `.env*` hay mật khẩu lên màn hình chiếu.

---

## 2. Lộ Trình Demo Trực Tiếp Theo Luồng Trọng Tâm (12 Phút)

> **Luồng sản phẩm xuyên suốt:** *Nhập dữ liệu → Kiểm tra/chuẩn hóa → Phân tích → Dự báo → Đề xuất quyết định → Giải thích bằng AI → Xuất báo cáo.*

### Phút 0:00 – 1:30 | Bài toán, Kiến trúc & Đăng nhập xác thực (`/login`)
- **Giới thiệu ngắn:** **Bán Lẻ Thông Minh** biến dữ liệu bán hàng thành chỉ số dễ hiểu, dự báo được kiểm chứng và đề xuất có căn cứ theo kiến trúc **Modular Monolith** (Next.js App Router BFF + một Backend Python/FastAPI `/api/v1` + PostgreSQL 18 vận hành + Lightweight Medallion Lakehouse `DuckDB/Parquet` phân tích + Scikit-learn ML + Trợ lý AI có dẫn chứng).
- **Thao tác:** Đăng nhập tại `/login`. Nhấn mạnh cookie phiên lưu dạng `HttpOnly` tại tầng BFF, mật khẩu băm `Argon2id`, thanh điều hướng thu gọn còn **6 nhóm nghiệp vụ** (`13` mục cho quản trị / `7` mục cho người xem).

### Phút 1:30 – 3:00 | Tổng quan điều hành (`/dashboard`)
- **Mặc định 30 ngày dữ liệu gần nhất (`25/10/2026 – 23/11/2026`):**
  - **Tổng doanh thu:** **206.799.600 ₫** · **Số đơn hàng:** **1.863** · **Số lượng đã bán:** **8.276**
  - Biểu đồ xu hướng nối liền chuỗi thực tế 30 ngày chốt gần nhất với đường **`Dự báo cho 24–30/11/2026`** kèm vùng dao động tham khảo `80%`.
  - Bảng **Sản phẩm bán chạy**, **Cơ cấu danh mục** và khối **Việc cần xử lý & Tín hiệu dự báo** hiển thị đồng nhất theo đúng kỳ 30 ngày.
- **Chuyển nhanh sang `Toàn bộ` (730 ngày `24/11/2024 – 23/11/2026`)** trong bộ chọn khoảng thời gian để hội đồng thấy bức tranh toàn kỳ: **4.618.756.400 ₫**, **41.136 đơn duy nhất**, **181.756 đơn vị bán**, `Gạo thơm túi 5kg` dẫn đầu (`285.627.400 ₫`).

### Phút 3:00 – 4:30 | Nhập liệu 2 bước (`/sales`), Chất lượng dữ liệu (`/data-quality`) & Sản phẩm (`/products`)
- **Mở `/sales`:** Trình bày wizard nhập CSV/Excel 2 bước (*Xem trước kiểm tra lỗi + phát hiện trùng/xung đột → Xác nhận ghi nguyên đơn + worker nền cập nhật tầng phân tích tự động*).
- **Mở `/data-quality`:** Giải thích cơ chế tách lớp `Bronze → Silver → Gold`: bản ghi lỗi được cách ly riêng chứ không âm thầm xóa hay sửa tệp gốc; bộ `student_retail_v2_1` đạt **0** bản ghi lỗi, **730 ngày** liên tục không khuyết ngày.
- **Mở `/products`:** Chỉ **120 sản phẩm** (`114` đang bán, `6` ngừng bán) và **4.039 đơn vị tồn** tách rõ theo **3 địa điểm** (`Kho trung tâm: 2.311`, `An Bình: 873`, `Bình Minh: 855`), bảo toàn nhật ký điều chỉnh tồn kho bất biến.

### Phút 4:30 – 6:00 | Phân tích đa chiều (`/analytics`)
- **Thao tác:** Lọc nhanh danh mục **`Đồ uống`** → bấm **Áp dụng**, chỉ ra doanh thu (`231.401.500 ₫`), số đơn (`14.241`), phân rã biến động kỳ và phân nhóm ABC/XYZ cập nhật đồng nhất theo `Semantic Metric Engine`; sau đó bấm **Đặt lại**.

### Phút 6:00 – 8:00 | Dự báo có kiểm chứng (`/forecasting`) & Hỗ trợ quyết định (`/decisions`)
- **Mở `/forecasting`:**
  - Màn hình chính hiển thị ngôn ngữ dễ hiểu cho người kinh doanh: trạng thái **Đã kiểm chứng**, mốc **Dữ liệu chốt đến: `23/11/2026`**, và **`Dự báo cho 24–30/11/2026` = `45.388.931 ₫`** (bình quân `6.484.133 ₫/ngày`, cao nhất `28/11/2026`: `6.744.328 ₫`, sai số kiểm chứng đa cửa sổ `14,3%`).
  - Nhấn mạnh: giao diện ghi rõ **`Dự báo cho 24–30/11/2026`** (không nói chung chung "7 ngày tới" gây nhầm với tuần hiện tại) và **không** tự dịch ngày hay sinh dữ liệu giả.
  - Mở phần thu gọn **"Chi tiết phương pháp & kiểm chứng mô hình"** để trình bày với hội đồng: giao thức kiểm chứng lùi 4 cửa sổ (`expanding` / `rolling`), cách ly `embargo = 7 ngày`, bảng đối chứng 5 phương pháp (**Ridge** thắng đa cửa sổ CV WAPE `14,31%` vs `Moving Average` `17,23%` và `Naive` `20,80%`; trên tập Holdout Test cuối kỳ 14 gốc `Moving Average` đạt `11,50%` so với `Ridge` `11,83%` — giữ nguyên đánh giá trung thực), độ phủ thực nghiệm Split-Conformal `85,71%`.
- **Mở `/decisions`:** Trình bày không gian hợp nhất gồm đề xuất hành động, cảnh báo tồn/doanh thu (`114` mặt hàng đang bán, loại đúng `6` sản phẩm ngừng bán), **Biến động bất thường** (`tab=anomalies`) và **Hộp thư cảnh báo** (`tab=inbox`); nhấn mạnh quy tắc trung thực hiển thị **Chưa đủ thông tin để đề xuất** số lượng đặt mua khi thiếu tồn kho an toàn/thời gian giao hàng xác nhận.

### Phút 8:00 – 10:00 | Trợ lý phân tích có dẫn chứng (`/assistant`)
- **Thao tác:** Đặt 1–2 câu hỏi nghiệp vụ nối tiếp (ví dụ: *"Doanh thu tổng kỳ và nhóm sản phẩm dẫn đầu hiện tại là bao nhiêu?"*, sau đó hỏi nối tiếp về dự báo `24–30/11/2026`).
- **Điểm nhấn kỹ thuật:** Trợ lý không tự đoán hay chạy SQL tùy ý; Backend gọi các công cụ đọc được cấp quyền theo RBAC/ABAC để lập sổ dẫn chứng (`[C1]`, `[C2]`...) rồi **hậu kiểm số học tất định** (`verifier.py`) trước khi hiển thị trạng thái **Số liệu khớp nguồn đối chiếu (`VERIFIED_GROUNDED`)** — nếu mô hình sinh lệch số sẽ tự chặn (`NUMERIC_MISMATCH_BLOCKED`).

### Phút 10:00 – 11:30 | Xuất báo cáo & In ấn (`/reports`)
- **Thao tác:** Chỉ đủ dải chọn loại báo cáo hiển thị trọn vẹn (kể cả **Tồn kho hiện tại**, **Dự báo doanh thu 7 ngày**), không lộ mã nội bộ `snap_...` ở tiêu đề xem trước.
- Bấm **Tải Excel (.xlsx)** hoặc **Tải CSV** (UTF-8 BOM mở chuẩn trên Excel, trung hòa công thức `=`, `+`, `-`, `@`, khóa `snapshot_token` chống lệch dữ liệu trả `409` nếu dữ liệu nguồn vừa thay đổi).
- Mô tả nhanh nút **In / Lưu PDF** (khổ A4 ngang, tự lặp tiêu đề bảng đa trang) và mục **Tóm tắt nhanh** chỉ chạy khi người dùng chủ động bấm nút.

### Phút 11:30 – 12:00 | Phân quyền & Quản trị (`/settings`)
- **Mở `/settings`:** Điểm qua 4 vai trò (`Quản trị viên`, `Quản lý`, `Phân tích viên`, `Người xem`), quản lý phiên đăng nhập và bảo vệ quản trị viên cuối cùng.

---

## 3. Bộ Câu Hỏi Phản Biện Thường Gặp & Gợi Ý Trả Lời

1. **Dữ liệu đồ án lấy từ đâu? Có phải dữ liệu doanh nghiệp thật không?**
   - *Trả lời:* Đây là **dữ liệu tổng hợp có cấu trúc** (`student_retail_v2_1`, gắn nhãn `DEMO_SYNTHETIC_DATA` trong PostgreSQL, manifest Lakehouse, API có cấu trúc, ngữ cảnh AI và tài liệu nghiên cứu) được sinh tất định bởi `generate_student_retail.py`. Giao diện người dùng cuối dùng ngôn ngữ nghiệp vụ trung tính theo yêu cầu thiết kế, nhưng hệ thống tuyệt đối không tự nhận là dữ liệu doanh nghiệp thật và đã tách sẵn `source_namespace` để nạp dữ liệu doanh nghiệp thật (`REAL_DATA`) khi có.

2. **Vì sao hôm nay là tháng 12/2026 mà dự báo hiển thị `24–30/11/2026`?**
   - *Trả lời:* Chuỗi giao dịch nguồn chốt tại ngày **`23/11/2026`**. Hệ thống tuân thủ nguyên tắc trung thực dữ liệu: **không tự dịch mốc ngày hay bịa thêm bản ghi bán hàng** để làm mới giao diện, mà hiển thị rõ **`Dự báo cho 24–30/11/2026`** (và mốc chốt `23/11/2026`) để người kinh doanh biết chính xác dự báo áp dụng cho chu kỳ nào.

3. **Hệ thống tránh đếm trùng số đơn hàng nhiều sản phẩm như thế nào?**
   - *Trả lời:* Bảng chi tiết lưu từng dòng sản phẩm riêng, nhưng toàn bộ truy vấn chỉ số ở tầng phân tích (`Semantic Metric Engine` / DuckDB) dùng **`COUNT(DISTINCT order_id)`**. Nhờ đó trên `126.465` dòng chi tiết, tổng số đơn toàn hệ thống là chính xác **`41.136` đơn** (và `1.863` đơn trong 30 ngày gần nhất), không bị nhân theo số dòng hàng.

4. **Làm sao đảm bảo mô hình dự báo không bị rò rỉ dữ liệu tương lai (data leakage)?**
   - *Trả lời:* Toàn bộ đặc trưng trễ (`lag`) chỉ tính từ các ngày `<= T`; chuẩn hóa đặc trưng (`StandardScaler`) chỉ `fit` trên tập huấn luyện từng cửa sổ; kiểm chứng thời gian áp dụng **khoảng cách chặn nhãn đích `embargo = H` ngày** (`7/14/30` ngày) giữa tập huấn luyện và tập đánh giá trên cả 4 cửa sổ mở rộng (`expanding`) và trượt (`rolling`); đồng thời mọi thay đổi ở Gold snapshot đều kích hoạt kiểm tra `data_fingerprint` và khóa dự báo cũ bằng trạng thái `SOURCE_MISMATCH`.

5. **Vì sao tổng dự báo 7 ngày trên `/forecasting` là `45.388.931 ₫` (CV WAPE `14,31%`), còn mẫu báo cáo `revenue_forecast_7d` hiển thị `44.407.062 ₫`? Và vì sao chọn `Ridge` khi trên Holdout Test ngắn `Moving Average` đạt `11,50%`?**
   - *Trả lời:*
     - Màn hình `/forecasting` và `/dashboard` đọc **bộ dự báo đa phạm vi phiên bản v2 (`suite_20261125`, giao thức `target-aware-h7-multifold-v2`, `668` dev origins)**, cho tổng dự kiến `24–30/11/2026` là **`45.388.931 ₫`**; trong khi mẫu báo cáo `revenue_forecast_7d` đang giữ tương thích với **bản tổng toàn hệ thống v1 (`model_ridge_20261123`, `target-aware-h7-v1`, `647` train origins)** cho `44.407.062 ₫` (chênh lệch ~2,2% do kích thước tập phát triển và siêu tham số chọn theo 4-fold CV).
     - Việc chọn **`Ridge`** hoàn toàn tuân thủ kỷ luật thực nghiệm: trên kiểm chứng lùi 4 cửa sổ (`392` ô đánh giá), `Ridge` thắng rõ rệt cả ở cửa sổ mở rộng (`14,31%` vs `Moving Average` `17,23%`, giảm `31,2%` MAE so với `Naive`) lẫn cửa sổ trượt (`14,06%` vs `17,23%`). Trên tập **Holdout Test cuối kỳ** ngắn (`14` gốc, `04–23/11/2026`), `Moving Average` (`11,50%`) thấp hơn `Ridge` (`11,83%` ở v2 / `12,04%` ở v1). Hệ thống **không nhìn tập Test để đổi mô hình sau kiểm định** (tránh *test-set peeking*) và công khai trọn vẹn bảng đối chứng trong mục *"Chi tiết phương pháp & kiểm chứng mô hình"*.

6. **Nếu dữ liệu bán hàng hoặc tồn kho vừa thay đổi trong lúc người quản lý đang mở báo cáo để xuất tệp thì sao?**
   - *Trả lời:* Mỗi lần xem trước trả về `snapshot_token` gắn với phiên bản Gold hoặc trạng thái tồn kho hiện hành. Khi tải `.xlsx`/`.csv`, Backend kiểm tra lại `expected_snapshot_token`; nếu dữ liệu nguồn vừa thay đổi, API từ chối fail-closed với mã `409` để người dùng bấm *Tải lại bản xem trước* trước khi xuất.

7. **Trợ lý AI (Gemini) có tự bịa số liệu hay làm rò dữ liệu nhạy cảm lên đám mây không? Mức bảo đảm thực tế tới đâu?**
   - *Trả lời:* Cần tách rõ **2 luồng AI** trong mã nguồn hiện tại để phản ánh trung thực mức bảo đảm:
     - **Luồng Trợ lý đối thoại (`/assistant` → `POST /api/v1/ai/chat` & `/conversations/{id}/messages`):**
       1. *Chặn trước sinh (`evaluate_pre_generation_abstain`):* tự động từ chối yêu cầu chạy SQL/code, truy xuất bí mật/PII, hoặc hỏi miền không có dữ liệu.
       2. *Tra cứu có dẫn chứng (`AllowlistedToolExecutor` + `EvidenceLedger`):* Backend chỉ gọi tối đa 11 công cụ đọc đã allowlist theo đúng quyền RBAC/ABAC của người dùng để tạo sổ dẫn chứng số liệu (`[C1]`, `[C2]`...) và trích dẫn tri thức (`[T1]`...); **không gửi giao dịch thô, chuỗi kết nối DB, mật khẩu hay API key**.
       3. *Hậu kiểm số học tất định (`verify_grounded_assistant_output` trong `services/api/app/ai/verifier.py`):* tách mọi con số kinh doanh (tiền tệ, phần trăm, số đếm kèm đơn vị hoặc `>= 100`) trong câu trả lời và đối chiếu khớp với `EvidenceLedger` (dung sai `±0,2` điểm % cho tỷ lệ, `max(1, 0,2%)` cho tiền/đếm). Khớp toàn bộ mới gắn **`VERIFIED_GROUNDED`** (*"Số liệu khớp nguồn đối chiếu"*); phát hiện bất kỳ con số lệch nguồn sẽ **chặn tự động (`NUMERIC_MISMATCH_BLOCKED`)** và trả thông báo an toàn kèm bảng dẫn chứng gốc; câu trả lời thuần định tính gắn `PARTIAL_UNVERIFIED`.
       4. *Giới hạn thực tế của `VERIFIED_GROUNDED`:* cơ chế này kiểm chứng tính nhất quán **số học** của các con số trích xuất so với sổ dẫn chứng, **không** đảm bảo tính đúng tuyệt đối của nhận định định tính hay suy luận nhân quả, và miễn trừ các số nguyên nhỏ `< 100` không kèm đơn vị, ngày tháng hoặc quy cách bao bì (`120g`, `250ml`, `5kg`).
     - **Luồng Tóm tắt nhanh 1 lượt trên trang Báo cáo (`POST /api/v1/ai/insights` trong `services/api/app/ai/service.py`):**
       - Cũng chỉ gửi JSON tổng hợp của bảng báo cáo đang xem (không gửi giao dịch thô/bí mật) và chỉ chạy khi người dùng bấm nút; tuy nhiên hiện mới hậu kiểm cơ bản bằng `validate_provider_answer()` (không rỗng, `<= 6.000` ký tự), **chưa** đi qua bộ đối chiếu số học `verifier.py` (`UNVERIFIED_LLM_OUTPUT`), nên luôn hiển thị ghi chú tham khảo ngay dưới bảng số liệu gốc.

8. **Tại sao ở Hỗ trợ quyết định có dòng "Chưa đủ thông tin để đề xuất" cho số lượng đặt hàng?**
   - *Trả lời:* Đề xuất số lượng đặt mua đáng tin cậy đòi hỏi **tồn kho an toàn (`safety_stock`)** và **thời gian giao hàng (`lead_time`)** được doanh nghiệp xác nhận. Khi thiếu đầu vào này, hệ thống tính trung thực *số ngày ước tính đủ bán* nhưng không tự bịa số lượng cần nhập.
