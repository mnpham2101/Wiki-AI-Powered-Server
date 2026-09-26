# 📊 WORK BREAKDOWN STRUCTURE

### **Giai đoạn 1: Tuần 1 - Proposal & System Architecture (Đề xuất & Thiết kế hệ thống)**

* **1.1. Khảo sát & Định nghĩa yêu cầu (Requirements & Scoping)**
  * 1.1.1. Xác định phạm vi chuẩn ASPICE (MAN.3, SYS.2, SYS.3, SWE.1, SWE.2, SWE.3...).
  * 1.1.2. Xác định các loại tài liệu đầu vào (SRS, SYS, SWE, AUTOSAR XML/PDF/Docx).
  * 1.1.3. Lên danh sách tính năng cốt lõi (Workspace, Ingestion, RAG Chat, Audit).
* **1.2. Thiết kế Kiến trúc hệ thống (System Architecture Design)**
  * 1.2.1. Thiết kế luồng dữ liệu End-to-End (Frontend -> FastAPI -> Qdrant -> OpenAI API).
  * 1.2.2. Thiết kế cấu trúc cơ sở dữ liệu Vector (Qdrant collection + payload metadata).
  * 1.2.3. Thiết kế giao diện theo phong cách DeepWiki.
* **1.3. Khởi tạo dự án & Quản lý cấu hình (Setup & Baseline)**
  * 1.3.1. Thiết lập Git Repository trên GitLab FSoft.
  * 1.3.2. Cấu trúc thư mục dự án cho Backend (FastAPI) và Frontend (Next.js).
  * 1.3.3. Hoàn thiện tài liệu Proposal và thuyết trình tuần 1.

---

### **Giai đoạn 2: Tuần 2 - Frontend & Document Ingestion Pipeline (Giao diện & Xử lý tài liệu)**

* **2.1. Phát triển Frontend (Next.js UI)**
  * 2.1.1. Xây dựng Dashboard chính với Sidebar chọn Workspace và quy trình ASPICE.
  * 2.1.2. Xây dựng giao diện Chat (DeepWiki style) hiển thị câu hỏi, câu trả lời và nguồn trích dẫn.
  * 2.1.3. Xây dựng Form Upload tài liệu tương ứng với từng Process ID.
* **2.2. Xây dựng Ingestion Pipeline (Backend)**
  * 2.2.1. Viết bộ trích xuất văn bản đa định dạng (`PyPDF` cho PDF, `python-docx` cho Word, Text/Markdown).
  * 2.2.2. Xây dựng thuật toán Semantic Chunking (chia nhỏ văn bản tối ưu cho yêu cầu kỹ thuật ô tô).
  * 2.2.3. Gắn metadata cho chunks (`workspace_id`, `process_id`, `source_filename`).

---

### **Giai đoạn 3: Tuần 3 - Advanced Tooling & AI Backend (RAG Core & Tool Calls)**

* **3.1. Xây dựng AI Backend Infrastructure**
  * 3.1.1. Tích hợp OpenAI Embedding API (`text-embedding-3-small`).
  * 3.1.2. Xây dựng module quản lý Qdrant Vector DB (`qdrant-client`) lưu trữ và tải index local theo Workspace.
* **3.2. Phát triển RAG Engine & Custom Prompts**
  * 3.2.1. Xây dựng thuật toán Vector Search tìm kiếm các đoạn văn bản tương đồng cao nhất ($k=4$).
  * 3.2.2. Thiết kế System Prompts chuyên biệt cho ASPICE (Kiểm tra *Bidirectional Traceability*, *Consistency*, *Verifiability*).
* **3.3. Tích hợp Advanced Tooling (MCP / Tool Calls)**
  * 3.3.1. Xây dựng cơ chế trích xuất định danh yêu cầu (VD: `REQ-SYS-001`) tự động.

---

### **Giai đoạn 4: Tuần 4 - Integration & Testing (Tích hợp & Kiểm thử)**

* **4.1. Tích hợp toàn diện (End-to-End Integration)**
  * 4.1.1. Kết nối API Upload từ Frontend Next.js sang FastAPI Backend.
  * 4.1.2. Kết nối API Query/Chat giữa giao diện UI và RAG Engine.
  * 4.1.3. Xử lý hiển thị Source Citations (trích dẫn nguồn tài liệu) trên UI.
* **4.2. Kiểm thử chất lượng (Testing & QA)**
  * 4.2.1. Kiểm tra độ chính xác của Vector Search đối với các mã định danh yêu cầu AUTOSAR/ASPICE.
  * 4.2.2. Kiểm tra chất lượng câu trả lời của LLM (đảm bảo không bịa đặt - hallucination).
  * 4.2.3. Test hiệu năng tải file lớn và tốc độ phản hồi chat.

---

### **Giai đoạn 5: Tuần 5 - Bug Fixing, Deployment & Report (Sửa lỗi, Báo cáo & Demo)**

* **5.1. Sửa lỗi & Tối ưu hóa (Bug Fixing & Optimization)**
  * 5.1.1. Khắc phục các lỗi phát sinh trong quá trình tích hợp.
  * 5.1.2. Tối ưu kích thước chunk và độ trễ phản hồi (latency).
* **5.2. Hoàn thiện tài liệu & Báo cáo cuối kỳ (Documentation & Report)**
  * 5.2.1. Viết tài liệu hướng dẫn cài đặt và sử dụng (README.md).
  * 5.2.2. Chuẩn bị slide báo cáo kết quả dự án 5 tuần.
* **5.3. Demo sản phẩm thực tế (Final Demo)**
  * 5.3.1. Thử nghiệm hệ thống với tài liệu mẫu thực tế của dự án.
  * 5.3.2. Trình diễn trước hội đồng/giảng viên.

---

---

# 👥 BẢNG PHÂN CÔNG CÔNG VIỆC (TASK ASSIGNMENT MATRIX)

Dựa trên danh sách 8 thành viên của bạn, chúng ta chia nhóm và phân công cụ thể theo từng tuần để đảm bảo hiệu suất cao nhất:

| Thành viên                    | Đơn vị / Group   | Vai trò chính trong dự án                 | Trách nhiệm chi tiết theo tuần                                                                                                                                                                                                                                                          |
| :------------------------------ | :------------------ | :-------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Khoa Bui Trong**        | FSOFT - F1 - JDC    | **Lead Developer / AI & RAG Architect** | •**Tuần 1:** Thiết kế kiến trúc tổng thể, sơ đồ luồng dữ liệu.• **Tuần 3:** Xây dựng AI Backend, tích hợp Qdrant Vector DB và OpenAI Embeddings.• **Tuần 4 & 5:** Tích hợp End-to-End và xử lý các lỗi kỹ thuật cốt lõi.                 |
| **Nghia To Thanh**        | FSOFT - F1 - JDC    | **Backend Developer (FastAPI)**         | •**Tuần 2:** Xây dựng API Upload và Ingestion Pipeline (Đọc PDF, Docx, Chunking).• **Tuần 3:** Phát triển module kết nối RAG Engine với FastAPI.• **Tuần 4:** Viết API Endpoints xử lý query và quản lý Workspace.                                  |
| **Nhat Bui Khac**         | FSOFT - F1 - JDC    | **Frontend Lead (Next.js & UI)**        | •**Tuần 2:** Khởi tạo cấu trúc Next.js, xây dựng Sidebar Workspace & Process.• **Tuần 4:** Phát triển giao diện Chat DeepWiki style và tích hợp API Client.• **Tuần 5:** Tối ưu hóa giao diện người dùng và responsive.                         |
| **Giang Tran Thi Thu**    | FSOFT - F1 - JDC    | **Frontend Developer & UI/UX**          | •**Tuần 2:** Thiết kế UI/UX layout cho Workspace và màn hình upload tài liệu.• **Tuần 4:** Xây dựng tính năng hiển thị Source Citations (Trích dẫn nguồn).• **Tuần 5:** Kiểm thử giao diện và fix bug UI.                                       |
| **Quoc Truong Phu**       | FSOFT - F1 - JDC    | **Data & Compliance Engineer**          | •**Tuần 1:** Nghiên cứu tiêu chuẩn ASPICE (SYS.2, SWE.1...) và cấu trúc tài liệu ô tô.• **Tuần 3:** Xây dựng và tinh chỉnh ASPICE System Prompts (Traceability, Consistency).• **Tuần 4:** Chuẩn bị bộ dữ liệu test mẫu (test datasets).       |
| **Giang Luong Van**       | FSOFT - FA DF - GEM | **Data Engineer & Testing**             | •**Tuần 2:** Kiểm thử các bộ parser tài liệu (PDF/Docx) để đảm bảo không mất text.• **Tuần 4:** Thực hiện kiểm thử tích hợp (Integration Testing) và đo độ chính xác RAG.• **Tuần 5:** Đánh giá chất lượng câu trả lời của AI.   |
| **Minh Pham Ngoc**        | FSOFT - FA DF - GEM | **QA & System Integrator**              | •**Tuần 3:** Kiểm tra độ ổn định của Qdrant local database và tốc độ truy vấn.• **Tuần 4:** Test các kịch bản lỗi (edge cases) khi upload file lỗi hoặc câu hỏi lạ.• **Tuần 5:** Kiểm thử toàn hệ thống trước khi demo.                  |
| **Linh Duong Thi Phuong** | FSOFT - FA - CDC    | **Project Manager (PM) / BA**           | •**Tuần 1:** Tổng hợp yêu cầu, làm tài liệu Proposal và phân bổ công việc.• **Tuần 2 & 3:** Theo dõi tiến độ (Tracking progress) qua GitLab/Jira.• **Tuần 4 & 5:** Soạn thảo báo cáo cuối kỳ, chuẩn bị Slide thuyết trình và demo final. |

---

```mermaid
graph TD
    %% Định nghĩa các tác nhân và thành phần
    User((Người dùng)) -->|Upload File PDF/Docx| FE[Next.js Frontend]
    User -->|Nhập Câu hỏi| FE

    %% Ingestion Pipeline (Nạp tài liệu)
    subgraph Ingestion Pipeline [1. Ingestion & Embedding Pipeline]
        FE -->|POST Upload API| API_Up[FastAPI Backend]
        API_Up -->|Lưu file thô| Raw[Thư mục raw_docs]
        API_Up -->|Đọc nội dung và chia nhỏ| Parser[Text Parser & Chunking]
        Parser -->|Gắn Metadata Process ID| Meta[Metadata Tagger]
        Meta -->|Gửi chunks| OpenAI_Emb[OpenAI Embedding API]
        OpenAI_Emb -->|Vectors| FAISS_Save[(Qdrant Vector DB)]
    end

    %% RAG Query Pipeline (Hỏi đáp & Đánh giá ASPICE)
    subgraph RAG Query Engine [2. RAG & ASPICE Compliance Engine]
        FE -->|POST Query API| API_Q[FastAPI Backend]
        API_Q -->|Tạo vector câu hỏi| OpenAI_QEmb[OpenAI Embedding API]
        OpenAI_QEmb -->|Query Vector| FAISS_Search[Qdrant Vector Search]
        FAISS_Search -->|Top-k Chunks| Retrieve[Retrieve Context & Citations]
        
        Retrieve -->|Ghép nối Prompt| Prompt[ASPICE System Prompt<br/>- Traceability<br/>- Consistency<br/>- Verifiability]
        Prompt -->|Gửi Prompt| OpenAI_Chat[OpenAI Chat Completion API]
        OpenAI_Chat -->|Kết quả phân tích| API_Q
        API_Q -->|JSON Response| FE
        FE -->|Hiển thị DeepWiki UI| User
    end

    %% Styling màu sắc cho sơ đồ
    style User fill:#f9f,stroke:#333,stroke-width:2px
    style FE fill:#bbf,stroke:#333,stroke-width:2px
    style API_Up fill:#bfb,stroke:#333,stroke-width:2px
    style API_Q fill:#bfb,stroke:#333,stroke-width:2px
    style FAISS_Save fill:#ff9,stroke:#333,stroke-width:2px
    style FAISS_Search fill:#ff9,stroke:#333,stroke-width:2px
    style OpenAI_Chat fill:#fbb,stroke:#333,stroke-width:2px
```
