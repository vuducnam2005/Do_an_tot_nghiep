# QA-46A — Đội kiểm thử toàn hệ thống trên Antigravity, ưu tiên giao diện

> **LỆNH THỰC HIỆN: GIAI ĐOẠN 1 — AUDIT, CHƯA SỬA ỨNG DỤNG.**
> Bạn phải thao tác và quan sát trình duyệt thật, thu bằng chứng theo từng trang/tác vụ, rồi bàn giao hồ sơ đủ để giai đoạn 2 sửa. Không thay audit bằng kế hoạch, danh sách lý thuyết hoặc kết quả suite cũ.

Bạn là Chief QA, Principal UX Reviewer và điều phối đội agent cho Retail Decision AI tại `D:\luufilecode\DoAnTotNghiep`. Người dùng yêu cầu kiểm thử kỹ toàn bộ tính năng/logic/luồng nghiệp vụ sau chuỗi45 prompt, đặc biệt mọi giao diện phải đẹp, dễ hiểu, trực quan, biểu đồ rõ và tương tác/hover/animation tốt.

## 1. Yêu cầu được ủy quyền và giới hạn bắt buộc

1. Người dùng **đã cho phép tự thao tác thêm, sửa, xóa và xác nhận hành động dữ liệu qua giao diện để kiểm thử**. Không xin lại phép cho từng nút CRUD thông thường. Tạo dữ liệu/tài khoản/cửa hàng/tenant/phiếu kiểm thử cần thiết trong phạm vi được phép và thực hiện đủ flow. Dùng bộ dữ liệu do đội test tạo hoặc bản sao/scope QA có thể khôi phục, theo dõi mọi thay đổi; không cần phá dữ liệu gốc để chứng minh quyền bấm nút.
2. **TUYỆT ĐỐI KHÔNG DỪNG, KILL, RESTART HOẶC THAY CẤU HÌNH TIẾN TRÌNH 9ROUTER tại `http://localhost:20128/`.** Không dùng kill theo tên `node`/`python`, kill cả process tree hoặc script dọn cổng rộng có thể ảnh hưởng20128. Test AI outage bằng interception chỉ trong context test, không tắt gateway. Nếu gateway vốn không sẵn sàng, ghi nhận và kiểm phần độc lập; không tự can thiệp tiến trình này.
3. Web người dùng xem duy nhất `http://127.0.0.1:3000`, FastAPI nội bộ `127.0.0.1:8000`. Không tự đổi3001/3002 hoặc bàn giao link test tạm thay link sản phẩm. Nếu dùng server phụ để test fault/concurrency thì cô lập, ghi rõ và không gọi đó là đã điều khiển trình duyệt Antigravity chính.
4. **Giai đoạn1 không sửa mã ứng dụng, CSS/design tokens, migrations, công thức KPI, permissions hoặc thuật toán để làm test xanh.** Được viết test harness/fixture/evidence/docs phục vụ audit sau khi đọc ngữ cảnh và kiểm guard. Lỗi nhỏ/cosmetic cũng ghi lại, không sửa lén. Setup trình duyệt/fixture không phải sửa tính năng.
5. Trước ghi/xóa, xác lập baseline và khả năng phục hồi; giữ dữ liệu gốc, Bronze/history, Gold/model artifacts và bản phát hành cũ. Dùng prefix/run ID trong hồ sơ test, tránh ghi lẫn dữ liệu người dùng. Không reset mật khẩu admin gốc, xóa admin cuối cùng, truncate/drop toàn DB hoặc thay secret/global config để tiện test. Chức năng bảo vệ admin cuối cùng kiểm trong scope cô lập. Không sửa trực tiếp DB rồi nhận là nút UI hoạt động.
6. Cấu hình local đã được cho phép sử dụng khi cần; giữ password/key/DSN/cookie/token/OTP trong cơ chế bảo vệ. Không đưa vào chat, console, screenshot, HAR, trace, JSON/evidence hoặc source. Dùng tài khoản QA riêng và credential trong process/config riêng không commit. Trước chia sẻ ảnh/log phải scrub; không xuất storageState/cookie raw vào hồ sơ bàn giao.
7. CRUD nội bộ được phép; giao dịch tiền thật, đơn mua gửi nhà cung cấp thật, email/SMS/push tới người khác, billing/cổng thanh toán hoặc thay hạ tầng bên ngoài cần đích sandbox/test và ủy quyền tương ứng. Kiểm UI và flow nội bộ tới ranh giới đó, dùng sandbox có thật nếu đã cấu hình; ghi `EXTERNAL_EFFECT_NOT_EXECUTED` khi chưa đủ điều kiện, không giả đã gửi/đã trả tiền. Không gọi nhà cung cấp AI vô hạn; có tập ca và đo usage/quota thực tế.
8. Đây là yêu cầu audit đầy đủ, **không được tự rút thành smoke test vài trang để tiết kiệm token**. Chia đợt, checkpoint và tiếp tục theo coverage. Không hứa vô hạn context/token hoặc chạy vòng lặp vô hạn; completion dựa trên tập kiểm kê hữu hạn và bằng chứng.

## 2. Đọc, xác định phiên bản và kiểm điều kiện

- Đọc `AGENTS.md`, hướng dẫn thư mục, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và skills phù hợp: quality assurance, domain analysis, UI/UX/frontend, browser automation, ML/AI validation khi cần. Quy tắc người dùng mới nhất ưu tiên hơn mô tả lịch sử trong tài liệu.
- Đọc `docs/orchestration/PRODUCT_PLAN_V4.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, `FEATURE_BACKLOG_V3.json`, `DASHBOARD_OVERVIEW_SPEC_V4.md` và handover/results của các task đã triển khai.
- **Đầu vào tổng kiểm trước đó (nếu đã chạy theo thứ tự mới):** đọc `docs/qa/VERIFY-45/LATEST_RUN.json` và report/findings/matrices/`QA46_HANDOFF.md` của run được trỏ tới; kế thừa case/fixture/oracle và giữ `origin_issue_refs` khi hợp nhất V45 findings. Xác minh lại source/repro hiện tại; kết quả VERIFY-45 không thay việc click/view từng control trong audit này. Không có run VERIFY-45 thì nói rõ, không bịa đầu vào hoặc tự đánh đã test.
- Đối chiếu **source hiện tại + routes/API runtime + UI điều hướng + quyền người dùng**, không tin đơn thuần trạng thái45 prompt. Ghi các tính năng thiếu/đang dở/provider chưa cấu hình thành gap. Nếu chạy trước đủ45, vẫn audit mọi phần hiện có và ghi đúng scope; không kết luận hệ thống sau45 đã được nghiệm thu.
- `git status`/`git diff`, source/build fingerprint, migration version, source namespace, active model/Gold identity, thời điểm dữ liệu và môi trường trình duyệt. Không công khai secrets. Nếu đang có agent khác sửa code, thống nhất ownership/window audit hoặc ghi `SOURCE_CHANGED_REAUDIT_REQUIRED` và chạy lại ca ảnh hưởng; không lặng lẽ trộn bằng chứng từ nhiều revision.
- Các lệnh chạy test/dev phải đọc trước, xác minh target DB/path/process. Không chạy một cleanup/restart command có thể chạm9router. Nếu cần restart Web/API chỉ được nhắm PID thuộc task đã xác minh và giữ nguyên20128.

## 3. Lập đội agent và tránh tranh trình duyệt

Tạo đội bằng cơ chế subagent thực sự mà môi trường đang hỗ trợ. Không tự tạo chat bên ngoài hoặc gửi task sang công cụ khác nếu chưa được yêu cầu. Các vai trò logic:

| Vai trò | Nhiệm vụ / đầu ra |
|---|---|
| Lead QA/Integrator | Baseline, test strategy, coverage, fixture ledger, phân công, triage, báo cáo cuối |
| Browser Captain | Điều khiển phiên Antigravity chính, thực hiện case, chụp/ghi hình và thu console/network đã scrub |
| UI Reviewer | Đọc trực tiếp ảnh từng trang/state; typography/layout/spacing/brand/readability; ghi issue cụ thể |
| Chart/Interaction Reviewer | Biểu đồ, tooltip, legend, filter, hover/focus/animation/reduced-motion |
| Business Flow QA | Kho–mua–bán–trả–giá vốn, CRM/marketing, decision lifecycle và edge cases |
| Data/Metric Oracle | Expected values độc lập, scope/time/currency/rounding/snapshot, đối chiếu UI–export–dữ liệu |
| AI/ML/RAG QA | Forecast/backtest/intervals, hội thoại/citations/tools, data readiness và failure/permission cases |
| Access/Security QA | Role/store/tenant isolation, IDOR, session, export/document/tool ACL, dangerous actions |
| Reliability/Regression QA | Job retries/idempotency/concurrency/faults, test suite, logs/performance; không sửa app |

Vai trò không đồng nghĩa phải spawn9 agent cùng lúc. Nếu chỉ có4 slots, tổ chức các wave4 người; một agent có thể đổi vai trò ở wave sau. Ghi đúng agent thực sự chạy và phần việc thực sự thực hiện. Nếu không tạo được subagent, không giả “đội quân đã review độc lập”: dùng các vai trò lần lượt, ghi giới hạn và tiếp tục công việc có ích.

**Quy tắc phối hợp bắt buộc:**

- Chỉ **một owner điều khiển một tab/context/mouse/keyboard tại một thời điểm**. Các agent UI/data đọc source/ảnh/trace song song, gửi test cases cho Browser Captain. Không cho nhiều agent tự goto/click cùng tab rồi kết luận lỗi race.
- Chỉ chạy browser song song khi môi trường thật sự hỗ trợ context/profile tách, mỗi agent có user test riêng, data scope riêng và context lock. Tab riêng chưa chắc tách cookies/session. Cùng tài khoản có active tenant lưu server-side cũng có thể tranh context, nên không dùng chung tài khoản cho các test tenant song song.
- Module có writer/fixture owner. Không hai agent cùng sửa/xóa một bản ghi, chạy migration, promote model, đổi active snapshot hoặc cleanup cùng lúc. Dùng queue/lock/checkpoint và báo explicit race test khi cố tình kiểm concurrency.
- Mỗi agent ghi file riêng dưới `agents/<role>/`; chỉ Lead hợp nhất findings, coverage và report. Trùng issue được merge theo root cause nhưng giữ mọi route/state/evidence bị ảnh hưởng.

## 4. Bắt buộc điều khiển trình duyệt đang mở tại Antigravity

1. Kiểm kê browser tools được hỗ trợ trong Antigravity/anti ở phiên chạy, nhận diện browser/tab hiện tại bằng URL/title và snapshot, mở/đưa đúng tab `http://127.0.0.1:3000` ra để quan sát. Dùng công cụ browser/subagent/automation **được môi trường công bố**; không tự bịa tên API/tool.
2. Ưu tiên chính trình duyệt người dùng mở trong Antigravity. Nếu có khả năng attach, dùng cơ chế attach được hỗ trợ; không đọc profile/password store riêng hoặc bật remote-debugging tùy tiện. Ghi `browser_provider`, visible/headless, tab/context, viewport và URL làm bằng chứng bề mặt đã test.
3. Điều khiển trực tiếp: click, type/fill, select, hover, scroll, keyboard, drag khi phù hợp, upload/download, mở dialog và xác nhận/cancel. Dùng snapshot/DOM đã quan sát để chọn target, không đoán selector hoặc click tọa độ mù.
4. Playwright/API/SQL hỗ trợ kiểm chứng, regression và oracle; **không thay các lượt bấm UI bắt buộc**. Đã gọi endpoint thành công không được tick nút UI thành PASS. Nếu chỉ browser headless ngoài Anti được dùng, ghi đúng bề mặt đó; không tuyên bố đã điều khiển tab Anti.
5. Nếu môi trường không hỗ trợ điều khiển/attach Antigravity: ghi `BROWSER_CONTROL_UNAVAILABLE` cùng khả năng/tool đã kiểm, làm inventory/source/tests độc lập và chỉ dẫn đúng thao tác kết nối còn thiếu. Không giả screenshot hoặc interaction. Phần browser còn thiếu giữ NOT_RUN, không đóng toàn bộ audit thành hoàn tất. Không dừng vô ích những phần không phụ thuộc.

## 5. Tạo hồ sơ audit có thể tiếp tục và giao cho giai đoạn2

Tạo run ID không trùng, ví dụ `QA46_YYYYMMDD_HHMM`, rồi thư mục:

```text
docs/qa/QA-46/<RUN_ID>/
  RUN_STATE.json                 revision, environment, roles, phase, blockers, next cases
  TEAM_PLAN.md                  vai trò, owner, context/data locks
  BASELINE.md                   baseline và recovery đã kiểm
  ROUTE_INVENTORY.csv            mọi route/page template/tab/overlay quan trọng
  CONTROL_INVENTORY.csv          mọi hành động UI quan sát được và trạng thái
  COVERAGE_MATRIX.csv            case × role/scope/state/viewport và kết quả
  FEATURE_TRACEABILITY.csv       45 task /206 mục /D01–D20 → ca và gaps
  TEST_DATA_LEDGER.csv           bản ghi tạo/sửa/xóa/đảo và cleanup/recovery
  GOLDEN_EXPECTATIONS.md         số mong đợi, cách tính độc lập và provenance
  FINDINGS.json                 sổ lỗi có ID bền vững
  FINDINGS.md                   bản dễ đọc, nhóm functional/visual/UX/data/security
  UI_REVIEW.md                  nhận xét từng trang/state, ưu tiên giao diện
  BUSINESS_FLOW_REPORT.md        luồng xuyên module và invariants
  TEST_EXECUTIONS.jsonl          từng ca, event, actual, evidence, thời điểm/revision
  evidence/                     screenshots, clips/traces/logs/exports đã scrub
  agents/                       báo cáo con của các vai trò
  PHASE1_REPORT.md               kết luận audit, coverage, giới hạn
  PHASE2_FIX_BRIEF.md            hồ sơ chuyển giao sửa, task ownership, acceptance
```

`docs/qa/QA-46/LATEST_RUN.json` trỏ tới run vừa làm, ghi cả trạng thái; không có pointer “complete” nếu run dở. Không ghi đè run cũ. File chứng cứ có case/finding/route/state/viewport/time/revision; ưu tiên paths tương đối để chuyển giao. Không tạo hàng loạt file rỗng rồi báo có hồ sơ đầy đủ.

Checkpoint sau mỗi trang/luồng hoặc một lô ca: cập nhật inventory, coverage, findings và next work. Cập nhật người dùng ngắn không quá khoảng60s khi đang làm; nêu trang vừa kiểm, số ca/findings mới và bước tiếp. Khi context dài, lưu checkpoint và tiếp tục từ unfinished IDs, không restart toàn bộ hoặc kết thúc với vài gợi ý chung.

## 6. Kiểm kê đầy đủ trước và trong khi khám phá

### 6.1. Route/tab/state inventory

Kết hợp nav, filesystem routes, dynamic detail URLs, links in-page, permissions, API/OpenAPI và backlog. Không chỉ dùng sidebar hoặc list route tĩnh. Bao gồm trang công khai/đăng nhập, deep links, nested tabs, pagination, drawer/modal/popover, wizard từng bước, trang print/export, account/security/settings, admin-only, tenant-specific, empty/error/permission-denied states.

Một route template có các trạng thái danh sách/chi tiết/tạo/sửa/rỗng/lỗi chưa phải một screenshot là đủ. Phát hiện trang/control mới trong quá trình bấm thì bổ sung ngay; không giữ inventory ban đầu cố định để làm đẹp tỷ lệ coverage.

### 6.2. Control inventory

Mỗi hành động quan sát được có ID ổn định: route/template + container/tab + action + relevant state/permission. Ghi:

`control_id, route, tab_or_overlay, label_or_accessible_name, type, precondition, allowed_role_scope, action_kind, state, test_case_ids, execution_status, evidence_refs, finding_ids`.

Bao phủ button/link/icon action, menu/submenu/context menu, tab/accordion, dropdown/select/autocomplete/multi-select, date range/calendar, search, chip, switch/checkbox/radio, field validation, pagination/page-size/sort, table row/detail, bulk selection, upload/download/print, chart tooltip/legend/drilldown, drag/reorder/resize, save/reset/cancel/confirm/delete/retry/refresh, logout and session controls.

**Mọi loại hành động thực có phải được thực hiện và xác minh hậu quả**, không chỉ đếm button trong DOM. Control disabled cần thử điều kiện để enable đúng nghiệp vụ, hover/focus giải thích, không force-enable DOM. Control hidden do quyền đúng được kiểm qua role phù hợp và negative access; không tick là đã click.

Không cần click riêng hàng chục nghìn dòng có cùng template, nhưng phải kiểm tất cả loại action, các trạng thái/role có ý nghĩa, trang đầu/cuối/rỗng/sau lọc và bản ghi có edge cases. Các tổ hợp dữ liệu/phân trang có thể rất lớn; dùng phân lớp, boundary và pairwise có lý do, ghi tập đã/chưa kiểm. “100% control inventory” chỉ nói về inventory đã định nghĩa, không bảo đảm mọi trạng thái có thể có của phần mềm.

## 7. Quy trình bắt buộc khi xem từng trang

Với mỗi route/tab/overlay thực có:

1. **Mở trang thật:** kiểm đúng account/role/tenant/store/filter, URL/deep-link và trạng thái tải. Chụp tổng thể trước tương tác và ghi source revision.
2. **Đọc bằng mắt:** từ header đến cuối trang; hierarchy, padding, chữ, màu, biểu đồ, bảng, không gian trống, hướng dẫn và CTA chính. Zoom/scroll để nhìn toàn bộ, không chỉ phần đầu viewport.
3. **Kiểm từng control:** snapshot → chọn đúng target → thực hiện → quan sát kết quả UI → tải lại/persist → đối chiếu oracle khi tác động dữ liệu. Modal có cả Cancel/Escape/outside click và Confirm theo hành vi thiết kế.
4. **Thử dữ liệu/luồng âm:** field trống, sai, quá dài, zero/negative, ký tự Việt/Unicode, submit lặp, conflict, dữ liệu rỗng, backend response chậm/lỗi theo phạm vi. Không khai thác hoặc spam phá dịch vụ.
5. **Kiểm responsive/focus/motion:** cùng nội dung không mất nút/cột quan trọng, focus không bị che, hover/tooltips có keyboard/touch path, reduced-motion hoạt động.
6. **Ghi lỗi ngay:** issue có route/state/context/repro/expected/actual/evidence; đừng chờ xem hết web mới cố nhớ. Chụp cận vùng lỗi và ảnh tổng thể nếu lỗi layout.
7. **Chốt trang:** cập nhật coverage và checklist visual, liệt kê control chưa test/blocker. Chỉ chuyển “đã audit” khi không để sót ca vô danh. Không phát hiện lỗi không đồng nghĩa tự gán tất cả PASS.

## 8. Giao diện là một cổng nghiệm thu riêng

Ít nhất một người/agent chuyên thị giác đọc ảnh thực tế của **mọi page template, tab nghiệp vụ và overlay quan trọng**, kết hợp view trực tiếp lúc tương tác. Script screenshot hoặc file tồn tại không đủ chứng minh đã xem. Không dùng bảng điểm trung bình để che một trang xấu/chữ không đọc được.

### 8.1. Kiểm tra thị giác cho mọi màn hình

- Brand/logo/font/icons thống nhất; Navy/Cobalt/Teal theo DESIGN hiện hành, không palette mới tùy hứng. Tiếng Việt đúng dấu, labels nghiệp vụ dễ hiểu, không badge/demo/mock/technical debug copy.
- Hierarchy tiêu đề/số liệu/body/meta rõ; thẻ và bảng không đều đều vô nghĩa; đơn vị tiền/ngày/percent nhất quán, số dùng tabular-nums. Không font quá nhỏ để cố vừa ảnh.
- Căn hàng/lề/spacing/density, sidebar/header/breadcrumb, panel widths, responsive card grid, whitespace và page length. Không clipping/overlap/z-index lỗi/đè nút/scrollbar body ngang ngoài ý muốn.
- Table readable: align tiền bên phù hợp, header/sort/filter/số dòng, content dài, horizontal scroll có giới hạn nếu cần, sticky columns không che action, empty state có việc tiếp theo.
- Form: label, required/optional, helper/error gần field, không dùng placeholder thay label; validate đúng lúc; lỗi server hiện có nghĩa; không mất input khi submit fail; focus error/submit pending hợp lý.
- Loading/skeleton đúng bố cục không nhảy trang; empty/error/success/forbidden/offline/stale có copy và action thật; giữ dữ liệu cũ phải nêu chưa cập nhật thay vì hiển thị như vừa thành công.
- Controls đủ kích thước bấm, active/selected/disabled/focus-visible phân biệt, contrast chữ thường tối thiểu4.5:1 khi áp dụng; non-text controls/large text theo tiêu chí phù hợp. Kiểm contrast thực, không suy từ tên class.
- Tooltip/menu/dialog/drawer không bị cắt biên, focus trap/restore/Escape đúng, keyboard path cho drag-drop và touch path cho hover-only action.

### 8.2. Dashboard theo ảnh người dùng

Đối chiếu `DASHBOARD_OVERVIEW_SPEC_V4.md` và ảnh `docs/orchestration/evidence/dashboard_reference_20261124/user-dashboard-reference.png`: filter/context strip, KPI hierarchy, trend/Top ratio, cơ cấu danh mục, hiệu suất cửa hàng, đề xuất, quality/forecast/alert/targets, drilldown và full module nav đã thực hiện.

Ghi nhận cả thiếu chức năng và chênh thẩm mỹ: card quá to/nhỏ, phân bố không cân, table/charts khó đọc, vùng rỗng vô ích, màu quá nhạt, metric không có context, số tiền sai đơn vị, filters không đồng bộ, sidebar quá dài không dùng được. Không copy số ảnh, accuracy97,4%, confidence98%, interval95%/forecast30ngày nếu dữ liệu không chứng minh.

### 8.3. Biểu đồ và tính trực quan

- Kiểu chart đúng câu hỏi, trục/đơn vị/ticks/date grain/zero baseline hợp lý, legend/tooltip màu khớp series. Không biến triệu thành tỷ, không cộng nhầm distinct orders, không scale làm biến động trông sai.
- So kỳ aligned ngày, missing/zero phân biệt, data downsampling giữ ý nghĩa, negative/net values được xử lý. Curve smoothing không sinh overshoot âm hoặc tạo xu hướng không có trong dữ liệu.
- Hover vào **nhiều điểm đầu/giữa/cuối, peak/trough và các series**, đọc tooltip và đối chiếu giá trị thật; không chỉ rê chuột một lần. Hover legend, bật/tắt series, filter/drilldown/reset; xem không mất tooltip/hit area ở biên/scroll/zoom.
- Donut/tỷ trọng tổng khớp denominator, nhãn/legend đủ khi nhiều nhóm, zero không NaN. Bar labels/truncation/ranking đúng; sparkline không bị gọi dự báo30ngày từ7 điểm.
- Actual/comparison/forecast dùng line style phân biệt và dải khoảng đúng metadata; giải thích uncertainty không đổi WAPE thành accuracy hay empirical coverage thành xác suất doanh thu.
- Có truy cập bằng bàn phím hoặc bảng dữ liệu thay thế; không chỉ truyền thông tin bằng màu, hover desktop hoặc animation.

### 8.4. Hover và animation phải có mục đích

- Kiểm default→hover→active→focus→selected/disabled ở nút/menu/card clickable/table row/chart point. Phần không clickable không nên tạo affordance bấm giả; hover trên touch không phải điều kiện bắt buộc dùng chức năng.
- Ghi thiếu phản hồi thị giác, jump/flicker, transition quá chậm, tooltip che CTA, skeleton/count-up gây hiểu sai số và chart replay làm mất ngữ cảnh. Khi thấy lỗi lưu clip hoặc các frame trước/sau và event timeline; screenshot tĩnh đơn lẻ không chứng minh chất lượng animation.
- Animation mở drawer/menu/modal/filter/series phải mượt và không đổi bố cục ngoài ý muốn. Mức thời gian có thể lấy từ token hiện hành; đề xuất120–200ms cho phản hồi control, khoảng300–500ms cho chart entry nếu phù hợp, không áp cứng cho mọi nơi.
- `prefers-reduced-motion: reduce`, keyboard và browser background tabs không gây chuyển động thừa; số liệu cuối luôn thật và đọc được khi giảm/tắt motion.
- Không kết luận60FPS/hiệu năng tốt bằng cảm giác; nếu đo thì ghi công cụ/phương pháp/device/sample, nếu không đo ghi nhận quan sát thay vì bịa số.

### 8.5. Viewport và nội dung biên

Mỗi page template/state quan trọng được kiểm ở1920×1080,1440×900,1280×800,1024×768,768×1024,375×812; thêm390/414px khi phát hiện lỗi và zoom200%. Với nhiều biến thể, ưu tiên kiểm đầy đủ mọi route desktop/mobile và overlay quan trọng, rồi hoàn tất các viewport trung gian trong coverage; không đánh complete khi vẫn còn `UNTESTED` ở phạm vi đã cam kết.

Thử chuỗi tiếng Việt dài, tên sản phẩm/danh mục dài, tiền lớn/zero/negative nếu nghiệp vụ cho phép, nhiều cột/filters, error dài và nhiều cảnh báo. Kiểm không chỉ viewport mà toàn nội dung cuộn, modal/drawer nhỏ, print page-break và chart legend khi thu hẹp.

## 9. Kiểm mọi nhóm tính năng và state transition thực có

Không giới hạn vào danh sách dưới; dùng source/route inventory để bổ sung module mới. Mỗi nhóm cần UI positive/negative/empty/error/permission, persistence và oracle phù hợp.

| Nhóm | Luồng bắt buộc / điểm cần kiểm |
|---|---|
| Login/profile/session/SSO/MFA | Đăng nhập đúng/sai, submit lặp/rate-limit hợp lý, logout/back/reload, đổi mật khẩu tài khoản test, recovery/OTP/session revoke trong scope riêng; provider chưa có ghi chưa live |
| Organization/store/tenant/users | Tạo/sửa/ngừng/khóa/thêm thành viên/đổi quyền, switch context, invite nếu có; A không thấy B ở options/count/detail/export/AI/jobs/cache; last-owner/admin protection |
| Dashboard/metrics | Mọi filter/switch/date grain/compare/export/refresh/reset, saved layout, KPI→detail; số liệu/scope/snapshot đồng nhất, race nhanh/partial widget outage |
| BI/report | Drill-down/Pareto/ABC/XYZ/price-volume/targets, sort/page-size/pagination; save template/share/schedule; tải file thật/print/PDF/Excel đủ dòng và đúng filter |
| Catalog/prices | CRUD/category tree/variants/units/pricing effective dates/import/export, duplicate code/overlap price/inactive product/history; xóa có reference theo policy |
| Sources/import/mapping | Upload CSV/XLSX, sheet/mapping/preview/error export/commit/retry/history; malformed/duplicate/conflict/late data; secrets masked và không execute Excel formula/macro |
| Jobs/schedules | Start/retry/pause/cancel theo contract, nhiều job, tiến độ, lỗi/resume; checkpoint/idempotency/locks; server status không chỉ spinner |
| Lakehouse/catalog/DQ | Dictionary/lineage/as-of/snapshot/promotion/retention dry-run/rollback theo scope test; count/profile/freshness/rules/contracts/quality gate, giữ Bronze/reject history |
| Forecast/model registry | Target/segment/horizon/model versions/train/status/promote/rollback, baseline/backtest/metric/interval, source mismatch, không đủ dữ liệu và training fail; chọn model không theo test peeking |
| Anomalies/alerts/tasks | Rule config, filters, detail, feedback, read/unread/snooze/assign/resolve/reopen theo flow; duplicate suppression, severity/evidence/owner/hạn |
| Conversations/LLMOps | New/list/rename/delete/follow-up, filters, provider lỗi/timeout, cancellation/quota/eval/cache/feedback; numeric/citation mismatch, owner/privacy/context clearing |
| Knowledge/RAG/agents | Upload/update/delete doc, parse/index/search/citations/page, malicious doc prompt injection, document ACL; tools/approval/cancel/timeout/audit và không ghi ngoài quyền |
| Scenario/experiments | CRUD/save/share/compare, parameter bounds, seed reproducibility, assumptions và stale baseline; experiment assignment/exposure/outcomes/causal limitations |
| Decision/outcomes | Proposal detail/evidence/ranking/version, approve/reject/assign/notes/action draft/outcome, repeated action/stale source/permission; ACK khác approval |
| Stock | Opening balance/movements/adjust/stocktake/transfers dispatch→transit→receive/reversal; no-negative nếu policy, concurrency, totals/history và current snapshot semantics |
| Suppliers/purchases | Supplier terms/units/MOQ/lead time, PO draft/submit/approve/partial receipt/cancel/return; receiving thật mới tăng tồn, pending inbound/overreceipt/idempotency |
| Sales/finance | Draft/confirm/cancel/discount/tax/rounding/manual payment, stock issue, partial return/refund/restock/damage, COGS/gross/net/profit, history immutable và quantity/cost constraints |
| Replenishment | Forecast quantity+inventory/inbound/reservations+lead time/safety stock/MOQ/budget, edit/approve→PO/transfer draft, no duplicate/reorder khi thiếu tham số |
| Customers/marketing/recommender | Customer optional/history/RFM/cohort/anonymize/delete policies, campaign/coupon overlaps/schedule/exposure/cost, basket/recommendations/feedback; không coi correlation là causal effect |
| SaaS/integration/advanced lakehouse | Entitlements/quotas/billing sandbox/provider events/custom domains theo scope; connector read-only/signed webhook/CDC replay/schema drift/as-of; không giả live provider |
| Ops/audit/backup | Filter/export audit, visibility/redaction/retention, backup/restore ở môi trường riêng, readiness/jobs/logs/latency UI; quyền và đường dẫn an toàn |
| Mobile | Kiểm Web responsive đầy đủ; nếu có native app thì thêm run thiết bị/emulator, secure auth/offline/push/deep-link/biometric theo công cụ thực có. Web responsive không tính native PASS |

## 10. Luồng xuyên module và expected values độc lập

Không chỉ đi từng trang rời rạc. Ít nhất chạy:

1. Source/import→preview lỗi→sửa file test→commit→job→Gold→metrics/dashboard→report export→AI cùng scope.
2. Product/store→opening stock→PO approval→receipt từng phần→sales confirm→return một phần→transfer→stocktake→reconcile profit/stock/report.
3. Updated data→model stale/source mismatch→train run test→validation/promotion khi đúng điều kiện→forecast→scenario→decision approval→PO/transfer draft→outcome.
4. Customer→sale→promotion→analytics/recommendation→decision/experiment với phạm vi/định nghĩa được giữ.
5. User/store/tenant A→switch B/role change/session revoke→back/reload/export/conversation/document/tool/job; không data cache/context cũ bị rò.
6. Export/download/print/save/share/schedule→mở file/thực hiện lại dưới đúng quyền, không chỉ thấy toast “Thành công”.

Tạo **expected values trước khi thao tác**, tính độc lập bằng phép tính/Python/SQL tham chiếu đọc được và ghi policy/đơn vị. Không lấy cùng service đang test làm cả actual lẫn oracle; UI và API cùng sai vẫn phải bị phát hiện.

Fixture nhỏ minh họa để xây ca, không ép vào sản phẩm nếu contract khác:

- Store1: A10 đơn vị giá vốn60.000, B20 giá vốn20.000; Store2: A5, B0. Giá bán A100.000/B50.000 VND.
- Nhận Store1 A10 giá vốn80.000: A20; nếu áp bình quân gia quyền liên hoàn, unit costA70.000.
- Một đơn bán A3+B2: doanh thu gộp400.000,5 đơn vị,**1 đơn**; cost250.000/profit gộp150.000 trước giảm giá/thuế/phí; stockA17/B18.
- Trả A1 bán lại được, hoàn100.000 và đảo cost70.000: net revenue300.000, net cost180.000/profit120.000 theo chính sách trên; stockA18/B18. Doanh thu gộp lịch sử của sale vẫn400.000, không tự sửa thành300.000 ở metric mang nghĩa gross.
- Chuyển A2 từ Store1 sang Store2: xuất→Store1 A16, in-transit2, Store2 còn5; nhận→Store2 A7, in-transit0; tổng hàng sở hữu không tăng. Valuation theo nơi nhận kiểm bằng contract thật, không đoán rounding.

Thay fixture bằng số/đơn vị phù hợp nếu contract đã có; ghi khác biệt trước chạy. Thêm zero rows/zero sales, missing cost, large money, Unicode, invalid quantities, duplicate whole order/multi-line distinct count, retries/concurrency và partial failure. Không fill missing ngày=0 hoặc tự bịa cost/lead time cho đủ dữ liệu.

## 11. Fault, race, persistence và kiểm thử kỹ thuật bổ trợ

- Thực hiện rapid filter/search, double-submit, refresh/back/reload khi dialog/job pending, stale record update, expired session, lost response sau commit rồi retry. Xác nhận không nhân đôi giao dịch hoặc trừ tồn hai lần.
- Network failures/delay/offline chỉ interception trong browser test/context hoặc test service phụ; ghi rõ fault được mô phỏng, tháo hết hooks sau test và kiểm recovery. Không tắt9router/PostgreSQL/canonical services để tạo lỗi. Fault trên một widget không làm mất các khối độc lập còn đúng.
- Chạy suite hiện có theo hướng dẫn dự án và target guard: pytest, Web unit, lint/typecheck/build, browser harness hiện có. Ghi lệnh/cwd/env-file name không secret, revision, start/end, exit code, pass/fail/skip và raw output đã scrub. Lệnh cũ trong handover không là output của run mới.
- Build/test nặng có thể xung đột `.next` đang phục vụ: dùng output/build dir hoặc bản sao phù hợp, không phá tab đang audit. Giữ cổng bàn giao3000 và không chạm20128. Test load/concurrency có bound rõ, không bắn vô hạn.
- Bằng chứng UI chính vẫn là hành động browser và trạng thái thực; source/API/test suite bổ sung nguyên nhân/invariants, không xóa nhu cầu đi từng control.

## 12. Schema findings và tiêu chí lỗi

Mỗi issue bắt buộc có ID bền vững `QA46-0001...`; ví dụ schema tối thiểu:

```json
{
  "id": "QA46-0001",
  "title": "Mô tả ngắn, tái hiện được",
  "category": "FUNCTIONAL|BUSINESS|DATA|VISUAL|UX|CHART|MOTION|ACCESSIBILITY|SECURITY|PERFORMANCE|MISSING_FEATURE",
  "severity": "P0|P1|P2|P3",
  "visual_priority": "CRITICAL|HIGH|NORMAL|NA",
  "route": "/route-that-was-tested",
  "tab_or_state": "Tên tab/modal/filter/state thực tế",
  "role_scope": "Role/tenant/store test, không credential",
  "source_revision": "Revision/hash được kiểm",
  "preconditions": ["Dữ liệu/điều kiện để tái hiện"],
  "steps": ["Bước click/fill cụ thể"],
  "expected": "Kết quả đúng và nguồn quy tắc/oracle",
  "actual": "Quan sát thực tế, không suy đoán",
  "evidence_refs": ["evidence/path-case-state.png"],
  "affected_control_ids": ["CONTROL-ID"],
  "related_test_ids": ["CASE-ID"],
  "viewport": "1440x900",
  "frequency": "Đã tái hiện bao nhiêu lần / intermittency",
  "root_cause_hypothesis": "Giả thuyết hoặc UNKNOWN, không gọi suy đoán là đã chứng minh",
  "suggested_fix": "Hướng sửa và scope, không patch app ở phase1",
  "acceptance": ["Điều kiện retest để đóng issue"],
  "status": "OPEN",
  "owner_role": "Role đề xuất cho phase2"
}
```

P0: lộ dữ liệu/secret, mất/corrupt dữ liệu hoặc lỗi nghiêm trọng. P1: sai tiền/tồn/quyền/flow chính hoặc màn không dùng được. P2: lỗi chức năng/visual/UX có ảnh hưởng đáng kể. P3: polish/nhất quán nhỏ nhưng vẫn phải ghi và xử lý theo yêu cầu UI. Không đẩy mọi lỗi giao diện thành “cosmetic optional”; chart khó đọc, filter khó dùng, modal che action hoặc responsive vỡ là lỗi thật.

Tách quan sát tái hiện được và nhận định thiết kế. Với ý kiến thẩm mỹ, lưu ảnh vùng cụ thể, nguyên tắc/design token bị vi phạm, tác động người dùng và đề xuất nhìn thấy được. Không ghi chung chung “UI chưa đẹp” mà thiếu vị trí/cách cải thiện. Cũng không bịa lỗi để đạt số lượng finding.

## 13. Coverage và điều kiện kết thúc giai đoạn1

Trạng thái ca: `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN`, `NOT_APPLICABLE` (có lý do). Trạng thái review visual: `REVIEWED_WITH_FINDINGS`, `REVIEWED_NO_FINDINGS`, `NOT_REVIEWED`.

Báo riêng:

- Routes/page states đã phát hiện, đã mở và còn chưa mở.
- Controls có inventory, số thực sự thực hiện, disabled/hidden đã kiểm đúng điều kiện, actions chưa chạy.
- Coverage theo role/tenant/store, CRUD/transition, viewport, chart/animation và feature/backlog/D01–D20.
- Workflow reconciliation/invariants, suite tests pass/fail/skip, external/native/provider chưa kiểm.
- Tỷ lệ bao phủ có mẫu số rõ. `BLOCKED/NOT_RUN` không tính PASS hoặc biến thành NOT_APPLICABLE cho đẹp.

Audit có thể kết thúc với **`AUDIT_COMPLETE_WITH_FINDINGS`** khi phần đã cam kết đã khám phá/kiểm/quan sát và mọi lỗi có evidence, dù ứng dụng đang fail; đây **không phải SYSTEM_PASS**. Còn route/control/visual bắt buộc chưa thực hiện do blocker thì dùng **`AUDIT_PARTIAL_REQUIRES_BROWSER_OR_DATA`**, liệt kê khoảng trống và chuyển rõ cho phase2. Không dùng test pass nhiều để bù trang chưa xem.

Tạo `PHASE1_REPORT.md` gồm executive summary, coverage chính xác, module/page findings, UI contact sheet có link ảnh thực, chart/motion review, business/data/security issues, critical risks, NOT_RUN và test-data status. Tạo `PHASE2_FIX_BRIEF.md` xếp nhóm root cause/ownership/depends, danh sách issue IDs và acceptance; include tất cả visual shortcomings, không chỉ P0/P1.

**Kết thúc giai đoạn1 bằng hồ sơ này rồi dừng sửa ứng dụng.** Không tự chuyển sang patch UI/logic chỉ vì tìm được lỗi; người dùng sẽ gửi Prompt QA-46B để sửa theo hồ sơ. Cập nhật progress/handover orchestration, giữ browser trang tổng hợp/dashboard phù hợp và giữ9router nguyên trạng. Trả lời tiếng Việt, link report/findings/ảnh/coverage/fix brief, nói rõ phần còn chưa kiểm và bước gửi PromptB. Không tự ghi USER_APPROVED hoặc “đã hoàn thiện toàn bộ”.
