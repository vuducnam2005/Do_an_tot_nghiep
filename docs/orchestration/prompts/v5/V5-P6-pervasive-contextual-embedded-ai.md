# V5-P6 — AI Len Lỏi Từng Ngóc Ngách (Pervasive Contextual Embedded AI)

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 6** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): xây dựng tầng **Contextual Embedded AI dùng chung** gồm 11 Server-Side `PageContextCollector`, endpoint `GET /api/v1/ai/contextual-suggestions` & `POST /api/v1/ai/contextual-insight`, và bộ UI tái sử dụng (`PageAiInsightBar` + `ContextualAiDrawer` phím tắt `Alt+A` + `InlineEntityAiButton`) phủ toàn bộ **11 trang có dữ liệu** — phân tích trực tiếp ngay tại trang đó khi có data, **0 lượt gọi LLM thụ động**, cache SHA-256 và hậu kiểm `VERIFIED_GROUNDED`.

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P5.md` (xác nhận `V5-P1..P5` đã `PASS`).
- **Yêu cầu cốt lõi của người dùng:**
  - *“AI len lỏi vào từng ngóc ngách để phân tích trực tiếp tại trang đó khi có data.”*
- **Thành quả cuối GĐ 6:**
  1. Backend thống nhất (`contextual_collectors.py` + `contextual_service.py` + 2 endpoints trong `ai/router.py`) phủ **11 `page_key`**: `dashboard`, `products`, `sales`, `analytics`, `reports`, `forecasting`, `decisions`, `data_quality`, `finance`, `inventory`, `organization`.
  2. Bảo mật chống giả mạo số liệu: client chỉ gửi `page_key`, `filters`, `entity_id`, `preset_id`/`question`; Backend tự truy vấn dữ liệu thực tế theo quyền & phạm vi chi nhánh, kiểm tra `has_data` trước khi gọi LLM, nạp `EvidenceLedger`, cache SHA-256 và kiểm chứng qua `verifier.py`.
  3. Bộ UI sạch đẹp chuẩn `DESIGN.md` (`apps/web/src/components/ai/`) gắn đồng bộ trên toàn bộ các trang có dữ liệu mà không làm rối giao diện hay phình code lặp.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md` và `DESIGN.md`. **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. **0 lượt gọi LLM thụ động (`passivePaidAiCalls == 0`):**
   - `GET /api/v1/ai/contextual-suggestions` chỉ tính tín hiệu định lượng nhanh bằng Python/SQL/DuckDB (`0` LLM call, `< 120ms`).
   - `POST /api/v1/ai/contextual-insight` chỉ được gọi khi người dùng chủ động bấm chip gợi ý, nút `Phân tích AI` hoặc gửi câu hỏi.
3. **Chỉ phân tích khi có dữ liệu (`Data Gate`):** Nếu trang/bộ lọc hiện tại không có bản ghi (`has_data == False`), thanh AI hiển thị trạng thái nhẹ *"Chưa có dữ liệu cho bộ lọc này"* hoặc ẩn nút chạy LLM, và phía Backend trả `status = "NO_DATA"` với `0` lượt gọi Gemini.
4. **Tuân thủ 100% RBAC & Cô lập Chi nhánh:**
   - Ẩn hoàn toàn `PageAiInsightBar`, `ContextualAiDrawer`, `InlineEntityAiButton` với vai trò không có `assistant:use` (`viewer`, `branch_staff`).
   - Mọi `PageContextCollector` đều kiểm tra quyền miền dữ liệu của `page_key` (ví dụ `organization` yêu cầu `org:manage`, `finance` yêu cầu `finance:view_cost`) và ép `UserLocationScope` (`403` chéo chi nhánh).
   - Khóa SHA-256 cache bắt buộc chứa `tenant_key + scope_key + role_cost_visibility + snapshot_id + page_key + filters_hash + entity_id`.

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 6), `docs/orchestration/handovers/V5-P5.md`.
- `services/api/app/ai/{router.py, service.py, schemas.py, verifier.py, llmops_service.py, report_trend_service.py}`
- `apps/web/src/components/layout/app-shell.tsx`
- Các trang sẽ gắn `PageAiInsightBar` / `InlineEntityAiButton`:
  - `apps/web/src/components/products/{products-view.tsx, product-detail-drawer.tsx}`
  - `apps/web/src/components/sales/`
  - `apps/web/src/components/analytics/`
  - `apps/web/src/components/forecasting/`
  - `apps/web/src/components/decisions/`
  - `apps/web/src/components/quality/` (hoặc `data-quality`)
  - `apps/web/src/components/finance/`
  - `apps/web/src/components/inventory/`
  - `apps/web/src/components/organization/organization-view.tsx`
  - `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/api/client.ts`

Áp dụng skills: `retail-api-development`, `retail-frontend-design`, `vercel-react-best-practices`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Server-Side `PageContextCollector` Registry (11 Trang)
1. Tạo `services/api/app/ai/contextual_schemas.py`:
   - `ContextualPageKey = Literal["dashboard", "products", "sales", "analytics", "reports", "forecasting", "decisions", "data_quality", "finance", "inventory", "organization"]`
   - `ContextualFilterPayload` (`extra="forbid"`): `start_date`, `end_date`, `location_id`, `category`, `channel`, `margin_band`, `report_type`, `grain`, `compare_mode`, `q`, `status`, `window_days`.
   - `ContextualSuggestionsResponse`: `page_key`, `has_data`, `context_summary_vi` (VD: *"3 chi nhánh · 41.136 đơn · 30 ngày qua"*), `quick_signals: list[QuickDeterministicSignal]` (tối đa 2 tín hiệu định lượng `0` LLM), `presets: list[ContextualAiPreset]` (3–4 câu hỏi 1 chạm đúng trang).
   - `ContextualAiInsightRequest` & `ContextualAiInsightResponse`: `status` (`ANSWERED`, `NO_DATA`, `AI_NOT_CONFIGURED`), `headline_vi`, `analysis_bullets: list[str]`, `risks_or_watchouts: list[str]`, `recommended_actions: list[str]`, `follow_up_suggestions: list[str]`, `verification_status`, `citations`, `disclaimer`, `snapshot_id`, `cached`, `deep_link_assistant_href`, `generated_at`.
2. Tạo `services/api/app/ai/contextual_collectors.py`:
   - Xây dựng 11 collector sạch, tái sử dụng trực tiếp các service có sẵn (KHÔNG viết lại logic SQL trùng lặp!):
     1. `dashboard`: đọc `branch-overview` + `health-analytics/overview` + top sản phẩm.
     2. `products`: đọc tổng hợp danh mục giá gốc/giá bán/biên lãi, top biên cao, SKU bán lỗ/biên mỏng, tồn thấp; hỗ trợ `entity_id = product_id` để phân tích sâu 1 sản phẩm cụ thể!
     3. `sales`: đọc tổng hợp đơn bán theo bộ lọc, AOV, phân bổ chi nhánh/kênh, batch nhập gần nhất.
     4. `analytics`: đọc `query_deep_analytics` (cầu nối Giá–Lượng, Pareto 80/20, phân bổ danh mục + biên lãi).
     5. `reports`: tái dùng grounding từ `report_trend_service.py`.
     6. `forecasting`: đọc dự báo ML 7/14/30 ngày theo phạm vi (chi nhánh hoặc toàn chuỗi), khoảng tin cậy, sai số WAPE.
     7. `decisions`: đọc cảnh báo/bất thường đang mở, đề xuất ưu tiên; hỗ trợ `entity_id = alert_or_anomaly_id`!
     8. `data_quality`: đọc điểm 4 tiêu chí chất lượng dữ liệu + thống kê `rejected_records`.
     9. `finance`: đọc lợi nhuận gộp thực tế, độ phủ giá vốn, phiếu trả hàng & hàng hỏng.
     10. `inventory`: đọc tồn kho theo chi nhánh/kho, mất cân đối tồn, hàng đang chuyển kho & dưới ngưỡng.
     11. `organization` (chỉ `org:manage`): đọc hiệu suất chi nhánh, trạng thái chốt sổ ngày, đề xuất 2 cấp chờ duyệt.
   - Mỗi collector trả `CollectedPageContext(has_data, has_profit_evidence, context_summary_vi, quick_signals, presets, facts_payload, ledger: EvidenceLedger, snapshot_id)`.

### Bước 4.2 — `contextual_service.py` & Endpoints + BFF Allowlist
1. Tạo `services/api/app/ai/contextual_service.py`:
   - `get_contextual_suggestions(...)`: gọi collector, trả tín hiệu `0` LLM + gợi ý preset.
   - `run_contextual_insight(...)`: kiểm tra quyền + scope → gọi collector → kiểm `has_data` → kiểm SHA-256 cache (`ai_response_cache`) → kiểm LLMOps quota/rate limiter → gọi Gemini qua `9router :20128` với prompt ngắn gọn sắc nét theo từng `page_key` → hậu kiểm `verifier.py(has_profit_evidence=ctx.has_profit_evidence)` → lưu cache & ghi LLMOps trace (`surface="CONTEXTUAL_PAGE_AI"`).
2. Mở 2 endpoint trong `services/api/app/ai/router.py`:
   - `POST /api/v1/ai/contextual-suggestions` (hoặc `GET` với query params chuẩn — dùng `POST` JSON gọn sạch hơn cho bộ lọc đa chiều, vẫn chỉ đọc 100% và `0` LLM call!).
   - `POST /api/v1/ai/contextual-insight`.
3. Đăng ký 2 endpoint trên trong `apps/web/src/lib/auth/bff.ts` và thêm client functions trong `apps/web/src/lib/api/client.ts`.

### Bước 4.3 — Bộ UI Contextual AI Tái Sử Dụng (`apps/web/src/components/ai/`)
1. `contextual-ai-provider.tsx`:
   - Bọc bên trong `AppShell` (chỉ kích hoạt khi user có `assistant:use`).
   - Hỗ trợ phím tắt `Alt + A` để mở/đóng `ContextualAiDrawer` ở bất kỳ trang có dữ liệu nào, kèm nút nhỏ **`AI trang này`** tinh gọn trên thanh Header của `AppShell` khi trang hiện tại đăng ký ngữ cảnh `hasData === true`.
2. `page-ai-insight-bar.tsx`:
   - Giao diện mảnh gọn 1 dòng (border `#DCE5EF`, điểm nhấn `primary-soft #EBF2FF`, icon `Sparkles` `16px`):
     - Hiển thị tóm tắt ngữ cảnh dữ liệu (`context_summary_vi`) + tối đa 1–2 tín hiệu định lượng tức thì (`0` LLM).
     - Hiển thị 3 chip câu hỏi 1 chạm; bấm vào chip nào → mở ngay `ContextualAiDrawer` và chạy phân tích cho chip đó!
     - Tự động ẩn nút chạy khi `hasData === false` (hoặc hiện chú thích gọn *"Chưa có dữ liệu để AI phân tích"*).
3. `contextual-ai-drawer.tsx`:
   - Ngăn kéo trượt ngang bên phải (`w-full sm:w-[440px]`), dùng `useDialogA11y` (hỗ trợ `Escape` & focus-trap), **cho phép vẫn nhìn thấy bảng/biểu đồ trang chính bên trái trên màn hình rộng**.
   - Hiển thị: badge ngữ cảnh trang + chi nhánh + bộ lọc đang đọc; kết quả phân tích chia mục (`Kết luận`, `Phân tích chính`, `Rủi ro cần lưu ý`, `Hành động gợi ý`); badge `✓ Số liệu khớp nguồn đối chiếu` (`VERIFIED_GROUNDED`) + trích dẫn `[C1]`; gợi ý hỏi tiếp; ô nhập câu hỏi nối tiếp (tối đa 3 lượt trong drawer); nút **Sao chép** và **Mở sâu trong Trợ lý AI** (`/assistant?...`).
4. `inline-entity-ai-button.tsx`:
   - Nút icon + chữ siêu gọn (`AI phân tích`) gắn vào:
     - `ProductDetailDrawer` (`/products`) — phân tích biên lợi nhuận & tồn kho của đúng 1 sản phẩm.
     - Dòng cảnh báo / bất thường trên `/decisions` — giải thích nguyên nhân & gợi ý xử lý.
     - Thẻ chi nhánh trên `/organization` (và sẽ gắn vào bảng so sánh chi nhánh trên `/dashboard` ở GĐ 7).

### Bước 4.4 — Gắn `PageAiInsightBar` Phủ Các Trang Dữ Liệu
Gắn đồng bộ `PageAiInsightBar` (kết nối đúng state bộ lọc đang áp dụng + `hasData` thực tế) lên **10 trang hiện có** (`/products`, `/sales`, `/analytics`, `/forecasting`, `/decisions`, `/data-quality`, `/finance`, `/inventory`, `/organization`; riêng `/reports` nối đồng bộ với `EmbeddedReportAiPanel` từ GĐ 4 và `/dashboard` sẽ gắn hoàn chỉnh ở GĐ 7 trong bản redesign!).

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 6)

1. Viết và chạy `services/api/tests/test_contextual_ai_v5.py`:
   - Kiểm đủ **11 `PageContextCollector`** trả đúng `has_data`, `presets`, `EvidenceLedger`.
   - Kiểm **Data Gate**: truyền bộ lọc không có dữ liệu (VD ngày tương lai xa) -> trả `status == "NO_DATA"` và `provider.call_count == 0`.
   - Kiểm **0 LLM thụ động**: gọi `contextual-suggestions` trên 11 trang -> `provider.call_count == 0`.
   - Kiểm **Cache SHA-256**: gọi cùng `contextual-insight` 2 lần -> lần 2 `cached == True`, `provider.call_count == 1`; đổi bộ lọc hoặc đổi chi nhánh -> cache miss đúng.
   - Kiểm **Cô lập chi nhánh & RBAC**: `branch_manager` hỏi `contextual-insight` cho chi nhánh khác → `403`; `branch_manager` gọi `page_key="organization"` → `403`; `branch_staff` / `viewer` → `403`.
2. Chạy trọn bộ Backend `pytest` (`0` fail, `0` skip).
3. Viết unit test `apps/web/tests/unit/contextual-ai-helpers.test.mjs` và chạy `apps/web`: `npm.cmd run test:unit`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`.
4. Kiểm thử live `POST /api/v1/ai/contextual-insight` qua `9router :20128` trên tối thiểu 3 trang (`products`, `sales`, `decisions`) xác nhận `VERIFIED_GROUNDED` và giữ nguyên PID `9router`.
5. Ghi handover tại `docs/orchestration/handovers/V5-P6.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10, kèm bảng kiểm trạng thái 11/11 trang đã tích hợp Contextual AI.
