# Phân tích lựa chọn pattern multi-agent (tiêu chí W1.3)

## Bối cảnh

Tuần 1 chỉ có Classic Platform với 4 tool, base context ≈ 990 token. Lộ trình mở rộng: Adaptive Platform (ara::com, Execution Management, Diagnostics...) và mảng Tooling/Config (đọc ARXML, kiểm tra cấu hình). Mỗi mảng có corpus, tool và quy tắc riêng.

## Các pattern được giảng viên nêu

| Pattern | Cách hoạt động | Phù hợp AUTOSAR Assistant? |
|---|---|---|
| Single agent | Một agent thấy mọi tool | **Tuần 1: có.** 4 tool, context ngắn, chưa cần tách |
| Router | Phân loại câu hỏi rồi chuyển cho agent chuyên trách; có thể chạy song song nhiều agent | **Khi thêm AP + Config: có.** Ba mảng độc lập, câu hỏi thường thuộc rõ một mảng |
| Subagent | Agent chính gọi agent con như một tool | Phù hợp cho verifier (Tuần 4): agent con kiểm trích dẫn |
| Handoff | Chuyển hẳn hội thoại sang agent khác | Ít phù hợp: người dùng hay hỏi xen kẽ CP/AP trong một phiên |
| Skill | Nạp kiến thức/tool theo nhu cầu | Có thể thay router nếu số tool tăng chậm |
| Custom workflow | Bước cố định + agent | Dùng cho xử lý hàng loạt (Tuần 4): rà checklist cấu hình |

## Quyết định

1. **Tuần 1: single agent** (`create_agent` + 4 tool). Lý do: thêm router sẽ tốn thêm 1 model call mà chưa có lợi ích về context.
2. **Từ khi có ≥ 2 mảng (dự kiến Tuần 2–4): router CP / AP / Config** + nhánh fallback "chưa hỗ trợ".
   - Router chạy trước, dùng `gpt-4o-mini` với prompt ngắn (hoặc luật từ khoá nếu đủ chính xác), kết quả phân loại lưu trong state để agent chuyên trách không phân loại lại.
   - Câu hỏi so sánh CP với AP: router gọi song song hai agent, rồi gộp câu trả lời (parallelism).
   - Mỗi agent chuyên trách chỉ thấy tool và corpus của mảng mình, nên context gọn và ít chọn nhầm tool.

## Ước tính cost: single agent lớn vs router (khi có 3 mảng, mỗi mảng 4 tool)

| Phương án | Model calls / lượt | Input token / lượt (ước tính) | Ghi chú |
|---|---|---|---|
| Single agent thấy 12 tool | 2 | 2 × (≈ 2.700 base + câu hỏi + kết quả) ≈ 6.000 | Schema 12 tool gửi lại ở mỗi call |
| Router + agent chuyên trách | 1 + 2 | ≈ 300 (router) + 2 × (≈ 990 + câu hỏi + kết quả) ≈ 4.300 | Thêm 1 call nhưng tổng input giảm ~28% |

Kết luận khớp nhận xét trong buổi học: router thêm một lần gọi model nhưng thường rẻ hơn gửi toàn bộ prompt và tool của mọi domain ở mỗi lần gọi. Cần kiểm chứng bằng trace khi triển khai.

## Phối hợp (coordination)

- State chung: `domain` (kết quả router), `sources` (để verifier kiểm trích dẫn).
- Điều kiện dừng: giới hạn 5 model call cho cả lượt, tính cả router và các agent.
- Danh tính (`team_id`) vẫn truyền qua runtime context cho mọi agent, không qua prompt.
