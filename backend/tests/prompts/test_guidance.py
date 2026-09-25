import re

import pytest

from app.prompts import ContextItem, default_registry
from app.prompts.guidance import PROCESS_IDS, process_guidance

CTX = [ContextItem(1, "a.md", "A", "text", "REQ-1: x")]


def system(process_id, name="traceability"):
    return default_registry().render(name, question="q", contexts=CTX, process_id=process_id)[0].content


def test_listed_processes():
    assert PROCESS_IDS == ("MAN.3", "SYS.2", "SYS.3", "SWE.1", "SWE.2", "SWE.3", "SWE.4", "SWE.6")


@pytest.mark.parametrize("pid", PROCESS_IDS)
def test_guidance_present_for_each_process(pid):
    text = system(pid)
    assert f"Process focus: {pid} " in text
    for theme in ("Traceability:", "Consistency:", "Verifiability:"):
        assert theme in text.split("Process focus:")[1]
    # no base-practice numbers cited
    assert not re.search(r"\bBP\s*\d", text)
    # the guidance sits before the answer format
    assert text.index("Process focus:") < text.index("Answer format:")


@pytest.mark.parametrize("pid", [None, "", "  ", "SWE1", "SWE.9", "XYZ"])
def test_absent_for_none_or_unknown(pid):
    assert process_guidance(pid) == ""
    assert "Process focus" not in system(pid)
    assert system(pid) == system(None)


def test_case_insensitive_and_trimmed():
    assert system(" swe.1 ") == system("SWE.1")
