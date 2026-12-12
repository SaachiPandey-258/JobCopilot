"""Google OIDC client abstraction using Authlib."""

from dataclasses import dataclass
from typing import Protocol

from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastapi import HTTPException, status

from app.core.config import settings

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


@dataclass(frozen=True)
class GoogleUserInfo:
    """Normalized identity claims returned by Google OIDC."""

    sub: str
    email: str
    email_verified: bool
    name: str


class OIDCClient(Protocol):
    """Interface for Google OIDC authorization and token exchange."""

    def is_configured(self) -> bool:
        """Return True if OAuth client credentials are configured."""
        ...

    def get_authorization_url(self, state: str, nonce: str) -> str:
        """Build the Google authorization URL."""
        ...

    async def exchange_code(self, code: str) -> GoogleUserInfo:
        """Exchange an authorization code for user identity claims."""
        ...


class GoogleOIDCClient:
    """Production Google OIDC client backed by Authlib."""

    def is_configured(self) -> bool:
        return bool(settings.google_client_id and settings.google_client_secret)

    def get_authorization_url(self, state: str, nonce: str) -> str:
        if not self.is_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google sign-in is not configured",
            )
        client = AsyncOAuth2Client(
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.google_redirect_uri,
            scope="openid email profile",
        )
        uri, _ = client.create_authorization_url(
            GOOGLE_AUTH_URL,
            state=state,
            nonce=nonce,
            access_type="online",
            prompt="select_account",
        )
        return str(uri)

    async def exchange_code(self, code: str) -> GoogleUserInfo:
        if not self.is_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google sign-in is not configured",
            )
        async with AsyncOAuth2Client(
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.google_redirect_uri,
        ) as client:
            await client.fetch_token(GOOGLE_TOKEN_URL, code=code)
            resp = await client.get(GOOGLE_USERINFO_URL)
            resp.raise_for_status()
            data = resp.json()

        sub = str(data.get("sub", ""))
        email = str(data.get("email", "")).strip().lower()
        email_verified = bool(data.get("email_verified", False))
        name = str(data.get("name") or email.split("@")[0] or "User")
        if not sub or not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google account did not return required claims",
            )
        return GoogleUserInfo(
            sub=sub,
            email=email,
            email_verified=email_verified,
            name=name,
        )


def get_oidc_client() -> OIDCClient:
    """FastAPI dependency returning the configured OIDC client."""
    return GoogleOIDCClient()
