import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-anon-key")
os.environ.setdefault("DATABASE_URL", "")

from fastapi.testclient import TestClient
import main

client = TestClient(main.app)


def test_home_and_health():
    home = client.get("/")
    assert home.status_code == 200
    assert home.json()["status"] if "status" in home.json() else home.json()["name"] == "Task API"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_public_info_no_auth():
    response = client.get("/public/info")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome stranger! This info is public."}


def test_signup_validation_errors():
    for payload in [
        {},
        {"email": "test@example.com"},
        {"password": "password123"},
        {"email": "   ", "password": "password123"},
        {"email": "test@example.com", "password": ""},
    ]:
        response = client.post("/auth/signup", json=payload)
        assert response.status_code == 400
        assert "error" in response.json()


def test_signup_success(monkeypatch):
    mock_sign_up = MagicMock(
        return_value=SimpleNamespace(
            user={"id": "user-1", "email": "test@example.com"}
        )
    )
    monkeypatch.setattr(main.supabase.auth, "sign_up", mock_sign_up)

    response = client.post(
        "/auth/signup",
        json={"email": "test@example.com", "password": "password123"},
    )
    assert response.status_code == 201
    assert response.json()["user"]["email"] == "test@example.com"
    mock_sign_up.assert_called_once_with(
        {"email": "test@example.com", "password": "password123"}
    )


def test_login_validation_and_invalid_credentials(monkeypatch):
    bad = client.post("/auth/login", json={"email": "test@example.com"})
    assert bad.status_code == 400
    assert "error" in bad.json()

    monkeypatch.setattr(
        main.supabase.auth,
        "sign_in_with_password",
        MagicMock(side_effect=Exception("Invalid credentials")),
    )
    unauth = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "wrong-password"},
    )
    assert unauth.status_code == 401
    assert unauth.json() == {"error": "Invalid login credentials"}


def test_login_success(monkeypatch):
    monkeypatch.setattr(
        main.supabase.auth,
        "sign_in_with_password",
        MagicMock(
            return_value=SimpleNamespace(
                session=SimpleNamespace(
                    access_token="jwt-access-token",
                    refresh_token="refresh-token-123",
                )
            )
        ),
    )
    response = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "access_token": "jwt-access-token",
        "refresh_token": "refresh-token-123",
        "token_type": "bearer",
    }


def test_protected_routes_require_bearer_token():
    for path in ["/protected/profile", "/protected/dashboard"]:
        for headers in [
            {},
            {"Authorization": "Basic abc123"},
            {"Authorization": "Bearer"},
            {"Authorization": "Bearer   "},
        ]:
            response = client.get(path, headers=headers)
            assert response.status_code == 401
            assert response.json() == {"error": "Access token required"}

    logout_resp = client.post("/auth/logout")
    assert logout_resp.status_code == 401
    assert logout_resp.json() == {"error": "Access token required"}


def test_protected_routes_reject_invalid_token(monkeypatch):
    monkeypatch.setattr(
        main.supabase.auth,
        "get_user",
        MagicMock(side_effect=Exception("Invalid or expired JWT")),
    )
    for method, path in [
        ("GET", "/protected/profile"),
        ("GET", "/protected/dashboard"),
        ("POST", "/auth/logout"),
    ]:
        response = client.request(
            method, path, headers={"Authorization": "Bearer tampered.jwt.token"}
        )
        assert response.status_code == 401
        assert response.json() == {"error": "Invalid or expired token"}


def test_protected_routes_and_logout_with_valid_token(monkeypatch):
    created_at = datetime(2026, 9, 19, 12, 0, 0, tzinfo=timezone.utc)
    fake_user = SimpleNamespace(
        id="user-123", email="test@example.com", created_at=created_at
    )
    monkeypatch.setattr(
        main.supabase.auth,
        "get_user",
        MagicMock(return_value=SimpleNamespace(user=fake_user)),
    )
    mock_admin_sign_out = MagicMock(return_value=None)
    monkeypatch.setattr(main.supabase.auth.admin, "sign_out", mock_admin_sign_out)

    headers = {"Authorization": "Bearer valid.jwt.token"}

    profile = client.get("/protected/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json() == {
        "id": "user-123",
        "email": "test@example.com",
        "created_at": "2026-09-19T12:00:00+00:00",
    }

    dashboard = client.get("/protected/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json() == {
        "message": "Welcome to your dashboard, test@example.com!",
        "user_id": "user-123",
    }

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 204
    mock_admin_sign_out.assert_called_once_with("valid.jwt.token")


def test_openapi_swagger_bearer_security_scheme():
    schema = client.get("/openapi.json").json()
    schemes = schema["components"]["securitySchemes"]
    assert "HTTPBearer" in schemes
    assert schemes["HTTPBearer"]["type"] == "http"
    assert schemes["HTTPBearer"]["scheme"] == "bearer"
    assert schemes["HTTPBearer"]["bearerFormat"] == "JWT"

    assert "security" in schema["paths"]["/protected/profile"]["get"]
    assert "security" in schema["paths"]["/protected/dashboard"]["get"]
    assert "security" in schema["paths"]["/auth/logout"]["post"]

    assert "security" not in schema["paths"]["/public/info"]["get"]
    assert "security" not in schema["paths"]["/auth/signup"]["post"]
    assert "security" not in schema["paths"]["/auth/login"]["post"]

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "SwaggerUIBundle" in docs.text
