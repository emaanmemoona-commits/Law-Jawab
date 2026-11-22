from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Law-Jawab API"
    DATABASE_URL: str = "postgresql+psycopg://lawjawab:lawjawab_dev_pass@db:5432/lawjawab"
    SECRET_KEY: str = "dev-secret-key"
    CORS_ORIGINS: str = "http://localhost:3000"
    UPLOAD_DIR: str = "/app/data/uploads"

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")


settings = Settings()
