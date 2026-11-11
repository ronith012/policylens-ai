from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PolicyLens AI API"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://localhost/policylens_dev"

    object_storage_bucket: str | None = None
    redis_url: str = "redis://localhost:6379/0"

    llm_provider: str = "unset"
    llm_api_key: str | None = None
    embedding_model: str = "unset"
    embedding_dimensions: int = 1536

    # OTP-based auth (no passwords, per docs/TRD.md §2)
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 60 * 24 * 7
    otp_expires_minutes: int = 5

    # Local filesystem stands in for S3-compatible object storage until
    # OBJECT_STORAGE_BUCKET is configured — see app/services/storage.py.
    local_storage_dir: str = "storage"

    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
