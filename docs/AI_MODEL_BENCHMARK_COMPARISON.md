# Benchmark đã công bố: Gemini 3.5 Flash và Qwen3.5-4B

Ngày tra cứu: **14/12/2026**. Phạm vi Qwen là **Qwen3.5-4B**, ứng viên local đã chọn cho PC Server RTX3050 6GiB; không đại diện toàn bộ họ Qwen3.5.

## Nguồn và cấu hình so sánh

Nguồn đánh giá độc lập có bảng điểm cho cả hai:

1. [Artificial Analysis — Gemini 3.5 Flash](https://artificialanalysis.ai/models/gemini-3-5-flash), phần FAQ “Which benchmarks has Gemini 3.5 Flash been evaluated on?”: **Gemini 3.5 Flash (High)**.
2. [Artificial Analysis — Qwen3.5 4B](https://artificialanalysis.ai/models/qwen3-5-4b), cùng mục FAQ: **Qwen3.5 4B (Reasoning)**.

Các điểm dưới đây được lấy từ phần công bố benchmark gắn đúng hai cấu hình đó trên cùng nhà đánh giá. Đây là so sánh điểm đã công bố, không phải một thí nghiệm đối chứng tự chạy trong phiên này. Thiết lập suy luận, ngân sách token và thời điểm đánh giá riêng của mỗi mô hình cần được xét khi diễn giải; chưa xác minh đầy đủ từng cấu hình harness/token budget từ phần FAQ.

Đã đối chiếu tự động đủ 7 cặp điểm với FAQ có cấu trúc trên hai trang nguồn; bản trích và chênh lệch được lưu tại [evidence benchmark](orchestration/evidence/model-benchmarks-20261214/published-benchmark-comparison.json).

Trang tổng quan Intelligence Index đang hiển thị N/A/Unknown trong nội dung đọc được; không lấy điểm index từ nguồn khác hoặc suy từ thứ hạng để điền thêm.

## Điểm benchmark độc lập

Đơn vị: điểm phần trăm theo metric của từng benchmark, cao hơn tốt hơn. Cột chênh lệch là **điểm phần trăm**, không phải tỷ lệ tăng năng lực tổng quát.

| Benchmark | Nội dung đo khái quát | Gemini 3.5 Flash High | Qwen3.5-4B Reasoning | Chênh lệch |
| --- | --- | ---: | ---: | ---: |
| GPQA Diamond | Trả lời câu hỏi khoa học khó | 92,2% | 77,1% | 15,1 điểm % |
| Humanity's Last Exam | Kiến thức và suy luận khó | 42,7% | 9,9% | 32,8 điểm % |
| IFBench | Tuân thủ chỉ dẫn | 76,3% | 52,0% | 24,3 điểm % |
| AA-LCR v1.1 | Suy luận trên ngữ cảnh dài | 73,3% | 63,0% | 10,3 điểm % |
| τ²-Bench Telecom | Hoàn thành tác vụ dùng công cụ trong miền viễn thông | 95,3% | 92,1% | 3,2 điểm % |
| τ³-Banking | Tác vụ dùng công cụ trong miền ngân hàng | 32,2% | 6,8% | 25,4 điểm % |
| Terminal-Bench 2.1 | Tác vụ coding/terminal có agent | 78,7% | 25,8% | 52,9 điểm % |

Không lấy trung bình các hàng để gọi là “độ chính xác AI” của hệ thống bán lẻ. Các bộ test đo loại công việc khác nhau, không thay thế tỷ lệ hoàn thành nhiệm vụ trên dữ liệu và công cụ của Bán Lẻ Thông Minh.

## Tài liệu chính thức đã đối chiếu

- [Google DeepMind — Gemini 3.5 Flash Model Card](https://deepmind.google/models/model-cards/gemini-3-5-flash/): thông tin mô hình, giới hạn và các kết quả do Google công bố. Có benchmark agent/finance, nhưng không có một bảng đối chiếu trực tiếp với đúng Qwen3.5-4B trong nội dung đã đọc; không ghép các metric khác nhau thành một cặp điểm.
- [Google AI Studio — Gemini 3.5 Flash](https://aistudio.google.com/docs/models/gemini-3.5-flash): giới hạn đầu vào 1.048.576 token, đầu ra 65.536 token, hỗ trợ function calling/structured outputs. Trang hiện ghi model `gemini-3.5-flash` đã deprecated và API tự chuyển sang `gemini-3.6-flash`. Điểm lịch sử của bản3.5 không tự mô tả chất lượng upstream thực tế đang dùng qua9router hôm nay.
- [Qwen — Qwen3.5-4B Model Card](https://huggingface.co/Qwen/Qwen3.5-4B): model đã post-train, công bố context gốc262.144 token và nhiều kết quả kiểm định. Ví dụ GPQA Diamond **76,2%**, IFBench **59,2%**, AA-LCR **57,0%**, τ²-Bench **79,9%** là kết quả do Qwen công bố theo thiết lập riêng.

Các điểm chính thức Qwen khác điểm Artificial Analysis, nên bảng đối chiếu ở trên dùng **nhất quán Artificial Analysis** cho cả hai. Không trộn điểm tốt nhất từ mỗi bên, không so τ²-Bench tổng hợp do tác giả công bố với τ²-Bench Telecom riêng của AA như cùng phép đo.

## Ý nghĩa đối với hệ thống bán lẻ

Gemini cao hơn trên các benchmark chung đã tra, đặc biệt IFBench, Humanity's Last Exam và tác vụ agent nhiều bước. Do đó chưa có căn cứ để cam kết Qwen3.5-4B sẽ ngang Gemini hoặc chỉ kém nhẹ trên toàn bộ chức năng cố vấn.

Khoảng cách nhỏ ở τ²-Bench Telecom cho thấy Qwen4B có thể là ứng viên tốt cho một số quy trình dùng công cụ được giới hạn rõ. Không suy kết quả này sang mọi quy trình nhập hàng, lãi gộp, hạn dùng hoặc thao tác liên chi nhánh: các quy trình đó có dữ liệu, quyền và ràng buộc riêng.

Ứng dụng vẫn nên để Backend tính KPI/lãi gộp/tồn/hạn, enforce scope và sinh căn cứ; LLM diễn giải và điều phối đọc dữ liệu theo quyền. Đây là thiết kế có thể giúp tác vụ của hệ thống dễ hơn, không phải bằng chứng nâng một mô hình4B lên chất lượng của mô hình lớn trong mọi tình huống.

## Giới hạn khi áp dụng vào PC Server

1. Điểm AA được công bố cho bản **Reasoning**. Bản định chạy là **GGUF Q4_K_M**, context khởi đầu4K; chưa có benchmark của đúng tổ hợp model/quant/runtime/context trên PAC-PC. Không gán nguyên điểm mô hình gốc cho bản4bit.
2. Quantization, thinking budget, chat template, context truncation và hỗ trợ tool/JSON có thể thay đổi chất lượng. Chưa có số liệu để nói mức giảm do Q4 là bao nhiêu.
3. Điểm AA-LCR ngữ cảnh dài không có nghĩa bản cài4K xử lý được cùng input. Context tối đa trong model card cũng không phải cấu hình đã chạy trên GPU6GiB.
4. Token/s từ whichllm là ước tính phần cứng, không phải kết quả benchmark inference. Tốc độ API của Google/AA không đo trên cùng máy, mạng hoặc mức tải; không dùng để kết luận local nhanh/chậm hơn theo một tỷ lệ cố định.
5. Chưa có bài đo chung cho tiếng Việt bán lẻ, độ đúng dẫn chứng, tỷ lệ từ chối hợp lệ, quyền dữ liệu hoặc chất lượng các đề xuất kinh doanh của dự án.
6. Nếu9router đang route model alias sang phiên bản khác, phải xác định upstream hợp lệ hoặc log model response trước khi so với điểm của Gemini3.5High; không đổi cấu hình gateway trong đợt tra cứu này.

## Quyết định đề xuất

Giữ Gemini đang dùng làm đối chứng và ứng viên cho tác vụ khó. Qwen3.5-4B Q4_K_M đáng benchmark local cho tác vụ đọc số liệu/tóm tắt/diễn giải có cấu trúc, một request đồng thời và context4K ban đầu. Chỉ thay thế tác vụ mà nó đạt tiêu chí thực tế.

Bộ đối chứng của dự án cần bao gồm hàng bán chậm do hết hàng, bán chạy nhưng biên mỏng, tồn cao/cận hạn, thiếu giá vốn, khác kỳ, hỏi ngoài quyền, hội thoại tiếp nối và yêu cầu sai lệch dữ liệu. Chấm hoàn thành nhiệm vụ, số liệu/căn cứ đúng, tuân thủ quyền, abstain, thời gian phản hồi và VRAM theo cùng snapshot/tool contract; không chỉ chấm câu trả lời nghe hay.

**Đợt này chỉ tra tài liệu và đối chiếu số công bố. Chưa tải mô hình, cài inference runtime, train/fine-tune, gọi Gemini để đo mới hoặc thay đổi dịch vụ trên PC Server.**
