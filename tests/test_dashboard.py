from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.dashboard import app
from src.infrastructure.database import MarketMetricORM


def test_dashboard_endpoints() -> None:
    """Проверка отдачи HTML-страницы и JSON-метрик для графиков."""
    fake_row = MarketMetricORM(
        id=1,
        timestamp=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        eth_price=3000.0,
        btc_price=90000.0,
        beta=0.75,
        own_window_return=0.005,
    )

    with (
        TestClient(app) as client,
        patch(
            "src.dashboard.repository.get_recent_metrics",
            new_callable=AsyncMock,
            return_value=[fake_row],
        ),
    ):
        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "ETHUSDT" in html_res.text

        api_res = client.get("/api/metrics")
        assert api_res.status_code == 200
        data = api_res.json()
        assert len(data) == 1
        assert data[0]["btc"] == 90000.0
        assert data[0]["eth"] == 3000.0
        assert data[0]["own_pct"] == 0.5
