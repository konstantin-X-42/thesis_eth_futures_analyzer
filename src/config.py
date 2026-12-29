from pydantic import Field, PostgresDsn, WebsocketUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Валидируемая конфигурация приложения из переменных окружения."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: PostgresDsn = Field(
        ...,
        description="DSN-строка подключения к PostgreSQL",
    )
    binance_ws_url: WebsocketUrl = Field(
        default="wss://stream.binance.com:9443/stream?streams=btcusdt@miniTicker/ethusdt@miniTicker",  # type: ignore[assignment]
        # default="wss://https://binance.com",  # type: ignore[assignment]
        # default="wss://fstream.binance.com/stream?streams=btcusdt@aggTrade/ethusdt@aggTrade", # type: ignore[assignment]
        description="URL публичного WebSocket-потока Binance Futures",
    )
    window_seconds: int = Field(
        default=3600,
        ge=60,
        le=86400,
        description="Размер скользящего окна в секундах (по умолчанию 60 минут)",
    )
    alert_threshold: float = Field(
        default=0.01,
        gt=0.0,
        le=1.0,
        description="Порог собственного изменения цены ETH для алерта (0.01 = 1%)",
    )
    log_level: str = Field(
        default="INFO",
        pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$",
    )


def get_settings() -> Settings:
    """Фабрика настроек (исключает глобальное состояние при импорте)."""
    return Settings()  # type: ignore[call-arg]
