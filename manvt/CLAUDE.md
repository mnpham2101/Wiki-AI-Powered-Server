# CLAUDE.md

Hướng dẫn cho Claude Code khi làm việc trong repo này. Đọc `docs/PROJECT_CONTEXT.md` trước khi bắt đầu một tính năng mới.

## Dự án là gì

Mock project 4 tuần (khoá AIE10): **AUTOSAR Assistant**, chatbot hỏi đáp về AUTOSAR, xây theo **harness 5 tầng** (context, tool, orchestration, verification, operations). Trả lời phải có trích dẫn spec (tên tài liệu, release, requirement ID). Thiết kế và kế hoạch: `docs/MASTER_PLAN.md`.

Sản phẩm phải chứng minh được bằng: code chạy được, test case, trace LangSmith, bảng chi phí, giới hạn đã biết, slide review.

Nguồn gốc yêu cầu: `mtg-minute.md`, `mtg-slide/` (slide workshop Tuần 1, ví dụ là trợ lý HR) và `draft-goal.md` (ý tưởng AUTOSAR). Biên bản do AI tạo, nếu mâu thuẫn thì ưu tiên slide và hỏi lại người dùng.

## Stack

- Python 3.11+, quản lý bằng `uv`
- LangChain v1 (`langchain.agents.create_agent`, middleware, `ToolRuntime`), LangGraph (từ Tuần 2)
- Model: OpenAI `gpt-4o-mini` qua `langchain-openai` (API key được cấp sẵn). Khởi tạo bằng `init_chat_model(MODEL_NAME)` (mặc định `openai:gpt-4o-mini`) để đổi model qua env, không sửa harness
- Observability: LangSmith (Tuần 1), LangFuse (Tuần 3)
- Test: `pytest`; eval: LangSmith datasets, DeepEval/RAGAS (Tuần 2–3)

## Lệnh thường dùng

```bash
uv sync                          # cài dependency
uv run python -m assistant.app   # chạy chat CLI
uv run streamlit run src/assistant/ui/streamlit_app.py   # web demo
uv run pytest                    # chạy toàn bộ test
uv run pytest tests/test_x.py -k name   # chạy một test
uv run ruff check . && uv run ruff format .
```

## Cấu trúc thư mục (mỗi tầng harness một package)

```
src/assistant/
  context/        # Tầng 1: session (user_id, team_id), system prompt theo nhiệm vụ, lọc PII/bí mật, (T2) RAG retriever
  tools/          # Tầng 2: search_autosar_spec, get_module_info, lookup_glossary, get_my_project_config
  orchestration/  # Tầng 3: harness.py = create_agent + middleware + kiểm câu trả lời; glossary_chain.py (LCEL); router CP/AP/Config (T4)
  verification/   # Tầng 4: kiểm tool/tham số/quyền trước khi chạy; kiểm trích dẫn sau khi trả lời
  operations/     # Tầng 5: tracing, đếm token, tính cost, log lỗi/latency
  ui/             # streamlit_app.py: web chat demo (câu trả lời + nguồn + trace_id)
  app.py          # entrypoint CLI
tests/            # unit + regression (happy path và các ca lỗi)
evals/datasets/   # example từ lỗi thực tế: câu hỏi, người hỏi, đáp án tham chiếu
data/             # corpus/ (chunk spec tuyển chọn), modules.json, glossary.json, projects/ (cấu hình ECU mock theo team)
docs/             # context, kiến trúc, roadmap, test plan, bảng cost
slides/           # slide thuyết trình dạng HTML (dàn ý ở MASTER_PLAN mục 7)
```

Khi thêm code, đặt vào đúng tầng. Nếu một thay đổi chạm nhiều tầng, nói rõ trong commit/PR mỗi tầng đổi gì.

## Quy tắc bắt buộc (KHÔNG vi phạm)

1. **Danh tính không bao giờ là tham số model điền.** `user_id`, `team_id` lấy từ `runtime.context` (session), ẩn khỏi schema tool. `get_my_project_config` không nhận tên team/ECU từ model.
2. **Phân quyền nằm trong code**, tại tool và tầng verification. Không dựa vào system prompt để chặn truy cập cấu hình của team khác.
3. **Model chỉ đề xuất, harness thực thi.** Mọi tool call phải qua verification (tool có trong allowlist, tham số đúng kiểu và phạm vi). Không hợp lệ → không chạy, yêu cầu model đề xuất lại.
4. **Luôn có điều kiện dừng**: giới hạn số lần gọi model (mặc định 5, `ModelCallLimitMiddleware`), giới hạn retry tool, nhánh fallback cho câu ngoài phạm vi và cho lỗi hệ thống.
5. **Không hard-code secret.** API key đọc từ biến môi trường (`.env`, xem `.env.example`). Không commit `.env`. Không in secret ra log/trace.
6. **Lọc PII và bí mật trước context**: email, số điện thoại, password/API key, tên khách hàng/OEM trong câu hỏi được thay bằng placeholder trước khi gửi model.
7. **Sự thật kỹ thuật phải đến từ tool**: requirement ID, tên spec, tên API, giá trị cấu hình phải có trong kết quả tool. Verification tách các ID trong câu trả lời và chặn ID không có trong nguồn. Không tìm thấy nguồn → nói rõ, không trả lời theo trí nhớ model.
8. **Không đưa nguyên văn dài của spec AUTOSAR vào repo** (điều khoản sử dụng): chỉ trích đoạn ngắn hoặc tóm tắt, luôn ghi nguồn.

## Quy ước viết tool

- Model chỉ nhìn tên, schema, docstring. Docstring phải nêu: mục đích, đầu vào, xử lý, đầu ra, và khác gì với tool gần giống.
- Tên tool dạng động từ rõ nghĩa. Phân biệt rõ trong docstring: `search_autosar_spec` (văn bản spec), `get_module_info` (thông tin có cấu trúc của module), `lookup_glossary` (định nghĩa thuật ngữ).
- Mô tả chi tiết để trong docstring, giữ system prompt ngắn (vai trò + nguyên tắc).
- Tool bên thứ ba: bọc trong tầng tool, có trace, ghi chi phí vào `docs/COST_TABLE.md`, ghi rủi ro bảo mật.

## Chain hay agent

Mặc định dùng **chain (LCEL)** khi thứ tự xử lý đã biết. Chỉ dùng **agent** khi bước tiếp theo phụ thuộc nội dung câu hỏi/kết quả tool. Thêm router/multi-agent chỉ khi có lý do (domain độc lập, context quá dài) và ghi lý do vào `docs/ARCHITECTURE.md`.

## Test và regression

- Mỗi tính năng phải có test cho: happy path, lỗi quyền (hỏi cấu hình team khác), tham số sai, tool lỗi/timeout, prompt injection, câu ngoài phạm vi, trích dẫn bịa, rò rỉ dữ liệu.
- Unit test không gọi model thật: dùng `tests/fakes.py` (`ScriptedChatModel`, `ai(...)`). Test gọi model thật đánh dấu `@pytest.mark.llm` và chỉ chạy khi có API key.
- Mỗi bug thật → thêm example vào `evals/datasets/` và test regression tương ứng. Không xoá test cũ.
- Sau mỗi thay đổi: chạy lại toàn bộ `uv run pytest`.

## Observability và chi phí

- Bật LangSmith qua env (`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`). Cả nhóm dùng chung 1 key/project (tài khoản free, 14 ngày lưu trace). Khi chưa có key, code phải chạy bình thường khi tracing tắt, và vẫn tự đếm token/latency/cost từ `usage_metadata` của response.
- Mỗi request ghi: trace_id, số model call, số tool call, input/output token, latency, lỗi, cost.
- Cost = Σ mọi model call (input × giá input + output × giá output) + chi phí tool ngoài. Dùng **token đo thật từ trace**, giá lấy từ trang giá chính thức và ghi ngày tra cứu vào `docs/COST_TABLE.md`.

## Tài liệu cần giữ cập nhật

- `docs/MASTER_PLAN.md`: design sản phẩm, sơ đồ kiến trúc, kế hoạch, dàn ý slide
- `docs/PROJECT_CONTEXT.md`: bài toán, quy tắc, chấm điểm
- `docs/ARCHITECTURE.md`: sơ đồ 5 tầng, request flow, lý do chọn pattern
- `docs/ROADMAP.md`: việc theo tuần và deliverable
- `docs/TEST_PLAN.md`: danh sách test case và kết quả
- `docs/COST_TABLE.md`: bảng chi phí đo thật

## Phong cách

- Tài liệu và comment nghiệp vụ viết tiếng Việt; tên biến/hàm/commit message tiếng Anh.
- Type hints đầy đủ, `dataclass`/Pydantic cho context và output có cấu trúc.
- Thay đổi nhỏ, mỗi commit một mục đích.
