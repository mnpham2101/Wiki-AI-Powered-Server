# Project Context — man-ai-lab

> Nguồn: biên bản họp "AIE10 Workshop 1 – Designing & Developing a Domain AI Chat Assistant" (19/12/2026, `mtg-minute.md`, do AI tạo nên cần kiểm tra lại) và slide workshop Tuần 1 (`mtg-slide/`).
> Các quyết định đã chốt qua phỏng vấn ngày 19/12/2026 nằm ở mục 2.

## 1. Mục tiêu dự án

Thiết kế và phát triển một **domain AI chat assistant** dựa trên **Harness Runtime Architecture** trong 4 tuần (mock project của khoá học). Project tuần sau xây tiếp trên project tuần trước: Tuần 1 làm chắc thì 3 tuần sau đỡ phải làm lại.

Nhóm phải chứng minh sản phẩm bằng: **live demo, test case, trace, bảng chi phí và các giới hạn đã biết**.

## 2. Bài toán (Domain): AUTOSAR Assistant

Đề tài đã chọn (theo `draft-goal.md`): **chatbot hỏi đáp về AUTOSAR**. Thiết kế chi tiết, sơ đồ kiến trúc và kế hoạch ở `docs/MASTER_PLAN.md`.

| Mục | Nội dung |
|---|---|
| Đề tài | Chatbot hỏi đáp AUTOSAR, trả lời có trích dẫn spec (Classic Platform trước, Adaptive sau) |
| Người dùng (persona) | Chính: kỹ sư embedded mới vào dự án AUTOSAR. Phụ: kỹ sư tích hợp BSW |
| Pain point | Spec dài và nhiều, thuật ngữ dày, khó tìm đúng requirement, hỏi senior tốn thời gian |
| Phạm vi Tuần 1 | Module CP giao tiếp/chẩn đoán/bộ nhớ (Com, PduR, CanIf, CanTp, Dcm, Dem, NvM, Os, RTE), glossary, cấu hình ECU mock của team người hỏi |
| Ngoài phạm vi | Sinh code production, câu hỏi không liên quan AUTOSAR, tư vấn licensing → fallback |
| Success criteria | ≥ 90% câu test đúng ý và có trích dẫn hợp lệ; 0 trích dẫn bịa; 0 lộ cấu hình team khác; ≤ 5 model call/lượt; latency và cost/lượt đo từ trace |
| LLM | OpenAI `gpt-4o-mini` (API key được cấp sẵn) |
| Dữ liệu | Tuần 1: tóm tắt do mình tự viết; Tuần 2: thêm PDF spec để làm RAG |
| Demo | Web chat bằng Streamlit |
| Slide | HTML |
| Nhân sự | Nhóm nhiều người, nhưng Tuần 1 do **ManVT làm một mình** và trình bày toàn bộ |
| Hậu cần | Theo slide mẫu: deadline 9:00 thứ Hai tuần sau, nộp qua Git repo + Teams, trình bày 15 phút + 5 phút Q&A (nên xác nhận lại với giảng viên) |
| LangSmith | Cả nhóm dùng chung 1 tài khoản free (gói Developer: 1 seat, 5.000 trace/tháng, lưu 14 ngày), 1 key và project `man-ai-lab`. Key chia sẻ riêng trong nhóm, không commit. Cần cho W1.4 Tuần 1 |

Các ví dụ HR (tra ngày phép) ở mục 4–5 là bài minh hoạ của giảng viên, giữ lại để hiểu nguyên lý. Cách ánh xạ sang AUTOSAR ở `docs/MASTER_PLAN.md` mục 2.

## 3. Nguyên lý cốt lõi: Agent = Model + Harness

- **Model**: chỉ suy luận và đề xuất. Đầu ra là chữ hoặc một yêu cầu gọi tool dạng JSON. Model **không** tự gọi API, **không** tự ghi dữ liệu, **không** tự kiểm tra quyền.
- **Harness**: toàn bộ code bao quanh model. Quyết định model thấy gì, được làm gì, chạy theo thứ tự nào, kiểm tra gì và ghi lại gì.
- **Vì sao tách ra**: đổi model, giữ harness. Thứ phải đúng 100% (ai đang hỏi, được xem gì, khi nào dừng) nằm trong code, không giao cho model.

## 4. Năm tầng của harness (ví dụ của giảng viên: trợ lý HR)

| Tầng | Trả lời câu hỏi | Trong trợ lý HR | Thiếu tầng này thì | Làm dày ở |
|---|---|---|---|---|
| **Context** | Model thấy gì? | Prompt ngắn, `employee_id` từ SSO, danh sách tool được phép | Không biết ai hỏi; nhồi hết vào prompt thì prompt phình to | Tuần 2: RAG |
| **Tools** | Model được làm gì? | `get_leave_balance`, `get_leave_policy` gọi HR API thật | Model đoán, bịa ra số liệu | Tuần 2: MCP |
| **Orchestration** | Thứ tự nào, khi nào dừng? | Vòng lặp model → tool → model, tối đa 5 lần gọi model | Lặp không có điểm dừng, tốn tiền | Tuần 2: LangGraph; Tuần 4: multi-agent |
| **Verification** | Đề xuất có hợp lệ? Kết quả có đúng? | Chặn tham số danh tính, kiểm quyền, so số trong câu trả lời với dữ liệu tool | Lộ dữ liệu của người khác | Tuần 3: guardrail, HITL, DeepEval |
| **Operations** | Đã xảy ra gì, tốn bao nhiêu? | Trace từng bước, token, latency, chi phí mỗi lượt | Có lỗi không biết ở đâu, không biết tốn bao nhiêu | Tuần 1: LangSmith; Tuần 3: LangFuse |

## 5. Request flow mẫu của giảng viên ("Tôi còn bao nhiêu ngày phép?")

1. **User** hỏi.
2. **Context**: gắn `employee_id` từ phiên đăng nhập (SSO), ghép system prompt + câu hỏi + danh sách tool.
3. **LLM lần 1**: đề xuất gọi `get_leave_balance()` (không tham số).
4. **Verification**: kiểm tra tool, tham số, quyền, ngân sách (số lần gọi).
5. **Tool**: harness gọi HR API thật → `{"remaining_days": 7.5, "year": 2026}`.
6. **LLM lần 2**: đọc kết quả tool, soạn câu trả lời.
7. **Verification**: tách số trong câu trả lời, so với dữ liệu tool.
8. **Operations**: ghi trace_id, model calls (2), tool calls (1), latency, token, cost.
9. **User** nhận "Bạn còn 7,5 ngày phép năm 2026."

Tổng: 2 lần gọi LLM, 1 lần gọi tool, 2 lần kiểm tra.

## 6. Quy tắc thiết kế bắt buộc (rút từ buổi họp)

### Danh tính và phân quyền
- `employee_id` **luôn** lấy từ session/runtime context (`ToolRuntime[Ctx].context`), **ẩn khỏi schema** tool. Model không thấy, không điền, không sửa được.
- Phân quyền thực thi **tại tool và tầng verification**, không dựa vào system prompt (người dùng có thể prompt injection để model bỏ qua hướng dẫn).
- Lỗi điển hình cần có test: model lấy tên từ câu chữ → API tìm gần đúng ra nhân viên khác → lộ dữ liệu.

### Verification
- Kiểm tra: tool có được phép gọi? tham số đúng kiểu? đúng phạm vi quyền?
- Tham số sai/không hợp lệ → **không gọi tool**, yêu cầu model tạo lại đề xuất.
- Sau khi model trả lời: đối chiếu số liệu với dữ liệu tool.

### Tool design
- Model chỉ nhìn **tên, tham số, schema, docstring**, không đọc code bên trong.
- Docstring nêu rõ mục đích, đầu vào, xử lý, đầu ra. Các tool gần giống nhau (ngày phép vs chính sách) phải có mô tả khác biệt rõ.
- Mô tả chi tiết để trong docstring, không nhồi vào system prompt.
- Tool bên thứ ba được phép nhưng phải: tính chi phí vào bảng cost, có trace, đánh giá bảo mật/audit của nhà cung cấp; thiếu thông tin thì không mặc định dùng.

### Context và system prompt
- System prompt ngắn: vai trò + nguyên tắc. Code chọn đúng prompt cho từng nhiệm vụ/bước; model không tự chọn prompt.
- Dùng router hoặc tool search để chỉ nạp domain, tài liệu, tool liên quan.
- RAG làm dày tầng context (chunk → embedding → vector DB → retrieve → đưa vào context), không phải tầng riêng.

### Bảo mật dữ liệu
- Lọc trước context: phát hiện và thay PII (email, số điện thoại, secret) bằng placeholder trước khi đưa vào model.
- Không hard-code API key/secret; quản lý ngoài code (`.env`, secret manager). File được đọc phải nằm trong allowlist.

### Orchestration và điều kiện dừng
- Giới hạn số lần gọi model (VD tối đa 5) và số lần retry tool.
- Câu hỏi ngoài phạm vi → dừng sớm, yêu cầu người dùng mô tả lại.
- Tool/hệ thống lỗi quá số lần retry → trả "hệ thống tạm thời không hoạt động".
- Bắt đầu bằng **chain** nếu thứ tự đã biết; chỉ dùng **agent** khi bước tiếp theo phụ thuộc nội dung/kết quả.

### Multi-agent (mở rộng HR → IT → Finance)
- Tách agent khi các domain có tài liệu, tool, quy tắc độc lập.
- Router thêm 1 lần gọi model nhưng thường rẻ hơn gửi toàn bộ prompt + tool của 3 domain mỗi lần. Truyền kết quả phân loại qua state.
- Router phải có nhánh fallback cho câu ngoài phạm vi.
- Pattern: router, subagent, handoff, skill, custom workflow. Phải giải thích vì sao chọn, tránh áp dụng dư thừa.

## 7. Trace, evaluation, regression

- Trace phải hiện từng model call, tool call, tham số `employee_id`, API response, thời gian, token, lỗi.
- Mỗi lỗi thực tế → 1 example trong dataset (câu hỏi, người hỏi, đáp án tham chiếu).
- Sau mỗi thay đổi: chạy lại toàn bộ dataset với cùng evaluator, so sánh phiên bản.
- Test case bắt buộc phủ: happy path, lỗi quyền, tham số sai, tool lỗi, prompt injection, câu ngoài phạm vi, rò rỉ dữ liệu.

## 8. Chi phí

- Chi phí 1 lượt chat = Σ mọi model call trong request (input token × giá input + output token × giá output). Input tăng qua các vòng vì lịch sử + tool call + kết quả tool được gửi lại.
- Ví dụ minh hoạ của giảng viên (số giả định): 2.000 input + 300 output token/call, 3 call/lượt, 10.000 lượt/ngày ≈ 315 USD/ngày; route 70% câu đơn giản sang model rẻ bằng 1/10 → ≈ 116,55 USD/ngày.
- **Phải đo token thật trong trace**, không dùng số mô phỏng. Tool bên thứ ba cũng tính vào cost.
- Chi phí, tốc độ, độ chính xác là bài toán đánh đổi; mọi tối ưu phải kiểm chứng bằng dataset + trace. Streaming cải thiện cảm giác chờ nhưng không giảm token.

## 9. Lộ trình 4 tuần

| Tuần | Chủ đề | Công nghệ | Project mở rộng |
|---|---|---|---|
| 1 | Harness & Agent nền tảng | Harness, LangChain, Multi-agent, LangSmith, Cost & ROI | Trợ lý nền tảng + tool-calling + trace + cost |
| 2 | Kết nối công cụ & tri thức | MCP, RAG, RAGAS, LangGraph | Kết nối tài liệu, hệ thống ngoài, luồng có nhánh |
| 3 | Governance, Security & AgentOps | Guardrail, HITL, DeepEval, LangFuse | An toàn cho hành động có rủi ro |
| 4 | Orchestration & Sensor | Multi-agent, Deep Agents, chọn công cụ, A2A | Verifier, điều kiện dừng, xử lý hàng loạt |

## 10. Chấm điểm

- Điểm = 50% tiêu chí chung (C1–C6) + 50% tiêu chí riêng của tuần.
- Công thức: `Điểm = Σ (Rating ÷ 5 × Weight)`, rating 1–5 (Insufficient → Excellent), 11 tiêu chí tổng trọng số 100.
- Tiêu chí riêng Tuần 1:

| Mã | Tiêu chí | Trọng số | Nội dung |
|---|---|---|---|
| W1.1 | FDE & Harness Architecture | 10% | Use case theo góc nhìn FDE; 5 tầng và request flow |
| W1.2 | LangChain & tool-calling agent | **15%** | Chain/LCEL, prompt, tools và agent end-to-end |
| W1.3 | Multi-agent pattern selection | 10% | Pattern phù hợp; context, cost, parallelism, coordination |
| W1.4 | Observability with LangSmith | 10% | Traces, runs, datasets; debug và xử lý lỗi |
| W1.5 | Agent cost & ROI | 5% | Token/cost, ROI và đòn bẩy tối ưu |

W1.2 nặng nhất: chuẩn bị demo agent và giải thích tool-calling.

## 11. Review và trình bày

Thứ tự: **Business problem → Solution → Architecture → Implementation → Test plan & cases → Live demo → Q&A → Artifacts**.
Quy trình: Nộp artifacts → Trình bày & live demo → Q&A → Reviewer feedback.
**Ai làm phần nào trình bày phần đó** (điểm chấm theo thành phần và người phụ trách).

## 12. Đầu việc sau buổi 1

- [x] Chọn đề tài: chatbot hỏi đáp AUTOSAR (draft-goal.md).
- [x] Chốt persona, scope, success criteria, LLM (OpenAI gpt-4o-mini).
- [ ] Tạo tài khoản LangSmith free, chia sẻ key chung cho nhóm.
- [ ] Chốt kiến trúc + kỹ thuật dự kiến, giải thích vì sao chọn chain/agent/router/pattern.
- [ ] Nộp slide mô tả bài toán, kiến trúc, lý do chọn kỹ thuật trước buổi học tiếp theo.
- [ ] Phân công từng thành viên trình bày phần mình.
- [ ] Bộ test (thành công + lỗi), chạy lại toàn bộ sau mỗi thay đổi.
- [ ] Bảng chi phí: input/output token, số lần gọi model/tool, chi phí theo khối lượng.
- [ ] Kiểm soát thông tin nhạy cảm trước khi vào model; không hard-code secret.
