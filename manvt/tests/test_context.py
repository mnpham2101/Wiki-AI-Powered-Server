import pytest

from assistant.context.pii import redact
from assistant.context.scope import build_vocabulary, is_in_scope
from assistant.context.session import UnknownUserError, load_session


def test_session_from_sso_mock(settings):
    ctx = load_session("U01", settings.data_dir)
    assert ctx.team_id == "TEAM_BODY"


def test_unknown_user_rejected(settings):
    with pytest.raises(UnknownUserError):
        load_session("HACKER", settings.data_dir)


@pytest.mark.parametrize(
    "text,label",
    [
        ("email tôi là nguyen.a@company.com", "EMAIL"),
        ("gọi 0901234567 nhé", "PHONE"),
        ("số +84 901 234 567", "PHONE"),
        ("key sk-proj-abcdefgh12345678", "API_KEY"),
        ("api_key=XYZ123secret", "API_KEY"),
        ("mật khẩu là Abc@123", "PASSWORD"),
    ],
)
def test_pii_redacted(text, label):
    result = redact(text)
    assert f"[{label}]" in result.text
    assert label in result.found


def test_no_false_positive_on_autosar_text():
    text = "Dem debounce counter-based với ngưỡng 127 và CAN ID 0x18FF"
    assert redact(text).text == text


def test_scope(kb):
    vocab = build_vocabulary(kb.module_names(), list(kb.glossary))
    assert is_in_scope("PduR khác gì Com?", vocab)
    assert is_in_scope("I-PDU là gì", vocab)
    assert not is_in_scope("Thời tiết hôm nay thế nào?", vocab)
    assert not is_in_scope("Viết cho tôi bài thơ tình", vocab)


def test_scope_api_names_regression_ex09(kb):
    # Lỗi thật (eval week1-4eb52673): "NvM_ReadAll được gọi khi nào?" bị chặn out_of_scope.
    vocab = build_vocabulary(kb.module_names(), list(kb.glossary))
    for q in [
        "NvM_ReadAll được gọi khi nào?",
        "Dem_SetEventStatus dùng để làm gì?",
        "Com_SendSignal trả về gì?",
        "Requirement SWS_Dem_00123 nói gì?",
    ]:
        assert is_in_scope(q, vocab), q
    assert not is_in_scope("Biến my_var trong Python là gì?", vocab)
