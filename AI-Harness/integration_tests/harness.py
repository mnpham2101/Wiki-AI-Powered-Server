import json
from dataclasses import dataclass
from pathlib import Path

from fastapi.testclient import TestClient

HARNESS_ROOT = Path(__file__).resolve().parents[1]          # AI-Harness/
REPO_ROOT = HARNESS_ROOT.parent
USECASE = json.loads((REPO_ROOT / "Knowledge/User-Workspace/test-docs/usecase/questions.json").read_text(encoding="utf-8"))
QUESTIONS = USECASE["questions"]
V1_PATH = REPO_ROOT / USECASE["v1_file"]          # Knowledge/User-Workspace/test-docs/usecase/falcon-maintenance-policy-v1.md
V2_PATH = REPO_ROOT / USECASE["v2_file"]          # …/falcon-maintenance-policy-v2.md
CORE_GLOSSARY_PATH = REPO_ROOT / USECASE["core_file"]   # Knowledge/Core-KB/tests-docs/brightwater-core-glossary.md
UPLOAD_NAME = USECASE["upload_name"]              # both versions are uploaded under this one filename
BACKEND_URL, AI_URL = "http://backend.test", "http://ai.test"


def step(name: str, **kv) -> None:
    print(f"[step] {name} " + " ".join(f"{k}={v}" for k, v in kv.items()))


def events(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("event=")]


def assert_in_order(messages: list[str], prefixes: list[str]) -> None:
    it = iter(messages)
    for p in prefixes:
        assert any(m.startswith(p) for m in it), f"missing or out of order: {p}"


@dataclass
class Harness:
    backend: TestClient
    ai: TestClient
    chroma: object                 # the one chromadb client shared by embed, retrieve and rag
    ef: object                     # FakeEmbeddingFunction offline, real factory live
    knowledge_root: Path

    @staticmethod
    def _h(user: str) -> dict:
        return {"X-User-Id": user}

    def create_user(self, user_id: str, role: str = "editor") -> dict:
        r = self.backend.post("/api/users", json={"user_id": user_id, "display_name": user_id.title(), "role": role}, headers=self._h("admin"))
        assert r.status_code == 201, r.text
        return r.json()

    def upload(self, user: str, src: Path, name: str = UPLOAD_NAME) -> dict:
        r = self.backend.post("/api/files", files={"file": (name, src.read_bytes(), "text/markdown")}, headers=self._h(user))
        assert r.status_code == 201, r.text
        step("upload", user=user, src=src.name, doc_id=r.json()["doc_id"], version=r.json()["version"])
        return r.json()

    def replace(self, user: str, doc_id: str, src: Path) -> dict:
        r = self.backend.put(f"/api/files/{doc_id}", files={"file": (UPLOAD_NAME, src.read_bytes(), "text/markdown")}, headers=self._h(user))
        assert r.status_code == 200, r.text
        step("replace", user=user, src=src.name, doc_id=doc_id, version=r.json()["version"])
        return r.json()

    def approve(self, user: str, doc_id: str) -> dict:
        r = self.backend.post(f"/api/files/{doc_id}/approve-embedding", headers=self._h(user))
        assert r.status_code == 200, r.text
        step("approve-embedding", **r.json())
        return r.json()

    def request_review(self, user: str, doc_id: str, core_version: str | None = "1.0") -> dict:
        r = self.backend.post(f"/api/files/{doc_id}/curation", json={"core_version": core_version}, headers=self._h(user))
        assert r.status_code == 201, r.text
        return r.json()

    def accept(self, curator: str, doc_id: str, reason: str = "core glossary") -> dict:
        r = self.backend.post(f"/api/curation/{doc_id}/accept", json={"reason": reason}, headers=self._h(curator))
        assert r.status_code == 200, r.text
        step("curation-accept", doc_id=doc_id, status=r.json()["status"], core_path=r.json()["core_path"])
        return r.json()

    def ask(self, user: str, question: str, strategy: str = "dense", k: int = 4) -> dict:
        r = self.backend.post("/api/ask", json={"question": question, "strategy": strategy, "k": k}, headers=self._h(user))
        assert r.status_code == 200, r.text
        step("ask", user=user, strategy=strategy, sources=[s["label"] + "=" + s["doc_id"] + ":v" + str(s["version"]) for s in r.json()["sources"]])
        return r.json()

    def items(self, collection: str, doc_id: str) -> dict:
        r = self.ai.get(f"/ai/collections/{collection}/items", params={"doc_id": doc_id})
        assert r.status_code == 200, r.text
        return r.json()


def build_harness(tmp_path: Path, monkeypatch, live: bool) -> Harness:
    knowledge = tmp_path / "Knowledge"
    env = {"KNOWLEDGE_ROOT": knowledge, "SQLITE_PATH": tmp_path / "harness.db", "CHROMA_PATH": tmp_path / "chroma",
           "SEED_ADMIN_ID": "admin", "BACKEND_URL": BACKEND_URL, "AI_SERVICE_URL": AI_URL, "LOG_LEVEL": "INFO"}
    for key, value in env.items():
        monkeypatch.setenv(key, str(value))

    # Import after env is set: both packages build an app at import time (P0-06).
    from app.ai_client import AIClient, get_ai_client
    from app.main import create_app as create_backend
    from ai_service.api import deps as ai_deps                                   # P4: get_chroma_client, get_backend_client, get_embedding_service
    from ai_service.api.app import create_app as create_ai
    from ai_service.api.routes_rag import chat_model_dep
    from ai_service.api.routes_retrieve import get_embedding_function   # P5
    from ai_service.backend_client import BackendClient
    from ai_service.llm.client import get_chat_model, get_chroma_embedding_function
    from ai_service.llm.fakes import FakeEmbeddingFunction, make_echo_chat_model
    from ai_service.vectorstore.client import connect
    from ai_service.vectorstore.service import EmbeddingService

    backend_app, ai_app = create_backend(), create_ai()
    backend_tc, ai_tc = TestClient(backend_app), TestClient(ai_app)

    chroma = connect(tmp_path / "chroma")
    ef = get_chroma_embedding_function() if live else FakeEmbeddingFunction()
    llm = get_chat_model() if live else make_echo_chat_model()
    backend_client = BackendClient(BACKEND_URL, http=backend_tc)
    svc = EmbeddingService(chroma, ef, backend_client)

    # P4-19 pattern: each client gets the other service's TestClient as http=.
    backend_app.dependency_overrides[get_ai_client] = lambda: AIClient(AI_URL, http=ai_tc)
    ai_app.dependency_overrides[ai_deps.get_chroma_client] = lambda: chroma     # one function for the P4, P5 and P6 routes
    ai_app.dependency_overrides[ai_deps.get_backend_client] = lambda: backend_client
    ai_app.dependency_overrides[ai_deps.get_embedding_service] = lambda: svc
    # P5 retrieve route and the P6 rag route read the same Chroma client (overridden above) and embedding function.
    ai_app.dependency_overrides[get_embedding_function] = lambda: ef
    ai_app.dependency_overrides[chat_model_dep] = lambda: llm

    h = Harness(backend_tc, ai_tc, chroma, ef, knowledge)
    h.create_user("alice")
    h.create_user("bob")
    h.create_user("carol", role="knowledge_curator")
    return h
