# Triển khai toàn bộ thay đổi ngày 14/12/2026

Trạng thái: `DEPLOYED_AND_SOURCE_PUSHED`. Người dùng yêu cầu dừng kiểm thử mở rộng sau khi đã triển khai đủ code và chức năng hiện tại.

- Đích bàn giao: `https://retail.ducnamdev.site`.
- Người dùng đã yêu cầu triển khai các thay đổi hiện có lên PC Server và push Git.
- Git: `main`, remote `origin`; trước khi thực hiện, `HEAD` và `origin/main` không có commit chênh lệch.
- Phạm vi: phân tích/cố vấn kinh doanh, phân tích lợi nhuận và chi nhánh, vận hành chi nhánh, sức khỏe doanh nghiệp, tồn kho theo lô/hạn sử dụng, hợp đồng Web/Mobile và tài liệu liên quan.

## Chuẩn bị và bảo toàn dữ liệu

- Quét 230 file thay đổi/mới: không phát hiện khóa API hoặc DSN chứa mật khẩu thực. Công cụ đóng gói ban đầu chặn hai dòng định danh công khai trong README vì trùng một giá trị cấu hình cục bộ; đã đổi hướng dẫn clone sang placeholder OWNER và dùng tên tác giả Vũ Đức Nam, sau đó đóng gói với bộ quét đầy đủ thành công.
- Archive nguồn sạch: SHA-256 `f635f43c28607e7e2d7b356717f1c8d94ce62c21b0f2819c7bc2394ba54e2259`, 1305 file, 72.013.108 byte; không chứa môi trường, khóa, cache, dependency cục bộ hoặc dữ liệu vận hành.
- Nguồn được xác minh checksum sau khi truyền tới `D:\RetailReleases\20261214-f635f43c` trên PC Server.
- Sau archive ban đầu, kiểm tra npm phát hiện `cross-spawn` và `minimatch` trong dependency phát triển. Đã chạy `npm audit fix --ignore-scripts` (không force): cập nhật hai dependency bắc cầu lên `cross-spawn 7.1.2` và `minimatch 11.0.13`, không thêm dependency trực tiếp hoặc đổi API. npm báo 0 vulnerability sau cập nhật; audit production riêng cũng báo 0.
- Delta duy nhất trong source ứng dụng so với archive gốc là `apps/web/package-lock.json`, SHA-256 `479a2bbb6e4221f2b2a3dda0206f246d2b1dc6d8efba07bab8d6c8cb8ebeaf80`. Đã truyền và xác minh delta trước khi build Web image cuối `retail-web:20261214-f635f43c-p1`. Image lưu cả nhãn checksum archive nền và checksum lockfile vá. Build Web cũ được hủy bằng đúng hai tiến trình build thuộc lượt chạy này, không dừng daemon hay container phục vụ.
- Đã sao lưu PostgreSQL, dữ liệu phân tích, cấu hình môi trường và image đang chạy vào thư mục giới hạn quyền trên máy chủ. `pg_restore --list` đọc được bản dump.
- PostgreSQL dump SHA-256: `957abaad06595b22987ffc366a36a20e21abc2cd2effcf739a02d6842756e69e`.
- Dữ liệu phân tích archive SHA-256: `2507387716dc070484ef6cc51b0ed782e529a20681514d90c40f72d8a5cd6a12`.
- Khôi phục bản dump vào database kiểm thử riêng `retail_release_20261214_test`, chạy image API mới nâng từ `20261128_0044` lên `20261216_0048`: thành công. Database vận hành chưa được thay đổi ở bước thử.
- 9router và các dịch vụ ngoài dự án được giữ nguyên. Không thay cấu hình xác thực của gateway; dùng khóa hiện có chỉ trong môi trường riêng của Backend.

## AI trên máy chủ

- Bản API cũ có AI tắt và chưa có khóa/base URL. Đã kiểm tra gateway từ container mới qua `host.docker.internal:20128` và khóa hợp lệ hiện có trên máy chủ.
- Model `gemini/gemini-3.5-flash-lite` có trong danh sách được gateway cung cấp.
- Kiểm tra trực tiếp bằng lớp `GeminiProvider` của bản nguồn mới đã trả câu trả lời READY, không rỗng.
- Đã cập nhật cấu hình triển khai riêng để bật AI, chưa đưa khóa vào source, archive hoặc Git.
- Một probe HTTP tối giản trước đó không chỉ rõ `stream=false` nhận phản hồi không parse được như JSON; probe bằng chính provider ứng dụng (gửi `stream=false`) đã thành công. Không chỉnh sửa provider hay hạ chuẩn hậu kiểm để làm probe đạt.

## Kiểm thử và triển khai

- Đã chạy `scripts/check.ps1 -EnvFile .env.auth.local`; script dừng tại kết quả pytest đầu tiên được ghi rõ bên dưới. Web/Mobile/Compose được chạy riêng sau đó, không báo full gate xanh.
- Image API và Web cuối đã build thành công và đang phục vụ trên máy chủ. Việc build sử dụng cấu hình Docker riêng hiện có cho các image công khai, không sửa kho đăng nhập hoặc cấu hình Docker toàn hệ thống.
- Kiểm tra trước triển khai qua HTTPS: trang login 200; đăng nhập bằng tài khoản cấu hình hiện tại thành công; nhận session cookie, auth/me và dashboard/summary 200; đã đăng xuất phiên kiểm thử.
- Đã commit/push source lên `origin/main`: `8aa1d45b3c0b99c459239329dc23c7658ca14072` (`feat: add retail advisor, branch operations and profitability`). Không force push.
- Full pytest đầu tiên chạy 412 test trong 1809,04 giây: 411 đạt, 1 lỗi ở hợp đồng mã từ chối khôi phục snapshot của manager SCOPED (`ROLE_PERMISSION_DENIED` thay vì `LOCATION_ACCESS_DENIED`). Không có thao tác trái quyền được cho phép.
- Đã sửa riêng dependency quản lý Lakehouse để trả lỗi giới hạn chi nhánh trước với manager SCOPED, vẫn giữ nguyên quyền hiệu lực và kiểm tra RBAC của các vai trò khác. Không đổi assertion cũ. Bổ sung 7 trường hợp kiểm tra quyền/scope; chạy lại toàn bộ nhóm Lakehouse, phân quyền chi nhánh V5 và quản trị người dùng: **19 đạt**, 0 lỗi, 121,17 giây. Full suite 412 test chưa chạy lại sau bản sửa cục bộ này; các kết quả đầu tiên và kết quả kiểm tra lại được phân biệt rõ.
- Delta bổ sung: `services/api/app/modules/lakehouse/router.py` (SHA-256 `2754d24559fba6cef02ba06d032716898cf4817d6002a281964384bb9b71c62f`) và test tương ứng. Image API cuối `retail-api:20261214-f635f43c-p2` đã build từ source vá và lưu nhãn checksum router; migration không thay đổi so với lượt thử thành công.
- Web sau bản vá dependency: 144/144 unit test, lint, typecheck và production build đều đạt. Mobile: 9/9 test và typecheck đạt. Cấu hình Compose staging và lakehouse kiểm tra bằng CLI đều đạt, không khởi tạo các hạ tầng đó.
- 234 file staged đã qua bộ quét secret, không có phát hiện. Đã chuẩn hóa hard line break Markdown ở ba tài liệu để kiểm tra whitespace đạt.
- Trong lúc kiểm thử/build, bản cũ vẫn phục vụ. Sau đó đã chuyển API và Web, giữ PostgreSQL volume và named tunnel đang phục vụ hostname.

## Kết quả bàn giao

- URL: `https://retail.ducnamdev.site`.
- Docker Web: `retail-web:20261214-f635f43c-p1`, healthy.
- Docker API: `retail-api:20261214-f635f43c-p2`, healthy.
- PostgreSQL healthy, migration vận hành đã lên `20261216_0048`; named tunnel đang chạy. 9router vẫn cùng container ID và thời điểm khởi động như trước khi deploy.
- Đã lưu con trỏ bản triển khai `C:\Deploy\retail-decision-ai\current-release.json`, ghi đúng source commit, hai file Compose của release, file môi trường và image đang chạy. Khi vận hành, dùng đúng hai file Compose đã ghi trong con trỏ; không chạy lại Compose cũ không kèm override để tránh quay về image cũ.
- Smoke API nội bộ sau triển khai: 14 endpoint trả 200. Smoke public: 15 endpoint nghiệp vụ đọc, đăng nhập, cookie Secure/HttpOnly và đăng xuất đạt; một lời gọi cố vấn AI trả 200, nội dung không rỗng, `VERIFIED_GROUNDED`.
- Script smoke HTTP ban đầu đánh dấu tổng thể false vì giả định `/dashboard` luôn trả 307. Thực tế Next.js có phản hồi streaming 200 rồi chuyển trang; đã kiểm chứng trực tiếp bằng trình duyệt rằng khi chưa đăng nhập, `/dashboard` về `/login`, và đăng nhập thành công mở dashboard. Không coi lỗi giả định của probe là lỗi bypass đăng nhập.
- Trình duyệt đã mở dashboard với biểu đồ, tab lãi gộp và sức khỏe có dữ liệu; không ghi nhận console error trong lần đọc log. Đo kích thước desktop 1440, tablet 768, mobile 375 không thấy tràn ngang toàn trang. Tab tồn kho còn loading trong một phần thao tác chuyển tab; chưa kết luận kiểm thử toàn diện UI hoặc mọi thao tác đã đạt.
- Dữ liệu hiện có được giữ nguyên. Chưa tự nạp dữ liệu laptop, chia lại doanh thu lịch sử theo chi nhánh hoặc tạo lô/hạn dùng giả; một số khối chi nhánh/giá vốn/forecast trong snapshot cũ có thể chưa đủ dữ liệu.
- Theo yêu cầu mới nhất của người dùng, dừng kiểm thử mở rộng; không chạy lại full pytest, không chủ động thử hết CRUD hoặc mô phỏng outage trên production.

Lệnh chính: `git fetch`, quét secret bằng công cụ đóng gói, `scripts/check.ps1`, pytest nhóm liên quan, `npm run test:unit/lint/typecheck/build`, `npm audit fix --ignore-scripts`, Docker build/Compose có chỉ định image, Alembic upgrade, HTTP smoke, `git commit` và `git push origin HEAD:main`. Sao lưu và image cũ vẫn được giữ để khôi phục có kiểm soát.
