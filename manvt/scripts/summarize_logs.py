"""Tổng hợp số đo thật từ logs/turns.jsonl thành bảng markdown cho docs/COST_TABLE.md.

Chạy: uv run python scripts/summarize_logs.py
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "logs" / "turns.jsonl"


def main() -> None:
    if not LOG.exists():
        print("Chưa có logs/turns.jsonl. Chạy app hoặc evals/run_eval.py với OPENAI_API_KEY trước.")
        return
    rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line]
    rows = [r for r in rows if r["model_calls"] > 0]
    print(
        "| Câu hỏi | Status | Model calls | Tool calls | Input | Output | Latency (s) | Cost (USD) | trace_id |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(
            f"| {r['question'][:50]} | {r['status']} | {r['model_calls']} | {r['tool_calls']} | "
            f"{r['input_tokens']} | {r['output_tokens']} | {r['latency_s']:.2f} | "
            f"{r['cost_usd']:.6f} | {r['trace_id'][:8]} |"
        )
    if rows:
        lat = sorted(r["latency_s"] for r in rows)
        p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))]
        print(
            f"\nSố lượt: {len(rows)} · cost TB: ${statistics.mean(r['cost_usd'] for r in rows):.6f} · "
            f"model calls TB: {statistics.mean(r['model_calls'] for r in rows):.2f} · "
            f"latency p50: {statistics.median(lat):.2f}s · p95: {p95:.2f}s"
        )


if __name__ == "__main__":
    main()
