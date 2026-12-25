from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

from src.domain.models import AnalysisResult
from src.infrastructure.database import MarketMetricORM, PriceAlertORM
from src.infrastructure.repository import MarketRepository


async def test_repository_saves_metric_and_alert() -> None:
    """Проверка атомарного сохранения метрики и алерта в сессию БД."""
    mock_session = MagicMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    mock_tx = MagicMock()
    mock_tx.__aenter__ = AsyncMock(return_value=mock_tx)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    mock_session.begin.return_value = mock_tx

    session_factory = MagicMock(return_value=mock_session)
    engine = MagicMock()

    repo = MarketRepository(engine=engine, session_factory=session_factory)
    result = AnalysisResult(
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        eth_price=3200.0,
        btc_price=50000.0,
        beta=0.85,
        own_window_return=0.015,
        is_alert=True,
    )

    await repo.save_result(result)

    assert mock_session.add.call_count == 2
    first_obj = mock_session.add.call_args_list[0][0][0]
    second_obj = mock_session.add.call_args_list[1][0][0]
    assert isinstance(first_obj, MarketMetricORM)
    assert isinstance(second_obj, PriceAlertORM)
