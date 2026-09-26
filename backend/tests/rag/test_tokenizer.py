import subprocess
import sys
from pathlib import Path

import pytest

from app.rag.tokenizer import tokenize

BACKEND = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("text, whole", [
    ("[SRS_BSW_00003]", "srs_bsw_00003"),
    ("SWS_Os_00012", "sws_os_00012"),
    ("see 5.2.1.", "5.2.1"),
    ("version 4.4.0 released", "4.4.0"),
    ("the ECU, NvM and BswM", "bswm"),
])
def test_identifiers_survive_whole(text, whole):
    assert whole in tokenize(text)


def test_parts_are_emitted_only_for_underscore_identifiers():
    assert tokenize("SRS_BSW_00003") == ["srs_bsw_00003", "srs", "bsw", "00003"]
    assert tokenize("SRS_BSW_00003", parts=False) == ["srs_bsw_00003"]
    assert tokenize("5.2.1") == ["5.2.1"]  # no bare "1" that would match everything


def test_punctuation_splits_and_case_is_folded():
    assert tokenize("Shall: (monitor), watch-dog!") == ["shall", "monitor", "watch", "dog"]
    assert tokenize("") == [] and tokenize("  ...  ") == []


def test_rag_package_does_not_import_the_vectorstore():
    code = "import sys, app.rag, app.rag.__main__; sys.exit(any(m.startswith('app.vectorstore') for m in sys.modules))"
    assert subprocess.run([sys.executable, "-c", code], cwd=BACKEND).returncode == 0
