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


settings = Settings()
