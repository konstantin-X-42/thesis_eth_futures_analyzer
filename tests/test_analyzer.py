from datetime import UTC, datetime, timedelta

import pytest

from src.domain.analyzer import RollingBetaAnalyzer
from src.domain.models import SyncedPricePoint


def test_analyzer_validation() -> None:
    """Проверка валидации параметров инициализации и некорректных цен."""
    with pytest.raises(ValueError):
        RollingBetaAnalyzer(window_size=1)

    with pytest.raises(ValueError):
        RollingBetaAnalyzer(window_size=10, alert_threshold=0.0)

    analyzer = RollingBetaAnalyzer(window_size=10, alert_threshold=0.01)
    bad_point = SyncedPricePoint(timestamp=datetime.now(UTC), eth_price=-100.0, btc_price=50000.0)
    with pytest.raises(ValueError):
        analyzer.process_point(bad_point)


def test_analyzer_filters_btc_influence() -> None:
    """Если ETH движется строго пропорционально BTC (beta=1), собственное движение ~ 0."""
    analyzer = RollingBetaAnalyzer(window_size=10, alert_threshold=0.01)
    base_time = datetime(2026, 1, 1, tzinfo=UTC)
    btc = 50000.0
    eth = 3000.0

    last_result = None
    for i in range(15):
        step = 1.002 if i % 2 == 0 else 0.999
        btc *= step
        eth *= step
        point = SyncedPricePoint(timestamp=base_time + timedelta(seconds=i), eth_price=eth, btc_price=btc)
        last_result = analyzer.process_point(point)

    assert last_result is not None
    assert last_result.beta == pytest.approx(1.0, rel=1e-4)
    assert abs(last_result.own_window_return) < 1e-12
    assert last_result.is_alert is False


def test_analyzer_triggers_alert_on_own_move_and_evicts_old() -> None:
    """При независимом росте ETH >= 1% срабатывает алерт и корректно работает вытеснение из окна."""
    analyzer = RollingBetaAnalyzer(window_size=8, alert_threshold=0.01)
    base_time = datetime(2026, 1, 1, tzinfo=UTC)
    btc = 50000.0
    eth = 3000.0

    last_result = None
    for i in range(15):
        btc *= 1.0001 if i % 2 == 0 else 0.9999
        eth *= 1.003
        point = SyncedPricePoint(timestamp=base_time + timedelta(seconds=i), eth_price=eth, btc_price=btc)
        last_result = analyzer.process_point(point)

    assert last_result is not None
    assert last_result.own_window_return >= 0.01
    assert last_result.is_alert is True
