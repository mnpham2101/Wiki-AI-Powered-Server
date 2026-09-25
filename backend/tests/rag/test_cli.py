import subprocess
import sys
from pathlib import Path

from app.rag.__main__ import main

BACKEND = Path(__file__).resolve().parents[2]


def test_demo_query_prints_ranked_results(capsys):
    assert main(["SRS_BSW_00003", "--demo", "-k", "2"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("1. score=") and "sources=" in out and "demo-doc" in out
    assert "Watchdog > Supervision" in out


def test_explain_filter_and_modes(capsys):
    assert main(["EngineSpeed", "--demo", "--explain", "--filter", "chunk_type=table"]) == 0
    out = capsys.readouterr().out
    assert "vector#" in out and "bm25#1" in out and "EngineSpeed" in out
    assert main(["EngineSpeed", "--demo", "--mode", "bm25", "--no-rerank"]) == 0
    assert "sources=bm25" in capsys.readouterr().out
    assert main(["EngineSpeed", "--demo", "--mode", "vector"]) == 0
    assert "sources=vector" in capsys.readouterr().out


def test_no_results_and_errors(capsys):
    assert main(["EngineSpeed", "--demo", "--filter", "doc_id=nope"]) == 0
    assert "no results" in capsys.readouterr().out
    assert main(["x", "--demo", "--filter", "bad"]) == 2
    assert main(["x", "--demo", "--filter", "colour=red"]) == 2
    assert main(["x", "--demo", "-k", "0"]) == 2
    assert "error:" in capsys.readouterr().err


def test_runs_as_a_module():
    proc = subprocess.run([sys.executable, "-m", "app.rag", "watchdog", "--demo"], cwd=BACKEND,
                          capture_output=True, text=True)
    assert proc.returncode == 0 and "1. score=" in proc.stdout
