# Lộ trình theo bằng chứng

> **Lộ trình hiện hành — v4, 2026-11-24:** [Kế hoạch hệ thống đầy đủ và dashboard theo ảnh](PRODUCT_PLAN_V4.md), [đặc tả20 khối](DASHBOARD_OVERVIEW_SPEC_V4.md) và [45 prompt đã soạn](PROMPT_CATALOG_V4.md) là thứ tự triển khai hiện tại. Prompt01 baseline/contracts, Prompt02 nâng UI sớm, rồi metric/filters/chi nhánh và các phân hệ. Audit v3 giữ làm bằng chứng nguồn, các ghi chú v2/v3 bên dưới là lịch sử. Chưa prompt mới nào được thực thi.

> **Lộ trình hiện hành — v3, 2026-11-24:** Sau tài liệu chức năng mới của người dùng, xem [audit 30 nhóm](FEATURE_AUDIT_V3.md), [backlog](FEATURE_BACKLOG_V3.md) và [PRODUCT_PLAN_V3.md](PRODUCT_PLAN_V3.md). Kế hoạch v3 thay thứ tự ưu tiên v2, đưa KPI/Data Quality và chuỗi Decision Intelligence vào trục chính; STOCK-28 thuộc nhánh vận hành. Mọi chặng mới vẫn chưa triển khai. Các ghi chú v2/2026-11-22 bên dưới giữ làm lịch sử.

> **Lộ trình hiện hành — 2026-11-24:** Người dùng yêu cầu tiếp tục phát triển sản phẩm. Xem [PRODUCT_ROADMAP_V2.md](PRODUCT_ROADMAP_V2.md) cho 12 chặng bổ sung có phụ thuộc và tiêu chí nghiệm thu; bước đề xuất đầu tiên là STOCK-28. Nội dung audit 2026-11-22 bên dưới được giữ làm lịch sử, không xem là trạng thái hiện tại hoặc yêu cầu đóng sản phẩm để làm báo cáo.

Audit 2026-11-22, HEAD `UNBORN`. Không chọn Phase05 chỉ vì tài liệu trước ghi Phase04 hoàn tất.

| Chặng | Mục tiêu / gate ra khỏi chặng |
|---|---|
| 0. Baseline và khả năng tái lập | Dừng ghi file chồng nhau; kiểm tra toàn bộ untracked, bảo vệ dữ liệu và model; người dùng thống nhất baseline. Test phải chạy với model dir tạm, không phụ thuộc cache cá nhân |
| 1. Sửa hệ thống hiện có | BE-01 sửa nhánh lỗi forecast và test độc lập; FE-01 sửa tiền tệ dashboard. Không đổi success contract. Review lỗi/integration trên baseline chung |
| 2. Độ tin cậy dữ liệu và ML | ML-01: target-aware split, seasonal baseline chuẩn, readiness đúng số mẫu, zero denominator, intervals có phương pháp/coverage, model/cache nhất quán. Chạy thí nghiệm lại vào thư mục tạm; thay mọi kết luận chưa có bằng chứng |
| 3. Chứng minh bài toán nghiên cứu | Chốt nguồn dữ liệu có giấy phép, currency, calendar/missing-day, target/horizon; baseline công bằng và holdout theo thời gian. Dữ liệu giả lập dài hơn chỉ chứng minh kỹ thuật |
| 4. Gemini có kiểm soát | Sau dữ liệu/ML đã kiểm chứng: contract assistant, context giới hạn, unavailable/timeout/cost/rate limit, test mock trước; key/billing/network thật chờ phê duyệt riêng |
| 5. Decision Support | Bắt đầu bằng tóm tắt bằng chứng và gợi ý kiểm tra; không suy diễn nguyên nhân hoặc lượng nhập hàng khi thiếu tồn kho/lead time. Quyết định do con người duyệt |
| 6. Vận hành và tốt nghiệp | PostgreSQL nếu workflow thật cần, auth/RBAC theo khảo sát, migrations an toàn, observability, deployment, data lineage, báo cáo thực nghiệm có thể tái lập |
| 7. Mobile tương lai | Sau API ổn định và nhu cầu xác nhận; không triển khai trong bootstrap |

## Dependency graph cho 5 việc ưu tiên

```mermaid
flowchart LR
  GOV01["GOV-01: baseline và nguồn dữ liệu"] --> BE01["BE-01: API dự báo và test"]
  GOV01 --> FE01["FE-01: tiền tệ Dashboard"]
  BE01 --> ML01["ML-01: sửa kiểm định ML"]
  GOV01 --> ML01
  BE01 --> FE02["FE-02: trạng thái dự báo trung thực"]
  ML01 --> FE02
```

BE-01 và FE-01 tách file, không phụ thuộc nhau về code/contract. GOV-01 có thể làm phần khảo sát dữ liệu tiếp trong khi hai agent sửa code, nhưng phần baseline/ownership phải xong trước. ML-01 không giao song song với BE-01 do chạm cùng module ML/test.

Rủi ro phương pháp được ưu tiên trước Generative AI vì nó ảnh hưởng trực tiếp kết luận đồ án. Không thêm framework, orchestration engine hoặc ML service riêng để sửa những lỗi đã có thể xử lý trong kiến trúc hiện tại.
