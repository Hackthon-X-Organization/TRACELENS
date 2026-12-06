"""Pytest fixtures: fully offline, isolated temp SQLite per session."""
from __future__ import annotations

import os
import tempfile

# Configure environment BEFORE any app import (config.settings is cached).
_TMPDIR = tempfile.mkdtemp(prefix="tracelens-tests-")
os.environ["TRACLENS_DATABASE_URL"] = f"sqlite:///{_TMPDIR}/test.db"
os.environ["TRACLENS_SECRET_KEY"] = "test-secret-key-for-pytest-only-1234567890abcdef"
os.environ["TRACLENS_DEMO_MODE"] = "false"
os.environ["TRACLENS_ENVIRONMENT"] = "development"
os.environ["TRACLENS_REPORTS_DIR"] = f"{_TMPDIR}/reports"
os.environ["TRACLENS_DATA_DIR"] = _TMPDIR

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def user(client):
    """A freshly registered tenant with admin role in its own org/workspace."""
    import uuid

    email = f"u{uuid.uuid4().hex[:10]}@test.local"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Test User",
              "org_name": f"Org {uuid.uuid4().hex[:8]}"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return {"token": data["access_token"], "user": data["user"], "email": email}


@pytest.fixture()
def auth_headers(user):
    return {"Authorization": f"Bearer {user['token']}"}
