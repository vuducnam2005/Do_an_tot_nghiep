# Tiến độ thực thi — `KNOWLEDGE-51`: RAG tài liệu có quyền và trích dẫn

- **Thứ tự v4:** `22 / 45` (`Đợt E — Conversational AI, RAG & Agents`)
- **Trạng thái:** **`READY_FOR_REVIEW`** *(hoàn tất M0–M6, chưa tự gán `USER_APPROVED`)*
- **Phụ thuộc đã kiểm chứng bằng code & DB:**
  - `10 LAKE-59`: `services/api/app/modules/lakehouse/{dictionary,service,router}.py`, `/lakehouse` (`20261124_0012`).
  - `20 ASSISTANT-35`: `services/api/app/ai/{models,conversational_schemas,conversational_service,tools,verifier}.py`, `D19` `AssistantOverviewCard` (`20261125_0020`).
  - `21 LLMOPS-60`: `services/api/app/ai/{llmops_models,llmops_schemas,llmops_service,eval_suite}.py`, cache gắn quyền/phạm vi/phiên bản, nhật ký ẩn danh (`20261125_0021`).

## Nhật ký M0 — Khảo sát & Kiểm tra Điều kiện Tiên quyết (`DONE`)
- Đọc đầy đủ `AGENTS.md`, `22-KNOWLEDGE-51-rag-knowledge.md`, `PROMPT_RULES.md`, `FEATURE_BACKLOG_V3.md` (§10, §21, §22), `DASHBOARD_OVERVIEW_SPEC_V4.md` (`D01`, `D19`), `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, ảnh tham chiếu dashboard và các skill liên quan.
- Khảo sát hiện trạng `ROLE_PERMISSIONS`, `AllowlistedToolExecutor` (hiện có 5 công cụ chỉ đọc), `EvidenceLedger` + `verify_grounded_assistant_output`, `ai_response_cache`, `bff.ts`, `redirect.ts`, `nav-items.ts`, `assistant-view.tsx`, `assistant-overview-card.tsx`.
- Kiểm tra tiến trình nền: `9router` tại `http://localhost:20128/` đang hoạt động bình thường (tuyệt đối giữ nguyên, không chạm tới cổng `20128`).

## Nhật ký M1 — Thiết kế Kiến trúc & Hợp đồng Dữ liệu (`DONE`)
1. **Phân quyền & Điểm gắn API (`/api/v1/knowledge/*` + tích hợp `/api/v1/ai/*`):**
   - Bổ sung quyền `knowledge:view` (`admin`, `manager`, `analyst`, `viewer`) và `knowledge:manage` (`admin`, `manager`); người dùng có `assistant:use` được tạo ghi chú cá nhân (`USER_UPLOADED_NOTE`) tự động khóa riêng tư `acl_mode='USERS'` và `trust_tier='UNVERIFIED_USER_UPLOAD'`.
2. **Mô hình lưu trữ PostgreSQL (`20261125_0022_create_knowledge_rag_tables.py`):**
   - `knowledge_documents`: mã tài liệu, phân loại nghiệp vụ, kênh khởi tạo (`SYSTEM_SEEDED`, `LIBRARY_UPLOAD`, `CHAT_ATTACHMENT`), mức tin cậy (`GOVERNED_SYSTEM_SOURCE`, `INTERNAL_OPERATIONAL_DOC`, `UNVERIFIED_USER_UPLOAD` — ràng buộc cứng ở mức CSDL không cho tài liệu từ hội thoại/người dùng tự thành nguồn kiểm chứng chuẩn), `acl_mode` (`ALL_USERS`, `ROLES`, `USERS`), `required_permission`, `location_id` (`ORG-45`), `requires_all_locations_scope`, thời hạn lưu trữ `retention_days`/`expires_at`, xóa mềm/xóa vĩnh viễn.
   - `knowledge_document_versions`: phiên bản bất biến (`v1, v2, ...`), `content_sha256`, `page_count`, `chunk_count`, trạng thái quét bí mật (`CLEAN` | `REDACTED_PII`), partial unique index bảo đảm tối đa 1 phiên bản `ACTIVE` cho mỗi tài liệu.
   - `knowledge_document_chunks`: đoạn nội dung kèm tọa độ chính xác `(version_number, page_number, section_code, heading_vi, chunk_index)`, liên kết chéo `linked_metric_ids_json` và cờ `contains_injection_pattern`.
   - `knowledge_eval_runs`: lưu kết quả đánh giá chất lượng truy xuất và trích dẫn (`Recall@3`, `Precision@3`, `MRR`, tỷ lệ cách ly ACL, tỷ lệ vô hiệu hóa tiêm chỉ dẫn trong tài liệu, độ chính xác phiên bản/trang/đoạn trích dẫn).
3. **Chiến lược Truy xuất Kết hợp (`HYBRID_BM25_TFIDF_V1`) & Rào chắn Bảo mật:**
   - Quét bí mật nghiêm ngặt khi nạp tài liệu (`422 KNOWLEDGE_SECRET_DETECTED` khi phát hiện khóa dịch vụ, chuỗi kết nối CSDL, mã phiên, khóa riêng tư; ẩn danh tự động email/SĐT/mã đơn thô).
   - Thực thi ACL + RBAC + `ORG-45` **trước khi truy xuất**, gắn `knowledge_corpus_signature` **trước khi đọc/ghi bộ nhớ đệm**, và **kiểm tra lại ACL khi trả lời / đọc lịch sử hội thoại**.
   - Tài liệu độc hại chỉ được đối xử như dữ liệu thụ động (`<UNTRUSTED_KNOWLEDGE_EXCERPTS_JSON>`), không bao giờ ghi đè số liệu trong `EvidenceLedger` và không thể kích hoạt SQL/công cụ ngoài danh mục.
4. **Giao diện Tiếng Việt & Nối vào Tổng quan `D19`:**
   - Xây dựng trang `/knowledge` (`Thư viện tài liệu`) đồng thời tích hợp thẻ `?view=knowledge` trong `/assistant`, thẻ trích dẫn tài liệu `[T1], [T2]` (tách bạch với dẫn chứng số liệu `[C1], [C2]`), và nối nguồn tài liệu tham chiếu trực tiếp vào `D19` trên `/dashboard` (0 lượt gọi LLM trả phí khi tải/làm mới).

## Nhật ký M2–M6
- `M2` (Backend RAG, ACL, Secret Scan, Eval): `DONE` — Đã hoàn thiện `knowledge_models.py`, `knowledge_schemas.py`, `knowledge_service.py` (BM25 + Word/Char TF-IDF hybrid, ACL trước retrieve/cache & recheck khi trả lời, quét bí mật, đánh giá 8 tình huống), `knowledge_router.py`, migration `20261125_0022` và `18/18` pytest pass.
- `M3` (Assistant Tool, Verifier & Cache Recheck): `DONE` — Đã nối công cụ thứ 6 `search_governed_knowledge_docs`, `<UNTRUSTED_KNOWLEDGE_EXCERPTS_JSON>`, chặn ghi đè `EvidenceLedger`, cache `corpus_signature`.
- `M4` (Frontend `/knowledge`, `/assistant?view=knowledge` & `D19`): `DONE` — Đã tạo `knowledge-view.tsx`, `/knowledge`, tab `Tài liệu & Quy chuẩn`, thẻ `[T1]/[T2]` trên hội thoại & nối tài liệu nguồn vào `D19` (0 LLM call khi tải/làm mới); `test:unit` (`80/80`), `lint` (`0`), `typecheck` (`0`) PASS.
- `M5` (Kiểm thử `check.ps1` + Chrome Playwright + Live Gemini): `DONE` — `.\scripts\check.ps1 -EnvFile .env.auth.local` thoát `0` (**302 pytest (0 fail/skip)**, **81/81 Web unit**, ESLint `0`, TypeScript `0`, `next build` `25` routes); Chrome Playwright cô lập + Live Gemini qua gateway cục bộ đạt **`9/9` checks `ALL_PASSED`** (`paidAiMutationsDuringPassiveLoad=0`, `8/8` đánh giá RAG, `docCitCount=1`, `0px` tràn ngang tại `768`/`375`, `0` lỗi console/page/HTTP 5xx, `5` ảnh bằng chứng tại `docs/orchestration/evidence/knowledge_51/`).
- `M6` (Nâng cấp DB chuẩn `0022`→`0023`, bật dev runtime & lập hồ sơ bàn giao): `DONE` — DB chuẩn `retail_decision_ai` nâng cấp tuần tự qua `20261125_0022` tới `20261126_0023` (`41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, `0` schema tạm còn sót, `suite_20261125_015345_081834_325dda` & `4/4` SHA-256 nguyên vẹn), dịch vụ `http://127.0.0.1:8000` (`/health`, `/openapi.json` `196` paths / `219` operations) & `http://127.0.0.1:3000` (`/login`) trả `200 OK`, tiến trình `9router` tại `:20128` giữ nguyên; hoàn tất [Handover KNOWLEDGE-51](../handovers/KNOWLEDGE-51.md) và [Evidence](../evidence/KNOWLEDGE-51_RESULTS.json).
