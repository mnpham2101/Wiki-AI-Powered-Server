import json
import logging

import pytest
from langchain_core.documents import Document

from ai_service.parsers.base import (
    FetchError,
    ParseError,
    UnsupportedFormatError,
    base_metadata,
    log_parse_done,
    require_file,
    to_json,
)


def test_base_metadata_has_contract_keys():
    assert base_metadata("a.md", "md") == {"source": "a.md", "file_type": "md", "page": 0}
    assert base_metadata("a.pdf", "pdf", page=2)["page"] == 2


def test_to_json_round_trips_a_list():
    values = [{"alt": "Sơ đồ", "path": "diagram.png"}]
    encoded = to_json(values)

    assert "Sơ đồ" in encoded
    assert json.loads(encoded) == values


def test_require_file_raises_for_missing(tmp_path):
    with pytest.raises(ParseError, match="file not found"):
        require_file(tmp_path / "missing.md")


def test_error_hierarchy():
    assert issubclass(UnsupportedFormatError, ParseError)
    assert issubclass(FetchError, ParseError)


def test_log_parse_done_line(caplog):
    caplog.set_level(logging.INFO, logger="ai.parsers")
    docs = [Document(page_content="abc"), Document(page_content="de")]

    assert log_parse_done(docs, "x.md", "md") is docs
    assert caplog.messages == ["event=parse.done source=x.md file_type=md documents=2 chars=5"]


def test_empty_text_logs_warning(caplog):
    caplog.set_level(logging.INFO, logger="ai.parsers")
    log_parse_done([Document(page_content="")], "scan.pdf", "pdf")

    assert caplog.record_tuples[-1] == (
        "ai.parsers",
        logging.WARNING,
        "event=parse.empty source=scan.pdf file_type=pdf",
    )
