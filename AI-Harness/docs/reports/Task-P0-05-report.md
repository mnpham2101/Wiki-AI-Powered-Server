# Task P0-05: Logging Setup

## Overview

Both backend and AI service use identical logging format for consistency. Logs are printed to console in a standardized format.

## Key Points

- **Purpose:** Track system events and debug issues with consistent formatting across services
- **Format:** `2026-12-16 HH:MM:SS | INFO  | module.name | event=action key=value`
- **Implementation:** Duplicate the same `logging_setup.py` in both services (intentional isolation)

## Logging Setup Code

**What it does:**
```python
import logging
FORMAT = "%(asctime)s | %(levelname)-5s | %(name)s | %(message)s"

def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level.upper(), format=FORMAT)
    logging.getLogger().setLevel(level.upper())
```

- Called once at app startup by `main.py` or `run_ai.py`
- Sets Python's logging format globally
- Level defaults to `INFO`, controlled by `.env` `LOG_LEVEL=INFO`

## Usage in Code

**In `db.py` (after setup_logging called):**
```python
log = logging.getLogger("backend.db")
log.info("event=db.initialized path=%s seed_admin=%s", db_path, admin_id)
```

- Logger names follow pattern: `module.submodule` (e.g., `backend.db`, `ai.vectorstore`)
- Event logs use `event=action` prefix for filtering

## Example Log Output

```
2026-12-16 16:30:45,123 | INFO  | backend.db | event=db.initialized path=...backend/data/harness.db seed_admin=admin
2026-12-16 16:30:46,456 | INFO  | backend.users | event=user.created user_id=alice role=editor
```

## Tests

**Key test pattern:**
```python
def test_setup_keeps_caplog_working(caplog):
    caplog.set_level("INFO")
    setup_logging("INFO")
    logging.getLogger("backend.test").info("event=test.ping")
    assert "event=test.ping" in caplog.text
```

- `caplog` fixture captures logs even without `basicConfig()` being called
- Tests verify format matches and logging doesn't break pytest's log capture

## Files Created

| File | Purpose |
|------|---------|
| `backend/app/logging_setup.py` | Backend logger setup |
| `AI/ai_service/logging_setup.py` | AI service logger setup (identical copy) |
| `backend/tests/test_logging.py` | Backend logging tests |
| `AI/tests/test-scripts/test_logging.py` | AI logging tests |

## Why Duplicate?

Each package is intentionally isolated. Duplicating `logging_setup.py` keeps:
- Backend independent of AI service imports
- Each service deployable on its own
- Clear ownership of setup code per service

---

**Commit:** `feat(logging): add shared event log format [TASK-M1-P0-05]`
