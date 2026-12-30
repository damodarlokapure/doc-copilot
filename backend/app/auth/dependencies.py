"""FastAPI dependencies for authenticating Supabase access tokens."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import AuthApiError
from supabase_auth.types import User

from app.database.supabase import create_user_scoped_client

_bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_bearer_scheme),
    ],
) -> User:
    """Validate the request's bearer token with Supabase Auth and return its user."""
    if credentials is None:
        raise _unauthorized()

    client = await create_user_scoped_client(credentials.credentials)
    try:
        response = await client.auth.get_user(credentials.credentials)
    except AuthApiError as error:
        if error.status in {400, 401, 403}:
            raise _unauthorized() from error
        raise
    finally:
        await client.auth.close()
        await client.postgrest.aclose()

    if response is None:
        raise _unauthorized()

    return response.user
