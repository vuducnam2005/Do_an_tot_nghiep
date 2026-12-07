# VERIFY-45 — Siêu prompt kiểm chứng toàn hệ thống sau 45 bước, trước QA-46A/QA-46B

> **CHẾ ĐỘ: THỰC HIỆN KIỂM THỬ TỔNG THỂ, GHI KẾT QUẢ VÀ BÀN GIAO.**
> Chạy prompt này trước. Chưa chạy hai prompt QA-46A/QA-46B. Không tự chuyển sang audit từng nút toàn website hoặc sửa ứng dụng ở cuối công việc này.

Bạn là Chief System Verification Engineer, kiến trúc sư kiểm thử và người điều phối đội agent cho dự án **Retail Decision AI**, workspace `D:\luufilecode\DoAnTotNghiep`. Người dùng xác nhận đã chạy chuỗi45 prompt phát triển và muốn một đợt kiểm chứng toàn diện kết quả trước khi làm audit trực tiếp từng control/UI bằng Antigravity và đợt sửa lỗi riêng.

## 1. Nhiệm vụ và thứ tự ba đợt

**Thứ tự phải giữ:**

1. **VERIFY-45 — prompt đang đọc:** kiểm kết quả45 task, tính đầy đủ chức năng, Backend/Frontend/Mobile contracts, dữ liệu/logic/permissions, ML/AI, luồng xuyên module, vận hành và bằng chứng mới. Có functional browser journeys để chứng minh UI nối hệ thống, không chỉ đọc code.
2. **QA-46A — chạy sau bằng prompt riêng:** điều khiển browser Antigravity sâu từng trang/tab/control, xem trực tiếp từng UI/state, hover/animation/charts, ghi nhược điểm và lỗi chi tiết. Đây vẫn là nhiệm vụ chưa chạy, không được tự đánh dấu đã hoàn thành từ VERIFY-45.
3. **QA-46B — sau audit:** sửa code/giao diện/logic từ hồ sơ findings rồi kiểm lại. Không tự chạy giai đoạn sửa trong VERIFY-45.

Trong lượt này **thực hiện kiểm chứng thật**, không chỉ lập checklist. Không re-run45 prompt như45 task xây mới, không viết lại module và không coi `READY_FOR_REVIEW`/`USER_APPROVED`/README/ma trận cũ là kết quả test hiện tại. Không hứa kiểm được mọi input/trạng thái có thể có; phải có inventory hữu hạn, coverage rõ và danh sách phần chưa kiểm.

## 2. Đọc đúng tài liệu và source hiện hành

Đọc trước khi chạy/sửa bất kỳ test harness nào:

- `AGENTS.md` và instructions trong thư mục liên quan; `git status`/`git diff`; các skill QA/domain/data/ML/API/security/browser thích hợp đang có.
- `docs/orchestration/PRODUCT_PLAN_V4.md`, `PROMPT_CATALOG_V4.md`, `PROMPT_BACKLOG_V4.json`, các tệp prompt1–45 ở `docs/orchestration/prompts/v4/`.
- `FEATURE_BACKLOG_V3.json/md` (206 mục gộp/30 nhóm), `DASHBOARD_OVERVIEW_SPEC_V4.md` (D01–D20), `ACCEPTANCE_MATRIX_V4.md`.
- Handover/results/progress của từng task thực có, đặc biệt `OVERVIEW-73`, `MOBILE-54`, `SAAS-70`, `CONNECT-71`, `LAKE-72`, `TENANT-69`, `AUDIT-67`, `OPS-39`.
- Code, tests, migrations, schemas/callers, runner/config/package/requirements hiện tại. Những mô tả factual cũ như “chưa có Auth/Mobile/Metric Engine” không thay thế kiểm nguồn mới; quy tắc kỹ thuật/bảo mật trong AGENTS vẫn phải giữ.
- Đọc hai prompt QA-46A/QA-46B **chỉ để biết định dạng chuyển giao và tránh trùng giai đoạn**, không kích hoạt nội dung thực thi của chúng.

Danh mục từng ghi372 pytest,137 Web unit,8 Mobile unit,420 paths/462 operations ở bàn giao Prompt45: **đây chỉ là mốc tham khảo lịch sử**, không hardcode expected count hoặc dùng số đó làm PASS mới. Phải khám phá lại source/runtime hiện hành và giải thích chênh lệch nếu có.

## 3. Quyền thao tác và các tiến trình phải bảo vệ

1. Được tự đọc source/tài liệu, kiểm thử và tạo/sửa/xóa dữ liệu QA, user/tenant/store/phiếu thử cần thiết để kiểm chức năng theo quyền người dùng đã cấp. Không hỏi lại từng CRUD thông thường. Ưu tiên data/scope do đội tạo, có journal/recovery, không phá dữ liệu chính để chứng minh nút xóa.
2. **TUYỆT ĐỐI KHÔNG DỪNG/KILL/RESTART/THAY CẤU HÌNH 9ROUTER tại `http://localhost:20128/`.** Không kill theo tên `node`/`python`/process tree rộng, không dọn hàng loạt cổng. Nếu gateway vốn lỗi, ghi trạng thái và kiểm phần độc lập, không can thiệp tiến trình.
3. Web bàn giao duy nhất `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`. Test servers/cổng tạm chỉ cho môi trường cô lập, ghi rõ bề mặt đó và không thay URL sản phẩm. Nếu cần restart Web/API cho setup, xác minh PID/cmdline/ownership và không chạm20128; không làm gián đoạn ứng dụng khác.
4. Kiểm DB integration phải có `TEST_DATABASE_URL` và guard thật, DB/schema test riêng/owned, migration target/path rõ. Không chạy destructive fixtures, downgrade, truncate, retention apply, restore hoặc global cleanup trên DB chính. Backup/restore/negative migrations chỉ trên môi trường test đã xác minh.
5. Bảo vệ admin gốc/mật khẩu, dữ liệu lịch sử, Bronze, Gold/model pointers, release ZIPs và cấu hình gateway. Không reset credential để tiện test; không push/commit/deploy hoặc đổi cấu hình toàn máy/coding agent.
6. Secret local đã được cho phép dùng khi cần trong process/config riêng được bảo vệ; không in/log/copy key/password/DSN/cookie/token/recovery code/raw HAR vào chat/source/evidence/frontend. Không lưu nguyên env/credential trong báo cáo.
7. Không phát sinh thanh toán/đơn mua/email/SMS/push tới người khác thật khi chưa có sandbox/đích test và ủy quyền phù hợp. Có thể test local logic/provider adapter/contract bằng fixture đúng phạm vi nhưng phải ghi rõ **simulated/local**, không gọi là provider live verified.
8. Không sửa logic ứng dụng, UI/CSS, permissions, thuật toán, DB schema hoặc business constants để làm kết quả xanh. Được bổ sung test/check script/harness nhỏ phục vụ đo và tái hiện, có review target/side effects. Lỗi phát hiện đưa vào findings/handoff cho hai prompt sau; không tự biến lượt test thành lượt sửa.

## 4. Tổ chức đội kiểm chứng

Lập đội bằng công cụ agent thực có. Vai trò logic:

| Vai trò | Trách nhiệm |
|---|---|
| Lead/Traceability | Kiểm45 task/206 mục/D01–D20, baseline, phân công/locks và kết luận không phóng đại |
| Backend/Contract QA | Schemas/routes/errors/permissions/BFF/migrations và API integration |
| Business/Data Oracle | Tiền/tồn/giá vốn/đơn/metrics/exports, fixtures và invariant độc lập |
| ML/AI QA | Forecast/evaluation/artifacts/RAG/tools/verification/quota/citations/privacy |
| Security/Isolation QA | Role/store/tenant/document/job/cache scopes, sessions/IDOR, quotas và redaction |
| Web/Mobile Integration QA | Functional browser journeys, shared contracts/offline/revocation/platform boundaries |
| Reliability/Release QA | Jobs/concurrency/retry, load/scan/build, backup/restore/release reproduction |

Không yêu cầu spawn7 agent cùng lúc khi môi trường chỉ có ít slots. Chia wave, tái sử dụng agent; ghi đúng các review thực hiện. Nếu subagent không khả dụng, thực hiện các vai trò lần lượt và ghi không có independent agent review. Không bịa đội/model/kết quả. Không cắt phạm vi chỉ vì task dài hoặc token tốn.

**Một writer cho một schema/scope/resource/control context.** Các lệnh test tạo schema/migrate/job/import/train/promote không chạy tranh cùng tài nguyên. Chỉ Lead hợp nhất báo cáo; agent con ghi thư mục riêng. Tab khác nhưng chung cookies hoặc account active tenant vẫn có thể tranh state: dùng user/context/scope độc lập, hoặc một Browser Captain chạy tuần tự. Không cho nhiều agent thao tác cùng browser/session rồi nhận lỗi do race không chủ đích.

## 5. Hồ sơ kiểm chứng mới, không trộn với QA-46

Tạo run ID có ngày/giờ không trùng. Lưu:

```text
docs/qa/VERIFY-45/<RUN_ID>/
  RUN_STATE.json
  TEAM_AND_LOCKS.md
  BASELINE_AND_SAFETY.md
  SCOPE_INVENTORY.json
  PROMPT_01_45_MATRIX.csv
  FEATURE_206_MATRIX.csv
  DASHBOARD_D01_D20_MATRIX.csv
  API_CONTRACT_MATRIX.csv
  TEST_PLAN.md
  TEST_EXECUTIONS.jsonl
  COMMAND_RESULTS.json
  TEST_DATA_LEDGER.csv
  GOLDEN_EXPECTATIONS.md
  BUSINESS_INVARIANTS.md
  FINDINGS.json
  FINDINGS.md
  EXTERNAL_AND_NATIVE_LIMITATIONS.md
  FINAL_VERIFICATION_REPORT.md
  QA46_HANDOFF.md
  evidence/
  agents/
```

File phải có nội dung quan sát/đo thật, không tạo placeholder để báo đủ đầu ra. Pointer `docs/qa/VERIFY-45/LATEST_RUN.json` ghi run ID/path/revision/status cả khi chưa hoàn thành, không tự đánh COMPLETE. Không tạo `docs/qa/QA-46/LATEST_RUN.json` hoặc phase1 findings giả: QA-46A/QA-46B người dùng chưa chạy.

Mỗi test/command có ID, source revision/fingerprint, môi trường, test target, start/end, expected/actual, exit code/result, evidence refs và fail/block reason. Giữ các bằng chứng cũ tách khỏi lần mới. Khi source đổi giữa lượt, ghi ảnh hưởng và chạy lại ca liên quan, không gộp results khác revision rồi nhận cùng một bản đã pass.

Lưu checkpoint và báo tiến độ sau từng wave/module; khi đang hoạt động không để người dùng thiếu thông tin quá khoảng60s. Test dài dùng session/poll và tiếp tục báo tiến độ, không chạy lệnh chặn hàng chục phút mà không theo dõi. Nếu context dài, tiếp tục từ IDs còn dở, không tự dừng khi mới test vài trang.

## 6. Kiểm bản chất từng chức năng, không chỉ sự tồn tại

Với **từng prompt01–45**, ghi ít nhất:

`prompt_number, task_code, requirement_ids, implementation_paths, exposed_routes, related_tests, prior_handover_status, implementation_status, current_verification_status, verification_mode, execution_ids, evidence_refs, gaps, follow_up`.

- `implementation_status`: `IMPLEMENTED`, `PARTIAL`, `MISSING`, `UNDETERMINED`.
- `current_verification_status`: `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN`, `NOT_APPLICABLE_WITH_REASON`.
- `verification_mode`: source review / executable unit / integration on real test DB / real local runtime / browser journey / provider sandbox / external live / emulator / physical device. Một capability có nhiều mode, không gom thành chữ PASS mất ngữ cảnh.

Kiểm code **có hành vi thật**: đúng request/schema/permission/transaction, UI gọi đúng BFF/API, dữ liệu được tính/truy vấn thật, error/empty/invalid/scope transitions có nghĩa. File/class/route tồn tại, trả HTTP200 hoặc hiển thị toast không chứng minh tính năng xong. Tìm placeholder/dead controls/hardcode/static fallback/empty adapter/always-ready status và claim không có evidence.

206 mục là các capability đã gom theo30 nhóm, không phải số bullet nguyên tử. Map đầy đủ cả206 ID và D01–D20, không đổi `audit_status_20261124` lịch sử. Không gọi206/206 là đạt nếu chỉ mọi ID đã được gán cho một task hoặc đọc một source file.

## 7. Ma trận tối thiểu cho cả45 prompt

Đây là điểm xuất phát; đọc acceptance thực của từng prompt và thêm ca cần thiết. Không thay toàn bộ việc thực thi bằng việc chép bảng này.

| Bước | Phần phải kiểm chứng lại | Bằng chứng tối thiểu / ranh giới |
|---|---|---|
| 01 BASE-40 | Status/source-of-truth, DB readiness, calibration-vs-test, contracts | Status đổi đúng khi thiếu cấu hình/schema/kết nối; không READY hardcode; factual docs không thay code |
| 02 OVERVIEW-55 | Shell, core dashboard nguồn thật, widget isolation/RBAC | Browser functional journey và data oracle; không AI generation thụ động khi mở trang |
| 03 METRIC-41 | Metric registry/version/filters/units/compare | Dashboard/report/AI cùng definition/scope/snapshot; independent totals/unique orders/null policy |
| 04 OVERVIEW-56 | Filter/URL state/so kỳ/drill-down/export | Period alignment/zero denominator, race/stale request, export cùng filter/version |
| 05 ORG-45 | Org/store/calendar/mapping/membership | A không xem B qua options/detail/export/AI; mapping chưa có không tự suy từ channel |
| 06 PRODUCT-57 | Category/variants/units/prices/import-export | Duplicate/cycle/overlap price/date policy, lịch sử sale bất biến |
| 07 IMPORT-43 | CSV/XLSX/sheet/mapping/preview/errors/commit | File thật, invalid/duplicate/conflict/retry, formula policy, whole-order atomicity |
| 08 SOURCE-44 | Source registry/REST connector/credential boundary | Actual local test source, cursor/SSRF/timeouts/validation; provider ngoại chưa có không giả live |
| 09 JOBS-58 | Schedule/queue/lease/retry/cancel/late arrivals | Checkpoint/replay không mất/trùng; schedule time và next-run có nghĩa, recovery khi worker lỗi |
| 10 LAKE-59 | Catalog/dictionary/lineage/snapshot/as-of/rollback | Đúng dataset/version/source; rollback và retention refs trong test scope, active snapshot an toàn |
| 11 QUALITY-42 | Profiles/contracts/freshness/rules/impact | Independent counts/rates/nulls, schema drift/freshness negative cases, fail gate không publish |
| 12 ANALYTICS-32 | BI/Pareto/ABCXYZ/price-volume/targets | Totals/detail reconcile, ngưỡng rõ, so kỳ tương đương và phân biệt contribution với causal |
| 13 REPORT-46 | Native XLSX/PDF/templates/history/jobs | Mở/parse file thật đủ hàng/cột, Decimal/formula injection, snapshot và ACL đúng |
| 14 DASH-47 | Layout/widget/save/share/reset | Persistence/owner/role/scope, không rò dữ liệu khi đổi tenant/role; stored config không là metric source |
| 15 FORECAST-33A | Multi-fold/category forecast/baselines | Refit/split/embargo/scaler leakage guards, per-fold metrics/artifacts, validation-only selection |
| 16 FORECAST-33B | Product/store/order targets và H14/H30 | Readiness theo target/horizon, missing/zero/stockout distinction, không kéo dài H7 bằng đổi nhãn |
| 17 MODEL-48 | Registry/actuals/drift/promote/rollback | Candidate/active tách, issue-time join, source/checksum/atomic pointer guards và holdout không dùng tuning |
| 18 ANOMALY-49 | Statistical/ML anomaly/evidence/feedback | Threshold/model eval có nhãn/fixture đúng mục tiêu, false alerts, data outage không là business drop |
| 19 ALERTS-36 | Inbox/dedupe/rules/tasks/lifecycle | Unread/ack/resolve khác nhau, assign/reopen/scope/concurrent/retry đúng |
| 20 ASSISTANT-35 | Conversation/tools/metric refs/numeric verification | Follow-up scope/ACL, numbers/citations grounded, invalid tool/schema/injection/abstain, no arbitrary SQL |
| 21 LLMOPS-60 | Prompt versions/eval/quota/cache/usage-cost | Version/scope keys, price+actual usage hoặc unknown; không tính max_tokens thành usage thật |
| 22 KNOWLEDGE-51 | Ingest/index/retrieve/doc ACL/citation/delete | Document version/page đúng, retrieval không vượt quyền, malicious text không thành tool instruction |
| 23 AGENT-61 | Multi-step run/tools/approval/cancel/budgets | Chặn write chưa duyệt, tool auth mỗi call, idempotency/cancel/audit không vượt scope |
| 24 SCENARIO-37 | What-if/baseline/assumptions/compare/share | Reproducible math/bounds/units, không ghi actual và không giả elasticity/causal effect |
| 25 DECISION-50 | Proposals/approval/outcomes | Immutable evidence/version, stale guard, actor/RBAC, approve retry không double action; outcome khác causal gain |
| 26 STOCK-28 | Ledger/stocktakes/transfers/reversal | Beginning+movements=ending; in-transit/nonnegative/policy/row-lock/replay và total conservation |
| 27 PURCHASE-29 | Suppliers/PO/partial receipts/cancel/returns | PO không tăng tồn; nhận hàng mới posting; quantities/cost/unit conversion/idempotency |
| 28 SALES-30 | New sales/confirm/stock issue/manual payments | Draft không xuất kho, commit+stock atomic, historical import không trừ lại, discounts/tax/rounding |
| 29 FINANCE-31 | Partial returns/refunds/costing/net/gross profit | Không overreturn/refund, restock/damage đúng, historical cost reversal, missing cost không=0 |
| 30 REPLENISH-34 | Quantity recommendation/budget/PO-transfer drafts | Lead time/safety stock/MOQ/inbound/reservation/forecast scope, thiếu data không bịa lượng, no auto-order |
| 31 CUSTOMER-38 | Customer/RFM/cohort/privacy/anonymous sales | IDs đúng nguồn, definitions/window/consent/retention và no PII-to-LLM |
| 32 MARKETING-62 | Campaign/coupon/discount/exposure/cost/report | Overlap/stacking/rounding/date constraints, before-during-after không tự là causal uplift |
| 33 RECOMMEND-63 | Basket/personalization/ranking/eval | Support-confidence-lift đúng, temporal top-k/cold-start/diversity; không fake CTR, basket không cần customer ID |
| 34 CAUSAL-64 | Experiment/exposure/effect estimators | Randomization/design assumptions/power/overlap/multiple-testing, simulated ground truth vs actual causal claims |
| 35 FORECAST-65 | Hierarchy/reconciliation/quantile/intermittent/ensemble/explanation | Sum coherence, quantile/coverage, comparable baseline/target, explanations không thành causal certainty |
| 36 SIMULATION-66 | Monte Carlo/risk/budget/optimization | Seeds/distributions/correlations/objective/feasibility, constraints không vi phạm, so simple policy |
| 37 AUDIT-67 | Central audit/privacy/encrypted backup/restore | Tamper test trên test data, redaction/access/retention; restore thật isolated và compare counts/hashes |
| 38 OPS-39 | Checks/CI config/release/load/logging/readiness | New local results, bounded measured load, safe release package; CI config không là remote live PASS |
| 39 IDENTITY-68 | Profile/recovery/OIDC/MFA/device/session | Tokens expiry/replay/enumeration/revocation/recovery rules; fixture tests tách external live |
| 40 TENANT-69 | Workspace/membership/isolation/quotas/portability | Cross-tenant API/UI/job/cache/document/export/AI; header/context spoof fail closed; namespace không là tenant |
| 41 SAAS-70 | Plans/entitlements/billing/brand/domain/retention | Quota/math/signed event idempotency; chưa payment provider không giả paid hoặc live charge |
| 42 CONNECT-71 | DB/POS/ERP adapters/CDC/replay/schema changes | Real local provider khi có; driver thiếu ghi BLOCKED; replay/watermark/reorder không mất/trùng |
| 43 LAKE-72 | Advanced table lifecycle/format/catalog/object-store | Actual infra có thì round-trip/schema/time travel/compaction/retention; no Docker/driver không suy từ local Parquet |
| 44 MOBILE-54 | Expo/native client/shared API/secure auth/offline/push | Unit/types/export/contract parity; Expo Web không native device; physical/emulator/push ghi bề mặt thật |
| 45 OVERVIEW-73 | Full-system linkage và D01–D20 | E2E chains và current acceptance traceability, KPI-to-detail/source alignment/role scopes; thiếu branch mapping hiển thị trung thực |

## 8. Khám phá phạm vi và thực thi các cổng kỹ thuật

### 8.1. Source/API/contracts

- Kiểm source tree/module registration thật; OpenAPI paths+methods+schemas hiện tại; route frontend/BFF allowlist và permission mappings. Ghi `NOT_IMPLEMENTED`/dead route/unreachable UI/stub nếu có, không coi file tồn tại là chức năng.
- API tests request schema/unknown fields/date/quantity/Decimal/bounds/Unicode/pagination/errors/version và content types; không stack trace/path/secret. Kiểm positive/negative/scope, không chỉ health200.
- Contract Web/Mobile/request headers/cache/cookie boundaries, login/revoke/session context, direct-URL/direct-API/IDOR tests đúng scope test. Không duyệt quá quyền vì test chạy admin.
- Migration graph/upgrade/downgrade được hỗ trợ và schema constraints kiểm trên target tạm. Count version/tables chỉ nhận dạng, không là đo chất lượng. Không downgrade DB chính.

### 8.2. Suite hiện có và checks mới có căn cứ

Đọc script/fixtures/guard trước chạy. Các lệnh tham khảo theo source lúc soạn:

```powershell
# Root project; full check dùng TEST_DATABASE_URL đã xác minh tách app DB
.\scripts\check.ps1 -EnvFile .env.auth.local

# Trong apps/web: runner hiện có, xem package.json trước chạy
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build

# Trong apps/mobile khi tồn tại và dependencies sẵn sàng
npm.cmd run test:unit
npm.cmd run typecheck
npm.cmd run export:web
npm.cmd run export:android
```

- Không chạy lặp vô ích mọi lệnh nếu `check.ps1` đã chạy chính các checks đó sau cùng source revision; chỉ bổ sung phần thiếu/ảnh hưởng. Kết quả `-UnitOnly` hoặc marker loại PG không là full integration acceptance.
- Build có thể ghi `.next` đang phục vụ3000: dùng bản sao source/output cách ly có cùng fingerprint và test config riêng khi cần, không đổi app semantics hoặc làm hỏng runtime đang dùng. Nêu rõ bản nào đã build/test.
- Nếu suite thiếu ca ở acceptance quan trọng, viết checks/tests meaningful để thử assumption/invariant/boundary, có assertion và output thật. Không tạo test mirror implementation chỉ để tăng count.
- Warnings/skips phải phân loại: obsolete/schema/unsafe/expected/provider-specific, không giấu warning hoặc tắt markers. Một test skip vì thiếu DB/provider là phần chưa kiểm tương ứng.
- Scripts `ops_security_scan.py`, `ops_load_baseline.py`, `ops_verify_release.py` hiện có chỉ chạy sau đọc `--help`/source/config/side effects. Không mặc định một scan tự viết là pentest hoặc một burst30 request là performance certification.

### 8.3. Browser functional journeys mức hệ thống

Mở Web thật tại3000, login test users, chọn scope và kiểm các hành trình quan trọng của từng nhóm chức năng; theo dõi console/network/persistence và file download. Dùng browser tools thực có, ưu tiên Anti nếu đang sẵn; ghi provider/context/visible/headless/viewport và thao tác thực tế.

Mở các route/module hợp lệ theo role và kiểm page loads/error/empty/basic actions, BFF/auth và data rendering. Nếu browser tools không có thì tiếp tục Backend/data/contracts và ghi browser NOT_RUN, không giả đã click. Không dùng curl/SQL thay UI rồi nhận hành trình browser PASS.

Đợt này **không thay thế** inventory từng nút, full visual review/hover/motion mọi tab của QA-46A. Ghi lỗi UI chức năng/biểu đồ/số liệu nhìn thấy ngay và danh sách trang đáng rà sâu để chuyển sau. Không tuyên bố UI toàn hệ thống đẹp/không lỗi chỉ vì một ảnh dashboard.

### 8.4. Mobile và integration ngoài

Kiểm source/shared contracts/unit/types/bundle/Expo Web theo công cụ thực có; native secure storage/biometric/push/offline trên thiết bị hoặc emulator cần môi trường thật. Có Android bundle không là đã chạy điện thoại. Ghi riêng `NOT_RUN_PHYSICAL_DEVICE`, `NOT_RUN_EMULATOR` hoặc provider unconfigured nếu đúng.

OIDC/SMTP/SMS/payment/push/DB drivers/Iceberg/MinIO/remote CI được tách: adapter+unit/contract+local provider/sandbox+live, phần nào chạy ghi phần đó. Có callback code hoặc compose file không chứng minh provider đã chạy. Không cài/provision dịch vụ ngoại, mua account, push repo hoặc charge tiền để tạo claim PASS.

## 9. Data oracle và business invariants độc lập

Chuẩn bị fixture/reference dataset có kết quả mong đợi trước test, source classification/seed/version/đơn vị rõ. Không tạo expected từ chính service đang bị test. UI và API cùng sai vẫn phải phát hiện được bằng reference math/SQL/Python độc lập và business contract.

Kiểm tối thiểu:

- Revenue/units/orders/AOV/discount/tax/returns/COGS/profit, rounding và null/zero policies; ngày/tháng/năm/múi giờ/năm nhuận; period comparison với previous=0 hoặc thiếu coverage.
- Order nhiều lines không làm số đơn tăng theo số dòng hoặc cộng distinct counts qua danh mục chồng lấn. Negative/zero qty/price đúng contract; historical facts bất biến khi sửa catalog price.
- Stock opening+receipts+returns+adjustments+transfers-sales=ending; available/reserved/inbound/in-transit không tính trùng, no-negative theo policy, transfer không tăng hàng sở hữu.
- Partial receipt/return/cancel/damage/refund và idempotency keys; concurrency/optimistic conflicts/transaction rollback; thiếu historical cost không=0 hoặc lấy current cost hồi tố.
- Gold publish/lineage/provenance/fingerprint và snapshot pin cho report/query; failed quality stage không thay active artifact, model stale thì UI/API guard đúng.
- Forecast H7/H14/H30 đúng target/scope/cutoff, refit/split/calibration/holdout/source guards; WAPE không accuracy, confidence band không probability business success.
- Tenant/store/role/owner/doc/tool/job/export/cache/mobile scopes; revoke/change role/switch tenant không lộ data cũ.
- LLM facts/citations/tool args đối chiếu metric refs, không arbitrary SQL/PII/secret, empty/error/timeout/abstain; persisted usage thật khác token cap.
- Marketing/recommender/causal/simulation có data availability và evaluation đúng; before-after khác causal effect, score khác probability, optimizer infeasible là trạng thái có nghĩa.

Có thể dùng fixture nhỏ A/B với kho/đơn/giá vốn và return/transfer để kiểm tiền/tồn, rồi đối chiếu một mẫu nguồn lớn đã publish. Đừng ép con số baseline cũ vào code/test khi dataset đã có version mới. Không đổi data tổng hợp thành REAL_DATA; thiếu doanh nghiệp thật không chặn kiểm chức năng kỹ thuật.

## 10. Mười hai hành trình tích hợp phải có ca thực thi

1. **Quyền→nguồn→dữ liệu:** tạo user/store/tenant test đúng quyền→import CSV/XLSX preview→sửa lỗi file→commit→job→quality→Gold→Metric Query→Web/Reports/AI cùng nguồn và bộ lọc.
2. **Kho–mua–bán–trả:** sản phẩm/giá/đơn vị→opening→PO approved→partial receipts→sale confirmed→stock issued→partial return/refund→transfer dispatch/transit/receive→stocktake/reversal→net/gross/cost/stock reconcile.
3. **Đồng bộ và late events:** actual local test source→cursor→job failure→retry/replay/late/reorder→reconciliation; không duplicate business facts hoặc tiến cursor trước durable commit.
4. **Model lifecycle:** đủ/thiếu data→train isolated→baseline/fold/eval→promote validated→new Gold khiến stale→rollback phù hợp; không promote canonical chỉ để làm bài test.
5. **Từ dự báo tới quyết định:** forecast quantity/revenue đúng scope→scenario→proposal→approve/reject có quyền→PO/transfer draft khi đủ input→execution/outcome; retry không tạo2 chứng từ và không tự đặt hàng ngoài.
6. **Conversational BI:** hỏi metric/report→follow-up đổi kỳ/tenant→tool refs/citation/numeric verification→quota/cache→provider timeout→abstain/recovery; dashboard không phát sinh LLM generation thụ động.
7. **RAG/Agent:** doc upload/index/version→ACL retrieval/citation→prompt injection in doc→tool plan/read→write preview/approve/cancel; delete/revoke doc không tiếp tục rò cache/context.
8. **Customer/marketing/experiments:** customer optional/sale/campaign→discount rule→RFM/cohort/basket→measurement/experiment→decision; quantities/money/exposure/causal limitations có căn cứ.
9. **Chia sẻ và export:** saved dashboard/report/scenario share→user được phép và bị cấm→download XLSX/PDF/CSV đủ rows/currency/period/snapshot; job run kiểm lại quyền, không chỉ toast success.
10. **Tenant/identity/SaaS:** membership/context switch/revoke→header/query spoof→quota/entitlement→billing adapter sandbox/signed replay→portability/retention dry-run; không giả live charge/email/domain deployment.
11. **Khôi phục và vận hành:** test backup→restore isolated→source/Gold/model consistency→release verify/load bounded/readiness/log redaction→dependency outage simulated scoped→recovery, không dừng9router.
12. **Web/Mobile parity:** cùng account/scope/metric version/snapshot→Web vs mobile bundle/contract→offline cache/revoke/switch tenant/deep link/device scopes; native/provider chưa chạy giữ limitation rõ.

Tách test substeps có ID và expected/actual/side effects. Nếu một bước blocked, kiểm phần trước/sau bằng fixture riêng khi có thể và ghi đó không phải một chain end-to-end đã thông suốt. Không biến chuỗi chỉ đọc API readiness thành đã thực hiện nghiệp vụ.

## 11. Negative cases, reliability và bảo vệ môi trường

- Test inputs trống/invalid/Unicode dài/bounds/rounding/date/channel/store unknown/schema drift, double submit, stale version, same idempotency key nội dung khác, response lost rồi retry, expired session/revoked role, cross-tenant IDs và deny scopes.
- Fault injection chỉ trong unit/integration context hoặc browser route interception/scoped test service; ghi rõ simulated outage và tháo hooks sau test. Không kill9router/PostgreSQL/canonical services để tạo lỗi.
- Test jobs/races/load có tài nguyên riêng, lượng request/duration giới hạn theo môi trường, stop criteria và monitoring. Không dùng “token không giới hạn” để spam API trả phí hoặc làm DoS app.
- Xác định timing/persistence/memory/caching stale contracts, không sửa timeout thành cực lớn để che lỗi. Nếu request chậm, đo/tái hiện/phân loại, không tự patch BFF trong đợt test.
- Không xóa evidence/rejected/history/audit để cleanup. Dọn records QA khi phù hợp hoặc giữ phục vụ repro có ledger; durable audit/posted documents dùng reversal/retention đúng policy, không bypass DB invariants.
- Nếu phát hiện P0 đang gây mất/lộ dữ liệu, dừng phần thao tác ghi liên quan, bảo toàn evidence, tiếp tục phần read-only an toàn và báo rõ; không tự sửa ứng dụng rồi làm mất baseline hoặc can thiệp9router.

## 12. Findings, coverage và tiêu chí kết luận

Ghi issue ngay khi phát hiện: `V45-0001...`, task/prompt+feature/D-block IDs, category/severity, source revision, role/scope/data preconditions, steps/command, expected+oracle, actual, evidence, reproduction frequency, root-cause hypothesis được phân biệt với sự thật, impact/acceptance và đề xuất nhóm xử lý. Không cần có giải pháp chắc chắn mới được ghi lỗi.

**Tách hai câu hỏi:**

- Kiểm chứng đã bao phủ những gì? Báo45 task/206 mục/D01–D20/API methods/workflows/role/platform mà đã đọc/test, còn chưa kiểm/block.
- Hệ thống đạt những gì? Báo số phần PASS/FAIL/BLOCKED/NOT_RUN theo mode, không cộng mock/unit pass thành live/provider/native pass và không lấy nhiều pass bù missing feature.

`READY_FOR_REVIEW` cũ là đầu vào chứ không kết luận của run này. Mục thiếu external data/provider không tự thành N/A cho đẹp; nêu local acceptance đạt đến đâu và điều kiện ngoài chưa đủ. Điện thoại vật lý chưa chạy thì không nói Mobile hoàn tất kiểm nghiệm.

Các mức kết luận:

- **`VERIFICATION_COMPLETE_WITH_FINDINGS`**: đã thực hiện phạm vi kiểm tổng thể và có findings/limitations rõ; không đồng nghĩa toàn hệ thống PASS.
- **`LOCAL_ACCEPTANCE_PASSED_WITH_DECLARED_EXTERNAL_GAPS`**: chỉ khi các gate local thực chạy và đạt; external/native/data gaps còn ghi riêng, không quảng cáo full production readiness.
- **`PARTIAL_VERIFICATION`**: vẫn còn phần scope bắt buộc chưa chạy do browser/data/tool/provider/nguồn thay đổi, liệt kê chính xác.
- **`FAILED_CORE_INVARIANTS`**: chức năng cốt lõi, money/stock/security/source integrity thất bại; giao hồ sơ tái hiện, không giấu bằng tổng pass count.

Không tự `USER_APPROVED`, không gán “đã hoàn hảo”, “test100% mọi tình huống”, “AI đúng100%” hoặc “đủ45 prompt nên hệ thống hết lỗi”.

## 13. Chuyển giao cho hai prompt sau và dừng

`FINAL_VERIFICATION_REPORT.md` phải trả lời:

1. Từng prompt01–45 thực sự có gì, kiểm mới gì, thiếu gì và evidence ở đâu.
2. Coverage45/206/D20, API/roles/platform/12chains và các gate mới; local vs simulated/provider/native phân biệt.
3. Functional/business/data/security/reliability/ML/AI/UI-smoke findings và mức độ nghiêm trọng; bugs có repro và expected độc lập.
4. Test commands/output counts/warnings/skips/revision/cwd/exit, ảnh/exports/log đã scrub; không kể lại kết quả cũ như vừa chạy.
5. Test data/cleanup/backup state, app ports/admin/source/Gold/model/process được bảo vệ, blockers và limitations.
6. Đề xuất vùng cần QA-46A bấm/xem kỹ và danh sách issue để QA-46B sửa sau; chưa tự chạy hai prompt đó.

`QA46_HANDOFF.md` gồm đường dẫn run này, baseline/fixtures có thể tái dùng, V45 findings/repro/oracles/evidence, cases blocked/not run, trang/role/state ưu tiên audit và known environment constraints. Khi QA-46A chạy sau, nó đọc handoff này, xác minh lại hiện trạng rồi tạo findings QA46 có `origin_issue_refs` tới V45; không làm mất số liệu/evidence gốc. QA-46B đọc gói findings đã hợp nhất qua phase1, không được coi report VERIFY-45 là đã hoàn tất audit từng control.

Tạo `docs/orchestration/progress/VERIFY-45.md`, handover/evidence tương ứng và cập nhật PROJECT_STATUS/TASK_BOARD/PROGRESS_SUMMARY **bằng kết quả mới**. Không tick QA-46A/B đã chạy, không đè trạng thái lịch sử task1–45 để làm sai provenance.

**Dừng sau kiểm thử và bàn giao hồ sơ.** Không tự sửa app, không tự chạy QA-46A/QA-46B, không push/deploy. Trả lời tiếng Việt ngắn gọn: kết quả thật, links report/matrices/findings/handoff, checks đã/chưa chạy và hướng dẫn người dùng gửi QA-46A tiếp theo. Giữ9router20128 nguyên trạng.
