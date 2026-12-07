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
