"""Entry point: `uvicorn app.main:app` (see run.py)."""
from app.api.app import create_app

app = create_app()
