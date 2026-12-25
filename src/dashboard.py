from collections.abc import AsyncIterator  # web тип для асинхронного менеджера жизненного цикла
from contextlib import asynccontextmanager  # web декоратор управления запуском и остановкой приложения
from typing import Any  # web аннотация типов для словарей JSON-ответа

import uvicorn  # web ASGI-сервер для запуска веб-приложения FastAPI
from fastapi import FastAPI  # web фреймворк для создания веб-интерфейса и API
from fastapi.responses import HTMLResponse  # web класс ответа для отдачи HTML-страницы браузеру

from src.config import get_settings  # web загрузка настроек подключения к базе данных из .env
from src.infrastructure.database import create_engine_and_session_factory  # web фабрика подключения к БД
from src.infrastructure.repository import MarketRepository  # web репозиторий для чтения метрик из PostgreSQL

# web инициализируем конфигурацию, пул подключений к БД и репозиторий
settings = get_settings()
engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
repository = MarketRepository(engine=engine, session_factory=session_factory)


# web корректное закрытие соединений с БД при остановке веб-сервера (Graceful Shutdown)
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Управляет жизненным циклом пула подключений к базе данных."""
    yield
    await engine.dispose()


# web создаём экземпляр веб-приложения FastAPI
app = FastAPI(title="ETHUSDT Futures Analyzer Dashboard", lifespan=lifespan)

# web HTML-шаблон страницы с подключением библиотеки Chart.js и тремя графиками
HTML_PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>Мониторинг ETHUSDT vs BTCUSDT</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 20px; }
        h1 { text-align: center; font-size: 22px; margin-bottom: 20px; }
        .grid { display: grid; grid-template-columns: 1fr; gap: 20px; max-width: 1200px; margin: 0 auto; }
        .card { background: #1e293b; padding: 16px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
        canvas { max-height: 240px; }
    </style>
</head>
<body>
    <h1>Анализ собственного движения ETHUSDT в реальном времени (окно 60 мин)</h1>
    <div class="grid">
        <div class="card"><canvas id="btcChart"></canvas></div>
        <div class="card"><canvas id="ethChart"></canvas></div>
        <div class="card"><canvas id="ownChart"></canvas></div>
    </div>
    <script>
        function createChart(ctx, label, color) {
            return new Chart(ctx, {
                type: 'line',
                data: {
                    labels: [],
                    datasets: [{ label: label, data: [], borderColor: color, borderWidth: 2, pointRadius: 0 }]
                },
                options: {
                    animation: false,
                    responsive: true,
                    scales: {
                        x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 } },
                        y: { ticks: { color: '#94a3b8' } }
                    },
                    plugins: { legend: { labels: { color: '#f8fafc', font: { size: 14 } } } }
                }
            });
        }
        const btcChart = createChart(document.getElementById('btcChart'), 'Цена BTCUSDT ($)', '#f59e0b');
        const ethChart = createChart(document.getElementById('ethChart'), 'Цена ETHUSDT ($)', '#3b82f6');
        const ownChart = createChart(
            document.getElementById('ownChart'),
            'Собственное движение ETHUSDT за 60 мин (%) [порог +-1%]',
            '#10b981'
        );

        async function updateCharts() {
            const res = await fetch('/api/metrics');
            const data = await res.json();
            const labels = data.map(d => d.time);

            btcChart.data.labels = labels;
            btcChart.data.datasets[0].data = data.map(d => d.btc);
            btcChart.update();

            ethChart.data.labels = labels;
            ethChart.data.datasets[0].data = data.map(d => d.eth);
            ethChart.update();

            ownChart.data.labels = labels;
            ownChart.data.datasets[0].data = data.map(d => d.own_pct);
            ownChart.update();
        }
        setInterval(updateCharts, 1000);
        updateCharts();
    </script>
</body>
</html>"""


# web маршрут главной страницы: отдаёт браузеру интерфейс с графиками
@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    """Отдаёт веб-страницу с тремя живыми графиками."""
    return HTML_PAGE


# web API-маршрут: возвращает последние 300 тиков из БД в формате JSON
@app.get("/api/metrics")
async def get_metrics() -> list[dict[str, Any]]:
    """Отдаёт последние 300 тиков в JSON для отрисовки графиков."""
    rows = await repository.get_recent_metrics(limit=300)
    return [
        {
            "time": row.timestamp.strftime("%H:%M:%S"),
            "btc": row.btc_price,
            "eth": row.eth_price,
            "own_pct": round(row.own_window_return * 100.0, 4),
        }
        for row in rows
    ]


# web точка входа для запуска веб-сервера на локальном порту 8000
def main() -> None:
    """Запуск веб-сервера визуализации на localhost:8000."""
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
