# Lộ Trình Phát Triển AI (`AI_ROADMAP.md`)

> Kế hoạch tiến hóa năng lực Trí tuệ nhân tạo cho **Retail Decision AI** theo hướng kết hợp **Predictive ML (Python)** và **Generative AI (Google Gemini API)**, đi kèm cổng kiểm soát chất lượng dữ liệu trước khi huấn luyện.

---

## Giai Đoạn 1 (Phase 01–03): Nền Tảng Dữ Liệu & Khung Chuẩn Bị AI *(Đã hoàn tất)*

- Xây dựng **Lightweight Medallion Lakehouse** (`Bronze -> Silver -> Gold`) bằng DuckDB + Parquet để đảm bảo dữ liệu đầu vào sạch, không lẫn đơn hủy hoặc bản ghi lỗi.
- Đánh giá định lượng độ sẵn sàng dữ liệu trong [AI_DATA_READINESS.md](AI_DATA_READINESS.md).
- Thiết lập lớp chuẩn bị Gemini AI (`services/api/app/ai/`) với `AiProvider` interface, `AiContextBuilder` phi định danh, guardrails và test kiểm chứng bằng mock provider (chưa gọi API thật khi chưa có khóa và chưa mở chatbot hoàn chỉnh).

---

## Giai Đoạn 2 (Phase 04): Predictive ML Baseline & Dự Báo Có Kiểm Chứng *(Đã hoàn tất)*

- Khởi tạo module `services/api/app/ml/` (Python + Scikit-learn + Pandas) triển khai kiến trúc Direct Multi-step Forecasting ($H=7$).
- Cài đặt 3 **Baseline đối chứng bắt buộc:** `Naive (t-1)`, `Seasonal Naive (t-7)`, `Moving Average (MA-7)`.
- Huấn luyện và kiểm định mô hình ML (`Ridge Regression` và `HistGradientBoostingRegressor`) với chiến lược **time-based validation** (`TimeSeriesDataSplitter`), tuyệt đối loại bỏ data leakage.
- Mô hình **Ridge Regression** đạt danh hiệu **Champion** (MAE = `891.229 đ`, WAPE = `24,70%`), vượt trội và giảm thiểu sai số **34,04%** so với Naive baseline.
- Quản lý Model Artifacts an toàn với `joblib` + `_metadata.json` kiểm tra mã băm SHA-256.
- Cung cấp 4 API endpoint `/api/v1/forecast/*` và giao diện Web App `/forecasting` đầy đủ biểu đồ, 4 thẻ KPI và bảng so sánh baseline.

---

## Giai Đoạn 3 (Phase 05): Kích Hoạt Gemini AI Business Assistant & Hỗ Trợ Quyết Định

1. Khi người dùng cung cấp `GEMINI_API_KEY` và `GEMINI_MODEL` hợp lệ trên môi trường Backend (và được phê duyệt chi phí/quota):
   - Cài `google-genai` vào `services/api/requirements.txt`.
   - Bổ sung rate limit, token budget tracking và audit logging (không log API key hay PII).
   - Cho phép Gemini diễn giải xu hướng từ `AiContextSummary` kết hợp kết quả `MAE/RMSE` của mô hình Predictive ML trên màn hình `/forecasting` và `/decisions`.
2. Xây dựng module **Hỗ trợ quyết định** (`/decisions`): chuyển hóa dự báo nhu cầu + tồn kho thực tế (khi có dữ liệu từ PostgreSQL) thành khuyến nghị nhập hàng có mức độ tin cậy để người quản lý duyệt thủ công.
