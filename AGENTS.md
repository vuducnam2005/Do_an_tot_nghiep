# AGENTS.md — Quy Tắc Trung Tâm Cho Coding Agents

> Tài liệu này định nghĩa quy tắc kỹ thuật, kiến trúc và kỷ luật phát triển cho toàn bộ dự án **Retail Decision AI**. Mọi AI coding agent và kỹ sư tham gia dự án phải tuân thủ nghiêm ngặt trước khi đọc, chỉnh sửa hoặc tạo mới mã nguồn.
tuyệt đối ko được tắt tiến trình chạy của 9 router http://localhost:20128/
---

## 1. Project Context

- **Tên đồ án:** Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.
- **Tên sản phẩm (tạm thời):** Retail Decision AI.
- **Mục tiêu sản phẩm:** Cung cấp nền tảng phân tích kinh doanh bán lẻ, chuẩn hóa dữ liệu bán hàng, trực quan hóa chỉ số vận hành và chuẩn bị hạ tầng dự báo/ra quyết định có kiểm chứng.
- **Kiến trúc chính thức:** **Modular Monolith** với một Backend Python/FastAPI duy nhất phục vụ cả Web App hiện tại và Mobile App trong tương lai.
  - **Web App:** Next.js (App Router) + TypeScript strict + Tailwind CSS + shadcn/ui + Lucide Icons + Recharts.
  - **Backend chính:** Python 3.11+ + FastAPI + Pydantic (`/api/v1`).
  - **Operational Database:** PostgreSQL 18 (`SQLAlchemy 2.0` + `Alembic` migrations `20261122_0001..20261123_0006` + `psycopg[binary]`) lưu dữ liệu vận hành (`auth_users`, `auth_sessions`, `sales_*`, `products`, `inventory_*`, `decision_alert_reviews`), tách biệt với DuckDB/Parquet của tầng phân tích.
  - **Analytical Data Layer:** Lightweight Medallion Lakehouse (`Bronze -> Silver -> Gold`) sử dụng Python + DuckDB + Apache Parquet theo `source_namespace` (không tự dựng Spark/Kafka/Airflow/MinIO/Iceberg sớm).
  - **AI/ML:** Python + Pandas + Scikit-learn (`app/ml/`) và Google Gemini grounded analytics qua local OpenAI-compatible gateway (`app/ai/`, trả lời giữ `UNVERIFIED_LLM_OUTPUT`) tích hợp trực tiếp trong tiến trình FastAPI.
  - **Mobile tương lai:** React Native + Expo, dùng chung API contract `/api/v1` của FastAPI.
- **Phạm vi hiện tại (cập nhật factual context theo `BASE-40` ngày `2026-11-24`, giữ lịch sử Phase 01–02):**
  - Đã triển khai trong source: Web App Next.js (`/login`, `/change-password`, `/dashboard`, `/analytics`, `/reports`, `/data-quality`, `/sales`, `/products`, `/forecasting`, `/decisions`, `/assistant`, `/settings`), FastAPI Modular Monolith `/api/v1` (`46` paths / `49` operations), PostgreSQL Auth/RBAC 4 vai trò (`admin`, `manager`, `analyst`, `viewer`), Sales CSV 2 bước + `SalesImportWorker`, Gold versioned snapshot, ML dự báo tổng doanh thu H=7 (`target-aware-h7-v1`, `SPLIT_CONFORMAL`), Decisions dựa trên quy tắc, Reports CSV/In PDF, và Gemini AI grounded summary.
  - Kế hoạch v4 (`docs/orchestration/PRODUCT_PLAN_V4.md`) đã lập lộ trình mở rộng 45 prompt và ma trận `D01–D20`; dữ liệu hiện hành là nguồn tổng hợp có cấu trúc `DEMO_SYNTHETIC_DATA`.
- **Những tính năng CHƯA được triển khai (`NOT_IMPLEMENTED`):**
  - Mobile App (`apps/mobile` chưa khởi tạo).
  - Nguồn dữ liệu doanh nghiệp thật (`REAL_DATA` — chưa có dữ liệu doanh nghiệp xác nhận).
  - Các phân hệ mở rộng theo lộ trình v4 chưa code: Tổ chức/Chi nhánh chuẩn hóa `store_id` (`ORG-45`), Semantic Metric Engine (`METRIC-41`), Sổ kho giao dịch/Nhà cung cấp/Mua hàng/Hoàn trả/Lợi nhuận (`STOCK-28`..`FINANCE-31`), Khách hàng/Marketing/Recommender/Causal, Anomaly Engine/Notification Inbox, What-if/Scenario, RAG/Product Agents/Numeric Verifier (`validate_provider_answer` hiện chỉ kiểm non-empty/length), SaaS multi-tenant/SSO/MFA, và chứng minh remote CI live (`.github/workflows/ci.yml` chỉ là cấu hình CI chưa có bằng chứng chạy live trên GitHub Actions).

---

## 2. Architecture & Technology Rules

1. **Python là ngôn ngữ Backend chính xuyên suốt dự án.** Tuyệt đối không tự tạo thêm Backend bằng NestJS, Express, hoặc ASP.NET Core.
2. **Node.js** chỉ phục vụ phát triển/vận hành Next.js và các công cụ CLI phát triển (lint, test, skills).
3. **Tổ chức FastAPI theo Modular Monolith:** Khi phát triển từng nghiệp vụ, tổ chức rõ theo các module `auth`, `products`, `sales`, `analytics`, `forecasting`, `recommendations`. Không tạo sẵn module rỗng trước khi cần.
4. **Tái sử dụng API cho Mobile App:** Mọi endpoint nghiệp vụ phải đặt dưới `/api/v1`, độc lập với giao diện Web, có schema Pydantic rõ ràng và không phụ thuộc cookie/HTML của Next.js.
5. **Frontend Next.js:**
   - Bật TypeScript `strict: true`.
   - Ưu tiên **Server Components** khi phù hợp.
   - Chỉ dùng `'use client'` cho các component thực sự cần state, event handler hoặc thư viện trình duyệt (ví dụ biểu đồ Recharts, state fetch tương tác).
   - Không truy cập database hoặc đọc file dữ liệu nhạy cảm trực tiếp từ trình duyệt.
   - Không trộn logic tính toán nghiệp vụ bán lẻ vào UI component.
6. **AI tích hợp trong Python:** Khi triển khai AI ở phase sau, giữ trong tầng Python (Pandas/Scikit-learn) cùng Backend chính; chỉ tách service riêng khi có lý do kỹ thuật rõ ràng.
7. **Không triển khai Mobile App** trong Phase 01.
8. **Cổng chạy local đã chốt theo người dùng:** giao diện duy nhất tại `http://127.0.0.1:3000`, FastAPI nội bộ tại `127.0.0.1:8000`. Không tự đổi sang 3001/3002 hoặc đưa link preview khác cổng cho người dùng. Khi cổng bận, xác định đúng tiến trình dự án để dùng lại/khởi chạy lại, không tự kill ứng dụng khác và không mở thêm một bản song song. Kiểm thử tự động có thể dùng cổng tạm cô lập nhưng không dùng cổng đó làm địa chỉ giao diện bàn giao.
9. **Địa chỉ triển khai công khai đã chốt (2026-12-14): `https://retail.ducnamdev.site`.** Mọi prompt có yêu cầu triển khai/deploy phải ghi rõ tên miền này làm đích bàn giao.
   - Triển khai ứng dụng bằng Docker trên **PC Server** (SSH alias `server-pc`), qua Cloudflare named tunnel `retail`; laptop là máy phát triển và điều khiển.
   - Tái sử dụng hạ tầng đang có. Không tự thay subdomain hoặc tạo link Quick Tunnel mới để thay địa chỉ chính thức, trừ khi người dùng yêu cầu.
   - Sau mỗi lần deploy, kiểm tra HTTPS tại `/login`, chuyển hướng bảo vệ `/dashboard`, trạng thái web/API và các luồng bị ảnh hưởng. Chỉ báo thành công đối với những kiểm tra thực sự đã chạy; ghi rõ nếu chưa xác minh được sau đăng nhập.
   - Giữ dữ liệu, khóa bí mật, dịch vụ khác và tiến trình 9router. Đọc `docs/RETAIL_DOMAIN_SETUP.md` để biết cấu hình máy chủ, tunnel, kết quả đã xác minh và cách khôi phục; kiểm tra trạng thái thực tế trước khi áp dụng thay đổi.

---

## 3. Code Quality Rules

1. Đặt tên biến, hàm, module, schema rõ nghĩa theo đúng miền bài toán.
2. Mỗi function và component chỉ đảm nhiệm một trách nhiệm cụ thể, cấu trúc nông, dễ đọc.
3. Không dùng `any` tùy tiện trong TypeScript (tránh `as any`, `@ts-ignore`).
4. Không cài dependency mới nếu thư viện hiện có đã giải quyết tốt.
5. Không tạo lớp abstraction, generic factory hoặc pattern phức tạp trước khi có nhu cầu thực sự (YAGNI / KISS).
6. Không giữ lại code chết, import thừa, `console.log` debug hoặc lỗi ESLint/TypeScript.
7. Không sửa hoặc xóa code đang có khi chưa đọc và hiểu ngữ cảnh liên quan.

---

## 4. UI/UX Rules

1. Định hướng thẩm mỹ: **Professional Retail Analytics Platform / Enterprise SaaS Dashboard** (giao diện sáng, tương phản rõ, khoảng trắng hợp lý, không làm landing page quảng cáo).
2. Toàn bộ giao diện hướng tới người dùng cuối phải dùng **tiếng Việt đúng chính tả**.
3. Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md` và `docs/BRAND_GUIDELINES.md` trước khi chỉnh sửa giao diện; tuân thủ bảng màu/tokens và không chọn màu sắc hoặc kích thước tùy tiện.
4. Icon (`lucide-react`) phải thống nhất về kích thước (`16px`/`20px`), nét, màu sắc và khoảng cách.
5. Bắt buộc xử lý đủ 3 trạng thái cho mọi khối dữ liệu API: **Loading**, **Empty**, **Error** (bao gồm khi Backend ngừng chạy).
6. Không tạo nút bấm, dropdown hoặc bộ lọc giả không có hành vi thực tế.
7. Responsive đầy đủ trên desktop, tablet và mobile browser; hỗ trợ keyboard navigation và `focus-visible`.

---

## 5. API Rules

1. Mọi API nghiệp vụ phải gắn version `/api/v1/...` (trừ `/health`).
2. Có Pydantic request/response schema rõ ràng và OpenAPI documentation tự động từ FastAPI.
3. Validate chặt chẽ dữ liệu đầu vào và tham số query.
4. Chuẩn hóa error response nhất quán; **không bao giờ** trả stack trace, đường dẫn hệ thống nội bộ hoặc secret về client.
5. Không thay đổi API contract đang dùng khi chưa kiểm tra tác động tới Frontend (và hợp đồng API dùng chung tương lai với Mobile).
6. Không tạo đăng nhập giả, token giả hoặc cơ chế bảo mật giả. Nếu chưa có Auth, ghi rõ `NOT_IMPLEMENTED`.

---

## 6. Data & AI Rules

1. **Phân biệt rạch ròi 3 loại dữ liệu & nguồn gốc:** `REAL_DATA` (dữ liệu thực tế đã xác nhận), `DEMO_SYNTHETIC_DATA` (dữ liệu mẫu giả lập), `EXTERNAL_RESEARCH_DATA` (dữ liệu nghiên cứu ngoài) và kết quả dự báo AI.
2. **Cập nhật theo yêu cầu trực tiếp mới nhất của người dùng (2026-11-22):** Không hiển thị badge/chú thích “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic” hoặc “mock” trên UI sản phẩm, kể cả header/footer/login/KPI/tooltip/thông báo. Dùng copy nghiệp vụ trung tính; mọi tính năng runtime phải nối Backend/nguồn cấu hình thật, không mock fallback hoặc KPI hardcode. Vẫn giữ classification/provenance chính xác trong API structured metadata, manifest/lineage, context AI, tests và hồ sơ kỹ thuật/nghiên cứu; không đổi dữ liệu tổng hợp thành `REAL_DATA` hoặc `is_demo=false` chỉ để ẩn nhãn. Không tự khẳng định dữ liệu là nguồn doanh nghiệp đã xác nhận; nếu được hỏi nguồn gốc phải trả lời đúng. Quy tắc này thay thế yêu cầu gắn nhãn UI trước đây, không thay đổi dữ liệu gốc hay định nghĩa KPI.
3. **Quy tắc Medallion Lakehouse (Phase 02):**
   - Không sửa file gốc hoặc ghi đè âm thầm batch Bronze lịch sử.
   - Không xóa âm thầm bản ghi lỗi ở Silver; tách ra `rejected_records` kèm báo cáo chất lượng.
   - Không chạy batch pipeline nặng trực tiếp bên trong HTTP request của FastAPI; không ghi đè Gold đang hoạt động nếu bước validation/staging thất bại.
   - Không gọi Lightweight Lakehouse (DuckDB + Parquet cục bộ) là Full Production Data Lakehouse khi chưa có table format/catalog/object storage.
4. **Không bịa số liệu**, không tự khẳng định định nghĩa KPI là nghiệp vụ thực tế đã được doanh nghiệp phê duyệt nếu chưa xác nhận — mọi giả định phải ghi trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
5. **Không gọi thống kê cộng/trừ đơn giản là Trí tuệ nhân tạo (AI).**
6. **Không giả mạo mô hình AI hay độ chính xác dự báo.** Khi nghiên cứu/triển khai AI ở phase sau, bắt buộc có baseline so sánh, phòng ngừa data leakage, và chỉ số đánh giá phù hợp (MAE, RMSE, MAPE).

---

## 7. Testing Rules

1. Mọi thay đổi ở Backend phải đi kèm kiểm thử `pytest` (endpoint, schema, quy tắc tính toán, edge cases rỗng/lỗi).
2. Mọi thay đổi giao diện quan trọng phải kiểm tra cả `lint`, `typecheck`, `build` và kiểm tra trực tiếp trên trình duyệt (Playwright CLI / Playwright).
3. Không sửa lỗi bằng cách tắt, skip hoặc hạ chuẩn test.
4. **Tuyệt đối không báo PASS nếu chưa thực sự chạy lệnh kiểm thử và quan sát kết quả sau lần sửa cuối cùng.**

---

## 8. Git & Security Rules

1. Không tự động `git push` hoặc `git push --force`.
2. Không ghi đè thay đổi của người dùng nếu chưa kiểm tra `git status` / `git diff`.
3. Không commit `.env`, API key, token, password, `node_modules`, `.venv`, logs hoặc build artifacts.
4. Không thay đổi cấu hình global của hệ thống, hook bảo mật, thông tin đăng nhập hoặc endpoint mặc định của coding agent một cách âm thầm.
5. Nếu một thao tác cần xác thực tài khoản, API key hoặc phê duyệt bảo mật, dừng bước đó và ghi trạng thái `PENDING_USER_ACTION`.
6. **Ưu tiên bảo mật do người dùng xác nhận:** Mọi kế hoạch, prompt và triển khai tiếp theo phải thiết kế bảo mật ngay từ đầu. Không đổi kiểm soát truy cập, bảo vệ dữ liệu hoặc tính toàn vẹn thanh toán để lấy tốc độ phát triển/tính năng; yêu cầu này là tiêu chí nghiệm thu, không phải tuyên bố hệ thống hiện tại đã được kiểm chứng an toàn.
7. Áp dụng quyền tối thiểu và từ chối mặc định tại Backend theo danh tính, doanh nghiệp và chi nhánh. Kiểm tra cả tài nguyên chi tiết, báo cáo, hội thoại, sự kiện realtime và tệp; không chỉ ẩn UI. Danh tính khách hàng công khai phải tách khỏi quyền nhân viên nội bộ. Không dùng `source_namespace` nguồn dữ liệu để thay thế kiểm tra quyền tenant/chi nhánh.
8. Với thương mại điện tử: giá/tổng tiền do server tính; chỉ xác nhận thanh toán từ webhook/đối soát hợp lệ, có kiểm chữ ký, số tiền, tiền tệ và chống xử lý trùng. Không tin redirect của trình duyệt hoặc ảnh chuyển khoản. Không lưu số thẻ/CVV; dùng giải pháp thanh toán của nhà cung cấp phù hợp. Các thao tác hoàn tiền, thay quyền, đổi tài khoản nhận tiền cần kiểm soát và audit theo mức nhạy cảm.
9. Bảo vệ phiên, dữ liệu khách hàng, secret và tệp đính kèm; giới hạn upload và chống lạm dụng các API công khai. Không ghi nội dung nhạy cảm vào log/URL/cache công khai hoặc gửi cho AI vượt quyền. Quyền CSKH toàn chuỗi không tự mở quyền đọc hội thoại riêng nội bộ.
10. Trước khi phát hành phần bị ảnh hưởng, kiểm tra truy cập chéo tài khoản/chi nhánh, phiên bị thu hồi, tệp trái quyền và các ranh giới thanh toán liên quan. Lỗi cho phép truy cập/sửa dữ liệu hoặc ghi nhận tiền trái phép phải được xử lý trước khi bật chức năng đó; không bỏ qua kiểm tra hoặc báo “bảo mật tuyệt đối”. Sao lưu và khả năng khôi phục phải phù hợp dữ liệu mới được bổ sung.

---

## 9. Documentation Rules

1. Cập nhật tài liệu kiến trúc (`docs/ARCHITECTURE.md`) và quyết định kỹ thuật (`docs/DECISIONS.md`) khi có thay đổi nền tảng.
2. Ghi lại tiến độ thực tế sau mỗi phase trong `docs/PROJECT_STATUS.md`.
3. Ghi rõ câu hỏi nghiệp vụ và giả định chưa xác nhận trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
4. Duy trì chính xác bảng trạng thái tools/skills trong `docs/SKILLS_REGISTRY.md` (chỉ ghi `VERIFIED` sau khi đã kiểm chứng thực tế).

---

## 10. Agent Response Rules

Sau khi hoàn thành một nhiệm vụ, báo cáo rõ ràng và trung thực:
1. **Đã làm gì** (tóm tắt kết quả thực tế).
2. **Những file đã tạo/sửa** (kèm đường dẫn cụ thể).
3. **Những lệnh đã chạy**.
4. **Kết quả kiểm thử** (Pass/Fail chính xác theo output thực tế, nêu rõ những mục chưa chạy nếu có).
5. **Những vấn đề còn tồn tại / Blocker**.
6. **Bước tiếp theo được đề xuất**.
