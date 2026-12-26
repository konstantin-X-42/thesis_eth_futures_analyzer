from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.dashboard import app
from src.infrastructure.database import MarketMetricORM, PriceAlertORM


def test_dashboard_endpoints() -> None:
    """Проверка отдачи HTML-страницы, метрик, изменения порога и управления алертами."""
    # web создаём тестовую запись расчётных метрик (имитация строки из таблицы market_metrics)
    fake_metric = MarketMetricORM(
        id=1,
        timestamp=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        eth_price=3000.0,
        btc_price=90000.0,
        beta=0.75,
        own_window_return=0.015,
    )
    # web создаём тестовую запись сработавшего алерта (имитация строки из таблицы price_alerts)
    fake_alert = PriceAlertORM(
        id=1,
        created_at=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        eth_price=3000.0,
        own_change_pct=1.5,
        message="Собственное движение ETHUSDT составило +1.50% за 60 мин",
    )

    # web подменяем реальные запросы к PostgreSQL на моки (AsyncMock), чтобы тест работал автономно без БД
    with (
        TestClient(app) as client,
        patch(
            "src.dashboard.repository.get_alert_threshold",
            new_callable=AsyncMock,
            return_value=0.01,
        ),
        patch(
            "src.dashboard.repository.set_alert_threshold",
            new_callable=AsyncMock,
        ) as mock_set_threshold,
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
        # web 1. Проверяем главную страницу: сервер должен вернуть HTML-интерфейс (код 200) с заголовком ETHUSDT
        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "ETHUSDT" in html_res.text

        # web 2. Проверяем API графиков: проверяем перевод порога в проценты (0.01 -> 1.0%) и точность цен
        metrics_res = client.get("/api/metrics")
        assert metrics_res.status_code == 200
        payload = metrics_res.json()
        assert payload["threshold_pct"] == 1.0
        assert payload["metrics"][0]["btc"] == 90000.0
        assert payload["metrics"][0]["own_pct"] == 1.5

        # web 3. Проверяем API журнала алертов: должен вернуться список из 1 записи с отклонением 1.5%
        alerts_res = client.get("/api/alerts")
        assert alerts_res.status_code == 200
        alerts_data = alerts_res.json()
        assert len(alerts_data) == 1
        assert alerts_data[0]["own_change_pct"] == 1.5

        # web 4. Проверяем изменение порога (кнопка «Применить»): 0.5% должны конвертироваться в 0.005 и сохраниться в БД
        threshold_res = client.post("/api/threshold", json={"threshold_pct": 0.5})
        assert threshold_res.status_code == 200
        assert threshold_res.json() == {"threshold_pct": 0.5}
        mock_set_threshold.assert_awaited_once_with(0.005)

        # web 5. Проверяем очистку журнала (кнопка «Очистить журнал»): проверяем ответ ok и вызов удаления в БД
        del_res = client.delete("/api/alerts")
        assert del_res.status_code == 200
        assert del_res.json() == {"status": "ok"}
        mock_clear.assert_awaited_once()
