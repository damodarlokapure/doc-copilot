"""Authentication-related API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends
from supabase_auth.types import User

from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
async def get_authenticated_user(
    user: Annotated[User, Depends(get_current_user)],
) -> dict[str, str | None]:
    """Return the identity validated from the request's Supabase access token."""
    return {"id": user.id, "email": user.email}
