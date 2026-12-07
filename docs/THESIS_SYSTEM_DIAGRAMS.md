# Sơ Đồ Kiến Trúc, Luồng Dữ Liệu & Bảng Cốt Lõi — Bán Lẻ Thông Minh

> **Đề tài:** *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.”*  
> **Cập nhật sau đợt thu gọn trọng tâm đồ án (`2026-12-07`):** Phản ánh trung thực mã nguồn hiện hành của **Bán Lẻ Thông Minh** (kiến trúc Modular Monolith, 6 nhóm điều hướng cốt lõi, 39 FastAPI routers, PostgreSQL 18 với 208 bảng tách rõ nhóm cốt lõi vs `RETAINED_DEPENDENCY`, Medallion Lakehouse DuckDB/Parquet, Scikit-learn ML 4-fold CV và Trợ lý AI có hậu kiểm số học).  
> **Bản đồ phụ thuộc chi tiết cho AI coding agents:** Được cập nhật đồng bộ tại `graphify-out/graph.json` và `graphify-out/GRAPH_REPORT.md` (bộ nhớ đệm cục bộ sinh lại bất kỳ lúc nào qua `graphify update . --force`, không đưa vào Git).

---

## 1. Sơ Đồ Kiến Trúc Tổng Thể (Modular Monolith)

```mermaid
flowchart TB
    User["Người dùng kinh doanh (Trình duyệt Desktop / Mobile)"]

    subgraph WebLayer["Tầng Giao Diện & BFF (Next.js 16 · Cổng 127.0.0.1:3000)"]
        UI["Web App 6 Nhóm Nghiệp Vụ (App Router + TypeScript + Recharts)"]
        BFF["Same-Origin BFF (/api/v1/* · Cookie HttpOnly · Allowlist · CSV/XLSX Stream)"]
        UI --> BFF
    end

    subgraph ApiLayer["Backend Chính Modular Monolith (Python 3.12 · FastAPI · Cổng 127.0.0.1:8000)"]
        AuthRBAC["Auth / RBAC / ABAC & Tenant Scope (Argon2id + Session)"]
        SalesMod["Nhập Dữ Liệu 2 Bước & Sản Phẩm / Tồn Kho (Sales · Products · Org)"]
        AnalyticsMod["Phân Tích & Báo Cáo (Semantic Metric Engine · Reports · Quality)"]
        ForecastMod["Dự Báo & Đánh Giá ML (Scikit-learn · Ridge / Baselines · Split-Conformal)"]
        DecisionMod["Hỗ Trợ Quyết Định & Bất Thường (Rule Engine · Anomaly · Alerts)"]
        AiMod["Trợ Lý AI Có Dẫn Chứng (Allowlisted Tools · EvidenceLedger · Verifier)"]
    end

    subgraph DataLayer["Tầng Lưu Trữ & Trí Tuệ Nhân Tạo"]
        PG["PostgreSQL 18 (OLTP · 208 Bảng · Alembic 20261128_0044)"]
        Lake["Medallion Lakehouse (Bronze -> Silver -> Gold · DuckDB + Parquet)"]
        Models["Kho Artifact Mô Hình (Joblib + SHA-256 + Multi-Fold Evaluation)"]
        Gateway["Local OpenAI-Compatible Gateway (9router :20128 -> Gemini)"]
    end

    User --> UI
    BFF -->|"REST JSON / Binary (/api/v1)"| AuthRBAC
    AuthRBAC --> SalesMod
    AuthRBAC --> AnalyticsMod
    AuthRBAC --> ForecastMod
    AuthRBAC --> DecisionMod
    AuthRBAC --> AiMod

    SalesMod --> PG
    SalesMod -->|"Worker nền đồng bộ"| Lake
    AnalyticsMod --> Lake
    AnalyticsMod --> PG
    ForecastMod --> Lake
    ForecastMod --> Models
    ForecastMod --> PG
    DecisionMod --> Lake
    DecisionMod --> PG
    AiMod -->|"11 công cụ đọc tất định"| AnalyticsMod
    AiMod --> ForecastMod
    AiMod --> DecisionMod
    AiMod --> PG
    AiMod -->|"Chỉ gửi dẫn chứng tổng hợp"| Gateway
```

---

## 2. Luồng Dữ Liệu & Ra Quyết Định Xuyên Suốt (7 Chặng Trọng Tâm)

```mermaid
flowchart LR
    S1["1. Nhập Dữ Liệu (/sales)\nCSV/XLSX 2 bước · Xem trước & chống trùng"]
    S2["2. Kiểm Tra & Chuẩn Hóa (/data-quality)\nBronze -> Silver (cách ly lỗi) -> Gold Snapshot"]
    S3["3. Quản Lý Mặt Hàng (/products)\n120 sản phẩm · Tồn theo 3 kho/chi nhánh"]
    S4["4. Phân Tích (/dashboard, /analytics)\n30 ngày gần nhất / Toàn kỳ · COUNT DISTINCT đơn"]
    S5["5. Dự Báo (/forecasting)\n4-Fold CV + Embargo · Dự báo 24–30/11/2026"]
    S6["6. Đề Xuất Quyết Định (/decisions)\nQuy tắc tồn/doanh thu · Bất thường · Hộp thư"]
    S7["7. Giải Thích AI & Báo Cáo (/assistant, /reports)\nTrợ lý có dẫn chứng · Xuất XLSX/CSV/PDF"]

    S1 -->|"Ghi PostgreSQL + Worker"| S2
    S2 -->|"Gold Parquet phiên bản hóa"| S4
    S3 -->|"Tồn kho hiện tại"| S6
    S4 -->|"Chuỗi thời gian chốt ngày 23/11/2026"| S5
    S4 --> S6
    S5 -->|"Khóa SOURCE_MISMATCH khi Gold đổi"| S6
    S4 --> S7
    S5 --> S7
    S6 --> S7
```

### Quy tắc bất biến bảo vệ dữ liệu trên toàn luồng
- **Không sửa tệp gốc Bronze**, không xóa âm thầm dòng lỗi ở Silver (tách `rejected_records`), không ghi đè Gold đang chạy nếu staging lỗi.
- **Chống đếm trùng hóa đơn:** mọi chỉ số đơn hàng tính bằng `COUNT(DISTINCT order_id)` (`41.136` đơn trên `126.465` dòng chi tiết).
- **Chống lệch dữ liệu xuất báo cáo:** mỗi bản xem trước gắn `snapshot_token`; khi xuất `.xlsx`/`.csv`, máy chủ trả `409` fail-closed nếu dữ liệu nguồn vừa thay đổi.
- **Trung thực mốc thời gian:** dữ liệu chốt tại `23/11/2026`, giao diện hiển thị tường minh `Dự báo cho 24–30/11/2026`, không dịch ngày hay tạo dữ liệu giả.

---

## 3. Luồng Bảo Đảm Trợ Lý AI Có Dẫn Chứng (`/assistant` vs `/reports`)

```mermaid
sequenceDiagram
    actor User as Người dùng
    participant Web as Web App (/assistant)
    participant Chat as Conversational Service (/api/v1/ai/chat)
    participant Tools as AllowlistedToolExecutor (11 công cụ)
    participant LLM as Gemini qua 9router (:20128)
    participant Verifier as Numeric Verifier (verifier.py)

    User->>Web: Đặt câu hỏi tiếng Việt theo kỳ/phạm vi
    Web->>Chat: POST /api/v1/ai/conversations/{id}/messages (Cookie HttpOnly)
    Chat->>Chat: Kiểm tra chặn trước sinh (SQL/code, secret/PII, ngoài miền)
    alt Vi phạm rào chắn trước sinh
        Chat-->>Web: ABSTAINED_INSUFFICIENT_EVIDENCE
    else Hợp lệ
        Chat->>Tools: Gọi công cụ đọc theo đúng RBAC/ABAC của người dùng
        Tools-->>Chat: Trả kết quả tất định -> xây EvidenceLedger ([C1], [C2], [T1])
        Chat->>LLM: Gửi câu hỏi + GROUNDED_TOOL_FACTS_JSON (không gửi DB thô/secret)
        LLM-->>Chat: JSON (answer_text, cited_ids, follow_up_suggestions)
        Chat->>Verifier: verify_grounded_assistant_output(answer_text, EvidenceLedger)
        alt Mọi con số kinh doanh trích xuất khớp sổ dẫn chứng
            Verifier-->>Chat: VERIFIED_GROUNDED + danh sách dẫn chứng
            Chat-->>Web: Hiển thị câu trả lời + bảng dẫn chứng đối chiếu
        else Phát hiện con số lệch nguồn
            Verifier-->>Chat: NUMERIC_MISMATCH_BLOCKED (thay bằng thông báo an toàn)
            Chat-->>Web: Chặn văn bản lệch + hiển thị bảng dẫn chứng gốc
        end
    end
```

> **Phân biệt rạch ròi 2 luồng AI trong mã nguồn:**
> 1. **Trợ lý đối thoại (`/assistant` → `/api/v1/ai/chat`):** Đi qua đầy đủ `EvidenceLedger` + `verifier.py` (`VERIFIED_GROUNDED` / `NUMERIC_MISMATCH_BLOCKED` / `PARTIAL_UNVERIFIED` / `ABSTAINED_INSUFFICIENT_EVIDENCE`). Lưu ý `VERIFIED_GROUNDED` kiểm chứng độ khớp số học của các con số kinh doanh trích xuất, không đảm bảo tính đúng tuyệt đối của nhận định định tính.
> 2. **Tóm tắt nhanh 1 lượt trên trang Báo cáo (`/reports` → `POST /api/v1/ai/insights`):** Chỉ gửi JSON tổng hợp của bảng báo cáo đang lọc, nhưng hậu kiểm hiện dừng ở `validate_provider_answer()` (`UNVERIFIED_LLM_OUTPUT`), luôn hiển thị ngay dưới bảng số liệu để người dùng đối chiếu trực tiếp.

---

## 4. Sơ Đồ Các Bảng Cốt Lõi PostgreSQL 18 (Tách Rõ Với Tầng Mở Rộng)

Cơ sở dữ liệu PostgreSQL 18 hiện có `208` bảng (`alembic_version = 20261128_0044`). Sau thu gọn trọng tâm đồ án, sơ đồ dưới đây tập trung vào **các nhóm bảng cốt lõi trực tiếp phục vụ 7 chặng nghiệp vụ**; toàn bộ bảng mở rộng vẫn được giữ nguyên (`RETAINED_DEPENDENCY`, không `DROP TABLE`, không phá migration).

```mermaid
erDiagram
    auth_users ||--o{ auth_sessions : "mở phiên đăng nhập"
    auth_users ||--o{ user_location_memberships : "phân quyền chi nhánh"
    org_locations ||--o{ user_location_memberships : "áp dụng phạm vi"
    org_locations ||--o{ org_channel_location_mappings : "ánh xạ kênh bán"

    sales_import_batches ||--o{ sales_orders : "ghi nhận đơn hàng"
    sales_import_batches ||--o{ sales_import_errors : "cách ly lỗi nhập"
    sales_import_batches ||--o{ sales_import_jobs : "đồng bộ nền sang Gold"
    sales_orders ||--|{ sales_order_items : "gồm các dòng sản phẩm"
    products ||--o{ sales_order_items : "phát sinh doanh số"
    products ||--o{ inventory_location_stocks : "tồn theo địa điểm"
    products ||--o{ inventory_adjustments : "nhật ký điều chỉnh tồn"

    ml_suite_runs ||--o{ ml_historical_forecasts : "lưu kết quả dự báo"
    ml_suite_runs ||--o{ ml_registry_events : "phê duyệt / thu hồi"

    decision_proposals ||--o{ decision_alert_reviews : "xác nhận xử lý"
    anomaly_events ||--o{ anomaly_feedback_labels : "gắn nhãn kiểm tra"
    alert_events ||--o{ alert_operational_tasks : "chuyển giao việc"

    ai_conversations ||--|{ ai_conversation_messages : "lưu hội thoại & kiểm số"
    ai_conversations ||--o{ ai_request_traces : "nhật ký gọi AI"
    knowledge_documents ||--o{ knowledge_document_chunks : "phân đoạn trích dẫn"

    report_templates ||--o{ report_export_runs : "lịch sử xuất XLSX/CSV"
    auth_users ||--o{ central_audit_events : "nhật ký kiểm toán"
```

### Tóm tắt ranh giới các bảng giữ lại ở chế độ mở rộng (`RETAINED_DEPENDENCY`)

| Nhóm bảng trong PostgreSQL (`208` bảng tổng) | Trạng thái sau thu gọn | Vai trò |
|---|---|---|
| **Cốt lõi đồ án:** `auth_*`, `org_*`, `products`, `inventory_*`, `sales_*`, `ml_*`, `decision_*`, `anomaly_*`, `alert_*`, `ai_*`, `knowledge_*`, `report_*`, `dashboard_*`, `quality_*`, `central_audit_events`, `platform_jobs`, `job_schedules` | **ACTIVE_CORE** | Phục vụ trực tiếp 6 nhóm điều hướng chính và luồng 7 chặng trọng tâm |
| **Mở rộng theo ngữ cảnh:** `stock_ledger_*`, `stock_transfers*`, `purchase_*`, `suppliers*`, `replenishment_*`, `sale_line_cost_snapshots`, `what_if_scenarios*`, `simulation_*` | **CONTEXTUAL_EXTENSION** | Truy cập theo ngữ cảnh (`/inventory`, `/purchasing`, `/replenishment`, `/finance`, `/scenarios`) |
| **Bảo toàn schema/API cũ:** `customer_*`, `marketing_*`, `recommender_*`, `causal_*`, `tenants*`, `saas_*`, `mobile_*`, `identity_*`, `lakehouse_*`, `source_*` | **RETAINED_DEPENDENCY** | Giữ nguyên migration & tương thích ngược DB/API; không mở rộng thêm trong phạm vi đồ án |
