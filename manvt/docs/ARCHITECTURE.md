# Kiến trúc — AUTOSAR Assistant (harness 5 tầng)

> Sơ đồ tổng quan, design sản phẩm và kế hoạch: `docs/MASTER_PLAN.md` mục 3–4. File này ghi chi tiết kỹ thuật từng tầng và các quyết định thiết kế. Cập nhật khi thêm RAG/MCP (T2), guardrail/HITL (T3), multi-agent (T4).

![Sơ đồ kiến trúc](images/architecture.png)

## Request flow ("PduR khác gì Com?")

| Bước | Tầng | Việc | Ví dụ dữ liệu |
|---|---|---|---|
| 1 | User | Gửi câu hỏi | "PduR khác gì Com?" |
| 2 | Context | Gắn user_id/team_id từ session, lọc PII, ghép prompt + tool | `Ctx(user_id="U01", team_id="TEAM_BODY")` |
| 3 | LLM #1 | Đề xuất tool | `get_module_info("PduR")`, `get_module_info("Com")`, (có thể thêm `search_autosar_spec("PduR Com routing")`) |
| 4 | Verification | Tool trong allowlist, module trong allowlist, kiểu tham số, ngân sách lượt gọi | hợp lệ → harness thực thi |
| 5 | Tool | Đọc kho tri thức | thông tin module + 3 chunk spec có requirement ID |
| 6 | LLM #2 | Soạn câu trả lời kèm Nguồn | "... Nguồn: SWS PduR §7.x, SWS Com §7.y" |
| 7 | Verification | Mọi ID/spec trích dẫn phải có trong kết quả tool | ID lạ → chặn, yêu cầu soạn lại hoặc báo không tìm thấy |
| 8 | Operations | Ghi trace | model calls, tool calls, latency, tokens, cost |
| 9 | User | Nhận câu trả lời + nguồn | |

## Thiết kế từng tầng

### 1. Context
- `Ctx` dataclass: `user_id`, `team_id` (từ session); về sau thêm `platform` (kết quả router).
- System prompt ngắn: vai trò (trợ lý AUTOSAR), nguyên tắc (chỉ trả lời dựa trên nguồn từ tool, luôn ghi nguồn, nói rõ khi không biết).
- Lọc PII/bí mật trong câu hỏi trước khi vào model.
- T2: vector RAG thay keyword search, đưa chunk vào context.

### 2. Tools
- `search_autosar_spec(query, module=None)`: trả đoạn spec kèm metadata (doc, release, section). Tham số `platform` sẽ thêm khi có Adaptive Platform.
- Mọi lỗi hạ tầng trong tool (file, I/O) quy về `ToolUnavailableError` để retry rồi dừng.
- `get_module_info(module)`: vai trò, layer, module trên/dưới, API chính. `module` phải thuộc allowlist.
- `lookup_glossary(term)`: định nghĩa thuật ngữ/viết tắt.
- `get_my_project_config(runtime)`: tóm tắt cấu hình ECU mock của **team trong session**. Không tham số.

### 3. Orchestration
- **Chain LCEL** (`orchestration/glossary_chain.py`): câu "X là gì?" mà X khớp chính xác glossary đi đường `prompt | model | StrOutputParser`, 1 model call, không tool-calling. Các câu còn lại đi agent.
- Toàn bộ lượt chạy dưới một run cha `autosar_assistant_turn` (RunnableLambda), nên LangSmith hiển thị một trace gồm agent, các tool và cả lần gọi sửa câu trả lời.
- `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + `ModelRetryMiddleware` (lỗi model như 429, timeout) + `ToolRetryMiddleware` (lỗi tool).
- Lỗi không lường trước, user không có phiên đăng nhập: trả thông báo, không để lộ traceback.
- Fallback: ngoài phạm vi → yêu cầu hỏi lại; tool lỗi quá retry → "hệ thống tạm thời không hoạt động".
- T4: router CP / AP / Config + nhánh fallback.

### 4. Verification
- Trước tool: allowlist tool, schema, module hợp lệ.
- Sau trả lời (`citation_check.verify_answer`):
  1. id nguồn trong ngoặc vuông phải có trong `sources` của tool đã chạy;
  2. requirement ID kiểu `SWS_/SRS_/ECUC_` phải có nguyên văn trong kết quả tool;
  3. trích dẫn cấu hình (`PRJ-`) thì mọi con số phải có trong dữ liệu cấu hình;
  4. không dùng tool nào thì chỉ được nói "chưa có / không tìm thấy".
  Sai thì sửa 1 lần, vẫn sai thì không trả lời (chain glossary thì trả nguyên văn định nghĩa).
- T3: guardrail, HITL, DeepEval (faithfulness/hallucination).

### 5. Operations
- LangSmith tracing cho mọi run; tổng hợp token/cost theo request cho `docs/COST_TABLE.md`.

## Ánh xạ code

| Tầng | File |
|---|---|
| Context | `src/assistant/context/session.py`, `prompts.py`, `pii.py`, `scope.py` |
| Tools | `src/assistant/tools/autosar_tools.py`, `knowledge_base.py` |
| Orchestration | `src/assistant/orchestration/harness.py` |
| Verification | `src/assistant/verification/tool_guard.py`, `citation_check.py` |
| Operations | `src/assistant/operations/metrics.py`, `cost.py`; LangSmith qua biến môi trường |

Id nguồn dùng để trích dẫn: `CP-<MODULE>-<nn>` (đoạn spec), `MOD-<module>`, `GLOSS-<thuật ngữ>`, `PRJ-<team>`. Tuần 1 corpus là tóm tắt tự viết nên không trích requirement ID gốc của AUTOSAR.

## Quyết định thiết kế (ADR ngắn)

| # | Quyết định | Lý do | Phương án đã cân nhắc |
|---|---|---|---|
| 1 | Danh tính/team qua `runtime.context`, ẩn khỏi schema | Chặn model truy cập cấu hình team khác | Kiểm quyền bằng prompt (loại: dễ bị injection) |
| 2 | Agent cho câu hỏi chung, chain LCEL cho câu định nghĩa | Câu hỏi chung cần chọn tool tuỳ nội dung; câu "X là gì?" có thứ tự xử lý biết trước nên dùng chain, rẻ hơn ~8 lần | Chỉ dùng agent cho mọi câu (tốn 2 call cho câu đơn giản) |
| 3 | Single agent ở Tuần 1 | 1 platform (CP), ít tool | Router ngay từ đầu (thêm 1 model call chưa cần) |
| 4 | Keyword/BM25 ở T1, vector RAG ở T2 | Bám lộ trình khoá, đơn giản để demo T1 | Vector DB ngay từ T1 |
| 5 | Verification trích dẫn bắt buộc | Domain kỹ thuật, trả lời sai nguồn gây hại; tương đương "so số với tool" trong ví dụ HR | Tin câu trả lời của model |
| 6 | OpenAI `gpt-4o-mini` qua `init_chat_model` | Có sẵn API key được cấp; rẻ, đủ cho tool-calling | Đổi model chỉ cần sửa `MODEL_NAME` |
