"""Typed application settings loaded from environment variables or .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(raw_url: str) -> str:
    """Normalize standard Postgres URLs to SQLAlchemy's psycopg v3 driver."""
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + url[len("postgresql+psycopg2://"):]
    return url


class Settings(BaseSettings):
    app_name: str = "ReliefOps AI API"
    app_version: str = "0.7.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    # Authentication: generate a unique secret locally; never commit it.
    auth_secret_key: str | None = None
    auth_access_token_expire_minutes: int = 60

    # Pooled Postgres URL for app traffic; optional direct URL for Alembic migrations.
    database_url: str = "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/reliefops"
    direct_database_url: str | None = None
    db_pool_pre_ping: bool = True
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_recycle: int = 300
    db_echo: bool = False
    auto_create_tables: bool = True  # Development convenience; set false and use Alembic in production.

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Production HTTP security and rate limiting.
    rate_limit_enabled: bool = True
    auth_rate_limit_per_minute: int = 20
    api_rate_limit_per_minute: int = 240
    trust_proxy_headers: bool = True

    # Optional non-interactive bootstrap for first admin in containerized/PaaS deploys.
    bootstrap_admin_email: str | None = None
    bootstrap_admin_name: str | None = None
    bootstrap_admin_password: str | None = None

    # Nexus credentials are deliberately optional until model availability is verified.
    nexus_api_key: str | None = None
    nexus_base_url: str = "https://nexusapi.navigatelabs.ai/v1"
    nexus_text_model: str = "llama3-8b-instruct"
    # Multimodal model IDs must be selected from models enabled for this key.
    nexus_vision_model: str | None = None
    nexus_stt_model: str | None = None
    nexus_tts_model: str | None = None
    nexus_tts_voice: str = "alloy"

    # Media storage: "local" for dev/tests, "s3" for Neon Object Storage / S3 / R2 in production.
    media_storage_backend: str = "local"
    media_storage_dir: str = "uploads"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-2"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_force_path_style: bool = True
    max_image_bytes: int = 10_485_760
    max_audio_bytes: int = 25_000_000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    @property
    def normalized_direct_database_url(self) -> str:
        target = (self.direct_database_url or "").strip() or self.database_url
        return normalize_database_url(target)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
