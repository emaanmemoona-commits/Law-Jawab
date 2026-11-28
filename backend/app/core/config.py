from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Law-Jawab API"
    DATABASE_URL: str = "postgresql+psycopg://lawjawab:lawjawab_dev_pass@db:5432/lawjawab"
    SECRET_KEY: str | None = None
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    CORS_ORIGINS: str = "http://localhost:3000"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 20
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    AUTH_COOKIE_SECURE: bool = False
    UPLOAD_DIR: str = "/app/data/uploads"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    OLLAMA_FALLBACK_MODEL: str = "llama3.2:3b"

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @model_validator(mode="after")
    def validate_secret_key(self):
        if self.ENVIRONMENT == "test":
            return self

        placeholder_values = {
            "dev-secret-key",
            "change-this-to-a-long-random-string-in-local-env",
        }
        if (
            not self.SECRET_KEY
            or self.SECRET_KEY in placeholder_values
            or len(self.SECRET_KEY) < 32
        ):
            raise ValueError(
                "SECRET_KEY must be at least 32 characters and must not use an example value "
                "outside test environments."
            )
        return self


settings = Settings()
