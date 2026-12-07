# Giới Hạn Nghiên Cứu, Nguồn Dữ Liệu & Phạm Vi Khoa Học — Bán Lẻ Thông Minh

> Tài liệu tổng hợp trung thực nguồn gốc dữ liệu, giả định nghiệp vụ chưa xác nhận, kết quả và giới hạn phương pháp AI/ML, cùng phạm vi sử dụng hợp lệ của hệ thống **Bán Lẻ Thông Minh** (đồng bộ theo mã nguồn & kiểm chứng ngày **2026-12-07**).

---

## 1. Bản Chất Nguồn Dữ Liệu (`DEMO_SYNTHETIC_DATA`)

- Toàn bộ dữ liệu hiện vận hành trong hệ thống (`student_retail_v2_1` và namespace lịch sử `default_retail`) là **dữ liệu tổng hợp có cấu trúc**, giữ nguyên phân loại **`DEMO_SYNTHETIC_DATA`** trong PostgreSQL, manifest Medallion Lakehouse, phản hồi API có cấu trúc, ngữ cảnh AI và hồ sơ kiểm chứng.
- Bộ dữ liệu chính `student_retail_v2_1` gồm **41.136 đơn hàng duy nhất**, **126.465 dòng giao dịch**, **181.756 đơn vị bán**, **4.618.756.400 VND**, **120 sản phẩm** (`114 ACTIVE`, `6 INACTIVE`), **360 dòng tồn kho theo 3 địa điểm** (tổng **4.039** đơn vị: `Kho trung tâm 2.311`, `An Bình 873`, `Bình Minh 855`) trên **730 ngày liên tục** (`2024-11-24 .. 2026-11-23`), sinh tất định bởi [generate_student_retail.py](../../scripts/datasets/generate_student_retail.py).
- **Nguyên tắc mốc thời gian trung thực:** Dữ liệu bán hàng chốt tại ngày `23/11/2026`. Khi sử dụng hệ thống ở thời điểm muộn hơn (ví dụ tháng `12/2026`), hệ thống **không tự dịch ngày hay sinh dữ liệu giả**; giao diện mặc định hiển thị 30 ngày dữ liệu chốt gần nhất (`25/10/2026 – 23/11/2026`: `206.799.600 VND`, `1.863` đơn, `8.276` đơn vị) và ghi rõ khoảng ngày dự báo thực (`Dự báo cho 24–30/11/2026`).
- **Ý nghĩa học thuật:** Mọi phép tính chỉ số, đối chiếu số học, pipeline dữ liệu, quy trình đánh giá ML và kiểm thử phần mềm là **kết quả thực thi thật trên dữ liệu có cấu trúc**; tuy nhiên không được suy diễn các con số doanh thu/mùa vụ này thành kết quả kinh doanh thực tế của một doanh nghiệp ngoài đời thực. Khi có dữ liệu doanh nghiệp thật, cần nạp vào một `source_namespace` riêng được xác nhận là `REAL_DATA`.

---

## 2. Giả Định Nghiệp Vụ Chưa Được Doanh Nghiệp Phê Duyệt

Chi tiết đầy đủ nằm tại [UNCONFIRMED_REQUIREMENTS.md](../UNCONFIRMED_REQUIREMENTS.md). Các điểm trọng yếu:

1. **Định nghĩa doanh thu cốt lõi:** Tính theo `quantity * unit_price` (VND nguyên đồng) trên các dòng hợp lệ; các trường hợp chiết khấu hóa đơn phức tạp, thuế VAT nhiều mức hoặc chính sách hoàn trả riêng cần xác nhận với doanh nghiệp thật.
2. **Tham số nhập hàng chưa có xác nhận:** Bộ dữ liệu chưa khai báo đầy đủ `safety_stock`, `lead_time` nhà cung cấp hay `MOQ` thực tế. Do đó **Hỗ trợ quyết định** (`/decisions`) cảnh báo theo `reorder_level` và tốc độ bán gần đây, giữ trung thực thông báo **"Chưa đủ thông tin để đề xuất"** thay vì tự đoán số lượng đặt mua.
3. **Tồn kho lịch sử:** Chỉ lưu ảnh chụp tồn kho chốt tại `2026-11-23` (và nhật ký điều chỉnh phát sinh sau đó), **không suy ngược tồn kho từng ngày trong quá khứ** từ bảng bán hàng.

---

## 3. Kết Quả Thực Nghiệm & Giới Hạn Phương Pháp Dự Báo (`ML`)

Hệ thống hiện duy trì song song hai thế hệ artifact đã xác minh trên cùng snapshot Gold `snap_ace19adddebb442dca41` (`cutoff_date = 2026-11-23`, chu kỳ dự báo `2026-11-24 .. 2026-11-30`):

### 3.1. Bộ dự báo đa phạm vi hiện hành (`suite_20261125_015345_081834_325dda`, giao thức `target-aware-h7-multifold-v2` — dùng trên `/dashboard` & `/forecasting`)

Kết quả đo trực tiếp từ `overall__ALL__revenue__h7/evaluation.json` (tổng dự kiến `24–30/11/2026`: **`45.388.931 VND`**):

| Phương pháp / Đối chứng | Nhóm | 4-Fold Expanding CV WAPE (392 ô) | 4-Fold Rolling CV WAPE (392 ô) | Holdout Test MAE (VND) | Holdout Test WAPE (98 ô) | Vai trò chọn |
|---|---|---:|---:|---:|---:|---|
| `ridge` | ML | **`14,31%`** (`±1,02%`, thắng `3/4` fold) | **`14,06%`** | `815.420` | `11,83%` | **Champion (chọn theo 4-fold CV)** |
| `hist_gradient_boosting` | ML | `15,30%` (`±1,75%`, thắng `1/4` fold) | `15,85%`* | `866.462` | `12,57%` | Ứng viên ML |
| `moving_average` (7 ngày) | Baseline | `17,23%` (`±2,52%`) | `17,23%` | **`793.140`** | **`11,50%`** | Baseline đối chứng |
| `naive` (ngày gần nhất) | Baseline | `20,80%` (`±0,85%`) | `20,80%` | `1.043.220` | `15,13%` | Mốc gốc |
| `seasonal_naive` (cùng thứ tuần trước) | Baseline | `22,50%` (`±2,27%`) | `22,50%` | `943.927` | `13,69%` | Baseline mùa vụ |

*\*Ghi chú: Giá trị chi tiết từng fold được lưu đầy đủ trong `evaluation.json`; trên màn hình `/forecasting`, người dùng mở mục thu gọn **"Chi tiết phương pháp & kiểm chứng mô hình"** để xem bảng đầy đủ cho cả cửa sổ mở rộng và cửa sổ trượt.*

### 3.2. Bản tổng toàn hệ thống đời đầu (`model_ridge_20261123_203921_168508_afaa92`, giao thức `target-aware-h7-v1` — giữ tương thích cho `/api/v1/forecasting/latest` & báo cáo `revenue_forecast_7d`)

- Tổng dự kiến `24–30/11/2026`: **`44.407.062 VND`** (`647` train origins / `14` val / `14` cal / `14` test).
- Holdout Test: `moving_average` `11,50%` (`793.140 VND` MAE) vs `ridge` `12,04%` (`829.813 VND` MAE, giảm `20,46%` MAE so với `naive` `15,13%`).
- Chênh lệch ~2,2% giữa `45.388.931 VND` (v2) và `44.407.062 VND` (v1) xuất phát trực tiếp từ quy mô tập phát triển (`668` vs `647` origins) và giao thức chọn siêu tham số 4-fold CV; cả hai đều dùng cùng snapshot chốt ngày `23/11/2026`.

### 3.3. Những giới hạn khoa học bắt buộc nêu rõ khi trình bày

1. **`WAPE` không phải "độ chính xác %":** Sai số WAPE `14,31%` (CV) hay `11,83%` (Holdout Test) biểu thị tỷ lệ tổng sai lệch tuyệt đối trên tổng doanh thu thực tế; tuyệt đối không lấy `100% - WAPE` để gọi là "độ chính xác".
2. **Chiến thắng ở kiểm chứng lùi đa cửa sổ vs Holdout Test cuối kỳ:** Dù `Ridge` vượt trội `Moving Average` rõ rệt trên 4 cửa sổ kiểm chứng lùi (`14,31%` vs `17,23%`, giảm `31,2%` MAE so với `Naive`), trên đoạn Holdout Test cuối kỳ ngắn (`14` gốc, `04–23/11/2026`), `Moving Average` đạt `11,50%` thấp hơn `Ridge` (`11,83%`). Hệ thống giữ `Ridge` theo đúng quy tắc chọn khóa trước tập Test (tránh *test-set peeking*) và công khai nguyên văn nhận định trung thực trên UI.
3. **Đo độ phủ khoảng dự báo (`Split-Conformal`, mức danh nghĩa `80%`):** Khoảng dao động hiệu chuẩn trên `14` gốc Calibration và đo độ phủ thực nghiệm trên `14` gốc Holdout Test (`98` ô = `14 × 7`, trong đó `78` ô gối ngày) đạt **`85,71%`** (`0,8571`, dao động `78,57% – 100%` theo từng bước). Do các cửa sổ 7 ngày gối đầu trên đoạn ngắn 14 gốc, độ phủ này mang tính định hướng thực nghiệm.
4. **Giới hạn phạm vi & dừng dự báo trung thực:** Chuỗi quá ngắn hoặc chi nhánh chưa xác minh ánh xạ kênh bán sẽ bị hệ thống từ chối dự báo trung thực (`INSUFFICIENT_DATA` / `abstain_unmapped`) thay vì bịa giá trị; mọi cập nhật mới ở Gold tự kích hoạt `SOURCE_MISMATCH` khóa bản dự báo cũ.

---

## 4. Mức Bảo Đảm Thực Tế & Giới Hạn Của Trợ Lý AI (LLM) Và Quy Tắc Quyết Định

Cần phân biệt rạch ròi **hai cơ chế AI** hiện có trong mã nguồn Backend để không phóng đại hay hạ thấp năng lực thực tế:

1. **Trợ lý phân tích đối thoại (`/assistant` → `POST /api/v1/ai/chat`, `/conversations/{id}/messages`, triển khai tại `services/api/app/ai/conversational_service.py` & `verifier.py`):**
   - **Lớp chặn trước sinh (`evaluate_pre_generation_abstain`):** từ chối yêu cầu chạy SQL/mã lệnh, đòi khóa bí mật/PII hoặc hỏi ngoài miền dữ liệu hiện có.
   - **Tra cứu tất định theo quyền (`AllowlistedToolExecutor` + `EvidenceLedger`):** gọi các công cụ đọc được allowlist (11 công cụ) theo RBAC/ABAC của phiên đăng nhập hiện tại để xây sổ dẫn chứng số liệu (`[C1]`, `[C2]`...) và trích dẫn tri thức (`[T1]`...). Không gửi giao dịch thô, chuỗi kết nối DB hay secret cho LLM.
   - **Bộ kiểm tra số học sau sinh (`verify_grounded_assistant_output`):** trích xuất các con số kinh doanh (tiền tệ, phần trăm, số đếm kèm đơn vị hoặc giá trị `>= 100`) từ câu trả lời của LLM và đối chiếu với `EvidenceLedger` (dung sai `±0,2` điểm % cho tỷ lệ, `max(1, 0,2%)` cho tiền tệ/số đếm):
     - **`VERIFIED_GROUNDED`** (*"Số liệu khớp nguồn đối chiếu"*): có ít nhất 1 con số kinh doanh được kiểm tra và **100% con số trích xuất đều khớp `EvidenceLedger`** kèm dẫn chứng.
     - **`NUMERIC_MISMATCH_BLOCKED`**: phát hiện bất kỳ con số kinh doanh nào không khớp sổ dẫn chứng → hệ thống tự động chặn văn bản LLM sinh ra và trả thông báo an toàn kèm bảng dẫn chứng gốc.
     - **`PARTIAL_UNVERIFIED`**: câu trả lời thuần định tính (0 con số kinh doanh mới được trích xuất).
     - **`ABSTAINED_INSUFFICIENT_EVIDENCE`**: từ chối kết luận khi thiếu dữ liệu hoặc bị lớp chặn trước sinh kích hoạt.
   - **Giới hạn bắt buộc phải nêu trung thực:**
     - `VERIFIED_GROUNDED` **chỉ kiểm chứng khớp số học của các con số trích xuất**, **không** kiểm chứng đúng/sai của nhận định văn bản định tính, lập luận nghiệp vụ hay quan hệ nhân quả.
     - Bộ trích xuất chủ đích miễn trừ ngày tháng, số thứ tự danh sách, số nguyên nhỏ `< 100` không kèm đơn vị (ví dụ *"3 nhóm"*), tên thực thể chứa chữ số và quy cách đóng gói (`120g`, `250ml`, `5kg`). Do đó mọi câu trả lời AI vẫn mang tính tham khảo hỗ trợ quyết định, không tự động thực thi thay đổi dữ liệu.
2. **Tóm tắt nhanh 1 lượt trên màn hình Báo cáo (`POST /api/v1/ai/insights`, triển khai tại `services/api/app/ai/service.py`):**
   - Chỉ nhận ngữ cảnh tổng hợp `AiContextSummary` của bản xem trước đang lọc (không đọc toàn bộ 126.465 dòng giao dịch thô), có rate limit cục bộ và chỉ chạy khi người dùng bấm nút.
   - Tuy nhiên hàm hậu kiểm `validate_provider_answer()` tại endpoint này hiện mới kiểm tra văn bản không rỗng và giới hạn độ dài (`<= 6.000` ký tự), **chưa** chạy `verify_grounded_assistant_output()`, nên vẫn mang trạng thái `UNVERIFIED_LLM_OUTPUT` và bắt buộc đối chiếu trực tiếp với bảng số liệu ngay phía trên.
3. **Quy tắc hỗ trợ quyết định (`/decisions`):** Các quy tắc biến động doanh thu, cảnh báo tồn kho và phát hiện bất thường thống kê mang tính tất định / thống kê có kiểm soát, không tự gọi là "AI học sâu" hay suy luận nhân quả.

---

## 5. Giới Hạn Phạm Vi Kỹ Thuật & Vận Hành

- **Ứng dụng di động (`apps/mobile`):** Mới có khung khởi tạo tối thiểu + 9 unit tests hợp đồng dữ liệu, chưa triển khai thành ứng dụng di động hoàn chỉnh; toàn bộ REST API `/api/v1` đã tách độc lập khỏi Next.js BFF để sẵn sàng tái sử dụng.
- **Hạ tầng lưu trữ:** Vận hành ở kiến trúc **Lightweight Medallion Lakehouse** cục bộ (`DuckDB` + `Parquet` trên đĩa + `PostgreSQL 18` đơn node), phù hợp quy mô đồ án và doanh nghiệp bán lẻ vừa/nhỏ; chưa triển khai cụm Spark/Kafka/Airflow/MinIO hay đám mây multi-tenant thực tế.
- **Mạng công khai tạm thời:** Đường dẫn Cloudflare Quick Tunnel (`trycloudflare.com`) chỉ mang tính tạm thời theo phiên; môi trường ổn định cho buổi bảo vệ là chạy local production (`http://127.0.0.1:3000` + `127.0.0.1:8000`) bằng chế độ `-LocalOnly`.
