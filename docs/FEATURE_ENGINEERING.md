# Đặc Tả Kỹ Thuật Trích Xuất Đặc Trưng (`FEATURE_ENGINEERING.md`)

> Chi tiết danh mục các đặc trưng thời gian và cơ chế dịch chuyển (shifting) ngăn chặn data leakage trong `services/api/app/ml/features.py`.

---

## 1. Danh Mục Đặc Trưng (Feature Specification — 14 biến)

Tại thời điểm cắt dự báo $T$ (ngày cuối cùng đã biết doanh thu, yêu cầu tối thiểu 14 ngày lịch sử `cutoff_idx >= 13`), vector đặc trưng $X_T$ bao gồm **14 biến số**:

| Tên đặc trưng | Nhóm | Kiểu | Công thức / Ý nghĩa | Mục đích giải thích |
|---|---|---|---|---|
| `day_of_week` | Lịch | `float` (0–6) | Thứ trong tuần của ngày $T$ (0 = Thứ Hai, 6 = Chủ Nhật) | Bắt tính chu kỳ hàng tuần |
| `day_of_month` | Lịch | `float` (1–31) | Ngày trong tháng của mốc $T$ | Bắt hiệu ứng đầu tháng / cuối tháng |
| `month` | Lịch | `float` (1–12) | Tháng dương lịch của mốc $T$ | Bắt tính mùa vụ hàng năm |
| `is_weekend` | Lịch | `float` (0 / 1) | $1$ nếu Thứ Bảy hoặc Chủ Nhật, ngược lại $0$ | Bắt biến động sức mua cuối tuần |
| `lag_1` .. `lag_7` | Trễ | `float` (VND) | $y_T, y_{T-1}, \dots, y_{T-6}$ (7 ngày gần nhất đến mốc $T$) | Cung cấp đầy đủ chu kỳ 7 ngày cho cả ML và Seasonal Naive `[y(T-6)..y(T)]` |
| `lag_14` | Trễ | `float` (VND) | $y_{T-13}$ (doanh thu cách 14 ngày so với $T+1$) | Quán tính chu kỳ 2 tuần |
| `rolling_mean_7` | Cửa sổ trượt | `float` (VND) | $\frac{1}{7} \sum_{i=0}^6 y_{T-i}$ | Mức doanh thu trung bình 7 ngày gần nhất |
| `rolling_std_7` | Cửa sổ trượt | `float` (VND) | $\sqrt{\frac{1}{6} \sum_{i=0}^6 (y_{T-i} - \overline{y})^2}$ | Độ biến động doanh thu gần nhất |

---

## 2. Cơ Chế Chống Rò Rỉ Dữ Liệu Tương Lai (Strict Shifting)

- Toàn bộ các biến `lag_1`, `lag_7`, `lag_14`, `rolling_mean_7`, `rolling_std_7` được tính toán tại thời điểm $T$ mà **không chứa bất kỳ thông tin nào của ngày $T+1$ trở đi**.
- Khi chuẩn hóa đặc trưng bằng `StandardScaler`, phép fit chỉ thực hiện trên tập `X_train`. Tập `X_val` và `X_test` chỉ áp dụng hàm `transform` với $\mu$ và $\sigma$ của tập Train.
- Đối với bài toán dự báo $H=7$, không sử dụng phương pháp tự hồi quy đệ quy (recursive), do đó các đặc trưng của bước 2 đến bước 7 không bị phụ thuộc vào dữ liệu tương lai.
