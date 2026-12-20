---
description: Thêm một tool mới vào harness theo đúng quy tắc 5 tầng
---

Thêm tool: $ARGUMENTS

Làm theo CLAUDE.md:
1. Viết tool trong `src/assistant/tools/` với docstring nêu mục đích, đầu vào, xử lý, đầu ra, và khác gì với tool gần giống.
2. Nếu tool đụng dữ liệu cá nhân: danh tính lấy từ `runtime.context`, không đưa vào schema.
3. Thêm kiểm tra vào `src/assistant/verification/` (allowlist, kiểu tham số, phạm vi quyền).
4. Đăng ký tool trong agent ở `src/assistant/orchestration/`.
5. Viết test: happy path, lỗi quyền, tham số sai, tool lỗi. Cập nhật `docs/TEST_PLAN.md`.
6. Chạy `uv run pytest` và báo kết quả.
