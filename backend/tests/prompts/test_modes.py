import pytest

from app.prompts import ContextItem, default_registry
from app.prompts.rules import NOT_FOUND

MODES = ["traceability", "consistency", "verifiability"]
CTX = [ContextItem(1, "a.md", "A", "text", "REQ-1: The system shall respond fast.")]


def system_of(name):
    return default_registry().render(name, question="q", contexts=CTX)[0].content


def test_all_modes_registered():
    assert {"general_qa", *MODES} <= set(default_registry().names())


@pytest.mark.parametrize("mode", MODES)
def test_mode_reuses_shared_rules_and_reports_not_found(mode):
    text = system_of(mode)
    general = system_of("general_qa")
    assert general.split("\n\nAnswer format:")[0].split("Rules:")[1] in text  # same shared rules block
    assert f'"{NOT_FOUND}"' in text.split("Focus:")[1]  # missing link/criterion/conflict never assumed
    assert "Answer format:" in text and "$" not in text


def test_mode_specific_wording_and_distinct_formats():
    assert "Links:" in system_of("traceability") and "direction" in system_of("traceability")
    assert "Conflicts:" in system_of("consistency") and "both" in system_of("consistency")
    assert "Not verifiable:" in system_of("verifiability") and "vague wording" in system_of("verifiability")
    assert len({system_of(m) for m in MODES}) == 3
