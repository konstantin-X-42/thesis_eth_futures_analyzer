import pytest
from pydantic import ValidationError

from src.config import Settings


def test_settings_validation() -> None:
    """Проверка валидации параметров конфигурации."""
    cfg = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost:5432/db",  # type: ignore[arg-type]
        window_seconds=3600,
        alert_threshold=0.01,
    )
    assert cfg.window_seconds == 3600

    with pytest.raises(ValidationError):
        Settings(
            database_url="not_a_postgres_url",  # type: ignore[arg-type]
            log_level="INVALID_LEVEL",
        )

