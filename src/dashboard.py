from collections.abc import AsyncIterator  # web тип для асинхронного менеджера жизненного цикла
from contextlib import asynccontextmanager  # web декоратор управления запуском и остановкой приложения
from typing import Any  # web аннотация типов для словарей JSON-ответа

import uvicorn  # web ASGI-сервер для запуска веб-приложения FastAPI
from fastapi import FastAPI  # web фреймворк для создания веб-интерфейса и API
from fastapi.responses import HTMLResponse  # web класс ответа для отдачи HTML-страницы браузеру
from pydantic import BaseModel, Field  # web валидация нового значения порога из веб-формы

from src.config import get_settings  # web загрузка настроек подключения к базе данных из .env
from src.infrastructure.database import create_engine_and_session_factory  # web фабрика подключения к БД
from src.infrastructure.repository import MarketRepository  # web репозиторий для чтения и очистки метрик/алертов

# web инициализируем конфигурацию, пул подключений к БД и репозиторий
settings = get_settings()
engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
repository = MarketRepository(engine=engine, session_factory=session_factory)


# web схема входящего запроса на изменение порога алерта (в процентах от 0.01% до 50%)
class ThresholdUpdateRequest(BaseModel):
    """Модель валидации нового порога срабатывания в процентах."""

    threshold_pct: float = Field(gt=0.0, le=50.0)


# web корректное закрытие соединений с БД при остановке веб-сервера
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Управляет жизненным циклом пула подключений к базе данных."""
    yield
    await engine.dispose()


# web создаём экземпляр веб-приложения FastAPI
app = FastAPI(title="ETHUSDT Futures Analyzer Dashboard", lifespan=lifespan)

# web HTML-шаблон страницы с тремя графиками, настройкой порога и кнопкой очистки журнала
HTML_PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>Мониторинг ETHUSDT vs BTCUSDT</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #0b1120; color: #f8fafc; margin: 16px; }
        h1 { text-align: center; font-size: 20px; margin-bottom: 16px; color: #e2e8f0; }
        .container { max-width: 1360px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
        .row-top { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
        .card { background: #1e293b; padding: 14px; border-radius: 10px; border: 1px solid #334155; }
        canvas { max-height: 210px; }
        #ownChart { max-height: 240px; }
        .alerts-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
        .alerts-title { font-size: 15px; font-weight: 600; color: #f87171; }
        .header-actions { display: flex; align-items: center; gap: 10px; }
        .badge { background: #334155; padding: 4px 10px; border-radius: 12px; font-size: 13px; color: #38bdf8; }
        .threshold-input { width: 50px; background: #0f172a; color: #f8fafc; border: 1px solid #475569;
                           border-radius: 6px; padding: 3px 8px; font-size: 13px; text-align: right; }
        .btn-apply { background: #0284c7; color: #ffffff; border: none; padding: 4px 12px;
                     border-radius: 6px; font-size: 13px; cursor: pointer; transition: background 0.2s; }
        .btn-apply:hover { background: #0369a1; }
        .btn-clear { background: #dc2626; color: #ffffff; border: none; padding: 4px 12px;
                     border-radius: 6px; font-size: 13px; cursor: pointer; transition: background 0.2s; }
        .btn-clear:hover { background: #b91c1c; }
        .alert-item { padding: 7px 12px; margin-bottom: 5px; background: rgba(127, 29, 29, 0.45);
                      border-left: 3px solid #ef4444; border-radius: 4px; font-size: 13px; }
        .no-alerts { color: #94a3b8; font-size: 13px; padding: 8px 0; }
    </style>
</head>
<body>
    <h1>Мониторинг собственного движения ETHUSDT в реальном времени (окно 60 мин)</h1>
    <div class="container">
        <div class="row-top">
            <div class="card"><canvas id="btcChart"></canvas></div>
            <div class="card"><canvas id="ethChart"></canvas></div>
        </div>
        <div class="card"><canvas id="ownChart"></canvas></div>
        <div class="card">
            <div class="alerts-header">
                <span class="alerts-title">Журнал аномальных отклонений (БД price_alerts)</span>
                <div class="header-actions">
                    <span id="thresholdBadge" class="badge">Порог: +-1.00%</span>
                    <input id="thresholdInput" class="threshold-input"
                            type="number" step="0.01" min="0.01" max="50" value="1.00">
                    <button class="btn-apply" onclick="updateThreshold()">Применить</button>
                    <button class="btn-clear" onclick="clearAlerts()">Очистить журнал</button>
                </div>
            </div>
            <div id="alertsList" class="no-alerts">Аномальных отклонений сверх порога не зафиксировано.</div>
        </div>
    </div>
    <script>
        function createBaseChart(ctx, label, color) {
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
                        x: { ticks: { color: '#94a3b8', maxTicksLimit: 8 }, grid: { color: '#334155' } },
                        y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
                    },
                    plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } }
                }
            });
        }

        const btcChart = createBaseChart(document.getElementById('btcChart'), 'Цена BTCUSDT ($)', '#f59e0b');
        const ethChart = createBaseChart(document.getElementById('ethChart'), 'Цена ETHUSDT ($)', '#3b82f6');

        const ownChart = new Chart(document.getElementById('ownChart'), {
            type: 'line',
            data: {
                labels: [],
                datasets: [
                    {
                        label: 'Собственное движение ETHUSDT за 60 мин (%)',
                        data: [],
                        borderColor: '#10b981',
                        backgroundColor: 'rgba(16, 185, 129, 0.1)',
                        fill: true,
                        borderWidth: 1.5,
                        pointRadius: 0.5,
                        pointBackgroundColor: []
                    },
                    {
                        label: 'Порог алерта (+%)',
                        data: [],
                        borderColor: '#ef4444',
                        borderWidth: 1.5,
                        borderDash: [6, 6],
                        pointRadius: 0
                    },
                    {
                        label: 'Порог алерта (-%)',
                        data: [],
                        borderColor: '#ef4444',
                        borderWidth: 1.5,
                        borderDash: [6, 6],
                        pointRadius: 0
                    }
                ]
            },
            options: {
                animation: false,
                responsive: true,
                scales: {
                    x: { ticks: { color: '#94a3b8', maxTicksLimit: 12 }, grid: { color: '#334155' } },
                    y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
                },
                plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } }
            }
        });

        let initializedInput = false;

        async function updateDashboard() {
            const [metricsRes, alertsRes] = await Promise.all([
                fetch('/api/metrics'),
                fetch('/api/alerts')
            ]);
            const payload = await metricsRes.json();
            const alerts = await alertsRes.json();

            const data = payload.metrics;
            const thresholdPct = payload.threshold_pct;
            const labels = data.map(d => d.time);
            document.getElementById('thresholdBadge').textContent = `Порог алерта: +-${thresholdPct}%`;
            if (!initializedInput) {
                document.getElementById('thresholdInput').value = thresholdPct;
                initializedInput = true;
            }

            btcChart.data.labels = labels;
            btcChart.data.datasets[0].data = data.map(d => d.btc);
            btcChart.update();

            ethChart.data.labels = labels;
            ethChart.data.datasets[0].data = data.map(d => d.eth);
            ethChart.update();

            const maxAbs = Math.max(...data.map(d => Math.abs(d.own_pct)), 0);
            const showBounds = maxAbs >= thresholdPct * 0.5;

            const pointColors = data.map(d => Math.abs(d.own_pct) >= thresholdPct ? '#ef4444' : '#10b981');
            ownChart.data.labels = labels;
            ownChart.data.datasets[0].data = data.map(d => d.own_pct);
            ownChart.data.datasets[0].pointBackgroundColor = pointColors;
            ownChart.data.datasets[1].data = showBounds ? data.map(() => thresholdPct) : [];
            ownChart.data.datasets[2].data = showBounds ? data.map(() => -thresholdPct) : [];
            ownChart.update();

            const alertsContainer = document.getElementById('alertsList');
            if (alerts.length === 0) {
                alertsContainer.className = 'no-alerts';
                alertsContainer.textContent = 'Аномальных отклонений сверх порога не зафиксировано.';
            } else {
                alertsContainer.className = '';
                alertsContainer.innerHTML = alerts.map(
                    a => `<div class="alert-item">[${a.time}] ${a.message}</div>`
                ).join('');
            }
        }

        // web отправка нового значения порога в процентах на сервер
        async function updateThreshold() {
            const val = parseFloat(document.getElementById('thresholdInput').value);
            if (!isNaN(val) && val > 0 && val <= 50) {
                await fetch('/api/threshold', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ threshold_pct: val })
                });
                await updateDashboard();
            }
        }

        // web функция отправки запроса на очистку журнала алертов по нажатию кнопки
        async function clearAlerts() {
            await fetch('/api/alerts', { method: 'DELETE' });
            await updateDashboard();
        }

        setInterval(updateDashboard, 1000);
        updateDashboard();
    </script>
</body>
</html>"""


# web маршрут главной страницы: отдаёт браузеру интерфейс с графиками и алертами
@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    """Отдаёт веб-страницу с тремя живыми графиками и журналом алертов."""
    return HTML_PAGE


# web API-маршрут: возвращает последние 300 тиков и актуальный порог из БД в %
@app.get("/api/metrics")
async def get_metrics() -> dict[str, Any]:
    """Отдаёт последние 300 тиков и порог срабатывания в JSON."""
    current_threshold = await repository.get_alert_threshold(settings.alert_threshold)
    rows = await repository.get_recent_metrics(limit=300)
    return {
        "threshold_pct": round(current_threshold * 100.0, 4),
        "metrics": [
            {
                "time": row.timestamp.strftime("%H:%M:%S"),
                "btc": row.btc_price,
                "eth": row.eth_price,
                "own_pct": round(row.own_window_return * 100.0, 4),
            }
            for row in rows
        ],
    }


# web API-маршрут: возвращает последние 10 алертов из таблицы price_alerts
@app.get("/api/alerts")
async def get_alerts() -> list[dict[str, Any]]:
    """Отдаёт последние 10 сработавших алертов из БД."""
    alerts = await repository.get_recent_alerts(limit=10)
    return [
        {
            "time": alert.created_at.strftime("%H:%M:%S"),
            "own_change_pct": round(alert.own_change_pct, 4),
            "message": alert.message,
        }
        for alert in alerts
    ]


# web API-маршрут: изменяет порог срабатывания алерта в базе данных
@app.post("/api/threshold")
async def post_threshold(body: ThresholdUpdateRequest) -> dict[str, float]:
    """Сохраняет новый порог срабатывания (переводит % в доли) в БД."""
    new_threshold = round(body.threshold_pct / 100.0, 6)
    await repository.set_alert_threshold(new_threshold)
    return {"threshold_pct": body.threshold_pct}


# web API-маршрут: удаляет все записи из журнала алертов в базе данных
@app.delete("/api/alerts")
async def delete_alerts() -> dict[str, str]:
    """Очищает таблицу алертов по нажатию кнопки в веб-интерфейсе."""
    await repository.clear_alerts()
    return {"status": "ok"}


# web точка входа для запуска веб-сервера на локальном порту 8000
def main() -> None:
    """web-deploy Запуск веб-сервера визуализации."""
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")  # noqa: S104  # nosec B104


if __name__ == "__main__":
    main()
