# Review sau ML-FE-02

Ngày 2026-11-22, Asia/Saigon; `main`, HEAD UNBORN. Người dùng báo agent đã chạy xong; Codex đọc handover/progress, source và kiểm tra độc lập trước khi tạo prompt tiếp theo. Không sửa mã ứng dụng trong review này.

## Kết quả thực tế đã có

- Đã triển khai split Train/Validation/Calibration/Test với embargo theo ngày nhãn; readiness mặc định93 ngày theo cấu hình hiện tại, Seasonal Naive đủ7 bước, WAPE null khi không xác định, validation selection và calibration riêng.
- Đã có trạng thái legacy/unavailable/null trên API/UI và marker protocol; model thử nghiệm nằm `tmp/ml-fe-02/models/`, không phải active model trong `data/models/`.
- Codex chạy lại `.\.venv\Scripts\python.exe -m pytest -q` tại `services/api`: **65 passed,2 warnings**, exit0 (anyio deprecation, loky physical-core detection).
- Codex chạy lại `npm.cmd run lint`, `typecheck`, `build` tại `apps/web`: **PASS**,11 static pages; `node --test tests/retail-formatters.test.mjs tests/forecast-helpers.test.mjs`: **8 passed**, có Node module-type warning.
- Browser26+15 checks là bằng chứng do agent bàn giao; Codex chưa chạy lại browser trong review này. Snapshot33 file của ML-FE-02 khớp tại thời điểm đọc.
- Bảng thực nghiệm bàn giao: HGB thắng validation, Seasonal Naive có test MAE thấp hơn. Không được chọn lại model bằng test rồi gọi đó là đánh giá độc lập mới. Chưa có dữ liệu doanh nghiệp thật, chưa gọi Gemini, chưa kết nối PostgreSQL/Auth/Mobile.

## Ba phát hiện tái hiện được

### R1 — Phân vị calibration lệch một hạng

Nguồn: `services/api/app/ml/evaluation.py`, hàm `calibrate_prediction_intervals`.

Với14 calibration residuals `[1,2,...,14]` và nominal0.8: `k=ceil((14+1)*0.8)=12`, order statistic cần lấy là giá trị12. Code dùng `np.quantile(..., q=k/n, method="higher")` trả13 vì NumPy nội suy vị trí theo `n-1`. Đây là lệch công thức finite-sample đã công bố, thường làm interval rộng hơn, không phải bằng chứng tăng accuracy. Cần sửa order statistic và chạy lại interval/coverage, không bịa số mới từ báo cáo cũ.

### R2 — Parquet bỏ qua provenance trên chính các dòng

Nguồn: `services/api/app/ml/dataset.py`, `load_from_parquet_with_report`.

Probe tạo temp Parquet có `date`, `revenue`, `currency=GBP`, `data_classification=EXTERNAL_RESEARCH_DATA`, không sibling manifest/summary. Loader chấp nhận và báo `currency=VND`, `data_classification=DEMO_SYNTHETIC_DATA`. Code không đọc hai cột row-level đó rồi fallback mặc định. Cần kiểm tra metadata thực, mâu thuẫn/thiếu metadata và từ chối ngoại tệ ML chưa hỗ trợ.

### R3 — Policy runtime không được validate

Nguồn: `services/api/app/ml/dataset.py`, `_build_continuous_daily_df` và entrypoints public.

CSV có giao dịch01/01 và03/01; gọi loader với `missing_day_policy="TYPO"` vẫn được chấp nhận, điền ngày02/01 revenue0. Type hint Literal không validate runtime; chỉ check `=="reject"` nên mọi giá trị khác đều thành fill0. Cần reject unknown policy, không cho typo đổi nghĩa dữ liệu.

Output probe lưu [ML_QA_03_REVIEW_PROBES.json](ML_QA_03_REVIEW_PROBES.json). Probe chỉ dùng fixture temp, không sửa dataset/model thật. Test suite xanh hiện tại chưa bao phủ ba trường hợp này.

## Kết luận và phạm vi tiếp theo

ML-FE-02 đã **IMPLEMENTED/TESTED local** nhưng review là **CHANGES_REQUESTED** cho R1–R3; không phủ nhận các phần đã làm được. Đợt tiếp theo sửa ba điểm, tái tạo số đo bị ảnh hưởng và làm rõ cấu trúc repository theo yêu cầu mới của người dùng. Chưa thay model active, commit, publish hoặc bật Gemini.
