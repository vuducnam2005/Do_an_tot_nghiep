<div align="center">

<img src="apps/web/public/brand/logo-mark-512.png" alt="Bán Lẻ Thông Minh" width="92" />

# Bán Lẻ Thông Minh · Retail Decision AI

**Hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo**

*Đồ án tốt nghiệp · Kiến trúc Modular Monolith · Vận hành đa chi nhánh & Bán hàng đa kênh khép kín*

[![Live Admin](https://img.shields.io/badge/Admin_%26_BI-retail.ducnamdev.site-2563EB?style=for-the-badge&logo=vercel&logoColor=white)](https://retail.ducnamdev.site)
[![Live Storefront](https://img.shields.io/badge/Storefront-shop.ducnamdev.site-16A34A?style=for-the-badge&logo=shopify&logoColor=white)](https://shop.ducnamdev.site)

![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Modular_Monolith-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17%2F18-4169E1?logo=postgresql&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-Apache_Parquet-FFF000?logo=duckdb&logoColor=black)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML_Forecasting-F7931E?logo=scikitlearn&logoColor=white)
![Gemini AI](https://img.shields.io/badge/Gemini-Streaming_AI-8E75B2?logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Cloudflare_Tunnel-2496ED?logo=docker&logoColor=white)

</div>

---

## Mục lục

- [🎬 Video Giới Thiệu Tổng Thể Hệ Thống](#-video-giới-thiệu-tổng-thể-hệ-thống)
- [🎯 Tổng Quan & Vòng Lặp Quyết Định Khép Kín](#-tổng-quan--vòng-lặp-quyết-định-khép-kín)
- [🧠 Trung Tâm Trí Tuệ Hỗ Trợ Ra Quyết Định (6 Trụ Cột)](#-trung-tâm-trí-tuệ-hỗ-trợ-ra-quyết-định-6-trụ-cột)
- [📸 Toàn Cảnh Giao Diện Thực Tế](#-toàn-cảnh-giao-diện-thực-tế)
- [🧩 Danh Mục Phân Hệ & Tính Năng](#-danh-mục-phân-hệ--tính-năng)
- [🏗️ Kiến Trúc Hệ Thống & Tầng Dữ Liệu](#️-kiến-trúc-hệ-thống--tầng-dữ-liệu)
- [🔐 Bảo Mật & Phân Quyền 6 Vai Trò](#-bảo-mật--phân-quyền-6-vai-trò)
- [🛠️ Công Nghệ & Cấu Trúc Dự Án](#️-công-nghệ--cấu-trúc-dự-án)
- [🚀 Cài Đặt, Chạy Cục Bộ & Kiểm Thử](#-cài-đặt-chạy-cục-bộ--kiểm-thử)
- [📊 Nguồn Dữ Liệu, Tính Trung Thực Khoa Học & Giới Hạn](#-nguồn-dữ-liệu-tính-trung-thực-khoa-học--giới-hạn)
- [📚 Tài Liệu Kỹ Thuật Liên Quan](#-tài-liệu-kỹ-thuật-liên-quan)

---

## 🎬 Video Giới Thiệu Tổng Thể Hệ Thống

> **Phát tự động trực tiếp trên GitHub:** Toàn bộ hành trình vận hành thực tế từ **Tổng quan dòng tiền** → **Trung tâm Quyết định 6 trụ cột** → **Bộ tối ưu ngân sách** → **Mô phỏng What-if & Cố vấn AI streaming** → **Bảng điểm Auto-ROI** → **Nhập hàng trừ tiền & Điều chuyển Kho tổng 0 ₫** → **Dự báo ML** → **Phân tích Biên lãi** → **Trao đổi nội bộ** → **Cửa hàng Trực tuyến Omnichannel**.

<div align="center">

![Video giới thiệu tổng thể hệ thống Bán Lẻ Thông Minh](docs/media/retail-decision-ai-showcase.webp)

**[▶️ Mở / Tải bản Video HD đầy đủ (VP9 WebM · 1280×856 · 12 phân cảnh)](docs/media/retail-decision-ai-tour.webm)** &nbsp;·&nbsp; **[🌐 Mở Cổng Quản Trị](https://retail.ducnamdev.site)** &nbsp;·&nbsp; **[🛒 Mở Cửa Hàng Trực Tuyến](https://shop.ducnamdev.site)**

</div>

<details>
<summary><b>📋 Mục lục 12 phân cảnh trong video giới thiệu</b></summary>

1. **Tổng quan Kinh doanh (`/dashboard`)** — Doanh thu trực tiếp hôm nay, lãi gộp, dải Dòng tiền vận hành thực tế và cột việc cần xử lý ưu tiên điều chuyển.
2. **Trung tâm Hỗ trợ Quyết định (`/decisions`)** — 4 thẻ KPI chỉ huy phân màu, thanh Bộ tối ưu ngân sách và danh sách thẻ quyết định theo thác nước 3 tầng kèm huy hiệu tác động tiền mặt (`VND Impact`).
3. **Bộ Tối ưu Giỏ Quyết định Theo Ngân sách** — Tự động gom 100% hành động `0 ₫` và giải bài toán chọn danh mục nhập hàng lợi nhuận cao nhất trong đúng hạn mức tiền mặt.
4. **Mô phỏng What-if 0ms & Cố vấn AI Streaming** — Thanh kéo số lượng tính tức thì số ngày đủ bán & tiền mặt cần chi, kết hợp Google Gemini phân tích sống từng chữ theo 3 mục chuẩn.
5. **Bảng điểm Tự động Đo lường Hiệu quả (`Auto-ROI`)** — Tự động đối chiếu Trước → Sau cho mọi phiếu điều chuyển, phiếu nhập, đổi giá và xả tồn mà không cần nhập tay.
6. **Biểu mẫu Nhập hàng Điền sẵn 100% (`/purchasing`)** — Nhảy từ `/decisions` sang biểu mẫu điền sẵn đủ cơ sở, nhà cung cấp, số lượng, đơn giá, đối chiếu dòng tiền Trước → Sau và trừ quỹ ngay 1 chạm.
7. **Biểu mẫu Điều chuyển Kho tổng 0 ₫ (`/inventory?tab=transfers`)** — Điền sẵn kho xuất/nhận, sản phẩm, số lượng, phân bổ lô FEFO tự động và thực thi nguyên tử với chi phí mua mới `0 ₫`.
8. **Dự báo Nhu cầu Machine Learning (`/forecasting`)** — Dự báo 7/14/30 ngày kèm khoảng tin cậy 80% Split Conformal và sai số thực nghiệm đối chứng baseline.
9. **Phân tích Doanh thu, Giá vốn & Biên Lãi Gộp (`/analytics`)** — Biểu đồ diễn biến doanh thu–giá vốn–lãi gộp và biểu đồ thác nước lãi gộp trên tầng phân tích DuckDB + Parquet.
10. **Trao đổi Nội bộ & Chính sách Cơ sở (`/messages`)** — Kênh điều hành chuỗi và 5 cơ sở, tự động nhận chỉ đạo chính sách kèm xác nhận thi hành theo thời gian thực.
11. **Cửa hàng Trực tuyến Omnichannel (`shop.ducnamdev.site`)** — Đồng bộ tồn kho từng chi nhánh, giá bán thời gian thực, thanh toán VietQR, giỏ hàng và trợ lý mua sắm trực tuyến.
12. **Khuyến mãi & Xả lô Cận hạn Tự động (`shop.ducnamdev.site/sale`)** — Duyệt xả lô từ `/decisions` tự động kích hoạt ưu đãi minh bạch kèm đồng hồ đếm ngược ngay trên trang bán hàng.

</details>

---

## 🎯 Tổng Quan & Vòng Lặp Quyết Định Khép Kín

Các chuỗi bán lẻ đa chi nhánh thường gặp 4 nút thắt lớn: **số liệu rời rạc giữa quầy POS và kênh trực tuyến**, **nhập mua mới tốn tiền mặt trong khi Kho tổng hoặc cơ sở khác đang dư hàng**, **đề xuất phân tích nằm trên giấy không biến thành phiếu vận hành**, và **không đo được hiệu quả tài chính sau khi quyết định**.

**Bán Lẻ Thông Minh (Retail Decision AI)** giải quyết triệt để bằng một **vòng lặp vận hành khép kín thời gian thực**:

```mermaid
flowchart LR
    A["🛒 POS & Website<br/>shop.ducnamdev.site"] --> B["🐘 PostgreSQL<br/>Sổ kho · Lô FEFO · Dòng tiền"]
    B --> C["🏞️ Medallion Lakehouse<br/>Bronze → Silver → Gold"]
    C --> D["📈 Dự báo ML<br/>Ridge · HGB · Conformal"]
    D --> E["🧠 Trung tâm Quyết định<br/>/decisions (6 Trụ cột)"]
    E --> F["⚡ Thực thi 1 chạm<br/>Điều chuyển 0₫ · Nhập hàng<br/>Đổi giá · Xả lô lên Shop"]
    F --> G["📢 Chỉ đạo /messages<br/>& Đồng bộ shop.ducnamdev.site"]
    F --> H["🏆 Auto-ROI Scoreboard<br/>Đo lường Trước → Sau"]
    H -.-> E
```

---

## 🧠 Trung Tâm Trí Tuệ Hỗ Trợ Ra Quyết Định (6 Trụ Cột)

Phân hệ cốt lõi `/decisions` được thiết kế với chiều sâu thuật toán tối ưu nguồn vốn và khả năng thực thi tác động trực tiếp 100% lên hệ thống:

| Trụ cột | Nội dung triển khai thực tế | Giá trị nghiệp vụ & Học thuật |
|---|---|---|
| **1. Bộ não 3 tầng Sức bán & Thác nước 3 tầng Tối ưu vốn** | Động cơ tính sức bán 3 tầng minh bạch (**Dự báo ML** → **Nhịp bán thực tế** gộp đơn POS + đơn trực tuyến với cửa sổ `[7, 30]` ngày → **Ước tính chuẩn chuỗi/định mức**) loại bỏ hoàn toàn dấu `—`. Thác phân bổ ưu tiên nghiêm ngặt: **① Kho tổng (`0 ₫`) → ② Cơ sở anh em đang dư `≥ 45 ngày` (`0 ₫`) → ③ Nhập mới từ NCC (`−VND`)**, kèm huy hiệu **VND Impact** và **tín hiệu khách chờ mua online**. | Bảo vệ doanh thu đứt hàng nhưng không lãng phí tiền mặt mua ngoài khi nội bộ còn hàng dư. |
| **2. Thực thi khép kín thật 100% cho cả 5 loại quyết định** | Bấm **Điều chuyển** nhảy sang `/inventory?tab=transfers` điền sẵn 100% + thực thi nguyên tử 1 chạm (`quick-execute`, chọn lô FEFO, `0 ₫`). Bấm **Nhập hàng** nhảy sang `/purchasing` mở modal điền sẵn 100% + bảng đối chiếu **Dòng tiền & Tồn kho Trước → Sau**, duyệt là trừ quỹ (`SupplierPaymentDisbursement`) tức thì. Duyệt **Đổi giá** cập nhật thật `Product.selling_price` + `ProductPriceAudit` (có nút **Hoàn tác giá**). Duyệt **Xả lô** mở thẳng ưu đãi thật lên `shop.ducnamdev.site`. Duyệt **Nâng định mức** cập nhật thật `StockBalance.reorder_level`. | Chuyển hóa 100% khuyến nghị thành thay đổi thực tế trên tồn kho, tiền mặt, giá bán và trang bán hàng. |
| **3. Bộ tối ưu giỏ quyết định theo ngân sách tiền mặt** | Endpoint `POST /optimize-batch` & `POST /execute-batch` gom toàn bộ hành động `0 ₫`, đồng thời xếp hạng các mặt hàng cần mua mới theo hệ số hiệu quả vốn `(trọng số khẩn cấp × lãi gộp bảo vệ) / chi phí nhập`, giải bài toán phân bổ ngân sách đảm bảo `Σ chi mua mới ≤ budget_vnd`, cho chỉnh sửa từng dòng và **Duyệt thực thi gộp 1 chạm**. | Giải quyết bài toán tối ưu tổ hợp dưới ràng buộc ngân sách tiền mặt cho chủ doanh nghiệp. |
| **4. Mô phỏng `What-If` 0ms & Cố vấn AI Streaming từng chữ** | Thanh kéo tương tác ngay trong ngăn căn cứ tính tức thì ngày đủ bán mới, tiền mặt cần chi (`0 ₫` trong tầm tồn nội bộ), lãi gộp và cảnh báo tồn > 45 ngày. Nút **Nhờ AI phân tích sâu** mở luồng SSE không đệm (`/ai-advise/stream`) truyền trực tiếp lời khuyên từ Google Gemini grounded trên hồ sơ thật + kịch bản What-if đang kéo (kèm fallback định lượng chuẩn nếu gateway bận). | Kết hợp trực quan hóa độ nhạy tham số tức thì với trợ lý ngôn ngữ tự nhiên có căn cứ số liệu. |
| **5. Bảng điểm Tự động Đo lường Hiệu quả (`Auto-ROI`)** | Tự động quét phiếu điều chuyển, phiếu nhập, lịch sử đổi giá và chiến dịch xả tồn trong `7 / 30 ngày`, đối chiếu tự động dữ liệu tồn kho & doanh thu thực tế Trước → Sau: tổng số quyết định, vốn tiết kiệm nhờ điều chuyển (`+VND`), doanh thu phát sinh sau quyết định và số mặt hàng thoát rủi ro. | Khép kín vòng phản hồi quản trị dựa trên bằng chứng thực nghiệm mà không cần nhập liệu thủ công. |
| **6. Giao diện Chỉ huy & Thông báo Cơ sở Thời gian thực** | 4 thẻ KPI phân màu trên đầu `/decisions`, liên thông tức thì với `Trao đổi nội bộ → Kế hoạch & Chính sách` (`/messages`) kèm xung cập nhật Real-Time tới đúng Quản lý cơ sở chịu trách nhiệm. | Đọc hiểu toàn chuỗi trong 3 giây, phối hợp đồng bộ từ Ban điều hành xuống từng chi nhánh. |

---

## 📸 Toàn Cảnh Giao Diện Thực Tế

*Toàn bộ ảnh bên dưới được chụp trực tiếp từ hệ thống đang chạy thật tại `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`.*

### A. Trung Tâm Hỗ Trợ Ra Quyết Định Khép Kín (`/decisions`)

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/showcase/02-decisions-command.png" alt="Trung tâm Hỗ trợ Quyết định — 4 KPI & Thác nước 3 tầng" />
      <p align="center"><b>1. Trung tâm Quyết định (`/decisions`)</b><br/><sub>4 thẻ KPI phân màu · Thanh tối ưu ngân sách · Thẻ Điều chuyển Kho tổng 0 ₫ & VND Impact</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/showcase/03-decisions-optimizer.png" alt="Bộ tối ưu giỏ quyết định theo ngân sách" />
      <p align="center"><b>2. Bộ Tối Ưu Giỏ Quyết Định Theo Ngân Sách</b><br/><sub>Gom 56 hành động 0 ₫ + 3 lệnh mua tối ưu (−653K ≤ 20 tr) · Duyệt thực thi gộp 1 chạm</sub></p>
    </td>
  </tr>
  <tr>
    <td>
      <img src="docs/screenshots/showcase/04-decisions-whatif-ai.png" alt="Mô phỏng What-if 0ms và Cố vấn AI streaming" />
      <p align="center"><b>3. Mô Phỏng What-if & Cố Vấn AI Streaming</b><br/><sub>Thanh kéo số lượng 0 độ trễ · Gemini AI phân tích sống từng chữ theo 3 mục chuẩn</sub></p>
    </td>
    <td>
      <img src="docs/screenshots/showcase/05-decisions-roi.png" alt="Bảng điểm tự động đo lường hiệu quả Auto-ROI" />
      <p align="center"><b>4. Bảng Điểm Tự Động Đo Lường Hiệu Quả (Auto-ROI)</b><br/><sub>Tự động thống kê quyết định đã thực thi, vốn tiết kiệm (+377,8 tr) & doanh thu sau quyết định</sub></p>
    </td>
  </tr>
</table>

### B. Thực Thi Khép Kín: Dòng Tiền, Nhập Hàng, Điều Chuyển 0 ₫ & Phân Tích Lãi Gộp

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/showcase/01-dashboard.png" alt="Tổng quan kinh doanh và dòng tiền trực tiếp" />
      <p align="center"><b>5. Tổng Quan Kinh Doanh & Dòng Tiền Trực Tiếp (`/dashboard`)</b><br/><sub>Doanh thu thuần hôm nay · Lãi gộp · Dải Dòng tiền vận hành thực tế · Biểu đồ theo chi nhánh & theo giờ</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/showcase/06-purchasing-prefilled.png" alt="Biểu mẫu nhập hàng điền sẵn 100% và trừ tiền ngay" />
      <p align="center"><b>6. Biểu Mẫu Nhập Hàng Điền Sẵn 100% (`/purchasing`)</b><br/><sub>Tự do chỉnh SL/giá · Gợi ý chuyển sang Điều chuyển 0 ₫ · Duyệt trừ quỹ ngay lập tức</sub></p>
    </td>
  </tr>
  <tr>
    <td>
      <img src="docs/screenshots/showcase/07-inventory-transfer-prefilled.png" alt="Biểu mẫu điều chuyển kho tổng điền sẵn 0 đồng" />
      <p align="center"><b>7. Biểu Mẫu Điều Chuyển 0 ₫ Điền Sẵn (`/inventory?tab=transfers`)</b><br/><sub>Tự động điền Kho tổng → Cơ sở · Đối chiếu tồn 2 kho Trước → Sau · Phân bổ lô FEFO</sub></p>
    </td>
    <td>
      <img src="docs/screenshots/showcase/09-analytics.png" alt="Phân tích doanh thu giá vốn và lãi gộp" />
      <p align="center"><b>8. Phân Tích Doanh Thu, Giá Vốn & Biên Lãi (`/analytics`)</b><br/><sub>Tách biệt Lãi gộp kế toán và Dòng tiền vận hành · Biểu đồ thác nước lãi gộp toàn chuỗi</sub></p>
    </td>
  </tr>
</table>

### C. Dự Báo ML, Điều Hành Nội Bộ, Cửa Hàng Trực Tuyến & Giao Diện Di Động

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/showcase/08-forecasting.png" alt="Dự báo nhu cầu Machine Learning" />
      <p align="center"><b>9. Dự Báo Nhu Cầu Machine Learning (`/forecasting`)</b><br/><sub>Dự báo 7/14/30 ngày · Khoảng tin cậy 80% Split Conformal · Cảnh báo khoảng trống dữ liệu minh bạch</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/showcase/10-messages.png" alt="Trao đổi nội bộ và chỉ đạo chính sách cơ sở" />
      <p align="center"><b>10. Trao Đổi Nội Bộ & Chính Sách Cơ Sở (`/messages`)</b><br/><sub>Kết nối Ban điều hành chuỗi & 5 chi nhánh · Chỉ đạo chính sách có xác nhận thi hành</sub></p>
    </td>
  </tr>
  <tr>
    <td>
      <img src="docs/screenshots/showcase/11-storefront-home.png" alt="Cửa hàng trực tuyến Omnichannel" />
      <p align="center"><b>11. Cửa Hàng Trực Tuyến (`shop.ducnamdev.site`)</b><br/><sub>Chọn cơ sở giao hàng · Tồn kho & giá đồng bộ thực tế · Thanh toán VietQR · Trợ lý mua sắm AI</sub></p>
    </td>
    <td>
      <img src="docs/screenshots/showcase/12-storefront-sale.png" alt="Trang khuyến mãi và xả lô cận hạn trên Shop" />
      <p align="center"><b>12. Khuyến Mãi & Xả Lô Cận Hạn Trực Tuyến (`/sale`)</b><br/><sub>Ưu đãi xả tồn từ `/decisions` hiển thị tức thì kèm đồng hồ đếm ngược & kho voucher</sub></p>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/screenshots/showcase/13-mobile-decisions.png" alt="Giao diện di động responsive của trang Hỗ trợ quyết định" width="320" />
      <p align="center"><b>13. Trải Nghiệm Responsive Trên Điện Thoại (`390×844`)</b><br/><sub>Dải chi nhánh cuộn ngang mượt · 4 thẻ KPI & Bộ tối ưu ngân sách hiển thị sắc nét, không tràn ngang</sub></p>
    </td>
  </tr>
</table>

---

## 🧩 Danh Mục Phân Hệ & Tính Năng

| Phân hệ | Đường dẫn | Năng lực cốt lõi đã triển khai |
|---|---|---|
| **Tổng quan Điều hành** | `/dashboard` | KPI Doanh thu thuần, Lãi gộp, Đơn hoàn tất theo thời gian thực (`SSE Live Today`), Dải Dòng tiền vận hành (`Thu bán hàng − Chi nhập hàng`), biểu đồ so sánh chi nhánh & khung giờ, cột cảnh báo gắn nút Điều chuyển ưu tiên. |
| **Trung tâm Quyết định** | `/decisions` | 6 trụ cột khép kín: 4 KPI chỉ huy, Thác nước 3 tầng (`Kho tổng → Cơ sở dư → NCC`), VND Impact, Bộ tối ưu ngân sách & duyệt gộp, Mô phỏng What-if 0ms + Cố vấn AI SSE, thực thi thật đổi giá/xả lô/định mức, Bảng điểm Auto-ROI. |
| **Nhập hàng & Dòng tiền** | `/purchasing` | Nhập kho nhanh 1 chạm điền sẵn từ `/decisions`, tự động ghi sổ phiếu chi `SupplierPaymentDisbursement`, quản lý công nợ NCC, đối chiếu dòng tiền Trước → Sau, đồng bộ điều khoản nhà cung cấp & giá vốn WAC. |
| **Sản phẩm, Sổ kho & Lô FEFO** | `/products`, `/inventory` | Danh mục chuẩn mã `SPxxxx`, bảng giá theo chi nhánh/kênh, sổ kho kép (`StockLedgerEntry`), điều chuyển nhanh 1 chạm chuẩn FEFO (`0 ₫`), kiểm kê, theo dõi lô cận hạn & mở sổ tồn đầu kỳ. |
| **Bán hàng & Đơn trực tuyến** | `/sales`, `/orders` | Bán hàng tại quầy POS, nhập file CSV/Excel 2 bước có tiến trình nền `SalesImportWorker`, điều phối đơn đặt từ website (nhận tại cửa hàng / giao hàng / đối soát chuyển khoản VietQR). |
| **Phân tích, Dự báo & Báo cáo** | `/analytics`, `/forecasting`, `/advisor`, `/reports` | Phân tích doanh thu–giá vốn–biên lãi trên DuckDB/Parquet, dự báo ML (`Ridge`, `HistGradientBoosting`, `Croston-SBA`) kèm khoảng tin cậy 80% Split Conformal, cố vấn kinh doanh & xuất báo cáo Excel/CSV. |
| **Trợ lý AI & Trao đổi nội bộ** | `/assistant`, `/messages` | Hội thoại tiếng Việt streaming với công cụ truy vấn số liệu sống và đối chiếu dẫn chứng; hệ thống nhắn tin nội bộ theo chi nhánh, ban hành chỉ đạo chính sách & CSKH đa phương tiện. |
| **Cửa hàng Trực tuyến** | `shop.ducnamdev.site` | Website mua sắm khách hàng (Next.js độc lập): chọn chi nhánh gần nhất, tìm kiếm thông minh, giỏ hàng, voucher/combo, ưu đãi xả lô cận hạn FEFO, theo dõi đơn hàng, đánh giá dịch vụ & CSKH trực tuyến. |
| **Quản trị & Vận hành** | `/organization`, `/settings`, `/ops`, `/website-admin` | Quản lý cơ cấu 5 chi nhánh + Kho tổng, tài khoản & phân quyền chi tiết, nhật ký kiểm toán tập trung (`CentralAuditEvent`), quản trị nội dung website & kiểm tra chất lượng dữ liệu. |

---

## 🏗️ Kiến Trúc Hệ Thống & Tầng Dữ Liệu

Hệ thống vận hành theo kiến trúc **Modular Monolith** trên một Backend Python/FastAPI duy nhất phục vụ đồng thời Cổng Quản trị (`/api/v1`), Cửa hàng Trực tuyến và sẵn sàng dùng chung hợp đồng API cho ứng dụng di động trong tương lai.

```mermaid
flowchart TB
    subgraph Clients["Ứng Dụng Phía Người Dùng"]
        AdminWeb["🖥️ Cổng Quản trị & BI<br/>Next.js 16 · retail.ducnamdev.site"]
        ShopWeb["🛒 Cửa hàng Trực tuyến<br/>Next.js 16 · shop.ducnamdev.site"]
        MobileFuture["📱 Mobile App (Lộ trình)<br/>React Native · Dùng chung /api/v1"]
    end

    subgraph Edge["Cổng Bảo Mật & BFF"]
        Tunnel["☁️ Cloudflare Named Tunnel<br/>HTTPS TLS + Proxy"]
        BFF["🛡️ Next.js BFF Proxy<br/>Cookie HttpOnly · CSRF Origin · SSE Unbuffered"]
    end

    subgraph API["⚙️ FastAPI Modular Monolith (/api/v1)"]
        CoreOps["auth · rbac · org · sales · products<br/>inventory (FEFO) · purchasing (Cashflow)"]
        Commerce["commerce · pricing · vouchers<br/>vietqr · cskh · messaging · realtime pulse"]
        Intel["analytics · reports · ml forecasting<br/>decisions (6 Pillars) · ai streaming"]
    end

    subgraph Storage["Tầng Lưu Trữ Tách Biệt OLTP / OLAP"]
        PG[("🐘 PostgreSQL 17/18<br/>Vận hành OLTP · ACID · SELECT FOR UPDATE")]
        subgraph Lake["🏞️ Lightweight Medallion Lakehouse (DuckDB + Parquet)"]
            B["🥉 Bronze<br/>File gốc + SHA-256"] --> S["🥈 Silver<br/>Làm sạch + Rejected"] --> G["🥇 Gold<br/>Snapshot phiên bản"]
        end
    end

    LLM["🤖 Google Gemini<br/>qua OpenAI-compatible Local Gateway"]

    AdminWeb & ShopWeb --> Tunnel --> BFF --> API
    MobileFuture -.-> API
    CoreOps & Commerce --> PG
    Intel --> PG
    Intel --> G
    Intel -.-> LLM
```

### Tách biệt rõ Tầng Vận hành & Tầng Phân tích
- **Operational Layer (PostgreSQL + SQLAlchemy 2.0 + Alembic):** Lưu toàn bộ giao dịch nghiệp vụ cần toàn vẹn ACID (`auth_users`, `products`, `stock_balances`, `stock_ledger_entries`, `inventory_lots`, `stock_transfers`, `goods_receipts`, `supplier_payment_disbursements`, `commerce_orders`, `decision_proposals`, `msg_policy_directives`, `central_audit_events`). Các thao tác nhạy cảm về tồn kho và tiền mặt đều khóa dòng (`SELECT ... FOR UPDATE`), dùng `pg_advisory_xact_lock` và `idempotency_key` chống chạy trùng.
- **Analytical Layer (Lightweight Medallion Lakehouse: DuckDB + Apache Parquet):** Tách riêng 3 lớp `Bronze → Silver → Gold` theo `source_namespace`, chạy nền qua `SalesImportWorker`, không chặn HTTP request và chỉ chuyển đổi snapshot Gold sau khi vượt qua bước kiểm định dữ liệu.
- **Machine Learning & Grounded AI:**
  - Huấn luyện và đánh giá dự báo theo chuỗi thời gian không rò rỉ dữ liệu tương lai (`target-aware`, đặc trưng độ trễ dịch chuyển, đối chứng bắt buộc với các baseline Naive / Seasonal Naive / Moving Average, khoảng tin cậy Split Conformal 80%).
  - Mọi lời khuyên từ LLM đều đi kèm dữ liệu thật truy xuất từ hệ thống, stream trực tiếp qua SSE không đệm, có phương án fallback định lượng và gắn nhãn trạng thái `UNVERIFIED_LLM_OUTPUT` trong metadata API.

---

## 🔐 Bảo Mật & Phân Quyền 6 Vai Trò

Hệ thống áp dụng nguyên tắc **quyền tối thiểu (least privilege)** và **từ chối mặc định (deny-by-default)** tại tầng Backend cho mọi API dữ liệu, tài liệu, hội thoại và tệp đính kèm:

```mermaid
flowchart LR
    Admin["👑 admin<br/>Toàn quyền chuỗi & hệ thống"] --> Manager["🧑‍💼 manager<br/>Điều hành chuỗi, duyệt chính sách"]
    Manager --> BranchMgr["🏪 branch_manager<br/>Quản lý trong phạm vi chi nhánh được giao"]
    BranchMgr --> BranchStaff["🧾 branch_staff<br/>Bán hàng & xử lý đơn tại quầy"]
    Manager --> Analyst["📊 analyst<br/>Phân tích, dự báo, đề xuất quyết định"]
    Analyst --> Viewer["👁️ viewer<br/>Chỉ xem — ẩn toàn bộ giá vốn & biên lãi"]
```

- **Tách biệt danh tính:** Tài khoản khách hàng trên `shop.ducnamdev.site` hoàn toàn tách biệt khỏi tài khoản nhân sự nội bộ trên `retail.ducnamdev.site`.
- **Kiểm soát phạm vi chi nhánh (`UserLocationScope`):** Quản lý cơ sở không thể tự ý rút hàng từ Kho tổng (`403 Forbidden`) hay xem/sửa phiếu của chi nhánh khác.
- **Ẩn giá vốn tuyệt đối (`finance:view_cost`):** Tài khoản không có quyền xem giá vốn nhận giá trị `null` cho toàn bộ trường chi phí, vốn tiết kiệm, giá nhập và biên lãi ngay từ tầng Backend.
- **Bảo vệ phiên & thanh toán:** Mật khẩu băm Argon2id, phiên lưu cookie `HttpOnly` + kiểm tra `Origin` chống CSRF, giới hạn tốc độ truy cập công khai, giá và tổng tiền đơn hàng luôn do server tính toán, đối soát thanh toán có kiểm tra chữ ký và chống xử lý trùng.

---

## 🛠️ Công Nghệ & Cấu Trúc Dự Án

### Công nghệ chính

| Lớp | Công nghệ |
|---|---|
| **Frontend Quản trị & Cửa hàng** | Next.js 16 (App Router + Turbopack), React 19, TypeScript `strict`, Tailwind CSS 4, shadcn/ui, Lucide Icons, Recharts |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, Uvicorn, SSE Real-Time Pulse |
| **Cơ sở dữ liệu & Lakehouse** | PostgreSQL 17/18, SQLAlchemy 2.0, Alembic (79+ migrations), psycopg 3, DuckDB, Apache Parquet |
| **Học máy & AI** | Pandas, NumPy, scikit-learn (Ridge, HistGradientBoosting), Joblib, Google Gemini Streaming |
| **Hạ tầng & Kiểm thử** | Docker Compose, Cloudflare Named Tunnel, pytest (PostgreSQL integration), Node test runner, ESLint, Playwright |

### Cấu trúc thư mục

```text
Do_an_tot_nghiep/
├── apps/
│   ├── web/                       # Cổng Quản trị & Phân tích (Next.js 16 · retail.ducnamdev.site)
│   │   ├── src/app/               # App Router pages + BFF /api/v1 & SSE stream routes
│   │   ├── src/components/        # UI modules (decisions, purchasing, inventory, dashboard, messages...)
│   │   └── tests/unit/            # 153+ Unit tests (BFF allowlist, helpers, formatters)
│   └── storefront/                # Cửa hàng Trực tuyến Omnichannel (Next.js 16 · shop.ducnamdev.site)
├── services/
│   └── api/                       # Backend FastAPI Modular Monolith
│       ├── app/
│       │   ├── modules/           # auth, organization, products, inventory, purchasing, sales,
│       │   │                      # analytics, recommendations (6 pillars), replenishment,
│       │   │                      # commerce, marketing, messaging, realtime, audit, ops...
│       │   ├── data_pipeline/     # Lightweight Medallion Lakehouse (Bronze -> Silver -> Gold)
│       │   ├── ml/                # Feature engineering, training, evaluation, conformal bands
│       │   └── ai/                # Grounded streaming AI advisor, live tools, guardrails
│       ├── migrations/            # Alembic migrations quản lý schema PostgreSQL
│       └── tests/                 # Bộ kiểm thử tích hợp PostgreSQL (pytest)
├── docs/
│   ├── media/                     # Video & animated walkthrough phục vụ trình bày hệ thống
│   ├── screenshots/showcase/      # 13 ảnh chụp màn hình độ phân giải cao từ bản triển khai thật
│   └── ...                        # Kiến trúc, Thiết kế, Hướng dẫn triển khai & Tài liệu đồ án
├── infra/                         # Cấu hình Docker Compose & triển khai sản phẩm
└── scripts/                       # Công cụ phát triển, đồng bộ, kiểm thử & vận hành
```

---

## 🚀 Cài Đặt, Chạy Cục Bộ & Kiểm Thử

### Yêu cầu môi trường
- **Git** ≥ 2.40 · **Node.js** ≥ 20 · **Python** ≥ 3.11 (khuyến nghị 3.12) · **PostgreSQL** 17/18 (hoặc Docker Desktop).

### 1. Clone dự án và cài đặt phụ thuộc

```powershell
git clone https://github.com/vuducnam2005/Do_an_tot_nghiep.git
cd Do_an_tot_nghiep

# Cài đặt Backend Python
python -m venv services/api/.venv
services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt -r services/api/requirements-ai.txt

# Cài đặt Frontend Quản trị & Cửa hàng Trực tuyến
Set-Location apps/web; npm.cmd ci; Set-Location ../..
Set-Location apps/storefront; npm.cmd ci; Set-Location ../..
```

### 2. Khởi tạo cơ sở dữ liệu & tài khoản quản trị

```powershell
Copy-Item .env.example .env
services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m alembic upgrade head
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.modules.auth.cli create-admin --username admin
```

### 3. Nạp tầng dữ liệu Lakehouse, huấn luyện mô hình ML và chạy hệ thống

```powershell
# Pipeline Medallion Bronze -> Silver -> Gold
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.data_pipeline.cli run --source data/demo_sales.csv --classification DEMO_SYNTHETIC_DATA

# Huấn luyện mô hình dự báo nhu cầu
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.ml.cli train --active-snapshot --models-dir data/models/student_retail_v2_1 --seed 42

# Khởi chạy Backend (127.0.0.1:8000) & Web App (127.0.0.1:3000)
.\scripts\dev.ps1 -ApiEnvFile .env.auth.local
```

### 4. Kiểm thử tự động

```powershell
# Kiểm thử tích hợp Backend trên PostgreSQL thật
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m pytest -v tests/recommendations/test_ultimate_closed_loop_decision_intelligence.py tests/recommendations/test_decisions_smart_transfer_first_and_cash_deduction.py tests/recommendations/test_policy_board.py

# Kiểm thử Frontend (Unit Tests + TypeScript + ESLint + Next.js Production Build)
Set-Location apps/web
node --import ./tests/alias.mjs --test tests/unit/*.test.mjs
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run build
```

---

## 📊 Nguồn Dữ Liệu, Tính Trung Thực Khoa Học & Giới Hạn

- **Phân loại nguồn dữ liệu:** Hệ thống hiện vận hành trên tập dữ liệu bán lẻ tổng hợp có cấu trúc (`DEMO_SYNTHETIC_DATA`) mô phỏng chuỗi 5 chi nhánh bán lẻ + 1 Kho trung tâm tại Hà Nội với danh mục đa ngành hàng, lô hạn dùng và đơn hàng đa kênh. Đây **không phải dữ liệu kinh doanh thật** của doanh nghiệp; hệ thống lưu trữ minh bạch trường phân loại dữ liệu trong metadata API, lineage và sẵn sàng tiếp nhận dữ liệu doanh nghiệp thật qua quy trình nhập CSV/Excel 2 bước.
- **Minh bạch phương pháp dự báo & AI:** Tách biệt rõ số liệu từ mô hình học máy (`Dự báo nhu cầu ML`), nhịp bán thực tế (`Nhịp bán thực tế`) và ước tính chuẩn khi mặt hàng mới chưa đủ chuỗi quan sát (`Sức bán ước tính`). Các đề xuất từ mô hình ngôn ngữ lớn (Gemini) luôn là công cụ tham mưu có dẫn chứng số liệu và yêu cầu con người rà soát trước khi phê duyệt.
- **Phạm vi chưa triển khai:** Ứng dụng di động (`apps/mobile`) chưa được khởi tạo trong phạm vi hiện tại; toàn bộ API nghiệp vụ đã được thiết kế chuẩn REST `/api/v1` độc lập với giao diện Web để tái sử dụng trực tiếp khi mở rộng sang Mobile.

---

## 📚 Tài Liệu Kỹ Thuật Liên Quan

| Tài liệu | Nội dung |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc tổng thể Modular Monolith & Luồng dữ liệu |
| [docs/DATA_ARCHITECTURE.md](docs/DATA_ARCHITECTURE.md) | Kiến trúc Lightweight Medallion Lakehouse (DuckDB + Parquet) |
| [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) | Cơ chế xác thực, phiên làm việc và phân quyền RBAC |
| [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | Hệ thống thiết kế giao diện & Design Tokens |
| [docs/GEMINI_AI_ARCHITECTURE.md](docs/GEMINI_AI_ARCHITECTURE.md) | Kiến trúc Trợ lý AI có dẫn chứng & streaming |
| [docs/RETAIL_DOMAIN_SETUP.md](docs/RETAIL_DOMAIN_SETUP.md) | Cấu hình triển khai Docker & Cloudflare Tunnel trên `server-pc` |
| [docs/acceptance/USER_GUIDE.md](docs/acceptance/USER_GUIDE.md) | Hướng dẫn sử dụng chi tiết các phân hệ |
| [docs/acceptance/RESEARCH_LIMITATIONS.md](docs/acceptance/RESEARCH_LIMITATIONS.md) | Các giới hạn nghiên cứu & định hướng phát triển |

---

<div align="center">

**Đồ án tốt nghiệp · Bán Lẻ Thông Minh (Retail Decision AI)**  
Thực hiện bởi **Vũ Đức Nam** · [retail.ducnamdev.site](https://retail.ducnamdev.site) · [shop.ducnamdev.site](https://shop.ducnamdev.site)

</div>
