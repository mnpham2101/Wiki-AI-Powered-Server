"""Chat CLI. Chạy: uv run python -m assistant.app --user U01"""

from __future__ import annotations

import argparse

from assistant.config import Settings
from assistant.context.session import list_users
from assistant.orchestration.harness import AutosarAssistant


def main() -> None:
    settings = Settings()
    users = list_users(settings.data_dir)
    parser = argparse.ArgumentParser(description="AUTOSAR Assistant CLI")
    parser.add_argument(
        "--user", default="U01", choices=sorted(users), help="Mô phỏng người đăng nhập SSO"
    )
    parser.add_argument("-q", "--question", help="Hỏi một câu rồi thoát")
    args = parser.parse_args()

    bot = AutosarAssistant(settings)
    print(
        f"AUTOSAR Assistant | đăng nhập: {args.user} ({users[args.user]['team_id']}) | "
        f"model: {settings.model_name} | LangSmith: {'bật' if settings.langsmith_enabled else 'tắt'}"
    )

    def ask(q: str) -> None:
        r = bot.chat(q, args.user)
        print(f"\n{r.answer}\n")
        if r.sources:
            print("Nguồn:", ", ".join(r.sources))
        print(f"[ops] {r.metrics.summary()}\n")

    if args.question:
        ask(args.question)
        return
    print("Gõ câu hỏi (exit để thoát).")
    while True:
        try:
            q = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if q:
            ask(q)


if __name__ == "__main__":
    main()
