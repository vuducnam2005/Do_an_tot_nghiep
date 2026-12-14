# Đánh giá AI local trên PC Server bằng whichllm

Ngày kiểm tra: **14/12/2026**. Máy đích: **PAC-PC**, SSH alias `server-pc`, địa chỉ LAN `192.168.1.73`. Đây là máy chủ được kết nối qua SSH, không phải laptop mở Codex.

## Kết quả và phạm vi

Đã cài và chạy **whichllm 0.6.10** từ [Andyyyy64/whichllm](https://github.com/Andyyyy64/whichllm), ghim source commit `0ef6bb9b155d8f45f710b2cf670cff856c00639d`.

Upstream không có `SKILL.md`; đây là CLI đánh giá phần cứng/xếp hạng mô hình, chưa phải một agent skill. Không tạo skill giả hoặc nhận công cụ đã được nạp vào Codex/Antigravity.

Vị trí trên **máy chủ**:

- Cài đặt: `D:\AI-Tools\whichllm`.
- Chạy trực tiếp: `D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe`.
- Python riêng: `D:\AI-Tools\whichllm\python`, CPython **3.12.16**.
- Hướng dẫn: `D:\AI-Tools\whichllm\README.md`.
- Kết quả JSON: `D:\AI-Tools\whichllm\reports`.

Python dùng portable uv 0.13.15 để cài với `--no-bin --no-registry`, các dependency nằm trong venv riêng. Không sửa PATH global, không sửa môi trường ứng dụng bán lẻ, không đổi PowerShell execution policy. Script từ file bị policy hiện tại chặn nên lệnh sử dụng là file `.exe` trực tiếp.

## Phần cứng nhận diện thực tế

| Thành phần | Kết quả |
| --- | --- |
| GPU | NVIDIA GeForce RTX 3050, 6 GiB VRAM, NVML nhận diện |
| Bus bộ nhớ GPU | 96-bit, memory clock tối đa 7001 MHz |
| Băng thông GPU dùng để ước tính | 168,024 GB/s, suy từ thông số NVML |
| CPU | AMD Ryzen 3 3200G, 4 nhân |
| RAM | Khoảng 24 GB, khoảng 12,9 GiB khả dụng tại lượt kiểm whichllm |
| Băng thông RAM | Công cụ nhận định 38,4 GB/s; bài đo copy RAM của công cụ quan sát khoảng 28,6 GB/s |

`whichllm` ban đầu gán băng thông GPU 224 GB/s, tương ứng biến thể bus rộng hơn. Đã đối chiếu bus 96-bit qua NVML và chạy ranking với `--bandwidth 168.024`, không sửa driver, GPU clock hoặc mã nguồn công cụ.

Phép tính băng thông lý thuyết: `7001 × 2 × 96 / 8 / 1000 = 168,024 GB/s`. Đây không phải benchmark băng thông GPU thực tế.

## Đề xuất ban đầu cho Bán Lẻ Thông Minh

Các con số dưới đây là **ước tính của whichllm ở context 4096**, sau khi dùng băng thông GPU/RAM đã đối chiếu, dự phòng 1 GiB VRAM và giới hạn RAM offload 8 GiB. **Chưa tải trọng số hoặc chạy suy luận LLM.**

| Ứng viên | Lượng tử hóa | Dung lượng trọng số | Bộ nhớ runtime ước tính | Tốc độ sinh ước tính |
| --- | --- | --- | --- | --- |
| **Qwen3.5-4B** | **Q4_K_M** | 2,74 GB | 3,53 GiB, full GPU | 51,6 token/s |
| Qwen3.5-4B | Q6_K | 3,53 GB | 4,26 GiB, full GPU | 41,2 token/s |
| Gemma 3 4B IT | Q4_K_M | 2,49 GB | 3,00 GiB, full GPU | 56,1 token/s |

**Ưu tiên thử Qwen3.5-4B Q4_K_M**, context 4K và một yêu cầu đồng thời; Q6_K là phương án so sánh chất lượng với ít VRAM dự phòng hơn. Repo artifact mà công cụ đề xuất là `unsloth/Qwen3.5-4B-GGUF`.

Metadata công khai của Hugging Face đã được kiểm qua API: Q4_K_M có kích thước `2.740.937.888` byte, Q6_K `3.525.956.768` byte, khớp catalog. Chưa tải file GGUF; kiểm metadata không chứng minh khả năng nạp/chất lượng hoặc tốc độ inference.

Ranking general không đánh giá riêng tiếng Việt, tool calling, tính đúng số liệu hoặc chất lượng cố vấn bán lẻ. Cần benchmark trên workload của dự án trước khi chọn model dùng chính thức. Độ dài prompt, tốc độ đọc prompt, chế độ reasoning, concurrency và tải ứng dụng có thể làm thời gian phản hồi khác đáng kể các token/s ước tính.

## Bất thường phát hiện trong kết quả mặc định

Một dòng mặc định xếp `kaitchup/Qwen4-35B-A3B-chimachima-kaiPTQ` đứng đầu và nhận `full_gpu`, mặc dù báo file GGUF hơn 14 GB nhưng chỉ phân bổ khoảng 3,39 GB trọng số GPU. Hai thông tin không nhất quán, không đủ căn cứ để chọn cho GPU 6 GiB. Không chạy lệnh tải/serve do công cụ in cho dòng này.

Đã chạy lại với **`--evidence strict`** để chỉ nhận các kết quả có đối chiếu benchmark trực tiếp trong catalog; dòng trên bị loại. Bộ lọc này giảm rủi ro từ benchmark suy diễn, không tự đảm bảo mọi phép ước tính phần cứng đều đúng. Các dòng shortlist vẫn cần review/benchmark thực tế.

## Những lệnh đã chạy và kiểm chứng

Trên PC Server, dùng đúng executable cài riêng:

```powershell
D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe --version
D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe hardware --json
D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe --profile general --gpu-only --evidence strict --quant Q4_K_M --context-length 4096 --vram-headroom 1GB --ram-budget 8GB --bandwidth 168.024 --ram-bandwidth 28.6 --speed usable --top 8 --json
```

- Cài dependency: 26 package, `uv pip check` thành công, không xung đột.
- `--version`: `0.6.10`, exit 0.
- Hardware JSON: thành công; có bài đo copy RAM, không có bài benchmark suy luận mô hình.
- Sáu lượt ranking JSON: GPU 4K, GPU 8K, hybrid 4K, strict GPU 4K, strict GPU Q4 4K, strict hybrid 4K; tất cả exit 0, mỗi lượt có 8 dòng.
- Nguồn catalog: `index`, build `2026-12-13T17:50:28Z`, gồm nhiều nguồn benchmark có tuổi/phương pháp khác nhau. Đây không phải tất cả các điểm benchmark vừa được đo trên PC Server.
- 9router: HTTP **200**, listener `127.0.0.1:20128` giữ nguyên PID **3816** trước/sau. Không restart hoặc thay cấu hình gateway. Port3000/8000 không có listener trong baseline trên PC Server, không được tự khởi chạy/thay đổi trong nhiệm vụ này.
- Không cài inference engine, không tải model weights, không chạy `whichllm run` hoặc `whichllm bench`, không thêm credential hoặc tích hợp model vào ứng dụng.

Không chạy lại test ứng dụng Web/API vì không sửa code/runtime của ứng dụng.

## Bằng chứng và bước tiếp theo

Bản sao báo cáo đã được tải về workspace tại [evidence whichllm](orchestration/evidence/whichllm-serverpc-20261214/README.md). Các JSON trong cùng thư mục lưu cả ranking nguyên gốc, phần cứng và xác minh cài đặt. Manifest nguồn ghim commit và SHA-256 các archive; checksum binary uv được đối chiếu digest công bố của release.

Bước tiếp theo phù hợp là cài một inference runtime CUDA, tải Q4_K_M đã chọn, đo bộ nhớ, time-to-first-token, prompt/decode throughput và chất lượng trên câu hỏi bán lẻ có đáp án đối chiếu. Chưa thực hiện bước này trong đợt cài whichllm; không đổi AI đang phục vụ dự án sang model local từ kết quả xếp hạng đơn thuần.
