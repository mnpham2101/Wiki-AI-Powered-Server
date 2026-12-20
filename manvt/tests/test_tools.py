import json
from types import SimpleNamespace

from assistant.context.session import Ctx
from assistant.tools.autosar_tools import build_tools


def _tools(kb):
    return {t.name: t for t in build_tools(kb)}


def test_search_finds_relevant_chunk(kb):
    hits = kb.search("Dem lưu DTC vào NvM event memory")
    assert hits and hits[0]["module"] == "Dem"


def test_search_filter_by_module(kb):
    hits = kb.search("api", module="CanIf")
    assert hits and all(h["module"] == "CanIf" for h in hits)


def test_module_info_case_insensitive(kb):
    out = _tools(kb)["get_module_info"].invoke({"module": "pdur"})
    assert out["module"] == "PduR" and out["sources"] == ["MOD-PduR"]


def test_glossary(kb):
    out = _tools(kb)["lookup_glossary"].invoke({"term": "i-pdu"})
    assert out["sources"] == ["GLOSS-I-PDU"]


def test_project_config_schema_hides_identity(kb):
    tool = _tools(kb)["get_my_project_config"]
    schema = tool.tool_call_schema.model_json_schema()
    assert schema.get("properties", {}) == {}, "model không được thấy tham số danh tính"


def test_project_config_uses_session_team(kb):
    tool = _tools(kb)["get_my_project_config"]
    runtime = SimpleNamespace(context=Ctx(user_id="U02", team_id="TEAM_POWERTRAIN"))
    out = tool.func(runtime=runtime)
    assert out["config"]["team_id"] == "TEAM_POWERTRAIN"
    assert json.dumps(out).find("TEAM_BODY") == -1


def test_glossary_no_loose_substring_match(kb):
    assert kb.find_term("a") is None
    assert kb.find_term("e") is None
    assert kb.find_term("dtc") == "DTC"


def test_tool_wraps_infrastructure_errors(kb, monkeypatch):
    import pytest

    from assistant.tools.autosar_tools import ToolUnavailableError

    monkeypatch.setattr(kb, "find_module", lambda name: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(ToolUnavailableError):
        _tools(kb)["get_module_info"].invoke({"module": "Com"})
