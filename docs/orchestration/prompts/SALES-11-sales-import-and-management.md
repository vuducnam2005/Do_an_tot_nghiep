# SALES-11 — Nhập và quản lý dữ liệu bán hàng, kết nối PostgreSQL với Dashboard

## A. Metadata và cách làm việc

- Task **SALES-11**, priority **P1**, ngày **2026-11-22**, timezone **Asia/Saigon**. Một agent duy nhất thực hiện tuần tự M0–M6 đến khi hoàn tất code, kiểm thử và bàn giao.
- Workspace **D:/luufilecode/DoAnTotNghiep**. Frontend **apps/web**, Backend Python/FastAPI **services/api**. Web duy nhất **http://127.0.0.1:3000**, API nội bộ **127.0.0.1:8000**, PostgreSQL native hiện **127.0.0.1:5433**.
- Brief **READY_FOR_HANDOFF**; việc tạo prompt không có nghĩa SALES đã code hoặc agent đã nhận việc. HEAD lúc chuẩn bị là **UNBORN**, branch main; dùng snapshot, không bịa commit hoặc tạo worktree từ HEAD không tồn tại.
- Baseline tham khảo: `docs/orchestration/evidence/SALES_11_BASELINE.json`. Đối chiếu source hiện hành ở M0, không restore file theo snapshot.
- Sau MỖI mốc, cập nhật chat tiếng Việt và `docs/orchestration/progress/SALES-11.md`: đã làm, file thay đổi, kiểm thử thực chạy, phát hiện/giới hạn, bước kế tiếp. Không chỉ gửi kế hoạch rồi dừng; tiếp tục thực hiện công việc đã được giao. Giữ trao đổi rõ ràng khi có bước chạy lâu.

## B. Bối cảnh nghiệp vụ

Auth đã chạy thật. Người dùng cần nhập dữ liệu bán hàng của mình, kiểm tra giao dịch và xem báo cáo cập nhật từ dữ liệu đó. Hoàn thành một lát cắt nghiệp vụ sử dụng được: **đăng nhập → vào Dữ liệu bán hàng → chọn CSV → xem trước/kiểm tra lỗi → xác nhận nhập → theo dõi xử lý → xem đơn/chi tiết → xem Dashboard đã cập nhật**.

V1 là nhập batch, tra cứu và xem chi tiết; không phải POS hoặc bộ CRUD chỉnh sửa/xóa đơn. Chưa có bằng chứng dữ liệu doanh nghiệp thật được cung cấp trong workspace. Phần mềm phải xử lý thật; dữ liệu kiểm thử phải được phân loại đúng và cô lập.

## C. Hiện trạng, tài liệu và nguồn cần đọc

Đọc theo thứ tự, ưu tiên source và evidence mới nhất khi tài liệu lịch sử mâu thuẫn:

1. `AGENTS.md`, `apps/web/AGENTS.md`; `docs/orchestration/{PROJECT_CONTEXT,CURRENT_STATE,TASK_BOARD,HANDOFF_PROTOCOL}.md`.
2. `docs/orchestration/evidence/AUTH_QA_10_LIVE_ACCEPTANCE.{md,json}`, `docs/AUTHENTICATION.md`. Auth gate đã đạt **134 pytest gồm 4 PG integration, 22 Web unit, lint/typecheck/build, 96 browser checks** ở mốc trước; đây không phải kết quả của SALES-11.
3. `docs/{ARCHITECTURE,REPOSITORY_STRUCTURE,DATA_ARCHITECTURE,DATA_PIPELINE,DATA_DICTIONARY,UNCONFIRMED_REQUIREMENTS}.md`; root `DESIGN.md`, `docs/{DESIGN_SYSTEM,BRAND_GUIDELINES}.md`.
4. Backend: `app/{main.py,core/,db/,modules/auth/,modules/analytics/,data_pipeline/}`; Alembic migrations; `tests/{conftest.py,auth/,test_data_pipeline.py,test_phase03_mvp.py}`.
5. Web: `/sales`, AppSectionLayout/AppShell/nav, `lib/api/client.ts`, `lib/auth/{bff,server}.ts`, `src/app/api/v1/[...path]/route.ts`, types, tests/unit/auth-bff và auth E2E. Đọc guide Next.js đi kèm node_modules trước khi sửa theo yêu cầu apps/web/AGENTS.md.

Skills tại `.agents/skills/<name>/SKILL.md`: `ponytail`, `retail-domain-analysis`, `retail-api-development`, `retail-data-engineering`, `retail-analytics-engineering`, `retail-frontend-design`, `retail-quality-assurance`; React/Playwright skill khi dùng. Chỉ nạp phần liên quan. Yêu cầu người dùng về UI trung tính trong brief này ưu tiên hơn hướng dẫn skill cũ yêu cầu nhãn demo.

Các điểm source đã kiểm tra khi chuẩn bị brief, phải rà lại ở M0:

- `/sales` còn placeholder; Auth/BFF/SSR guards đã có thật. `require_business_user` chặn người chưa đổi mật khẩu lần đầu. User public có `is_admin`; chưa có full RBAC.
- BFF hiện có allowlist route cố định, mutation **chỉ nhận JSON** và kiểm tra Origin. Không tự chuyển sang multipart rồi tắt kiểm tra Content-Type/Origin.
- Pipeline ở `app/data_pipeline/pipeline.py`; Silver có aliases và các quy tắc tiền tệ/trùng dòng/hủy đơn. Gold publisher ở `aggregation/gold.py` thay từng file trong thư mục chung; reader `modules/analytics/repository.py` còn đọc tên file cố định. Chưa thể xem cơ chế này là atomic cho toàn bộ snapshot.
- Graph hiện có chỉ mục cũ 325 nodes; không suy trạng thái Auth/Sales từ graph cũ. Tìm source trực tiếp khi thiếu thông tin.

## D. Mục tiêu và kết quả bắt buộc

Tạo phân hệ Sales sử dụng PostgreSQL làm nguồn vận hành; Lakehouse tiếp tục là nguồn phân tích. Một lần xác nhận nhập thành công phải dẫn đến số liệu Dashboard đối chiếu được với dữ liệu đã commit. Không tính riêng file cuối rồi làm mất dữ liệu các lần nhập trước.

Danh sách đơn phải tìm kiếm, lọc, phân trang thật; chi tiết đơn lấy API thật. Có nhập CSV hai bước, lịch sử batch, lỗi theo dòng, chống trùng/xung đột, xử lý nền có trạng thái lưu bền, publication an toàn và thử lại được sau lỗi/restart.

## E. Trong phạm vi

- Module sales, migration PostgreSQL cộng thêm bảng, request/response Pydantic, API versioned và guard.
- Nhập CSV có preview và xác nhận riêng; lịch sử import; xem đơn/chi tiết; tải CSV mẫu chỉ có header và hướng dẫn định dạng.
- Worker nhẹ trong vòng đời FastAPI hiện có, job lưu PostgreSQL; snapshot PostgreSQL → pipeline Medallion → Gold; cập nhật reader liên quan để đọc đúng một phiên publish.
- Giao diện `/sales` hoàn chỉnh và đẹp theo Retail Signal; tích hợp BFF/client/types/nav và cập nhật trạng thái Dashboard liên quan.
- Tests Backend/PostgreSQL, Web/BFF, browser thật, tài liệu và evidence.

## F. Ngoài phạm vi

POS, tạo/sửa/xóa thủ công đơn đã nhập, thanh toán, kho, giá vốn/lợi nhuận, VAT/chiết khấu phức tạp, CRUD sản phẩm/người dùng/roles, Mobile, multi-tenant, ERP connectors, XLSX, huấn luyện model và gọi Gemini thật. Không thêm framework Backend hoặc Spark/Kafka/Airflow/Redis/Celery.

Không seed dữ liệu kiểm thử vào DB app hoặc tự publish fixture lên Gold hiện hành. Không đổi/reset tài khoản admin, mật khẩu PostgreSQL, pg_hba.conf, port/service/global config. Không commit/push/merge/deploy.

## G. Triển khai theo M0–M6

### M0 — Khảo sát và baseline

Kiểm tra git status/diff, nested rules và source đang thay đổi; đọc handover mới nhất, lập snapshot file sẽ chạm, hash dữ liệu/model/manifest hiện có. `.env.auth.local` đã được thiết lập, dùng an toàn trong process; không in DSN/secret hoặc yêu cầu nhập lại thông tin đã có. Không chạy lại helper ghi đè env.

Kiểm tra read-only revision hiện tại và khả năng dùng DB test trước mutation. Không đăng nhập bằng mật khẩu khởi tạo để suy ra admin vẫn chưa đổi mật khẩu; người dùng có thể đã đổi sau bàn giao. Dùng account test riêng cho E2E.

### M1 — Chốt schema, hợp đồng và quy tắc import

Ghi `docs/SALES_IMPORT.md` trước code phần phụ thuộc, gồm ERD/cây thư mục, bảng trạng thái, contract API, giới hạn, khóa chống trùng, chính sách conflict, provenance, luồng publication/retry. Giữ contract API đang dùng; thay đổi mới là cộng thêm. Ghi giả định nghiệp vụ chưa xác nhận vào `docs/UNCONFIRMED_REQUIREMENTS.md`, không tự coi là chuẩn kế toán/doanh nghiệp.

- Tối thiểu có import batch, order và order items; dùng tên theo convention hiện có. Lưu người tạo, thời gian, checksum, tên nguồn an toàn, số dòng/đơn, trạng thái nhập và publish, lỗi an toàn, liên kết artifacts/phiên dữ liệu.
- Order giữ external order_id, date, channel, currency; item giữ product_id, tên/danh mục tại thời điểm giao dịch, quantity, unit_price, line_revenue. Không cần tạo module products rỗng hoặc ghi đè lịch sử tên/giá của item cũ theo lần import mới.
- Định danh đơn theo namespace nguồn ổn định + external_order_id, không lấy tên file/channel tùy ý làm khóa tránh trùng. V1 có thể một namespace nguồn được cấu hình; ghi rõ giả định.
- V1 theo mẫu canonical: bắt buộc `order_id,order_date,product_id,product_name,quantity,unit_price`; thêm `category,channel,currency` khi phù hợp. Date ISO; quantity nguyên dương; unit_price Decimal, không float. V1 chỉ nhập VND với độ chính xác nguyên đồng; giá 0 được cảnh báo. Tiền tệ/precision ngoài hỗ trợ phải từ chối rõ, không quy đổi/làm tròn âm thầm. Currency thiếu chỉ được dùng mặc định VND nếu source profile xác định rõ.
- Tái dùng quy tắc chuẩn hóa/Silver khi phù hợp, không thay đổi hành vi nguồn nghiên cứu/ngoại tệ hiện có chỉ để phục vụ Sales V1. Order có metadata date/channel/currency không nhất quán bị từ chối. Theo quy ước hiện tại, lặp SKU trong một order là lỗi; chưa tự suy diễn mô hình dòng lặp/hoàn trả.
- **All-or-nothing cho dữ liệu nghiệp vụ:** file có dòng không hợp lệ/xung đột thì không commit đơn nào. Bronze/preview/error report vẫn được giữ để kiểm toán. Không dùng ngưỡng rejection 50% hiện tại để âm thầm nhập một phần đơn.
- Cùng file/preview/commit request được gửi lại, retry hoặc gọi đồng thời không nhân đôi dữ liệu. File khác chứa nguyên một đơn đã có và hoàn toàn giống thì bỏ qua đơn đó và báo số lượng; cùng ID nhưng khác bất kỳ nội dung hoặc chỉ đưa lại một phần dòng của đơn cũ phải conflict, không upsert/ghi đè. Kiểm tra ở cấp toàn đơn và có DB constraints/transaction, không chỉ so checksum file.
- Metadata nguồn phải có căn cứ/source profile/ghi nhận người xác nhận. Upload không tự biến thành REAL_DATA; không trộn provenance khác nhau trong một Gold snapshot có classification duy nhất. UI dùng tên nguồn nghiệp vụ trung tính. Chưa có dữ liệu thực thì hoàn tất code/test với nguồn test cô lập và báo giới hạn xác nhận nguồn; không bịa nguồn doanh nghiệp hoặc tự gán REAL_DATA.

### M2 — PostgreSQL và API nhập/tra cứu

Migration cộng thêm, FK/unique/index phù hợp, rollback transaction đúng khi lỗi. Đăng ký models vào Alembic như convention hiện có. Thử migration downgrade chỉ trong schema test sở hữu; DB app chỉ upgrade khi migration đã kiểm chứng và không phá dữ liệu hiện có.

- Phương án V1 đơn giản tương thích BFF: trình duyệt chọn file, đọc UTF-8/UTF-8 BOM rồi gửi **JSON chứa csv_text và metadata**; Backend dùng cùng parser cho preview và commit/worker. Không parse nghiệp vụ trong UI hoặc nhét CSV vào URL/base64 không cần thiết.
- Giới hạn CSV **2 MiB UTF-8, 10.000 dòng dữ liệu**; giới hạn envelope JSON và việc đọc body tại BFF/Backend trước khi buffer vô hạn; timeout phù hợp. Từ chối encoding/delimiter/header không hỗ trợ, duplicate header và oversized request rõ ràng. Không tin Content-Length duy nhất.
- Preview chỉ tạo bản nhập chờ xác nhận + raw artifact bất biến, chưa tạo order hoặc thay active Gold. Server giữ checksum/nội dung đã preview; commit chỉ nhận ID, không nhận bộ rows đã được UI tự sửa.
- Preview có số dòng/đơn, phần xem trước giới hạn, valid/error/warning counts, lỗi gồm row_number, field/error_code, message tiếng Việt; có endpoint phân trang lỗi đầy đủ. Không trả toàn raw payload nhạy cảm/path nội bộ.
- Commit kiểm tra lại conflict dựa trên DB hiện tại, ràng buộc preview đúng nguồn/actor/quyền và trạng thái; preview cũ không vượt qua race bằng kết quả validate cũ.
- Server-side filtering, pagination, search parameterized SQL, sort whitelist/stable tie-breaker. Không tải toàn DB để lọc trên browser; số tổng trả từ Backend.

### M3 — Worker và publish phân tích an toàn

Không chạy aggregation/DuckDB/Parquet nặng trong HTTP request. Commit enqueue job bền trong PostgreSQL, trả 202 và ID/status URL. Một worker nhẹ được FastAPI lifespan quản lý, không mở thêm Backend/port. Không dùng BackgroundTasks/in-memory dict làm nơi duy nhất giữ job.

- Job có claim/khóa chống hai worker, checkpoint nhập/publish tách biệt, timestamp và lỗi; dừng graceful, phục hồi job dang dở sau restart theo lease/ownership được kiểm chứng. Import data + checkpoint hoàn tất commit cùng transaction. Không để transaction dài bao trùm toàn pipeline hoặc polling.
- Sau DB commit, export **snapshot nhất quán của toàn bộ đơn đã nhập trong nguồn/namespace/currency/provenance được chọn**, không chỉ file mới nhất; tái sử dụng Bronze/Silver/Gold và giữ lineage đến import/snapshot. Không tự gộp CSV mặc định/benchmark vào dữ liệu vận hành.
- Serialise publisher giữa process; retry publish không chạy lại insert. Có kiểm thử restart sau DB commit và crash quanh lúc đổi pointer. Không gọi thành công khi mới enqueue hoặc chỉ mới commit DB.
- Ghi Gold vào **thư mục version bất biến**, kiểm tra cross-total/checksum/schema trước publish; atomically đổi **một manifest/pointer** cuối cùng. Reader đọc manifest một lần/request và resolve toàn bộ artifacts từ cùng version, kiểm tra path trong root hợp lệ. Không dùng chuỗi os.replace từng file chung làm atomic snapshot.
- Rà TẤT CẢ consumer trực tiếp đọc Gold/manifest: Dashboard/analytics/data-quality/decisions/AI context và nơi cần thiết khác; không sửa mỗi publisher rồi để consumer đọc fixed paths cũ. Hỗ trợ manifest legacy hiện có để bản app nâng cấp không làm mất khả năng đọc dữ liệu cũ; không rewrite/xóa bản cũ để ép tương thích.
- Nếu validation/publish lỗi: dữ liệu PostgreSQL đã commit phải còn; active Gold cũ giữ nguyên, status thể hiện đã nhập nhưng chưa cập nhật báo cáo, có retry thật. Không fallback CSV âm thầm làm như đã cập nhật.
- Publication cần snapshot ID/version/watermark để job cũ không ghi đè snapshot mới. Mất kết nối/retry không làm hai publisher vượt quyền ownership.
- Khi nguồn/phiên dữ liệu thay đổi, không phục vụ forecast/model cache của nguồn cũ như dự báo cho dữ liệu mới. Kiểm tra fingerprint/readiness ở boundary cần thiết, trả trạng thái chưa có dự báo phù hợp. Không retrain, xóa hoặc sửa model artifact gốc trong task này.
- Progress chỉ từ trạng thái thật; nếu không có tổng bước đo được, hiển thị tên bước thay vì % hoặc thanh chạy giả. Polling có backoff và dừng khi terminal/unmount.

### M4 — Giao diện và BFF hoàn chỉnh

Thay placeholder `/sales` bằng màn hình đồng bộ Retail Signal: tiêu đề/phụ đề tiếng Việt, action “Nhập dữ liệu”, tìm kiếm/lọc ngày/kênh, bảng đơn phân trang, chi tiết đơn bằng drawer/dialog hoặc route, tab/lịch sử import cùng lỗi và trạng thái publish.

- Wizard rõ bước chọn nguồn/file → xem trước/đối chiếu/lỗi → xác nhận nhập → theo dõi kết quả; nút disabled có lý do thật khi không thể nhập. Khi có lỗi, người dùng sửa file và nhập lại được; file hợp lệ mới được xác nhận. Không tự commit ngay khi chọn file.
- Lịch sử nhập hiển thị số đơn thêm/bỏ qua/lỗi và tách “đã lưu giao dịch” với “đã cập nhật báo cáo”; retry hoạt động. Sau PUBLISHED, có hành động thật đến Dashboard và đọc số liệu mới, không chỉ toast thành công.
- Loading/Empty/Error, mất Backend/DB, lỗi hết phiên/quyền, retry; empty không gán KPI số giả. Dùng design tokens/logo/slogan hiện có, typography/bố cục màu sắc nhất quán, icon Lucide16/20, focus-visible, keyboard, labels, lỗi gắn input, responsive desktop/tablet/mobile.
- Không hiển thị demo/giả lập/dữ liệu mẫu/synthetic/mock, mã phase hoặc chú thích triển khai trên UI; provenance structured nội bộ và sự thật dữ liệu vẫn giữ. Không dựng button/dropdown/export không có hành vi.
- Same-origin BFF: mở đúng route/method/schema-ID cần dùng, giữ Origin/JSON check, cookie HttpOnly và Bearer injection. Không proxy tự do toàn `/sales/*`, không cho URL upstream/path tùy ý; dynamic IDs có validation, unknown route/method vẫn bị chặn. Thêm BFF tests cho allowlist/dynamic paths, path traversal, bad methods, kích thước, Origin, auth.
- Giữ hành vi sửa ở AUTH-QA-10: auth form khóa trước hydration, POST, document navigation tại ranh giới đổi session. Không đổi admin hoặc thêm localStorage token/auth bypass để chạy thử Sales.

### M5 — Kiểm thử sau sửa cuối

Chạy `scripts/check.ps1 -EnvFile .env.auth.local` với full PG gate; không nghiệm thu bằng UnitOnly/skip. Thêm tests có ý nghĩa cho các quy tắc ở trên, không chỉ mirror implementation.

- PostgreSQL thật: migration, preview không tạo orders, commit all-or-nothing, idempotency, file khác cùng order, partial/conflicting order, constraint/race, search/filter/page/detail, admin write guard, first-change guard, error envelope.
- Worker/publication: enqueue/claim/restart, crash sau DB commit và trước/sau pointer swap, retry không tăng đơn/doanh thu, hai job cạnh tranh, snapshot toàn bộ A+B, Gold lỗi vẫn đọc trọn version cũ, consumer đọc thống nhất và legacy compatibility, forecast cũ không hiển thị cho nguồn mới.
- Test DB/schema riêng: tái dùng guard registry/schema ownership đã có ở `tests/auth/pg_test_guard.py` hoặc refactor nhỏ có giữ test. Mọi migrations/data mới trong test phải ở schema thuộc run, không public/app DB; không TRUNCATE bảng có sẵn. Sentinel chứng minh admin/dữ liệu khác còn nguyên.
- Browser thật Next BFF + FastAPI + PostgreSQL +worker, không mock API làm bằng chứng: account test riêng, import CSV hợp lệ, preview/lỗi/conflict, xác nhận, chờ PUBLISHED rồi đối chiếu Orders/Dashboard; nhập lại không đổi tổng; batch thứ hai cộng dồn đúng; logout/login lại; mobile375,tablet768,desktop1440; network/console/pageErrors và ảnh.
- CSV test tự tạo chỉ là fixture kiểm thử, metadata DEMO_SYNTHETIC_DATA, ghi trong tmp/testroots + schema test. E2E dùng server/process được cô lập cùng testroot để thật sự kiểm chứng pipeline mà không đổi Gold/user app. Cổng tạm nội bộ cho test được phép và phải dọn; bàn giao người dùng vẫn chỉ3000, không3001/8001.
- Chưa có dữ liệu thật không phải lý do bỏ browser/DB tests; ghi rõ giới hạn nguồn dữ liệu. Không đổi mật khẩu admin để nghiệm thu hoặc dùng tài khoản admin để chạy password-change test.
- Dừng đúng Web process dự án trước build vào .next đang được Web production dùng; sau đó chạy đúng bản mới trên3000. Không kill port/process chưa xác minh. Không gọi PASS nếu chưa quan sát output sau lần sửa liên quan cuối.

### M6 — Bàn giao và tài liệu

Cập nhật `docs/{SALES_IMPORT,API_CONTRACTS,DATA_DICTIONARY,REPOSITORY_STRUCTURE,ARCHITECTURE,DECISIONS,PROJECT_STATUS,UNCONFIRMED_REQUIREMENTS}.md` theo nội dung thật; nếu API_CONTRACTS thực tế ở `docs/orchestration/API_CONTRACTS.md`, sửa đúng tài liệu hiện có, không tạo bản trùng. Cập nhật context/current state/task board/progress summary tương ứng. Không biến trạng thái brief thành USER_APPROVED/INTEGRATED/CLOSED.

Ghi `docs/orchestration/handovers/SALES-11.md`, `evidence/SALES_11_RESULTS.json`, ảnh/log đã lọc secret ở `evidence/sales_11/`. Snapshot/hash source và protected data trước/sau; ghi rõ file nào thay đổi có chủ đích. Không dùng test artifacts để thay dữ liệu active. Sau kiểm thử, dọn tài nguyên/process test sở hữu; để app canonical3000/API8000 chạy với cấu hình người dùng.

## H. API contract V1 cần triển khai

Tất cả `/api/v1`, Pydantic + OpenAPI, Web types tương ứng, error envelope theo code hiện có. Đây là các route mới được brief cho phép, không thay contract endpoint cũ:

| Method | Route | Chức năng |
|---|---|---|
| GET | `/sales/orders` | Danh sách đơn; q/date_from/date_to/channel/page/page_size/sort, bounds và thứ tự ổn định |
| GET | `/sales/orders/{id}` | Header/totals/items từ DB; internal ID có định dạng chặt chẽ;404 nếu không có |
| GET | `/sales/imports` | Lịch sử, phân trang và trạng thái thật |
| POST | `/sales/imports/preview` | JSON filename/csv_text/metadata nguồn; tạo preview ID, checksum, counts và preview giới hạn |
| GET | `/sales/imports/{id}` | Trạng thái import/publish, counts, lỗi an toàn, snapshot/version khi đã publish |
| GET | `/sales/imports/{id}/errors` | Danh sách lỗi phân trang, không rò raw payload/đường dẫn |
| POST | `/sales/imports/{id}/commit` | JSON {}; enqueue idempotent,202 khi nhận job; không nhận rows từ client |
| POST | `/sales/imports/{id}/retry` | JSON {}; chỉ retry trạng thái lỗi phục hồi được ở checkpoint đúng, không lặp commit dữ liệu |

CSV mẫu header-only có thể tải từ asset Web, không cần endpoint/dependency riêng. Giá trị tiền serialize Decimal dưới dạng chuỗi chuẩn chính xác theo schema mới, có currency; không thay kiểu tiền trong API cũ. Chốt response/data dictionary rõ ở M1; không truyền path local hoặc file ID có thể dùng path traversal.

Mọi route dùng `require_business_user` hoặc tương đương. GET đọc cho active user đã hoàn thành first-change; preview/commit/retry yêu cầu `is_admin=true` tại Backend. Đây là guard tối thiểu, không tuyên bố full RBAC/tenant isolation. Không tin UI ẩn nút. Trả401/403/404/409/413/415/422/503 đúng trường hợp, message tiếng Việt và không lộ exception/DSN.

## I. Cấu trúc và ownership

Đặt file đúng cấu trúc hiện có, thể hiện cây thực tế trong handover:

```text
apps/web/src/app/sales/                 route hiện có và chi tiết nếu cần
apps/web/src/components/sales/          bảng, bộ lọc, preview/import, detail, history
apps/web/src/types/sales.ts             hợp đồng mới
apps/web/src/lib/api/                   HTTP client, không tính doanh thu nghiệp vụ
apps/web/tests/{unit,e2e}/              kiểm thử Web
services/api/app/modules/sales/         models/schemas/router/service/repository/worker theo nhu cầu thật
services/api/migrations/versions/       migration cộng thêm
services/api/tests/sales/               unit/API/PG/worker/publication tests
services/api/app/data_pipeline/         tái sử dụng ETL và publication
data/                                  artifacts runtime ignored; không đặt trong source/UI
docs/, scripts/, .github/               tài liệu, vận hành, CI nếu thực sự cần
```

Được sửa các caller/config BFF/auth guard helper/analytics reader và tests thực sự cần cho luồng này, có đọc và kiểm tra regression. Rà các consumer Gold thay vì giới hạn một file rồi để nơi khác đọc stale. Sửa boundary forecast readiness tối thiểu nếu cần phát hiện source mismatch, không đổi thuật toán/huấn luyện/model artifacts. Không refactor khu vực ngoài task hoặc tạo abstraction/module rỗng. Không tạo root `frontend/`, `backend/` trùng với apps/web/services/api.

## J. Chất lượng

FastAPI modular monolith duy nhất; TypeScript strict, Server Components hợp lý, client boundary nhỏ; SQL parameterized, Decimal cho tiền, constraints và transaction tại DB. Dùng thư viện hiện có; JSON upload V1 không cần thêm python-multipart. Chỉ thêm dependency khi đã chứng minh thiếu khả năng cần thiết và ghi lý do. Hành vi nặng nằm ở worker, không UI/HTTP; không sleep giả tiến độ hoặc hardcode kết quả thành công.

## K. Bằng chứng kiểm thử bắt buộc

Ghi lệnh chính xác +cwd+exit+số pass/fail/skip sau sửa, phân biệt các suite cũ và mới. Bằng chứng browser nêu test DB/schema, roots cô lập, source classification, endpoints/runtime thật, các viewport và screenshot. Không đưa mật khẩu, token, hash mật khẩu, CSV nhạy cảm, full DSN vào evidence/chat. Snapshot không đọc hoặc băm nội dung secret env để đưa vào báo cáo.

## L. Definition of Done

1. Import/list/detail/history có chức năng thật và UI đồng bộ; preview không ghi orders, invalid/conflict không commit một phần.
2. Một và nhiều batch đúng số đơn/tiền; re-upload/double click/concurrent/retry/restart không nhân đôi hoặc overwrite đơn cũ.
3. Background job bền, trạng thái import/publish chính xác; Dashboard chỉ đổi sau validated snapshot publish; thất bại giữ nguyên version cũ và retry được.
4. Auth/BFF/first-change/admin guard giữ đúng; không lỗi form pending/hydration trở lại.
5. Full gate và browser thật đã chạy đạt, migration thử an toàn; không mất admin/dữ liệu/model có sẵn.
6. Tài liệu, progress, handover và evidence hoàn chỉnh; runtime canonical3000 chạy được. Nếu thiếu xác nhận nguồn thật, ghi cụ thể giới hạn đó, không giả đã nhập dữ liệu doanh nghiệp.

## M. Định dạng báo cáo cuối

Task/status; behavior trước/sau; cây thư mục; file tạo/sửa và lý do; schema/migration/API mới; xử lý trùng/conflict/jobs/publish; lệnh+cwd+exit+test counts; browser screenshots/viewport; dữ liệu thật hay fixture và cách cô lập; bảo toàn admin/data; URL3000/cách dùng; giới hạn/blocker; bước tiếp theo. Chỉ READY_FOR_REVIEW khi DoD đạt; mục chưa kiểm chứng phải ghi đúng NOT_RUN/PENDING, không che bằng chữ Done.

## N. Các điều cấm

Không làm lại Auth/brand từ đầu; không đổi admin/password đã tồn tại; không dùng token giả hoặc client-only gate. Không nới Origin/allowlist/content-type cho toàn BFF. Không truncate/drop app/public, downgrade app DB, reset/reclassify dữ liệu, xóa model hoặc overwrite Gold bằng fixture. Không báo fail thành pass, bỏ test/skip/hạ assertion; không chạy import/publish trên production để thay kiểm thử. Không tự push/commit/deploy, đổi cổng người dùng hoặc hệ thống/global config.

**Bắt đầu M0 ngay, triển khai lần lượt đến M6 và cập nhật tiến độ sau từng mốc. Chỉ dừng phần thực sự cần thông tin/quyền bên ngoài; tiếp tục mọi phần độc lập đã được giao.**
