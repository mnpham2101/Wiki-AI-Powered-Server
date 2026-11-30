# Giới hạn triển khai (Implementation Limitations)

Giải thích các công nghệ đã chọn, mức độ áp dụng ở từng Phase và giới hạn đi kèm. Giới hạn về tính năng xem [feature_limitation.md](feature_limitation.md).

## Tổng quan theo Phase

| Phase | Công nghệ | Mức áp dụng | Giới hạn |
| :---: | :--- | :--- | :--- |
| **2** | Thư viện đọc PDF và Word (PyMuPDF, pypdf, python-docx) | Đọc được PDF, DOCX, Markdown, TXT. Với PDF chuẩn AUTOSAR, tách được văn bản, bảng và sơ đồ. | Không nhận dạng chữ trong ảnh (không OCR), nên PDF scan bị từ chối. Hình ảnh trong DOCX/PDF bị bỏ qua và chỉ có cảnh báo. Bảng và sơ đồ chỉ đáng tin với PDF AUTOSAR. |
| **2** | Giao diện web tĩnh (HTML + JavaScript thuần) | Một trang gồm upload, duyệt kết quả parsing và chat. | Không dùng Next.js như kế hoạch ban đầu. Không có build, không có kiểm thử giao diện tự động. |
| **3** | Qdrant chạy local (cơ sở dữ liệu vector) | Lưu vector của tài liệu, tách riêng theo workspace, trong file trên máy. | Cùng lúc chỉ một tiến trình truy cập được và không mở rộng ngang. Chưa thể xoá hoặc cập nhật một tài liệu riêng lẻ, chỉ xoá được cả workspace. |
| **3** | Dịch vụ embedding của OpenAI hoặc Gemini | Biến văn bản thành vector. Tự chọn dịch vụ theo API key có sẵn. | Bắt buộc có API key và nội dung tài liệu được gửi ra dịch vụ bên ngoài. Đổi mô hình embedding thì số chiều vector đổi, phải index lại toàn bộ tài liệu. |
| **3** | Tìm kiếm kết hợp: ngữ nghĩa (vector) + từ khoá (BM25), sau đó xếp hạng lại | Lấy các đoạn liên quan nhất làm căn cứ trả lời, có trích dẫn nguồn. | Bước xếp hạng lại chỉ dựa trên độ trùng từ khoá, không hiểu ngữ nghĩa. Câu hỏi diễn đạt khác từ ngữ trong tài liệu có thể bị xếp thấp. |
| **3** | Mô hình ngôn ngữ (gpt-4o-mini hoặc Gemini Flash) cùng bộ prompt review | Trả lời câu hỏi tìm kiếm thông tin và review tài liệu (traceability, consistency, verifiability). Phân loại theo ASPICE process đã bị loại bỏ. | Prompt chỉ phục vụ hỏi đáp và review, chưa có prompt để sinh thiết kế. Không có cơ chế tự kiểm tra câu trả lời có bám đúng tài liệu hay không. |
| **4** | Lưu dữ liệu bằng file JSON | Lưu workspace, kết quả duyệt, phiên chat và feedback. | Không có cơ sở dữ liệu thật: không khoá ghi, không truy vấn, không phù hợp nhiều người dùng đồng thời. |
| **4** | Máy chủ API (FastAPI) | Cung cấp upload, hỏi đáp, duyệt tài liệu, chạy agent review. | Chưa có đăng nhập và phân quyền. Tên người duyệt do người dùng tự nhập. |
| **4** | Agent review và agent sinh test case | Chạy theo yêu cầu, có bước duyệt hoặc từ chối kết quả. | Chạy ngay trong lúc gửi yêu cầu, chưa có hàng đợi xử lý nền. Tài liệu lớn có thể phải chờ lâu. |
| **5** | Bộ kiểm thử tự động và đo độ đầy đủ của parser | Đo tỷ lệ văn bản và ô bảng không bị mất khi parse. | Chỉ thử trên 3 PDF AUTOSAR thật, chủ yếu đo độ đầy đủ văn bản. Chưa đo chất lượng câu trả lời của AI một cách tự động. |

## Giới hạn theo nhóm

### 1. Đọc và xử lý tài liệu (Phase 2)
- Chưa nhận dạng chữ trong ảnh nên không xử lý được tài liệu scan.
- Sơ đồ chỉ được trích từ PDF AUTOSAR. Người dùng chưa mở hoặc tải được sơ đồ đã trích.

### 2. Tìm kiếm và trả lời (Phase 3)
- Phụ thuộc dịch vụ AI bên ngoài. Chưa có lựa chọn chạy mô hình ngay trên máy nội bộ.
- Chưa có giới hạn số lần gọi, theo dõi chi phí hay lưu tạm kết quả để giảm gọi lặp.
- Mỗi câu hỏi được tìm kiếm riêng lẻ, chưa dùng lịch sử hội thoại để hiểu câu hỏi nối tiếp.
- Khi không thấy kết quả trong process đã chọn, hệ thống tìm trên cả workspace. Câu trả lời có thể trích tài liệu thuộc process khác.

### 3. Lưu trữ và bảo mật (Phase 4)
- Dữ liệu lưu dạng file, ghi lại toàn bộ file mỗi lần cập nhật.
- Ai truy cập được hệ thống đều có thể xoá workspace hoặc duyệt tài liệu.

### 4. Vận hành
- Nhật ký hệ thống còn đơn giản, chưa phân mức cảnh báo.
- Chưa có cấu hình triển khai tự động (đóng gói container, CI).
