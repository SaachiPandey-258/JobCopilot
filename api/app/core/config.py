"""Application configuration loaded from environment variables."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_env: str = Field(default="development")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    secret_key: str = Field(default="dev-secret-change-in-production")
    cors_origins: str = Field(default="http://localhost:3000")
    frontend_url: str = Field(default="http://localhost:3000")

    cookie_secure: bool = Field(default=False)
    cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax")
    session_ttl_hours: int = Field(default=168)
    trusted_proxy_hops: int = Field(default=0)

    google_client_id: str = Field(default="")
    google_client_secret: str = Field(default="")
    google_redirect_uri: str = Field(default="http://localhost:3000/api/auth/google/callback")

    llm_provider: Literal["rules_only", "ollama", "gemini", "groq"] = Field(default="rules_only")
    ollama_base_url: str = Field(default="http://host.docker.internal:11434")
    ollama_model: str = Field(default="llama3.2")
    gemini_api_key: str = Field(default="")
    groq_api_key: str = Field(default="")
    llm_daily_user_cap: int = Field(default=30)
    llm_daily_global_cap: int = Field(default=300)

    resume_max_bytes: int = Field(default=5 * 1024 * 1024)
    resume_max_pages: int = Field(default=10)
    resume_max_decompressed_bytes: int = Field(default=20 * 1024 * 1024)
    resume_parse_timeout_seconds: float = Field(default=10.0)

    database_url: str = Field(
        default="postgresql+asyncpg://jobcopilot:jobcopilot_dev_password@postgres:5432/jobcopilot"
    )
    database_url_sync: str = Field(
        default="postgresql+psycopg://jobcopilot:jobcopilot_dev_password@postgres:5432/jobcopilot"
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
