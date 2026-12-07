# Báo Cáo Kiểm Toán Khởi Đầu Phase 04 (`PHASE04_INITIAL_AUDIT.md`)

- **Thời điểm kiểm toán:** 2026-11-22
- **Phạm vi kiểm toán:** Toàn bộ repository `Retail Decision AI` trước khi triển khai hệ thống Machine Learning dự báo bán lẻ thực thụ.
- **Tiêu chuẩn áp dụng:** [AGENTS.md](file:///d:/luufilecode/DoAnTotNghiep/AGENTS.md), [docs/ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/ARCHITECTURE.md), [docs/AI_DATA_READINESS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/AI_DATA_READINESS.md), [docs/GEMINI_AI_ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/GEMINI_AI_ARCHITECTURE.md).

---

## 1. Bảng Phân Loại Trạng Thái Thành Phần Toàn Hệ Thống

| Thành phần hệ thống | Trạng thái kỹ thuật | Bằng chứng thực tế quan sát được | Đánh giá & Nhiệm vụ Phase 04 |
|---|---|---|---|
| **Quy tắc & Kiến trúc** (`AGENTS.md`, `ARCHITECTURE.md`) | `WORKING` | Định nghĩa chuẩn Modular Monolith (FastAPI) kết nối Web App, 3 trụ cột (Lakehouse, Python ML, Gemini API) và PostgreSQL vận hành. | Duy trì nghiêm ngặt nguyên tắc: không fake AI, không train/test ngẫu nhiên, không tách microservice. |
| **Môi trường Python & Thư viện ML** (`services/api/.venv/`) | `WORKING` | Đã cài đặt và kiểm chứng: `scikit-learn==1.5.2`, `pandas==2.2.3`, `numpy==2.1.3`, `joblib==1.4.2`, `duckdb==1.1.3`, `pyarrow==18.1.0`. | Đầy đủ thư viện phục vụ feature engineering, baseline, mô hình ML và lưu trữ artifact. |
| **Lakehouse Medallion** (`data/lake/`) | `WORKING` | Đã chạy trên `data/demo_sales.csv`: Bronze (`batch_20261117T092220765007Z_962e45b6`), Silver (`valid_sales`, `rejected_records`), Gold (`daily_revenue`, `product_performance`, `category_performance`, `sales_summary`). | Nguồn dữ liệu sạch cho phân tích; tuy nhiên dữ liệu demo chỉ có **14 ngày**, `forecasting_dataset.parquet` mang trạng thái `SKIPPED_INSUFFICIENT_HISTORY`. |
| **Dữ liệu Lịch sử & Độ sẵn sàng AI** | `INSUFFICIENT_DATA` (`NOT_READY`) | `demo_sales.csv` có 14 ngày (`2026-11-01` → `2026-11-14`), 38 giao dịch, 24 đơn hàng, 10 SKU. | **Blocker đối với nghiên cứu sản xuất**: 14 ngày không đủ để tính lag 7, lag 14, rolling 7 và horizon 7 ngày. **Giải pháp chuẩn khoa học**: Lập dataset benchmark bán lẻ chuẩn hóa dài hạn (90–120 ngày) có phân loại `DEMO_SYNTHETIC_DATA` để kiểm chứng toàn diện quy trình ML, backtesting và hiển thị; tách biệt rõ ràng khỏi kết luận kinh doanh thực tế. |
| **Backend API Core & Analytics** | `WORKING` | `/health`, `/api/v1/dashboard/*`, `/api/v1/analytics/overview`, `/api/v1/lakehouse/*` hoạt động 100%, 16/16 test passed. | Cần bổ sung module `services/api/app/ml/` và router `/api/v1/forecast/*` đọc kết quả từ model artifact đã kiểm chứng. |
| **Khung Chuẩn Bị Gemini AI** (`app/ai/`) | `WORKING` (`NOT_CONFIGURED`) | Đầy đủ `AiProvider`, `GeminiProvider`, `AiContextBuilder`, guardrails, prompt templates, `/api/v1/ai/status`. | Giữ nguyên ranh giới: không gọi Gemini API thật, chuẩn bị dữ liệu đầu ra từ ML để Gemini giải thích ở Phase 05. |
| **Web App (`apps/web/`)** | `WORKING` | `/dashboard`, `/analytics`, `/data-quality` hoạt động thật với Recharts, không console error; route `/forecasting` hiện ở trạng thái `PlaceholderModule` (`NOT_IMPLEMENTED`). | Cần hoàn thiện trang `/forecasting` thành màn hình AI Forecasting Dashboard đầy đủ: biểu đồ Actual vs Predicted, so sánh Baseline (MAE/RMSE), trạng thái Model. |
| **Operational Database (PostgreSQL)** | `NOT_IMPLEMENTED` | Dịch vụ `postgresql-x64-18` đang chạy trên host nhưng ứng dụng chưa kết nối DB; ranh giới Phase 04 tiếp tục giữ nguyên. | Dữ liệu giao dịch vận hành tiếp tục được lưu trữ độc lập theo sơ đồ kiến trúc. |

---

## 2. Đánh Giá Chất Lượng Dữ Liệu & Rủi Ro Data Leakage

1. **Khoảng thời gian & Horizon:**
   - Dữ liệu `data/demo_sales.csv` chỉ có 14 ngày lịch sử (`2026-11-01` đến `2026-11-14`).
   - Nếu áp dụng bài toán dự báo **7 ngày tiếp theo (`horizon = 7`)** với các đặc trưng lag 1 ngày, lag 7 ngày và rolling 7 ngày, tập huấn luyện cần tối thiểu `14 ngày khởi tạo lag + 30–60 ngày huấn luyện + 14 ngày validation + 7 ngày test holdout`.
   - Vì vậy, với dữ liệu demo 14 ngày, hệ thống phải ghi nhận trạng thái `INSUFFICIENT_DATA` / `NOT_READY` cho mục đích dự báo kinh tế thực tế.
2. **Kế hoạch Benchmark Dataset cho Kỹ Thuật ML:**
   - Để xây dựng trọn vẹn pipeline Machine Learning có khả năng kiểm thử, sinh artifact, backtesting so sánh baseline và hiển thị trực quan trên Web App, cần tạo tập dữ liệu benchmark bán lẻ dài hạn (`90–120 ngày`, ví dụ từ `2026-08-01` đến `2026-11-30`) có tính chất mùa vụ tuần, xu hướng tăng trưởng và nhiễu ngẫu nhiên.
   - Gắn cờ rõ ràng: `data_classification = "DEMO_SYNTHETIC_DATA"`, ghi chú minh bạch rằng đây là dữ liệu giả lập phục vụ kiểm chứng kỹ thuật thuật toán và nền tảng MLOps.
3. **Phòng ngừa Data Leakage nghiêm ngặt:**
   - **Tách tập theo thời gian:** Train (`t < split_val`), Validation (`split_val <= t < split_test`), Test (`split_test <= t <= cutoff`). Tuyệt đối không dùng `train_test_split(shuffle=True)`.
   - **Feature shifting:** Mọi rolling mean, rolling std, lag features tại ngày $t$ chỉ được tính từ dữ liệu $\le t - 1$.
   - **Multi-step strategy:** Sử dụng **Direct Forecasting** (huấn luyện các mô hình riêng cho từng bước $h \in [1..7]$) hoặc **Recursive Forecasting** có kiểm soát chặt chẽ để đảm bảo feature của ngày $t+2..t+7$ không ăn gian doanh thu thực tế tương lai.
   - **Preprocessing:** Mọi scaling / imputation (nếu có) chỉ fit trên tập Train, sau đó transform sang Validation và Test.

---

## 3. Kết Luận Kiểm Toán Đầu Vào Phase 04

Hệ thống có nền tảng vững chắc từ Phase 01–03. Để hoàn thành trọn vẹn Definition of Done của Phase 04:
- Xây dựng module `services/api/app/ml/` theo đúng cấu trúc Modular Monolith.
- Thiết kế bộ đôi Baseline: **Naive (t-1)**, **Seasonal Naive (t-7)**, **Moving Average (MA-7)** làm đối chứng bắt buộc.
- Huấn luyện 2 mô hình Machine Learning phù hợp: **Ridge Regression** (tuyến tính chính quy hóa, diễn giải cao) và **HistGradientBoostingRegressor** (cây quyết định tăng cường gradient phi tuyến, mạnh mẽ trên chuỗi thời gian tabular).
- Đánh giá bằng `MAE`, `RMSE`, `WAPE` trên tập holdout theo thời gian.
- Quản lý Model Artifacts và Metadata an toàn với `joblib` + `metadata.json`.
- Tích hợp API FastAPI `/api/v1/forecast/*` và giao diện Next.js `/forecasting`.
