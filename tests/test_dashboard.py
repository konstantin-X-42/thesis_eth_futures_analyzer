from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.dashboard import app
from src.infrastructure.database import MarketMetricORM, PriceAlertORM


def test_dashboard_endpoints() -> None:
    """Проверка отдачи HTML-страницы, метрик с порогом, списка и очистки алертов."""
    fake_metric = MarketMetricORM(
        id=1,
        timestamp=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        eth_price=3000.0,
        btc_price=90000.0,
        beta=0.75,
        own_window_return=0.015,
    )
    fake_alert = PriceAlertORM(
        id=1,
        created_at=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        eth_price=3000.0,
        own_change_pct=1.5,
        message="Собственное движение ETHUSDT составило +1.50% за 60 мин",
    )

    with (
        TestClient(app) as client,
        patch(
            "src.dashboard.repository.get_recent_metrics",
            new_callable=AsyncMock,
            return_value=[fake_metric],
        ),
        patch(
            "src.dashboard.repository.get_recent_alerts",
            new_callable=AsyncMock,
            return_value=[fake_alert],
        ),
        patch(
            "src.dashboard.repository.clear_alerts",
            new_callable=AsyncMock,
        ) as mock_clear,
    ):
        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "ETHUSDT" in html_res.text

        metrics_res = client.get("/api/metrics")
        assert metrics_res.status_code == 200
        payload = metrics_res.json()
        assert "threshold_pct" in payload
        assert payload["metrics"][0]["btc"] == 90000.0
        assert payload["metrics"][0]["own_pct"] == 1.5

        alerts_res = client.get("/api/alerts")
        assert alerts_res.status_code == 200
        alerts_data = alerts_res.json()
        assert len(alerts_data) == 1
        assert alerts_data[0]["own_change_pct"] == 1.5

        del_res = client.delete("/api/alerts")
        assert del_res.status_code == 200
        assert del_res.json() == {"status": "ok"}
        mock_clear.assert_awaited_once()



# --------тесты предыдущие--------

# from datetime import UTC, datetime
# from unittest.mock import AsyncMock, patch
#
# from fastapi.testclient import TestClient
#
# from src.dashboard import app
# from src.infrastructure.database import MarketMetricORM, PriceAlertORM
#
#
# def test_dashboard_endpoints() -> None:
#     """Проверка отдачи HTML-страницы, метрик с порогом и списка алертов."""
#     fake_metric = MarketMetricORM(
#         id=1,
#         timestamp=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
#         eth_price=3000.0,
#         btc_price=90000.0,
#         beta=0.75,
#         own_window_return=0.015,
#     )
#     fake_alert = PriceAlertORM(
#         id=1,
#         created_at=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
#         eth_price=3000.0,
#         own_change_pct=1.5,
#         message="Собственное движение ETHUSDT составило +1.50% за 60 мин",
#     )
#
#     with (
#         TestClient(app) as client,
#         patch(
#             "src.dashboard.repository.get_recent_metrics",
#             new_callable=AsyncMock,
#             return_value=[fake_metric],
#         ),
#         patch(
#             "src.dashboard.repository.get_recent_alerts",
#             new_callable=AsyncMock,
#             return_value=[fake_alert],
#         ),
#     ):
#         html_res = client.get("/")
#         assert html_res.status_code == 200
#         assert "ETHUSDT" in html_res.text
#
#         metrics_res = client.get("/api/metrics")
#         assert metrics_res.status_code == 200
#         payload = metrics_res.json()
#         assert "threshold_pct" in payload
#         assert payload["metrics"][0]["btc"] == 90000.0
#         assert payload["metrics"][0]["own_pct"] == 1.5
#
#         alerts_res = client.get("/api/alerts")
#         assert alerts_res.status_code == 200
#         alerts_data = alerts_res.json()
#         assert len(alerts_data) == 1
#         assert alerts_data[0]["own_change_pct"] == 1.5
