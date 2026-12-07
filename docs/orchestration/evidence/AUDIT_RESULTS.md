# Bằng chứng kiểm tra bootstrap

Ngày báo cáo **2026-11-22, Asia/Saigon**, repo `D:/luufilecode/DoAnTotNghiep`, `main`, HEAD `UNBORN`. Kết quả audit local, không phải bằng chứng CI/production. Raw tool timestamp/Playwright filename có thể thuộc 2026-11-21 UTC; không đổi ngày client theo host.

## Lệnh và kết quả đã quan sát

| Lệnh / cwd | Kết quả |
|---|---|
| `git rev-parse --show-toplevel`; `git branch --show-current`; `git log -1 --format=...`; `git status --short` ở root | Root đúng, main; `git log` báo nhánh chưa có commit; mọi nội dung ứng dụng chưa tracked |
| `git worktree list`; `git branch --all`; `git ls-files`; `git diff --stat`; `git diff --cached --stat` ở root | Một worktree UNBORN, 0 tracked, diffs trống; không chứng minh untracked sạch |
| `rg --files --hidden ...`, `Get-Content` các manifests/rules/source/tests/docs, kiểm kê hooks/config | Inventory trong SYSTEM_INVENTORY/RULES_AND_SKILLS_AUDIT; không đọc `.env` hoặc nội dung credential |
| `graphify --version`; `graphify reflect --if-stale`; `graphify query 'analytics forecasting api data validation test architecture' --budget 1800` | Version0.9.101; reflect0 memories; query 151 nodes tìm thấy, truncated theo budget; graph325/650 cũ |
| `playwright-cli --version`; `uipro --version`; `node --version`; `npm.cmd --version` | 0.1.23; 2.15.0; v24.15.0; 12.2.0 |
| `.\.venv\Scripts\python.exe -m pytest -v` trong services/api, lần đầu | FAIL collection, 3 Pydantic errors, 0 test chạy; schema đổi trong phiên, không do audit sửa |
| `.\.venv\Scripts\python.exe -m pytest -q` sau alias | 16 passed,1 warning |
| Cùng lệnh sau khi xuất hiện test_phase04_forecasting.py | 24 passed,2 warnings, exit0; Starlette/anyio và loky physical cores |
| `npm.cmd run lint`; `npm.cmd run typecheck`; `npm.cmd run build` trong apps/web | PASS exit0; đã chạy lại với forecasting view mới, production11/11 static pages |
| `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`; `npm.cmd run start -- --hostname 127.0.0.1 --port 3000` | Server local phục vụ browser/API; tiến trình do audit mở đã được dừng sau kiểm tra |
| Python urllib GET runtime 13 endpoint +3 query edge cases | [API_SMOKE.json](API_SMOKE.json):13×200,2×422,1×200 empty; OpenAPI lưu riêng |
| Python csv/PyArrow read-only | Nguồn38 dòng,14 ngày,24 đơn,177 units,10 SKU,6 categories; 4 bảng Gold cùng revenue19.126.000 |
| `services/api/.venv/Scripts/python.exe docs/orchestration/evidence/reproduce_probes.py` từ root | Script diagnostic, không phải test pass; output đối chiếu [ML_PROBES.json](ML_PROBES.json) |

Các lệnh đọc file thiếu trong discovery đã trả lỗi “path does not exist” (ví dụ requirements-dev hoặc workflow tên suy đoán); không có dependency/file đó, không coi là lỗi ứng dụng. Một lần script in tiếng Việt gặp cp1258 UnicodeEncodeError; đã chạy lại JSON ASCII và lưu UTF-8 thành công.

## Probe clean-cache có thể tái lập

Tại `services/api`, chạy bằng venv Python; chỉ đổi constant trong process, không sửa file hoặc model thật:

```powershell
@'
import tempfile, pytest
from pathlib import Path
import app.ml.repository as repository
with tempfile.TemporaryDirectory(prefix='retail-clean-cache-probe-') as temp:
    repository.DEFAULT_MODELS_DIR = Path(temp)
    result = pytest.main(['-q', 'tests/test_phase04_forecasting.py::test_fastapi_forecast_endpoints'])
    print('EXPECTED_CLEAN_CACHE_TEST_EXIT', result)
'@ | .\.venv\Scripts\python.exe -
```

Quan sát: **1 failed**, `/forecast/latest`404 trong khi test assert200; pytest result1. Wrapper Python exit0 vì chỉ in result, không dùng wrapper exit để gọi test PASS. Không gọi `git clean`, không đổi tên/xóa model thật để mô phỏng môi trường sạch. Full clean Linux CI chưa chạy; đây là bằng chứng phụ thuộc filesystem của test hiện tại.

## Browser checks đã chạy

Session riêng `orchestration-audit`, production server local. Playwright CLI `open`, `run-code`, `snapshot`, `console error`, `close`.

| Kịch bản | Quan sát |
|---|---|
| Dashboard/Analytics/Data Quality1440×900,768×1024,375×812 | Cả9 lượt không page overflow; số demo hiển thị, Gold/source label đúng |
| Forecasting1440/768/375 với height900 | Cả3 không overflow, DEMO_SYNTHETIC_DATA hiển thị, không pageerror trong lượt kiểm tra |
| Analytics12/01..12/10 | Empty state hiện; reset phục hồi số liệu |
| Analytics start11/10>end11/01 | Warning validation hiện; mobile menu mở được |
| **MOCK_FOR_TEST_ONLY**: intercept dashboard success, chỉ currency=GBP | wrongVnd=true, showsGbp=false; KPI vẫn19.126.000₫. Không đổi CSV/Gold, đã tháo route |
| **MOCK_FOR_TEST_ONLY**: forecast/status NOT_TRAINED, latest/evaluation404 | Trang hiện alert tổng quát, không trạng thái no-model riêng |
| **FAULT_INJECTION**: abort API routes,4 trang | Cả4 có alert và nút thử lại; expected network errors, không dừng Backend để giả outage |
| Cuối browser audit: về dashboard, kiểm tra console | 0 errors/0 warnings trên lần điều hướng cuối; không khẳng định toàn bộ phiên0 do có fault injection |

Không thực hiện full accessibility/contrast audit hoặc kiểm định interval coverage. Không dùng kết quả viewport để khẳng định toàn bộ UX hoàn hảo. Browser logs/snapshots tự sinh nằm thư mục QA ignore, không cần commit. Browser đã đóng.

## Phát hiện ML có thể tái hiện

- Split trên chuỗi120 ngày: last train origin2026-03-26, target cuối2026-04-02; validation origin đầu2026-03-27. Last validation target2026-04-16, test origin đầu2026-04-10. Thứ tự cutoff đúng nhưng training/selection thấy nhãn chưa có tại origin kiểm định.
- Seasonal Naive trên bình phương chỉ số: observed `[49,69,89,109,129,149,169]`, expected `[49,64,81,100,121,144,169]`.
-30 ngày báo READY; split raise ValueError.
- Actual toàn0, prediction1: MAE1, WAPE0 (không phản ánh trạng thái metric undefined).
- Evaluation schema hỏng:500 và echo sentinel validation input.
- Nhánh uncached forecast: AttributeError từ `settings.repo_root` không tồn tại.

Đọc source bổ sung cho thấy residual trên tập fit, pointer/cache publish không atomic và raw CSV ML khác quy tắc Silver. Chưa fault-inject mọi crash publish, không tuyên bố artifact hiện tại hỏng. Không train lại benchmark, không thay số đo nghiên cứu hiện có trong audit.

## Khả năng điều phối và giới hạn

Hai lần spawn subagent bị tool từ chối model `cx/gpt-5.6-luna`; không có subagent chạy, không giả nhận đã dùng Claude/Antigravity. Không connector/CLI tương ứng được xác minh; hai prompt là file handoff thủ công. Không sửa gateway/model settings để chạy được.

Không gọi Gemini, không cấu hình key/auth/billing, không push/merge/deploy/commit/migration/xóa dữ liệu; không chạy pipeline vào active Gold. Trạng thái chương trình không thay đổi bởi bootstrap ngoài cache/build/test được tạo bởi công cụ; thay đổi source song song không phải tác giả audit.

## Kiểm tra bộ tài liệu sau khi tạo

Đã chạy validator local: đủ14 tài liệu core theo yêu cầu,19 Markdown trong orchestration ở lần kiểm tra,128 liên kết nội bộ tồn tại,2 prompt có đủ thứ tự A–N;96 file source/config/dataset trong snapshot cuối không drift và không có file source mới ngoài snapshot. Kiểm tra ownership thủ công: BE-01 chỉ Backend forecast/tests, FE-01 chỉ Dashboard/formatter; không có file ứng dụng ghi chung, success contract giữ nguyên. Roadmap có5 task, không phụ thuộc vòng.

Script `reproduce_probes.py` đã được chạy sau khi tạo và trả cùng cấu trúc/giá trị với ML_PROBES.json. Exit0 nghĩa diagnostic chạy được; **các lỗi được tìm thấy vẫn chưa được sửa**. JSON validation cuối và danh mục file được lưu ở VALIDATION.json.
