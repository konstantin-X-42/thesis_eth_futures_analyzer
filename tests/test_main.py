from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from src.config import Settings
from src.domain.models import SyncedPricePoint
from src.main import run_service


async def test_run_service_pipeline() -> None:
    """Интеграционный тест цикла обработки тиков и корректного закрытия ресурсов."""
    fake_settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost:5432/db",  # type: ignore[arg-type]
        window_seconds=60,
        alert_threshold=0.01,
    )

    mock_engine = MagicMock()
    mock_engine.dispose = AsyncMock()
    mock_session_factory = MagicMock()

    async def _fake_stream() -> AsyncIterator[SyncedPricePoint]:
        yield SyncedPricePoint(timestamp=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC), eth_price=3000.0, btc_price=50000.0)
        yield SyncedPricePoint(timestamp=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC), eth_price=3060.0, btc_price=50000.0)

    with (
        patch("src.main.get_settings", return_value=fake_settings),
        patch("src.main.create_engine_and_session_factory", return_value=(mock_engine, mock_session_factory)),
        patch("src.main.MarketRepository.init_models", new_callable=AsyncMock) as mock_init,
        patch("src.main.MarketRepository.save_result", new_callable=AsyncMock) as mock_save,
        patch("src.main.BinanceStreamClient.stream_synced_points", side_effect=_fake_stream),
        patch("src.main.MarketRepository.get_alert_threshold", new_callable=AsyncMock, return_value=0.01),

    ):
        await run_service()

    mock_init.assert_awaited_once()
    mock_save.assert_awaited_once()
    mock_engine.dispose.assert_awaited_once()
