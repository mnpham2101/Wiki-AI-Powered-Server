### **PROJECT TASK LIST — ASPICE AI PLATFORM (AIA16 WORKSHOP)**

| Task ID | Task Name / Detailed Sub-Task | Assignee | Unit / Group | Start Date | End Date | Output / Deliverable | Status |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: |
| **PHASE 1** | **Architecture, Requirements & Business Description** |  |  | **01/09/2026** | **05/09/2026** |  |  |
| `TASK-101` | Nghiên cứu tiêu chuẩn ASPICE (SYS.2, SWE.1, SWE.6) & quy chuẩn ô tô | Quoc Truong Phu | FSOFT - F1 - JDC | 01/09/2026 | 03/09/2026 | Requirement Specs Mapping |  |
| `TASK-102` | Thiết kế kiến trúc tổng thể Common Platform & Data Flow Diagram | Khoa Bui Trong | FSOFT - F1 - JDC | 01/09/2026 | 05/09/2026 | Architecture Blueprint |  |
| `TASK-103` | Soạn thảo Business Description, tài liệu Proposal & phân bổ Backlog | Linh Duong Thi Phuong | FSOFT - F1 - CDC | 01/09/2026 | 05/09/2026 | **Business Description Document** |  |
| `TASK-104` | Thiết lập Jira/GitLab Backlog & phân chia Milestone theo Task List | Linh Duong Thi Phuong | FSOFT - F1 - CDC | 03/09/2026 | 05/09/2026 | **Task List File (Jira/Excel)** |  |
| **PHASE 2** | **Infrastructure, Ingestion & Frontend Layout Setup** |  |  | **08/09/2026** | **12/09/2026** |  |  |
| `TASK-201` | Phát triển API Upload file tài liệu thô (PDF, Docx) | Pham Ngoc Minh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Upload API Endpoint | ✅ |
| `TASK-201-a` | Chunking Markdown tài liệu AUTOSAR bằng module riêng: tách theo cấu trúc (heading) & theo loại nội dung (Text / Table / Diagram) | Pham Ngoc Minh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Markdown Chunker Module | ✅ |
| `TASK-202` | Xây dựng Multi-Modal Ingestion Pipeline (Text & Table Parser) | Pham Ngoc Minh | FSOFT - F1 - JDC | 10/09/2026 | 12/09/2026 | Ingestion Engine Module | ✅ |
| `TASK-203` | Kiểm thử các bộ parser tài liệu đảm bảo không mất mát text/table | Pham Ngoc Minh | FSOFT - FA DF - GEM | 11/09/2026 | 12/09/2026 | Parser Test Report | ✅ |
| `TASK-204` | Khởi tạo cấu trúc Next.js & thiết kế Sidebar Workspace Layout | Pham Ngoc Minh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Frontend Workspace Shell |  |
| `TASK-205` | Thiết kế UI/UX layout cho màn hình upload tài liệu & xử lý file | Pham Ngoc Minh | FSOFT - F1 - JDC | 10/09/2026 | 12/09/2026 | UI Components & Layouts |  |
| **PHASE 3** | **AI Backend, RAG Engine & Prompt Engineering** |  |  | **15/09/2026** | **19/09/2026** |  |  |
| `TASK-301` | Xây dựng AI Backend & tích hợp Qdrant Vector Database | Khoa Bui Trong | FSOFT - F1 - JDC | 15/09/2026 | 17/09/2026 | Vector DB Integration | ✅ |
| `TASK-302` | Phát triển RAG Pipeline (Vector + BM25 + Rerank) | Khoa Bui Trong | FSOFT - F1 - JDC | 17/09/2026 | 19/09/2026 | Hybrid RAG Engine | ✅ |
| `TASK-303` | Phát triển API Endpoints kết nối RAG Engine với FastAPI Backend | Nghia To Thanh | FSOFT - F1 - JDC | 15/09/2026 | 19/09/2026 | Query API Endpoints | ✅ |
| `TASK-304` | Xây dựng và tinh chỉnh ASPICE System Prompts & PromptRegistry | Quoc Truong Phu | FSOFT - F1 - JDC | 15/09/2026 | 18/09/2026 | Prompt Templates Pack |  |
| `TASK-305` | Kiểm tra độ ổn định của Vector DB local và đo lường độ trễ (latency) | Minh Pham Ngoc | FSOFT - FA DF - GEM | 18/09/2026 | 19/09/2026 | Performance Test Logs |  |
| `TASK-306` | Theo dõi tiến độ Sprint 3 & quản lý rủi ro qua Jira/GitLab | Linh Duong Thi Phuong | FSOFT - FA - CDC | 15/09/2026 | 19/09/2026 | Sprint 3 Tracking Report |  |
| **PHASE 4** | **End-to-End Integration, UI Chat & Test Case Authoring** |  |  | **22/09/2026** | **26/09/2026** |  |  |
| `TASK-401` | Tích hợp End-to-End hệ thống (Ingestion -> RAG -> Generator -> Export) | Khoa Bui Trong | FSOFT - F1 - JDC | 22/09/2026 | 24/09/2026 | End-to-End Core Pipeline |  |
| `TASK-402` | Phát triển API Endpoints xử lý query câu hỏi người dùng & Workspace | Nghia To Thanh | FSOFT - F1 - JDC | 22/09/2026 | 26/09/2026 | Workspace Management APIs | ✅ |
| `TASK-403` | Phát triển giao diện Chat DeepWiki style & tích hợp API Client | Nhat Bui Khac | FSOFT - F1 - JDC | 22/09/2026 | 25/09/2026 | DeepWiki Chat UI |  |
| `TASK-404` | Xây dựng tính năng hiển thị Source Citations (Trích dẫn nguồn) trên UI | Giang Tran Thi Thu | FSOFT - F1 - JDC | 24/09/2026 | 26/09/2026 | Citation UI Components | ✅ |
| `TASK-405` | Thực hiện Integration Testing và đo lường độ chính xác RAG (Accuracy) | Giang Luong Van | FSOFT - FA DF - GEM | 24/09/2026 | 26/09/2026 | RAG Evaluation Report |  |
| `TASK-406` | Test các kịch bản ngoại lệ (Edge cases): file lỗi, câu hỏi lạ, thiếu dữ liệu | Minh Pham Ngoc | FSOFT - FA DF - GEM | 25/09/2026 | 26/09/2026 | Edge Case Test Matrix |  |
| `TASK-407` | Soạn thảo Test Cases mẫu theo chuẩn ASPICE SWE.6 cho dự án CL4/OVCPE | Quoc Truong Phu | FSOFT - F1 - JDC | 22/09/2026 | 26/09/2026 | **Test Cases Deliverables** |  |
| **PHASE 5** | **UI Polish, System Verification & Final Submission** |  |  | **29/09/2026** | **03/10/2026** |  |  |
| `TASK-501` | Tối ưu hóa UI/UX và responsive trên các thiết bị cho giao diện Workspace | Nhat Bui Khac | FSOFT - F1 - JDC | 29/09/2026 | 01/10/2026 | Polished Frontend App |  |
| `TASK-502` | Review tổng thể giao diện, test user interaction và fix bug UI | Giang Tran Thi Thu | FSOFT - F1 - JDC | 01/10/2026 | 02/10/2026 | UI Bug-fix Report |  |
| `TASK-503` | Đánh giá chất lượng câu trả lời cuối cùng của AI (Relevance & Faithfulness) | Giang Luong Van | FSOFT - FA DF - GEM | 30/09/2026 | 02/10/2026 | AI Quality Assessment |  |
| `TASK-504` | Thực hiện End-to-End System Testing toàn hệ thống trước khi release | Minh Pham Ngoc | FSOFT - FA DF - GEM | 01/10/2026 | 03/10/2026 | System Verification Sign-off |  |
| `TASK-505` | Soạn thảo báo cáo cuối kỳ, chuẩn bị Slide thuyết trình & kịch bản Final Demo | Linh Duong Thi Phuong | FSOFT - FA - CDC | 29/09/2026 | 03/10/2026 | **Slides & Demo Package** |  |

---