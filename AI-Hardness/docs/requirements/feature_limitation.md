# Giới hạn tính năng (Feature Limitations)

Các tính năng **chưa có** hoặc **chưa đầy đủ** theo từng Phase. Chi tiết về công nghệ xem [implementation_limitation.md](implementation_limitation.md).

| Phase | # | Giới hạn tính năng | Tác động |
| :---: | :---: | :--- | :--- |
| **2** | 2.1 | Đã có tool parse PDF local (CLI `autosar_pdf`), nhưng **chưa có tool hiển thị kết quả parsing** đầy đủ. Tab "Duyệt tài liệu" chỉ hiện chunk dạng text, chưa render bảng, hình, diagram. | Khó kiểm tra parser đúng hay sai bằng mắt. |
| **2** | 2.2 | **Chưa có tool lưu và cho người dùng download/mở** hình ảnh, bảng, nội dung đã parse. Download chỉ trả file gốc. | Không tái sử dụng được kết quả parsing ngoài hệ thống. |
| **2** | 2.3 | Approve mới áp dụng cho **cả tài liệu** (kèm sửa text từng chunk). **Chưa duyệt riêng** từng hình, bảng, diagram. | Một bảng/hình sai vẫn đi vào index nếu duyệt cả tài liệu. |
| **3** | 3.1 | **Không có câu trả lời mẫu** (golden answers) để so sánh và đánh giá. | Chưa đo được chất lượng câu trả lời một cách lặp lại. |
| **3** | 3.2 | AI chỉ trả lời câu hỏi **tìm kiếm thông tin**. Chưa trả lời câu hỏi thiết kế. | Không dùng được cho việc ra quyết định thiết kế. |
| **3** | 3.3 | Chưa **đề xuất thiết kế HLD / LLD**. | Phải viết thiết kế thủ công. |
| **3** | 3.4 | Chưa **tổng hợp và sắp xếp tài liệu theo cấu trúc chuẩn** (phân loại work product theo process framework). Tính năng phân loại theo ASPICE đã bị loại bỏ. | Chưa có đầu ra theo cấu trúc process cụ thể. |
| **4** | 4.1 | Có logic **lưu** context/session (chat session, feedback memory) nhưng **chưa có logic dùng lại** context của session trước khi hỏi. | Mỗi câu hỏi độc lập, không nhớ ngữ cảnh. |

## Ghi chú

- Mục 2.1 và 2.3 viết theo hiện trạng code: tab review và nút approve **đã có**, giới hạn nằm ở phạm vi (chỉ text, chỉ cả tài liệu).
- Mục 3.2–3.4: prompt hiện chỉ có hướng dẫn **review** (traceability, consistency, verifiability) ([guidance.py](backend/app/prompts/guidance.py)), chưa có prompt sinh thiết kế. Phân loại theo ASPICE process đã bị loại bỏ (xem phần "Changed features" trong README).
