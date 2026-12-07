# FORECAST-19 — Cập nhật dự báo theo dữ liệu bán hàng hiện tại

Bạn là coding agent duy nhất thực hiện task này tại `D:\luufilecode\DoAnTotNghiep`. Hãy đọc, triển khai, kiểm thử và bàn giao liên tục từ M0 đến M6; cập nhật tiến độ thực sau mỗi mốc. Đây là yêu cầu thực thi, không dừng ở bản kế hoạch. Tái sử dụng kiến trúc hiện có, không làm lại các phân hệ đã hoàn thành.

## 1. Bối cảnh và mục tiêu

DECISIONS-18 đã có handover `READY_FOR_REVIEW`. Theo handover, gate gần nhất là 175 pytest, 43 Web unit, lint/typecheck/build và 32 kiểm tra trình duyệt đạt. Đây là kết quả được báo cáo trước task, không thay cho kiểm thử của bạn.

Điểm còn thiếu: dự báo đang dùng artifact cũ, khác nguồn bán hàng đang hoạt động, nên bị chặn bằng `SOURCE_MISMATCH`. Giữ cơ chế bảo vệ này. Mục tiêu là có quy trình cập nhật dự báo doanh thu 7 ngày từ đúng snapshot hiện tại và sử dụng nhất quán trên `/forecasting`, `/decisions`, `/assistant`.

Nếu dữ liệu chưa đủ điều kiện, hoàn thiện quy trình và trạng thái thiếu dữ liệu; không buộc hệ thống phải có dự báo bằng mọi giá.

## 2. Đọc trước khi thực hiện

- `AGENTS.md`, các `AGENTS.md` áp dụng trong thư mục sửa, `docs/PROJECT_STATUS.md`.
- `docs/orchestration/handovers/DECISIONS-18.md` và `docs/orchestration/evidence/DECISIONS_18_RESULTS.json`.
- `docs/FORECASTING_METHODOLOGY.md`, `docs/ML_ARCHITECTURE.md`, `docs/ML_EXPERIMENTS.md`, `docs/DECISION_SUPPORT.md`, `docs/DATA_DICTIONARY.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Skills `retail-ml-engineering`, `retail-ml-evaluation`, `retail-forecast-validation`, `retail-quality-assurance`; áp dụng skill giao diện nếu sửa UI.
- `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` trước khi chỉnh giao diện.

Một số tài liệu đầu dự án chứa trạng thái lịch sử. Đối chiếu source và handover mới nhất; không xóa chức năng đang hoạt động để khớp mô tả cũ.

## 3. Giới hạn bắt buộc

1. Giữ Backend Python/FastAPI Modular Monolith, nghiệp vụ dưới `/api/v1`, Frontend Next.js tách rõ. Không thêm service, hàng đợi, dependency hoặc tầng abstraction khi công cụ hiện có đã đủ.
2. Web bàn giao duy nhất `http://127.0.0.1:3000`; FastAPI nội bộ `127.0.0.1:8000`. Không tự đổi sang 3001/3002, không kill ứng dụng khác. Test được dùng cổng tạm cô lập.
3. Không reset admin, đổi mật khẩu, xóa/nhập thêm giao dịch hoặc sửa tồn kho. Không thay file nguồn, Bronze/Silver/Gold bất biến hoặc model lịch sử. Test ghi dữ liệu phải dùng DB/schema và thư mục riêng, có guard cô lập.
4. Không commit/push/deploy. Không in secret, DSN có mật khẩu, nội dung `.env`, token hoặc API key. Dùng cấu hình local đã có; không đưa khóa vào browser, evidence hay command arguments.
5. Giữ provenance chính xác `DEMO_SYNTHETIC_DATA` cho dữ liệu hiện có. Không đổi sang `REAL_DATA` hoặc sửa `is_demo` để vượt guard. Phân biệt checksum file với fingerprint nguồn nghiệp vụ.
6. UI tiếng Việt đời thường, đẹp và đồng bộ; không hiển thị chú thích demo/giả lập/synthetic/mock, API/Backend/model/Parquet/KPI hoặc mã lỗi thô. Metadata kỹ thuật vẫn giữ trong API/docs. Trạng thái thiếu dữ liệu dùng câu ngắn, có ích cho người dùng.
7. Không hardcode số liệu, không tạo dự báo bằng Gemini, không dùng mock fallback runtime. Gemini chỉ diễn giải context tổng hợp được Backend kiểm tra; không nhận giao dịch thô, thông tin cá nhân, secret hoặc đường dẫn nội bộ.
8. Chỉ dự báo doanh thu tổng hợp trong task này. Không suy ra nhu cầu từng sản phẩm hoặc số lượng nhập hàng bằng cách chia tỷ trọng doanh thu. Không tự đặt hàng, đổi tồn kho hay gửi thông báo.

## 4. M0–M6

### M0 — Kiểm tra hiện trạng và bảo toàn dữ liệu

- Kiểm tra `git status`/diff, đọc source liên quan trước khi sửa; không ghi đè thay đổi đang có.
- Tạo `docs/orchestration/progress/FORECAST-19.md`. Ghi snapshot/hash bảo vệ cho dữ liệu và artifacts cần giữ nguyên.
- Xác minh snapshot Gold đang active, namespace, currency, classification, fingerprint, đường dẫn dataset hợp lệ, checksum và khoảng ngày. Pin một snapshot bất biến trong toàn bộ lần huấn luyện.
- Đối chiếu số liệu tham chiếu từ handover: 120 sản phẩm, tổng tồn 8.537, 1.800 đơn, doanh thu 667.340.000 VND, admin được giữ nguyên. Đây là mốc đối chiếu, không phải hằng số nghiệp vụ và không dùng làm assert cho mọi nguồn.
- Xác định thực tế nguyên nhân `SOURCE_MISMATCH`, readiness và các file/consumer sẽ bị ảnh hưởng. Không chạy train mặc định trên benchmark cũ.

### M1 — Chốt lịch quan sát và dữ liệu đầu vào

- Nguồn ưu tiên là Gold `daily_revenue.parquet` của snapshot đã pin; không nhầm với dataset cấp ngày/sản phẩm. Đối chiếu tổng doanh thu với Sales/Analytics.
- Bộ tệp tại `C:\Users\vuduc\Downloads\retail_synthetic_test_pack` khai báo khoảng ngày `2025-01-01..2026-11-22`, 63 ngày không có đơn A/B. Manifest Gold được đọc khi soạn brief có 628 dòng doanh thu. Phải đo lại từ nguồn hiện tại.
- Phân biệt ngày thực sự không bán hàng với ngày chưa thu thập được dữ liệu. Mặc định tiếp tục từ chối ngày thiếu chưa xác nhận.
- Chỉ cho phép `explicit_zero_fill` trong phạm vi nguồn có bằng chứng đầy đủ: kiểm chứng checksum bộ tệp, tập giao dịch A+B khớp snapshot đang dùng, phạm vi quan sát và các ngày không có đơn khớp chính xác. Lưu bằng chứng/chính sách với fingerprint nguồn, không dựa riêng vào tên file hoặc tổng số dòng. Nếu chưa đủ bằng chứng, giữ trạng thái chưa sẵn sàng và nêu dữ liệu còn thiếu.
- Không sửa Gold gốc hoặc thêm đơn giá trị 0 để lấp lịch. Nếu lịch đầy đủ được chứng minh, tạo calendar spine trong dataset huấn luyện dẫn xuất, ghi rõ nguồn và chính sách. Áp dụng cùng chính sách có kiểm chứng khi kiểm tra readiness và khi train; không bật fill 0 toàn hệ thống.
- Giữ ngưỡng theo `DEFAULT_SPLIT_CONFIG` hiện hành, mặc định 93 ngày liên tục cho H=7. Không hạ chuẩn hoặc cắt bỏ ngày thiếu để làm dữ liệu có vẻ liên tục.

### M2 — Quy trình huấn luyện có thể tái lập

- Tái sử dụng `services/api/app/ml/cli.py`, dataset builder, training và artifact manager. Bổ sung tối thiểu khả năng chọn snapshot active nếu còn thiếu; luôn truyền nguồn và thư mục đầu ra rõ ràng.
- Huấn luyện ngoài HTTP request, ghi vào staging/run mới. Không tự tạo thêm màn hình cấu hình hoặc nền tảng quản lý training.
- So sánh Naive, Seasonal Naive, Moving Average và các ứng viên Ridge/HistGradientBoosting hiện có trên cùng các mốc đánh giá.
- Giữ phân tách Train → Validation → Calibration → Test theo thời gian, embargo H=7; mọi scaler/imputer fit trên Train, features tại T chỉ đọc dữ liệu <= T.
- Chọn champion trên Validation, kể cả baseline nếu tốt hơn. Không chọn lại theo Holdout Test, không bịa accuracy hoặc tự nhận ML vượt baseline.
- Lưu MAE, RMSE, WAPE, zero-safe MAPE kèm số mẫu; WAPE không xác định trả null. Báo cáo theo từng bước h=1..7. Khoảng dự báo chỉ hiển thị khi hiệu chuẩn hợp lệ; không tạo bounds giả.
- Ghi seed, split boundaries, protocol version, policy lịch, classification/currency, snapshot identity, fingerprint và checksum artifacts trong metadata/báo cáo.

### M3 — Phát hành local an toàn và kiểm tra khớp nguồn

- Sửa đúng nguyên nhân nếu metadata training và runtime dùng hai định nghĩa hash khác nhau. Checksum binary/Parquet phải tiếp tục là checksum thực của file; fingerprint nguồn có trường mang nghĩa rõ ràng. Không chép fingerprint vào trường checksum để đánh lừa kiểm tra.
- Trước khi kích hoạt, xác minh artifact, metadata, forecast và evaluation cùng run, cùng nguồn, đúng schema/protocol/checksum. Kiểm tra snapshot active chưa đổi trong lúc train.
- Chỉ cập nhật pointer active local theo cách atomic sau khi kiểm định đạt. Giữ artifact cũ bất biến và có phương án rollback; nếu staging lỗi hoặc nguồn đổi, giữ pointer cũ và trạng thái bảo vệ tương ứng.
- Đảm bảo cache/repository không trả kết quả cũ sau khi thay pointer. Khi Sales publish snapshot khác, forecast cũ phải bị chặn lại cho đến khi cập nhật đúng nguồn.
- Nhánh dữ liệu không đủ điều kiện không kích hoạt artifact và không báo `READY` giả.

### M4 — Đồng bộ giao diện và giải thích AI

- `/forecasting` hiển thị dự báo, ngày dữ liệu cuối, 7 ngày dự báo, đơn vị tiền và khoảng dự báo hợp lệ bằng ngôn ngữ dễ hiểu. Loading/empty/error/retry phải hoạt động.
- `/decisions` và `/assistant` chỉ nhận dự báo cùng nguồn, giữ căn cứ doanh thu/tồn kho độc lập; khi dự báo chưa có vẫn sử dụng được phần cảnh báo hiện có.
- Kiểm tra phạm vi bộ lọc: dự báo tổng thể không được trình bày như dự báo riêng cho sản phẩm/danh mục đang lọc. Nếu không khớp scope, giữ ngữ cảnh tổng thể rõ ràng hoặc không đưa forecast vào context đó.
- Nếu gọi Gemini, dùng adapter/config đã có, tối đa 3 lượt live cho task; timeout/rate-limit trả lỗi có thể thử lại, không sinh câu trả lời giả. Giữ RBAC, fail-closed và giới hạn context.
- Chỉ sửa UI cần thiết để hoàn thiện luồng; tuân thủ tokens, responsive, accessibility và quy tắc ngôn ngữ hiện có.

### M5 — Kiểm thử sau lần sửa cuối

- Chạy pytest phù hợp và full gate ` .\scripts\check.ps1 -EnvFile .env.auth.local ` tại repository root; ghi lệnh, exit code, counts thực tế, không skip hoặc hạ chuẩn để đạt.
- Có regression cho: khớp/lệch nguồn, snapshot đổi khi train, missing days chưa xác nhận, zero-fill chỉ trong scope đã xác minh, ngưỡng readiness, mutation dữ liệu tương lai không đổi features quá khứ, ranh giới split, hash/artifact lỗi, thất bại publish giữ pointer cũ, cache refresh và quyền truy cập. Dùng fixture tạo trong test, không sửa data live.
- Kiểm tra trình duyệt thật ở 1440×900, 768×1024, 375×812: `/forecasting` → `/decisions` → `/assistant`, scope nhất quán, trạng thái thiếu dữ liệu/lệch nguồn, quyền viewer/analyst/manager/admin theo contract hiện có, không overflow/lỗi console/page/5xx ngoài dự kiến, không thuật ngữ kỹ thuật bị cấm. Test thay nguồn trong môi trường cô lập.
- Sau thử nghiệm, đối chiếu hash/counts bảo vệ, bảo toàn admin/Sales/Products/Inventory; ghi rõ thay đổi hợp lệ của pointer/run ML. Không tự ghi PASS dựa vào handover cũ.

### M6 — Bàn giao

- Hoàn thiện `docs/orchestration/progress/FORECAST-19.md`, `docs/orchestration/handovers/FORECAST-19.md`, `docs/orchestration/evidence/FORECAST_19_RESULTS.json`, ảnh và báo cáo đánh giá thực tế.
- Cập nhật phương pháp luận, giả định, tài liệu kiến trúc/quyết định nếu contract thay đổi, trạng thái dự án và tài liệu điều phối. Ghi rõ target chỉ là doanh thu tổng thể.
- Báo cáo: đã làm gì, file tạo/sửa, lệnh đã chạy, kết quả thực, giới hạn/blocker và cách dùng tại `http://127.0.0.1:3000/forecasting`. Tách rõ trạng thái code/test với trạng thái dữ liệu có đủ điều kiện dự báo hay không.
- Chỉ ghi `READY_FOR_REVIEW` cho phần đã kiểm chứng; không tự gán `USER_APPROVED`, không commit/push/deploy.

## 5. Điều kiện hoàn thành

1. Có cách cập nhật dự báo từ đúng snapshot hiện hành, không dùng benchmark khác nguồn để vượt guard.
2. Chính sách ngày thiếu có bằng chứng và cùng nghĩa ở train/readiness/runtime; nguồn chưa xác nhận vẫn bị từ chối.
3. Nếu dữ liệu đạt điều kiện, có artifact/run mới được kiểm định, kích hoạt an toàn và dùng nhất quán qua các màn hình. Nếu chưa đạt, có bằng chứng và trạng thái thiếu dữ liệu chính xác, không tạo kết quả giả.
4. Không phát sinh giao dịch, sửa tồn kho, mất dữ liệu, reset tài khoản hoặc lộ secret; artifacts lịch sử giữ nguyên.
5. Full gate và kiểm tra trình duyệt thực sự chạy sau sửa cuối, báo trung thực mọi mục chưa chạy/thất bại.

**Bắt đầu M0 ngay. Sau mỗi mốc báo ngắn: đã xác minh gì, đang làm gì, còn vướng gì và mốc tiếp theo.**
