# QA-25 — Nghiệm thu độc lập toàn hệ thống và chuẩn bị trình bày đồ án

Bạn là coding agent thực hiện tại `D:\luufilecode\DoAnTotNghiep`. Người dùng là sinh viên làm đồ án Retail Decision AI, sử dụng dữ liệu tổng hợp có cấu trúc. Sau DATA-23 và REPORTS-24, nhiệm vụ này là kiểm chứng độc lập phiên bản hiện tại, sửa lỗi tái hiện được và chuẩn bị tài liệu/kịch bản sử dụng để trình bày. Không tự thêm phân hệ mới hoặc mở rộng sang Mobile/deploy/cloud.

Thực hiện liên tục M0–M6 và cập nhật tiến độ sau mỗi mốc. Không chỉ trả checklist; thực sự đọc source, chạy kiểm tra, ghi bằng chứng và xử lý lỗi trong phạm vi được giao.

## A. Điều kiện và thông tin tham chiếu

Đọc `AGENTS.md`, instructions theo thư mục, `docs/orchestration/{SOURCE_OF_TRUTH,CURRENT_STATE,TASK_BOARD}.md`, `docs/PROJECT_STATUS.md`, handover/evidence DATA-23 và REPORTS-24, `docs/REPORTING.md`, tài liệu phương pháp/kiến trúc/đánh giá ML và các skills QA, API, forecast validation/evaluation phù hợp.

Handover gần nhất báo:

- DATA-23/nguồn `student_retail_v2_1`: 41.136 đơn, 126.465 dòng, 181.756 đơn vị bán, 4.618.756.400 VND, 120 sản phẩm (114 active/6 inactive), tồn 4.039, 730 ngày liên tục.
- Nguồn cũ `default_retail`: 1.800 đơn, 667.340.000 VND, 120 sản phẩm, tồn 8.537; admin giữ nguyên.
- Forecast Ridge chọn trên Validation, tổng 44.407.062 VND cho `2026-11-24..2026-11-30`, WAPE Test khoảng 12,04%, protocol `target-aware-h7-v1`.
- REPORTS-24: 4 loại báo cáo, CSV/BOM/snapshot guard, in PDF và AI theo yêu cầu; gate được báo 203 pytest, 44 Web unit, lint/typecheck/build 18 routes, 27 browser checks và 2 live AI calls.

Đây là số liệu tham chiếu từ bàn giao, **không phải kết quả QA-25 đã chạy**. Đo lại namespace/snapshot và đối chiếu. Không sửa dữ liệu để khớp số tham chiếu nếu hiện trạng đã thay đổi hợp lệ; giải thích khác biệt và cập nhật baseline.

Chỉ bắt đầu phần sửa chung khi DATA-23 và REPORTS-24 đã có bàn giao phù hợp và không còn agent đang sửa các source đó. Thiếu điều kiện thì nêu đúng prerequisite chưa đạt, không chạy chồng hoặc làm lại các task nhập liệu.

## B. Quy tắc bảo toàn

1. Không đòi dữ liệu doanh nghiệp thật; giữ `DEMO_SYNTHETIC_DATA` trong DB/API/manifest/AI context/hồ sơ nghiên cứu. Không đổi thành REAL_DATA hoặc giả nguồn được doanh nghiệp xác nhận.
2. UI tiếp tục tiếng Việt đời thường, không lộ chú thích demo/giả lập/mock/synthetic hay thuật ngữ API/Backend/model/KPI/mã lỗi/path. Ghi nguồn gốc và giới hạn khoa học trung thực trong hồ sơ đồ án, không thêm các ghi chú kỹ thuật dài lên sản phẩm.
3. Không reset admin, sửa mật khẩu, xóa/ghi đè giao dịch/tồn kho/Gold/model hoặc nhập lại bộ dữ liệu. Kiểm thử có ghi/đổi nguồn/fault injection dùng DB/schema và thư mục riêng được guard; canonical chỉ smoke đọc hoặc thao tác được task xác định rõ là an toàn.
4. Người dùng đã cho phép sử dụng cấu hình mật khẩu/API key local để hoàn tất công việc. Dùng trong process/config cần thiết, không in secret, DSN có mật khẩu, cookie/token, nội dung env, raw orders hoặc PII vào output/evidence/AI. Không yêu cầu người dùng cấp lại quyền chỉ vì bước cần đọc cấu hình đã có; không thay cấu hình coding agent/gateway toàn cục.
5. Web duy nhất `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`; không tự đổi sang 3001/3002 hoặc kill ứng dụng khác. Test có cổng tạm nhưng không bàn giao link test. Giữ cấu hình namespace/Gemini đang hoạt động.
6. Không commit/push/deploy, không cài hạ tầng nặng/dependency khi công cụ đã có đủ. Giữ cấu trúc Backend/Frontend/Data/Tests/Docs rõ ràng; không refactor lớn hay đổi thiết kế toàn trang trong task nghiệm thu.

## M0 — Chốt baseline và ma trận nghiệm thu

- Kiểm git status/diff, phiên bản tool/dependencies cần thiết, health/tiến trình đúng project và trạng thái namespace/DB/snapshot/forecast/queue đang active.
- Lưu hash/counters bảo vệ cho dữ liệu, artifact, cấu hình không chứa secret và admin; phân biệt tổng toàn DB với tổng riêng nguồn.
- Đọc source kết nối giữa route → service/repository → DB/Gold/artifact và các consumers quan trọng; không chỉ đọc handover hay test có sẵn. Lập danh sách điều chưa kiểm chứng độc lập.
- Tạo `docs/orchestration/progress/QA-25.md` và `docs/acceptance/ACCEPTANCE_MATRIX.md`. Mỗi case có ID, yêu cầu, nguồn dữ liệu, môi trường/role, bước chạy, kết quả kỳ vọng, PASS/FAIL/NOT_RUN, bằng chứng và giới hạn. Không dùng phần trăm hoàn thành ước lượng.

## M1 — Đối chiếu dữ liệu và quyền truy cập

- Kiểm read-only `student_retail_v2_1` từ source/expected v2.1 → PostgreSQL → Gold → Analytics → Reports; đối chiếu đơn distinct, doanh thu, quantity, sản phẩm và tồn theo điểm bán.
- Đặc biệt kiểm đơn nhiều sản phẩm: không cộng số đơn theo sản phẩm/danh mục rồi gọi là tổng đơn. Kiểm khoảng ngày/danh mục/từ khóa, ngày biên, tháng thiếu ngày, giá 0 hợp lệ, trạng thái ngừng bán và null khác 0.
- Kiểm nguồn cũ vẫn nguyên vẹn, mọi endpoint tôn trọng namespace đang cấu hình, worker không claim job namespace khác. Không đổi active source trên canonical để dựng test.
- Lập ma trận 4 roles admin/manager/analyst/viewer theo permissions thực: menu, truy cập trực tiếp URL, gọi API, CSV/print và AI. Nút ẩn không thay cho kiểm quyền server; token/cookie/login/logout/revoke vẫn đúng.
- Thực hiện kiểm thử Auth có ghi trong schema test, giữ tài khoản/mật khẩu hiện tại của admin live. Không tạo token giả hoặc đăng nhập giả để làm bằng chứng.

## M2 — Kiểm chứng dự báo và diễn giải AI

- Xác minh model artifact hash/protocol/namespace/currency/source fingerprint/cutoff/7 ngày dự báo. Forecast, Decisions, Assistant và Reports phải dùng cùng kết quả khi scope hợp lệ; khi lọc subset/kỳ lịch sử không được gán forecast tổng thể thành forecast của subset.
- Kiểm ranh giới target-aware Train/Validation/Calibration/Test, embargo, features chỉ dùng <=T, scaler chỉ fit Train; tận dụng tests và dữ liệu đánh giá đã lưu. Không retrain/tạo lại bộ dữ liệu hay thay model active khi không có lỗi khoa học tái hiện được cần sửa. Thực nghiệm phụ nếu thật sự cần chỉ chạy offline vào output riêng.
- Đối chiếu các bảng metric/số mẫu với artifact/báo cáo gốc, ghi MAE/RMSE/WAPE và baseline trung thực. Không viết WAPE 12,04% thành accuracy 87,96%, không nhận kết quả synthetic là hiệu năng doanh nghiệp thật.
- Handover DATA-23 cho biết Moving Average có MAE Test thấp hơn nhẹ Ridge, còn Ridge thắng Validation. Kiểm điều đó và giải thích đúng trong hồ sơ; không chọn lại model theo Test để làm đẹp kết quả.
- Khoảng dự báo chỉ hiển thị khi CALIBRATED/bounds hợp lệ; độ phủ đo trên các ô origin×horizon chồng lấp không phải các ngày độc lập hoàn toàn và không bảo đảm xác suất doanh thu tương lai.
- Kiểm ngày dữ liệu/dự báo thực tế. Khi đồng hồ trôi hoặc sales chưa cập nhật, không tự dời ngày dự báo hoặc gọi kết quả cũ là 7 ngày mới tính từ hôm nay; hiển thị phạm vi thực bằng copy dễ hiểu.
- AI chỉ gửi context tổng hợp đúng scope; không gửi raw orders/path/secret/latent demand. Kiểm chống chỉ dẫn nhúng trong câu hỏi/nhãn sản phẩm, kết quả đến trễ sau đổi filter, thiếu context, timeout/rate limit và không fallback giả. Kiểm live tối đa 2 lượt sau sửa source cuối; ghi riêng HTTP/status/nguồn/scope/thời gian thực, không báo live PASS từ mock. Nếu nhà cung cấp lỗi, giữ bằng chứng và trạng thái chưa xác minh cho phần đó, không gọi vô hạn.

## M3 — Nghiệm thu báo cáo, tải file và bản in

- Dùng đủ 4 loại Reports. Đọc lại CSV tải qua **BFF thật** bằng CSV parser độc lập: BOM/Unicode/header/ISO dates/VND nguyên, đủ mọi dòng theo filter, totals khớp preview và nguồn; không chỉ đếm dòng DOM hoặc kiểm HTTP 200.
- Kiểm lỗi 401/403/422/409/5xx, response JSON không mang tên CSV, Content-Disposition an toàn, no-store, không rò session/token. Kiểm formula injection ở text cells và giữ numeric cells đúng kiểu.
- Trong môi trường cô lập, thay phiên dữ liệu giữa preview/download/AI để xác minh snapshot guard và stale UI, không tải số liệu từ nguồn/bộ lọc khác.
- Tạo PDF test bằng cơ chế in, kiểm đúng phạm vi giấy/cột/tiền/tổng, đủ sản phẩm/dòng cuối, header lặp qua trang và không có sidebar/nút/ghi chú kỹ thuật. Đọc text/ID thực từ PDF bằng công cụ sẵn có; không gọi 120 dòng trong DOM là bằng chứng rằng PDF đã có đủ 120 dòng.
- Bảo đảm mở trang/đổi bộ lọc/tải/in không tự gọi AI; AI chỉ chạy khi người có quyền chủ động bấm và chỉ diễn giải snapshot/phạm vi tương ứng.

## M4 — Kiểm tra browser, luồng sử dụng và sửa lỗi

- Playwright trên toàn bộ route người dùng: login, change-password trong môi trường test, dashboard, analytics, data-quality, sales, products, forecasting, decisions, assistant, reports, settings. Test 1440×900, 768×1024, 375×812; kiểm đủ các trạng thái và nội dung chứ không chỉ URL 200.
- Chạy một hành trình thực xuyên module trong schema test: đăng nhập → preview/nhập hợp lệ → đối chiếu tổng → kiểm Products/Inventory → dự báo/nguồn lệch → cảnh báo → AI → tải/in báo cáo → logout. Dữ liệu fixture/audit được cô lập; không nhập giao dịch thử vào canonical.
- Kiểm loading/empty/error/retry khi API thật của môi trường test dừng/khôi phục, double submit, request trễ, bộ lọc/phân trang, menu mobile, overflow, keyboard/focus/labels, tooltip/aria và tiếng Việt. Xem screenshot thực; không báo đẹp/đúng chỉ từ test tự động.
- Với lỗi tái hiện được, ghi mức độ, bước tái hiện, expected/actual, file/nguyên nhân và tác động. Sửa nhỏ nhất đúng nguyên nhân, thêm regression cần thiết; không mock runtime, hardcode totals, skip test, tắt rule hay hạ chuẩn.
- Không để findings nghiêm trọng liên quan mất dữ liệu, rò nguồn/secret, sai tổng, sai quyền, crash hoặc tải/in thiếu dữ liệu bị gộp thành note không chặn nghiệm thu. Nếu không thể sửa trong phạm vi, báo rõ còn lỗi và lý do, không tự tuyên bố toàn hệ thống đã đạt.

## M5 — Gate cuối và bảo toàn

- Sau sửa source cuối, chạy `.\scripts\check.ps1 -EnvFile .env.auth.local`, quan sát exit/counts thực; chạy lại browser và các regression bị tác động. Nếu không có source sửa, vẫn thực hiện một lượt gate nghiệm thu độc lập và ghi rõ snapshot kiểm; không lấy 203/44/27 của REPORTS-24 làm kết quả của QA-25.
- Không lặp lại test/generation/train không cần thiết sau khi đã có kết quả hợp lệ cho source cuối. Tách warning thư viện, expected fault injection và lỗi không dự kiến; không che FAIL bằng số tổng PASS.
- Đối chiếu hash/counters M0 của active và nguồn cũ, admin, artifact và source config; mọi thay đổi hợp lệ phải có lý do. Dọn đúng schema/credentials/server test do task tạo, không xóa tài nguyên không thuộc task.
- Giữ canonical 3000/8000 hoạt động, kiểm health, login page và smoke đọc. Ghi rõ phần canonical nào đã kiểm thực, phần nào chỉ kiểm bằng tài khoản/schema cô lập; không nói đã xác thực mật khẩu admin live nếu chưa làm.

## M6 — Hồ sơ sử dụng và trình bày đồ án

Tạo/cập nhật các tài liệu Markdown bằng tiếng Việt, dựa trên phiên bản đã kiểm:

1. `docs/acceptance/ACCEPTANCE_MATRIX.md`: kết quả từng yêu cầu và bằng chứng, defects còn mở/đã sửa/NOT_RUN.
2. `docs/acceptance/USER_GUIDE.md`: cách mở/đăng nhập, nhập dữ liệu, đọc báo cáo, lọc, xem dự báo/cảnh báo, hỏi AI, tải CSV/in PDF, xử lý lỗi thông thường. Không ghi mật khẩu/key thực hoặc chi tiết nội bộ không cần cho người dùng.
3. `docs/acceptance/DEFENSE_WALKTHROUGH.md`: kịch bản trình bày 10–15 phút, thứ tự thao tác, kết quả cần chỉ ra lấy từ số liệu đã đo, ảnh/tệp minh chứng và phương án khi provider AI/mạng tạm lỗi. Không chuẩn bị câu trả lời giả rồi gắn nhãn là AI live.
4. `docs/acceptance/RESEARCH_LIMITATIONS.md`: nguồn tổng hợp và giả định generator, baseline/Validation/Test, sai số và giới hạn calibration/scope, khác biệt ML dự báo với Gemini diễn giải, không tự đặt hàng và không suy tồn từ doanh thu. Đây là hồ sơ nghiên cứu; không đẩy chú thích kỹ thuật lên UI sản phẩm.
5. `docs/acceptance/REPRODUCE.md`: lệnh cài/chạy/kiểm thử và tạo dữ liệu/khôi phục nguồn theo công cụ hiện có, từ checkout đến 3000/8000, migrations và biến cấu hình bằng placeholder. Không dùng secret thật, không thêm dependency/cấu hình global hoặc đóng gói .env/token/node_modules/.venv/logs vào file chia sẻ.

Đồng bộ những mô tả trạng thái hiện tại sai/lỗi thời trong README và docs; giữ các quy tắc an toàn/kiến trúc và bằng chứng lịch sử có mốc, không sửa lịch sử test để làm báo cáo xanh. Cập nhật PROJECT_STATUS/CURRENT_STATE/TASK_BOARD/PROGRESS_SUMMARY, `docs/orchestration/progress/QA-25.md`, `handovers/QA-25.md`, `evidence/QA_25_RESULTS.json` và ảnh/CSV/PDF bằng chứng.

Bàn giao: đã kiểm/sửa gì, file và lệnh thực tế, counts/exit codes sau sửa cuối, dữ liệu/provenance được bảo toàn thế nào, hạn chế và các mục chưa kiểm, link sử dụng. Chỉ ghi `READY_FOR_REVIEW` trong phạm vi đã có bằng chứng; nghiệm thu của người dùng/giảng viên vẫn do người đó quyết định. Không tự USER_APPROVED/commit/push/deploy.

**Bắt đầu M0 ngay. Tự hoàn tất các phần đã được cho phép, cập nhật tiến độ theo mốc, không yêu cầu sinh viên có dữ liệu doanh nghiệp thật để tiếp tục đồ án.**
