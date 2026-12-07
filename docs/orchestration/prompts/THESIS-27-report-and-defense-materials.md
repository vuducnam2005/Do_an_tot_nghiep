# THESIS-27 — Báo cáo đồ án, slide và kịch bản bảo vệ có dẫn chứng

> **Ưu tiên đã thay đổi theo người dùng — 2026-11-24:** Prompt này chưa thực thi và giữ lại để dùng khi người dùng muốn chuẩn bị báo cáo/bảo vệ. Bước hiện tại là tiếp tục phát triển sản phẩm theo [lộ trình v2](../PRODUCT_ROADMAP_V2.md), không tự chạy THESIS-27 chỉ vì RELEASE-26 đã đóng gói.

Bạn là agent thực hiện công việc trực tiếp trong repository `D:\luufilecode\DoAnTotNghiep`. Hãy hoàn thành bộ tài liệu học thuật bằng tiếng Việt cho đồ án **“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo”**, dựa trên hệ thống Retail Decision AI đã triển khai. Thực hiện công việc, không chỉ lập kế hoạch hoặc đưa dàn ý.

## Kết quả cần đạt

Tạo bản thảo báo cáo đầy đủ, slide thuyết trình, lời dẫn và bộ câu hỏi phản biện. Mọi tính năng, hình ảnh, số liệu và kết luận phải có căn cứ trong source/artifact/evidence hoặc tài liệu tham khảo đã kiểm chứng. Người dùng là sinh viên chưa có dữ liệu doanh nghiệp; thiếu `REAL_DATA` không chặn nhiệm vụ này.

RELEASE-26 đang `READY_FOR_REVIEW`. Giữ bộ mã nguồn/dữ liệu đã đóng gói làm phiên bản đối chiếu. Không tự mở thêm một đợt phát triển tính năng khi chưa có nhu cầu cụ thể.

## Quy tắc làm việc

- Đọc `AGENTS.md` và kiểm tra `git status`/`git diff` trước khi sửa. Những mục mô tả Phase 01–02 trong tài liệu cũ có thể là lịch sử: xác định tính năng hiện tại bằng source và handover mới, không sao chép trạng thái cũ vào báo cáo.
- Đọc skill nghiên cứu AI/ML phù hợp. Trước khi tạo Word/PDF/slide thực tế, đọc và áp dụng skill documents, pdf và presentations có sẵn theo đúng cơ chế của môi trường. Dùng công cụ xuất tài liệu phù hợp, kiểm tra bản render sau lần sửa cuối. Không đổi đuôi Markdown/HTML thành DOCX/PPTX/PDF.
- Thông tin trường/khoa, sinh viên, mã số, lớp, giảng viên hướng dẫn, mẫu bìa, quy chuẩn trích dẫn và thời lượng bảo vệ chưa được cung cấp: tìm trong tài liệu người dùng đã có trước; nếu chưa có, ghi placeholder rõ trong bản thảo và danh sách cần bổ sung. Không đoán danh tính, tạo chữ ký/lời xác nhận hay tự nhận đáp ứng mẫu của trường. Có thể hỏi gộp một lần và tiếp tục phần độc lập, không dừng toàn bộ nhiệm vụ để chờ.
- Mỗi mốc M0–M6 cập nhật `docs/orchestration/progress/THESIS-27.md`: đã làm, tệp đầu ra, kiểm tra thực tế, việc còn lại. Gửi cập nhật ngắn khi chuyển mốc hoặc phát hiện vấn đề quan trọng.
- Mặc định chỉ sửa tài liệu và tạo tài sản học thuật. Không sửa logic ứng dụng, DB, dữ liệu, tài khoản/mật khẩu, namespace, Gold snapshot, model pointer, gateway, key hoặc cổng đang chạy. Không import/retrain/gọi AI trả phí chỉ để viết báo cáo. Không commit/push/deploy/gửi tài liệu cho bên khác.
- Giao diện bàn giao vẫn `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`. Nếu cần chụp màn hình, dùng phiên được ủy quyền và thao tác chỉ đọc; không ghi mật khẩu/token/cookie/DSN vào ảnh hoặc tài liệu. Không tự khôi phục mật khẩu admin.
- Giữ nguyên yêu cầu UI tiếng Việt đời thường, không thêm nhãn demo/giả lập hoặc chú thích kỹ thuật lên sản phẩm. Trong báo cáo nghiên cứu phải ghi đúng nguồn dữ liệu tổng hợp `DEMO_SYNTHETIC_DATA`, không gọi là dữ liệu doanh nghiệp đã xác nhận.
- Không đọc hoặc đưa `.env` thật, khóa API, mật khẩu, dữ liệu phiên đăng nhập vào gói tài liệu. Không cần truy cập secret để thực hiện phần viết báo cáo.

## M0 — Xác định phiên bản và nguồn bằng chứng

Đọc có chọn lọc:

- `README.md`, `docs/PROJECT_STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`.
- `docs/acceptance/ACCEPTANCE_MATRIX.md`, `USER_GUIDE.md`, `DEFENSE_WALKTHROUGH.md`, `RESEARCH_LIMITATIONS.md`, `REPRODUCE.md`, `PRE_DEFENSE_CHECKLIST.md`.
- Handover/results của `DATA-23`, `REPORTS-24`, `QA-25`, `RELEASE-26` dưới `docs/orchestration/`.
- `dist/retail-decision-ai-submission/RELEASE_MANIFEST.json`, `RELEASE_NOTES.md`, `SHA256SUMS.txt` và các source module thực sự cần để xác minh kiến trúc/nghiệp vụ/phương pháp.

Tạo `docs/thesis/README.md` để chỉ dẫn đầu ra, trạng thái bản thảo và thông tin học thuật còn thiếu. Tạo bảng `docs/thesis/EVIDENCE_MAP.md` gồm: luận điểm/số liệu → tệp + mục/hàm/JSON field → phiên bản/ngày → đã kiểm trực tiếp hay trích kết quả cũ → giới hạn. Liên kết tương đối trong bộ tài liệu để người nhận dùng được trên máy khác; không đưa đường dẫn tài khoản cá nhân vào bản thảo.

Chọn một phiên bản số liệu thống nhất. Nếu phát hiện source/runtime mới hơn hoặc số liệu khác, giải thích và ghi phiên bản, không trộn chúng vào cùng một bảng. Nếu không truy cập được artifact gốc, ghi rõ đang trích evidence của lần chạy trước, không giả vờ vừa đo lại.

## M1 — Đề cương và cơ sở phương pháp

Tạo `docs/thesis/OUTLINE.md` và bản thảo `docs/thesis/REPORT.md`, tổ chức khoảng 6 chương theo nội dung thực tế:

1. Bài toán, mục tiêu, đối tượng sử dụng, phạm vi và đóng góp của đồ án.
2. Cơ sở lý thuyết: phân tích bán lẻ, kiến trúc Modular Monolith, lớp vận hành/phân tích, Medallion nhẹ, dự báo chuỗi thời gian và vai trò LLM.
3. Phân tích và thiết kế: tác nhân, phân quyền, use case, yêu cầu chức năng/phi chức năng, mô hình dữ liệu và luồng xử lý.
4. Cài đặt hệ thống: cấu trúc thư mục, các phân hệ, giao diện, nhập/xử lý dữ liệu, báo cáo và tích hợp AI.
5. Thực nghiệm và đánh giá: bộ dữ liệu, thiết lập, kiểm thử phần mềm, đối chiếu số học, phương pháp ML, baseline, kết quả và hạn chế.
6. Kết luận: kết quả đã đạt, giới hạn, bài học và hướng phát triển có điều kiện.

Bổ sung tóm tắt tiếng Việt, abstract tiếng Anh nếu phù hợp, danh mục thuật ngữ, hình/bảng và phụ lục cài đặt/tái lập. Viết thành nội dung hoàn chỉnh, giải thích lựa chọn và tradeoff; không chỉ chép README, không kéo dài bằng nội dung chung chung hoặc ép số trang khi chưa có quy định của trường.

Tạo `docs/thesis/REFERENCES.md`: chỉ dùng nguồn có thật và đã xác minh, ưu tiên tài liệu chính thức FastAPI, Next.js, PostgreSQL, DuckDB, scikit-learn, Gemini và nghiên cứu nền tảng thực sự được sử dụng. Ghi URL/DOI đúng, tác giả/năm theo nguồn và ngày truy cập thực tế. Phân biệt tài liệu triển khai với bằng chứng nghiên cứu. Không bịa paper, DOI, số trang, khảo sát người dùng hoặc kết quả triển khai doanh nghiệp.

## M2 — Thiết kế, mô hình và minh họa đúng hệ thống

- Mô tả rõ `apps/web/`, `services/api/`, `scripts/`, `data/`, `docs/`, `infra/`; giải thích trách nhiệm và luồng phụ thuộc từ cây thực tế, không tạo module rỗng để khớp sơ đồ.
- Có sơ đồ kiến trúc Web/BFF → FastAPI → PostgreSQL và Bronze/Silver/Gold → Analytics/ML → diễn giải Gemini. Thể hiện LLM nhận ngữ cảnh tổng hợp có giới hạn; không vẽ Gemini như nguồn sinh KPI hoặc mô hình dự báo doanh thu.
- Có ERD các bảng vận hành quan trọng được đối chiếu migration/models thật; không đưa bảng/sơ đồ dự kiến vào phần đã triển khai.
- Có sequence nhập Sales hai bước + worker + publish snapshot, luồng chọn/kiểm định mô hình và sơ đồ phân quyền bốn vai trò.
- Lưu nguồn sơ đồ chỉnh sửa được và ảnh vector/ảnh render rõ chữ dưới `docs/thesis/figures/`; nhãn tiếng Việt, caption, số thứ tự và giải thích trong báo cáo. Kiểm tra sơ đồ render được, không chỉ lưu Mermaid chưa render.
- Dùng ảnh thật từ evidence phù hợp hoặc chụp mới chỉ đọc ở cổng 3000. Kiểm tra trực quan trước khi dùng; ghi route, phạm vi lọc, ngày và nguồn ảnh. Không thay ảnh màn hình bằng mockup rồi ghi là ảnh thực tế. Nếu chỉ có ảnh phiên bản cũ, nêu rõ hoặc bỏ ảnh không còn đúng.

## M3 — Thực nghiệm và diễn giải trung thực

Đối chiếu lại các số sau trước khi đưa vào bản thảo; đây là mốc tham chiếu từ bàn giao, không phải số vừa đo trong THESIS-27:

- Nguồn `student_retail_v2_1`, 730 ngày `2024-11-24..2026-11-23`, 41.136 đơn, 126.465 dòng, 181.756 đơn vị, 4.618.756.400 VND, 120 sản phẩm (114 đang bán/6 ngừng bán), 360 dòng tồn theo 3 địa điểm, tổng tồn 4.039 đơn vị.
- Giao thức `target-aware-h7-v1`; tách Train/Validation/Calibration/Holdout Test theo thời gian, khoảng chặn nhãn cho H=7, đặc trưng shifted và scaler fit trong Train. Ghi rõ ranh giới ngày, số origin/target cell và cách tính từ cấu hình/artifact thực tế.
- Bảng so sánh đầy đủ Naive, Seasonal Naive, Moving Average, Ridge, HistGradientBoosting bằng MAE/RMSE/WAPE. Ridge được chọn trên Validation; Test Ridge MAE 829.812,96 VND, RMSE 1.102.987,94 VND, WAPE 12,04%; Moving Average Test MAE 793.139,94 VND, WAPE 11,50%. Không đổi champion sau khi nhìn Test và không tuyên bố ML thắng mọi baseline.
- WAPE = tổng sai số tuyệt đối / tổng giá trị thực tế, có giải thích trường hợp mẫu số bằng 0 theo implementation. Không chuyển WAPE 12,04% thành “độ chính xác 87,96%”. Giải thích MAE/RMSE theo đơn vị tiền và cách gộp các horizon; tránh gọi metric trên 98 ô là 98 ngày độc lập.
- Khoảng dự báo danh nghĩa 80%, coverage thực nghiệm 85,71% trên 98 ô Holdout Test gối đầu theo source hiện tại: hiệu chuẩn bằng `X_cal/Y_cal`, đo coverage bằng `X_test/Y_test` trong `training.py`/`evaluation.py`. Đối chiếu artifact đúng phiên bản trước khi trích; một số tài liệu cũ gọi nhầm tập Calibration cần được ghi nhận/sửa trong tài liệu diễn giải, không sửa evidence lịch sử. Nêu giới hạn phụ thuộc giữa các ô; không đảm bảo coverage tương lai.
- Dự báo 44.407.062 VND là tổng doanh thu cho khoảng cố định `2026-11-24..2026-11-30` trong phiên bản đã đánh giá. Không dùng từ “7 ngày tới” một cách không có ngày chốt và không sửa ngày theo đồng hồ mà giữ số cũ. Không gọi đây là dự báo nhu cầu từng SKU/cửa hàng.
- QA-25 báo 99 browser checks; RELEASE-26 báo 207 pytest, 44 Web unit, lint/typecheck/build 18 routes từ bản ZIP giải nén. Nêu rõ ngày, môi trường và nguồn của từng đợt; không gộp số check thành một tỷ lệ độ tin cậy/độ bao phủ hoặc nhận là vừa chạy lại. Cài lại đã kiểm trên cùng Windows 11, chưa kiểm máy vật lý thứ hai.

Mô tả generator/seed, giả định giá/quy cách/mùa vụ, kịch bản lỗi và tách QA fixtures khỏi dữ liệu canonical. Đánh giá trên dữ liệu tổng hợp kiểm chứng khả năng vận hành/tái lập, chưa chứng minh hiệu quả kinh doanh hoặc chất lượng dự báo trên doanh nghiệp thật. Phân biệt chất lượng phần mềm, chất lượng dự báo và tính hợp lý nghiệp vụ.

Đối với AI/LLM, nêu nguy cơ sai diễn giải còn tồn tại, ranh giới ngữ cảnh, bộ lọc thông tin nhạy cảm và người dùng duyệt quyết định. Không gọi cảnh báo thống kê/quy tắc đặt ngưỡng là mô hình học máy; chưa có lead time/safety stock/MOQ thì không tự đề xuất số lượng mua.

Đã phát hiện câu trả lời số 7 trong `docs/acceptance/DEFENSE_WALKTHROUGH.md` mở đầu bằng “Không.” khi được hỏi AI có bịa/rò dữ liệu không. Kiểm tra lại và chỉnh tối thiểu thành mô tả các biện pháp giảm rủi ro cùng giới hạn còn lại, không cam kết tuyệt đối. Giữ các ví dụ số học có phạm vi đúng: tổng tồn của một địa điểm không được mô tả là tồn của một sản phẩm. Ghi mọi chỉnh sửa tài liệu liên quan trong handover; không sửa evidence kết quả lịch sử.

## M4 — Slide, lời dẫn và câu hỏi phản biện

Tạo khoảng 15 slide chính cho bài trình bày 10–15 phút, cùng 3–5 slide dự phòng nếu hữu ích. Đây là thời lượng đề xuất, chưa phải quy định của trường. Tập trung: bài toán → kiến trúc → dữ liệu → luồng sử dụng → phương pháp ML/LLM → kết quả → giới hạn/đóng góp. Mỗi slide có một ý chính, biểu đồ/bảng đọc được, tiếng Việt đúng dấu và nguồn số liệu.

- `docs/thesis/SLIDE_CONTENT.md`: nội dung từng slide, hình/bảng, nguồn bằng chứng và speaker notes.
- `docs/thesis/SPEAKER_NOTES.md`: lời dẫn vừa đủ để sinh viên hiểu và trình bày, tổng thời lượng hợp lý, thời gian cho từng phần, bước thao tác website. Tránh lời dẫn biến thành bài đọc hàng chục phút vượt thời lượng slide.
- `docs/thesis/DEFENSE_QA.md`: khoảng 20 câu hỏi kèm trả lời dựa trên evidence: dữ liệu tổng hợp; phân biệt KPI/quy tắc/ML/LLM; leakage; baseline tốt hơn trên Test; coverage; source mismatch; đồng bộ DB/Gold; lỗi/trùng import; quyền truy cập; secret; khả năng tái lập; giới hạn triển khai.
- Có phương án khi Gemini/mạng lỗi: tiếp tục bằng kết quả xác định, ảnh và evidence đã lưu, nói rõ đó là kết quả của lần chạy trước. Không hiển thị phản hồi AI lưu sẵn như phản hồi live.
- Giữ thương hiệu/tokens của `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`; dùng logo hiện có hợp lệ, bố cục rõ và tương phản tốt. Không thiết kế lại giao diện ứng dụng trong nhiệm vụ này.

## M5 — Xuất tài liệu và kiểm tra bản render

Xuất bộ học thuật riêng vào `dist/retail-decision-ai-academic/`:

- `BAO_CAO_DO_AN_DRAFT.docx` và bản PDF tương ứng.
- `SLIDE_BAO_VE_DRAFT.pptx` và bản PDF slide tương ứng.
- `READ_ME_FIRST.md`: trạng thái bản thảo, phần cần sinh viên bổ sung, cách chỉnh sửa/xuất lại, phiên bản nguồn tham chiếu và danh sách đầu ra.

Giữ nguồn Markdown, hình và script xuất tối thiểu cần thiết để chỉnh lại nội dung. Bản Word cần heading/styles nhất quán, mục lục và số trang, bảng/hình/caption dễ đọc; chỉ rõ nếu mục lục cần cập nhật field bằng Word. Slide cần font tiếng Việt, không tràn/cắt chữ và speaker notes tương ứng. Không tự nhận đã chuẩn mẫu trường khi chưa có mẫu.

Render các tệp xuất thật, kiểm từng trang/slide và sửa lỗi: thiếu dấu tiếng Việt, bảng cắt cột, hình mờ, caption lạc trang, heading mồ côi, nội dung chồng lấn, font quá nhỏ, ảnh rò thông tin nhạy cảm. Đối chiếu bản Word/PDF/slide với nguồn sau lần sửa cuối. Ghi rõ công cụ, lệnh/kiểm tra, số trang/slide và kết quả; xuất tệp thành công chưa đủ để báo visual QA PASS.

Nếu công cụ xuất/render không khả dụng, giữ đầy đủ bản nguồn đã viết và ghi chính xác định dạng nào `NOT_EXPORTED`/`NOT_VISUALLY_VERIFIED`, lý do cụ thể. Không tạo file rỗng, không báo đã hoàn thành bộ định dạng còn thiếu; phần đó vẫn là công việc chưa xong.

Không ghi đè hay đóng gói lại `dist/retail-decision-ai-submission/` đã chốt ở RELEASE-26. Bộ học thuật là đầu ra riêng tham chiếu bản phát hành đó. Nếu sửa walkthrough ở workspace, ghi rõ ZIP RELEASE-26 giữ phiên bản cũ và tài liệu học thuật mới là bản cập nhật, tránh tuyên bố ZIP cũ chứa thay đổi mới.

## M6 — Soát xét và bàn giao

- Kiểm mọi con số lặp lại giữa báo cáo/slide/notes/QA, đường dẫn/tài liệu tham khảo, nguồn hình và các placeholder. Thông tin cá nhân/mẫu trường chưa có phải nằm trong danh sách cần bổ sung, không bỏ ngầm và không cản viết các chương độc lập.
- Quét nội dung tệp đầu ra, kể cả nội dung bên trong DOCX/PPTX, để bảo đảm không kèm secret/cookie/DSN/env thật. Không đưa evidence thô chứa phiên đăng nhập vào tài liệu.
- Không chạy lại toàn bộ pytest/build/browser suite chỉ vì sửa tài liệu. Nếu kiểm tra mới thật sự cần thì chạy đúng phạm vi và tách kết quả mới khỏi evidence cũ. Nếu phát hiện lỗi ứng dụng, ghi bug với căn cứ và mức độ thay vì lặng lẽ mở rộng scope.
- Tạo `docs/orchestration/handovers/THESIS-27.md`, `docs/orchestration/evidence/THESIS_27_RESULTS.json`; cập nhật `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md` bằng kết quả thực tế. Manifest kết quả chỉ chứa tệp/kích thước/checksum, nguồn số liệu, kiểm tra đã chạy, placeholder còn lại và trạng thái export/visual QA.
- Chỉ ghi `READY_FOR_REVIEW` khi phần việc đã hoàn thành theo phạm vi; không tự ghi `USER_APPROVED`, “được trường duyệt”, “đã bảo vệ thành công” hoặc “sẵn sàng nộp chính thức” khi còn thiếu mẫu/thông tin học thuật.

Trả lời cuối bằng tiếng Việt: đã làm gì; link báo cáo/slide/nguồn; lệnh và kiểm tra thực sự đã chạy; kiểm tra chưa chạy; phần cần sinh viên điền/kiểm duyệt; bước tiếp theo là sinh viên đọc sửa và tập thuyết trình. Không tự tạo thêm phase phát triển tính năng để kéo dài dự án.
