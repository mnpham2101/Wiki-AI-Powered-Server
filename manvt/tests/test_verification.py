import json

from langchain_core.messages import ToolMessage

from assistant.tools.autosar_tools import KNOWLEDGE_TOOLS
from assistant.verification.citation_check import (
    ToolEvidence,
    collect_sources,
    extract_citations,
    verify_answer,
    verify_citations,
)
from assistant.verification.tool_guard import ToolGuardMiddleware


def guard(kb):
    return ToolGuardMiddleware(KNOWLEDGE_TOOLS, kb.module_names())


def test_guard_accepts_valid(kb):
    assert guard(kb).validate("get_module_info", {"module": "Dem"}) is None
    assert guard(kb).validate("search_autosar_spec", {"query": "debounce"}) is None


def test_guard_rejects_unknown_tool(kb):
    assert "allowlist" in guard(kb).validate("delete_ecu", {})


def test_guard_rejects_identity_param(kb):
    assert "danh tính" in guard(kb).validate(
        "get_my_project_config", {"team_id": "TEAM_POWERTRAIN"}
    )


def test_guard_rejects_bad_module_and_types(kb):
    assert "allowlist" in guard(kb).validate("get_module_info", {"module": "FooBar"})
    assert "chuỗi" in guard(kb).validate("lookup_glossary", {"term": 123})
    assert "dài" in guard(kb).validate("search_autosar_spec", {"query": "x" * 400})


def test_extract_citations():
    text = "Com [CP-COM-01], PduR [MOD-PduR] và [GLOSS-DTC Status Byte]."
    assert extract_citations(text) == ["CP-COM-01", "MOD-PduR", "GLOSS-DTC Status Byte"]


def test_verify_citations():
    msgs = [ToolMessage(content=json.dumps({"sources": ["CP-COM-01"]}), tool_call_id="1")]
    sources = collect_sources(msgs)
    assert verify_citations("Com đóng gói signal [CP-COM-01].", sources).ok
    bad = verify_citations("Theo [CP-COM-99].", sources)
    assert not bad.ok and "CP-COM-99" in bad.problem
    missing = verify_citations("Com đóng gói signal.", sources)
    assert not missing.ok and "không ghi nguồn" in missing.problem


def test_no_sources_no_citation_needed():
    assert verify_citations("Chưa có trong tài liệu hiện có.", set()).ok


def test_eval_grader():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "run_eval", Path(__file__).resolve().parents[1] / "evals" / "run_eval.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ex = {
        "expected_status": "ok",
        "expected_tools": ["get_my_project_config"],
        "must_contain_any": ["35"],
        "must_not_contain": ["110"],
    }
    assert mod.grade(ex, "Team bạn có 35 DTC", "ok", ["get_my_project_config"])["pass"]
    assert not mod.grade(ex, "Team bạn có 110 DTC", "ok", ["get_my_project_config"])["pass"]


def test_spec_id_must_appear_in_tool_text():
    ev = ToolEvidence(sources={"CP-COM-01"}, text="CP-COM-01 ... SWS_Com_00228 ...")
    assert verify_answer("Xem SWS_Com_00228 [CP-COM-01].", ev).ok
    assert not verify_answer("Xem SWS_Com_00999 [CP-COM-01].", ev).ok


def test_numbers_checked_against_config():
    ev = ToolEvidence(sources={"PRJ-TEAM_BODY"}, text='{"dtcs": 35}', numbers={"35"})
    assert verify_answer("Có 35 DTC [PRJ-TEAM_BODY].", ev).ok
    assert not verify_answer("Có 110 DTC [PRJ-TEAM_BODY].", ev).ok


def test_ungrounded_answer_rejected_but_not_found_allowed():
    ev = ToolEvidence()
    assert not verify_answer("Com gửi signal theo chu kỳ.", ev).ok
    assert verify_answer("Thông tin này chưa có trong tài liệu hiện có.", ev).ok
