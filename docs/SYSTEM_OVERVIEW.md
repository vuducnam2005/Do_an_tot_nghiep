# Sơ đồ tổng quát — Bán Lẻ Thông Minh

Đối chiếu mã nguồn trong workspace hiện tại. Đây là bản đồ kiến trúc và nghiệp vụ, không phải biên bản nghiệm thu chức năng hay xác nhận phiên bản đang phục vụ trên tên miền public.

Các nhóm chức năng được gom để sơ đồ dễ đọc. Những khối trong Backend là module của cùng một ứng dụng FastAPI, không phải các microservice độc lập.

## 1. Luồng nghiệp vụ toàn hệ thống

```mermaid
flowchart TB
    People["Chủ doanh nghiệp · Quản lý · Nhân viên"] --> Auth["Đăng nhập và kiểm tra quyền<br/>Phạm vi doanh nghiệp / cửa hàng"]
    Auth --> Home["Dashboard phù hợp vai trò<br/>Tình hình kinh doanh và việc ưu tiên"]
    Auth --> Ops["Tác nghiệp bán lẻ<br/>Bán hàng · Sản phẩm · Mua hàng<br/>Nhập / xuất / điều chuyển · Hoàn trả"]
    Ops --> PG[("PostgreSQL<br/>Giao dịch và dữ liệu vận hành")]
    Files["Tệp CSV / Excel<br/>Nguồn kết nối đã cấu hình"] --> Preview["Xem trước · Kiểm tra · Xác nhận nhập"]
    Preview --> PG
    PG --> Worker["Worker nhập / đồng bộ dữ liệu"]
    Worker --> Bronze["Bronze<br/>Giữ dữ liệu nguồn và lịch sử"]
    Bronze --> Silver["Silver<br/>Chuẩn hóa và kiểm tra chất lượng"]
    Silver --> Rejected["Cách ly bản ghi lỗi<br/>Báo cáo và xử lý dữ liệu"]
    Silver --> Gold["Gold<br/>Công bố dữ liệu phân tích hợp lệ"]
    Gold --> Analyze["Phân tích kinh doanh<br/>Doanh thu · Sức bán · Tăng giảm"]
    PG --> Advisor["Cố vấn kinh doanh<br/>Tồn kho · Hạn dùng · Lãi gộp<br/>Cơ hội và rủi ro"]
    Analyze --> Home
    Analyze --> Advisor
    Gold --> Forecast["Mô hình dự báo<br/>Dự báo và đánh giá sai số"]
    Forecast --> Advisor
    Advisor --> AI["Trợ lý AI<br/>Giải thích từ số liệu được cấp quyền<br/>Hậu kiểm số liệu theo từng luồng"]
    Advisor --> Proposal["Đề xuất / Việc cần làm<br/>Nhập thêm · Giảm nhập · Xử lý tồn"]
    AI --> Proposal
    Proposal --> Review["Người có quyền xem xét<br/>Phê duyệt / Từ chối / Yêu cầu bổ sung"]
    Review --> Execute["Thực hiện nghiệp vụ bằng chứng từ<br/>Theo dõi và đối chiếu kết quả"]
    Execute --> Ops
    Analyze --> Reports["Báo cáo<br/>Excel · CSV · In PDF"]
    PG --> Reports
    Auth --> Chat["Trao đổi nội bộ<br/>Tin nhắn · Ảnh · Tệp · Nhóm"]
    Chat <-->|"Thảo luận và chia sẻ thẻ nghiệp vụ"| Proposal
    Chat <-->|"Giải trình và phản hồi"| Closing["Chốt doanh thu cuối ngày<br/>Khai báo thực thu và kiểm tra"]
    Ops --> Closing
    Reports -->|"Chia sẻ theo quyền"| Chat
```

Lưu ý nghiệp vụ:

- Quyền truy cập phải được kiểm tra ở Backend, bao gồm API chi tiết, báo cáo, tin nhắn và tệp đính kèm.
- Bản ghi lỗi được cách ly; dữ liệu Gold đang hoạt động không bị ghi đè khi validation/staging thất bại.
- Các module phân tích có thể đọc Gold hoặc Silver theo loại truy vấn và trạng thái nguồn, không phải mọi truy vấn đều chỉ đọc Gold.
- Tồn kho và hạn dùng có mốc đánh giá riêng; không được trình bày như tồn lịch sử của kỳ doanh thu khi nguồn chưa hỗ trợ.
- Giá vốn thiếu không được thay bằng 0. Lãi gộp không đồng nghĩa lợi nhuận ròng.
- Phê duyệt đề xuất không tự cộng/trừ tồn kho; thay đổi tồn phải đi qua nghiệp vụ và chứng từ tương ứng.
- AI hỗ trợ diễn giải/đề xuất. Người có quyền chịu trách nhiệm quyết định và xác nhận thực hiện.

## 2. Kiến trúc triển khai và lưu trữ

```mermaid
flowchart TB
    Browser["Trình duyệt máy tính / điện thoại"] --> Domain["HTTPS: retail.ducnamdev.site"]
    Domain --> CF["Cloudflare named tunnel: retail"]
    subgraph Server["PC Server — Docker"]
        CF --> Web["Next.js Web + BFF<br/>Dashboard · Cố vấn · Vận hành · Chat"]
        Web -->|"REST /api/v1 + upload / download"| Gate["FastAPI: Xác thực · Quyền · Phạm vi chi nhánh"]
        Gate --> Business["Module nghiệp vụ<br/>Auth / Organization / Sales / Products<br/>Inventory / Purchasing / Finance / Branch Ops"]
        Gate --> Analytics["Module phân tích<br/>Metrics / Analytics / Reports / Quality<br/>Forecast / Advisor / Decisions / Alerts"]
        Gate --> Messaging["Module Messaging<br/>Hội thoại · Thành viên · Tin nhắn · Tệp"]
        Messaging -->|"Sự kiện SSE qua BFF"| Web
        Business --> PG[("PostgreSQL<br/>Phiên đăng nhập · Quyền · Giao dịch<br/>Workflow · Tin nhắn · Sự kiện")]
        Analytics --> PG
        Messaging --> PG
        Business --> Jobs["Worker nền<br/>Import / Publish / Jobs / Export"]
        Jobs --> Lake[("DuckDB + Parquet<br/>Bronze / Silver / Gold<br/>Manifest và snapshot")]
        Analytics --> Lake
        Jobs --> Artifacts[("Artifact<br/>Mô hình dự báo · Báo cáo")]
        Analytics --> Artifacts
        Messaging --> Attachments[("Kho tệp riêng có kiểm quyền<br/>Ảnh · Tệp đính kèm")]
        Analytics --> AiService["AI service<br/>Ngữ cảnh theo quyền và hậu kiểm"]
        AiService --> Router["9router hiện hữu<br/>OpenAI-compatible gateway"]
    end
    Router --> Gemini["Gemini từ nhà cung cấp"]
    Mobile["Ứng dụng Mobile / Expo<br/>Có mã nguồn; chưa xác minh phát hành"] -.->|"Dùng API contract chung"| Gate
```

Web và FastAPI là hai tiến trình ứng dụng. Các khối nghiệp vụ/phân tích/chat trong sơ đồ vẫn thuộc cùng Backend Modular Monolith. Worker hiện có chạy theo vòng đời ứng dụng; sơ đồ không ngụ ý đã tách thành cụm dịch vụ riêng. Kho tệp, artifact và các lớp dữ liệu là các nhóm lưu trữ logic, không ngụ ý mỗi nhóm có một server riêng.

## 3. Luồng vận hành và trao đổi giữa hai cấp

```mermaid
sequenceDiagram
    actor Manager as Quản lý cửa hàng
    participant Dash as Dashboard cửa hàng
    participant Ops as Đề xuất / Chốt sổ
    participant Chat as Trao đổi nội bộ
    actor Owner as Chủ doanh nghiệp / Người duyệt
    participant Stock as Nghiệp vụ / Chứng từ

    Manager->>Dash: Xem tình hình và việc ưu tiên trong phạm vi được giao
    Dash-->>Manager: Sức bán, tồn kho, hạn dùng và số liệu được phép
    Manager->>Ops: Lập đề xuất hoặc gửi chốt doanh thu cuối ngày
    Ops-->>Manager: Lưu trạng thái và lịch sử
    Manager->>Chat: Gửi thẻ công việc, ảnh hoặc tài liệu
    Chat-->>Owner: Tin mới theo quyền hội thoại
    Owner->>Chat: Trao đổi hoặc yêu cầu giải trình
    Chat-->>Manager: Phản hồi cập nhật qua SSE
    Owner->>Ops: Duyệt / Từ chối / Yêu cầu bổ sung theo workflow
    Ops-->>Manager: Kết quả xử lý và việc tiếp theo
    alt Đề xuất được duyệt và cần thực hiện
        Manager->>Stock: Thực hiện qua nghiệp vụ và chứng từ hợp lệ
        Stock-->>Ops: Gắn kết quả và căn cứ thực hiện
        Owner->>Ops: Kiểm tra kết quả theo quyền
        Stock-->>Dash: Dữ liệu mới phục vụ lần tải / cập nhật tiếp theo
    end
```

Chat không thay thế hành động phê duyệt. Tin nhắn “đồng ý” hoặc reaction không tự chạy nghiệp vụ. Các hành động có thể thay đổi dữ liệu vẫn qua API, kiểm quyền và transaction của workflow.

## 4. Luồng hỗ trợ quyết định bằng AI

```mermaid
flowchart TB
    Q["Người dùng đặt câu hỏi<br/>Kèm kỳ / cửa hàng / sản phẩm"] --> Scope["Kiểm tra phiên đăng nhập<br/>Quyền đọc dữ liệu và giá vốn"]
    Scope --> Facts["Lấy số liệu có căn cứ<br/>Phân tích · Tồn kho · Dự báo · Workflow"]
    Facts --> Context["Xây ngữ cảnh và dẫn chứng<br/>Không đưa secret vào nội dung gửi"]
    Context --> Gateway["9router → Gemini"]
    Gateway --> Check["Hậu kiểm câu trả lời<br/>Theo cơ chế của từng endpoint"]
    Check --> Result["Nhận định · Dẫn chứng<br/>Hành động cân nhắc · Giới hạn"]
    Result --> Person["Người có quyền xem xét"]
    Person --> Proposal["Tạo đề xuất / Giao việc qua workflow"]
```

Mức hậu kiểm khác nhau giữa các luồng AI. Việc kiểm chứng con số không chứng minh mọi nhận định định tính hoặc quan hệ nhân quả đều đúng. Sơ đồ không xác nhận toàn bộ endpoint AI đã đạt cùng một cấp kiểm chứng.

## 5. Căn cứ và trạng thái đối chiếu

Nguồn đọc chính:

- `services/api/app/main.py`: đăng ký các router, gồm `branch_ops`, `advisor`, `health`, `messaging`, `mobile` và các phân hệ nghiệp vụ/phân tích.
- `services/api/app/modules/sales/worker.py`: nhập dữ liệu và xây/publish các lớp phân tích.
- `services/api/app/modules/jobs/worker.py`: công việc nền, dự báo và xuất báo cáo.
- `services/api/app/modules/messaging/{router,realtime,attachments}.py`: API chat, sự kiện lưu PostgreSQL và SSE, xử lý tệp riêng.
- `apps/web/src/app/api/v1/messages/stream/route.ts`: chuyển tiếp SSE qua BFF bằng session HttpOnly.
- `apps/web/src/components/dashboard/store-manager-ops-section.tsx`: khối tác nghiệp cửa hàng và liên kết trao đổi.
- `services/api/app/modules/analytics/executive_xlsx_builder.py`: workbook quản trị nhiều sheet.
- `apps/mobile/package.json`: có ứng dụng Expo trong workspace.
- `infra/compose.deploy.yml`: Web/API/PostgreSQL và storage messaging trên volume dữ liệu.
- `docs/DEPLOYMENT_2026-12-15.md`: tài liệu bản triển khai gần nhất được đọc; không thay thế kiểm tra runtime trực tiếp.

Chat, Dashboard quản lý và Excel quản trị đã có mã nguồn trong lần đối chiếu này. Không sử dụng những đoạn lịch sử trong tài liệu cũ ghi “chưa có” để kết luận trạng thái hiện tại. Chưa chạy lại kiểm thử, migration hoặc xác minh public trong tác vụ vẽ sơ đồ.

Chỉ tạo tài liệu sơ đồ này; không chỉnh sửa source ứng dụng, dữ liệu, cấu hình triển khai hoặc tiến trình đang chạy.
