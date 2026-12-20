# Roadmap 4 tuần

Mỗi tuần project xây tiếp trên tuần trước. Mỗi buổi: Minigame → Review project → Kiến thức mới → Project works.

## Tuần 1 — Harness & Agent nền tảng (ManVT làm một mình)

Chủ đề: Harness, LangChain, Multi-agent, LangSmith, Cost & ROI. Hạn: 9:00 thứ Hai tuần sau (theo slide mẫu, cần xác nhận ngày).

Đã chốt: đề tài AUTOSAR, persona, scope 9 module CP, success criteria, OpenAI `gpt-4o-mini`, Streamlit, slide HTML.

Trạng thái 19/12/2026: việc 1–11 đã xong. Đã chạy thật với GPT-4o-mini qua cổng AI khoá học và LangSmith (region AWS): 5 trace demo, 4/4 live test, eval 11/15 → sửa 3 lỗi thật → **15/15**, 60 unit test pass, chi phí đo thật 0.000321 USD/lượt (tổng chi tuần 1 ≈ 0.01 USD). Số đo thật đã điền vào `COST_TABLE.md`, `TEST_PLAN.md` và slide. **Còn lại:** chụp màn hình trace (lưu 14 ngày) cho slide trace, tập trình bày, đẩy repo lên GitLab.

Thứ tự làm, ưu tiên theo trọng số điểm (làm đủ "lõi" trước rồi mới làm đẹp):

| # | Việc | Tiêu chí | Ước lượng |
|---|---|---|---|
| 1 | Khung repo theo 5 tầng, `uv sync`, `.env` với OpenAI key | | 0,5 giờ |
| 2 | Dữ liệu: tóm tắt 9 module (`modules.json`), glossary ~30 thuật ngữ, ~30–40 chunk tóm tắt spec có requirement ID tham chiếu, 2–3 cấu hình ECU mock theo team | W1.2 | 3–4 giờ |
| 3 | 4 tool + docstring rõ ràng, `get_my_project_config` lấy team từ runtime context | W1.2 (15%) | 2 giờ |
| 4 | Agent `create_agent` + `ModelCallLimitMiddleware(run_limit=5)` + fallback, chạy được qua CLI | W1.2, W1.1 | 1–2 giờ |
| 5 | Verification: allowlist module, kiểm trích dẫn; lọc PII trước context | W1.1 | 2 giờ |
| 6 | Test theo `TEST_PLAN.md` (unit dùng fake model + vài test gọi model thật) | C1–C6, W1.4 | 2–3 giờ |
| 7 | Operations: đếm token/latency/cost từ `usage_metadata`; bật LangSmith khi có key, chụp trace mẫu + 1 lỗi debug qua trace | W1.4 (10%), W1.5 | 1–2 giờ |
| 8 | Bảng cost đo thật + ước tính quy mô + ROI (`COST_TABLE.md`) | W1.5 (5%) | 1 giờ |
| 9 | Phân tích pattern multi-agent: router CP/AP/Config (chỉ phân tích, chưa code) | W1.3 (10%) | 1 giờ |
| 10 | Streamlit demo: câu trả lời + nguồn + trace_id | Live demo | 1–2 giờ |
| 11 | Slide HTML theo dàn ý `MASTER_PLAN.md` mục 7, tập trình bày 15 phút | Tất cả | 2–3 giờ |

Nếu thiếu thời gian: giữ 1–8 và 11, demo bằng CLI thay cho Streamlit, phần W1.3 làm 1 slide phân tích.

LangSmith: cả nhóm dùng chung 1 tài khoản free và 1 key (project `man-ai-lab`). Trace chỉ lưu 14 ngày nên lưu link/ảnh trace cần cho slide trước buổi review.

## Tuần 2 — Kết nối công cụ & tri thức

Chủ đề: MCP, RAG, RAGAS, LangGraph.

- [ ] Vector RAG cho corpus spec AUTOSAR (chunk, embedding, vector DB) → tầng context
- [ ] Kết nối hệ thống ngoài qua MCP → tầng tool
- [ ] Chuyển orchestration sang LangGraph cho luồng có nhánh
- [ ] Đánh giá RAG bằng RAGAS

## Tuần 3 — Governance, Security & AgentOps

Chủ đề: Guardrail, HITL, DeepEval, LangFuse.

- [ ] Guardrail input/output, chống prompt injection
- [ ] HITL cho hành động có rủi ro (VD đề xuất sửa cấu hình ECU/ARXML)
- [ ] Eval với DeepEval, regression trên dataset
- [ ] Observability với LangFuse

## Tuần 4 — Orchestration & Sensor

Chủ đề: Multi-agent, Deep Agents, chọn công cụ, A2A.

- [ ] Multi-agent CP / AP / Config theo pattern đã chọn
- [ ] Verifier agent, điều kiện dừng cho xử lý hàng loạt
- [ ] A2A (nếu phù hợp)
- [ ] Review tổng: demo, test, trace, cost, giới hạn đã biết

## Phân công

Tuần 1: ManVT làm và trình bày toàn bộ. Từ Tuần 2, khi có thêm thành viên, điền bảng dưới (ai làm phần nào tự trình bày phần đó).

| Phần | Người phụ trách |
|---|---|
| Business problem & solution | |
| Architecture (5 tầng, request flow) | |
| Implementation: tools + verification | |
| Implementation: orchestration + context | |
| Test plan, trace, cost | |
