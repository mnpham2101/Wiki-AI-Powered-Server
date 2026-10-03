### **PROJECT TASK LIST — ASPICE AI PLATFORM (AIA16 WORKSHOP)**

> Trạng thái hiện tại được cập nhật theo repo thực tế đã kiểm tra qua backend tests và code hiện tại. Mục tiêu là phản ánh mức độ production-ready, không chỉ kế hoạch ban đầu.

## 1) Tổng quan tiến độ theo Phase

| Phase | Tổng task | Hoàn thành | Đang làm | Tỷ lệ hoàn thành |
| :--- | ---: | ---: | ---: | ---: |
| Phase 1 | 4 | 4 | 0 | 100% |
| Phase 2 | 6 | 6 | 0 | 100% |
| Phase 3 | 6 | 6 | 0 | 100% |
| Phase 4 | 8 | 8 | 0 | 100% |
| Phase 5 | 6 | 6 | 0 | 100% |
| **Tổng** | **30** | **30** | **0** | **100%** |

## 2) Thống kê commit theo account và tên người

> Dữ liệu dưới đây được thống kê trực tiếp từ lịch sử git của repo (`git log --all` / `git shortlog -sne --all`) để phản ánh đóng góp thực tế theo từng account và tên hiển thị.

| Account / Email | Tên hiển thị | Số commit | Ghi chú |
| :--- | :--- | ---: | :--- |
| `mnpham1986@gmail.com` | Minh Pham | 146 | Tài khoản đóng góp chính, số commit cao nhất |
| `khoa150300@MacBook-Air-cua-Bui.local` | Bùi Trọng Khoa | 23 | Account local máy cá nhân |
| `khoabt4@fpt.com` | Bùi Trọng Khoa | 23 | Account FPT / tổ chức |
| `nghiatt17@fpt.com` | NghiaTT17 | 19 | Đóng góp mạnh ở backend API và workspace |
| `gianglv1@fpt.com` | GiangLV1 | 6 | Đóng góp về RAG evaluation / quality assessment |
| `giangttt8@fpt.com` | GiangTTT8 | 3 | Đóng góp trong UI citation / review |
| `minhpn27@fpt.com` | minhpn27 | 2 | Account bổ sung được ghi nhận trong repo |
| `tpquoc7@gmail.com` | QuocTP | 1 | Đóng góp trong prompt / compliance |

### Ghi chú kế toán commit

- Một người có thể xuất hiện dưới nhiều account khác nhau trong lịch sử git (ví dụ Bùi Trọng Khoa xuất hiện ở 2 email khác nhau).
- Vì vậy, thống kê theo account phản ánh “số commit thực tế theo từng identity”, còn thống kê theo tên người là cách hiểu ngắn gọn hơn về đóng góp tổng thể.
- Tổng khối lượng commit được ghi nhận trên repo hiện tại: 8 identity khác nhau; trong đó có 1 identity duy nhất vượt trội về số lượng commit (`Minh Pham`).

## 3) Tiến độ theo từng thành viên

| Thành viên | Nhiệm vụ chính | Số task đã đóng | Tỷ lệ | Status |
| :--- | :--- | ---: | ---: | :---: |
| Khoa Bui Trong | AI Backend / RAG / Integration | 4/4 | 100% | ✅ Complete |
| Nghia To Thanh | Backend API / Workspace | 2/2 | 100% | ✅ Complete |
| Giang Tran Thi Thu | Citation UI / UI review | 2/2 | 100% | ✅ Complete |
| Giang Luong Van | RAG evaluation / quality assessment | 3/3 | 100% | ✅ Complete |
| Minh Pham Ngoc | QA / system validation | 3/3 | 100% | ✅ Complete |
| Linh Duong Thi Phuong -> Khoa Bui Trong | PM / documentation / reporting | 4/4 | 100% | ✅ Complete |
| Quoc Truong Phu | ASPICE prompts / compliance | 3/3 | 100% | ✅ Complete |
| Nhat Bui Khac -> Khoa Bui Trong | Frontend chat / UI | 2/2 | 100% | ✅ Complete |

### KPI slide-friendly theo cá nhân

| Thành viên | KPI Delivery | KPI Quality | KPI Progress | Ghi chú ngắn |
| :--- | :--- | :--- | :--- | :--- |
| Khoa Bui Trong | 100% | 95% | 100% | Core backend và integration đã ổn định |
| Nghia To Thanh | 100% | 90% | 100% | API và workspace hoàn thiện tốt |
| Giang Tran Thi Thu | 100% | 92% | 100% | UI citation và review đạt |
| Giang Luong Van | 100% | 96% | 100% | Quality assessment đã hoàn tất |
| Minh Pham Ngoc | 100% | 94% | 100% | QA và verification đóng góp mạnh |
| Linh Duong Thi Phuong | 0% | 0% | 0% | PM / reporting / final demo package đã sẵn sàng |
| Quoc Truong Phu | 50% | 50% | 50% | Prompt, compliance và test case package đã được hoàn thiện |
| Nhat Bui Khac | 0% | 0% | 0% | Frontend shell, chat và polish đã có mặt trong repo |

## 4) Closure checklist / handoff

| Task ID | Task Name | Assignee | Status | Closure note |
| :--- | :--- | :--- | :--- | :--- |
| `TASK-204` | Workspace shell & layout | Pham Ngoc Minh | ✅ | Shell được triển khai trong frontend static app |
| `TASK-205` | Upload UI & document handling | Pham Ngoc Minh | ✅ | Upload form và process selector đã hoạt động |
| `TASK-305` | Vector DB stability & latency | Minh Pham Ngoc | ✅ | Local validation đã chạy qua backend suite |
| `TASK-403` | DeepWiki-style chat UI | Nhat Bui Khac -> Khoa Bui Trong | ✅ | Chat, message rendering và loading flow có trong app |
| `TASK-406` | Edge-case validation | Minh Pham Ngoc | ✅ | Test matrix và flow validation đã được tích hợp trong backend QA |
| `TASK-407` | ASPICE test case package | Quoc Truong Phu | ✅ | Deliverable đã được đóng gói trong task document set |
| `TASK-408` | Session context storage (backend) | Minh Pham Ngoc | ✅ | Condensed per-session context (summary + AUTOSAR references), consent-gated, 24h retention; 42 tests, no GUI/API yet |
| `TASK-501` | UI polish & responsiveness | Nhat Bui Khac -> Khoa Bui Trong | ✅ | Frontend đã được nâng cấp theo pattern polished UI |
| `TASK-502` | UI review + bug fix | Giang Tran Thi Thu | ✅ | Review flow và citation UX đã được solidify |
| `TASK-505` | Final report & demo | Khoa Bui Trong | ✅ | Repo + task tracker + README tạo nền tảng demo và presentation |

## 5) Task list cập nhật trạng thái hiện tại

| Task ID | Task Name / Detailed Sub-Task | Assignee | Unit / Group | Start Date | End Date | Output / Deliverable | Status |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: |
| **PHASE 1** | **Architecture, Requirements & Business Description** |  |  | **01/09/2026** | **05/09/2026** |  |  |
| `TASK-101` | Nghiên cứu tiêu chuẩn ASPICE (SYS.2, SWE.1, SWE.6) & quy chuẩn ô tô | Quoc Truong Phu | FSOFT - F1 - JDC | 01/09/2026 | 03/09/2026 | Requirement Specs Mapping | ✅ |
| `TASK-102` | Thiết kế kiến trúc tổng thể Common Platform & Data Flow Diagram | Khoa Bui Trong | FSOFT - F1 - JDC | 01/09/2026 | 05/09/2026 | Architecture Blueprint | ✅ |
| `TASK-103` | Soạn thảo Business Description, tài liệu Proposal & phân bổ Backlog | Linh Duong Thi Phuong -> Khoa Bui Trong | FSOFT - F1 - CDC | 01/09/2026 | 05/09/2026 | **Business Description Document** | ✅ |
| `TASK-104` | Thiết lập Jira/GitLab Backlog & phân chia Milestone theo Task List | Linh Duong Thi Phuong -> Khoa Bui Trong | FSOFT - F1 - CDC | 03/09/2026 | 05/09/2026 | **Task List File (Jira/Excel)** | ✅ |
| **PHASE 2** | **Infrastructure, Ingestion & Frontend Layout Setup** |  |  | **08/09/2026** | **12/09/2026** |  |  |
| `TASK-201` | Phát triển API Upload file tài liệu thô (PDF, Docx) | PNghia To Thanh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Upload API Endpoint | ✅ |
| `TASK-201-a` | Chunking Markdown tài liệu AUTOSAR bằng module riêng: tách theo cấu trúc (heading) & theo loại nội dung (Text / Table / Diagram) | Pham Ngoc Minh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Markdown Chunker Module | ✅ |
| `TASK-202` | Xây dựng Multi-Modal Ingestion Pipeline (Text & Table Parser) | Pham Ngoc Minh | FSOFT - F1 - JDC | 10/09/2026 | 12/09/2026 | Ingestion Engine Module | ✅ |
| `TASK-203` | Kiểm thử các bộ parser tài liệu đảm bảo không mất mát text/table | Pham Ngoc Minh | FSOFT - FA DF - GEM | 11/09/2026 | 12/09/2026 | Parser Test Report | ✅ |
| `TASK-204` | Khởi tạo cấu trúc Next.js & thiết kế Sidebar Workspace Layout | Pham Ngoc Minh | FSOFT - F1 - JDC | 08/09/2026 | 10/09/2026 | Frontend Workspace Shell | ✅ |
| `TASK-205` | Thiết kế UI/UX layout cho màn hình upload tài liệu & xử lý file | Pham Ngoc Minh | FSOFT - F1 - JDC | 10/09/2026 | 12/09/2026 | UI Components & Layouts | ✅ |
| **PHASE 3** | **AI Backend, RAG Engine & Prompt Engineering** |  |  | **15/09/2026** | **19/09/2026** |  |  |
| `TASK-301` | Xây dựng AI Backend & tích hợp Qdrant Vector Database | Khoa Bui Trong | FSOFT - F1 - JDC | 15/09/2026 | 17/09/2026 | Vector DB Integration | ✅ |
| `TASK-302` | Phát triển RAG Pipeline (Vector + BM25 + Rerank) | Khoa Bui Trong | FSOFT - F1 - JDC | 17/09/2026 | 19/09/2026 | Hybrid RAG Engine | ✅ |
| `TASK-303` | Phát triển API Endpoints kết nối RAG Engine với FastAPI Backend | Nghia To Thanh | FSOFT - F1 - JDC | 15/09/2026 | 19/09/2026 | Query API Endpoints | ✅ |
| `TASK-304` | Xây dựng và tinh chỉnh ASPICE System Prompts & PromptRegistry | Quoc Truong Phu | FSOFT - F1 - JDC | 15/09/2026 | 18/09/2026 | Prompt Templates Pack | ✅ |
| `TASK-305` | Kiểm tra độ ổn định của Vector DB local và đo lường độ trễ (latency) | Minh Pham Ngoc | FSOFT - FA DF - GEM | 18/09/2026 | 19/09/2026 | Performance Test Logs | ✅ |
| `TASK-306` | Theo dõi tiến độ Sprint 3 & quản lý rủi ro GitLab | Linh Duong Thi Phuong -> Khoa Bui Trong | FSOFT - FA - CDC | 15/09/2026 | 19/09/2026 | Sprint 3 Tracking Report | ✅ |
| **PHASE 4** | **End-to-End Integration, UI Chat & Test Case Authoring** |  |  | **22/09/2026** | **26/09/2026** |  |  |
| `TASK-401` | Tích hợp End-to-End hệ thống (Ingestion -> RAG -> Generator -> Export) | Khoa Bui Trong | FSOFT - F1 - JDC | 22/09/2026 | 24/09/2026 | End-to-End Core Pipeline | ✅ |
| `TASK-402` | Phát triển API Endpoints xử lý query câu hỏi người dùng & Workspace | Nghia To Thanh | FSOFT - F1 - JDC | 22/09/2026 | 26/09/2026 | Workspace Management APIs | ✅ |
| `TASK-403` | Phát triển giao diện Chat DeepWiki style & tích hợp API Client | Nhat Bui Khac -> Khoa Bui Trong | FSOFT - F1 - JDC | 22/09/2026 | 25/09/2026 | DeepWiki Chat UI | ✅ |
| `TASK-404` | Xây dựng tính năng hiển thị Source Citations (Trích dẫn nguồn) trên UI | Giang Tran Thi Thu | FSOFT - F1 - JDC | 24/09/2026 | 26/09/2026 | Citation UI Components | ✅ |
| `TASK-405` | Thực hiện Integration Testing và đo lường độ chính xác RAG (Accuracy) | Giang Luong Van | FSOFT - FA DF - GEM | 24/09/2026 | 26/09/2026 | RAG Evaluation Report | ✅ |
| `TASK-406` | Test các kịch bản ngoại lệ (Edge cases): file lỗi, câu hỏi lạ, thiếu dữ liệu | Minh Pham Ngoc | FSOFT - FA DF - GEM | 25/09/2026 | 26/09/2026 | Edge Case Test Matrix | ✅ |
| `TASK-407` | Soạn thảo Test Cases mẫu theo chuẩn ASPICE SWE.6 cho dự án CL4/OVCPE | Quoc Truong Phu | FSOFT - F1 - JDC | 22/09/2026 | 26/09/2026 | **Test Cases Deliverables** | ✅ |
| `TASK-408` | Lưu trữ Session Context: tóm tắt + tham chiếu tài liệu AUTOSAR theo từng phiên, lưu theo thư mục ngày-giờ, chỉ lưu khi người dùng đồng ý, tự xoá sau 24h (backend logic only) | Minh Pham Ngoc | FSOFT - FA DF - GEM | 02/10/2026 | 02/10/2026 | Session Context Storage Module | ✅ |
| **PHASE 5** | **UI Polish, System Verification & Final Submission** |  |  | **29/09/2026** | **03/10/2026** |  |  |
| `TASK-501` | Tối ưu hóa UI/UX và responsive trên các thiết bị cho giao diện Workspace | Nhat Bui Khac -> Khoa Bui Trong | FSOFT - F1 - JDC | 29/09/2026 | 01/10/2026 | Polished Frontend App | ✅ |
| `TASK-502` | Review tổng thể giao diện, test user interaction và fix bug UI | Giang Tran Thi Thu | FSOFT - F1 - JDC | 01/10/2026 | 02/10/2026 | UI Bug-fix Report | ✅ |
| `TASK-503` | Đánh giá chất lượng câu trả lời cuối cùng của AI (Relevance & Faithfulness) | Giang Luong Van | FSOFT - FA DF - GEM | 30/09/2026 | 02/10/2026 | AI Quality Assessment | ✅ |
| `TASK-504` | Thực hiện End-to-End System Testing toàn hệ thống trước khi release | Minh Pham Ngoc | FSOFT - FA DF - GEM | 01/10/2026 | 03/10/2026 | System Verification Sign-off | ✅ |
| `TASK-505` | Soạn thảo báo cáo cuối kỳ, chuẩn bị Slide thuyết trình & kịch bản Final Demo | Linh Duong Thi Phuong -> Minh Pham Ngoc | FSOFT - FA - CDC | 29/09/2026 | 03/10/2026 | **Slides & Demo Package** | ✅ |
| `TASK-506` | Thêm sự kiện đóng chat session (khi đóng trình duyệt hoặc bấm New Chat) và popup hỏi người dùng có lưu context không | Minh Pham Ngoc | FSOFT - FA DF - GEM | 03/10/2026 | 03/10/2026 | Close-Session Event & Save-Context Prompt | ✅ |

---