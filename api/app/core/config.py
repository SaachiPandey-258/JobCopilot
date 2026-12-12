"""Application configuration loaded from environment variables."""

from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.tracker.statuses import DEFAULT_TRACKER_STATUSES, TrackerStatus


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
    llm_model: str = Field(default="")
    gemini_model: str = Field(default="gemini-flash-lite-latest")
    gemini_fallback_model: str = Field(default="gemini-3.5-flash-lite")
    groq_model: str = Field(default="openai/gpt-oss-20b")
    gemini_api_key: str = Field(default="")
    groq_api_key: str = Field(default="")
    llm_daily_user_cap: int = Field(default=30)
    llm_daily_global_cap: int = Field(default=300)
    llm_retry_attempts: int = Field(default=3, ge=1, le=6)
    llm_retry_base_delay_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    llm_retry_jitter_seconds: float = Field(default=0.25, ge=0.0, le=5.0)
    llm_min_call_interval_seconds: float = Field(default=0.25, ge=0.0, le=10.0)
    agent_max_steps: int = Field(default=7, ge=5, le=12)
    agent_token_budget: int = Field(default=6000, ge=512, le=20000)
    agent_timeout_seconds: float = Field(default=45.0, ge=1.0, le=120.0)
    agent_max_output_tokens: int = Field(default=300, ge=64, le=1000)
    agent_daily_user_call_cap: int = Field(default=10, ge=1, le=100)
    agent_daily_global_call_cap: int = Field(default=100, ge=1, le=1000)
    matching_skill_weight: float = Field(default=0.6, ge=0.0, le=1.0)
    matching_embedding_weight: float = Field(default=0.4, ge=0.0, le=1.0)
    matching_embedding_model: str = Field(default="BAAI/bge-small-en-v1.5")
    retrieval_strategy: Literal["keyword", "dense", "hybrid"] = Field(default="hybrid")
    # "Check my resume" rubric. Weights are relative; components that do not apply to a
    # posting are dropped and the remaining weights are renormalised. See docs/FIT_RUBRIC.md.
    fit_weight_required: float = Field(default=0.50, ge=0.0, le=1.0)
    fit_weight_preferred: float = Field(default=0.15, ge=0.0, le=1.0)
    fit_weight_eligibility: float = Field(default=0.15, ge=0.0, le=1.0)
    fit_weight_evidence: float = Field(default=0.20, ge=0.0, le=1.0)
    fit_check_per_minute: int = Field(default=30, ge=1, le=600)
    upload_per_minute: int = Field(default=10, ge=1, le=600)
    account_per_minute: int = Field(default=5, ge=1, le=600)
    metrics_token: str = Field(default="")
    fit_note_per_minute: int = Field(default=6, ge=1, le=60)
    tracker_statuses: list[TrackerStatus] = Field(
        default_factory=lambda: list(DEFAULT_TRACKER_STATUSES)
    )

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

    @model_validator(mode="after")
    def validate_matching_weights(self) -> "Settings":
        if self.matching_skill_weight + self.matching_embedding_weight <= 0:
            raise ValueError("At least one matching score weight must be positive")
        if (
            self.fit_weight_required
            + self.fit_weight_preferred
            + self.fit_weight_eligibility
            + self.fit_weight_evidence
            <= 0
        ):
            raise ValueError("At least one fit rubric weight must be positive")
        return self

    @field_validator("tracker_statuses")
    @classmethod
    def validate_tracker_statuses(cls, value: list[TrackerStatus]) -> list[TrackerStatus]:
        if len(value) != len(DEFAULT_TRACKER_STATUSES) or set(value) != set(
            DEFAULT_TRACKER_STATUSES
        ):
            raise ValueError("Tracker status configuration must contain each column once")
        return value

    @model_validator(mode="after")
    def validate_production(self) -> "Settings":
        """Refuse to start in production with development defaults."""
        if self.api_env.lower() != "production":
            return self
        problems: list[str] = []
        if self.secret_key in {"", "dev-secret-change-in-production"} or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be a random value of at least 32 characters")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        origins = self.cors_origin_list
        if not origins or any(o == "*" or not o.startswith("https://") for o in origins):
            problems.append("CORS_ORIGINS must list https:// origins only")
        if not self.frontend_url.startswith("https://"):
            problems.append("FRONTEND_URL must be an https:// URL")
        if self.trusted_proxy_hops < 1:
            problems.append("TRUSTED_PROXY_HOPS must be at least 1 behind the host's proxy")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
