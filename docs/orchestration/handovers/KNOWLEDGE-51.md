# Bàn Giao Kỹ Thuật — KNOWLEDGE-51: RAG Tài Liệu Có Quyền & Trích Dẫn

- **Mã tác vụ:** `KNOWLEDGE-51` (Thứ tự `22/45` — Đợt E: Conversational AI, RAG & Agents)
- **Ngày hoàn tất:** `2026-11-26`
- **Trạng thái:** **`READY_FOR_REVIEW`** *(chưa tự gán `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Phụ thuộc đã kiểm chứng:** `10 LAKE-59` (`20261124_0012`), `20 ASSISTANT-35` (`20261125_0020`), `21 LLMOPS-60` (`20261125_0021`)
- **Mục tính năng đáp ứng:** `F10-08`, `F22-01`, `F22-02`
- **Khối Tổng quan kết nối:** `D19` (`AssistantOverviewCard` trên `/dashboard` hiển thị tài liệu tham chiếu được phép bên cạnh `metric_references`, 0 lượt gọi LLM trả phí khi tải/làm mới)

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Lược đồ CSDL Quản trị Tài liệu & RAG (`20261125_0022_create_knowledge_rag_tables.py` — 4 bảng):**
   - `knowledge_documents`: lưu siêu dữ liệu tài liệu (`doc_code`, `title_vi`, `summary_vi`, `doc_type`, `origin_channel`, `trust_tier`, `is_verified_academic_source`, `acl_mode` `ALL_USERS|ROLES|USERS`, `required_permission`, `location_id`, `requires_all_locations_scope`, `retention_days` `1..3650`, `expires_at`, xóa mềm `is_deleted`), khóa cứng CheckConstraint không cho phép tài liệu đính kèm hội thoại (`CHAT_ATTACHMENT`) hoặc ghi chú cá nhân (`USER_UPLOADED_NOTE`) tự gắn cờ `GOVERNED_SYSTEM_SOURCE` hoặc `is_verified_academic_source = true`.
   - `knowledge_document_versions`: phiên bản bất biến (`v1, v2, ...`) kèm `content_sha256`, `page_count`, `chunk_count`, `secret_scan_status` (`CLEAN | REDACTED_PII`) và partial unique index `uq_knowledge_doc_single_active_version`.
   - `knowledge_document_chunks`: chia đoạn gắn tọa độ truy xuất `(version_number, page_number, section_code, heading_vi, chunk_index)`, liên kết chéo chỉ số (`linked_metric_ids_json`), đường dẫn nghiệp vụ (`linked_route_href`) và cờ phát hiện mẫu tiêm lệnh (`contains_injection_pattern`).
   - `knowledge_eval_runs`: lưu kết quả đánh giá bộ `8` tình huống tiếng Việt (`krag-vi-v1.0`) đo `Recall@3`, `Precision@3`, `MRR`, `citation_exactness_rate`, `acl_isolation_pass_rate`, `injection_neutralization_rate` và `hallucination_guard_pass_rate`.
2. **Bảo mật Nạp liệu, Truy xuất Kết hợp & Rào chắn Trích dẫn:**
   - **Quét bí mật trước khi lưu (`scan_and_sanitize_document_text`):** chặn cứng `422` khi tài liệu chứa khóa API, chuỗi kết nối CSDL, private key hoặc JWT/bearer token; tự động ẩn danh thư điện tử, số điện thoại và mã đơn thô.
   - **Truy xuất kết hợp (`HYBRID_BM25_TFIDF_V1`) & Cưỡng bức ACL ba tầng:** lọc quyền `knowledge:view` / `knowledge:manage`, ACL danh sách người/vai trò và phạm vi chi nhánh `ORG-45` **trước khi truy xuất đoạn**, gắn `knowledge_corpus_signature` vào khóa bộ nhớ đệm `ai_response_cache` và **tự động vô hiệu cache ngay khi phát hành phiên bản mới/sửa ACL/xóa tài liệu**, đồng thời **kiểm tra lại ACL khi đọc lịch sử hội thoại hoặc trả lời** (`recheck_document_citations_access_in_tx`).
   - **Tích hợp Trợ lý AI (`AllowlistedToolExecutor` công cụ thứ 6):** bổ sung `search_governed_knowledge_docs`; đoạn trích tài liệu được đóng gói trong `<UNTRUSTED_KNOWLEDGE_EXCERPTS_JSON>` như dữ liệu thụ động (vô hiệu chỉ dẫn độc hại trong tài liệu), không bao giờ ghi đè số liệu từ `EvidenceLedger` và phát hành thẻ trích dẫn `[T1], [T2]` trỏ đúng tài liệu/phiên bản/trang/mục tách biệt với dẫn chứng số liệu `[C1], [C2]`.
3. **API REST (10 paths / 11 operations `/api/v1/knowledge/*`) & Giao diện Tiếng Việt:**
   - Mở `GET /workspace`, `GET /overview-references`, `POST /search`, `POST /documents`, `GET /documents/{id}`, `POST /documents/{id}/versions`, `PUT /documents/{id}/governance`, `DELETE /documents/{id}`, `POST /retention/purge-expired`, `POST /eval-runs`, `GET /eval-runs/{eval_run_id}`.
   - Xây dựng trang độc lập `/knowledge` (`Thư viện tài liệu`), tích hợp phân mục `Tài liệu & Quy chuẩn` (`/assistant?view=knowledge`), hiển thị nguồn tài liệu đối chiếu trên khối `D19` `/dashboard`, và gắn nhãn phân biệt rõ tài liệu quy chuẩn nội bộ với ghi chú người dùng (không phải trích dẫn học thuật kiểm chứng).

---

## 2. Danh Sách Tệp Đã Tạo / Sửa

### Backend (`services/api`)
- Tạo mới: `services/api/app/ai/knowledge_models.py`, `services/api/app/ai/knowledge_schemas.py`, `services/api/app/ai/knowledge_service.py`, `services/api/app/ai/knowledge_router.py`, `services/api/migrations/versions/20261125_0022_create_knowledge_rag_tables.py`, `services/api/tests/ai/test_knowledge_51_rag_acl_citations.py`
- Cập nhật: `services/api/migrations/env.py`, `services/api/app/core/errors.py`, `services/api/app/modules/auth/schemas.py`, `services/api/app/ai/tools.py`, `services/api/app/ai/conversational_schemas.py`, `services/api/app/ai/conversational_service.py`, `services/api/app/ai/llmops_service.py`, `services/api/app/main.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`

### Frontend (`apps/web`)
- Tạo mới: `apps/web/src/app/knowledge/page.tsx`, `apps/web/src/components/knowledge/knowledge-view.tsx`
- Cập nhật: `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/auth/redirect.ts`, `apps/web/src/components/layout/nav-items.ts`, `apps/web/src/types/ai.ts`, `apps/web/src/lib/api/client.ts`, `apps/web/src/components/assistant/assistant-helpers.ts`, `apps/web/src/components/assistant/assistant-view.tsx`, `apps/web/src/components/dashboard/assistant-overview-card.tsx`
- Kiểm thử đơn vị: `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/assistant-helpers.test.mjs`, `apps/web/tests/unit/plain-language.test.mjs`

### Tài liệu & Hồ sơ Điều phối (`docs/`)
- Tạo mới: `docs/orchestration/progress/KNOWLEDGE-51.md`, `docs/orchestration/handovers/KNOWLEDGE-51.md`, `docs/orchestration/evidence/KNOWLEDGE-51_RESULTS.json`, và `5` ảnh chụp tại `docs/orchestration/evidence/knowledge_51/`
- Cập nhật: `docs/AI_ASSISTANT.md`, `docs/DECISIONS.md` (`ADR-032`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Bằng Chứng Kiểm Thử & Trạng Thái Hạ Tầng Chuẩn

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **Exit code `0`** — `302/302` Backend `pytest` (`0` fail/skip), `81/81` Web unit tests (`0` fail), ESLint `0`, TypeScript `0`, `next build` `25/25` routes.
- **Chrome Playwright E2E + Live Gemini QA (`docs/orchestration/evidence/knowledge_51/`):** **`9/9` kiểm tra `ALL_PASSED`** trên stack thật (kiểm chứng `D19` `0` lượt LLM khi tải, tìm kiếm + bộ quét bí mật + đánh giá `8/8` `krag-vi-v1.0`, hội thoại Gemini live kết hợp dẫn chứng số liệu + trích dẫn tài liệu `[T1]`, responsive `768`/`375` `0px` tràn ngang, `0` lỗi console/page/HTTP 5xx, `5` ảnh đã rà soát trực quan).
- **CSDL & Dịch vụ chuẩn:** DB `retail_decision_ai` đã nâng cấp tuần tự qua `20261125_0022` tới `20261126_0023` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` schema tạm còn sót, nguyên vẹn `suite_20261125_015345_081834_325dda` và `4/4` SHA-256 Gold/model); `:8000` (`/health`, `/openapi.json` `196` paths / `219` operations) và `:3000` (`/login`) trả `200 OK`; tiến trình `9router` tại `http://localhost:20128/` được giữ nguyên tuyệt đối.

---

## 4. Giới Hạn Hiện Hữu & Bước Tiếp Theo

- **Giới hạn hiện hữu:**
  - Bộ truy xuất dùng mô hình từ khóa + tương đồng TF-IDF ký tự/từ (`HYBRID_BM25_TFIDF_V1`) thuần Python trên PostgreSQL chưa cần `pgvector` ngoài; nguồn dữ liệu phân tích hiện hành là `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`).
  - Direct `google-genai` SDK không qua gateway cục bộ và GitHub Actions remote CI chưa chạy live (`NOT_RUN`).
- **Bước tiếp theo trong cùng Đợt E:** **Prompt 23 — `AGENT-61`: AI Agent có công cụ, phê duyệt và hủy** (đã đồng thời hoàn tất tới `READY_FOR_REVIEW`; bước kế tiếp mở Đợt F là **Prompt 24 — `SCENARIO-37`**).
