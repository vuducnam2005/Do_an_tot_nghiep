# RELEASE-26 Progress Log — Kiểm tra cài lại và đóng gói bản nộp đồ án

> **Workspace:** `D:\luufilecode\DoAnTotNghiep`
> **Start Timestamp:** `2026-11-24T14:19+07:00`
> **Canonical Baseline (`M0`):**
> - Web `http://127.0.0.1:3000/login` -> `200 OK`; FastAPI `http://127.0.0.1:8000/health` -> `200 OK`
> - DB namespaces: `student_retail_v2_1` (`41.136` đơn, `4.618.756.400 VND`, tồn `4.039`) & `default_retail` (`1.800` đơn, `667.340.000 VND`, tồn `8.537`); `admin` giữ nguyên từ QA-25 (`must_change_password=false`)
> - Hashes: `retail_student_pack_v2_1.zip = 40a4c19ceda603f66101c4134417bc942c218d57f2b40216eee9bb9acc7543e2`; `published_gold_manifest = 5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`; `active_model.json = 6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`

---

## Milestone Checklist

- [x] **M0 — Chốt baseline, danh sách allowlist/exclusions & đọc source scripts/CLIs**
- [x] **M1 — Đối chiếu CLI `--help`, sửa các lệnh tái lập & liên kết tuyệt đối trong docs/README**
- [x] **M2 — Tạo bản sao nguồn sạch (`tmp/release26/source_clean`) và cài mới độc lập Python `.venv` + `npm ci`**
- [x] **M3 — Tái lập hoàn chỉnh DB/admin/dữ liệu v2.1/Gold/forecast & Web/API trên cổng và DB/schema cô lập**
- [x] **M4 — Đóng gói 2 file ZIP vào `dist/retail-decision-ai-submission/`, quét nội dung & kiểm tra từ bản giải nén**
- [x] **M5 — Gate thực thi trên bản giải nén cuối, đối chiếu bảo toàn M0 vs M5 & dọn dẹp tài nguyên thử**
- [x] **M6 — Hoàn thiện Release Notes, Checklist trước trình bày, Handover & JSON Evidence**

---

## M0 — Allowlist / Exclusions Đã Chốt Từ Cây Thực Tế (2026-11-24)

- **Đã kiểm tra:**
  - `git status --short` (`HEAD UNBORN`), tool versions (`Python 3.12.6`, `Node v24.15.0`, `npm 12.2.0`), health `3000/8000`, DB counters & hashes.
  - Kích thước các cây tệp: `.agents` (`4,75 MiB`), `.ai` (`33,7 KiB`), `docs/orchestration` (`51,1 MiB`, trong đó `evidence/` chiếm `50,0 MiB`), `services/api/app` (`1,8 MiB`), `apps/web/src` (`751,8 KiB`).
- **Quyết định gói nguồn sạch (`retail-decision-ai-source.zip`):**
  - **Bao gồm (allowlist):** `.editorconfig`, `.env.example`, `.gitignore`, `.github/`, `AGENTS.md`, `DESIGN.md`, `README.md`, `infra/compose.postgres.yml`, `scripts/` (chỉ source scripts sạch, không `__pycache__`), `services/api/` (`app/`, `migrations/`, `tests/`, `alembic.ini`, `pytest.ini`, `requirements.txt`, `requirements-ai.txt`), `apps/web/` (`public/`, `src/`, `tests/`, `.gitignore`, `AGENTS.md`, `components.json`, `eslint.config.mjs`, `next.config.ts`, `package.json`, `package-lock.json`, `README.md`, `tsconfig.json`), `data/demo_sales.csv`, `data/README.md`, `data/sources/README.md`, và tài liệu cốt lõi `docs/` (`docs/*.md`, `docs/acceptance/`, `docs/brand/`, `docs/tools/`).
  - **Loại trừ (exclusions):** mọi `.env*` trừ `.env.example`, `.git/`, `.venv/`, `node_modules/`, `.next/`, `.next-*/`, `out/`, `build/`, `dist/`, `tmp/`, `temp/`, `graphify-out/`, `.playwright*`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, `tsconfig.tsbuildinfo`, `next-env.d.ts`, `*.log`, `*.pem`, `*.key`, `*.secret`, `data/lake/`, `data/metadata/`, `data/quality/`, `data/models/`, `data/sources/retail_student_pack_v2_1*`, `data/sources/benchmark_retail_120d.csv`, `.agents/` (`4,75 MiB` skill packs bên thứ 3), `.ai/`, `docs/orchestration/` (`51,1 MiB` lịch sử điều phối/evidence/ảnh chụp thử).
- **Quyết định gói dữ liệu tách riêng (`retail-student-data-v2_1.zip`):**
  - Đóng gói tách biệt bản `retail_student_pack_v2_1` đã kiểm chứng (`95` mục nội dung kèm `manifest.json`, `SHA256SUMS.txt`, `expected_results.json`, `generate_dataset.py`, `27` phần `sales/`, `products_master.csv`, `inventory_snapshot.csv`, kèm ghi chú rõ `qa_fixtures/`, `research/`, `scenarios/` không thuộc danh sách `import_sequence` `29` tệp canonical). Không chứa dump DB hay thông tin tài khoản.


---

## M1 — Đối Chiếu CLI Thật & Chuẩn Hóa Tài Liệu (2026-11-24)

- Kiểm `--help` thực tế các CLI trong repo (`generate_student_retail.py`, `app.ml.cli train`, `app.modules.auth.cli create-admin`, `app.data_pipeline.cli run`, `configure-auth-db.py`): phát hiện 5 điểm lệch trong `docs/acceptance/REPRODUCE.md`, `README.md` và `docs/AUTHENTICATION.md`:
  1. `..\.venv\Scripts\python.exe` sau `Push-Location services/api` -> venv nằm tại `services/api/.venv` (`.\.venv\Scripts\python.exe`).
  2. `generate_student_retail.py --out-dir` -> flag thực tế là `--output` và `--seed`.
  3. `app.ml.cli train --active-snapshot` bắt buộc `--models-dir` tường minh.
  4. `create-admin` có tính idempotent, không ghi đè mật khẩu user đã có (đổi mật khẩu đi qua `/change-password` hoặc `/settings`).
  5. Alembic/CLI không tự đọc `.env.auth.local`; bổ sung helper [scripts/run-with-env.py](../../../scripts/run-with-env.py) nạp env sạch không dùng `eval`/`shell=True` và không in secret.
- Chuyển các link `file:///d:/luufilecode/DoAnTotNghiep/...` sang relative path trong [README.md](../../../README.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [AI_ROADMAP.md](../../AI_ROADMAP.md), [SKILLS_REGISTRY.md](../../SKILLS_REGISTRY.md), [REPRODUCE.md](../../acceptance/REPRODUCE.md) và [AUTHENTICATION.md](../../AUTHENTICATION.md).
- Bổ sung [scripts/package_release.py](../../../scripts/package_release.py) và `4/4` unit test PASS tại [services/api/tests/test_release_packaging.py](../../../services/api/tests/test_release_packaging.py).

## M2 — Tạo Bản Sao Nguồn Sạch & Cài Mới Độc Lập (2026-11-24)

- Thực thi `scripts/package_release.py --stage-only tmp/release26/source_clean`: đóng staging sạch gồm **`324` tệp (`3.371.342` bytes)**, không `.env*` trừ `.env.example`, không `.venv`/`node_modules`/`.next`/`data/lake`/`docs/orchestration`.
- Khi quét secret lần đầu, scanner phát hiện `docs/ENVIRONMENT_AUDIT.md` chứa chuỗi cục bộ trùng với thành phần credential local; đã loại trừ `docs/ENVIRONMENT_AUDIT.md` khỏi allowlist đóng gói mà không thay đổi cấu hình máy người dùng, đồng thời giữ quét `100%` sạch.
- Cài mới hoàn toàn từ bản sao sạch (`Python 3.12.6`, `Node v24.15.0`, `npm 12.2.0`):
  - `python -m venv tmp/release26/source_clean/services/api/.venv` (`rc=0`)
  - `pip install -r services/api/requirements.txt -r services/api/requirements-ai.txt` (`rc=0`)
  - `npm.cmd ci` tại `tmp/release26/source_clean/apps/web` (`rc=0`, **`399 packages` trong `27s`, `0 vulnerabilities`**)

## M3 — Tái Lập Hoàn Chỉnh Từ Bản Sao Sạch Trên Môi Trường Cô Lập (2026-11-24)

- Khởi chạy trên schema PostgreSQL cô lập `auth_test_ee7b2496a1c729d3` (trong `TEST_DATABASE_URL`), toàn bộ path `LAKEHOUSE_DIR`/`METADATA_DIR`/`QUALITY_DIR`/`FORECAST_MODELS_DIR` nằm trong `tmp/release26/source_clean`, cổng tạm `18026`/`13026` (`tmp/release26/m3_results.json`):
  1. `run-with-env.py ... -m alembic upgrade head` (`PASS`) và `create-admin --username rel26_admin` (`CREATED` lần 1, `EXISTS` idempotent lần 2).
  2. `generate_student_retail.py --output data/sources/retail_student_pack_v2_1 --seed 42`: tái tạo trùng từng byte (`zip_sha256 = 40a4c19ceda603f66101c4134417bc942c218d57f2b40216eee9bb9acc7543e2`).
  3. `import_pack_to_namespace.py`: nhập đúng `29/29` tệp chuẩn (loại `qa_fixtures/`, `research/`, `scenarios/`) vào `student_retail_v2_1` trong schema cô lập -> `/api/v1/dashboard/summary` trả đúng `41.136` đơn và `4.618.756.400 VND`.
  4. `run-with-env.py ... -m app.ml.cli train --active-snapshot --models-dir data/models/student_retail_v2_1 --seed 42`: run `model_ridge_20261124_074003_331165_a29b01` tái lập chính xác `total_forecast_revenue = 44.407.062 VND`, `CALIBRATED`, Ridge MAE `829.812,96` / WAPE `12,04%`, Moving Average MAE `793.139,94` / WAPE `11,50%`, coverage `0,8571`. (Đồng thời hiệu chỉnh 3 số RMSE baseline còn lệch ở bảng trong `docs/acceptance/RESEARCH_LIMITATIONS.md`).
  5. BFF/API smoke: `login (must_change_password=true) -> 403 -> change-password -> 200 -> dashboard -> forecast -> CSV export (120 rows = 4.618.756.400 VND) -> logout -> 401`, AI `NOT_CONFIGURED` khi thiếu key và `200 OK` (`45` ký tự) với key cục bộ tạm. Schema & `.env.release26.local` đã dọn sạch.

## M4–M5 — Đóng Gói 2 ZIP, Quét Nội Dung & Chạy Full Gate Từ Bản Giải Nén Cuối (2026-11-24)

1. **Đóng gói (`scripts/package_release.py` -> `dist/retail-decision-ai-submission/`):**
   - `retail-decision-ai-source.zip`: `987.799` bytes (`325` tệp, `3.374.039` bytes trước nén), SHA-256 `5d21225794ab1f0f28a473f4e02b0c42ae50fee5c1173573761ecb342f30d938`.
   - `retail-student-data-v2_1.zip`: `2.452.878` bytes (`101` tệp, `100/100` `SHA256SUMS.txt` verified, `29` tệp canonical + `qa_fixtures/`, `scenarios/`, `research/`), SHA-256 `01122ef89ca0839b21c9c1e3564dcd94e4a1c675cb9bc819d700ed3a8ebceb6c`.
   - Cùng `START_HERE.md`, `RELEASE_NOTES.md`, `PRE_DEFENSE_CHECKLIST.md`, `RELEASE_MANIFEST.json` và `SHA256SUMS.txt`.
2. **Kiểm tra giải nén (`tmp/release26/verify_extract/`):**
   - `5/5` file khớp `SHA256SUMS.txt`, `0` path traversal / symlink / trùng tên / secret leaks sau giải nén.
   - Chạy cài mới `.venv` + `npm ci` + `.\scripts\check.ps1 -EnvFile .env.verify.local` (`TEST_DATABASE_URL`) trực tiếp từ bản giải nén ZIP cuối: **`207 pytest passed` (`115,15s`, 0 fail/skip), `44 Web unit passed`, ESLint `0`, TypeScript `0`, `next build` `18/18 routes`**; khởi chạy thử `:18027/health` (`200`) & `:13027/login` (`200`) trên schema tạm rồi dọn sạch.
3. **Bảo toàn Canonical (`M0` vs `M5`):** `3000/8000` hoạt động bình thường (`200`), DB `student_retail_v2_1` (`41.136` đơn / `4.618.756.400 VND` / `4.039` tồn), `default_retail` (`1.800` đơn / `667.340.000 VND` / `8.537` tồn), `admin` và các SHA-256 manifest/pointer giữ nguyên 100%; đã dọn sạch `tmp/release26/`.

## M6 — Hoàn Thiện Hồ Sơ Bản Nộp & Bàn Giao (2026-11-24)

- Tạo [handovers/RELEASE-26.md](../handovers/RELEASE-26.md), [evidence/RELEASE_26_RESULTS.json](../evidence/RELEASE_26_RESULTS.json), cập nhật [PROJECT_STATUS.md](../../PROJECT_STATUS.md), [CURRENT_STATE.md](../CURRENT_STATE.md), [TASK_BOARD.md](../TASK_BOARD.md), [PROGRESS_SUMMARY.md](../PROGRESS_SUMMARY.md).
- Trạng thái: **`READY_FOR_REVIEW`** (không tự gán `USER_APPROVED`, không commit/push/deploy).
