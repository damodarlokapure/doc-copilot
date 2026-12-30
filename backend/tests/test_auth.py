import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

from app.auth.dependencies import get_current_user
from app.main import app


def test_auth_me_rejects_missing_bearer_token() -> None:
    response = TestClient(app).get("/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_auth_dependency_rejects_supabase_auth_error(monkeypatch) -> None:
    auth = SimpleNamespace(
        get_user=AsyncMock(side_effect=AuthApiError("Invalid token", 401, None)),
        close=AsyncMock(),
    )
    postgrest = SimpleNamespace(aclose=AsyncMock())
    monkeypatch.setattr(
        "app.auth.dependencies.create_user_scoped_client",
        AsyncMock(return_value=SimpleNamespace(auth=auth, postgrest=postgrest)),
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="expired-token")

    async def verify() -> None:
        try:
            await get_current_user(credentials)
        except HTTPException as error:
            assert error.status_code == 401
        else:
            raise AssertionError("invalid Supabase token should return 401")

    asyncio.run(verify())
    auth.close.assert_awaited_once()
    postgrest.aclose.assert_awaited_once()
