# Kiến Trúc Tích Hợp Google Gemini AI (`GEMINI_AI_ARCHITECTURE.md`)

> Tài liệu mô tả quyết định kiến trúc chính thức kết hợp **Predictive AI (Python ML)** và **Generative AI (Google Gemini API)** trên nền Backend **Python + FastAPI Modular Monolith** của **Retail Decision AI**.

---

## 1. Mô Hình AI Lai Hai Thành Phần (Hybrid AI Architecture)

| Thành phần | Công nghệ chính | Vai trò trong hệ thống | Ranh giới trách nhiệm |
|---|---|---|---|
| **Predictive AI (Dự báo định lượng)** | Python + Pandas + Scikit-learn | Dự báo doanh thu, nhu cầu sản phẩm theo chuỗi thời gian từ dữ liệu Silver/Gold; đánh giá bằng `MAE`, `RMSE`, `MAPE` | Thực hiện toàn bộ tính toán số học, chia train/test theo thời gian, đối chứng baseline |
| **Generative AI (Trợ lý diễn giải & hỗ trợ quyết định)** | **Google Gemini API** qua Google Gen AI SDK (`google-genai`) | Tóm tắt xu hướng bán hàng, giải thích chỉ số KPI, giải thích kết quả dự báo, đề xuất phương án tham khảo dựa trên câu hỏi người dùng | **Không** tự tính lại KPI trọng yếu, **không** bịa số liệu ngoài ngữ cảnh đã kiểm chứng |

---

## 2. Kiến Trúc Backend Trong Modular Monolith (`services/api/app/ai/`)

Giữ nguyên một Backend duy nhất là **Python + FastAPI** (không tách microservice Gemini, không thêm Backend Node.js/.NET):

```text
services/api/app/ai/
├── schemas.py                   # AiProviderStatus, AiContextSummary, AiInsightRequest, AiInsightResponse
├── context_builder.py           # Tạo AiContextSummary phi định danh từ BusinessAnalyticsResponse (Gold/Silver)
├── service.py                   # AiInsightService điều phối context -> prompt -> guardrails -> AiProvider
├── router.py                    # GET /api/v1/ai/status (read-only status check)
├── providers/
│   ├── base.py                  # AiProvider Protocol (tách biệt nghiệp vụ khỏi nhà cung cấp cụ thể)
│   └── gemini.py                # GeminiProvider dùng env GEMINI_API_KEY & GEMINI_MODEL (google-genai)
├── prompts/
│   └── retail_assistant.py      # Prompt template ép bám sát số liệu JSON & phân biệt dữ liệu giả lập
└── guardrails/
    └── validator.py             # Kiểm tra độ dài câu hỏi, loại ký tự điều khiển, gắn disclaimer bắt buộc
```

*(Thư mục `ml/` cho các mô hình dự báo Scikit-learn sẽ chỉ được khởi tạo ở Phase 04 khi dữ liệu đạt ngưỡng sẵn sàng.)*

---

## 3. Luồng Dữ Liệu Grounded AI (Lakehouse → Gemini → Web/Mobile)

```text
Gold Layer (Parquet / DuckDB)
    │
    ▼
Analytics Repository & Service (tính toán KPI chính xác bằng SQL/Python)
    │
    ▼
AI Context Builder (cắt giới hạn Top 5 SP, Top 5 danh mục, loại bỏ PII)
    │
    ▼
Prompt Template + Guardrails
    │
    ▼
AiProvider Interface (GeminiProvider via google-genai SDK)
    │
    ▼
FastAPI Response (kèm is_ai_generated=True, data_classification, disclaimer)
    │
    ▼
Web App (Next.js) / Mobile App (tương lai)
```

---

## 4. Nguyên Tắc Bảo Mật, Kiểm Soát Chi Phí & Vận Hành Gemini API

1. **Quản lý khóa API & Model ID:**
   - Dùng gói SDK chính thức `google-genai` (`from google import genai`).
   - Đọc khóa `GEMINI_API_KEY` và tên mô hình `GEMINI_MODEL` (ví dụ `gemini-2.5-flash`) hoàn toàn từ biến môi trường ở Backend. **Không hardcode tên model hoặc API key trong mã nguồn.**
   - Tuyệt đối không đưa `GEMINI_API_KEY` vào Next.js frontend, `NEXT_PUBLIC_*`, Git hoặc logs.
2. **Chế độ an toàn khi chưa có khóa (Graceful Degradation):**
   - Nếu chưa cấu hình `GEMINI_API_KEY` / `GEMINI_MODEL`, hệ thống vẫn khởi động và vận hành toàn bộ Dashboard & Data Lakehouse bình thường.
   - Endpoint `GET /api/v1/ai/status` trả `status: "NOT_CONFIGURED"` và `GeminiProvider.generate_insight` từ chối an toàn với mã lỗi `503 AI_NOT_CONFIGURED`.
3. **Kiểm soát Payload, Timeout & Token:**
   - Giới hạn kích thước context (`MAX_CONTEXT_PRODUCTS = 5`, `MAX_CONTEXT_CATEGORIES = 5`) — chỉ gửi số liệu tổng hợp, **không gửi** dữ liệu thô hàng nghìn dòng, thông tin cá nhân (PII) hay dữ liệu nội bộ chưa được phép.
   - Thiết lập timeout (`15s`), `max_output_tokens`, `temperature` thấp (`0.2`) và kiểm soát rate limit trước khi mở endpoint tương tác ở phase sau.
4. **Tính minh bạch & Không tự động thực thi:**
   - Mọi kết quả từ Gemini đều gắn nhãn `is_ai_generated: true`, ghi rõ nguồn `data_classification` (`DEMO_SYNTHETIC_DATA` vs `REAL_DATA`) và `disclaimer`.
   - Mọi đề xuất chưa đủ bằng chứng phải trình bày như giả thuyết; AI không được tự động sửa tồn kho hay phát sinh đơn nhập hàng.

---

## 5. Phạm Vi Hiện Tại (Phase 03) & Kế Hoạch Kiểm Thử Mock

- **Đã hoàn thành ở Phase 03:** Định nghĩa `AiProvider` interface, `GeminiProvider` (read-only status + config guard), `AiContextBuilder`, prompt template, guardrails, `GET /api/v1/ai/status`, biến mẫu trong `.env.example`, và bộ kiểm thử `pytest` bằng `_MockAiProvider` (`tests/test_phase03_mvp.py`).
- **Chưa triển khai trong Phase 03:** Chưa mở endpoint chat công khai, chưa gọi Gemini API thực tế trên mạng và chưa huấn luyện mô hình ML dự báo.
