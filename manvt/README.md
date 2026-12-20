# man-ai-lab — AUTOSAR Assistant (Harness 5 tầng)

Mock project 4 tuần khoá AIE10: chatbot hỏi đáp về AUTOSAR, trả lời có trích dẫn spec, xây theo kiến trúc **Agent = Model + Harness** với 5 tầng: context, tool, orchestration, verification, operations.

## Bắt đầu

```bash
cp .env.example .env      # điền OPENAI_API_KEY (và LANGSMITH_API_KEY chung của nhóm), KHÔNG commit .env
                          # key khoá học đi qua cổng OPENAI_BASE_URL=https://aiportalapi.stu-platform.live/jpe; LangSmith dùng LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com
uv sync
uv run python -m assistant.app --user U01          # chat CLI
uv run streamlit run src/assistant/ui/streamlit_app.py   # web demo
uv run pytest                                      # 60 test, không cần API key
uv run pytest -m llm                               # test gọi OpenAI thật
uv run python evals/run_eval.py                    # chạy eval dataset (thêm --langsmith để đẩy lên LangSmith)
uv run python scripts/estimate_cost.py             # ước tính cost
uv run python scripts/summarize_logs.py            # bảng cost đo thật từ logs/turns.jsonl
uv run python scripts/trace_demo.py                # trace LangSmith bằng fake model (chỉ cần LangSmith key)
uv run python evals/run_eval.py --upload-only      # tạo dataset trên LangSmith (chỉ cần LangSmith key)
```

Người dùng mô phỏng SSO: `U01`, `U03` (TEAM_BODY), `U02` (TEAM_POWERTRAIN).

## Cấu trúc

```
src/assistant/
  context/        session.py (SSO mock), prompts.py, pii.py, scope.py
  tools/          knowledge_base.py (BM25), autosar_tools.py (4 tool)
  orchestration/  harness.py (create_agent + middleware + kiểm câu trả lời), glossary_chain.py (LCEL)
  verification/   tool_guard.py (trước tool), citation_check.py (sau trả lời)
  operations/     cost.py, metrics.py (token, latency, cost, log JSONL)
  app.py          CLI
  ui/             streamlit_app.py
data/             modules.json, glossary.json, corpus/, projects/, users.json
tests/            60 test (fake model) + test_live.py (-m llm)
evals/            datasets/week1.jsonl, run_eval.py
scripts/          estimate_cost.py, summarize_logs.py, trace_demo.py
slides/week1.html slide review Tuần 1 (mở bằng trình duyệt, phím ← →)
```

## Tài liệu

| File | Nội dung |
|---|---|
| [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md) | Design sản phẩm, sơ đồ kiến trúc, kế hoạch, dàn ý slide |
| [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) | Bài toán, quy tắc thiết kế, chấm điểm, đầu việc |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Sơ đồ 5 tầng, request flow, quyết định thiết kế |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Việc theo tuần, phân công trình bày |
| [docs/TEST_PLAN.md](docs/TEST_PLAN.md) | Test case happy path và lỗi |
| [docs/COST_TABLE.md](docs/COST_TABLE.md) | Bảng chi phí (ước tính + đo từ trace), ROI |
| [docs/MULTI_AGENT.md](docs/MULTI_AGENT.md) | Phân tích chọn pattern multi-agent (W1.3) |
| [slides/week1.html](slides/week1.html) | Slide review Tuần 1 |
| [docs/DEMO_GUIDE.html](docs/DEMO_GUIDE.html) | Hướng dẫn demo từng bước, gắn với 5 tầng kiến trúc |
| [CLAUDE.md](CLAUDE.md) | Hướng dẫn cho Claude Code |
| `mtg-minute.md`, `mtg-slide/` | Biên bản và slide buổi workshop 1 (nguồn gốc yêu cầu) |
| `draft-goal.md` | Ý tưởng sản phẩm và mục tiêu của nhóm |

## Trạng thái

Tuần 1: code, test, eval, demo và slide đã có. Còn lại: chạy với OpenAI key + LangSmith key để lấy trace và số cost đo thật (xem `docs/ROADMAP.md`).
