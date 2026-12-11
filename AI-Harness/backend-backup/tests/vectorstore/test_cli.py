from app.vectorstore.__main__ import main
from tests.chunking.sample_markdown import SAMPLE


def run(*args):
    return main(["prog", *args])


def test_index_then_search_with_fake_embedder(tmp_path, capsys):
    md = tmp_path / "demo.md"
    md.write_text(SAMPLE, encoding="utf-8")
    db = str(tmp_path / "db")
    assert run("index", str(md), "--workspace", "demo", "--fake", "--db", db) == 0
    out = capsys.readouterr().out
    assert "failed batches 0" in out and "now holds" in out and "documents 1" in out
    assert run("search", "requirements", "--workspace", "demo", "-k", "2", "--fake", "--db", db) == 0
    out = capsys.readouterr().out
    assert out.startswith("1. ") and "1100:" in out


def test_search_empty_workspace(tmp_path, capsys):
    assert run("search", "x", "--workspace", "none", "--fake", "--db", str(tmp_path / "db")) == 0
    assert "no results" in capsys.readouterr().out


def test_missing_api_key_is_an_error(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert run("search", "x", "--workspace", "demo", "--db", str(tmp_path / "db")) == 1
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_bare_markdown_gets_file_stem_as_doc_id(tmp_path, capsys):
    md = tmp_path / "notes.md"
    md.write_text("# Notes\n\nBrake controller monitors wheel speed.\n", encoding="utf-8")
    db = str(tmp_path / "db")
    assert run("index", str(md), "--workspace", "demo", "--fake", "--db", db) == 0
    assert run("search", "brake", "--workspace", "demo", "--fake", "--db", db) == 0
    assert "notes:0000" in capsys.readouterr().out
