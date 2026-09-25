"""Shared fixtures: a temporary DATA_DIR and a TestClient over `create_app`."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.api.deps import Deps, Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data", max_upload_mb=1)


@pytest.fixture
def make_client(settings):
    """`make_client(**ports)` builds a client; unspecified ports are not wired."""

    def _make(**ports) -> TestClient:
        # raise_server_exceptions=False: the catch-all handler must answer, not re-raise
        return TestClient(create_app(Deps(settings=settings, **ports)), raise_server_exceptions=False)

    return _make
