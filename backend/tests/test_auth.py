"""Authentication, registration and RBAC tests."""
from __future__ import annotations


def test_register_login_me(client, user):
    r = client.post("/api/v1/auth/login", json={"email": user["email"], "password": "Password123!"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == user["email"]
    assert r.json()["role"] in ("administrator", "security_analyst", "auditor", "viewer")


def test_wrong_password_rejected(client, user):
    r = client.post("/api/v1/auth/login", json={"email": user["email"], "password": "WrongPass123!"})
    assert r.status_code == 401


def test_duplicate_email_rejected(client, user):
    r = client.post("/api/v1/auth/register", json={
        "email": user["email"], "password": "Password123!", "full_name": "Dup"})
    assert r.status_code == 409


def test_weak_password_rejected(client, user):
    r = client.post("/api/v1/auth/register", json={"email": "weak@test.local", "password": "short", "full_name": ""})
    assert r.status_code == 422


def test_protected_route_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_users_endpoint_admin_only(client, user):
    headers = {"Authorization": f"Bearer {user['token']}"}
    assert client.get("/api/v1/users", headers=headers).status_code == 200
    # viewer cannot list users
    email = "viewer-rbac@test.local"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Password123!", "full_name": "V"})
    token = r.json()["access_token"]
    import sqlite3
    from app.database.session import engine
    with sqlite3.connect(engine.url.database) as conn:
        conn.execute("UPDATE users SET role='viewer' WHERE email=?", (email,))
        conn.commit()
    r = client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
