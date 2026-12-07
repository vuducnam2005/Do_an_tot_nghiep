# RELEASE-26 — Kiểm tra cài lại và đóng gói bản nộp đồ án

Bạn là coding agent làm việc tại `D:\luufilecode\DoAnTotNghiep`. Sau QA-25, hãy chốt một bản nguồn có thể bàn giao, kiểm tra cài lại trong thư mục/DB riêng và sửa hướng dẫn theo những lệnh đã chạy thật. Thực hiện M0–M6, báo tiến độ sau từng mốc. Không chỉ viết lại README hoặc nén toàn bộ thư mục rồi báo hoàn thành.

## A. Đầu vào và điều kiện

Đọc `AGENTS.md`, instructions trong thư mục sửa, handover/evidence QA-25, DATA-23 và REPORTS-24; `docs/acceptance/{REPRODUCE,USER_GUIDE,DEFENSE_WALKTHROUGH,RESEARCH_LIMITATIONS}.md`, README, scripts/config/dependencies thực tế. Áp dụng skills QA, API/data/ML và nguyên tắc sửa tối thiểu phù hợp.

QA-25 đang được bàn giao `READY_FOR_REVIEW`, báo 203 pytest/44 Web unit/99 browser checks và nguồn active `student_retail_v2_1`. Đây là tham chiếu lịch sử, không phải kết quả RELEASE-26. Kiểm lại source/baseline hiện hành và không làm chồng với task chưa kết thúc.

Người dùng là sinh viên, dùng nguồn tổng hợp có cấu trúc. Không yêu cầu dữ liệu doanh nghiệp thật, hosting, tên miền, tài khoản cloud hay GitHub để hoàn thành bản nộp local này.

## B. Kết quả cần bàn giao

1. Một ZIP **mã nguồn sạch** với Backend/Frontend/scripts/docs/assets/config mẫu và lockfiles/requirements cần thiết.
2. Một ZIP **dữ liệu tổng hợp v2.1** tách riêng nếu bộ dữ liệu và phép kiểm an toàn đạt; có manifest/provenance/checksums, không chứa database dump hay tài khoản.
3. Hướng dẫn cài/chạy đã được kiểm chứng trên bản sao riêng: dependencies → cấu hình local → migration/admin mới → dữ liệu → Gold → forecast → Web/API.
4. Báo cáo tái lập, file manifest/SHA256SUMS của bản nộp, release notes và checklist dùng trước buổi trình bày.

Không tạo installer `.exe`, đóng gói node_modules/.venv, phát triển thêm phân hệ, Mobile, Docker stack mới hoặc deploy. Gói nguồn cần môi trường Python/Node/PostgreSQL và quá trình cài dependencies; không hứa chạy offline trên máy trắng nếu chưa đóng gói/kiểm được điều đó.

## C. Quy tắc bảo toàn và secret

- Giữ phiên canonical ở 3000/8000 và namespace/data/model đang dùng. Không import lại, retrain hoặc reset admin trên DB app để thử hướng dẫn. Không sửa mật khẩu hiện tại dù QA-25 đã có thao tác đặt lại theo yêu cầu riêng.
- Dùng thư mục mới, DB/schema test riêng có guard và cổng tạm cho bản thử; các cổng đó không phải URL bàn giao. Không kill ứng dụng khác hoặc thay cấu hình global/PATH/coding agent/gateway.
- Người dùng đã cho phép sử dụng cấu hình mật khẩu/khóa local phục vụ thiết lập. Dùng trong process/config thử nghiệm được bảo vệ, không in, truyền qua command arguments công khai, ghi vào repo/gói nộp/log/evidence hoặc gửi sang Frontend.
- Gói nguồn không có `.env*` thật, key/certificate/private token, session/cookie, DB dump chứa auth_users/auth_sessions, credentials browser state, logs, .git, node_modules, .venv, .next, caches, tmp hoặc artifact runtime riêng tư. `.env.example` chỉ được chứa placeholder đã kiểm.
- Giữ `DEMO_SYNTHETIC_DATA` trong hồ sơ dữ liệu/nghiên cứu; không làm giả nguồn doanh nghiệp. Không thêm nhãn/ghi chú kỹ thuật lên UI để phục vụ bước đóng gói.
- Không git add/commit/push/deploy hoặc gửi tệp cho bên khác. HEAD có thể vẫn UNBORN: không mặc định `git archive HEAD` hoặc `git ls-files` sẽ bao trọn mã nguồn thực tế. Không thay git global config.

## M0 — Chốt phiên bản và danh sách tệp

- Kiểm git status/diff, tool versions, baseline/hash/counters DB/Gold/model/admin, namespace và các cổng. Đọc source các script sẽ chạy trước khi dùng.
- Tạo `docs/orchestration/progress/RELEASE-26.md`, ghi những gì đã/đang/chưa kiểm.
- Chốt allowlist gói nguồn từ cây thực tế: source `services/api`, `apps/web`, scripts, infra đang được dùng, config mẫu/requirements/lockfiles, thiết kế/logo/assets và docs cần để cài/chạy/trình bày. Giữ instructions repo cần thiết; tránh nén lịch sử evidence/log/fixture state không cần cho người nhận.
- Không bỏ source/tests do chúng đang untracked và cũng không lấy toàn bộ thư mục chỉ vì Git chưa quản lý. Nếu thêm script đóng gói, giữ nhỏ và có kiểm thử cho allowlist/exclusions/path safety/manifest.

## M1 — Sửa các lệnh tái lập bằng đối chiếu CLI thật

Đã quan sát một số chỗ trong `docs/acceptance/REPRODUCE.md` cần kiểm chứng/sửa:

1. Sau `Push-Location services/api`, lệnh migration đang dùng `..\.venv\Scripts\python.exe`, trong khi venv thuộc `services/api/.venv`. Đường dẫn phải đúng cwd đã ghi.
2. Tài liệu gọi generator `--out-dir`, nhưng `scripts/datasets/generate_student_retail.py --help` hiện chỉ có `--output` và `--seed`.
3. Train `--active-snapshot` trong ML CLI yêu cầu `--models-dir` tường minh, nhưng ví dụ REPRODUCE đang thiếu tham số này. Không train vào model đang active chỉ để kiểm câu lệnh.
4. `create-admin` hiện có tính idempotent và **không** ghi đè mật khẩu tài khoản đã tồn tại; không mô tả nó như lệnh reset password. Bản cài mới phải hướng dẫn tạo admin và đổi mật khẩu đúng luồng, không sửa trực tiếp hash như bước setup thông thường.
5. Các lệnh Alembic/CLI cần nạp env một cách tường minh. Chỉ nói “hãy nạp DATABASE_URL” rồi bỏ thiếu lệnh thực thi không đủ để người nhận tái lập; không nạp env bằng eval hay in giá trị secret.

Chạy `--help` và các lệnh an toàn, sửa nguyên nhân ở docs/helper tối thiểu. Kiểm thêm những lệnh khác trong README/REPRODUCE/import/forecast, đường dẫn tuyệt đối máy tác giả và liên kết `file:///D:...`; chuyển các link chia sẻ về relative paths phù hợp. Không sửa hành vi CLI đang đúng chỉ để hợp thức hóa một ví dụ sai.

## M2 — Tạo bản sao nguồn sạch và cài dependencies

- Tạo staging dưới `tmp/release26/...` hoặc thư mục mới trong workspace, kiểm resolved paths trước mọi thao tác di chuyển/xóa; không chép secret/env/node_modules/.venv/artifacts riêng tư từ máy đang chạy sang bản nộp.
- Cài môi trường ảo/dependencies cho bản sao, ưu tiên requirements/lockfiles và cache bình thường. Frontend dùng `npm ci` khi lockfile hợp lệ; không thay dependency versions/global config để né lỗi. Không dùng chung node_modules/.venv rồi gọi đó là cài mới độc lập.
- Ghi versions thực tế, lệnh, cwd, exit code. Nếu mạng/cache gây lỗi cài đặt thì ghi đúng trạng thái, xử lý bằng cách được phép; không báo đã kiểm máy trắng từ một bản clone chỉ chạy nhờ môi trường cũ.
- Kiểm đường dẫn có dấu/khoảng trắng khi source/script tuyên bố hỗ trợ; không tạo abstraction mới cho nhiều hệ điều hành chưa được kiểm. Xác định Windows/phiên bản đã kiểm rõ ràng.

## M3 — Tái lập dữ liệu/DB/forecast trong môi trường riêng

- Kết nối PostgreSQL bằng cấu hình local đã được ủy quyền, nhưng chỉ tạo/use DB test riêng được guard hoặc schema owned riêng. Không downgrade/truncate/ghi dữ liệu vào `retail_decision_ai` canonical; không đổi credential/user PostgreSQL toàn cục.
- Cấu hình runtime bản sao sao cho tất cả DB/data/lake/metadata/quality/model paths đều thuộc môi trường thử; kiểm resolved paths và fail-closed nếu trỏ ra nguồn active của bản gốc.
- Chạy migration mới, bootstrap một admin kiểm thử có mật khẩu ngẫu nhiên chỉ trong process hoặc nhập ẩn theo CLI, không lưu mật khẩu vào docs/ZIP/evidence. Xác minh login/đổi mật khẩu/logout đúng luồng trên DB thử, không reset admin live.
- Tạo/giải nén bộ dữ liệu v2.1 có checksum và provenance. Dùng generator/importer hiện có, đối chiếu expected → DB → Gold theo namespace trong bản sao; giữ thứ tự Products → inventory snapshot → từng phần Sales, không nạp QA/scenarios/research vào bản chính.
- Train/forecast chỉ trong kho model bản thử, từ snapshot pin của môi trường đó, đúng seed/protocol/split. Không lấy artifact pointer của canonical để che bước setup thiếu. Đối chiếu kết quả/metric theo toolchain và giải thích sai khác tái lập có căn cứ; không sửa seed/dữ liệu để ép bằng con số cũ.
- Khởi chạy Web/API bản thử trên cổng tạm đã kiểm trống. Kiểm các luồng chính, CSV/PDF, source alignment, và cấu hình AI thiếu/được cấu hình. Tùy chọn một lượt Gemini live tối đa nếu cần xác minh, bằng key trong process; không đóng gói key hay endpoint tài khoản riêng. Ghi riêng phần AI chưa kiểm được nếu nhà cung cấp lỗi.

## M4 — Đóng gói và kiểm lại ZIP

- Tạo đầu ra, chẳng hạn `dist/retail-decision-ai-submission/`, gồm `retail-decision-ai-source.zip`, `retail-student-data-v2_1.zip`, `RELEASE_NOTES.md`, `RELEASE_MANIFEST.json`, `SHA256SUMS.txt` và hướng dẫn bắt đầu. Nếu không tách/gửi data được an toàn thì cung cấp generator + hướng dẫn và ghi đúng lý do, không tạo ZIP rỗng rồi báo đủ.
- Manifest ghi versions, thành phần, hashes/kích thước/đường dẫn tương đối và trạng thái kiểm, không ghi username/password/DSN/token/cookie/API key. Tránh hash tự tham chiếu; không giả cam kết ZIP cùng byte giữa các toolchain có metadata khác.
- Scan **nội dung tệp sẽ đóng gói**, không chỉ nhìn `.gitignore` hoặc đuôi tệp: kiểm known local secrets trong bộ nhớ, private key/credential material và file bị cấm; phân biệt placeholder/sentinel trong tests với secret thật. Không in giá trị tìm thấy; nếu có, loại/sửa an toàn và ghi đường dẫn/lý do không nhạy cảm. Giữ bản gốc chứa cấu hình cần dùng nguyên vẹn, không xóa secret khỏi máy người dùng để làm scan xanh.
- Giải nén ZIP vừa tạo vào một thư mục mới, kiểm path traversal/symlink/trùng tên/CRC, so manifest/hash, đủ source/lockfiles/assets/docs và không có file cấm. Kiểm từ **bản giải nén cuối**, không chỉ từ cây staging trước khi nén.
- Bản dữ liệu có fixture cố ý lỗi phải ghi rõ chỉ bản canonical được import; không tự loại sạch các fixture rồi tuyên bố dữ liệu giống bản đã kiểm.

## M5 — Gate từ bản giải nén và bảo toàn bản đang chạy

- Sau mọi sửa source cuối, chạy full gate cần thiết và smoke tái lập từ bản giải nén/bản thử với TEST_DATABASE_URL riêng. Nếu chỉ sửa docs/packaging, chạy các kiểm tra thực thi/lint/contract tương ứng và ít nhất chứng minh gói cuối khởi chạy được; không báo lại 203 tests của QA-25 như một lượt mới.
- Test có ý nghĩa cho script/helper đóng gói hoặc setup mới; không skip/hạ chuẩn hoặc thêm test chỉ lặp implementation. Không lặp train/generation/gate sau khi đã có bằng chứng hợp lệ cho bản cuối nếu không có thay đổi/lỗi mới.
- So hash/counters của canonical với M0, kiểm admin/namespace/pointers không bị đổi. Dọn đúng schema/DB/process/credentials test do task tạo theo ownership/path đã kiểm; không đụng tài nguyên của user/task khác. Giữ canonical 3000/8000 hoạt động và kiểm health.
- Kết quả phải phân biệt: đã kiểm trên bản sao sạch cùng máy, đã kiểm từ ZIP cuối, và chưa kiểm trên một máy vật lý khác. Không viết đã “chạy mọi máy” hoặc “production ready” từ kết quả local.

## M6 — Bàn giao bản nộp

Cập nhật README, `docs/acceptance/REPRODUCE.md`, hướng dẫn bắt đầu và checklist trước trình bày theo lệnh đã chạy; `docs/orchestration/progress/RELEASE-26.md`, `handovers/RELEASE-26.md`, `evidence/RELEASE_26_RESULTS.json` và các docs trạng thái liên quan.

Bàn giao ngắn: các lệnh hướng dẫn đã sửa, script/file tạo/sửa, vị trí hai ZIP và hashes, thành phần có/không có, lệnh/cwd/exit và môi trường thực sự đã kiểm, số liệu tái lập/giới hạn, việc bảo toàn bản đang dùng và cách khởi chạy tại 3000/8000.

Chỉ ghi `READY_FOR_REVIEW` trong phạm vi đã kiểm. Bản ZIP không tự đồng nghĩa người dùng đã duyệt/nộp hoặc giảng viên đã nghiệm thu; không tự USER_APPROVED/commit/push/deploy/gửi tệp. Người dùng có thể dùng `docs/acceptance/DEFENSE_WALKTHROUGH.md` để tập trình bày sau khi xem bản bàn giao.

**Bắt đầu M0 ngay. Tự xử lý các bước local đã được cho phép, báo tiến độ thực, không yêu cầu dữ liệu doanh nghiệp thật để hoàn thành bản nộp đồ án này.**
