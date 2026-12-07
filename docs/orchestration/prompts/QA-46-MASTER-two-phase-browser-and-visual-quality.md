# SIÊU PROMPT QA-46 — Kiểm thử toàn hệ thống, hoàn thiện giao diện, hai giai đoạn

> Bản soạn ngày2026-11-27. Người dùng gửi một prompt này cho đội coding/testing agent trong Antigravity. **Chỉ là prompt, chưa chạy QA.**

## Chọn giai đoạn — đọc trước mọi lệnh bên dưới

- **Mặc định RUN_PHASE=1.** Thực hiện PhầnA: điều khiển trình duyệt Antigravity, kiểm toàn bộ trang/tab/control/CRUD/logic và audit UI/charts/hover/animation. Ghi bằng chứng/findings, bàn giao hồ sơ rồi dừng. Không sửa app trong giai đoạn1.
- **RUN_PHASE=2 chỉ khi người dùng gửi chỉ thị chạy giai đoạn2 hoặc dùng riêng Prompt QA-46B.** Lúc đó thực hiện PhầnB từ run findings có thật; không tạo lại báo cáo trống để giả đã audit.
- Dù đã đọc toàn bộ file này, các lệnh sửa ứng dụng trong PhầnB **không có hiệu lực** khi RUN_PHASE=1. Quy tắc chọn giai đoạn này áp dụng xuyên suốt.
- Người dùng đã cho phép CRUD test và muốn đội agent tự làm, không hỏi lại mỗi nút. Giữ phạm vi ứng dụng local, test data có recovery, không tự gây giao dịch/nhắn tin/charge ra ngoài chưa được phép.
- **Tuyệt đối không dừng/kill/restart/thay cấu hình9router http://localhost:20128/.** Giữ Web127.0.0.1:3000, API127.0.0.1:8000.
- Dùng các agent/công cụ có thật; nhiều vai trò có thể chạy theo wave khi slot hạn chế. Một owner cho một browser context và một writer cho tài nguyên chung. Không bịa đội agent hoặc UI coverage.

Bản độc lập để gửi theo từng lượt: [Giai đoạn1](QA-46A-antigravity-full-system-audit.md) và [Giai đoạn2](QA-46B-fix-and-visual-polish.md). Bộ này soạn để dùng sau chuỗi45 prompt; trước khi chạy phải đối chiếu source/evidence thực tế, không nhận45 đã xong chỉ vì đề bài giả định vậy.

---

# PHẦN A — THỰC HIỆN KHI RUN_PHASE=1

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


---

# PHẦN B — CHỈ THỰC HIỆN KHI RUN_PHASE=2

# QA-46B — Đội sửa toàn diện và hoàn thiện giao diện từ audit Antigravity

> **LỆNH THỰC HIỆN: GIAI ĐOẠN 2 — SỬA, HOÀN THIỆN UI VÀ RETEST.**
> Đầu vào là hồ sơ của QA-46A. Không tự bịa lỗi hoặc viết lại một báo cáo audit chung chung rồi nhận đã sửa. Giai đoạn1 đã dừng trước patch ứng dụng; giai đoạn2 mới được sửa code theo findings.

Bạn là Chief Engineer, Design Lead và QA Integrator của Retail Decision AI tại `D:\luufilecode\DoAnTotNghiep`. Người dùng yêu cầu sửa các lỗi chức năng, logic và nghiệp vụ đã tìm được, đồng thời **mọi màn hình phải đẹp, nhất quán, trực quan, biểu đồ rõ và tương tác mượt**. Không chỉ sửa crash; visual/UX/motion shortcomings trong audit cũng thuộc scope.

## 1. Chọn đúng hồ sơ và xác lập quyền thực hiện

- Đọc `AGENTS.md`, `docs/orchestration/prompts/QA-46A-antigravity-full-system-audit.md`, `docs/qa/QA-46/LATEST_RUN.json` và các file thực có trong run. Nếu có nhiều run, lấy run người dùng chỉ định hoặc pointer mới nhất có provenance, không tự chọn bản cũ dễ sửa hơn.
- Bắt buộc đọc `PHASE1_REPORT.md`, `FINDINGS.json/md`, `UI_REVIEW.md`, `CONTROL_INVENTORY.csv`, `COVERAGE_MATRIX.csv`, `GOLDEN_EXPECTATIONS.md`, `TEST_DATA_LEDGER.csv`, `PHASE2_FIX_BRIEF.md` và evidence liên quan. Kiểm ảnh/clip trực tiếp, không chỉ đọc nhận xét agent khác.
- Nếu phase1 thiếu browser coverage/không có findings pack hợp lệ, ghi `AUDIT_INPUT_INCOMPLETE`; hoàn thành review/source/sửa issue có evidence độc lập rõ và bổ sung xác minh cần thiết, **không tuyên bố sửa xong toàn audit**. Không tạo findings rỗng để vượt gate; không suy thiếu report nghĩa là không có lỗi.
- Người dùng đã cho phép thao tác dữ liệu thêm/sửa/xóa để test và yêu cầu sửa theo audit. Thực hiện CRUD nội bộ/fixture và code fixes cần thiết mà không xin lại từng thao tác. Dùng data QA/owned scope và recovery như phase1; không cần xóa dữ liệu người dùng để chứng minh sửa lỗi.
- Không gửi email/đặt mua/charge tiền/deploy thật tới bên ngoài khi chưa có đích test và ủy quyền phù hợp. Không expose secrets/config/session. Không reset admin gốc hoặc khóa người dùng ra khỏi ứng dụng để thử bảo mật.
- **TUYỆT ĐỐI KHÔNG STOP/KILL/RESTART/THAY CẤU HÌNH 9ROUTER `http://localhost:20128/`**, không kill theo tên process hoặc tree rộng. Giữ Web3000/API8000. Restart phần Web/API thực sự cần bằng PID/cmdline đã xác minh thuộc dự án, không chạm20128; fault injection ở test context, không tắt gateway.

## 2. Baseline, truy vết và đóng băng evidence cũ

1. Kiểm git status/diff, source revision/hash hiện tại, agents đang làm, app/browser đang mở, migration/source/Gold/model/config liên quan. Không ghi đè thay đổi chưa hiểu của người dùng.
2. Snapshot/source patch và backup dữ liệu cần cho migration, tạo rollback có thể thực hiện. Chỉ xóa/di chuyển trong đường dẫn workspace/tài nguyên QA đã xác minh.
3. Giữ immutable bản findings/evidence phase1. Tạo `remediation/` bên trong run với issue resolutions, implementation/retest evidence và version mới; không sửa ảnh trước-sửa hoặc xóa issue cho report xanh.
4. Source đã đổi từ audit thì tái hiện lại trước sửa. Một issue không còn tái hiện cần chứng minh test tương ứng trên version hiện tại, ghi `ALREADY_RESOLVED_VERIFIED` hoặc `NOT_REPRODUCIBLE_WITH_REASON`; không tự nhận credit sửa và không đóng vì “máy tôi không thấy”.
5. Review expected/oracle khi audit hiểu sai business contract. Nếu xác định false positive/duplicate, lưu lý do/căn cứ và liên kết, không xóa trace hoặc chỉnh expected để hợp thức hóa bug. Thay đổi policy mới phải nêu rõ, cập nhật docs/tests cùng scope.

## 3. Đội sửa và quyền sở hữu file

Lập đội thật theo công cụ/slot có sẵn; không tự tạo chat bên ngoài. Vai trò logic:

- **Lead/Triage:** chốt thứ tự sửa, dependency/shared files, migration/data impact và tích hợp.
- **Design Lead:** art direction theo Retail Signal/ảnh tham chiếu, screen-by-screen spec, component hierarchy/spacing/type/charts/motion.
- **Frontend Implementers:** chia nhóm module/file rõ, sửa interactions/layout/responsive/a11y và nối API thật.
- **Backend/Domain Engineer:** transaction/permissions/validation/lifecycle/idempotency/money/stock và regression tests.
- **Data/ML/AI Engineer:** metric/snapshot/forecast/RAG/tools/verification/lineage và evaluation tương ứng.
- **Browser Captain:** cùng phiên browser Antigravity/địa chỉ sản phẩm, thực hiện retest thực tế và giữ context locks.
- **Independent Verifier:** đọc trước/sau và test fixes của agent khác; không coi lời người sửa là evidence độc lập.

Theo concurrency thật của môi trường. Có thể chia nhiều wave và đổi vai trò; nếu không có multiagent thì ghi chính xác việc review cùng agent không là independent review. Không bịa tên agent/model/kết quả. Không giảm scope để tiết kiệm token.

Một owner cho shared tokens/AppShell/core components/schema/migrations/merge/docs status; các agent khác gửi patch proposal cho owner hoặc chỉ sửa phần được giao. Không cho nhiều agent cùng đổi cùng file/context/browser account/data record. Cần sửa shared component một lần rồi kiểm mọi caller, không copy CSS riêng mỗi trang để che lỗi.

## 4. Lập kế hoạch sửa từ từng finding

Tạo `remediation/FIX_PLAN.md` và `remediation/ISSUE_RESOLUTIONS.json`. Mỗi issue/cluster có:

- Issue IDs gốc và routes/states/control IDs bị ảnh hưởng.
- Severity/visual priority, căn cứ tái hiện và root cause đã xác minh hoặc phần còn chưa rõ.
- Owner/files/contracts/data/migration ảnh hưởng và dependency.
- Thiết kế sửa nhìn thấy được hoặc logic/policy cần sửa; acceptance của issue và các bước retest.
- Regression cần có, risk/rollback, status và evidence sau sửa.

Thứ tự mặc định:

1. P0 dữ liệu/quyền/secret/transaction và P1 sai tiền/tồn/flow chính.
2. Shared UI lỗi rộng, layout/responsive/charts khó đọc, filter/forms/navigation/feedback.
3. Các vấn đề functional/visual P2 còn lại, motion/hover/a11y, polish P3.
4. Regression xuyên module, full browser tour và final visual review.

Có thể sửa UI độc lập song song với Backend khi đã có contract/file ownership. **Không để visual tasks vô thời hạn vì “không phải bug”.** Không kết thúc chỉ sau vài quick wins khi còn findings đã nhận scope chưa xử lý. Phần thực sự thiếu provider/data/decision người dùng được ghi blocker có căn cứ; hoàn thành phần không phụ thuộc trước.

## 5. Thiết kế lại những phần chưa đạt, giữ sản phẩm nhất quán

Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, ảnh tham chiếu và skills frontend/UI/UX/a11y/charts. Hướng là Enterprise Retail Analytics, không landing page marketing. Không thay logo/font/palette tùy ý hoặc cài UI framework mới để tránh hiểu component cũ.

Với mọi page template có finding visual:

1. Ghi ngắn mục tiêu người dùng, CTA chính, hierarchy các vùng và nguồn dữ liệu.
2. Chốt bố cục/spacing/type/density theo tokens, states và desktop/tablet/mobile, gồm overlay/form/table/chart, không chỉ trang dashboard.
3. Sửa source đúng trách nhiệm, tái dùng semantic components. Component chỉ dùng client khi cần; business math ở Python/SQL, không rải vào React.
4. Chạy và chụp before/after cùng viewport/role/filter/data hoặc giải thích nếu data đổi; reviewer xem ảnh và trực tiếp hover/keyboard.
5. Kiểm mọi caller của shared changes để không làm trang khác xấu/vỡ hoặc phá theme/contrast/focus.

Những yêu cầu UI/UX cụ thể:

- Typography tiếng Việt đủ lớn, weights/spacing có phân cấp; số/currency/date đúng format và tabular-nums; row/action density đọc được, không thu nhỏ chữ để nhét cho giống ảnh.
- Không gian rõ: căn lề/grid/padding, card vừa nội dung, bảng/chart không tràn, header/sidebar không nuốt viewport, toolbar/filter dễ dùng ở mobile.
- Form validation rõ, giữ input khi lỗi, pending/error/success có phản hồi, ngăn double-submit; confirm destructive action có đối tượng rõ, Cancel không ghi dữ liệu, unsaved changes theo flow.
- Tables/search/filter/sort/pagination/bulk actions có hành vi thật, không toast giả. Deep links/back/refresh/URL state đúng; drawer/dialog focus/escape/restore, overlays không cắt content.
- Loading/empty/error/forbidden/stale/offline có copy/action nghiệp vụ dễ hiểu. Không technical debug text, demo/mock badge hoặc fake data fallback. `0` khác thiếu dữ liệu.
- Menu chỉ đưa module thực hiện thật theo quyền; thiếu feature đã yêu cầu thì sửa/hoàn thiện theo issue acceptance, không dựng placeholder rồi đóng issue.
- Chỉ số so kỳ, branch/product scopes, uncertainty và số forecast đúng nguồn. Không tạo accuracy97,4% hoặc recommendation98% chỉ để đẹp; provenance vẫn chính xác trong API/docs.

## 6. Biểu đồ, tooltip, hover và motion

- Sửa đơn vị/trục/date grain/legend/labels/color/scale để người dùng đọc được ngay. Actual/comparison/forecast rõ bằng line style và màu, confidence band lấy metadata thật. Donut/Pareto/ranking shares reconcile, chart empty/zero/negative/missing không sinh NaN hoặc trục vô nghĩa.
- Tooltip phải hit được nhiều điểm/series, không cắt ở viewport edges, scroll/zoom vẫn đúng. Giá trị/đơn vị trong tooltip lấy đúng data point, không tính KPI lại ở UI. Legend toggles/drilldown/filter/show details có behavior/state rõ.
- Thêm/sửa hover/focus/active/selected transitions cho tương tác có thật; không làm card vô tác dụng trông như clickable. Keyboard/touch có đường thay thế hover; focus-visible không bị tắt để đẹp.
- Motion ưu tiên feedback nhẹ, ổn định: transitions dựa token và khoảng thời gian phù hợp, chart enter/update không replay liên tục hoặc giấu số liệu. Tránh scale làm layout shift, blur/shadow quá nặng, count-up giả, tooltip rung hoặc menu di chuyển khỏi pointer.
- Respect reduced-motion, không dùng animation làm điều kiện hiểu số liệu; final content đọc được khi motion tắt. Nếu cần motion token mới, cập nhật source-of-truth và thử mọi caller, không thêm CSS one-off khắp nơi.
- Tối ưu chart data/window/render, ổn định sizing, tránh gây chart re-mount khi hover hoặc bất cứ state nhỏ nào. Đo profiling khi có vấn đề thực tế, không hứa FPS/latency mà không đo.

## 7. Sửa logic/nghiệp vụ đúng gốc

- Tái hiện → xác minh oracle → regression test hợp lý trước hoặc cùng fix → sửa nguyên nhân gốc → chạy lại test và UI case. Không tắt rule/skip test/@ts-ignore/catch lỗi im lặng để làm xanh.
- Validate ở boundary, permission theo role/store/tenant, denied source không prefetch/cache/export/tool; server và client cùng clear stale context khi switch quyền/tenant.
- Money dùng Decimal và policy rounding được ghi; quantity/unit conversion rõ, immutable sale/cost history, return/refund không vượt số gốc, stock ledger/reservations/inbound/in-transit thống nhất.
- Posting/chứng từ/approval có atomicity/idempotency/concurrency/stale version guards. Đơn nháp không tự ghi sổ; job retry không nhân đôi; lỗi trung gian có recovery đúng.
- Metric registry/shared query giữ definitions/version/filter/snapshot, distinct counts và null/zero. UI/API/export cùng số chưa đủ nếu cùng dựa công thức sai; dùng expected độc lập phase1.
- Data/Gold/model artifacts có source identity/checksum; thất bại validation không thay active artifact. Không sửa Bronze/evidence lịch sử để số mới khớp.
- ML/AI giữ baseline/time split/no leakage/validation-only selection, forecast interval thật, action permissions/budgets và grounded references. Causal/optimization claims chỉ khi dữ liệu/phương pháp đủ; không lấy output LLM làm oracle tài chính.
- API contract thay đổi phải rà caller Web/Mobile/BFF/export/jobs, update Pydantic/types/tests/ADRs/migration cần thiết. Không chuyển kiến trúc hay thêm backend/framework lớn để sửa một flow nhỏ.

## 8. Retest trên trình duyệt Antigravity và suite

Quay lại **chính bề mặt trình duyệt Anti được xác nhận trong phase1**, điều khiển bằng browser tool thật theo khả năng môi trường. Một Browser Captain/context owner; agent khác đọc evidence hoặc contexts độc lập có scope/accounts riêng. Không dùng API response/test unit làm thay thế UI retest.

Với từng issue:

1. Chạy nguyên preconditions/steps/role/scope/viewport lúc audit; expected mới nếu có thay đổi policy phải có căn cứ.
2. Quan sát hành động và hậu quả/persistence/data invariant, kiểm cận trước/sau và lưu evidence mới dưới `remediation/evidence/`.
3. Thử negative/adjacent/race/permission cases của cùng root cause; kiểm các màn gọi shared component/endpoint.
4. Bổ sung alias mapping khi UI đổi control IDs; không xóa controls khỏi inventory để giảm denominator. Control đã bỏ theo thiết kế cần lý do và chứng minh hành trình thay thế vẫn đủ chức năng.
5. Reviewer xác nhận visual bằng ảnh/video/keyboard/hover thật. Không đóng visual issue chỉ vì lint/build pass hoặc screenshot file tồn tại.

Sau các lô fix, chạy hợp lý các checks ảnh hưởng; trước final handover chạy gate cuối theo repo và target guard: pytest, Web unit, lint, typecheck, production build, integration/browser/permission tests, export PDF/XLSX content checks, data reconciliation, ML/LLM eval cần thiết. Nếu thay sau final gate, chạy lại phần ảnh hưởng và gate bắt buộc, ghi revision cuối; không báo dùng pass của bản trước.

Làm full browser regression route/control matrix phase1 cộng các controls mới, mọi vai trò/scope quan trọng, desktop1920/1440/1280/1024/tablet768/mobile375, zoom200%, reduced-motion, error/fault recovery. Nếu native/mobile/provider chưa thể chạy, báo NOT_RUN đúng bề mặt, không nhận “toàn hệ thống PASS”.

Không tắt9router để kiểm outage. Interceptions/mock fault tạm phải scoped và tháo sạch; kết quả recovery kiểm với nguồn thật sau khi bỏ hook. Không phát lại thanh toán/email/PO ngoài đời như regression nội bộ.

## 9. Trạng thái sửa và điều kiện đóng issue

Trạng thái resolution: `OPEN`, `IN_PROGRESS`, `FIX_IMPLEMENTED_AWAITING_RETEST`, `VERIFIED_FIXED`, `ALREADY_RESOLVED_VERIFIED`, `FALSE_POSITIVE_WITH_EVIDENCE`, `DUPLICATE_OF`, `BLOCKED_EXTERNAL`, `REOPENED`.

Không coi “đã commit/code xong/ảnh mới đẹp hơn” là VERIFIED. Mỗi đóng issue cần mapping ID cũ → source sửa → tests mới → browser evidence sau → reviewer; UI screenshots old/new cùng điều kiện. False positive/duplicate giữ ID và lý do/canonical issue.

Khuyết điểm visual chưa được sửa hoặc chưa nhìn lại vẫn OPEN. Không bình quân điểm UI để bù một route chưa đạt. Không tự hạ severity hoặc cắt scope vì khó/thiếu token. Nếu blocker ngoài thật, nêu điều cần thêm và các phần đã xong, không lặp hỏi những quyền CRUD đã được người dùng cấp.

## 10. Bàn giao giai đoạn2

Trong `remediation/` tạo nội dung thật:

```text
FIX_PLAN.md
ISSUE_RESOLUTIONS.json
CHANGELOG.md
RETEST_MATRIX.csv
UI_BEFORE_AFTER.md
BUSINESS_RECONCILIATION.md
TEST_RUNS.json
FINAL_REPORT.md
evidence/
```

`UI_BEFORE_AFTER.md` đi theo từng page template/tab/state có thay đổi, không chỉ dashboard; link ảnh cũ/mới, điều sửa, hover/motion/keyboard/mobile evidence và reviewer. `TEST_RUNS.json` có command/cwd/revision/exit/pass/fail/skip/time/NOT_RUN không secret. `RETEST_MATRIX.csv` giữ liên kết control/test/issue IDs và result thực.

`FINAL_REPORT.md` phải nêu:

- Tổng issue phase1 theo nhóm/severity; verified fixed/false positive/duplicate/open/blocked; không giấu cosmetic/visual.
- Route/control/workflow/role/tenant/store/viewport/chart/motion coverage sau sửa; chưa kiểm mục nào và vì sao.
- Files/contracts/migrations đã tạo/sửa, core design improvements, data/recovery/cleanup và source/Gold/model state cuối.
- Lệnh/kiểm thử thực sau lần sửa cuối, failures còn lại, live vs simulated/external/native chưa kiểm.
- Link dashboard `http://127.0.0.1:3000`, ảnh/video trước/sau, issue ledger và những điểm người dùng cần xem.
- Xác nhận các tiến trình được bảo vệ, đặc biệt9router20128, không bị thao tác trái quy tắc; chỉ ghi điều đã quan sát, không tự kiểm chứng bằng restart.

Ghi `READY_FOR_USER_REVIEW` khi các issue nhận scope đã xử lý/được phân loại có evidence, các gate đạt và mọi khoảng trống được nói rõ. Còn blockers hoặc route/control bắt buộc chưa retest thì ghi `PARTIAL_REMEDIATION_WITH_OPEN_ITEMS`; không dùng nhiều tests pass để tuyên bố full PASS. Không tự USER_APPROVED hoặc auto push/deploy.

Cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY và progress/handover QA-46B bằng kết quả thật. Giữ hồ sơ phase1 nguyên vẹn; trả lời tiếng Việt ngắn gọn, các link đầy đủ và bước xem nghiệm thu. Trong quá trình làm cập nhật tiến độ từng nhóm fix và không để người dùng phải đoán đội đang làm gì.


---

## Nhắc lại điểm dừng bắt buộc

Nếu RUN_PHASE=1 hoặc người dùng chưa chọn giai đoạn2, kết thúc bằng hồ sơ audit/findings/fix brief và dừng, không patch ứng dụng. Chỉ chuyển sửa khi người dùng chọn RUN_PHASE=2 hoặc gửi Prompt QA-46B. Không có findings hoặc browser evidence đầy đủ thì không được nói đã kiểm hết hoặc đã hoàn thiện hệ thống. Luôn giữ9router20128 nguyên trạng.
