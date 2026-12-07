# Nguồn sự thật và sổ xung đột

> **Yêu cầu người dùng xác nhận ngày 2026-11-24:** Dự án là đồ án sinh viên, hiện không có dữ liệu doanh nghiệp. Người dùng yêu cầu một prompt cho ChatGPT tạo dữ liệu tổng hợp sát nghiệp vụ để tiếp tục. Đây là hướng phát triển được chọn; DATA-20 không phải điều kiện bắt buộc trước các tính năng còn lại. Giữ classification `DEMO_SYNTHETIC_DATA`, không giả xác nhận doanh nghiệp; xem [DATA-GEN-22](prompts/DATA-GEN-22-student-realistic-retail-pack.md). Brief đã có, chưa có bộ mới để nghiệm thu.

Audit 2026-11-22, HEAD `UNBORN`. Thứ tự ưu tiên: yêu cầu người dùng xác nhận → triển khai có bằng chứng chạy → schemas/contracts/tests → rules repository → nghiệp vụ/ADR → status có mốc → prompt cũ → giả định AI. Quy tắc kiến trúc/an toàn vẫn phải tuân thủ; code thực tế chỉ chứng minh trạng thái, không tự hợp thức hóa vi phạm rule.

## Xung đột đã quan sát

| ID | Xung đột | Tác động / xử lý |
|---|---|---|
| C01 | AGENTS chỉ mô tả Phase01–02, analytics placeholder; code đã có Analytics + ML + forecasting UI | Giữ nguyên rules, dùng inventory để biết triển khai. Đồng bộ phần trạng thái sau review; không thay quy tắc an toàn |
| C02 | README ban đầu nói chưa train ML; PROJECT_STATUS cuối audit nói Phase04 hoàn tất | Artifact/UI có thật nhưng gate khoa học fail. Đính kèm caveat audit, giữ lịch sử; không xác nhận hoàn tất chỉ vì có prompt/báo cáo |
| C03 | pytest đầu collection fail; lần sau 16 rồi 24 passed | Workspace đổi trong phiên. Giữ từng kết quả, gắn snapshot cuối; không gọi lỗi import ban đầu là blocker hiện tại |
| C04 | 24 passed local vs test forecasting không có fixture model | Probe clean-cache fail. CI NOT_VERIFIED; BE-01 phải làm test hermetic, không commit model để ép xanh |
| C05 | ML docs/skills tuyên bố zero leakage từ cutoff ordering | Target horizon overlap tái hiện. ML-01 cần target-aware embargo và evaluation protocol; không lấy lời khẳng định trong doc làm bằng chứng |
| C06 | Phase03 báo 4 danh mục; CSV/Gold/API hiện có 6 | Dùng 6 theo kiểm đếm hiện tại; chưa sửa báo cáo lịch sử thiếu mốc nguồn |
| C07 | ML_EXPERIMENTS ghi 99 cutoffs/71 train, metadata và code cho 100/72 | Kiểm đếm theo snapshot thực; ML-01 tái tạo bảng từ kết quả máy, không nhập tay số đo |
| C08 | Methodology nói residual kiểm định; models.py tính residual trên tập fit | Khoảng 80% là danh nghĩa, chưa có calibration/coverage; không coi là xác suất đã kiểm chứng |
| C09 | API bảo toàn GBP; Dashboard dùng formatter VND | FE-01 sửa consumer, giữ API và số tiền gốc, không FX |
| C10 | Registry ghi VERIFIED cho mọi skill ML; probe phương pháp fail | VERIFIED usage không đồng nghĩa methodology đúng. Audit ghi scope kiểm chứng và hạn chế, không xóa lịch sử |
| C11 | Workflow model-evaluation yêu cầu cải thiện dương và skills cho phép chọn bằng test | Không ép mô hình thắng baseline; chọn bằng validation, test chỉ báo cáo. Baseline có thể được chọn. Ghi đề xuất sửa workflow khi ML-01 được giao |
| C12 | Graph 325 nodes cũ, chưa có đầy đủ Phase02–04 | Dùng graph để tìm điểm bắt đầu, xác minh file thật. Chưa rebuild toàn graph trong bootstrap |
| C13 | Timestamp host/tool nằm 2026-11-21 UTC; ngày client 2026-11-22 Asia/Saigon | Báo cáo dùng ngày client; raw artifact/Playwright filenames giữ nguyên, không sửa timestamp bằng tay |

## Cách giải quyết

Ghi file/schema/output đối chứng, phân loại factual drift hay quyết định kiến trúc. Codex đề xuất patch trong task có owner; người dùng phê duyệt quyết định/integration. Không xóa lịch sử mâu thuẫn để làm báo cáo xanh. Khi source đổi sau snapshot, đánh dấu bằng chứng bị ảnh hưởng là NOT_VERIFIED rồi chạy lại phần liên quan.

Tài liệu [CURRENT_STATE](CURRENT_STATE.md) là kết luận audit theo snapshot này; schema runtime/OpenAPI và tests sau sửa là nguồn để chốt hợp đồng cho lần giao việc tiếp theo. Không chép nguyên master prompt vào core context.
