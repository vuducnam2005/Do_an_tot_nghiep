# Phương Pháp Luận Dự Báo Chuỗi Thời Gian Bán Lẻ (`FORECASTING_METHODOLOGY.md`)

> Tài liệu mô tả cơ sở toán học, thiết kế bài toán, phương pháp phân tách dữ liệu và cơ chế kiểm soát rủi ro trong hệ thống dự báo của **Retail Decision AI**.

---

## 1. Định Nghĩa Bài Toán Dự Báo

- **Biến mục tiêu ($y_t$):** Tổng doanh thu bán lẻ toàn cửa hàng theo ngày (VND).
  $$y_t = \sum_{i \in \text{Orders}_t} \sum_{j \in \text{Items}_i} (\text{quantity}_{i,j} \times \text{unit\_price}_{i,j})$$
- **Chân trời dự báo (Forecast Horizon $H$):** $H = 7$ ngày tiếp theo ($t+1, t+2, \dots, t+7$).
- **Tần suất quan sát:** Chuỗi thời gian hàng ngày liên tục (Daily continuous time series).

---

## 2. Chiến Lược Phân Tách Dữ Liệu Theo Thời Gian Có Embargo (`target-aware-h7-v1`)

> **Cập nhật sửa lỗi ML-FE-02 (2026-11-22):** Phiên bản đầu chia chỉ dựa trên cutoff nên nhãn `T+1..T+7` chồng qua đầu tập kế tiếp và khoảng tin cậy dùng residual tập fit. Phiên bản `target-aware-h7-v1` sửa bằng embargo theo ngày nhãn, thêm tập `Calibration` riêng và đồng bộ ngưỡng tối thiểu 93 ngày (73 origins).

Tuyệt đối cấm sử dụng phương pháp chia ngẫu nhiên `train_test_split(..., shuffle=True)` vì sẽ vi phạm giả định quan hệ nhân quả và rò rỉ thông tin tương lai về quá khứ.

Hệ thống áp dụng phân tách 4 tập theo thứ tự thời gian kèm embargo theo chân trời $H=7$:

```text
|<------------------------- Tổng 120 ngày lịch sử (100 origins) ------------------------->|
[14d warm-up] | [Train: 37] | [Gap 7] | [Val: 14] | [Gap 7] | [Cal: 14] | [Gap 7] | [Test: 14]
```

- **Quy ước ranh giới bảo thủ:** `max(target_dates của tập trước) < min(origin_dates của tập sau)` tại 3 ranh giới (`Train|Val`, `Val|Cal`, `Cal|Test`), loại `21` boundary origins ở cấu hình mặc định.
- **Ngưỡng tối thiểu đồng bộ Readiness & Split:** `14` warm-up + `10` Train + `14` Val + `14` Cal + `14` Test + `21` embargo + `7` horizon = **93 ngày liên tục** (73 origins).
- **Tập Train:** Fit tham số mô hình và `StandardScaler` (nếu có).
- **Tập Validation (14 origins):** Đánh giá ứng viên (ML và Baselines) và chọn mô hình tốt nhất (Validation Champion).
- **Tập Calibration (14 origins):** Hiệu chuẩn khoảng dự báo cho mô hình đã chọn; tách biệt hoàn toàn với Train và Test.
- **Tập Holdout Test (14 origins, 98 ô origin × bước):** Đánh giá cuối không can thiệp chọn lại mô hình hay chỉnh interval. Lưu ý các origin liên tiếp trong cùng tập vẫn đánh giá theo kiểu rolling-origin có target 7 ngày chồng lấp.

---

## 3. Chiến Lược Dự Báo Đa Bước (Direct Multi-step vs Recursive)

Trong dự báo đa bước ($H=7$), có hai trường phái chính:
1. **Recursive Forecasting:** Huấn luyện một mô hình 1 bước $\hat{y}_{t+1} = f(X_t)$, sau đó dùng $\hat{y}_{t+1}$ đưa vào lag để dự báo $\hat{y}_{t+2}$, tiếp tục đến $\hat{y}_{t+7}$.
   - *Nhược điểm:* Sai số ở bước 1 sẽ bị nhân lên và tích lũy trầm trọng (cascading error), gây lệch lớn ở ngày thứ 6 và thứ 7.
2. **Direct Multi-step Forecasting (Được lựa chọn cho ML):**
   - Huấn luyện 7 mô hình riêng biệt $M_1, M_2, \dots, M_7$.
   - Mỗi mô hình $M_h$ được tối ưu trực tiếp cho hàm mục tiêu tại khoảng cách $h$:
     $$\hat{y}_{t+h} = M_h(X_t) \quad \forall h \in \{1, 2, \dots, 7\}$$
   - *Ưu điểm:* Không tích lũy sai số đệ quy; vector đặc trưng $X_t$ chỉ đọc quan sát $\le t$.

---

## 4. Khoảng Tin Cậy Dự Báo Hiệu Chuẩn (`split_conformal_abs_residual_per_step`)

Khoảng dự báo danh nghĩa $80\%$ được hiệu chuẩn trên tập **Calibration** riêng cho mô hình đã chọn (áp dụng thống nhất cho cả ML và Baseline):
- Với $n_{\text{cal}}$ residuals tuyệt đối $|y - \hat{y}|$ tại mỗi bước $h$, lấy thống kê thứ tự bậc mẫu hữu hạn $k = \lceil (n_{\text{cal}} + 1) \times 0.80 \rceil$ (1-indexed trong dãy sai số tuyệt đối sắp xếp tăng dần; chỉ số `k - 1`) theo từng bước $h$ để xác định `half_width_h`.
- Nếu thiếu tập Calibration đủ cỡ mẫu ($n_{\text{cal}} < 5$) hoặc $k > n_{\text{cal}}$, trả `interval_status = UNAVAILABLE` và bounds `null` (không nội suy hoặc vẽ bounds giả từ residual tập Train).
- Độ phủ thực nghiệm (`empirical_coverage`) được đo lại trên Holdout Test và báo cáo kèm giới hạn cỡ mẫu nhỏ và tự tương quan chuỗi thời gian.


## FORECAST-19 — Nguồn hiện hành và lịch quan sát (2026-11-23)

Target duy nhất là tổng doanh thu ngày của snapshot Gold đang hoạt động (`daily_revenue.parquet`), không phải dataset ngày/SKU. `--active-snapshot` pin version, namespace, currency, classification, business fingerprint và SHA-256 thực của Parquet trong toàn bộ train. Nguồn hiện hành vẫn `DEMO_SYNTHETIC_DATA`; việc đủ điều kiện train không đồng nghĩa đã có dữ liệu doanh nghiệp thật.

Mặc định reject ngày thiếu, không cắt ngày để làm chuỗi có vẻ liên tục. Chỉ `--calendar-pack` kiểm chứng được checksum bộ tệp (bao gồm manifest, generator, expected results), toàn bộ giao dịch A+B khớp Silver theo từng dòng, tổng hợp Gold khớp từng ngày, khoảng quan sát và **danh sách chính xác** ngày không có đơn mới cho `explicit_zero_fill`. Proof lưu cùng source identity; không dùng lại khi fingerprint/namespace/version/checksum/range đổi. Không sửa Gold và không thêm giao dịch 0: calendar spine chỉ ghi trong dataset dẫn xuất của run. Readiness và train/runtime dùng cùng builder + proof; ngưỡng mặc định vẫn 93 ngày/73 origins cho H=7. Chính sách này không tự đổi R1 hay định nghĩa KPI Sales.

Run hiện tại: 628 ngày có đơn + 63 ngày 0 đã chứng minh = 691 ngày. Seed 42, Train 608 / Val 14 / Cal 14 / Test 14 origins, 21 origins embargo bị loại. Fit scaler/imputer chỉ trên Train; mọi feature tại T chỉ đọc <=T. Moving Average thắng Validation; Ridge tốt hơn trên Test nhưng không chọn lại. MAE/RMSE/WAPE/MAPE zero-safe và số mẫu theo bước h=1..7 nằm trong [báo cáo thực tế](orchestration/evidence/forecast_19/evaluation_report.md). WAPE 63,96% còn cao, không cam kết hiệu năng vận hành.
