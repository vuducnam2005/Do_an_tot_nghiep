<div align="center">

<img src="apps/web/public/brand/logo-mark-512.png" alt="Bán Lẻ Thông Minh" width="96" />

# Bán Lẻ Thông Minh

**Hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo**

*Đồ án tốt nghiệp*

![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-Parquet-FFF000?logo=duckdb&logoColor=black)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.5-F7931E?logo=scikitlearn&logoColor=white)

</div>

---

## Mục lục

- [Giới thiệu](#giới-thiệu)
- [Giao diện](#giao-diện)
- [Tính năng chính](#tính-năng-chính)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Công nghệ sử dụng](#công-nghệ-sử-dụng)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Cài đặt và chạy](#cài-đặt-và-chạy)
- [Kiểm thử](#kiểm-thử)
- [Dữ liệu và giới hạn](#dữ-liệu-và-giới-hạn)
- [Tài liệu liên quan](#tài-liệu-liên-quan)

---

## Giới thiệu

Các cửa hàng bán lẻ vừa và nhỏ thường có dữ liệu bán hàng nằm rải rác trong file Excel hoặc phần mềm POS, nhưng lại thiếu công cụ để biến dữ liệu đó thành quyết định cụ thể: nên nhập thêm hàng gì, doanh thu tuần tới ra sao, mặt hàng nào đang bán chậm.

**Bán Lẻ Thông Minh** giải quyết bài toán đó bằng một chuỗi xử lý khép kín:

```mermaid
flowchart LR
    A[📥 Nhập dữ liệu<br/>CSV / Excel] --> B[🧹 Kiểm tra &<br/>chuẩn hóa]
    B --> C[📦 Sản phẩm &<br/>tồn kho]
    C --> D[📊 Phân tích<br/>doanh thu]
    D --> E[📈 Dự báo<br/>7 ngày tới]
    E --> F[💡 Hỗ trợ<br/>quyết định]
    F --> G[🤖 Giải thích<br/>bằng AI]
    G --> H[📄 Báo cáo &<br/>xuất tệp]
```

---

## Giao diện

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/login.png" alt="Đăng nhập" /><p align="center"><b>Đăng nhập</b></p></td>
    <td width="50%"><img src="docs/screenshots/dashboard.png" alt="Tổng quan kinh doanh" /><p align="center"><b>Tổng quan kinh doanh</b></p></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/sales.png" alt="Đơn bán và nhập liệu" /><p align="center"><b>Đơn bán & Nhập liệu</b></p></td>
    <td><img src="docs/screenshots/forecasting.png" alt="Dự báo nhu cầu" /><p align="center"><b>Dự báo nhu cầu</b></p></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/decisions.png" alt="Hỗ trợ quyết định" /><p align="center"><b>Hỗ trợ quyết định</b></p></td>
    <td><img src="docs/screenshots/assistant.png" alt="Trợ lý phân tích AI" /><p align="center"><b>Trợ lý phân tích AI</b></p></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/reports.png" alt="Báo cáo và xuất tệp" /><p align="center"><b>Báo cáo & Xuất tệp</b></p></td>
    <td align="center"><img src="docs/screenshots/mobile.png" alt="Giao diện trên điện thoại" width="45%" /><p align="center"><b>Hiển thị trên điện thoại</b></p></td>
  </tr>
</table>

---

## Tính năng chính

| Nhóm | Màn hình | Chức năng |
|---|---|---|
| 🏠 **Tổng quan** | `/dashboard` | KPI doanh thu, số đơn, sản lượng, giá trị đơn trung bình; biểu đồ xu hướng kèm dự báo; cơ cấu theo danh mục |
| 🗂️ **Dữ liệu & Sản phẩm** | `/sales` | Tra cứu đơn hàng, tạo đơn bán, nhập file CSV/Excel theo 2 bước (xem trước rồi xác nhận) |
| | `/data-quality` | Báo cáo chất lượng dữ liệu, tách riêng bản ghi lỗi thay vì xóa âm thầm |
| | `/products` | Danh mục sản phẩm, tồn kho theo từng kho/cửa hàng, điều chỉnh tồn có ghi nhật ký |
| 📊 **Phân tích & Báo cáo** | `/analytics` | Phân tích doanh thu theo thời gian, danh mục, chi nhánh, kênh bán |
| | `/reports` | Báo cáo theo ngày/tuần/tháng, theo sản phẩm, chi nhánh; xuất Excel, CSV, in PDF |
| 📈 **Dự báo & Quyết định** | `/forecasting` | Dự báo doanh thu, sản lượng, số đơn cho 7/14/30 ngày tới, có khoảng tin cậy và so sánh với mô hình cơ sở |
| | `/decisions` | Cảnh báo tồn kho thấp, biến động bất thường, đề xuất nhập hàng và luồng phê duyệt |
| 🤖 **Trợ lý AI** | `/assistant` | Hỏi đáp bằng tiếng Việt về số liệu kinh doanh; mỗi câu trả lời kèm dẫn chứng số liệu từ hệ thống |
| ⚙️ **Quản trị** | `/settings`, `/organization`, `/audit`, `/ops` | Tài khoản, phân quyền, chi nhánh, nhật ký thao tác, giám sát hệ thống |

### Phân quyền 4 vai trò

```mermaid
flowchart LR
    Admin["👑 admin<br/>Toàn quyền"] --> Manager["🧑‍💼 manager<br/>Quản lý vận hành,<br/>phê duyệt đề xuất"]
    Manager --> Analyst["🔍 analyst<br/>Phân tích, dự báo,<br/>xuất báo cáo"]
    Analyst --> Viewer["👁️ viewer<br/>Chỉ xem"]
```

Thanh điều hướng tự thay đổi theo vai trò: quản trị viên thấy 13 mục, người chỉ xem thấy 7 mục.

---

## Kiến trúc hệ thống

Hệ thống được xây dựng theo kiến trúc **Modular Monolith**: một Backend FastAPI duy nhất chia thành nhiều module nghiệp vụ, phục vụ chung cho Web App và Mobile App qua cùng một bộ API `/api/v1`.

```mermaid
flowchart TB
    subgraph Client["Người dùng"]
        Web["🌐 Web App<br/>Next.js 16 + React 19"]
        Mobile["📱 Mobile App<br/>React Native + Expo"]
    end

    subgraph BFF["Next.js BFF"]
        Proxy["/api/v1/* proxy<br/>Cookie HttpOnly + CSRF"]
    end

    subgraph Backend["FastAPI · Modular Monolith"]
        Auth["auth · RBAC"]
        Sales["sales · products · inventory"]
        Analytics["analytics · reports"]
        Forecast["ml · dự báo"]
        Decision["recommendations · alerts"]
        AI["ai · trợ lý phân tích"]
    end

    subgraph Data["Tầng dữ liệu"]
        PG[("🐘 PostgreSQL 18<br/>Dữ liệu vận hành")]
        subgraph Lake["Lakehouse (DuckDB + Parquet)"]
            Bronze["🥉 Bronze<br/>Dữ liệu gốc"] --> Silver["🥈 Silver<br/>Đã làm sạch"] --> Gold["🥇 Gold<br/>Đã tổng hợp"]
        end
    end

    LLM["☁️ Google Gemini<br/>qua gateway nội bộ"]

    Web --> Proxy --> Backend
    Mobile --> Backend
    Auth & Sales & Decision --> PG
    Analytics & Forecast --> Gold
    AI --> Analytics
    AI -.-> LLM
```

### Tầng dữ liệu Medallion

| Tầng | Vai trò | Định dạng |
|---|---|---|
| 🥉 **Bronze** | Lưu nguyên bản file gốc, không sửa đổi, kèm checksum SHA-256 để chống nhập trùng | Parquet |
| 🥈 **Silver** | Kiểm tra hợp lệ, chuẩn hóa cột; bản ghi lỗi được tách ra `rejected_records` kèm lý do | Parquet |
| 🥇 **Gold** | Bảng tổng hợp phục vụ dashboard, báo cáo và huấn luyện mô hình; mỗi lần cập nhật tạo một snapshot có phiên bản | Parquet + manifest |

Pipeline chạy ở tiến trình nền (`SalesImportWorker`), không chạy trong request HTTP. Nếu bước kiểm tra thất bại, tầng Gold đang dùng sẽ được giữ nguyên.

### Mô hình dự báo

- Thuật toán chính: **Ridge Regression** với đặc trưng thời gian (ngày trong tuần, độ trễ, trung bình trượt...).
- Khoảng dự báo: **Split Conformal Prediction**, cho ra vùng tham khảo 80%.
- Đánh giá bằng **MAE, RMSE, MAPE**, luôn đối chiếu với mô hình cơ sở (naive, seasonal naive) để chứng minh mô hình thực sự tốt hơn.
- Chia tập huấn luyện/kiểm tra theo thời gian để tránh rò rỉ dữ liệu tương lai.

### Trợ lý AI có kiểm chứng

Trợ lý không để mô hình ngôn ngữ tự "bịa" số. Câu hỏi được xử lý như sau:

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant A as Trợ lý (FastAPI)
    participant T as Công cụ truy vấn
    participant G as Gemini
    participant V as Bộ kiểm tra số liệu

    U->>A: "Doanh thu tháng này bao nhiêu?"
    A->>T: Gọi công cụ trong danh sách cho phép
    T-->>A: Số liệu thật từ Gold + mã dẫn chứng
    A->>G: Câu hỏi + số liệu đã truy vấn
    G-->>A: Câu trả lời nháp
    A->>V: Đối chiếu từng con số với dẫn chứng
    V-->>A: Khớp / không khớp
    A-->>U: Câu trả lời + dẫn chứng [C1], [C2]...
```

---

## Công nghệ sử dụng

<table>
  <tr>
    <th>Thành phần</th>
    <th>Công nghệ</th>
  </tr>
  <tr>
    <td>🌐 <b>Frontend</b></td>
    <td>Next.js 16 (App Router), React 19, TypeScript strict, Tailwind CSS 4, shadcn/ui, Lucide Icons, Recharts</td>
  </tr>
  <tr>
    <td>⚙️ <b>Backend</b></td>
    <td>Python 3.11+, FastAPI, Pydantic v2, Uvicorn</td>
  </tr>
  <tr>
    <td>🐘 <b>Cơ sở dữ liệu</b></td>
    <td>PostgreSQL 18, SQLAlchemy 2.0, Alembic, psycopg 3</td>
  </tr>
  <tr>
    <td>🏞️ <b>Phân tích dữ liệu</b></td>
    <td>DuckDB, Apache Parquet (PyArrow), Pandas, NumPy</td>
  </tr>
  <tr>
    <td>🧠 <b>Học máy</b></td>
    <td>scikit-learn, Joblib</td>
  </tr>
  <tr>
    <td>🤖 <b>AI</b></td>
    <td>Google Gemini qua gateway tương thích OpenAI chạy cục bộ</td>
  </tr>
  <tr>
    <td>🔐 <b>Bảo mật</b></td>
    <td>Argon2id, session token ngẫu nhiên 32 byte, cookie HttpOnly, kiểm tra CSRF, giới hạn số lần đăng nhập</td>
  </tr>
  <tr>
    <td>📱 <b>Mobile</b></td>
    <td>React Native, Expo (dùng chung API với Web)</td>
  </tr>
  <tr>
    <td>🧪 <b>Kiểm thử</b></td>
    <td>pytest, Node test runner, Playwright, ESLint, GitHub Actions</td>
  </tr>
</table>

---

## Cấu trúc thư mục

```text
Do_an_tot_nghiep/
├── apps/
│   ├── web/                 # Web App Next.js
│   │   ├── src/app/         # Các trang (App Router) + BFF /api/v1
│   │   ├── src/components/  # Component giao diện
│   │   └── tests/           # Unit test & E2E (Playwright)
│   └── mobile/              # Mobile App React Native + Expo
├── services/
│   └── api/                 # Backend FastAPI
│       ├── app/
│       │   ├── modules/     # Các module nghiệp vụ (auth, sales, products, ...)
│       │   ├── data_pipeline/  # Pipeline Bronze → Silver → Gold
│       │   ├── ml/          # Huấn luyện & đánh giá mô hình dự báo
│       │   ├── ai/          # Trợ lý phân tích
│       │   └── db/          # Kết nối PostgreSQL
│       ├── migrations/      # Alembic migrations
│       └── tests/           # pytest
├── data/                    # Dữ liệu nguồn, lakehouse, mô hình đã huấn luyện
├── docs/                    # Tài liệu kiến trúc, thiết kế, hướng dẫn
├── infra/                   # Cấu hình triển khai
├── scripts/                 # Script hỗ trợ chạy, kiểm thử, triển khai (PowerShell)
└── .github/workflows/       # CI
```

---

## Cài đặt và chạy

### Yêu cầu

| Công cụ | Phiên bản |
|---|---|
| Git | ≥ 2.40 |
| Node.js | ≥ 20 |
| Python | ≥ 3.11 |
| PostgreSQL | 18 |

> Các lệnh bên dưới viết cho **Windows PowerShell**. Nếu `npm` bị lỗi trên Windows, dùng `npm.cmd` / `npx.cmd`.

### 1. Clone dự án

```powershell
git clone https://github.com/vuducnam2005/Do_an_tot_nghiep.git
cd Do_an_tot_nghiep
```

### 2. Cài Backend

```powershell
python -m venv services/api/.venv
services\api\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt -r services/api/requirements-ai.txt
```

### 3. Cài Frontend

```powershell
cd apps/web
npm.cmd ci
cd ../..
```

### 4. Cấu hình môi trường

```powershell
Copy-Item .env.example .env
```

Thiết lập kết nối PostgreSQL (mật khẩu được nhập ẩn, không lưu trong lịch sử lệnh):

```powershell
services\api\.venv\Scripts\python.exe scripts\configure-auth-db.py --host 127.0.0.1 --port 5433 --user postgres --create-dbs
```

### 5. Tạo bảng và tài khoản quản trị

```powershell
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m alembic upgrade head
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.modules.auth.cli create-admin --username admin
```

### 6. Nạp dữ liệu và huấn luyện mô hình

```powershell
# Chạy pipeline Bronze → Silver → Gold
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.data_pipeline.cli run --source data/demo_sales.csv --classification DEMO_SYNTHETIC_DATA

# Huấn luyện mô hình dự báo
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m app.ml.cli train --active-snapshot --models-dir data/models/student_retail_v2_1 --seed 42
```

### 7. Khởi động

Chạy cả Backend và Frontend bằng một lệnh:

```powershell
.\scripts\dev.ps1 -ApiEnvFile .env.auth.local
```

Hoặc chạy bản production cục bộ:

```powershell
.\scripts\deploy-public.ps1 -ApiEnvFile .env.auth.local -ReplaceExisting -LocalOnly
```

| Dịch vụ | Địa chỉ |
|---|---|
| 🌐 Giao diện Web | http://127.0.0.1:3000 |
| ⚙️ API Backend | http://127.0.0.1:8000 |
| 📘 Tài liệu API (Swagger) | http://127.0.0.1:8000/docs |

> Lần đăng nhập đầu tiên, hệ thống sẽ yêu cầu đổi mật khẩu (tối thiểu 12 ký tự).

### Bật Trợ lý AI (tùy chọn)

Trợ lý AI mặc định **tắt**. Để bật, cài đặt gateway tương thích OpenAI và đặt `GEMINI_GENERATION_ENABLED=true` trong file môi trường của Backend. Xem chi tiết tại [docs/GEMINI_AI_ARCHITECTURE.md](docs/GEMINI_AI_ARCHITECTURE.md).

---

## Kiểm thử

Chạy toàn bộ kiểm thử (pytest, unit test Web, lint, typecheck, build) bằng một lệnh:

```powershell
.\scripts\check.ps1 -EnvFile .env.auth.local
```

Hoặc chạy riêng từng phần:

```powershell
# Backend
services\api\.venv\Scripts\python.exe scripts\run-with-env.py --env-file .env.auth.local --cwd services\api -- -m pytest

# Frontend
cd apps/web
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

---

## Dữ liệu và giới hạn

- Hệ thống hiện chạy trên **bộ dữ liệu bán lẻ tổng hợp** được sinh có cấu trúc để mô phỏng một chuỗi cửa hàng tạp hóa: khoảng **41.000 đơn hàng** trong **2 năm**, **120 sản phẩm**, **10 danh mục**, **3 kho/cửa hàng**. Đây **không phải dữ liệu thật** của doanh nghiệp; nguồn gốc dữ liệu được ghi rõ trong metadata của API.
- Hệ thống sẵn sàng nhận dữ liệu thật qua chức năng nhập file CSV/Excel khi có doanh nghiệp cung cấp.
- Mobile App mới ở mức khung cơ bản, chưa phát triển đầy đủ tính năng.
- Các đề xuất quyết định chỉ mang tính tham khảo, cần người quản lý xem xét và phê duyệt.

Chi tiết các giới hạn nghiên cứu xem tại [docs/acceptance/RESEARCH_LIMITATIONS.md](docs/acceptance/RESEARCH_LIMITATIONS.md).

---

## Tài liệu liên quan

| Tài liệu | Nội dung |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc tổng thể |
| [THESIS_SYSTEM_DIAGRAMS.md](docs/THESIS_SYSTEM_DIAGRAMS.md) | Sơ đồ hệ thống |
| [DATA_ARCHITECTURE.md](docs/DATA_ARCHITECTURE.md) | Kiến trúc dữ liệu Lakehouse |
| [AUTHENTICATION.md](docs/AUTHENTICATION.md) | Xác thực và phân quyền |
| [DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | Hệ thống thiết kế giao diện |
| [USER_GUIDE.md](docs/acceptance/USER_GUIDE.md) | Hướng dẫn sử dụng |
| [REPRODUCE.md](docs/acceptance/REPRODUCE.md) | Hướng dẫn cài đặt chi tiết |

---

<div align="center">

**Đồ án tốt nghiệp** · Thực hiện bởi [vuducnam2005](https://github.com/vuducnam2005)

</div>
