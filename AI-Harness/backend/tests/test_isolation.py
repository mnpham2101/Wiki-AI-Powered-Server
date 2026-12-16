import pathlib, re

def test_backend_never_imports_ai_packages():
    banned = re.compile(r"^\s*(from|import)\s+(ai_service|openai|langchain\w*|chromadb)\b", re.M)
    for f in pathlib.Path("app").rglob("*.py"):
        assert not banned.search(f.read_text(encoding="utf-8")), f