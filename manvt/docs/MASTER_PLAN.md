# Master Plan — AUTOSAR Assistant

> Nguồn: `draft-goal.md` (ý tưởng: chatbot hỏi đáp về AUTOSAR), `mtg-minute.md` và `mtg-slide/` (yêu cầu đề bài).
> Mục tiêu draft-goal: (1) project demo đúng yêu cầu đề bài, (2) slide thuyết trình cho demo. Yêu cầu: lập master plan trước, kèm design sản phẩm và sơ đồ kiến trúc; ưu tiên dùng API key đã được cấp sẵn làm LLM.

## 1. Tóm tắt sản phẩm

**AUTOSAR Assistant**: chatbot hỏi đáp về AUTOSAR (Classic Platform trước, Adaptive Platform sau), trả lời **có trích dẫn tài liệu** (tên spec, release, requirement ID như `SWS_Com_xxxxx`), xây theo harness 5 tầng.

| Mục | Nội dung (đã chốt 19/12/2026) |
|---|---|
| Persona chính | Kỹ sư embedded mới vào dự án AUTOSAR |
| Persona phụ | Kỹ sư tích hợp BSW cần tra nhanh spec |
| Pain point | Spec AUTOSAR rất dài (hàng trăm tài liệu, mỗi tài liệu hàng trăm trang), thuật ngữ dày, khó tìm đúng requirement; hỏi senior tốn thời gian |
| Giá trị | Trả lời nhanh, đúng nguồn, chỉ ra chỗ đọc tiếp trong spec; tra cấu hình ECU của chính dự án mình |
| Scope Tuần 1 | Classic Platform, nhóm module giao tiếp + chẩn đoán + bộ nhớ (VD: Com, PduR, CanIf, CanTp, Dcm, Dem, NvM, Os, RTE), glossary, cấu hình ECU mock của team |
| Ngoài phạm vi | Viết/sinh code production, câu hỏi không liên quan AUTOSAR, tư vấn pháp lý/licensing |
| Success criteria | ≥ 90% câu trong bộ test trả lời đúng ý và có trích dẫn hợp lệ; 0 trích dẫn bịa (ID không có trong nguồn); 0 lộ cấu hình của team khác; ≤ 5 lần gọi model/lượt; latency p95 và cost/lượt đo từ trace, ghi vào COST_TABLE |

## 2. Ánh xạ bài học HR (slide) → AUTOSAR

| Bài học trong buổi họp | Áp dụng cho AUTOSAR Assistant |
|---|---|
| `get_leave_balance` lấy employee_id từ SSO, model không điền | `get_my_project_config` lấy `team_id` từ session; model không truyền được team khác |
| Số liệu phải lấy từ HR API, không để model đoán | Requirement ID, tên API, tham số cấu hình phải lấy từ kho tài liệu / tool, không để model nhớ |
| Verification "tách số trong câu trả lời, so với dữ liệu tool" | Tách mọi requirement ID / tên spec trong câu trả lời, so với các đoạn đã retrieve; ID không có trong nguồn → chặn |
| `get_leave_balance` vs `get_leave_policy` cần docstring khác biệt | `search_autosar_spec` (văn bản spec) vs `get_module_info` (thông tin có cấu trúc) vs `lookup_glossary` (định nghĩa thuật ngữ) |
| Câu ngoài phạm vi → fallback | Câu không liên quan AUTOSAR → yêu cầu hỏi lại |
| Router HR/IT/Finance | Router Classic / Adaptive / Tooling-config (W1.3, triển khai Tuần 4) |

## 3. Design sản phẩm

### 3.1 Trải nghiệm người dùng
- Giao diện: CLI chat để phát triển, **Streamlit** web chat cho live demo Tuần 1.
- Mỗi câu trả lời gồm: nội dung ngắn gọn → danh sách **Nguồn** (spec, release, section/requirement ID) → gợi ý đọc tiếp.
- Khi không tìm thấy nguồn: nói rõ "không tìm thấy trong tài liệu hiện có", không trả lời theo trí nhớ model.

### 3.2 Tools (Tuần 1)

| Tool | Mục đích | Tham số model thấy | Ghi chú |
|---|---|---|---|
| `search_autosar_spec` | Tìm đoạn spec liên quan câu hỏi | `query: str`, `module: str \| None` (thêm `platform` khi có AP) | T1: keyword/BM25 trên kho chunk tuyển chọn; T2: vector RAG |
| `get_module_info` | Thông tin có cấu trúc của 1 module BSW: vai trò, layer, module trên/dưới, API chính | `module: str` (phải thuộc allowlist module) | Dữ liệu JSON tuyển chọn trong `data/` |
| `lookup_glossary` | Định nghĩa thuật ngữ/viết tắt (PDU, I-PDU, SWC, RTE, DTC…) | `term: str` | |
| `get_my_project_config` | Tóm tắt cấu hình ECU (mock ARXML) của **team người hỏi** | *(không tham số)* | `team_id` lấy từ `runtime.context`, ẩn khỏi schema |

### 3.3 Dữ liệu
- `data/corpus/`: Tuần 1 là tóm tắt do mình tự viết (có ghi spec, release, section tham chiếu); Tuần 2 thêm PDF spec để làm RAG. Chunk (tên tài liệu, release, section, requirement ID, nội dung). **Rủi ro licensing**: spec AUTOSAR tải công khai nhưng có điều khoản sử dụng; demo chỉ dùng trích đoạn ngắn hoặc tóm tắt do nhóm viết, ghi nguồn. Ghi rủi ro này vào slide "giới hạn đã biết".
- `data/modules.json`, `data/glossary.json`: dữ liệu có cấu trúc do nhóm soạn.
- `data/projects/`: cấu hình ECU mock cho 2–3 team (để test phân quyền).

## 4. Sơ đồ kiến trúc

![Sơ đồ kiến trúc AUTOSAR Assistant](images/architecture.png)

> Bản ảnh: `docs/images/architecture.png` (nguồn HTML: `docs/images/architecture.html`, sửa rồi chụp lại bằng trình duyệt). Bản mermaid bên dưới để chỉnh nhanh.

```mermaid
flowchart TB
    U[Kỹ sư - đã đăng nhập<br/>session: user_id, team_id] --> UI[CLI / Web chat]
    UI --> CTX

    subgraph H[Harness]
      direction TB
      CTX[1. Context<br/>Ctx user_id, team_id<br/>system prompt ngắn<br/>lọc PII + mã/cấu hình bí mật]
      ORC[3. Orchestration<br/>create_agent, tối đa 5 model call<br/>retry tool giới hạn, fallback ngoài phạm vi]
      V1[4a. Verification trước tool<br/>allowlist tool, kiểu tham số,<br/>module thuộc allowlist]
      TOOLS[2. Tools<br/>search_autosar_spec<br/>get_module_info<br/>lookup_glossary<br/>get_my_project_config]
      V2[4b. Verification sau trả lời<br/>mọi requirement ID / spec trích dẫn<br/>phải có trong kết quả tool]
      OPS[5. Operations<br/>LangSmith trace, token, latency, cost, lỗi]
    end

    CTX --> ORC
    ORC <--> LLM[(LLM<br/>OpenAI gpt-4o-mini)]
    ORC --> V1 --> TOOLS --> ORC
    ORC --> V2 --> UI
    TOOLS --> KB[(Kho tri thức<br/>corpus spec, modules.json,<br/>glossary.json)]
    TOOLS --> PRJ[(Cấu hình ECU mock<br/>theo team)]
    OPS -.-> CTX & ORC & TOOLS & V2
```

### Request flow ví dụ: "PduR khác gì Com?"
1. User hỏi → 2. Context gắn `team_id`, lọc PII, ghép prompt + tool → 3. LLM #1 đề xuất `get_module_info("PduR")`, `get_module_info("Com")`, `search_autosar_spec("PduR Com routing")` → 4. Verification: module thuộc allowlist → 5. Harness chạy tool → 6. LLM #2 soạn trả lời kèm nguồn → 7. Verification: các ID trích dẫn đều có trong kết quả tool → 8. Operations ghi trace → 9. User nhận câu trả lời + nguồn.

### Quyết định chain vs agent
- Câu "X là gì?" với X khớp chính xác glossary: **chain LCEL** `prompt | model | parser`, 1 model call (đã làm).
- Các câu còn lại: câu hỏi AUTOSAR thường cần chọn tool tuỳ nội dung (spec / module / cấu hình) và có thể gọi nhiều tool → **agent** (create_agent) với giới hạn 5 lần gọi model.
- Multi-agent: chưa cần ở Tuần 1. Phân tích cho W1.3: khi thêm Adaptive Platform và tooling, dùng **router** (CP / AP / Config) vì tài liệu và tool tách biệt; có nhánh fallback.

## 5. LLM

- OpenAI `gpt-4o-mini`, dùng API key đã được cấp sẵn (draft-goal). Tuần 2 dùng thêm model embedding của OpenAI cho RAG nếu key cho phép.
- Code dùng `init_chat_model(MODEL_NAME)` để đổi provider bằng biến môi trường, không sửa harness.
- Bảng cost dùng giá chính thức của đúng model được cấp, ghi ngày tra.

## 6. Kế hoạch theo tuần (bám lộ trình bài giảng)

Mỗi tuần project xây tiếp trên tuần trước, làm dày đúng tầng harness mà bài giảng tuần đó dạy. Tiêu chí riêng Tuần 2–4 chưa công bố; cập nhật khi có slide tuần đó.

| Tuần | Chủ đề bài giảng | Tầng harness được làm dày | Tính năng AUTOSAR Assistant | Deliverable review |
|---|---|---|---|---|
| 1 | Harness & Agent nền tảng: Harness, LangChain, Multi-agent, LangSmith, Cost & ROI | Cả 5 tầng ở mức cơ bản | Agent 4 tool (spec keyword search, module info, glossary, cấu hình ECU theo team), giới hạn 5 model call, kiểm trích dẫn, lọc PII | Code chạy được, request flow, trace LangSmith, bảng cost + ROI, phân tích pattern multi-agent, test, slide |
| 2 | Kết nối công cụ & tri thức: MCP, RAG, RAGAS, LangGraph | Context (RAG), Tool (MCP), Orchestration (LangGraph) | Vector RAG trên corpus spec; MCP server cho kho tri thức/cấu hình ECU; luồng có nhánh bằng LangGraph (VD: hỏi khái niệm → RAG, hỏi cấu hình → tool cấu hình) | Đánh giá RAG bằng RAGAS (faithfulness, context precision), so sánh với keyword search Tuần 1 |
| 3 | Governance, Security & AgentOps: Guardrail, HITL, DeepEval, LangFuse | Verification, Operations | Guardrail input/output (injection, rò rỉ cấu hình, nội dung ngoài phạm vi); HITL khi agent đề xuất thay đổi cấu hình ECU/ARXML; LangFuse | Bộ eval DeepEval (hallucination, faithfulness), regression trên dataset, dashboard vận hành |
| 4 | Orchestration & Sensor: Multi-agent, Deep Agents, chọn công cụ, A2A | Orchestration, Verification | Router CP / AP / Config với agent chuyên trách; verifier agent kiểm trích dẫn; xử lý hàng loạt (VD: rà một danh sách câu hỏi hoặc checklist cấu hình) với điều kiện dừng | Demo multi-agent, so sánh cost/accuracy single vs multi-agent, review tổng |

### Chi tiết Tuần 1 (đang làm)

| Giai đoạn | Việc | Đầu ra | Tiêu chí |
|---|---|---|---|
| P0. Chốt | Persona, scope, success criteria, LLM (đã xong 19/12); còn LangSmith key | PROJECT_CONTEXT.md mục 2 | W1.1 |
| P1. Dữ liệu | Tóm tắt tự viết cho 9 module CP, modules.json, glossary.json, 2–3 cấu hình team mock | `data/` | W1.2 |
| P2. Harness lõi | Context (Ctx, prompt, lọc PII) → Tools → Agent + middleware → Verification trước/sau | `src/assistant/` chạy qua CLI | W1.1, W1.2 |
| P3. Operations | LangSmith tracing, tổng hợp token/latency/cost theo request | Trace link, số liệu cost | W1.4, W1.5 |
| P4. Test & eval | 13 test case (TEST_PLAN), dataset LangSmith, chạy lại sau mỗi thay đổi | Bảng kết quả test | W1.4, C1–C6 |
| P5. Multi-agent | Phân tích router CP/AP/Config: context, cost, parallelism, coordination | 1 slide + mục ADR | W1.3 |
| P6. Demo + slide | Web chat hiển thị câu trả lời + nguồn + trace_id; slide theo mục 7 | Live demo, slide | Tất cả |

Mỗi tuần sau lặp lại cùng nhịp: cập nhật design + sơ đồ → code → test/eval → trace + cost → slide review.

## 7. Dàn ý slide thuyết trình

1. Business problem: bối cảnh, persona, pain point, scope, success criteria
2. Solution: cách tiếp cận, tính năng chính, vì sao agent (không phải chain), vì sao chưa multi-agent
3. Architecture: sơ đồ 5 tầng, request flow 9 bước, framework (LangChain v1, LangSmith)
4. Implementation: tool + docstring, danh tính từ runtime context, verification trích dẫn, điều kiện dừng, xử lý lỗi
5. Multi-agent pattern selection (W1.3): router CP/AP/Config, so sánh cost/context
6. Observability (W1.4): trace mẫu, một lỗi được debug qua trace, dataset
7. Cost & ROI (W1.5): bảng cost đo thật, ước tính theo quy mô, đòn bẩy tối ưu
8. Test plan & kết quả
9. Live demo
10. Giới hạn đã biết (licensing spec, độ phủ corpus, chưa có vector RAG ở T1)
11. Q&A

Tuần 1 do ManVT làm một mình nên trình bày toàn bộ. Từ Tuần 2 có thêm thành viên thì mỗi phần ghi tên người phụ trách, người đó tự trình bày. Slide làm bằng HTML trong `slides/`.
