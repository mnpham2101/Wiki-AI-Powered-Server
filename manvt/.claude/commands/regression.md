---
description: Biến một lỗi thực tế thành example + test regression, rồi chạy lại toàn bộ test
---

Lỗi cần đưa vào regression: $ARGUMENTS

1. Xác định lỗi nằm ở tầng nào (context, tool, orchestration, verification, operations), dựa vào trace nếu có.
2. Thêm example vào `evals/datasets/` gồm: câu hỏi, người hỏi (employee_id), đáp án tham chiếu.
3. Viết test tái hiện lỗi trong `tests/`, xác nhận test fail trước khi sửa.
4. Sửa ở đúng tầng, không vá bằng system prompt nếu là lỗi quyền/danh tính.
5. Chạy lại toàn bộ `uv run pytest`, thêm dòng vào `docs/TEST_PLAN.md`.
