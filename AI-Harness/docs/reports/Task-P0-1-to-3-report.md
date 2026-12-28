# Phase 0 (Tasks 1–3) Implementation Report

## Commit List

| Commit | Task | What was done |
|--------|------|---------------|
| `72d69e9` | P0-02 | Created `.env.example` with all required environment variables grouped by function (ports, paths, LLM settings, backend config, logging, frontend). Placeholders only, no real keys. |
| `2ae9dcd` | P0-01 | Scaffolded folder structure: `backend/app`, `backend/tests`, `AI/ai_service`, `AI/tests/test-scripts`, `AI/scripts`, `integration_tests`. Added `.gitignore` rules to exclude runtime data (`backend/data/`, `AI/data/`, `.venv/`) and user workspaces. |
| `bdc66c0` | P0-02 | Created config loaders: `backend/app/config.py` and `AI/ai_service/config.py`. Both read `.env` and return frozen dataclass with settings. Includes path resolution (relative → absolute against `AI-Harness/`). Added backend test `test_config.py`. |
| `f03119d` | P0-03 | Added dependency files: `backend/requirements.txt` (FastAPI, pytest, etc.) and `AI/requirements.txt` (LangChain, Chroma, tiktoken, etc.). Created `pytest.ini` for each service with correct `pythonpath` and test discovery. Added `test_isolation.py` to block backend from importing AI packages. |
| `a3a3d9e` | P0-02 | Added missing AI config test `AI/tests/test-scripts/test_config.py` to verify path resolution works. |

## `__init__.py` Files

Empty files that mark a folder as a Python package. Without them, Python can't import modules from that folder.

- **`backend/app/__init__.py`** — makes `app` importable, so `from app.config import ...` works.
- **`backend/tests/__init__.py`** — makes test modules have unique names (e.g., `tests.test_db`), avoiding name clashes.
- **`AI/ai_service/__init__.py`** — makes `ai_service` importable as the main package.
- **`AI/tests/test-scripts/conftest.py`** — pytest config file for shared test fixtures (empty for now).

## Reading and Configuring Python Environment

### Environment File (`.env`)

A text file with key-value pairs that the app reads at startup. Example:
```dotenv
BACKEND_PORT=8001
LLM_API_KEY=sk-your-key
LOG_LEVEL=INFO
```

**How config reads it:**

```python
from dotenv import load_dotenv
import os
load_dotenv("path/to/.env")
value = os.getenv("BACKEND_PORT", "8001")  # "8001" is the default
```

The `get_settings()` function in `config.py` does this once per request and returns a frozen dataclass. It never caches, so tests can change env vars with `monkeypatch.setenv()`.

### Python Virtual Environment (venv)

An isolated Python installation per project. Isolates packages so different projects don't conflict.

**Create:**
```powershell
py -3.12 -m venv .venv
```
Creates `.venv/` folder with its own Python and site-packages.

**Activate (optional on Windows):**
```powershell
.\.venv\Scripts\Activate
```
Afterward, `python` and `pip` point to the venv.

**Install packages:**
```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```
Installs to the venv's site-packages, not system Python.

**Run with venv:**
```powershell
.\.venv\Scripts\python -m pytest tests/
```

- Add `--log-cli-level=INFO` to a command to see the log lines while the test runs
Uses venv's Python and installed packages.

## Python Tests

### Pytest

Test runner that finds test files (`test_*.py` or `*_test.py`) and runs functions starting with `test_`.

**Run all tests in a folder:**
```powershell
..\.venv\Scripts\python -m pytest -v
```

**Run one test file:**
```powershell
..\.venv\Scripts\python -m pytest tests/test_config.py -v
```

**Run one test:**
```powershell
..\.venv\Scripts\python -m pytest tests/test_config.py::test_relative_paths_resolve_against_harness_root -v
```

**Key flags:**
- `-v` — verbose (print each test name and result).
- `-m live` — run only tests marked `@pytest.mark.live`.
- `-m "not live"` — skip those tests (default via `pytest.ini`).

### Test Example

```python
def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", "AI/data/chroma")  # override env var
    s = get_settings()  # read config with new env var
    assert s.chroma_path.parts[-3:] == ("AI", "data", "chroma")  # verify it worked
```

**Key tools:**
- **`monkeypatch.setenv()`** — temporarily change environment variable for the test.
- **`tmp_path`** — pytest fixture that creates a temp folder (auto-cleaned).
- **`caplog`** — pytest fixture that captures log output for assertions.
- **`assert`** — fail the test if condition is false.

### Test Configuration (`pytest.ini`)

Tells pytest where to look and how to run:

```ini
[pytest]
pythonpath = .              # add current folder to imports
testpaths = tests           # only look in tests/ folder
addopts = -m "not live"    # skip live tests by default
```

No need to edit per test — pytest reads this once at startup.
