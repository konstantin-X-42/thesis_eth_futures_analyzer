from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class SyncedPricePoint:
    """Синхронизированный срез цен ETH и BTC на конкретную секунду."""

    timestamp: datetime
    eth_price: float
    btc_price: float


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Результат расчёта собственного движения ETH за скользящее окно."""

    timestamp: datetime
    eth_price: float
    btc_price: float
    beta: float
    own_window_return: float
    is_alert: bool
