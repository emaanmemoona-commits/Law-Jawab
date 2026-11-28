import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("database_url", "expected_url"),
    [
        (
            "postgres://user:pass@host:5432/db",
            "postgresql+psycopg://user:pass@host:5432/db",
        ),
        (
            "postgresql://user:pass@host:5432/db",
            "postgresql+psycopg://user:pass@host:5432/db",
        ),
        (
            "postgresql+psycopg://user:pass@host:5432/db",
            "postgresql+psycopg://user:pass@host:5432/db",
        ),
    ],
)
def test_settings_normalize_postgres_urls_for_psycopg(
    database_url: str, expected_url: str
):
    settings = Settings(
        DATABASE_URL=database_url,
        ENVIRONMENT="test",
    )

    assert settings.DATABASE_URL == expected_url
