import asyncio
import logging
from contextlib import suppress

from src.config import get_settings
from src.domain.analyzer import RollingBetaAnalyzer
from src.infrastructure.database import create_engine_and_session_factory
from src.infrastructure.repository import MarketRepository
from src.infrastructure.ws_client import BinanceStreamClient


def _configure_logging(level: str) -> None:
    """Настраивает безопасное структурированное логирование."""
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


async def run_service() -> None:
    """Основной жизненный цикл анализатора."""
    settings = get_settings()
    _configure_logging(settings.log_level)
    logger = logging.getLogger("eth_analyzer")

    engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
    repository = MarketRepository(engine=engine, session_factory=session_factory)
    analyzer = RollingBetaAnalyzer(
        window_size=settings.window_seconds,
        alert_threshold=settings.alert_threshold,
    )
    ws_client = BinanceStreamClient(ws_url=str(settings.binance_ws_url))

    logger.info("Инициализация таблиц базы данных...")
    await repository.init_models()
    logger.info(
        "Запуск анализатора ETHUSDT (окно=%d сек, порог=%.2f%%)",
        settings.window_seconds,
        settings.alert_threshold * 100.0,
    )

    try:
        async for point in ws_client.stream_synced_points():
            result = analyzer.process_point(point)
            if result is None:
                continue

            await repository.save_result(result)

            if result.is_alert:
                logger.warning(
                    "АЛЕРТ! Собственное движение ETHUSDT: %+.2f%% за 60 мин (ETH=%.2f, BTC=%.2f, beta=%.3f)",
                    result.own_window_return * 100.0,
                    result.eth_price,
                    result.btc_price,
                    result.beta,
                )
            else:
                logger.info(
                    "ETH=%.2f | BTC=%.2f | beta=%.3f | own_60m=%+.4f%%",
                    result.eth_price,
                    result.btc_price,
                    result.beta,
                    result.own_window_return * 100.0,
                )
    finally:
        logger.info("Закрытие пула соединений с базой данных...")
        await engine.dispose()


def main() -> None:
    """Точка входа с корректным завершением цикла событий."""
    with suppress(KeyboardInterrupt):
        asyncio.run(run_service())


if __name__ == "__main__":
    main()






# предыдущий вариант кода


# import asyncio
# import logging
# import signal
# from contextlib import suppress
#
# from src.config import get_settings
# from src.domain.analyzer import RollingBetaAnalyzer
# from src.infrastructure.database import create_engine_and_session_factory
# from src.infrastructure.repository import MarketRepository
# from src.infrastructure.ws_client import BinanceStreamClient
#
#
# def _configure_logging(level: str) -> None:
#     """Настраивает безопасное структурированное логирование."""
#     logging.basicConfig(
#         level=getattr(logging, level),
#         format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
#         datefmt="%Y-%m-%d %H:%M:%S",
#     )
#
#
# async def run_service() -> None:
#     """Основной жизненный цикл анализатора."""
#     settings = get_settings()
#     _configure_logging(settings.log_level)
#     logger = logging.getLogger("eth_analyzer")
#
#     engine, session_factory = create_engine_and_session_factory(str(settings.database_url))
#     repository = MarketRepository(engine=engine, session_factory=session_factory)
#     analyzer = RollingBetaAnalyzer(
#         window_size=settings.window_seconds,
#         alert_threshold=settings.alert_threshold,
#     )
#     ws_client = BinanceStreamClient(ws_url=str(settings.binance_ws_url))
#
#     logger.info("Инициализация таблиц базы данных...")
#     await repository.init_models()
#     logger.info(
#         "Запуск анализатора ETHUSDT (окно=%d сек, порог=%.2f%%)",
#         settings.window_seconds,
#         settings.alert_threshold * 100.0,
#     )
#
#     try:
#         async for point in ws_client.stream_synced_points():
#             result = analyzer.process_point(point)
#             if result is None:
#                 continue
#
#             await repository.save_result(result)
#
#             if result.is_alert:
#                 logger.warning(
#                     "АЛЕРТ! Собственное движение ETHUSDT: %+.2f%% за 60 мин (ETH=%.2f, BTC=%.2f, beta=%.3f)",
#                     result.own_window_return * 100.0,
#                     result.eth_price,
#                     result.btc_price,
#                     result.beta,
#                 )
#             else:
#                 logger.info(
#                     "ETH=%.2f | BTC=%.2f | beta=%.3f | own_60m=%+.4f%%",
#                     result.eth_price,
#                     result.btc_price,
#                     result.beta,
#                     result.own_window_return * 100.0,
#                 )
#     finally:
#         logger.info("Закрытие пула соединений с базой данных...")
#         await engine.dispose()
#
#
# def main() -> None:
#     """Точка входа с корректным завершением цикла событий."""
#     with suppress(KeyboardInterrupt):
#         asyncio.run(run_service())
#     """Точка входа с обработкой сигналов ОС для корректной остановки."""
#     loop = asyncio.new_event_loop()
#     asyncio.set_event_loop(loop)
#     main_task = loop.create_task(run_service())
#
#     for sig in (signal.SIGINT, signal.SIGTERM):
#         with suppress(NotImplementedError):
#             loop.add_signal_handler(sig, main_task.cancel)
#
#     try:
#         loop.run_until_complete(main_task)
#     except (KeyboardInterrupt, asyncio.CancelledError):
#         pass
#     finally:
#         loop.close()
#
#
# if __name__ == "__main__":
#     main()
