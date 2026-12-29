# Giảm tải PC Server ngày 15/12/2026

> **Cập nhật 2026-12-29:** máy chủ nay là Intel i5-11400F, 12 luồng, tải khoảng 3%. Giới hạn 1,25 CPU của API đặt cho máy cũ nên đã nâng lên 6 (`docker update --cpus 6 retail_ai_api`, `compose.performance.override.yml`, `api_limits` trong `current-release.json`). Quay lại mức cũ: `docker update --cpus 1.25 retail_ai_api` rồi khôi phục hai tệp `*-before-20261229-180949*` trong `C:\ProgramData\RetailDecisionAI\performance`.
>
> Mem Reduct đang bật lại dọn bộ nhớ mỗi phút. Lúc đo, phần nhớ của Docker còn khoảng 1.028 MB trong khi các container dùng khoảng 2,6 GB. Đây là nghi phạm của những lần khựng 3 đến 4 giây; chưa đổi vì là chương trình của người dùng.

Đích kiểm tra: PC Server qua SSH `server-pc`, Retail public tại
https://retail.ducnamdev.site. Không kiểm tra VPS bên ngoài và không suy diễn tải
VPS là tải PC Server.

## Hiện trạng đã đo

- AMD Ryzen 3 3200G, 4 nhân/4 luồng; RAM khả dụng cho Windows khoảng 23,92 GiB.
  Docker VM được cấp khoảng 11,65 GiB và nhìn thấy 4 CPU.
- Trước điều chỉnh, CPU host 100% trong nhiều mẫu đo liên tiếp. Retail API từng
  ghi nhận 99–207% theo cách tính Docker (100% tương ứng một nhân CPU).
- DB có một `ML_FORECAST_RETRAIN` đang `RUNNING/EXECUTING`, bắt đầu 16:52 ngày
  15/12/2026 giờ Việt Nam. Không hủy, sửa trạng thái hay khởi động lại tác vụ.
  Chưa xác định vì sao tác vụ kéo dài; không kết luận chỉ do lịch polling.
- Mem Reduct cấu hình dọn tự động khi RAM vượt 50% và theo chu kỳ một phút.
  Một phép đo khoảng năm giây ghi nhận tiện ích dùng 16,2% CPU host.
- Tiến trình renderer của Dashboard Docker Desktop PID 13904 dùng khoảng 29–32%
  CPU host trong một số khoảng đo; RAM working set sau đó đạt khoảng 2,51 GiB.
  Đây là frontend Electron, khác với Docker Engine/backend.
- API có 165 tiến trình con zombie tại một lần đọc `/proc`; chúng không dùng CPU
  trong phép đo. Đây là vấn đề thu hồi tiến trình con, không phải bằng chứng
  zombie gây CPU cao.

## Thay đổi đã áp dụng ngay

1. Sao lưu cấu hình Mem Reduct, tắt `AutoreductEnable` và
   `AutoreductIntervalEnable`; đóng đúng tiến trình tiện ích tại
   `D:\Mem Reduct\memreduct.exe`. Không tắt cơ chế quản lý bộ nhớ của Windows.
2. Áp dụng `docker update --cpus 1.25 retail_ai_api`. Quota có thể giảm tốc độ
   huấn luyện; mục đích là chia sẻ CPU cho các dịch vụ khác. API readiness vẫn
   HTTP 200 sau cập nhật, không recreate container.
3. Đã thử giảm priority và affinity của đúng renderer Docker Desktop. CPU tổng
   vẫn cao nên sau đó đóng riêng renderer này. Docker Engine, frontend main,
   GPU process và các container vẫn chạy. Cửa sổ Dashboard Docker có thể cần mở
   lại; không dùng `Quit Docker Desktop` vì thao tác đó có thể dừng Engine.
4. Chép [compose.performance.override.yml](../infra/compose.performance.override.yml)
   đến `C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml`.
   Thêm file này cuối danh sách `compose_files` trong con trỏ release hiện tại,
   sau khi kiểm tra release vẫn là `20261215-fa88f6a4` và Compose validation đạt.
   Không thay image hoặc đưa source đang phát triển lên server trong tác vụ này.

Không xóa dữ liệu, ứng dụng, volume hay image; không thay đổi tài khoản, khóa bí
mật, kết nối mạng, TPONE hoặc 9router.

## Cấu hình đã chuẩn bị cho lần recreate API kế tiếp

Override gồm quota `DEPLOY_API_CPUS` mặc định 1,25, `init: true`, giới hạn một
luồng cho OpenMP/OpenBLAS/MKL/NumExpr và `OMP_WAIT_POLICY=PASSIVE`.

**Chỉ quota CPU đã áp dụng trên container hiện tại.** `init` và các biến môi
trường sẽ có hiệu lực ở lần recreate có kế hoạch; chưa được kiểm chứng runtime.
Không restart API giữa tác vụ huấn luyện chỉ để áp dụng các biến này.

Mọi lần deploy tiếp theo phải giữ performance override ở cuối danh sách Compose
của release và đối chiếu với con trỏ đang dùng. Không chạy riêng file override,
không chạy Compose cũ thiếu release override vì có thể quay về image cũ.

## Kết quả kiểm tra

- Sau điều chỉnh, năm mẫu CPU host lúc 18:43:20–18:43:34 ghi nhận lần lượt
  **56%, 38%, 92%, 83%, 59%**, trung bình **65,6%**. Đây là mẫu ngắn, không phải
  kết quả tải dài hạn hoặc cam kết CPU sẽ luôn dưới mức đó.
- Retail API còn dùng khoảng 125% Docker CPU, phù hợp quota khoảng 1,25 nhân.
  RAM host còn khoảng 4 GiB trong các mẫu cuối; không cố giảm RAM bằng dọn liên tục.
- `retail_ai_api`, `retail_ai_web`, `tp-prod-odoo`, `tp-dev-odoo`, `tp-9router`
  vẫn healthy và thời điểm khởi động không thay đổi sau thao tác đóng renderer.
- HTTPS Retail `/login` HTTP 200, `/health` HTTP 200; `/api/v1/auth/me` khi chưa
  đăng nhập HTTP 401. Lần đo sau cập nhật quota: `/login` khoảng 0,53–0,55 giây;
  không coi so sánh vài request là benchmark cải thiện độ trễ.
- API `/health/ready` HTTP 200. 9router `http://127.0.0.1:20128/` trên server
  HTTP 200. Probe từ laptop tới IP LAN cổng 20128 timeout vì cổng chỉ bind loopback;
  không thay binding hoặc mở firewall để sửa probe.
- TPONE production `/web/login` HTTP 200, khoảng 0,88 giây. Probe TPONE dev
  đầu tiên thất bại; lần kiểm tra lại qua mapping loopback cổng 8079 trả HTTP 200
  trong khoảng 0,14 giây. Không khẳng định probe đầu tiên đã đạt hoặc đã kiểm
  chứng các chức năng sau đăng nhập.
- Lần kiểm tra cuối CPU host 84%, RAM trống khoảng 2,6 GiB; Mem Reduct và renderer
  cũ đã đóng. CPU và bộ nhớ vẫn cần theo dõi, chưa kết luận hết áp lực tài nguyên.
- `docker compose` theo project `infra`, env hiện có và ba file Compose:
  `config --quiet` đạt. `git diff --check` phần cấu hình đạt.
- Không sửa Backend/Frontend ứng dụng nên không chạy pytest/lint/build. Không
  chạy tải cao, CRUD hoặc thử sau đăng nhập trên production trong tác vụ này.

## Bản sao và hoàn tác

Trên PC Server:

- `C:\ProgramData\RetailDecisionAI\performance\memreduct-before-20261215-183348.ini`.
- `C:\ProgramData\RetailDecisionAI\performance\retail-api-cpu-before-20261215-183731.json`.
- `C:\ProgramData\RetailDecisionAI\performance\docker-renderer-before-20261215-183855.json`.
- `C:\ProgramData\RetailDecisionAI\performance\current-release-before-20261215-184105.json`.

Quota API trước thay đổi là không giới hạn. Có thể trả lại bằng
`docker update --cpus 0 retail_ai_api`, đồng thời điều chỉnh performance override
nếu muốn thay đổi tồn tại qua recreate. Đối chiếu container/release thực tế trước
khi hoàn tác; không ghi đè con trỏ bằng bản cũ nếu đã có deploy khác.

Có thể mở lại Dashboard Docker Desktop khi cần quản trị; renderer mới là tiến
trình mới, không mang priority/affinity của PID cũ đã đóng. Theo dõi CPU/RAM nếu
Dashboard lại dùng tài nguyên cao. Mem Reduct có thể mở lại với chế độ thủ công;
không tự phục hồi cấu hình dọn mỗi phút khi chưa xem xét nhu cầu.

## Việc còn lại

- Đánh giá lại CPU sau khi tác vụ huấn luyện kết thúc và trong giờ có người dùng.
- Xác minh lần triển khai API kế tiếp thực sự có `init` và numeric thread limits;
  kiểm tra kết quả dự báo cùng độ trễ API, không hạ chuẩn kiểm định mô hình.
- Điều tra thời gian huấn luyện và cơ chế heartbeat/lease trước khi điều chỉnh
  scheduler; không tự xóa job đang chạy.
- Build/deploy từng dự án theo thứ tự, ưu tiên build trên laptop hoặc CI rồi
  chuyển image lên server. Không thêm AI local nặng vào máy bốn nhân hiện tại khi
  chưa đo đủ tải.

## Cập nhật theo yêu cầu người dùng: bật lại Mem Reduct

Người dùng yêu cầu bật lại ngay. Đã khôi phục nguyên tệp cấu hình từ bản sao
`memreduct-before-20261215-183348.ini` và khởi chạy lại đúng
`D:\Mem Reduct\memreduct.exe` trên PC Server. Đã xác minh tiến trình đang chạy,
`AutoreductEnable=true`, `AutoreductIntervalEnable=true`, ngưỡng 50% và chu kỳ
một phút được phục hồi. Từ cập nhật này, Mem Reduct không còn ở trạng thái tắt
như các phép đo trước đó. Không thay đổi quota Retail hoặc các container trong
lượt phục hồi; chưa đo lại tải CPU sau khi bật Mem Reduct.
