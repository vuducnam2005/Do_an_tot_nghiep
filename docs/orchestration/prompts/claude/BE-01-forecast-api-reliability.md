# BE-01 — Khôi phục độ tin cậy Forecast API và kiểm thử độc lập

## A. Task Metadata

- Task ID: BE-01; Assigned Agent: **Claude Code**; Priority: P0.
- Created: 2026-11-22 (Asia/Saigon); Status: CONTRACT_REVIEWED, **chưa được giao/chưa triển khai**.
- Dependencies: GOV-01 phần baseline/ownership. Workspace gốc `D:/luufilecode/DoAnTotNghiep`, branch main, HEAD UNBORN tại audit.
- Target branch đề xuất sau baseline commit: `codex/be-01-forecast-api`; worktree chưa tạo. Không dùng HEAD giả hoặc tự commit toàn workspace.
- Base evidence: `docs/orchestration/evidence/FINAL_SOURCE_SNAPSHOT.json`. Nếu file đã đổi, tái hiện lại trước khi sửa.

## B. Business Context

Người quản lý cần biết dự báo có sẵn hay chưa, và nhận thông báo an toàn khi dữ liệu/model không sẵn sàng. Cùng mã nguồn phải kiểm thử được trên máy mới/CI, thay vì chỉ chạy xanh khi máy tác giả có cache model. Task này sửa behavior đã tồn tại, không phát triển bài toán AI mới.

## C. Current System Context

Đọc `AGENTS.md`, `docs/orchestration/CURRENT_STATE.md`, `API_CONTRACTS.md`, `SOURCE_OF_TRUTH.md`, `services/api/app/core/{config,errors}.py`, `app/main.py`, toàn bộ `app/ml/repository.py`, `artifacts.py`, `dataset.py`, `schemas.py`, `router.py`, `forecast.py`, và `tests/test_phase04_forecasting.py`. Đọc caller CLI và frontend `apps/web/src/lib/api/client.ts`, `src/types/forecasting.ts` để bảo toàn consumer.

Skills phù hợp (đọc file thật, không giả định đã auto-load): `.agents/skills/ponytail/SKILL.md`, `retail-api-development/SKILL.md`, `retail-quality-assurance/SKILL.md`, `retail-forecast-validation/SKILL.md` dưới `.agents/skills/`. Workflow: `.ai/workflows/bug-fix.md`, `api-change.md`, `code-review.md`.

Bằng chứng audit: local 24 tests pass khi có cache; test `test_fastapi_forecast_endpoints` fail 404 thay 200 khi model dir trống. `repository.py` gọi `self.settings.repo_root` trong khi Settings không có trường đó. Invalid evaluation schema làm client nhận lại validation input qua `str(err)`.

## D. Objective

Forecast API xử lý đúng trạng thái không model, thiếu/hỏng cache/nguồn/artifact; không lộ chi tiết nội bộ; tests tạo fixtures riêng và không phụ thuộc `data/models` có sẵn.

## E. In Scope

Sửa forecast repository và helper artifact nếu cần; regression tests cho API error/read paths; tests hermetic dùng `tmp_path` và dependency override. Đọc success contract hiện tại, giữ schema đã có.

## F. Out of Scope

Không sửa split/baseline/training/evaluation/interval, không đổi success schema, không thêm endpoint/auth/database/Gemini/dependency. Không sửa Web App, pipeline Gold, benchmark, docs trạng thái chung hoặc rules/skills. Các lỗi phương pháp là ML-01, không được che bằng cờ RELEASED.

## G. Implementation Requirements

1. Tái hiện lỗi trên source hiện tại trước sửa. Không xóa router/import để bỏ tính năng. Giữ sửa tối thiểu trong lớp đọc forecast.
2. Loại bỏ truy cập Settings attribute không tồn tại. Khi cần inference, nguồn phải phù hợp metadata/model; không âm thầm lấy benchmark khác khi nguồn không khả dụng. Nếu chưa giải quyết được provenance với schema hiện tại, trả unavailable an toàn thay vì bịa kết quả.
3. Missing model/report và malformed report là các trường hợp riêng. Không đưa `str(err)`, Pydantic input values, absolute path, stack trace vào API message/details.
4. Cache forecast chỉ được phục vụ khi thuộc đúng model đã active và metadata tương ứng. Kiểm tra model id/horizon/classification và integrity có thể xác minh trong cấu trúc hiện tại; cache cũ, pointer mất/hỏng hoặc checksum mismatch không được vẫn trả forecast như hợp lệ.
5. Chỉ inference/read trong HTTP; không train, auto-release hoặc ghi đè active artifact. File lỗi không bị xóa âm thầm. Không biến mọi lỗi thành empty 200.
6. Tests thành công tự tạo artifact/cache trong temp dir hoặc dùng test double ở boundary rõ ràng; no-model thật được assert 404/status phù hợp. Không sửa test bằng skip hoặc giảm assert; giữ schema/quantitative checks.

## H. Data & API Contract

Nguồn chuẩn: `docs/orchestration/API_CONTRACTS.md` và `evidence/OPENAPI_SNAPSHOT.json` đối chiếu schema runtime. GET `/api/v1/forecast/{status,latest,models,evaluation}`, không input body/query mới.

- `/status`: 200 schema hiện có; chưa model = NOT_TRAINED; readiness từ nguồn hiện tại, không giả READY.
- Không model/report: forecast/report/comparison 404 `HTTP_ERROR`, message tiếng Việt cố định.
- Report JSON/schema hỏng: 500 `HTTP_ERROR`, message an toàn, không echo lỗi thô.
- Thiếu nguồn inference hoặc model/cache không nhất quán: 503 theo error envelope, `DATA_SOURCE_UNAVAILABLE` cho thiếu nguồn. Đối chiếu contract trước chọn mã khác.
- Success: giữ nguyên toàn bộ field/type/name; WAPE vẫn ratio. Không FX, không đổi currency/data_classification, không gắn giá trị giả.

Nếu thay schema là điều kiện bắt buộc, ghi proposal và dừng phần phụ thuộc để Codex review; không tự thay consumer.

## I. File Ownership

**Có thể sửa:** `services/api/app/ml/repository.py`, `services/api/app/ml/artifacts.py` khi root cause cần, `services/api/tests/test_phase04_forecasting.py`, có thể thêm `services/api/tests/test_forecast_repository.py`; báo cáo `docs/orchestration/handovers/BE-01.md`.

**Chỉ đọc:** core config/errors, schemas/router, dataset/features/split/training/models/evaluation/forecast, toàn bộ frontend. Không sửa AGENTS, manifests/lockfiles, `.env*`, data hoặc docs chung. Mở rộng allowlist phải đưa lý do về Codex trước thực hiện.

Antigravity FE-01 chỉ sửa Dashboard/chart/table/formatter; không được sửa file họ sở hữu. Không chạy build `.next` cùng lúc trong một checkout.

## J. Quality Requirements

KISS/YAGNI; một FastAPI, validation ở boundary, error envelope thống nhất; không dependency mới; không log dữ liệu nhạy cảm. Không claim model accuracy/zero leakage vì task này không sửa phương pháp. Joblib chỉ load artifact local đáng tin; checksum là integrity, không phải xác thực nguồn.

## K. Testing

Trong `services/api`, dùng `.\.venv\Scripts\python.exe -m pytest -v` sau lần sửa cuối. Thêm regression đủ các nhánh: no model, success fixture, missing source/no-cache, malformed JSON/schema chứa sentinel riêng tư, checksum/pointer/cache mismatch. Assert response không chứa sentinel/path/input/trace.

Chạy test forecast với default model path được override sang thư mục tạm rỗng; kết quả suite phải độc lập `data/models`. Không publish model thật để làm test pass. Các unit fixtures train nhỏ offline nếu cần phải ghi `tmp_path`, không gọi network.

Kiểm tra `/health`, dashboard, analytics và forecast bằng TestClient hoặc server local; OpenAPI success schema không drift. Chạy root `scripts/check.ps1` khi phù hợp, hoặc báo riêng pytest và Frontend lint/typecheck/build; nếu có lỗi sẵn có ngoài scope ghi rõ, không sửa rộng.

## L. Definition of Done

- [ ] Các lỗi đã tái hiện không còn; no-model/unavailable có status + envelope đúng.
- [ ] Success responses giữ schema và consumer hiện hành.
- [ ] Không có raw error/Pydantic input/path lộ ra client.
- [ ] Test có fixture độc lập, suite pass cả khi không có model cache cá nhân; không skip.
- [ ] Không thay dữ liệu/model đang dùng; không sửa ngoài allowlist.
- [ ] Handover có lệnh/output sau lần sửa cuối, diff/file list và giới hạn ML-01 còn tồn tại.

## M. Handover Format

Tạo `docs/orchestration/handovers/BE-01.md`: Summary, base snapshot/commit, Files changed, Commit/hash nếu có, Commands + cwd + exit codes, Tests pass/fail/skip, schema diff, lỗi gốc trước/sau, Known issues, Breaking changes, Questions/blockers. Không ghi Done cho toàn Phase04. Trả patch/file list cho untracked nếu chưa có Git baseline.

## N. Prohibited Actions

Không push/merge/deploy, không reset/clean, không xóa dữ liệu, không thay global config/model gateway, không cài key/billing/hook, không gọi Gemini trả phí, không thêm dữ liệu giả để che lỗi, không commit `.joblib`/cache/secrets. Sau bàn giao dừng để Codex review và người dùng quyết định tích hợp.
