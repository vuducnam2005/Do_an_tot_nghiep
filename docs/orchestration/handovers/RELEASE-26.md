# Handover — RELEASE-26 (Kiểm tra cài lại và đóng gói bản nộp đồ án)

> **Task:** `RELEASE-26` | **Ngày:** `2026-11-24` | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Workspace:** `D:\luufilecode\DoAnTotNghiep` | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Sản Phẩm Bàn Giao Tại `dist/retail-decision-ai-submission/`

| Tệp bàn giao | Kích thước (bytes) | SHA-256 | Mô tả |
|---|---:|---|---|
| `retail-decision-ai-source.zip` | `987.799` | `5d21225794ab1f0f28a473f4e02b0c42ae50fee5c1173573761ecb342f30d938` | Mã nguồn sạch (`325` tệp, `3.374.039` bytes trước nén): `services/api`, `apps/web`, `scripts/`, `infra/compose.postgres.yml`, `.env.example`, lockfile `package-lock.json`, `requirements*.txt`, `docs/*.md`, `docs/acceptance/*`, `README.md`, `AGENTS.md`, `DESIGN.md` |
| `retail-student-data-v2_1.zip` | `2.452.878` | `01122ef89ca0839b21c9c1e3564dcd94e4a1c675cb9bc819d700ed3a8ebceb6c` | Bộ dữ liệu tổng hợp `student_retail_v2_1` (`101` tệp, `100/100` `SHA256SUMS.txt` khớp, `DEMO_SYNTHETIC_DATA`): `29` tệp canonical nhập app + `qa_fixtures/`/`research/`/`scenarios/` |
| `START_HERE.md` | `2.644` | `ccc26b367c6079868ce1dd3fe56f19b3be6cd71a6f8d94c9f38620581e487a89` | Hướng dẫn bắt đầu nhanh và yêu cầu môi trường |
| `RELEASE_NOTES.md` | `3.490` | `324ba006b08ec62f05d64a07f67b88a9968bd454d8b87affc5d6271c77df10c7` | Ghi chú phát hành, phạm vi bao gồm/loại trừ và kết quả kiểm chứng |
| `PRE_DEFENSE_CHECKLIST.md` | `2.687` | `0d8179910cdc5052a247820674a63d06df6403e1d9185a4b3dd905ce902a3802` | Checklist kiểm tra 5–10 phút trước buổi bảo vệ |
| `RELEASE_MANIFEST.json` & `SHA256SUMS.txt` | — | — | Bảng kiểm định phiên bản, mô tả, loại trừ và checksum không tự tham chiếu |

---

## 2. Lệnh & Tài Liệu Đã Sửa (M1)

1. Bổ sung [scripts/run-with-env.py](../../../scripts/run-with-env.py): nạp biến môi trường từ `--env-file` an toàn (`dotenv_values`, ưu tiên env process cha, không `eval`, không `shell=True`, không in secret).
2. Bổ sung [scripts/package_release.py](../../../scripts/package_release.py) và `4` test tại [services/api/tests/test_release_packaging.py](../../../services/api/tests/test_release_packaging.py).
3. Sửa [docs/acceptance/REPRODUCE.md](../../acceptance/REPRODUCE.md), [README.md](../../../README.md) và [docs/AUTHENTICATION.md](../../AUTHENTICATION.md): sửa đường dẫn venv sau `Push-Location services/api`, `--output` thay `--out-dir`, `--models-dir` bắt buộc với `--active-snapshot`, làm rõ `create-admin` idempotent, và thay mọi link tuyệt đối `file:///d:/luufilecode/DoAnTotNghiep/...` sang relative path trong [README.md](../../../README.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [AI_ROADMAP.md](../../AI_ROADMAP.md), [SKILLS_REGISTRY.md](../../SKILLS_REGISTRY.md).
4. Bổ sung [docs/acceptance/PRE_DEFENSE_CHECKLIST.md](../../acceptance/PRE_DEFENSE_CHECKLIST.md) và chỉnh chính xác 3 số RMSE baseline trong [RESEARCH_LIMITATIONS.md](../../acceptance/RESEARCH_LIMITATIONS.md) (`1.229.829,81`, `1.216.062,62`, `1.311.436,44`).
5. Loại trừ `docs/ENVIRONMENT_AUDIT.md` khỏi gói ZIP nguồn (vẫn giữ nguyên ở workspace gốc) vì chứa định danh cục bộ trùng bộ lọc secret scanner.

---

## 3. Kết Quả Kiểm Chứng Độc Lập (M2–M5)

- **M2 (Cài mới trên bản sao sạch `tmp/release26/source_clean`, `Windows 11`, `Python 3.12.6`, `Node v24.15.0`, `npm 12.2.0`):** `python -m venv`, `pip install -r requirements.txt -r requirements-ai.txt` (`rc=0`), `npm.cmd ci` (`399 packages` trong `27s`, `0 vulnerabilities`, `rc=0`).
- **M3 (Tái lập trên schema PostgreSQL cô lập `auth_test_ee7b2496a1c729d3` + đường dẫn riêng, cổng `18026/13026`):**
  - `alembic upgrade head` + `create-admin` (`CREATED` -> `EXISTS`), tái tạo `v2.1` khớp từng byte (`40a4c19c...`), nhập `29/29` tệp chuẩn (`41.136` đơn / `4.618.756.400 VND`), huấn luyện dự báo mới từ snapshot (`44.407.062 VND`, Ridge Test MAE `829.812,96` / WAPE `12,04%`, Moving Average `793.139,94` / `11,50%`, coverage `0,8571`), kiểm auth (`must_change_password=true -> 403 -> change-password -> 200 -> logout -> 401`), CSV `120` dòng = `4.618.756.400 VND`, AI `NOT_CONFIGURED` khi tắt key và `200 OK` khi bật key tạm.
- **M4–M5 (Kiểm tra từ bản giải nén ZIP cuối cùng `tmp/release26/verify_extract/`):**
  - Xác minh `5/5` checksum `SHA256SUMS.txt`, quét `0` rò rỉ secret sau giải nén, không symlink/path traversal/trùng tên.
  - Cài mới `.venv` & `npm ci` + chạy `.\scripts\check.ps1 -EnvFile .env.verify.local` (`TEST_DATABASE_URL`) trực tiếp từ thư mục giải nén ZIP cuối: **`207 pytest passed` (`115,15s`, 0 fail/skip), `44 Web unit passed`, ESLint `0`, TypeScript `0`, `next build` `18/18 routes`**, khởi chạy `:18027/health` (`200`) & `:13027/login` (`200`) trên schema tạm rồi dọn sạch.
- **Bảo toàn Canonical (`M0` vs `M5`):** `http://127.0.0.1:3000/login` (`200`) & `http://127.0.0.1:8000/health` (`200`), DB `student_retail_v2_1` (`41.136` đơn / `4.618.756.400 VND` / `4.039` tồn), `default_retail` (`1.800` đơn / `667.340.000 VND` / `8.537` tồn), `admin`, `gold_manifest` (`5065d5...`) và `active_model.json` (`6ccea1...`) nguyên vẹn 100%.

---

## 4. Phạm Vi & Giới Hạn Cần Ghi Rõ

- Mọi kết quả cài lại/reproduce đều đã kiểm trên **cùng máy Windows 11** từ bản sao sạch và bản giải nén ZIP cuối; **chưa kiểm trên một máy vật lý thứ hai** hoặc hệ điều hành khác.
- Không cam kết chạy offline hoàn toàn trên máy trắng không có kết nối PyPI/npm hay khi chưa cài sẵn Python 3.12+, Node 24+ và PostgreSQL.
- Trạng thái bàn giao giữ `READY_FOR_REVIEW`, chưa tự gán `USER_APPROVED` và chưa commit/push/deploy.
