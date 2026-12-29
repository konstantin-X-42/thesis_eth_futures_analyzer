import asyncio
import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import websockets
from pydantic import BaseModel, Field, ValidationError

from src.domain.models import SyncedPricePoint

logger = logging.getLogger(__name__)


class _AggTradeData(BaseModel):
    """Валидация полезной нагрузки aggTrade с Binance Futures."""

    symbol: str = Field(alias="s")
    price: float = Field(alias="c", gt=0.0)  # заменил alias="p" на alias="c" (для miniTicker цена лежит в ключе "c"):
    # price: float = Field(alias="p", gt=0.0)
    event_time_ms: int = Field(alias="E", gt=0)


class _CombinedStreamEnvelope(BaseModel):
    """Валидация обёртки комбинированного потока Binance."""

    stream: str
    data: _AggTradeData


class BinanceStreamClient:
    """Асинхронный клиент потока цен Binance Futures с реконнектом и синхронизацией."""

    def __init__(self, ws_url: str, max_payload_bytes: int = 16_384) -> None:
        self._ws_url = ws_url
        self._max_payload_bytes = max_payload_bytes
        self._latest_btc: float | None = None
        self._latest_eth: float | None = None
        self._last_emitted_second: int | None = None

    def _parse_message(self, raw_message: str | bytes) -> _AggTradeData | None:
        """Безопасно парсит и валидирует входящий JSON-пакет."""
        if isinstance(raw_message, bytes):
            if len(raw_message) > self._max_payload_bytes:
                logger.warning("Отброшен слишком большой бинарный пакет")
                return None
            text = raw_message.decode("utf-8", errors="replace")
        else:
            if len(raw_message) > self._max_payload_bytes:
                logger.warning("Отброшен слишком большой текстовый пакет")
                return None
            text = raw_message

        try:
            payload = json.loads(text)
            envelope = _CombinedStreamEnvelope.model_validate(payload)
            return envelope.data
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Невалидный пакет от биржи: %s", exc)
            return None

    async def stream_synced_points(self) -> AsyncIterator[SyncedPricePoint]:
        """Генерирует синхронизированные срезы цен (раз в секунду) с автореконнектом."""
        backoff_seconds = 1.0

        while True:
            try:
                async with websockets.connect(
                    self._ws_url,
                    ping_interval=20,
                    ping_timeout=20,
                    max_size=self._max_payload_bytes,
                ) as ws:
                    logger.info("Подключено к потоку Binance Futures")
                    backoff_seconds = 1.0

                    async for raw_message in ws:
                        trade = self._parse_message(raw_message)
                        if trade is None:
                            continue

                        if trade.symbol == "BTCUSDT":
                            self._latest_btc = trade.price
                        elif trade.symbol == "ETHUSDT":
                            self._latest_eth = trade.price

                        if self._latest_btc is None or self._latest_eth is None:
                            continue

                        current_sec = trade.event_time_ms // 1000
                        if self._last_emitted_second != current_sec:
                            self._last_emitted_second = current_sec
                            yield SyncedPricePoint(
                                timestamp=datetime.fromtimestamp(current_sec, tz=UTC),
                                eth_price=self._latest_eth,
                                btc_price=self._latest_btc,
                            )

            except asyncio.CancelledError:
                logger.info("Остановка WebSocket-клиента по сигналу завершения")
                raise
            except Exception as exc:
                logger.error(
                    "Разрыв соединения с биржей (%s). Повтор через %.1f сек...",
                    exc,
                    backoff_seconds,
                )
                await asyncio.sleep(backoff_seconds)
                backoff_seconds = min(backoff_seconds * 2.0, 30.0)
