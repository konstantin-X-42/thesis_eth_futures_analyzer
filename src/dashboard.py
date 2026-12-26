from collections.abc import AsyncIterator  # web тип для асинхронного менеджера жизненного цикла
from contextlib import asynccontextmanager  # web декоратор управления запуском и остановкой приложения
from typing import Any  # web аннотация типов для словарей JSON-ответа

import uvicorn  # web ASGI-сервер для запуска веб-приложения FastAPI
from fastapi import FastAPI  # web фреймворк для создания веб-интерфейса и API
from fastapi.responses import HTMLResponse  # web класс ответа для отдачи HTML-страницы браузеру

from src.config import get_settings  # web загрузка настроек подключения к базе данных из .env
from src.infrastructure.database import create_engine_and_session_factory  # web фабрика подключения к БД
from src.infrastructure.repository import MarketRepository  # web репозиторий для чтения и очистки метрик/алертов

# web инициализируем конфигурацию, пул подключений к БД и репозиторий
settings = get_settings()
engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
repository = MarketRepository(engine=engine, session_factory=session_factory)


# web корректное закрытие соединений с БД при остановке веб-сервера
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Управляет жизненным циклом пула подключений к базе данных."""
    yield
    await engine.dispose()


# web создаём экземпляр веб-приложения FastAPI
app = FastAPI(title="ETHUSDT Futures Analyzer Dashboard", lifespan=lifespan)

# web HTML-шаблон страницы с тремя графиками, линиями порогов, журналом алертов и кнопкой очистки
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
                        borderWidth: 2,
                        pointRadius: 2,
                        pointBackgroundColor: []
                    },
                    {
                        label: 'Порог алерта (+%)',
                        data: [],
                        borderColor: '#ef4444',
                        borderWidth: 1.5,
                        borderDash: [6, 4],
                        pointRadius: 0
                    },
                    {
                        label: 'Порог алерта (-%)',
                        data: [],
                        borderColor: '#ef4444',
                        borderWidth: 1.5,
                        borderDash: [6, 4],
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

            btcChart.data.labels = labels;
            btcChart.data.datasets[0].data = data.map(d => d.btc);
            btcChart.update();

            ethChart.data.labels = labels;
            ethChart.data.datasets[0].data = data.map(d => d.eth);
            ethChart.update();

            // web показываем красные линии порогов только когда движение приближается к порогу (> 50% от порога),
            // чтобы на спокойном рынке не сплющивать масштаб графика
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


# web API-маршрут: возвращает последние 300 тиков и текущий порог срабатывания в %
@app.get("/api/metrics")
async def get_metrics() -> dict[str, Any]:
    """Отдаёт последние 300 тиков и порог срабатывания в JSON."""
    rows = await repository.get_recent_metrics(limit=300)
    return {
        "threshold_pct": round(settings.alert_threshold * 100.0, 4),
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


# web API-маршрут: удаляет все записи из журнала алертов в базе данных
@app.delete("/api/alerts")
async def delete_alerts() -> dict[str, str]:
    """Очищает таблицу алертов по нажатию кнопки в веб-интерфейсе."""
    await repository.clear_alerts()
    return {"status": "ok"}


# web точка входа для запуска веб-сервера на локальном порту 8000
def main() -> None:
    """Запуск веб-сервера визуализации на localhost:8000."""
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()





# ---------рабочий но без кнопки-------


# from collections.abc import AsyncIterator  # web тип для асинхронного менеджера жизненного цикла
# from contextlib import asynccontextmanager  # web декоратор управления запуском и остановкой приложения
# from typing import Any  # web аннотация типов для словарей JSON-ответа
#
# import uvicorn  # web ASGI-сервер для запуска веб-приложения FastAPI
# from fastapi import FastAPI  # web фреймворк для создания веб-интерфейса и API
# from fastapi.responses import HTMLResponse  # web класс ответа для отдачи HTML-страницы браузеру
#
# from src.config import get_settings  # web загрузка настроек подключения к базе данных из .env
# from src.infrastructure.database import create_engine_and_session_factory  # web фабрика подключения к БД
# from src.infrastructure.repository import MarketRepository  # web репозиторий для чтения метрик и алертов
#
# # web инициализируем конфигурацию, пул подключений к БД и репозиторий
# settings = get_settings()
# engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
# repository = MarketRepository(engine=engine, session_factory=session_factory)
#
#
# # web корректное закрытие соединений с БД при остановке веб-сервера
# @asynccontextmanager
# async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
#     """Управляет жизненным циклом пула подключений к базе данных."""
#     yield
#     await engine.dispose()
#
#
# # web создаём экземпляр веб-приложения FastAPI
# app = FastAPI(title="ETHUSDT Futures Analyzer Dashboard", lifespan=lifespan)
#
# # web HTML-шаблон страницы с тремя графиками, линиями порогов и журналом алертов
# HTML_PAGE = """<!DOCTYPE html>
# <html lang="ru">
# <head>
#     <meta charset="UTF-8">
#     <title>Мониторинг ETHUSDT vs BTCUSDT</title>
#     <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
#     <style>
#         body { font-family: 'Segoe UI', Arial, sans-serif; background: #0b1120; color: #f8fafc; margin: 16px; }
#         h1 { text-align: center; font-size: 20px; margin-bottom: 16px; color: #e2e8f0; }
#         .container { max-width: 1360px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
#         .row-top { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
#         .card { background: #1e293b; padding: 14px; border-radius: 10px; border: 1px solid #334155; }
#         canvas { max-height: 210px; }
#         #ownChart { max-height: 240px; }
#         .alerts-header { display: flex; justify-content: space-between; margin-bottom: 8px; }
#         .alerts-title { font-size: 15px; font-weight: 600; color: #f87171; }
#         .badge { background: #334155; padding: 2px 10px; border-radius: 12px; font-size: 13px; color: #38bdf8; }
#         .alert-item { padding: 7px 12px; margin-bottom: 5px; background: rgba(127, 29, 29, 0.45);
#                       border-left: 3px solid #ef4444; border-radius: 4px; font-size: 13px; }
#         .no-alerts { color: #94a3b8; font-size: 13px; padding: 8px 0; }
#     </style>
# </head>
# <body>
#     <h1>Мониторинг собственного движения ETHUSDT в реальном времени (окно 60 мин)</h1>
#     <div class="container">
#         <div class="row-top">
#             <div class="card"><canvas id="btcChart"></canvas></div>
#             <div class="card"><canvas id="ethChart"></canvas></div>
#         </div>
#         <div class="card"><canvas id="ownChart"></canvas></div>
#         <div class="card">
#             <div class="alerts-header">
#                 <span class="alerts-title">Журнал аномальных отклонений (БД price_alerts)</span>
#                 <span id="thresholdBadge" class="badge">Порог: +-1.00%</span>
#             </div>
#             <div id="alertsList" class="no-alerts">Аномальных отклонений сверх порога не зафиксировано.</div>
#         </div>
#     </div>
#     <script>
#         function createBaseChart(ctx, label, color) {
#             return new Chart(ctx, {
#                 type: 'line',
#                 data: {
#                     labels: [],
#                     datasets: [{ label: label, data: [], borderColor: color, borderWidth: 2, pointRadius: 0 }]
#                 },
#                 options: {
#                     animation: false,
#                     responsive: true,
#                     scales: {
#                         x: { ticks: { color: '#94a3b8', maxTicksLimit: 8 }, grid: { color: '#334155' } },
#                         y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
#                     },
#                     plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } }
#                 }
#             });
#         }
#
#         const btcChart = createBaseChart(document.getElementById('btcChart'), 'Цена BTCUSDT ($)', '#f59e0b');
#         const ethChart = createBaseChart(document.getElementById('ethChart'), 'Цена ETHUSDT ($)', '#3b82f6');
#
#         const ownChart = new Chart(document.getElementById('ownChart'), {
#             type: 'line',
#             data: {
#                 labels: [],
#                 datasets: [
#                     {
#                         label: 'Собственное движение ETHUSDT за 60 мин (%)',
#                         data: [],
#                         borderColor: '#10b981',
#                         backgroundColor: 'rgba(16, 185, 129, 0.1)',
#                         fill: true,
#                         borderWidth: 2,
#                         pointRadius: 2,
#                         pointBackgroundColor: []
#                     },
#                     {
#                         label: 'Порог алерта (+%)',
#                         data: [],
#                         borderColor: '#ef4444',
#                         borderWidth: 1.5,
#                         borderDash: [5, 5],
#                         pointRadius: 0
#                     },
#                     {
#                         label: 'Порог алерта (-%)',
#                         data: [],
#                         borderColor: '#ef4444',
#                         borderWidth: 1.5,
#                         borderDash: [5, 5],
#                         pointRadius: 0
#                     }
#                 ]
#             },
#             options: {
#                 animation: false,
#                 responsive: true,
#                 scales: {
#                     x: { ticks: { color: '#94a3b8', maxTicksLimit: 12 }, grid: { color: '#334155' } },
#                     y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
#                 },
#                 plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } }
#             }
#         });
#
#         async function updateDashboard() {
#             const [metricsRes, alertsRes] = await Promise.all([
#                 fetch('/api/metrics'),
#                 fetch('/api/alerts')
#             ]);
#             const payload = await metricsRes.json();
#             const alerts = await alertsRes.json();
#
#             const data = payload.metrics;
#             const thresholdPct = payload.threshold_pct;
#             const labels = data.map(d => d.time);
#             document.getElementById('thresholdBadge').textContent = `Порог алерта: +-${thresholdPct}%`;
#
#             btcChart.data.labels = labels;
#             btcChart.data.datasets[0].data = data.map(d => d.btc);
#             btcChart.update();
#
#             ethChart.data.labels = labels;
#             ethChart.data.datasets[0].data = data.map(d => d.eth);
#             ethChart.update();
#
#             // web показываем красные линии порогов только когда движение приближается к порогу (> 50% от порога),
#             // чтобы на спокойном рынке не сплющивать масштаб графика
#             const maxAbs = Math.max(...data.map(d => Math.abs(d.own_pct)), 0);
#             const showBounds = maxAbs >= thresholdPct * 0.5;
#
#             const pointColors = data.map(d => Math.abs(d.own_pct) >= thresholdPct ? '#ef4444' : '#10b981');
#             ownChart.data.labels = labels;
#             ownChart.data.datasets[0].data = data.map(d => d.own_pct);
#             ownChart.data.datasets[0].pointBackgroundColor = pointColors;
#             ownChart.data.datasets[1].data = showBounds ? data.map(() => thresholdPct) : [];
#             ownChart.data.datasets[2].data = showBounds ? data.map(() => -thresholdPct) : [];
#             ownChart.update();
#
#             const alertsContainer = document.getElementById('alertsList');
#             if (alerts.length === 0) {
#                 alertsContainer.className = 'no-alerts';
#                 alertsContainer.textContent = 'Аномальных отклонений сверх порога не зафиксировано.';
#             } else {
#                 alertsContainer.className = '';
#                 alertsContainer.innerHTML = alerts.map(
#                     a => `<div class="alert-item">[${a.time}] ${a.message}</div>`
#                 ).join('');
#             }
#         }
#
#         setInterval(updateDashboard, 1000);
#         updateDashboard();
#     </script>
# </body>
# </html>"""









# ------ранее код ущемленный но рабочий-----------

# HTML_PAGE = """<!DOCTYPE html>
# <html lang="ru">
# <head>
#     <meta charset="UTF-8">
#     <title>Мониторинг ETHUSDT vs BTCUSDT</title>
#     <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
#     <style>
#         body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 20px; }
#         h1 { text-align: center; font-size: 22px; margin-bottom: 20px; }
#         .grid { display: grid; grid-template-columns: 1fr; gap: 20px; max-width: 1200px; margin: 0 auto; }
#         .card { background: #1e293b; padding: 16px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
#         canvas { max-height: 230px; }
#         .alerts-title { font-size: 16px; font-weight: bold; margin-bottom: 10px; color: #f87171; }
#         .alert-item { padding: 8px 12px; margin-bottom: 6px; background: #450a0a; border-left: 4px solid #ef4444;
#                       border-radius: 4px; font-size: 14px; }
#         .no-alerts { color: #94a3b8; font-size: 14px; }
#     </style>
# </head>
# <body>
#     <h1>Анализ собственного движения ETHUSDT в реальном времени (окно 60 мин)</h1>
#     <div class="grid">
#         <div class="card"><canvas id="btcChart"></canvas></div>
#         <div class="card"><canvas id="ethChart"></canvas></div>
#         <div class="card"><canvas id="ownChart"></canvas></div>
#         <div class="card">
#             <div class="alerts-title">Журнал последних алертов (из БД price_alerts)</div>
#             <div id="alertsList" class="no-alerts">Загрузка данных...</div>
#         </div>
#     </div>
#     <script>
#         function createBaseChart(ctx, label, color) {
#             return new Chart(ctx, {
#                 type: 'line',
#                 data: {
#                     labels: [],
#                     datasets: [{ label: label, data: [], borderColor: color, borderWidth: 2, pointRadius: 0 }]
#                 },
#                 options: {
#                     animation: false,
#                     responsive: true,
#                     scales: {
#                         x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 } },
#                         y: { ticks: { color: '#94a3b8' } }
#                     },
#                     plugins: { legend: { labels: { color: '#f8fafc', font: { size: 14 } } } }
#                 }
#             });
#         }
#
#         const btcChart = createBaseChart(document.getElementById('btcChart'), 'Цена BTCUSDT ($)', '#f59e0b');
#         const ethChart = createBaseChart(document.getElementById('ethChart'), 'Цена ETHUSDT ($)', '#3b82f6');
#
#         // web третий график с кривой собственного движения и двумя красными линиями порогов
#         const ownChart = new Chart(document.getElementById('ownChart'), {
#             type: 'line',
#             data: {
#                 labels: [],
#                 datasets: [
#                     {
#                         label: 'Собственное движение ETHUSDT за 60 мин (%)',
#                         data: [],
#                         borderColor: '#10b981',
#                         borderWidth: 2,
#                         pointRadius: 2,
#                         pointBackgroundColor: []
#                     },
#                     {
#                         label: 'Верхний порог алерта (+%)',
#                         data: [],
#                         borderColor: '#ef4444',
#                         borderWidth: 1.5,
#                         borderDash: [5, 5],
#                         pointRadius: 0
#                     },
#                     {
#                         label: 'Нижний порог алерта (-%)',
#                         data: [],
#                         borderColor: '#ef4444',
#                         borderWidth: 1.5,
#                         borderDash: [5, 5],
#                         pointRadius: 0
#                     }
#                 ]
#             },
#             options: {
#                 animation: false,
#                 responsive: true,
#                 scales: {
#                     x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 } },
#                     y: { ticks: { color: '#94a3b8' } }
#                 },
#                 plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } }
#             }
#         });
#
#         async function updateDashboard() {
#             const [metricsRes, alertsRes] = await Promise.all([
#                 fetch('/api/metrics'),
#                 fetch('/api/alerts')
#             ]);
#             const payload = await metricsRes.json();
#             const alerts = await alertsRes.json();
#
#             const data = payload.metrics;
#             const thresholdPct = payload.threshold_pct;
#             const labels = data.map(d => d.time);
#
#             btcChart.data.labels = labels;
#             btcChart.data.datasets[0].data = data.map(d => d.btc);
#             btcChart.update();
#
#             ethChart.data.labels = labels;
#             ethChart.data.datasets[0].data = data.map(d => d.eth);
#             ethChart.update();
#
#             // web подсвечиваем красным точки, где модуль отклонения превысил порог
#             const pointColors = data.map(d => Math.abs(d.own_pct) >= thresholdPct ? '#ef4444' : '#10b981');
#             ownChart.data.labels = labels;
#             ownChart.data.datasets[0].data = data.map(d => d.own_pct);
#             ownChart.data.datasets[0].pointBackgroundColor = pointColors;
#             ownChart.data.datasets[1].data = data.map(() => thresholdPct);
#             ownChart.data.datasets[2].data = data.map(() => -thresholdPct);
#             ownChart.update();
#
#             // web обновляем блок с последними алертами под графиками
#             const alertsContainer = document.getElementById('alertsList');
#             if (alerts.length === 0) {
#                 alertsContainer.className = 'no-alerts';
#                 alertsContainer.textContent = 'Алертов за выбранный период пока не зафиксировано.';
#             } else {
#                 alertsContainer.className = '';
#                 alertsContainer.innerHTML = alerts.map(
#                     a => `<div class="alert-item">[${a.time}] ${a.message}</div>`
#                 ).join('');
#             }
#         }
#
#         setInterval(updateDashboard, 1000);
#         updateDashboard();
#     </script>
# </body>
# </html>"""


# # web маршрут главной страницы: отдаёт браузеру интерфейс с графиками и алертами
# @app.get("/", response_class=HTMLResponse)
# async def index() -> str:
#     """Отдаёт веб-страницу с тремя живыми графиками и журналом алертов."""
#     return HTML_PAGE
#
#
# # web API-маршрут: возвращает последние 300 тиков и текущий порог срабатывания в %
# @app.get("/api/metrics")
# async def get_metrics() -> dict[str, Any]:
#     """Отдаёт последние 300 тиков и порог срабатывания в JSON."""
#     rows = await repository.get_recent_metrics(limit=300)
#     return {
#         "threshold_pct": round(settings.alert_threshold * 100.0, 4),
#         "metrics": [
#             {
#                 "time": row.timestamp.strftime("%H:%M:%S"),
#                 "btc": row.btc_price,
#                 "eth": row.eth_price,
#                 "own_pct": round(row.own_window_return * 100.0, 4),
#             }
#             for row in rows
#         ],
#     }
#
#
# # web API-маршрут: возвращает последние 10 алертов из таблицы price_alerts
# @app.get("/api/alerts")
# async def get_alerts() -> list[dict[str, Any]]:
#     """Отдаёт последние 10 сработавших алертов из БД."""
#     alerts = await repository.get_recent_alerts(limit=10)
#     return [
#         {
#             "time": alert.created_at.strftime("%H:%M:%S"),
#             "own_change_pct": round(alert.own_change_pct, 4),
#             "message": alert.message,
#         }
#         for alert in alerts
#     ]
#
#
# # web точка входа для запуска веб-сервера на локальном порту 8000
# def main() -> None:
#     """Запуск веб-сервера визуализации на localhost:8000."""
#     uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
#
#
# if __name__ == "__main__":
#     main()


# ---------------------рабочий дашборд----------------

# from collections.abc import AsyncIterator  # web тип для асинхронного менеджера жизненного цикла
# from contextlib import asynccontextmanager  # web декоратор управления запуском и остановкой приложения
# from typing import Any  # web аннотация типов для словарей JSON-ответа
#
# import uvicorn  # web ASGI-сервер для запуска веб-приложения FastAPI
# from fastapi import FastAPI  # web фреймворк для создания веб-интерфейса и API
# from fastapi.responses import HTMLResponse  # web класс ответа для отдачи HTML-страницы браузеру
#
# from src.config import get_settings  # web загрузка настроек подключения к базе данных из .env
# from src.infrastructure.database import create_engine_and_session_factory  # web фабрика подключения к БД
# from src.infrastructure.repository import MarketRepository  # web репозиторий для чтения метрик из PostgreSQL
#
# # web инициализируем конфигурацию, пул подключений к БД и репозиторий
# settings = get_settings()
# engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
# repository = MarketRepository(engine=engine, session_factory=session_factory)
#
#
# # web корректное закрытие соединений с БД при остановке веб-сервера (Graceful Shutdown)
# @asynccontextmanager
# async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
#     """Управляет жизненным циклом пула подключений к базе данных."""
#     yield
#     await engine.dispose()
#
#
# # web создаём экземпляр веб-приложения FastAPI
# app = FastAPI(title="ETHUSDT Futures Analyzer Dashboard", lifespan=lifespan)
#
# # web HTML-шаблон страницы с подключением библиотеки Chart.js и тремя графиками
# HTML_PAGE = """<!DOCTYPE html>
# <html lang="ru">
# <head>
#     <meta charset="UTF-8">
#     <title>Мониторинг ETHUSDT vs BTCUSDT</title>
#     <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
#     <style>
#         body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 20px; }
#         h1 { text-align: center; font-size: 22px; margin-bottom: 20px; }
#         .grid { display: grid; grid-template-columns: 1fr; gap: 20px; max-width: 1200px; margin: 0 auto; }
#         .card { background: #1e293b; padding: 16px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
#         canvas { max-height: 240px; }
#     </style>
# </head>
# <body>
#     <h1>Анализ собственного движения ETHUSDT в реальном времени (окно 60 мин)</h1>
#     <div class="grid">
#         <div class="card"><canvas id="btcChart"></canvas></div>
#         <div class="card"><canvas id="ethChart"></canvas></div>
#         <div class="card"><canvas id="ownChart"></canvas></div>
#     </div>
#     <script>
#         function createChart(ctx, label, color) {
#             return new Chart(ctx, {
#                 type: 'line',
#                 data: {
#                     labels: [],
#                     datasets: [{ label: label, data: [], borderColor: color, borderWidth: 2, pointRadius: 0 }]
#                 },
#                 options: {
#                     animation: false,
#                     responsive: true,
#                     scales: {
#                         x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 } },
#                         y: { ticks: { color: '#94a3b8' } }
#                     },
#                     plugins: { legend: { labels: { color: '#f8fafc', font: { size: 14 } } } }
#                 }
#             });
#         }
#         const btcChart = createChart(document.getElementById('btcChart'), 'Цена BTCUSDT ($)', '#f59e0b');
#         const ethChart = createChart(document.getElementById('ethChart'), 'Цена ETHUSDT ($)', '#3b82f6');
#         const ownChart = createChart(
#             document.getElementById('ownChart'),
#             'Собственное движение ETHUSDT за 60 мин (%) [порог +-1%]',
#             '#10b981'
#         );
#
#         async function updateCharts() {
#             const res = await fetch('/api/metrics');
#             const data = await res.json();
#             const labels = data.map(d => d.time);
#
#             btcChart.data.labels = labels;
#             btcChart.data.datasets[0].data = data.map(d => d.btc);
#             btcChart.update();
#
#             ethChart.data.labels = labels;
#             ethChart.data.datasets[0].data = data.map(d => d.eth);
#             ethChart.update();
#
#             ownChart.data.labels = labels;
#             ownChart.data.datasets[0].data = data.map(d => d.own_pct);
#             ownChart.update();
#         }
#         setInterval(updateCharts, 1000);
#         updateCharts();
#     </script>
# </body>
# </html>"""
#
#
# # web маршрут главной страницы: отдаёт браузеру интерфейс с графиками
# @app.get("/", response_class=HTMLResponse)
# async def index() -> str:
#     """Отдаёт веб-страницу с тремя живыми графиками."""
#     return HTML_PAGE
#
#
# # web API-маршрут: возвращает последние 300 тиков из БД в формате JSON
# @app.get("/api/metrics")
# async def get_metrics() -> list[dict[str, Any]]:
#     """Отдаёт последние 300 тиков в JSON для отрисовки графиков."""
#     rows = await repository.get_recent_metrics(limit=300)
#     return [
#         {
#             "time": row.timestamp.strftime("%H:%M:%S"),
#             "btc": row.btc_price,
#             "eth": row.eth_price,
#             "own_pct": round(row.own_window_return * 100.0, 4),
#         }
#         for row in rows
#     ]
#
#
# # web точка входа для запуска веб-сервера на локальном порту 8000
# def main() -> None:
#     """Запуск веб-сервера визуализации на localhost:8000."""
#     uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
#
#
# if __name__ == "__main__":
#     main()
