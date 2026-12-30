"""Factories for request-scoped and privileged Supabase clients."""

from supabase import AsyncClient, AsyncClientOptions, create_async_client

from app.config import settings


async def create_user_scoped_client(access_token: str) -> AsyncClient:
    """Create a client whose database requests run under the authenticated user."""
    return await create_async_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=AsyncClientOptions(
            headers={"Authorization": f"Bearer {access_token}"},
            auto_refresh_token=False,
            persist_session=False,
        ),
    )


async def create_service_role_client() -> AsyncClient:
    """Create a privileged client for trusted backend-only operations."""
    return await create_async_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=AsyncClientOptions(
            auto_refresh_token=False,
            persist_session=False,
        ),
    )
