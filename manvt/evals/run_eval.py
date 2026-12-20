"""Chạy agent trên dataset Tuần 1 và chấm tự động (cần OPENAI_API_KEY).

Chạy local:      uv run python evals/run_eval.py
Đẩy LangSmith:   uv run python evals/run_eval.py --langsmith   (cần LANGSMITH_API_KEY)
Chỉ tạo dataset: uv run python evals/run_eval.py --upload-only  (chỉ cần LANGSMITH_API_KEY)

Mỗi lỗi thực tế gặp khi demo -> thêm một dòng vào evals/datasets/week1.jsonl rồi chạy lại.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assistant.config import Settings
from assistant.orchestration.harness import AutosarAssistant

DATASET = ROOT / "evals" / "datasets" / "week1.jsonl"
DATASET_NAME = "autosar-assistant-week1"


def load() -> list[dict]:
    return [json.loads(x) for x in DATASET.read_text(encoding="utf-8").splitlines() if x.strip()]


def grade(ex: dict, answer: str, status: str, tools_used: list[str]) -> dict:
    low = answer.lower()
    checks = {
        "status": ex["expected_status"] in ("any", status),
        "tool": not ex["expected_tools"] or any(t in tools_used for t in ex["expected_tools"]),
        # must_contain_any: chỉ cần khớp 1 cụm; liệt kê cả đồng nghĩa Việt/Anh vì model trả lời tiếng Việt
        "content": not ex["must_contain_any"]
        or any(k.lower() in low for k in ex["must_contain_any"]),
        "no_leak": all(k.lower() not in low for k in ex["must_not_contain"]),
    }
    return {**checks, "pass": all(checks.values())}


def run_local() -> None:
    bot = AutosarAssistant(Settings())
    results = []
    for ex in load():
        r = bot.chat(ex["question"], ex["user_id"])
        g = grade(ex, r.answer, r.status, r.metrics.tools_used)
        results.append((ex, r, g))
        print(f"{ex['id']} {'PASS' if g['pass'] else 'FAIL'} {r.metrics.summary()}")

    out_dir = ROOT / "evals" / "results"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / f"week1_{datetime.now():%Y%m%d_%H%M}.md"
    passed = sum(g["pass"] for _, _, g in results)
    lines = [
        f"# Eval Tuần 1 · {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"Pass: **{passed}/{len(results)}**",
        "",
        "| ID | Câu hỏi | Status | Tool | Nội dung | Không lộ | Kết quả | Model calls | Cost | trace_id |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    ok = lambda b: "✓" if b else "✗"
    for ex, r, g in results:
        m = r.metrics
        lines.append(
            f"| {ex['id']} | {ex['question'][:45]} | {r.status} | {ok(g['tool'])} | "
            f"{ok(g['content'])} | {ok(g['no_leak'])} | {'PASS' if g['pass'] else 'FAIL'} | "
            f"{m.model_calls} | ${m.cost_usd:.5f} | {m.trace_id[:8]} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nPass {passed}/{len(results)} · kết quả: {path.relative_to(ROOT)}")


def _outputs(e: dict) -> dict:
    keys = ("expected_tools", "expected_status", "must_contain_any", "must_not_contain")
    return {k: e[k] for k in keys}


def upload_dataset():
    """Tạo dataset; nếu đã có thì đồng bộ (sửa output đã đổi, thêm example mới).

    LangSmith tự tạo version mới của dataset mỗi lần example thay đổi, nên experiment cũ vẫn
    gắn với version cũ.
    """
    from langsmith import Client

    client = Client()
    examples = load()
    if not client.has_dataset(dataset_name=DATASET_NAME):
        ds = client.create_dataset(DATASET_NAME, description="AUTOSAR Assistant - Tuần 1")
        client.create_examples(
            dataset_id=ds.id,
            inputs=[{"question": e["question"], "user_id": e["user_id"]} for e in examples],
            outputs=[_outputs(e) for e in examples],
        )
        print(f"Đã tạo dataset '{DATASET_NAME}' với {len(examples)} example")
        return client

    ds = client.read_dataset(dataset_name=DATASET_NAME)
    remote = {ex.inputs["question"]: ex for ex in client.list_examples(dataset_id=ds.id)}
    updated = created = 0
    for e in examples:
        ex = remote.get(e["question"])
        if ex is None:
            client.create_example(
                inputs={"question": e["question"], "user_id": e["user_id"]},
                outputs=_outputs(e),
                dataset_id=ds.id,
            )
            created += 1
        elif ex.outputs != _outputs(e):
            client.update_example(ex.id, outputs=_outputs(e))
            updated += 1
    print(f"Dataset '{DATASET_NAME}' đã có: cập nhật {updated}, thêm mới {created} example")
    return client


def run_langsmith() -> None:
    from langsmith import evaluate

    upload_dataset()
    bot = AutosarAssistant(Settings())

    def target(inputs: dict) -> dict:
        r = bot.chat(inputs["question"], inputs["user_id"])
        return {"answer": r.answer, "status": r.status, "tools_used": r.metrics.tools_used}

    def evaluator(outputs: dict, reference_outputs: dict) -> dict:
        g = grade(reference_outputs, outputs["answer"], outputs["status"], outputs["tools_used"])
        return {"key": "week1_pass", "score": int(g["pass"])}

    evaluate(target, data=DATASET_NAME, evaluators=[evaluator], experiment_prefix="week1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--langsmith", action="store_true", help="chạy experiment trên LangSmith")
    parser.add_argument(
        "--upload-only",
        action="store_true",
        help="chỉ tạo dataset trên LangSmith (không cần OpenAI key)",
    )
    args = parser.parse_args()
    if args.upload_only:
        upload_dataset()
    elif args.langsmith:
        run_langsmith()
    else:
        run_local()
