# Ma Trận Nghiệm Thu Tích Hợp — Lộ Trình v4 (`OVERVIEW-73`, 2026-11-28)

> **Trạng thái nghiệm thu:** `READY_FOR_REVIEW_BY_SCOPE` *(bước `45/45` của lộ trình v4 đã triển khai và kiểm chứng cục bộ; **CHƯA tự gắn `USER_APPROVED`** và **KHÔNG tuyên bố hoàn tất 100% production doanh nghiệp** do vẫn còn các hạng mục cần dữ liệu doanh nghiệp thật `REAL_DATA`, cấu hình nhà cung cấp/hạ tầng ngoài và kiểm thử phần cứng di động vật lý).*

---

## 1. Bảng Phân Loại Trạng Thái Trung Thực

| Nhãn trạng thái | Ý nghĩa kiểm chứng |
|---|---|
| `VERIFIED_LOCAL_SYNTHETIC` | Đã triển khai end-to-end (Backend + DB + UI/Mobile), vượt qua `pytest`, unit test, `lint`/`typecheck`/`next build` và Playwright Chrome trên dữ liệu tổng hợp có cấu trúc (`DEMO_SYNTHETIC_DATA`, `student_retail_v2_1` & `default_retail`). |
| `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Mã nguồn, lược đồ CSDL, hợp đồng API, kiểm thử tự động và cổng chặn fail-closed (`503` / `CheckConstraint`) đã kiểm chứng đạt, **nhưng chưa xác thực kết nối live ngoài** vì chưa cấp phát tài khoản/khóa/hạ tầng ngoài (OIDC, cổng thanh toán, FCM/APNs/Expo Push, MySQL/SQL Server driver, Docker Iceberg/MinIO, GitHub Actions remote CI). |
| `NOT_RUN_PHYSICAL_DEVICE` | Ứng dụng Mobile Expo SDK `54.0.38` đã kiểm chứng unit/TS, biên dịch Android Hermes `.hbc` (`728` modules) và Expo Web trên Playwright Chrome cô lập (`14/14`), nhưng **chưa chạy thử trên điện thoại iOS/Android vật lý** vì máy Windows cục bộ không có `adb`/Emulator hoặc Xcode Simulator. |
| `PENDING_ENTERPRISE_REAL_DATA` | Chưa có dữ liệu doanh nghiệp thật (`REAL_DATA`) và phê duyệt định nghĩa nghiệp vụ chính thức từ doanh nghiệp (xem [UNCONFIRMED_REQUIREMENTS.md](../UNCONFIRMED_REQUIREMENTS.md)). |

---

## 2. Ma Trận 20 Khối Dashboard Điều Hành (`D01`–`D20`)

| Khối | Tên khối | Thực thi thực tế trên `/dashboard` & `AppShell` | Trạng thái |
|---|---|---|---|
| **D01** | Sidebar / Header / Brand | `AppShell` + `nav-items.ts`: `4` nhóm chuẩn tiếng Việt (`Phân tích & Vận hành`, `AI & Quyết định`, `Dữ liệu & Nền tảng`, `Hệ thống`), `28` tuyến duy nhất (`0` trùng lặp `/knowledge`), biểu trưng Retail Signal, bộ chuyển tổ chức/gói, trạng thái AI/API thật, chuông thông báo, mobile drawer có focus-trap + `Escape`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D02** | Kỳ phân tích & bộ lọc chung | Kỳ ngày, danh mục, sản phẩm, kênh bán, chi nhánh (`ORG-45`), mức thời gian (`ngày/tuần/tháng/năm`), so sánh kỳ (`kỳ liền trước` / `cùng kỳ năm trước`), đồng bộ URL + nút Back/Forward + Đặt lại. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D03** | Dải ngữ cảnh nguồn, quy mô & cập nhật | Kỳ dữ liệu thật (`24/11/2024 – 23/11/2026`), nguồn phân tích, `126.465 dòng giao dịch` tách bạch với `41.136 đơn`, đơn vị `VND` cố định (không dropdown giả), nhãn độ mới SLA, lịch nền và thời gian tải giao diện (`ms`). | `VERIFIED_LOCAL_SYNTHETIC` |
| **D04** | Sáu thẻ chỉ số chính | `KpiCard` nối `METRIC-41` (`4.618.756.400 ₫`, `41.136`, `181.756`, `112.280 ₫`, biến động so kỳ, sai số dự báo) kèm **lối tắt drill-down giữ nguyên bộ lọc** trên cả 6 thẻ. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D05** | Sai số & chất lượng dự báo | Hiển thị trung thực sai số kỳ đánh giá (`14,31%` / theo phạm vi lọc) — **tuyệt đối không tính `100 - WAPE`** hay chép `97,4%` từ ảnh tham chiếu; liên kết sang `/forecasting?view=monitoring`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D06** | Xu hướng thực tế / so kỳ / dự báo | `RevenueTrendChart`: chuyển `Doanh thu / Đơn hàng / Sản lượng`, `Ngày / Tuần / Tháng / Năm`, mốc bất thường căn theo ngày, chỉ chồng dự báo + khoảng tin cậy đúng mức hiệu chuẩn (`80%`) khi khớp phạm vi, không gắn dự báo doanh thu lên trục số đơn. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D07** | Top sản phẩm bán chạy | `TopProductsTable`: xếp hạng toàn tập lọc phía Backend, click lọc nhanh, lối tắt `/products`, `/analytics`, `/sales`, `/scenarios`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D08** | Cơ cấu theo danh mục | `CategoryBreakdownCard`: donut tỷ trọng trên cùng tập lọc, click danh mục lọc chéo, trạng thái rỗng an toàn khi mẫu số = 0. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D09** | Hiệu suất chi nhánh / kênh | `BranchPerformanceCard`: báo trung thực `Chưa áp dụng (0,0%)` khi dữ liệu lịch sử chưa gắn mã chi nhánh vật lý (không lấy kho tồn làm doanh thu), đồng thời cung cấp chip lọc nhanh theo kênh bán có ghi chú tách bạch. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D10** | Khuyến nghị & việc cần làm | `PriorityRecommendationsCard`: quy tắc xác định + đề xuất quyết định + bổ sung hàng (`REPLENISH-34`) dùng nhãn `Ưu tiên cao` / điểm có công thức — **không hiển thị `% tin cậy` giả** như `98%/95%/92%`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D11** | Chất lượng dữ liệu & vòng đời kho | `DataQualitySummaryCard`: tỷ lệ hợp lệ đúng cùng báo cáo/batch, cổng chất lượng, độ mới SLA và dải tóm tắt vòng đời kho dữ liệu `LAKE-72` (ẩn với `viewer`). | `VERIFIED_LOCAL_SYNTHETIC` |
| **D12** | Tóm tắt dự báo | `ForecastSummaryCard`: kỳ hạn thật (`7/14/30` ngày khi có artifact hợp lệ), ngày neo theo cutoff nguồn, tổng tiền dự báo, không bịa H30 từ H7. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D13** | Bất thường, cảnh báo & hộp thư | `AnomalySummaryCard` + `NotificationBellMenu`: phát hiện bất thường qua cổng chất lượng, chuông hộp thư có số chưa đọc thực, phân công/xử lý. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D14** | Xuất báo cáo đồng bộ bộ lọc | Xuất `.xlsx` / `.csv` mang đúng bộ lọc & `snapshot_token`, liên kết `/reports` bảo toàn tham số. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D15** | Cá nhân hóa & chia sẻ bố cục | `DashboardBuilderDrawer` + `DashboardSnapshotModal`: `17` widget theo quyền (`admin/manager: 17`, `viewer: 11`), kéo thả / phím `Alt+↑/↓`, lưu mẫu, khôi phục mặc định và chụp chia sẻ có ACL. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D16** | Làm mới, chống ghi đè & độ trễ | Hủy yêu cầu cũ (`AbortController`), đo thời gian làm mới thực tế (`ms`), phân biệt thời điểm tải trình duyệt với thời điểm công bố nguồn. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D17** | Sức khỏe kết nối, tác vụ, kiểm toán, vận hành & di động | `SourceSyncCard`: kết nối nguồn + độ trễ thực đo (`CONNECT-71`), lịch tác vụ (`JOBS-58`), kiểm định xuất bản (`QUALITY-42`), lịch dự báo (`MODEL-48`), kiểm toán (`AUDIT-67`), sức khỏe dịch vụ (`OPS-39`) và **đồng nhất ứng dụng di động `Hợp đồng chung v1` (`MOBILE-54`)** — phân quyền chặt, ẩn với `viewer`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D18** | Tồn kho, cung ứng & lợi nhuận | `InventoryOperationsCard`: sổ kho giao dịch (`STOCK-28`), đặt mua/nhập hàng (`PURCHASE-29`), bán hàng (`SALES-30`), trả hàng/giá vốn/lợi nhuận gộp (`FINANCE-31`) và độ phủ giá vốn trung thực (`NULL` khi chưa xác thực). | `VERIFIED_LOCAL_SYNTHETIC` |
| **D19** | Trợ lý phân tích & nguồn trích dẫn | `AssistantOverviewCard` + nút `Hỏi trợ lý`: giữ ngữ cảnh lọc + `snapshot_id`, kiểm chứng số học + nguồn tài liệu có ACL (`KNOWLEDGE-51`), **`0` lượt LLM trả phí thụ động** khi mở `/dashboard`, ẩn hoàn toàn với `viewer`. | `VERIFIED_LOCAL_SYNTHETIC` |
| **D20** | Mục tiêu, quyết định, nhân quả & mô phỏng | `TargetProgressCard` + `SavedScenarioOverviewCard`: tiến độ mục tiêu doanh thu (`ANALYTICS-32`), quyết định đã duyệt & đánh giá trước–sau (`DECISION-50`), ước lượng tác động đối chứng (`CAUSAL-64`) và mô phỏng rủi ro / tối ưu ngân sách (`SIMULATION-66`, `auto_execution_enabled=False`). | `VERIFIED_LOCAL_SYNTHETIC` |

---

## 3. Ma Trận Đối Chiếu 30 Nhóm / 206 Mục Tính Năng (`FEATURE_BACKLOG_V3` -> Lộ Trình v4)

> Giữ nguyên không chỉnh sửa baseline audit lịch sử ngày `2026-11-24` trong [PROMPT_BACKLOG_V4.json](PROMPT_BACKLOG_V4.json) (`40 CODE_PRESENT`, `69 PARTIAL`, `97 NOT_FOUND_IN_REVIEW`; tổng `206` mục). Bảng dưới ghi nhận trạng thái thực tế sau hoàn tất chuỗi `01..45`:

| Nhóm | Số mục | Prompt chủ trì (`READY_FOR_REVIEW`) | Trạng thái sau v4 | Ghi chú trung thực về phạm vi / điều kiện ngoài |
|---|---:|---|---|---|
| S02 — Tài khoản, phân quyền & bảo mật danh tính | 10 | `05 ORG-45`, `37 AUDIT-67`, `39 IDENTITY-68`, `40 TENANT-69` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Auth Argon2id, 4 vai trò, MFA TOTP RFC 6238, khôi phục mật khẩu, ABAC đã kiểm chứng thật; OIDC Google/Microsoft PKCE fail-closed `503` khi chưa cấu hình secret ngoài. |
| S03 — Tổ chức, chi nhánh & lịch kinh doanh | 6 | `05 ORG-45` | `VERIFIED_LOCAL_SYNTHETIC` | Đủ chi nhánh/kho/lịch/phạm vi người dùng; nguồn tổng hợp lịch sử hiện `0%` ánh xạ chi nhánh vật lý (hiển thị trung thực). |
| S04 — Sản phẩm, biến thể & lịch sử giá | 8 | `06 PRODUCT-57`, `12 ANALYTICS-32`, `18 ANOMALY-49` | `VERIFIED_LOCAL_SYNTHETIC` | Cây danh mục, biến thể, bảng giá theo thời hạn, kiểm tra nhập khẩu đã kiểm chứng. |
| S05 — Giao dịch bán hàng, trả hàng & lợi nhuận | 10 | `07..09`, `12`, `16`, `28 SALES-30`, `29 FINANCE-31`, `42 CONNECT-71` | `VERIFIED_LOCAL_SYNTHETIC` | Nhập CSV/XLSX 2 bước, đơn bán vận hành nguyên tử, trả hàng & giá vốn bình quân gia quyền `Decimal` VND; thu tiền ghi nhận thủ công (`MANUAL_RECORD_ONLY_NO_LIVE_BANK`). |
| S06 — Kho hàng, mua hàng & bổ sung tồn | 8 | `26 STOCK-28`, `27 PURCHASE-29`, `30 REPLENISH-34`, `36 SIMULATION-66` | `VERIFIED_LOCAL_SYNTHETIC` | Sổ cái kho 3NF, chuyển kho, kiểm kê, nhà cung cấp, PO, đề xuất bổ sung chỉ sinh bản nháp (`NO AUTO-ORDER`). |
| S07 — Khách hàng, RFM, cohort & riêng tư | 6 | `31 CUSTOMER-38`, `33 RECOMMEND-63` | `VERIFIED_LOCAL_SYNTHETIC` | Tách PII, opt-out, xóa ẩn danh, RFM/KMeans/cohort, tách bạch khách lẻ ẩn danh; chưa có dữ liệu khách doanh nghiệp thật. |
| S08 — Tích hợp nguồn dữ liệu, connector & CDC | 10 | `07`, `08`, `09`, `11`, `42 CONNECT-71` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | CSV/XLSX, REST, Webhook/CDC HMAC-SHA256, PostgreSQL read-only chạy thật; MySQL/SQL Server driver tùy chọn chưa cài (`503` trung thực). |
| S09 — Lakehouse, phiên chụp & vòng đời nâng cấp | 7 | `10 LAKE-59`, `43 LAKE-72` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | DuckDB + Parquet cục bộ, nén gộp không phá hủy, tiến hóa lược đồ, ngữ nghĩa đa nguồn chạy thật; Iceberg REST/MinIO tách biệt (`infra/compose.lakehouse-iceberg.yml`) chưa cấp phát (`iceberg_enabled=False`, `503` fail-closed). |
| S10 — Chất lượng dữ liệu, profiling & hợp đồng | 9 | `11 QUALITY-42`, `17 MODEL-48`, `22 KNOWLEDGE-51` | `VERIFIED_LOCAL_SYNTHETIC` | Profiling, freshness SLA, hợp đồng dữ liệu và cách ly bản ghi lỗi đã kiểm chứng. |
| S11 — Tầng chỉ số dùng chung (`METRIC-41`) | 6 | `03 METRIC-41` | `VERIFIED_LOCAL_SYNTHETIC` | Một định nghĩa chỉ số thống nhất cho Web `/dashboard`, `/analytics`, `/reports`, AI và Mobile `/api/v1/mobile/sync/read-bundle`. |
| S12 — Dashboard điều hành & cá nhân hóa | 8 | `02`, `04`, `05`, `12`, `13`, `14 DASH-47`, `19`, `45 OVERVIEW-73` | `VERIFIED_LOCAL_SYNTHETIC` | Đủ 20 khối `D01`–`D20`, 17 widget builder, chia sẻ ACL, kiểm chứng Playwright 4 vai trò 6 khung hình (`18/18 PASS`). |
| S13 — Phân tích chuyên sâu BI & drill-down | 5 | `12 ANALYTICS-32`, `33 RECOMMEND-63` | `VERIFIED_LOCAL_SYNTHETIC` | Phân rã giá–sản lượng, Pareto ABC/XYZ, mục tiêu doanh thu và lọc chéo. |
| S14 — Báo cáo mẫu, xuất Excel/PDF & lịch sử | 7 | `13 REPORT-46` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Xem trước, mẫu báo cáo, xuất `.xlsx`/`.csv`/In PDF chạy thật; gửi email định kỳ ngoài bị tắt mặc định (`report_email_delivery_enabled=False`). |
| S15 — Khuyến mãi, chiến dịch & hiệu quả | 5 | `32 MARKETING-62` | `VERIFIED_LOCAL_SYNTHETIC` | Động cơ chiết khấu `Decimal`, chống cộng dồn, bất biến đơn bán, đối chiếu quan sát trước–trong–sau; khóa không tự gửi tin nhắn ra ngoài. |
| S16 — Cảnh báo, hộp thư thông báo & giao việc | 6 | `19 ALERTS-36` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Hộp thư trong ứng dụng & giao việc hoạt động thật; kênh gửi ngoài (Email/Webhook/Push) ở trạng thái fail-closed khi chưa cấu hình. |
| S17 — Dự báo chuỗi thời gian & nghiên cứu ML | 13 | `15 FORECAST-33A`, `16 FORECAST-33B`, `17 MODEL-48`, `35 FORECAST-65` | `VERIFIED_LOCAL_SYNTHETIC` | Multi-fold backtest, H7/H14/H30 theo phạm vi, registry/promote/rollback, đối chiếu khớp tổng 4 cấp MinT, phân vị không cắt chéo, Croston/SBA/TSB, chống leakage. |
| S18 — Phát hiện bất thường có đánh giá | 5 | `18 ANOMALY-49` | `VERIFIED_LOCAL_SYNTHETIC` | Phát hiện đa chiều qua cổng chất lượng, phản hồi người dùng & đánh giá độ chính xác. |
| S19 — Hỗ trợ quyết định, phê duyệt & bổ sung | 6 | `25 DECISION-50`, `30 REPLENISH-34`, `36 SIMULATION-66` | `VERIFIED_LOCAL_SYNTHETIC` | Quy trình đề xuất -> duyệt có kiểm phiên bản/idempotency -> thực thi thủ công -> theo dõi kết quả trước–sau (`auto_execution_enabled=False`). |
| S20 — Mô phỏng What-if, Monte Carlo & tối ưu | 5 | `24 SCENARIO-37`, `36 SIMULATION-66` | `VERIFIED_LOCAL_SYNTHETIC` | Độ nhạy giá–sản lượng, Monte Carlo `PCG64`, Gaussian Copula kiểm PSD, tối ưu MILP HiGHS, đối chứng baseline Mean–CVaR. |
| S21 — Trợ lý BI hội thoại, LLMOps & Agent | 9 | `20 ASSISTANT-35`, `21 LLMOPS-60`, `23 AGENT-61` | `VERIFIED_LOCAL_SYNTHETIC` | Công cụ đọc có quyền, kiểm chứng số học `EvidenceLedger`, quản trị prompt/ngân sách, quy trình Agent có phê duyệt & hủy; `0` lượt LLM thụ động trên `/dashboard`. |
| S22 — Thư viện tri thức RAG có phân quyền | 5 | `22 KNOWLEDGE-51`, `23 AGENT-61` | `VERIFIED_LOCAL_SYNTHETIC` | Quản lý phiên bản tài liệu, chống injection/lộ secret, tìm kiếm có ACL & trích dẫn nguồn. |
| S23 — Mua kèm & gợi ý sản phẩm | 4 | `33 RECOMMEND-63` | `VERIFIED_LOCAL_SYNTHETIC` | Luật kết hợp giỏ ẩn danh, MMR, cá nhân hóa có đồng thuận, kiểm định tách mốc thời gian ngoại tuyến (không bịa CTR trực tuyến). |
| S24 — Thử nghiệm đối chứng & đánh giá tác động | 4 | `25 DECISION-50`, `34 CAUSAL-64` | `VERIFIED_LOCAL_SYNTHETIC` | Power-check, giao thức tiền kiểm bất biến, AB/CUPED, DiD, AIPW, Log-Log FE, Holm-Bonferroni, E-value; cấm dùng dải dự báo làm khoảng tin cậy tác động. |
| S25 — API dùng chung, tích hợp & bảo mật cổng | 7 | `08`, `21`, `38 OPS-39`, `42 CONNECT-71` | `VERIFIED_LOCAL_SYNTHETIC` | Một Backend FastAPI `/api/v1` duy nhất (`420` paths / `462` ops), OpenAPI, BFF allowlist, CSRF/Origin, `X-Request-ID`, `X-Contract-Version`. |
| S26 — Kiểm toán tập trung, riêng tư & sao lưu | 6 | `23`, `37 AUDIT-67`, `39 IDENTITY-68` | `VERIFIED_LOCAL_SYNTHETIC` | Chuỗi băm bất biến `SHA-256` kèm trigger PostgreSQL, che bí mật/PII, sao lưu mã hóa tách phân vùng auth và kiểm thử khôi phục trên lược đồ tạm cô lập. |
| S27 — Quản trị MLOps & LLMOps | 8 | `17 MODEL-48`, `21 LLMOPS-60` | `VERIFIED_LOCAL_SYNTHETIC` | Registry, theo dõi drift/sai số, rollback, đánh giá AI và định mức chi phí. |
| S28 — Vận hành, đóng gói, đo tải & CI/CD | 8 | `09 JOBS-58`, `37 AUDIT-67`, `38 OPS-39` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | `/health/ready`, P50/P95/RPS (`10,73ms`/`16,58ms`/`21,22 rps`), security scan (`0` lỗi), release repro (`805` tệp, `0` rò rỉ `.env`), Docker/staging compose; `.github/workflows/ci.yml` chưa có lần chạy remote live trên GitHub Actions. |
| S29 — Đa tổ chức, cô lập dữ liệu & thuê bao SaaS | 5 | `40 TENANT-69`, `41 SAAS-70` | `VERIFIED_LOCAL_SYNTHETIC` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Cô lập tenant/workspace fail-closed, gói xuất portability SHA-256, định lượng sử dụng VND & entitlement chạy thật; cổng thanh toán ngoài `UNCONFIGURED` (khóa DB `CheckConstraint` không giả thu tiền). |
| S30 — Ứng dụng Mobile dùng chung Backend | 4 | `44 MOBILE-54` | `VERIFIED_LOCAL_SYNTHETIC` + `NOT_RUN_PHYSICAL_DEVICE` + `CODE_TESTED_EXTERNAL_UNCONFIGURED` | Expo SDK `54.0.38` tại `apps/mobile/` nối trực tiếp `/api/v1`, `8/8` unit, `0` TS, Android `.hbc` (`728` modules / `2,12 MB`), Playwright Expo Web (`14/14`); **chưa chạy trên thiết bị iOS/Android vật lý** và kênh push `UNCONFIGURED` (`503`). |
| S31 — Nghiệm thu tích hợp & bàn giao tổng thể | 6 | `21`, `38`, `45 OVERVIEW-73` | `VERIFIED_LOCAL_SYNTHETIC` + `PENDING_ENTERPRISE_REAL_DATA` | Toàn bộ cổng kiểm định cục bộ (`372` pytest, `137` Web unit, `8` Mobile unit, `18/18` Playwright 4 vai trò 6 khung hình, load/release/security scan) đều ĐẠT; chờ dữ liệu doanh nghiệp thật & quyết định phê duyệt của người dùng. |

---

## 4. Tóm Tắt Các Hạng Mục Chưa Live / Chưa Xác Thực Ngoài (Ghi Nhận Trung Thực)

1. **`PENDING_ENTERPRISE_REAL_DATA`:** Nguồn dữ liệu hiện hành là dữ liệu tổng hợp có cấu trúc `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`, `default_retail`); chưa có nguồn `REAL_DATA` từ doanh nghiệp và xác nhận nghiệp vụ chính thức (`docs/UNCONFIRMED_REQUIREMENTS.md`).
2. **`NOT_RUN_PHYSICAL_DEVICE`:** Ứng dụng di động `apps/mobile` chưa kiểm thử trực tiếp trên phần cứng điện thoại iOS / Android hoặc Emulator cục bộ.
3. **`CODE_TESTED_EXTERNAL_UNCONFIGURED`:** OIDC Google/Microsoft live, cổng thanh toán SaaS live, dịch vụ đẩy FCM/APNs/Expo Push live, gửi email/SMS khách hàng ngoài, driver tùy chọn MySQL (`pymysql`) / SQL Server (`pyodbc`/`pytds`), cụm Docker Apache Iceberg REST + MinIO (`infra/compose.lakehouse-iceberg.yml`) và chứng minh chạy remote live trên GitHub Actions (`.github/workflows/ci.yml`).
4. **`PENDING_USER_REVIEW`:** Chưa tự gắn `USER_APPROVED`, chưa thực hiện `git commit` / `git push` / deploy ra ngoài.
