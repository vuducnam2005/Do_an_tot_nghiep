# Nghiên cứu thiết kế cho BRAND-UI-07

Ngày **2026-11-22, Asia/Saigon**. Phạm vi: đọc source Web hiện có, ảnh người dùng và tài liệu repo bên ngoài; không sửa ứng dụng, không chạy CLI design.md, không gọi image generation/Gemini.

## Repo người dùng đề xuất

[google-labs-code/design.md](https://github.com/google-labs-code/design.md), commit đã đọc **db977b3c1d1f309269f43d5d17ae828d54bd6ae3**, license repository **Apache-2.0**.

Đã đọc README, [spec](https://github.com/google-labs-code/design.md/blob/db977b3c1d1f309269f43d5d17ae828d54bd6ae3/docs/spec.md), [philosophy](https://github.com/google-labs-code/design.md/blob/db977b3c1d1f309269f43d5d17ae828d54bd6ae3/PHILOSOPHY.md), LICENSE và inventory qua GitHub API. Public npm metadata xác nhận package `@google/design.md` phiên bản **0.4.0**, alias `designmd`, Node>=18. **CLI chưa thực chạy**, không ghi VERIFIED trong registry tools.

Những phần có ích cho dự án:

- DESIGN.md kết hợp lý do thiết kế bằng prose với YAML tokens có giá trị cụ thể, giúp agent duy trì phong cách qua các phiên.
- Các phần Overview, Colors, Typography, Layout, Elevation & Depth, Shapes, Motion & Micro-interaction, Voice & Content Strategy, Components.
- CLI được tài liệu mô tả có lint cấu trúc/token references/contrast, diff giữa phiên bản và export CSS cho Tailwind4 (`css-tailwind`) hoặc DTCG. Trên Windows dùng alias **designmd**, tránh xung đột đuôi `.md`.
- Philosophy nhấn mạnh mô tả ý đồ thiết kế cụ thể thay vì chỉ vài tính từ “modern/clean/premium”.

Repo cung cấp format/tooling, **không phải bộ giao diện Dashboard hoặc logo dùng sẵn**. Không sao chép logo/phong cách Google hay ví dụ thành nhận diện Retail Decision AI. Spec/CLI đang alpha; pin version nếu dùng, kiểm tra CSS thực tế. Lint pass không thay thế đánh giá hình ảnh/accessibility trên trình duyệt. Không tự sửa npm registry/global config theo hướng dẫn ngoài repo.

## Quan sát ảnh người dùng và source hiện có

Ảnh gốc đã lưu tại [BRAND_UI_07_USER_REFERENCE.png](BRAND_UI_07_USER_REFERENCE.png).

- Sidebar/header và các vùng dữ liệu gần cùng nền trắng, ít phân cấp thương hiệu; biểu tượng hiện là Lucide Store, chưa phải logo riêng.
- Nhiều khối có cùng xử lý viền/radius, màu ít biến thiên theo vai trò; chữ phụ nhỏ và mật độ thông tin kỹ thuật cao.
- Hai card chart/table bị kéo chiều cao lớn và còn nhiều khoảng trống, trong khi nội dung chính bị giới hạn chiều rộng trên màn hình lớn.
- Metadata phase/path/DuckDB chiếm vùng nổi bật hơn so với ích lợi dữ liệu cho người quản lý. Cần giữ nguồn gốc nhưng tổ chức phần kỹ thuật trong Chi tiết dữ liệu.
- Root layout bọc mọi route bằng AppShell; chưa có /login hoặc public layout. Root hiện redirect /dashboard. public/ và favicon còn assets mặc định Next.js.
- Backend Auth/RBAC vẫn NOT_IMPLEMENTED; trang login mới cần là giao diện chuẩn bị tài khoản, có lối **Xem bản demo**, không giả xác thực.

## Hướng thiết kế đưa vào prompt

Tên Retail Decision AI giữ nguyên; slogan đề xuất **“Hiểu dữ liệu. Vững quyết định.”**. Giao diện analytics sáng, sidebar navy, tương tác cobalt, thông tin phụ teal và trạng thái amber, typography tiếng Việt Be Vietnam Pro. Logo SVG nguyên gốc, nhận ra ở kích thước nhỏ và dùng thống nhất trên login/sidebar/favicon/brand sheet.

Đã dùng skills frontend-design/brand/design-system/retail-frontend-design/ui-ux-pro-max. Search design-system ban đầu trả pattern Enterprise Gateway có landing/contact sales không phù hợp; đã loại pattern đó và tìm lại domain style. Kết quả phù hợp được kiểm tra là **Data-Dense Dashboard** (BI/Analytics/Recharts), dùng ý phân cấp dữ liệu/không gian hiệu quả; không tự thêm sort/export/dark mode chỉ vì catalog đề xuất.

Prompt tiếp theo chỉ giao **một agent** làm nhận diện + /login + thiết kế lại màn hình dùng chung và Dashboard. Giữ DS-06 trong kế hoạch, tránh ghi chồng nav/layout/docs nếu agent nghiệp vụ đang làm cùng lúc. Không triển khai Auth Backend hoặc gọi Google Gemini trong đợt thiết kế.

**Kiểm tra cuối có drift:** so baseline đầu lượt thấy package.json, decisions page, nav/API client và recommendations router đổi; một số metadata/quality trong data đổi trong cùng khoảng thời gian. Codex chỉ ghi docs/evidence/prompt, không sửa application/data. Tác giả không được xác định. Baseline là snapshot lịch sử, không phải mục tiêu để restore; agent UI07 phải đọc lại và chờ mốc ổn định của công việc đang chạm shared files. Evidence chính xác tại [BRAND_UI_07_PROMPT_VALIDATION.json](BRAND_UI_07_PROMPT_VALIDATION.json).
