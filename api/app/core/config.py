"""Application configuration loaded from environment variables."""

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
