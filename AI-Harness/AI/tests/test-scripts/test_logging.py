import logging, re
from ai_service.logging_setup import FORMAT, setup_logging

def test_format_line():
    rec = logging.LogRecord("ai_service.test", logging.INFO, __file__, 1, "event=test.ping", None, None)
    assert re.search(r"\| INFO  \| ai_service.test \| event=test.ping$", logging.Formatter(FORMAT).format(rec))

def test_setup_keeps_caplog_working(caplog):
    caplog.set_level("INFO")
    setup_logging("INFO")
    logging.getLogger("ai_service.test").info("event=test.ping")
    assert "event=test.ping" in caplog.text