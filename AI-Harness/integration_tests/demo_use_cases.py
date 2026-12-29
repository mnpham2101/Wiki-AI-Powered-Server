"""UC-1 then UC-2 against running services (backend :8001, AI :8002).

Run from AI-Harness/ with the virtual environment active and both services started:
    python integration_tests/demo_use_cases.py --user uc_demo --strategy dense
"""
import argparse
import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

HARNESS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = HARNESS_ROOT.parent
load_dotenv(HARNESS_ROOT / ".env")
USECASE = json.loads((REPO_ROOT / "Knowledge/User-Workspace/test-docs/usecase/questions.json").read_text(encoding="utf-8"))


def show(title: str, r: requests.Response) -> dict:
    print(f"\n== {title}: HTTP {r.status_code}")
    body = r.json() if r.content else {}
    print(json.dumps(body, indent=2)[:1500])
    if r.status_code >= 400:
        sys.exit(f"step failed: {title}")
    return body


def ask_all(s, backend, headers, strategy, version) -> bool:
    ok = True
    for q in USECASE["questions"]:
        body = show(f"ask {q['id']} ({version})", s.post(f"{backend}/api/ask", json={"question": q["question"], "strategy": strategy}, headers=headers))
        answer = body["answer"].lower()
        hit = any(w.lower() in answer for w in q[f"live_{version}_include"])
        miss = version == "v2" and any(w.lower() in answer for w in q["live_v2_exclude"])
        verdict = "PASS" if hit and not miss else "FAIL"
        ok &= verdict == "PASS"
        print(f"   {verdict}  question: {q['question']}")
    return ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--user", default="uc_demo")
    p.add_argument("--strategy", choices=["dense", "sparse"], default="dense")
    p.add_argument("--cleanup", action="store_true", help="delete the demo document and user at the end")
    args = p.parse_args()
    backend = os.getenv("BACKEND_URL", "http://127.0.0.1:8001")
    ai = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8002")
    admin = {"X-User-Id": os.getenv("SEED_ADMIN_ID", "admin")}
    user = {"X-User-Id": args.user}
    s = requests.Session()

    r = s.post(f"{backend}/api/users", json={"user_id": args.user, "display_name": "UC demo", "role": "editor"}, headers=admin)
    if r.status_code not in (201, 409):
        show("create user", r)
    print(f"== user {args.user} ready")

    v1, v2 = REPO_ROOT / USECASE["v1_file"], REPO_ROOT / USECASE["v2_file"]
    name = USECASE["upload_name"]
    doc = show("UC-1 upload v1", s.post(f"{backend}/api/files", files={"file": (name, v1.read_bytes(), "text/markdown")}, headers=user))
    doc_id = doc["doc_id"]
    show("UC-1 approve for embedding", s.post(f"{backend}/api/files/{doc_id}/approve-embedding", headers=user))
    ok = ask_all(s, backend, user, args.strategy, "v1")

    show("UC-2 replace with v2", s.put(f"{backend}/api/files/{doc_id}", files={"file": (name, v2.read_bytes(), "text/markdown")}, headers=user))
    show("UC-2 approve for embedding", s.post(f"{backend}/api/files/{doc_id}/approve-embedding", headers=user))
    items = s.get(f"{ai}/ai/collections/user_{args.user}/items", params={"doc_id": doc_id}).json()
    print(f"\n== vector store ids for {doc_id}: {items['ids']}")
    ok &= all(i.startswith(f"{doc_id}:v2:") for i in items["ids"])
    ok &= ask_all(s, backend, user, args.strategy, "v2")

    if args.cleanup:
        s.delete(f"{backend}/api/files/{doc_id}", headers=user)
        s.delete(f"{backend}/api/users/{args.user}", headers=admin)
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
