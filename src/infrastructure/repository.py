from sqlalchemy import delete, select  # web импорт delete для очистки алертов и select для выборки данных из БД
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.domain.models import AnalysisResult
from src.infrastructure.database import AppSettingORM, Base, MarketMetricORM, PriceAlertORM


# noinspection PyTypeChecker
class MarketRepository:
    """Репозиторий для безопасного сохранения метрик и алертов в PostgreSQL."""

    def __init__(
        self,
        engine: AsyncEngine,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._engine = engine
        self._session_factory = session_factory

    async def init_models(self) -> None:
        """Создаёт таблицы в БД при старте, если они ещё не существуют."""
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def save_result(self, result: AnalysisResult) -> None:
        """Сохраняет расчётную точку и, при срабатывании триггера, запись алерта."""
        async with self._session_factory() as session:
            async with session.begin():
                metric = MarketMetricORM(
                    timestamp=result.timestamp,
                    eth_price=result.eth_price,
                    btc_price=result.btc_price,
                    beta=result.beta,
                    own_window_return=result.own_window_return,
                )
                session.add(metric)

                if result.is_alert:
                    change_pct = result.own_window_return * 100.0
                    alert = PriceAlertORM(
                        created_at=result.timestamp,
                        eth_price=result.eth_price,
                        own_change_pct=change_pct,
                        message=(
                            f"Собственное движение ETHUSDT составило "
                            f"{change_pct:+.2f}% за 60 мин (цена: {result.eth_price:.2f})"
                        ),
                    )
                    session.add(alert)

    # web метод для получения последних N расчётных точек для построения графиков
    async def get_recent_metrics(self, limit: int = 300) -> list[MarketMetricORM]:
        """Возвращает последние N расчётных точек в хронологическом порядке."""
        async with self._session_factory() as session:  # web открываем асинхронную сессию чтения
            # web формируем запрос: сортируем от новых записей к старым и берём limit штук
            stmt = select(MarketMetricORM).order_by(MarketMetricORM.timestamp.desc()).limit(limit)
            rows = (await session.execute(stmt)).scalars().all()
            # web разворачиваем список (от старых к новым), чтобы время на графике шло слева направо
            return list(reversed(rows))

    # web метод для получения последних N сработавших алертов из таблицы price_alerts
    async def get_recent_alerts(self, limit: int = 10) -> list[PriceAlertORM]:
        """Возвращает последние сработавшие алерты."""
        async with self._session_factory() as session:  # web открываем сессию чтения
            # web выбираем последние алерты, отсортированные по убыванию времени
            stmt = select(PriceAlertORM).order_by(PriceAlertORM.created_at.desc()).limit(limit)
            rows = (await session.execute(stmt)).scalars().all()
            return list(rows)

    # web метод для очистки таблицы price_alerts по кнопке из веб-интерфейса
    async def clear_alerts(self) -> None:
        """Удаляет все записи из таблицы алертов."""
        async with self._session_factory() as session:  # web открываем асинхронную транзакцию удаления
            async with session.begin():
                await session.execute(delete(PriceAlertORM))

    # web метод для чтения актуального порога срабатывания из БД (или сохранения значения по умолчанию)
    async def get_alert_threshold(self, default_threshold: float) -> float:
        """Возвращает текущий порог алерта из БД (в долях, например 0.01 для 1%)."""
        async with self._session_factory() as session:  # web открываем сессию чтения/инициализации
            async with session.begin():
                setting = await session.get(AppSettingORM, "alert_threshold")
                if setting is None:
                    setting = AppSettingORM(key="alert_threshold", value=default_threshold)
                    session.add(setting)
                return float(setting.value)

    # web метод для обновления порога срабатывания из веб-интерфейса в реальном времени
    async def set_alert_threshold(self, new_threshold: float) -> None:
        """Обновляет порог алерта в БД (передаётся в долях, например 0.001 для 0.1%)."""
        async with self._session_factory() as session:  # web открываем атомарную транзакцию
            async with session.begin():
                setting = await session.get(AppSettingORM, "alert_threshold")
                if setting is None:
                    session.add(AppSettingORM(key="alert_threshold", value=new_threshold))
                else:
                    setting.value = new_threshold
